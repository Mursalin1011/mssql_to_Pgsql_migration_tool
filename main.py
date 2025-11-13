"""
MSSQL -> PostgreSQL Migration Script (Windows, Python only)

Requirements:
    pip install sqlalchemy pyodbc psycopg2 pandas

Features:
- Reads tables from MSSQL
- Creates corresponding tables in PostgreSQL
- Handles common MSSQL types
- Inserts data in chunks to avoid memory issues
- Cleans NUL bytes safely
- Logs all errors (with table, column, offset info)
- Uses settings.json for configuration
"""

import pandas as pd
from sqlalchemy import (
    create_engine, Table, Column, MetaData, Integer, BigInteger, Numeric,
    Float, String, DateTime, Boolean, LargeBinary, Text
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.types import TIMESTAMP
import urllib.parse
import math
import json
import os
import traceback
from datetime import datetime

# ---------------------- LOAD SETTINGS ----------------------
SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "settings.json")

with open(SETTINGS_PATH, "r") as f:
    config = json.load(f)

MSSQL_CONFIG = config["MSSQL"]
POSTGRES_CONFIG = config["PostgreSQL"]
CHUNK_SIZE = config.get("chunk_size", 5000)

# ---------------------- LOGGING ----------------------
LOG_FILE = os.path.join(os.path.dirname(__file__), "migration_error_log.txt")

def log_error(table, offset, error, row_data=None, col=None):
    """Log detailed error info to a file."""
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write("=" * 80 + "\n")
        f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]\n")
        f.write(f"Table: {table}\n")
        f.write(f"Chunk Offset: {offset}\n")
        if col:
            f.write(f"Column: {col}\n")
        f.write(f"Error Type: {type(error).__name__}\n")
        f.write(f"Error Message: {error}\n")
        if row_data is not None:
            f.write(f"Row Data (truncated): {str(row_data)[:800]}\n")
        f.write("Traceback:\n")
        f.write(traceback.format_exc())
        f.write("\n")

# ---------------------- CONNECTION STRINGS ----------------------
mssql_conn_str = (
    "mssql+pyodbc://{username}:{password}@{server}/{database}"
    "?driver={driver}&TrustServerCertificate=yes"
).format(
    username=urllib.parse.quote_plus(MSSQL_CONFIG["username"]),
    password=urllib.parse.quote_plus(MSSQL_CONFIG["password"]),
    server=MSSQL_CONFIG["server"],
    database=MSSQL_CONFIG["database"],
    driver=urllib.parse.quote_plus(MSSQL_CONFIG["driver"])
)
mssql_engine = create_engine(mssql_conn_str)

pg_conn_str = (
    f"postgresql+psycopg2://{POSTGRES_CONFIG['username']}:{POSTGRES_CONFIG['password']}"
    f"@{POSTGRES_CONFIG['host']}:{POSTGRES_CONFIG['port']}/{POSTGRES_CONFIG['database']}"
)
pg_engine = create_engine(pg_conn_str)

# ---------------------- TYPE MAPPING ----------------------
MSSQL_TO_PG_TYPES = {
    'int': Integer,
    'bigint': BigInteger,
    'smallint': Integer,
    'tinyint': Integer,
    'bit': Boolean,
    'decimal': Numeric,
    'numeric': Numeric,
    'money': Numeric,
    'smallmoney': Numeric,
    'float': Float,
    'real': Float,
    'char': String,
    'nchar': String,
    'varchar': String,
    'nvarchar': String,
    'text': Text,
    'ntext': Text,
    'datetime': TIMESTAMP,
    'datetime2': TIMESTAMP,
    'smalldatetime': TIMESTAMP,
    'datetimeoffset': TIMESTAMP,
    'time': TIMESTAMP,
    'uniqueidentifier': UUID,
    'binary': LargeBinary,
    'varbinary': LargeBinary,
    'image': LargeBinary,
    'xml': Text,
    'sql_variant': Text,
}

# ---------------------- HELPER FUNCTIONS ----------------------
def reflect_mssql_table(table_name):
    query = f"""
    SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = '{table_name}'
    ORDER BY ORDINAL_POSITION
    """
    return pd.read_sql(query, mssql_engine)

def map_column(col):
    dtype = col['DATA_TYPE'].lower()
    col_name = col['COLUMN_NAME']

    # Skip RecordVersion timestamp columns
    if col_name.lower() == 'recordversion' and dtype in ('timestamp', 'rowversion'):
        return None  # signal to skip this column

    length = col['CHARACTER_MAXIMUM_LENGTH']
    if length is not None and not (isinstance(length, float) and math.isnan(length)):
        length = int(length)
    else:
        length = None

    pg_type = MSSQL_TO_PG_TYPES.get(dtype, Text)
    if pg_type in [String] and length and length > 0:
        return Column(col_name, pg_type(length))
    else:
        return Column(col_name, pg_type)

def create_pg_table(table_name):
    columns = []
    schema_df = reflect_mssql_table(table_name)

    for _, row in schema_df.iterrows():
        col_def = map_column(row)
        if col_def is not None:  # ✅ skip RecordVersion timestamp columns
            columns.append(col_def)
        else:
            print(f"⏩ Skipping 'RecordVersion' column in table '{table_name}' (timestamp type)")

    metadata = MetaData()
    table = Table(table_name.lower(), metadata, *columns)
    metadata.drop_all(pg_engine, [table])
    metadata.create_all(pg_engine)
    return table

# ---------------------- MIGRATION ----------------------
def migrate_table(table_name):
    """Migrate data from MSSQL table to PostgreSQL."""
    create_pg_table(table_name)
    offset = 0

    while True:
        chunk_query = f"""
        SELECT * FROM {table_name}
        ORDER BY (SELECT NULL)
        OFFSET {offset} ROWS FETCH NEXT {CHUNK_SIZE} ROWS ONLY
        """
        df = pd.read_sql(chunk_query, mssql_engine)
        if df.empty:
            break

        # 🗑️ Drop RecordVersion column if exists
        if 'RecordVersion' in df.columns:
            print(f"🗑️ Dropping 'RecordVersion' column from table '{table_name}' before insert")
            df = df.drop(columns=['RecordVersion'])

        # 🧹 Clean NUL characters safely
        for col in df.columns:
            try:
                col_data = df[col]

                if col_data.map(lambda x: isinstance(x, (bytes, bytearray))).any():
                    continue

                def safe_clean(x):
                    if isinstance(x, str) and '\x00' in x:
                        return x.replace('\x00', '')
                    return x

                if col_data.map(lambda x: isinstance(x, str) and '\x00' in x).any():
                    print(f"🧹 Cleaned NUL bytes in '{col}' ({table_name}, offset={offset})")

                df[col] = col_data.map(safe_clean)

            except Exception as e:
                log_error(table_name, offset, e, col=col)

        # Attempt insertion
        try:
            df.to_sql(table_name.lower(), pg_engine, if_exists='append', index=False)
            offset += CHUNK_SIZE
            print(f"✅ Inserted {offset} rows into {table_name}...")
        except Exception as e:
            log_error(table_name, offset, e, row_data=df.head(3).to_dict(orient='records'))
            print(f"⚠️ Error inserting chunk at offset {offset} for table {table_name}: {e}")
            offset += CHUNK_SIZE
            
def get_mssql_tables():
    query = "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE='BASE TABLE'"
    df = pd.read_sql(query, mssql_engine)
    return df['TABLE_NAME'].tolist()

# ---------------------- MAIN ----------------------
def main():
    tables = get_mssql_tables()
    print(f"Found tables: {tables}")
    for table_name in tables:
        print(f"🚀 Starting migration of table: {table_name}")
        try:
            migrate_table(table_name)
            print(f"🎯 Finished migration of table: {table_name}")
        except Exception as e:
            log_error(table_name, 0, e)
            print(f"❌ Fatal error migrating {table_name}: {e}")

if __name__ == "__main__":
    main()

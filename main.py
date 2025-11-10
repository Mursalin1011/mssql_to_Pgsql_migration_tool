"""
MSSQL -> PostgreSQL Migration Script (Windows, Python only)

Requirements:
    pip install sqlalchemy pyodbc psycopg2 pandas

Features:
- Reads tables from MSSQL
- Creates corresponding tables in PostgreSQL
- Handles common MSSQL types
- Inserts data in chunks to avoid memory issues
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

# ---------------------- LOAD SETTINGS ----------------------
SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "settings.json")

with open(SETTINGS_PATH, "r") as f:
    config = json.load(f)

MSSQL_CONFIG = config["MSSQL"]
POSTGRES_CONFIG = config["PostgreSQL"]
CHUNK_SIZE = config.get("chunk_size", 5000)

# ---------------------- CONNECTION STRINGS ----------------------
# MSSQL connection string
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

# PostgreSQL connection string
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
    """Fetch MSSQL table schema"""
    query = f"""
    SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = '{table_name}'
    ORDER BY ORDINAL_POSITION
    """
    return pd.read_sql(query, mssql_engine)

def map_column(col):
    """Map MSSQL column to SQLAlchemy type"""
    dtype = col['DATA_TYPE'].lower()
    length = col['CHARACTER_MAXIMUM_LENGTH']
    
    # Handle NaN or None
    if length is not None and not (isinstance(length, float) and math.isnan(length)):
        length = int(length)
    else:
        length = None

    pg_type = MSSQL_TO_PG_TYPES.get(dtype, Text)
    
    if pg_type in [String] and length and length > 0:
        return Column(col['COLUMN_NAME'], pg_type(length))
    else:
        return Column(col['COLUMN_NAME'], pg_type)

def create_pg_table(table_name):
    """Create table in PostgreSQL based on MSSQL schema"""
    columns = []
    schema_df = reflect_mssql_table(table_name)
    for _, row in schema_df.iterrows():
        columns.append(map_column(row))
    metadata = MetaData()
    table = Table(table_name.lower(), metadata, *columns)
    metadata.drop_all(pg_engine, [table])  # Clean table first
    metadata.create_all(pg_engine)
    return table

def migrate_table(table_name):
    """Migrate data from MSSQL table to PostgreSQL"""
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
        df.to_sql(table_name.lower(), pg_engine, if_exists='append', index=False)
        offset += CHUNK_SIZE
        print(f"Inserted {offset} rows into {table_name}...")

def get_mssql_tables():
    """Get list of user tables in MSSQL"""
    query = "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE='BASE TABLE'"
    df = pd.read_sql(query, mssql_engine)
    return df['TABLE_NAME'].tolist()

# ---------------------- MAIN ----------------------
def main():
    tables = get_mssql_tables()
    print(f"Found tables: {tables}")
    for table_name in tables:
        print(f"Starting migration of table: {table_name}")
        migrate_table(table_name)
        print(f"Finished migration of table: {table_name}")

if __name__ == "__main__":
    main()

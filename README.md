# MSSQL to PostgreSQL Migration Tool

A Python-based tool to migrate data from Microsoft SQL Server (MSSQL) to PostgreSQL. This tool provides a simple and efficient way to transfer your database schema and data between these systems.

## Features

- Reads tables from MSSQL database
- Creates corresponding tables in PostgreSQL with appropriate data types
- Handles common MSSQL to PostgreSQL data type conversions
- Processes data in chunks to avoid memory issues
- Uses a configuration file for easy setup

## Requirements

- Python 3.7 or higher
- Access to Microsoft SQL Server database
- Access to PostgreSQL database
- Appropriate drivers for both databases

## Installation

1. Clone or download this repository
2. Install the required Python packages:

```bash
pip install -r requirements.txt
```

### Required Python Packages

- pandas
- sqlalchemy
- pyodbc
- psycopg2

### Database Drivers

- For MSSQL: You need an ODBC driver (e.g., "ODBC Driver 17 for SQL Server")
- For PostgreSQL: The tool uses psycopg2

## Configuration

1. Create a `settings.json` file in the project root directory with the following structure:

```json
{
  "MSSQL": {
    "server": "your-mssql-server-name",
    "database": "your-database-name",
    "username": "your-username",
    "password": "your-password",
    "driver": "ODBC Driver 17 for SQL Server"
  },
  "PostgreSQL": {
    "host": "your-postgres-host",
    "port": 5432,
    "database": "your-postgres-database",
    "username": "your-postgres-username",
    "password": "your-postgres-password"
  },
  "chunk_size": 5000
}
```

2. Adjust the connection parameters according to your database settings
3. Modify the `chunk_size` value if needed (default is 5000 rows per chunk)

## Usage

1. Ensure your `settings.json` file is properly configured
2. Run the migration script:

```bash
python main.py
```

The script will:
- Connect to your MSSQL database
- Retrieve a list of all user tables
- Create corresponding tables in PostgreSQL with appropriate data types
- Migrate data in chunks to handle large datasets efficiently

## Data Type Mapping

The script handles the following MSSQL to PostgreSQL data type conversions:

- `int` → `Integer`
- `bigint` → `BigInteger`
- `smallint` → `Integer`
- `tinyint` → `Integer`
- `bit` → `Boolean`
- `decimal`, `numeric`, `money`, `smallmoney` → `Numeric`
- `float`, `real` → `Float`
- `char`, `nchar`, `varchar`, `nvarchar`, `text`, `ntext` → `String`/`Text`
- `datetime`, `datetime2`, `smalldatetime`, `datetimeoffset`, `time` → `TIMESTAMP`
- `uniqueidentifier` → `UUID`
- `binary`, `varbinary`, `image` → `LargeBinary`
- `xml`, `sql_variant` → `Text`

## Important Notes

- Make sure you have appropriate permissions to read from the MSSQL database and write to the PostgreSQL database
- The tool will drop and recreate tables in PostgreSQL, so be careful when running it on databases with existing data
- For large databases, consider adjusting the `chunk_size` parameter in settings.json to optimize performance
- Always backup your databases before running the migration

## Troubleshooting

- If you encounter connection issues, verify that your database credentials and server information are correct
- If you get ODBC driver related errors, ensure you have the appropriate MSSQL ODBC driver installed
- If you face issues with specific data types, check the type mapping in the code and adjust as needed
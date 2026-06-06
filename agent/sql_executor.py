import os
import sqlite3
import pandas as pd

def execute_sql(sql: str, db_path: str = "database/sales.db") -> pd.DataFrame:
    """
    Executes the given SQL query on the SQLite database and returns a Pandas DataFrame.
    Raises an exception if connection or execution fails.
    """
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Database not found at path: {db_path}")
        
    # Open connection in read-only mode if supported, or fall back to standard connection
    # Note: SQLite URI mode allows mode=ro
    try:
        db_uri = f"file:{db_path}?mode=ro"
        conn = sqlite3.connect(db_uri, uri=True)
    except sqlite3.OperationalError:
        # Fall back if URI mode is not supported by the environment's sqlite3 build
        conn = sqlite3.connect(db_path)
        
    try:
        # Execute query and load into DataFrame
        df = pd.read_sql_query(sql, conn)
        return df
    except Exception as e:
        print(f"Database execution error: {e}")
        raise e
    finally:
        conn.close()

if __name__ == "__main__":
    # Test execution
    test_query = "SELECT region, SUM(sales) AS total_sales FROM sales GROUP BY region ORDER BY total_sales DESC;"
    try:
        df = execute_sql(test_query)
        print("Test query results:")
        print(df)
    except Exception as ex:
        print(f"Failed to execute SQL: {ex}")

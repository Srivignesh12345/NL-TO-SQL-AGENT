import re

# Set of forbidden SQL keywords (case-insensitive)
DANGEROUS_KEYWORDS = {
    "DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE", 
    "CREATE", "REPLACE", "RENAME", "GRANT", "REVOKE"
}

def strip_comments_and_strings(sql: str) -> str:
    """
    Strips block comments, single-line comments, and string literals
    to prevent false positives when checking SQL keywords.
    """
    # Remove block comments: /* comment */
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    # Remove single-line comments: -- comment
    sql = re.sub(r"--.*$", "", sql, flags=re.MULTILINE)
    # Remove single-quoted string literals: 'text' (handling SQLite double single quotes '')
    sql = re.sub(r"'[^']*'", "''", sql)
    # Remove double-quoted string literals: "text"
    sql = re.sub(r'"[^"]*"', '""', sql)
    return sql

def validate_sql(sql: str) -> bool:
    """
    Validates that the generated SQL is safe:
    1. Must not be empty.
    2. Must start with SELECT or WITH (case-insensitive) after removing comments.
    3. Must not contain any dangerous modifying keywords as distinct words outside string literals/comments.
    4. Must not contain stacked/multiple statements (separated by non-empty semicolons).
    """
    if not sql or not isinstance(sql, str):
        return False
        
    cleaned_sql = sql.strip()
    if not cleaned_sql:
        return False
        
    # Check for multiple statements separated by semicolon
    statements = [s.strip() for s in cleaned_sql.split(";")]
    # Remove empty statements (e.g. from trailing semicolon)
    non_empty_statements = [s for s in statements if s]
    if len(non_empty_statements) > 1:
        print("Validation failed: Stacked queries (multiple statements) are not allowed.")
        return False
        
    # Strip comments and string literals first
    processed_sql = strip_comments_and_strings(cleaned_sql)
    
    # Standardize spaces for keyword matching
    cleaned_single_line = re.sub(r"\s+", " ", processed_sql).upper().strip()
    
    # Must start with SELECT or WITH
    if not (cleaned_single_line.startswith("SELECT") or cleaned_single_line.startswith("WITH")):
        print("Validation failed: Query must start with 'SELECT' or 'WITH'.")
        return False
        
    # Tokenize the SQL statement to look for forbidden words
    # Replace all non-alphanumeric/non-underscore characters with spaces
    tokens_string = re.sub(r"[^\w\s]", " ", cleaned_single_line)
    tokens = set(tokens_string.split())
    
    # Check intersection with dangerous keywords
    forbidden_found = tokens.intersection(DANGEROUS_KEYWORDS)
    if forbidden_found:
        print(f"Validation failed: Query contains modifying keywords: {forbidden_found}")
        return False
        
    return True

if __name__ == "__main__":
    # Test cases
    test_queries = [
        ("SELECT * FROM sales;", True),
        ("WITH regional_sales AS (SELECT region, SUM(sales) FROM sales GROUP BY region) SELECT * FROM regional_sales;", True),
        ("DROP TABLE sales;", False),
        ("SELECT * FROM sales; DROP TABLE sales;", False),
        ("SELECT * FROM sales WHERE product = 'ALTER';", True), # ALTER as data value
        ("ALTER TABLE sales ADD COLUMN test INTEGER;", False),
        ("INSERT INTO sales VALUES (36, 'Laptop', 'Electronics', 'North', 1200.0, '2024-05-16');", False),
        ("SELECT sales FROM sales -- DROP TABLE sales;", True), # Commented drop
    ]
    
    print("Running validator tests:")
    for query, expected in test_queries:
        result = validate_sql(query)
        print(f"Query: {query.strip()}")
        print(f"Expected: {expected} | Got: {result}")
        print("-" * 30)

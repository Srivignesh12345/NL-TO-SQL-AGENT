import re
import sqlite3
import os
from agent.validator import validate_sql

# Known valid columns and tables for schema matching
VALID_TABLES = {"sales", "retail_sales"}
VALID_COLUMNS = {
    # legacy sales table
    "order_id", "product", "category", "region", "sales", "date",
    # retail_sales table
    "transaction_id", "customer_id", "gender", "age",
    "product_category", "quantity", "price_per_unit", "total_amount",
}

def calculate_confidence(question: str, sql: str, db_path: str = "database/sales.db") -> int:
    """
    Calculates a confidence score between 0 and 100 for the generated SQL query.
    Based on:
    1. Safety check (uses validator.py) - Returns 0 if invalid
    2. Schema alignment (table and column check) - 40%
    3. SQL Syntax validity (EXPLAIN check on SQLite) - 30%
    4. Semantic intent alignment - 30%
    """
    if not sql:
        return 0
        
    # Safety Check: If it fails validation, confidence is 0
    if not validate_sql(sql):
        return 0

    score = 0
    sql_upper = sql.upper()
    sql_tokens = set(re.findall(r"\b\w+\b", sql_upper.lower()))
    
    # --- 1. Schema Alignment (Max 40 points) ---
    schema_score = 40
    
    # Check if there are any table hallucinations
    # Simple check: find referenced tables by looking at tokens after FROM or JOIN
    from_matches = re.findall(r"from\s+(\w+)|join\s+(\w+)", sql.lower())
    referenced_tables = {t for tup in from_matches for t in tup if t}
    
    for table in referenced_tables:
        if table not in VALID_TABLES:
            schema_score -= 20  # Heavy penalty for wrong table name
            
    # Check if there are any column hallucinations
    # Compare all sql tokens that might be columns against VALID_COLUMNS
    potential_columns = sql_tokens.intersection(VALID_COLUMNS)
    # If no valid columns are mentioned at all, penalize
    if not potential_columns:
        schema_score -= 10
        
    # Check if query uses columns not in the schema
    # (Excluding SQL clauses, functions, or operators)
    # We can perform a token-by-token check for alphanumeric tokens that aren't keywords
    sql_keywords = {
        "select", "from", "where", "group", "by", "order", "limit", "as", "sum", 
        "avg", "count", "min", "max", "and", "or", "on", "join", "left", "right", 
        "inner", "outer", "having", "desc", "asc", "like", "in", "is", "null", "not",
        "substr", "strftime", "date", "sales" # sales is table name
    }
    
    hallucinated_cols = 0
    for token in sql_tokens:
        if (token not in sql_keywords and 
            token not in VALID_TABLES and 
            not token.isdigit() and 
            token not in VALID_COLUMNS):
            # Might be an alias, or string literal, or function.
            # We will give a very minor penalty if it looks like a column candidate
            # Let's check if it exists in the raw query without quotes
            # In general, if it's not a keyword, not a valid column/table/number, it could be a typo
            if len(token) > 2:  # Ignore short aliases like 's', 't', 'a'
                hallucinated_cols += 1
                
    schema_score -= min(hallucinated_cols * 5, 15)
    score += max(0, schema_score)

    # --- 2. SQL Syntax Validity (Max 30 points) ---
    syntax_score = 0
    if os.path.exists(db_path):
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            # EXPLAIN checks query structure and checks that tables/columns actually exist
            cursor.execute(f"EXPLAIN {sql}")
            syntax_score = 30
        except Exception:
            # Query is syntactically invalid or refers to non-existent schema elements
            syntax_score = 5
        finally:
            conn.close()
    else:
        # If DB doesn't exist, perform basic syntax checks (like starting with SELECT)
        if sql_upper.startswith("SELECT") or sql_upper.startswith("WITH"):
            syntax_score = 25
        else:
            syntax_score = 5
            
    score += syntax_score

    # --- 3. Intent Alignment (Max 30 points) ---
    intent_score = 0
    q_lower = question.lower()
    
    # Check mapping between NL intents and SQL operations
    # Match 1: Average
    if any(word in q_lower for word in ["average", "avg", "mean"]):
        if "avg" in sql_tokens:
            intent_score += 10
    else:
        # If average is NOT requested and not in SQL, or if we didn't miss it
        if "avg" not in sql_tokens:
            intent_score += 5
            
    # Match 2: Sum/Total
    if any(word in q_lower for word in ["total", "sum", "revenue", "sales"]):
        if "sum" in sql_tokens or "sales" in sql_tokens:
            intent_score += 10
    else:
        if "sum" not in sql_tokens:
            intent_score += 5
            
    # Match 3: Highest/Top/Rank
    if any(word in q_lower for word in ["highest", "top", "max", "maximum", "best"]):
        if "max" in sql_tokens or "desc" in sql_tokens:
            intent_score += 10
    else:
        intent_score += 5
        
    score += min(intent_score, 30)

    # Final sanity boundaries
    return min(max(score, 0), 100)

if __name__ == "__main__":
    # Test cases
    print("Testing confidence_score.py...")
    test_cases = [
        ("Total sales by region", "SELECT region, SUM(sales) FROM sales GROUP BY region ORDER BY SUM(sales) DESC;"),
        ("Average sales value", "SELECT AVG(sales) FROM sales;"),
        ("Highest selling product", "SELECT product, SUM(sales) FROM sales GROUP BY product ORDER BY SUM(sales) DESC LIMIT 1;"),
        ("Tell me about region sales", "DROP TABLE sales;") # Dangerous SQL
    ]
    for q, s in test_cases:
        score = calculate_confidence(q, s)
        print(f"Question: '{q}'\nSQL: '{s}'\nConfidence Score: {score}/100\n" + "-"*40)

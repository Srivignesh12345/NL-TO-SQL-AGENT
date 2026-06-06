import requests
import re

OLLAMA_URL = "http://localhost:11434"

def get_fallback_explanation(sql: str) -> str:
    """
    Provides a high-quality template-based explanation of common SQL structures.
    Used when Ollama is unavailable.
    """
    sql_clean = re.sub(r"\s+", " ", sql).strip().lower()
    
    # 1. Match example query 1: total sales by region
    if "group by region" in sql_clean and "sum(sales)" in sql_clean:
        return "This query groups the sales data by region and calculates the total revenue for each, ordered from highest to lowest."
        
    # 2. Match example query 2: highest selling product
    if "group by product" in sql_clean and "sum(sales)" in sql_clean and "limit 1" in sql_clean:
        return "This query aggregates sales revenue per product and identifies the single highest-selling product by total revenue."
        
    # 3. Match example query 3: average sales
    if "avg(sales)" in sql_clean or "avg(total_amount)" in sql_clean:
        return "This query calculates the average sales transaction value across all recorded orders."
        
    # 4. Match example query 4: monthly sales trend
    if ("substr" in sql_clean or "strftime" in sql_clean) and "group by" in sql_clean and "date" in sql_clean:
        return "This query groups sales revenue chronologically by month to show the overall sales trend over time."
        
    # 5. Match example query 5: top 5 products by revenue
    if "group by product" in sql_clean and "sum(sales)" in sql_clean and "limit 5" in sql_clean:
        return "This query calculates the total revenue for each product and retrieves the top 5 products ordered by performance."

    # General fallback rule engine
    explanation = "This query retrieves records from the database."
    aggregates = []
    groups = []
    
    if "sum(sales)" in sql_clean:
        aggregates.append("total sales revenue")
    if "avg(sales)" in sql_clean:
        aggregates.append("average transaction value")
    if "count(" in sql_clean:
        aggregates.append("total number of transactions")
        
    if "group by" in sql_clean:
        # Try to find what it groups by
        group_match = re.search(r"group by\s+(\w+)", sql_clean)
        if group_match:
            groups.append(group_match.group(1))
            
    if aggregates and groups:
        explanation = f"This query calculates the {' and '.join(aggregates)} grouped by {', '.join(groups)}."
    elif aggregates:
        explanation = f"This query calculates the {' and '.join(aggregates)} across the dataset."
    elif groups:
        explanation = f"This query lists data grouped by {', '.join(groups)}."
        
    if "order by" in sql_clean:
        explanation += " The results are sorted for better readability."
    if "limit" in sql_clean:
        limit_match = re.search(r"limit\s+(\d+)", sql_clean)
        if limit_match:
            explanation += f" It returns only the top {limit_match.group(1)} records."
            
    return explanation

def explain_sql(sql: str, force_fallback: bool = False) -> str:
    """
    Generates a plain-English explanation for an SQL query.
    Tries local Ollama llama3.2; falls back to template explanation if unreachable.
    """
    if force_fallback:
        return get_fallback_explanation(sql)
        
    # Check Ollama status
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=1)
        if response.status_code != 200:
            return get_fallback_explanation(sql)
    except Exception:
        return get_fallback_explanation(sql)
        
    prompt = f"""You are a database analyst explaining query logic to business users. 
Explain what this SQL query does in plain, concise English. 
Describe what fields it retrieves, what calculations/aggregates it performs, and any filtering or sorting applied.
Keep it strictly under two sentences. Do NOT include technical jargon like 'SELECT statement' or 'GROUP BY clause' directly, explain it conceptually.

SQL Query:
{sql}
"""

    payload = {
        "model": "llama3.2",
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.2
        }
    }
    
    try:
        response = requests.post(f"{OLLAMA_URL}/api/generate", json=payload, timeout=8)
        if response.status_code == 200:
            explanation = response.json().get("response", "").strip()
            if explanation:
                return explanation
        return get_fallback_explanation(sql)
    except Exception:
        return get_fallback_explanation(sql)

if __name__ == "__main__":
    # Test cases
    print("Testing explanation_generator.py...")
    test_queries = [
        "SELECT region, SUM(sales) FROM sales GROUP BY region ORDER BY SUM(sales) DESC;",
        "SELECT AVG(sales) FROM sales;",
        "SELECT product, SUM(sales) FROM sales GROUP BY product ORDER BY SUM(sales) DESC LIMIT 5;"
    ]
    for q in test_queries:
        print(f"SQL: {q}")
        print(f"Explanation (Fallback): {explain_sql(q, force_fallback=True)}")
        print("-" * 40)

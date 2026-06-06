import requests
import json
import re

OLLAMA_URL = "http://localhost:11434"

def check_ollama_status():
    """
    Checks if Ollama is running and if the llama3.2 model is pulled.
    Returns (is_running, has_model, list_of_models)
    """
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=2)
        if response.status_code == 200:
            models_data = response.json().get("models", [])
            models = [m.get("name") for m in models_data if m.get("name")]
            # Check if llama3.2 (or any version of it, e.g. llama3.2:latest) is pulled
            has_model = any("llama3.2" in m.lower() for m in models)
            return True, has_model, models
        return False, False, []
    except Exception:
        return False, False, []

def get_fallback_sql(question):
    """
    Rule-based fallback SQL generator for both retail_sales and sales tables.
    """
    q = question.lower().strip()

    # ── retail_sales queries ────────────────────────────────────────────────
    if "total revenue by category" in q or ("revenue" in q and "category" in q):
        return "SELECT product_category, SUM(total_amount) AS total_revenue FROM retail_sales GROUP BY product_category ORDER BY total_revenue DESC;"

    if "top 5 customers" in q or "highest spending customer" in q:
        return "SELECT customer_id, SUM(total_amount) AS total_spent FROM retail_sales GROUP BY customer_id ORDER BY total_spent DESC LIMIT 5;"

    if "revenue by gender" in q or ("gender" in q and "revenue" in q):
        return "SELECT gender, SUM(total_amount) AS total_revenue FROM retail_sales GROUP BY gender ORDER BY total_revenue DESC;"

    if "monthly revenue" in q or ("monthly" in q and "retail" in q):
        return "SELECT SUBSTR(date, 1, 7) AS month, SUM(total_amount) AS total_revenue FROM retail_sales GROUP BY month ORDER BY month;"

    if "average age" in q:
        return "SELECT product_category, ROUND(AVG(age), 1) AS avg_age FROM retail_sales GROUP BY product_category ORDER BY avg_age DESC;"

    if "total transactions" in q or "number of transactions" in q:
        return "SELECT product_category, COUNT(*) AS total_transactions FROM retail_sales GROUP BY product_category ORDER BY total_transactions DESC;"

    if "best selling category" in q or "top category" in q:
        return "SELECT product_category, SUM(quantity) AS total_quantity FROM retail_sales GROUP BY product_category ORDER BY total_quantity DESC LIMIT 1;"

    if "average order value" in q or "average transaction" in q:
        return "SELECT ROUND(AVG(total_amount), 2) AS avg_order_value FROM retail_sales;"

    if "retail" in q or "customer" in q or "transaction" in q or "product_category" in q or "product category" in q:
        return "SELECT product_category, SUM(total_amount) AS total_revenue FROM retail_sales GROUP BY product_category ORDER BY total_revenue DESC;"

    # ── legacy sales queries ────────────────────────────────────────────────
    if "total sales by region" in q or ("sales" in q and "region" in q and "by" in q):
        return "SELECT region, SUM(sales) AS total_sales FROM sales GROUP BY region ORDER BY total_sales DESC;"

    if any(p in q for p in ["highest selling product", "top selling product", "best selling product"]):
        return "SELECT product, SUM(sales) AS total_sales FROM sales GROUP BY product ORDER BY total_sales DESC LIMIT 1;"

    if any(p in q for p in ["average sales", "avg sales", "mean sales"]):
        return "SELECT AVG(sales) AS average_sales FROM sales;"

    if any(p in q for p in ["monthly sales", "sales trend", "sales over time", "sales by month"]):
        return "SELECT SUBSTR(date, 1, 7) AS month, SUM(sales) AS total_sales FROM sales GROUP BY month ORDER BY month;"

    if any(p in q for p in ["top 5 products", "top five products", "best 5 products"]):
        return "SELECT product, SUM(sales) AS total_sales FROM sales GROUP BY product ORDER BY total_sales DESC LIMIT 5;"

    if "category" in q:
        return "SELECT category, SUM(sales) AS total_sales FROM sales GROUP BY category ORDER BY total_sales DESC;"
    if "product" in q:
        return "SELECT product, SUM(sales) AS total_sales FROM sales GROUP BY product ORDER BY total_sales DESC;"
    if "region" in q:
        return "SELECT region, SUM(sales) AS total_sales FROM sales GROUP BY region ORDER BY total_sales DESC;"

    # Default
    return "SELECT * FROM retail_sales LIMIT 10;"

def clean_sql(sql_output):
    """
    Cleanses the LLM's response to extract raw SQL, stripping markdown block tags, 
    comments, and leading/trailing whitespace.
    """
    if not sql_output:
        return ""
        
    # Extract from markdown code blocks if present
    markdown_match = re.search(r"```(?:sql)?\s*(.*?)\s*```", sql_output, re.DOTALL | re.IGNORECASE)
    if markdown_match:
        sql = markdown_match.group(1)
    else:
        sql = sql_output
        
    # Remove leading/trailing whitespaces, single-line SQL comments, or block comments if LLM added them
    sql = sql.strip()
    
    # Remove leading/trailing quote characters
    if sql.startswith('"') and sql.endswith('"'):
        sql = sql[1:-1].strip()
    elif sql.startswith("'") and sql.endswith("'"):
        sql = sql[1:-1].strip()
        
    # Strip inline comments
    sql = re.sub(r"^--.*$", "", sql, flags=re.MULTILINE)
    
    return sql.strip()

def generate_sql(question, schema, force_fallback=False):
    """
    Generates an SQL query from a natural language question.
    Attempts Ollama first; if unreachable or forced, falls back to rule-based generation.
    """
    if force_fallback:
        print("Forcing fallback mode for SQL generation.")
        return get_fallback_sql(question)
        
    is_running, has_model, _ = check_ollama_status()
    
    if not is_running or not has_model:
        print("Ollama is not running or llama3.2 is not available. Using rule-based fallback.")
        return get_fallback_sql(question)
        
    prompt = f"""You are a SQLite database expert. Translate the user's natural language question into a single valid SQLite query.

Database Schema:
{schema}

User Question:
{question}

Strict Prompt Rules:
1. ONLY use the tables and columns mentioned in the schema above.
2. Return ONLY the raw SQL query.
3. Do NOT include any explanations, conversational words, markdown tags (like ```sql), or other text.
4. If you need to group by dates or months, remember SQLite does not support MONTH() or YEAR(). Use SUBSTR(date, 1, 7) for 'YYYY-MM' formatting.
"""

    payload = {
        "model": "llama3.2",
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.1
        }
    }
    
    try:
        response = requests.post(f"{OLLAMA_URL}/api/generate", json=payload, timeout=10)
        if response.status_code == 200:
            raw_response = response.json().get("response", "")
            cleaned = clean_sql(raw_response)
            if cleaned:
                return cleaned
            
        print(f"Ollama returned unexpected response (status code {response.status_code}). Using fallback.")
        return get_fallback_sql(question)
    except Exception as e:
        print(f"Ollama generation failed: {e}. Using fallback.")
        return get_fallback_sql(question)

if __name__ == "__main__":
    # Quick module test
    test_schema = "Table: sales\nColumns:\n  - order_id (INTEGER)\n  - product (TEXT)\n  - category (TEXT)\n  - region (TEXT)\n  - sales (REAL)\n  - date (TEXT)"
    print("Ollama status:", check_ollama_status())
    print("Testing generate_sql (Fallback Mode)...")
    sql = generate_sql("Total sales by region", test_schema, force_fallback=True)
    print("Generated SQL:", sql)

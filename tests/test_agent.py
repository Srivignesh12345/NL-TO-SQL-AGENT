import os
import sqlite3
import pandas as pd
import pytest

from agent.schema_tool import get_schema
from agent.sql_generator import get_fallback_sql, clean_sql
from agent.validator import validate_sql
from agent.sql_executor import execute_sql
from agent.chart_generator import create_chart
from agent.explanation_generator import get_fallback_explanation
from agent.confidence_score import calculate_confidence
from agent.insight_generator import generate_additional_insights
from agent.report_generator import generate_report

TEST_DB_PATH = "database/test_sales.db"

# ── Fixtures ──────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    os.makedirs(os.path.dirname(TEST_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(TEST_DB_PATH)
    cursor = conn.cursor()

    # Legacy sales table
    cursor.execute("DROP TABLE IF EXISTS sales")
    cursor.execute("""
        CREATE TABLE sales (
            order_id INTEGER PRIMARY KEY,
            product  TEXT,
            category TEXT,
            region   TEXT,
            sales    REAL,
            date     TEXT
        )
    """)
    cursor.executemany(
        "INSERT INTO sales VALUES (?,?,?,?,?,?)",
        [
            (1, "Laptop",   "Electronics", "North", 1200.0, "2024-01-15"),
            (2, "Smartphone","Electronics","South",  800.0, "2024-01-18"),
            (3, "Headphones","Electronics","East",   150.0, "2024-01-20"),
        ]
    )

    # Retail sales table
    cursor.execute("DROP TABLE IF EXISTS retail_sales")
    cursor.execute("""
        CREATE TABLE retail_sales (
            transaction_id   INTEGER PRIMARY KEY,
            date             TEXT,
            customer_id      TEXT,
            gender           TEXT,
            age              INTEGER,
            product_category TEXT,
            quantity         INTEGER,
            price_per_unit   REAL,
            total_amount     REAL
        )
    """)
    cursor.executemany(
        "INSERT INTO retail_sales VALUES (?,?,?,?,?,?,?,?,?)",
        [
            (1, "2023-01-10", "CUST001", "Male",   34, "Beauty",      3,  50.0,  150.0),
            (2, "2023-02-20", "CUST002", "Female", 26, "Clothing",    2, 500.0, 1000.0),
            (3, "2023-03-15", "CUST003", "Male",   50, "Electronics", 1,  30.0,   30.0),
            (4, "2023-04-05", "CUST004", "Female", 37, "Beauty",      4, 300.0, 1200.0),
            (5, "2023-05-22", "CUST005", "Male",   29, "Electronics", 2, 500.0, 1000.0),
        ]
    )

    conn.commit()
    conn.close()
    yield
    if os.path.exists(TEST_DB_PATH):
        os.remove(TEST_DB_PATH)


# ── Schema ────────────────────────────────────────────────────────────────────
class TestSchema:
    def test_reads_sales_table(self):
        schema = get_schema(TEST_DB_PATH)
        assert "Table: sales" in schema
        assert "product" in schema

    def test_reads_retail_sales_table(self):
        schema = get_schema(TEST_DB_PATH)
        assert "Table: retail_sales" in schema
        assert "product_category" in schema
        assert "total_amount" in schema
        assert "gender" in schema

    def test_missing_db_raises(self):
        with pytest.raises(FileNotFoundError):
            get_schema("database/nonexistent.db")


# ── Validator ─────────────────────────────────────────────────────────────────
class TestValidator:
    def test_valid_select(self):
        assert validate_sql("SELECT * FROM retail_sales") is True

    def test_valid_with_cte(self):
        assert validate_sql("WITH t AS (SELECT * FROM retail_sales) SELECT * FROM t") is True

    def test_alter_as_value_is_safe(self):
        assert validate_sql("SELECT * FROM sales WHERE product = 'ALTER'") is True

    def test_blocks_drop(self):
        assert validate_sql("DROP TABLE retail_sales") is False

    def test_blocks_delete(self):
        assert validate_sql("DELETE FROM retail_sales") is False

    def test_blocks_insert(self):
        assert validate_sql("INSERT INTO retail_sales VALUES(1,2,3,4,5,6,7,8,9)") is False

    def test_blocks_stacked_queries(self):
        assert validate_sql("SELECT * FROM retail_sales; DROP TABLE retail_sales") is False

    def test_blocks_empty(self):
        assert validate_sql("") is False


# ── SQL Executor ──────────────────────────────────────────────────────────────
class TestExecutor:
    def test_retail_sales_group_by(self):
        df = execute_sql(
            "SELECT product_category, SUM(total_amount) AS revenue FROM retail_sales GROUP BY product_category",
            TEST_DB_PATH
        )
        assert isinstance(df, pd.DataFrame)
        assert "product_category" in df.columns
        assert "revenue" in df.columns
        assert len(df) == 3  # Beauty, Clothing, Electronics

    def test_legacy_sales_query(self):
        df = execute_sql(
            "SELECT region, SUM(sales) AS total FROM sales GROUP BY region",
            TEST_DB_PATH
        )
        assert len(df) == 3
        assert "region" in df.columns

    def test_returns_empty_for_no_match(self):
        df = execute_sql("SELECT * FROM retail_sales WHERE gender = 'Unknown'", TEST_DB_PATH)
        assert df.empty


# ── Fallback SQL Generator ────────────────────────────────────────────────────
class TestFallbackSQL:
    # retail_sales queries
    def test_revenue_by_category(self):
        sql = get_fallback_sql("Total revenue by category")
        assert "retail_sales" in sql.lower()
        assert "product_category" in sql.lower()

    def test_revenue_by_gender(self):
        sql = get_fallback_sql("Revenue by gender")
        assert "gender" in sql.lower()

    def test_top_customers(self):
        sql = get_fallback_sql("Top 5 customers by spending")
        assert "customer_id" in sql.lower()
        assert "limit 5" in sql.lower()

    def test_monthly_revenue(self):
        sql = get_fallback_sql("Monthly revenue trend")
        assert "substr" in sql.lower()
        assert "retail_sales" in sql.lower()

    def test_best_selling_category(self):
        sql = get_fallback_sql("Best selling category by quantity")
        assert "quantity" in sql.lower()

    def test_average_order_value(self):
        sql = get_fallback_sql("Average order value")
        assert "avg" in sql.lower()

    # legacy sales queries
    def test_total_sales_by_region(self):
        sql = get_fallback_sql("Total sales by region")
        assert "region" in sql.lower()
        assert "group by" in sql.lower()

    def test_top_5_products(self):
        sql = get_fallback_sql("Top 5 products by revenue")
        assert "limit 5" in sql.lower()

    def test_average_sales(self):
        sql = get_fallback_sql("Average sales")
        assert "avg" in sql.lower()


# ── clean_sql ─────────────────────────────────────────────────────────────────
class TestCleanSQL:
    def test_strips_markdown_block(self):
        assert clean_sql("```sql\nSELECT * FROM sales\n```") == "SELECT * FROM sales"

    def test_strips_whitespace(self):
        assert clean_sql("  SELECT 1  ") == "SELECT 1"

    def test_empty_returns_empty(self):
        assert clean_sql("") == ""


# ── Chart Generator ───────────────────────────────────────────────────────────
class TestChartGenerator:
    def test_bar_chart(self):
        df = pd.DataFrame({"product_category": ["Beauty", "Clothing", "Electronics"], "revenue": [1350.0, 1000.0, 1030.0]})
        assert create_chart(df) is not None

    def test_line_chart_on_date_column(self):
        df = pd.DataFrame({"month": ["2023-01", "2023-02", "2023-03"], "total_amount": [150.0, 1000.0, 30.0]})
        fig = create_chart(df)
        assert fig is not None

    def test_pie_chart_on_small_cardinality(self):
        df = pd.DataFrame({"gender": ["Male", "Female"], "revenue": [1180.0, 1200.0]})
        fig = create_chart(df)
        assert fig is not None

    def test_returns_none_for_single_column(self):
        assert create_chart(pd.DataFrame({"gender": ["Male"]})) is None

    def test_returns_none_for_empty(self):
        assert create_chart(pd.DataFrame()) is None


# ── Explanation Generator ─────────────────────────────────────────────────────
class TestExplanation:
    def test_avg_explanation(self):
        exp = get_fallback_explanation("SELECT AVG(total_amount) FROM retail_sales;")
        assert "average" in exp.lower()

    def test_group_by_explanation(self):
        exp = get_fallback_explanation(
            "SELECT product_category, SUM(total_amount) FROM retail_sales GROUP BY product_category;"
        )
        assert len(exp) > 0

    def test_limit_mentioned(self):
        exp = get_fallback_explanation(
            "SELECT customer_id, SUM(total_amount) FROM retail_sales GROUP BY customer_id ORDER BY SUM(total_amount) DESC LIMIT 5;"
        )
        assert "5" in exp


# ── Confidence Score ──────────────────────────────────────────────────────────
class TestConfidenceScore:
    def test_high_score_for_valid_retail_query(self):
        sql = "SELECT product_category, SUM(total_amount) AS revenue FROM retail_sales GROUP BY product_category;"
        score = calculate_confidence("Total revenue by category", sql, TEST_DB_PATH)
        assert score > 60

    def test_high_score_for_valid_sales_query(self):
        sql = "SELECT region, SUM(sales) FROM sales GROUP BY region ORDER BY SUM(sales) DESC;"
        score = calculate_confidence("Total sales by region", sql, TEST_DB_PATH)
        assert score > 70

    def test_zero_for_dangerous_sql(self):
        assert calculate_confidence("Drop everything", "DROP TABLE retail_sales;", TEST_DB_PATH) == 0

    def test_score_within_bounds(self):
        sql = "SELECT * FROM retail_sales LIMIT 10;"
        score = calculate_confidence("Show me data", sql, TEST_DB_PATH)
        assert 0 <= score <= 100


# ── Insight Generator ─────────────────────────────────────────────────────────
class TestInsightGenerator:
    def test_returns_list(self):
        df = pd.DataFrame({"product_category": ["Beauty", "Clothing", "Electronics"], "revenue": [1350.0, 1000.0, 1030.0]})
        insights = generate_additional_insights(df, "Total revenue by category", TEST_DB_PATH)
        assert isinstance(insights, list)

    def test_has_insights(self):
        df = pd.DataFrame({"product_category": ["Beauty", "Clothing", "Electronics"], "revenue": [1350.0, 1000.0, 1030.0]})
        insights = generate_additional_insights(df, "Total revenue by category", TEST_DB_PATH)
        assert len(insights) > 0

    def test_top_performer_mentioned(self):
        df = pd.DataFrame({"product_category": ["Beauty", "Clothing"], "revenue": [1350.0, 500.0]})
        insights = generate_additional_insights(df, "Revenue by category", TEST_DB_PATH)
        assert any("Beauty" in i for i in insights)

    def test_empty_df_returns_empty(self):
        assert generate_additional_insights(pd.DataFrame(), "test", TEST_DB_PATH) == []


# ── Report Generator ──────────────────────────────────────────────────────────
class TestReportGenerator:
    def test_report_contains_question(self):
        df = pd.DataFrame({"product_category": ["Beauty"], "revenue": [1350.0]})
        report = generate_report("Total revenue by category", "SELECT ...", "Explanation here.", 85, df, [])
        assert "Total revenue by category" in report

    def test_report_contains_sql(self):
        df = pd.DataFrame({"product_category": ["Beauty"], "revenue": [1350.0]})
        report = generate_report("Q", "SELECT product_category FROM retail_sales;", "Exp.", 90, df, [])
        assert "SELECT product_category FROM retail_sales;" in report

    def test_report_contains_confidence(self):
        df = pd.DataFrame({"product_category": ["Beauty"], "revenue": [1350.0]})
        report = generate_report("Q", "SELECT 1;", "Exp.", 75, df, [])
        assert "75%" in report

    def test_report_contains_insights(self):
        df = pd.DataFrame({"product_category": ["Beauty"], "revenue": [1350.0]})
        report = generate_report("Q", "SELECT 1;", "Exp.", 75, df, ["Beauty is top performer."])
        assert "Beauty is top performer." in report

    def test_report_handles_empty_df(self):
        report = generate_report("Q", "SELECT 1;", "Exp.", 50, pd.DataFrame(), [])
        assert "No records returned." in report

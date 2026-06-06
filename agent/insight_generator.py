import pandas as pd
import sqlite3
import os

def generate_additional_insights(results_df: pd.DataFrame, question: str, db_path: str = "database/sales.db") -> list[str]:
    """
    Generates related analytical insights based on the query results and question context.
    Returns a list of insight strings.
    """
    insights = []
    if results_df is None or results_df.empty:
        return insights

    numeric_cols = results_df.select_dtypes(include="number").columns.tolist()
    non_numeric_cols = results_df.select_dtypes(exclude="number").columns.tolist()

    if not numeric_cols:
        return insights

    val_col = numeric_cols[0]
    total = results_df[val_col].sum()

    # Insight 1: Top performer
    if non_numeric_cols and len(results_df) > 1:
        top_row = results_df.loc[results_df[val_col].idxmax()]
        label_col = non_numeric_cols[0]
        top_label = top_row[label_col]
        top_val = top_row[val_col]
        insights.append(f"🏆 **{top_label}** is the top performer with **{top_val:,.2f}** in {val_col.replace('_', ' ')}.")

    # Insight 2: Contribution % of top item
    if total > 0 and non_numeric_cols and len(results_df) > 1:
        top_val = results_df[val_col].max()
        pct = (top_val / total) * 100
        top_label = results_df.loc[results_df[val_col].idxmax(), non_numeric_cols[0]]
        insights.append(f"📊 **{top_label}** contributes **{pct:.1f}%** of the total {val_col.replace('_', ' ')}.")

    # Insight 3: Bottom performer
    if non_numeric_cols and len(results_df) > 1:
        bottom_row = results_df.loc[results_df[val_col].idxmin()]
        bottom_label = bottom_row[non_numeric_cols[0]]
        bottom_val = bottom_row[val_col]
        insights.append(f"📉 **{bottom_label}** has the lowest value with **{bottom_val:,.2f}**.")

    # Insight 4: Average of result set
    if len(results_df) > 1:
        avg_val = results_df[val_col].mean()
        insights.append(f"📐 The average {val_col.replace('_', ' ')} across all records is **{avg_val:,.2f}**.")

    # Insight 5: Cross-query — total sales from DB for context
    try:
        if os.path.exists(db_path):
            conn = sqlite3.connect(db_path)
            grand_total = pd.read_sql_query("SELECT SUM(sales) AS total FROM sales;", conn).iloc[0]["total"]
            conn.close()
            if grand_total and total > 0 and abs(total - grand_total) > 0.01:
                overall_pct = (total / grand_total) * 100
                insights.append(f"🗄️ This result set represents **{overall_pct:.1f}%** of overall total sales in the database.")
    except Exception:
        pass

    return insights

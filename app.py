import streamlit as st
import pandas as pd
import os
import sqlite3

from agent.schema_tool import get_schema
from agent.sql_generator import generate_sql, check_ollama_status
from agent.validator import validate_sql
from agent.sql_executor import execute_sql
from agent.chart_generator import create_chart
from agent.explanation_generator import explain_sql
from agent.confidence_score import calculate_confidence
from agent.insight_generator import generate_additional_insights
from agent.report_generator import generate_report

DB_PATH = "database/sales.db"

# Auto-initialize database if missing
if not os.path.exists(DB_PATH):
    try:
        from create_db import init_db
        init_db()
    except Exception as e:
        st.error(f"Failed to auto-initialize database: {e}")

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="NL-To-SQL Analytics Agent",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── Styles ───────────────────────────────────────────────────────────────────
st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@400;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');
    html, body, [class*="css"] { font-family: 'Plus Jakarta Sans', sans-serif; }
    h1, h2, h3 { font-family: 'Outfit', sans-serif; font-weight: 700; }

    .metric-card {
        background: linear-gradient(135deg, #F8FAFC 0%, #F1F5F9 100%);
        border: 1px solid #E2E8F0; border-radius: 16px; padding: 1.25rem;
        box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.05); margin-bottom: 1rem;
    }
    .metric-header {
        font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.05em;
        color: #64748B; font-weight: 600; margin-bottom: 0.25rem;
    }
    .metric-value { font-size: 2rem; font-weight: 700; color: #0F172A; font-family: 'Outfit', sans-serif; }

    .badge-status { padding: 4px 10px; border-radius: 9999px; font-size: 0.75rem; font-weight: 700; display: inline-block; }
    .badge-online  { background-color: #DCFCE7; color: #15803D; border: 1px solid #BBF7D0; }
    .badge-offline { background-color: #FEE2E2; color: #B91C1C; border: 1px solid #FECACA; }

    .validation-box {
        background: #F0FDF4; border: 1px solid #BBF7D0; border-radius: 12px;
        padding: 1rem 1.25rem; margin: 0.5rem 0;
    }
    .validation-item { font-size: 0.9rem; color: #166534; margin: 0.2rem 0; }

    .insight-box {
        background: linear-gradient(135deg, #EFF6FF, #F0F9FF);
        border: 1px solid #BFDBFE; border-radius: 12px; padding: 1rem 1.25rem; margin-top: 0.5rem;
    }
    .insight-item { font-size: 0.9rem; color: #1E3A5F; margin: 0.4rem 0; line-height: 1.5; }

    .history-item {
        background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px;
        padding: 0.5rem 0.75rem; margin: 0.3rem 0; font-size: 0.85rem; color: #334155;
        cursor: pointer;
    }
    .welcome-hero {
        background: linear-gradient(135deg, #1E3A8A 0%, #1D4ED8 50%, #2563EB 100%);
        border-radius: 20px; padding: 2.5rem 2rem; text-align: center; margin-bottom: 1.5rem;
        color: white;
    }
    .welcome-hero h1 { color: white !important; font-size: 2.2rem; margin-bottom: 0.5rem; }
    .welcome-hero p  { color: #BFDBFE; font-size: 1rem; margin: 0; }
    </style>
""", unsafe_allow_html=True)

SAVED_QUERIES_PATH = "saved_queries.json"

def load_saved_queries():
    if os.path.exists(SAVED_QUERIES_PATH):
        import json
        with open(SAVED_QUERIES_PATH, "r") as f:
            return json.load(f)
    return []

def save_query(question, sql, confidence):
    import json
    from datetime import datetime
    queries = load_saved_queries()
    # Avoid exact duplicates
    if not any(q["question"] == question and q["sql"] == sql for q in queries):
        queries.append({
            "question"  : question,
            "sql"       : sql,
            "confidence": confidence,
            "saved_at"  : datetime.now().strftime("%Y-%m-%d %H:%M")
        })
        with open(SAVED_QUERIES_PATH, "w") as f:
            json.dump(queries, f, indent=2)
    return queries

# ── Session state init ────────────────────────────────────────────────────────
if "query_history" not in st.session_state:
    st.session_state.query_history = []
if "last_result" not in st.session_state:
    st.session_state.last_result = None
if "load_saved_question" not in st.session_state:
    st.session_state.load_saved_question = ""

# ── SIDEBAR ───────────────────────────────────────────────────────────────────
st.sidebar.image("https://img.icons8.com/color/96/database.png", width=64)
st.sidebar.header("Agent Control Center")

try:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM retail_sales;")
    retail_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM sales;")
    sales_count = cursor.fetchone()[0]
    conn.close()
    st.sidebar.markdown(f"""**Connected Database:** `sales.db`
* `retail_sales` — **{retail_count}** rows
* `sales` — **{sales_count}** rows""")
except Exception:
    st.sidebar.markdown("**Connected Database:** `sales.db` (Empty/Offline)")

st.sidebar.markdown("---")

ollama_online, has_model, _ = check_ollama_status()
if ollama_online and has_model:
    st.sidebar.markdown('**AI Model Status:** <span class="badge-status badge-online">🟢 Ollama Online</span>', unsafe_allow_html=True)
    st.sidebar.info("Model `llama3.2` is loaded and ready.")
    force_fallback = False
elif ollama_online and not has_model:
    st.sidebar.markdown('**AI Model Status:** <span class="badge-status badge-offline">🔴 Model Missing</span>', unsafe_allow_html=True)
    st.sidebar.warning("Ollama running but `llama3.2` not pulled. Using fallback.")
    force_fallback = True
else:
    st.sidebar.markdown('**AI Model Status:** <span class="badge-status badge-offline">🔴 Ollama Offline</span>', unsafe_allow_html=True)
    st.sidebar.warning("Ollama unreachable. Running in rule-based fallback mode.")
    force_fallback = True

force_fallback = st.sidebar.checkbox("Force Fallback/Mock Mode", value=force_fallback,
    help="Skip Ollama and use rule-based SQL generation.")

st.sidebar.markdown("---")
st.sidebar.subheader("💡 Example Queries")
example_questions = [
    "Select an example question...",
    "Total revenue by category",
    "Revenue by gender",
    "Top 5 customers by spending",
    "Monthly revenue trend",
    "Best selling category by quantity",
    "Average order value",
    "Total sales by region",
    "Monthly sales trend",
    "Top 5 products by revenue",
]
selected_example = st.sidebar.selectbox("Choose a sample to test:", example_questions)

st.sidebar.markdown("---")

# Query history in sidebar
if st.session_state.query_history:
    st.sidebar.subheader("🕘 Recent Queries")
    for i, q in enumerate(reversed(st.session_state.query_history[-5:]), 1):
        st.sidebar.markdown(f'<div class="history-item">{i}. {q}</div>', unsafe_allow_html=True)

# Saved queries in sidebar
st.sidebar.markdown("---")
st.sidebar.subheader("💾 Saved Queries")
saved_queries = load_saved_queries()
if saved_queries:
    for i, sq in enumerate(reversed(saved_queries[-5:])):
        col_sq, col_del = st.sidebar.columns([4, 1])
        with col_sq:
            if st.button(f"📌 {sq['question'][:28]}.." if len(sq['question']) > 28 else f"📌 {sq['question']}",
                         key=f"load_sq_{i}", use_container_width=True):
                st.session_state.load_saved_question = sq["question"]
                st.rerun()
        with col_del:
            if st.button("✕", key=f"del_sq_{i}"):
                import json
                all_saved = load_saved_queries()
                # Remove by matching question + sql
                all_saved = [q for q in all_saved if not (q["question"] == sq["question"] and q["sql"] == sq["sql"])]
                with open(SAVED_QUERIES_PATH, "w") as f:
                    json.dump(all_saved, f, indent=2)
                st.rerun()
else:
    st.sidebar.caption("No saved queries yet.")

if st.sidebar.button("Clear Dashboard", use_container_width=True):
    st.session_state.clear()
    st.rerun()

# ── WELCOME HERO ──────────────────────────────────────────────────────────────
st.markdown("""
    <div class="welcome-hero">
        <h1>📊 NL-to-SQL Analytics Agent</h1>
        <p>Ask your business questions in plain English — get instant SQL, data tables, charts, and AI insights.</p>
    </div>
""", unsafe_allow_html=True)

# ── INPUT ─────────────────────────────────────────────────────────────────────
# Priority: loaded saved query > selected example > empty
if st.session_state.load_saved_question:
    query_val = st.session_state.load_saved_question
    st.session_state.load_saved_question = ""
elif selected_example != "Select an example question...":
    query_val = selected_example
else:
    query_val = ""

question = st.text_input(
    "Enter your question in plain English:",
    value=query_val,
    placeholder="e.g., Which product generated the highest revenue last month?",
    key="user_query"
)

col_btn, _ = st.columns([1, 6])
with col_btn:
    analyze_clicked = st.button("🔍 Analyze Query", type="primary", use_container_width=True)

# ── PIPELINE ──────────────────────────────────────────────────────────────────
if analyze_clicked and question:

    # ── Stage 1: AI Understanding ─────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### 🤖 AI Understanding Stage")
    with st.spinner("Analyzing question... Understanding database schema... Generating SQL..."):

        # Schema
        status_schema = st.status("📂 Reading database schema...")
        try:
            db_schema = get_schema(DB_PATH)
            status_schema.update(label="✅ Database schema loaded.", state="complete")
        except Exception as e:
            status_schema.update(label="❌ Failed to read schema.", state="error")
            st.error(f"Schema error: {e}")
            st.stop()

        # SQL Generation
        status_sql = st.status("🧠 Generating SQL query using AI...")
        try:
            generated_query = generate_sql(question, db_schema, force_fallback=force_fallback)
            status_sql.update(label="✅ SQL query generated.", state="complete")
        except Exception as e:
            status_sql.update(label="❌ SQL generation failed.", state="error")
            st.error(f"SQL generation error: {e}")
            st.stop()

    # ── Stage 2: Generated SQL ────────────────────────────────────────────────
    st.markdown("### 📝 Generated SQL Query")
    st.code(generated_query, language="sql")

    # ── Stage 3: Validation ───────────────────────────────────────────────────
    st.markdown("### 🛡️ Query Validation")
    is_valid = validate_sql(generated_query)
    if not is_valid:
        st.error(f"🚨 Security Alert: Query failed validation and was blocked.\n\n`{generated_query}`")
        st.stop()
    else:
        st.markdown("""
            <div class="validation-box">
                <div class="validation-item">✓ Query Verified — Starts with SELECT/WITH</div>
                <div class="validation-item">✓ Read-only Access Confirmed — No DML/DDL keywords detected</div>
                <div class="validation-item">✓ Safe to Execute — No stacked statements found</div>
            </div>
        """, unsafe_allow_html=True)

    # ── Stage 4: Execution ────────────────────────────────────────────────────
    st.markdown("### ⚙️ Database Execution")
    with st.spinner("Executing query... Fetching records..."):
        status_exec = st.status("🗄️ Executing SQL on SQLite...")
        try:
            results_df = execute_sql(generated_query, DB_PATH)
            status_exec.update(label=f"✅ Query executed — {len(results_df)} record(s) returned.", state="complete")
        except Exception as e:
            status_exec.update(label="❌ Execution failed.", state="error")
            st.error(f"Execution error: {e}")
            st.stop()

    # ── Stage 5: Explanation & Confidence ────────────────────────────────────
    try:
        explanation = explain_sql(generated_query, force_fallback=force_fallback)
        confidence = calculate_confidence(question, generated_query, DB_PATH)
    except Exception:
        explanation = "Unable to generate explanation."
        confidence = 50

    # ── Stage 6: Results ──────────────────────────────────────────────────────
    st.markdown("### 🔍 Analysis Results")
    col1, col2 = st.columns([7, 3])

    with col1:
        st.markdown("**AI-Generated Explanation:**")
        st.info(explanation)

    with col2:
        badge_color = "#22C55E" if confidence >= 80 else ("#EAB308" if confidence >= 50 else "#EF4444")
        st.markdown(f"""
            <div class="metric-card">
                <div class="metric-header">Confidence Score</div>
                <div class="metric-value" style="color: {badge_color};">{confidence}%</div>
                <div style="font-size:0.8rem;color:#64748B;margin-top:0.5rem;">
                    Based on schema alignment, syntax validity, and intent matching.
                </div>
            </div>
        """, unsafe_allow_html=True)

    # ── Stage 7: Data Table ───────────────────────────────────────────────────
    st.markdown("### 📋 Raw Results")
    if results_df.empty:
        st.warning("Query returned no records.")
    else:
        st.dataframe(results_df, use_container_width=True)

    # ── Stage 8: Visualizations ───────────────────────────────────────────────
    if not results_df.empty:
        st.markdown("### 📈 Visualizations")
        fig = create_chart(results_df)
        if fig:
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No chart generated. Needs at least one text column and one numeric column.")

    # ── Stage 9: Additional Insights ─────────────────────────────────────────
    if not results_df.empty:
        insights = generate_additional_insights(results_df, question, DB_PATH)
        if insights:
            st.markdown("### 💡 Additional Analytics")
            insight_html = "".join(f'<div class="insight-item">{i}</div>' for i in insights)
            st.markdown(f'<div class="insight-box">{insight_html}</div>', unsafe_allow_html=True)
        else:
            insights = []

    # ── Stage 10: Export Options ──────────────────────────────────────────────
    st.markdown("### 📤 Export Options")
    exp_col1, exp_col2, exp_col3 = st.columns(3)

    if not results_df.empty:
        with exp_col1:
            csv_data = results_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="📥 Download CSV",
                data=csv_data,
                file_name="query_results.csv",
                mime="text/csv",
                use_container_width=True
            )

        with exp_col2:
            report_text = generate_report(
                question, generated_query, explanation, confidence,
                results_df, insights if not results_df.empty else []
            )
            st.download_button(
                label="📄 Download Report",
                data=report_text.encode("utf-8"),
                file_name="analytics_report.txt",
                mime="text/plain",
                use_container_width=True
            )

        with exp_col3:
            if st.button("💾 Save Query", use_container_width=True):
                save_query(question, generated_query, confidence)
                st.success("Query saved! View it in the sidebar under 💾 Saved Queries.")

    # ── Update history ────────────────────────────────────────────────────────
    if question not in st.session_state.query_history:
        st.session_state.query_history.append(question)

    # ── Stage 11: Query History (main area) ───────────────────────────────────
    if st.session_state.query_history:
        st.markdown("### 🕘 Query History")
        for i, q in enumerate(reversed(st.session_state.query_history), 1):
            st.markdown(f'<div class="history-item">{i}. {q}</div>', unsafe_allow_html=True)

elif analyze_clicked and not question:
    st.warning("Please enter a question or choose an example from the sidebar.")

# NL-To-SQL Analytics Agent

A production-ready AI analytics assistant that enables business users to query databases in plain English. The agent converts natural language questions into secure SQLite queries using a local LLM, validates query safety, runs them against the database, generates natural language explanations of the query, calculates confidence scores, and visualizes the analytical results with Plotly.

---

## 🏗️ Architecture Flow

```
User Input (Plain English)
   ↓
Read SQLite Database Schema (schema_tool.py)
   ↓
Generate SQL using AI (sql_generator.py -> local Ollama llama3.2 or Fallback)
   ↓
Validate Query Safety (validator.py -> SELECT-only whitelist filter)
   ↓
Execute SQL on SQLite (sql_executor.py -> Pandas DataFrame)
   ↓
Generate Analysis Results
   ├─ Plain English Explanation (explanation_generator.py)
   ├─ Confidence Metrics (confidence_score.py)
   └─ Plotly Visualizations (chart_generator.py -> Bar, Line, or Pie)
   ↓
Render Streamlit Dashboard (app.py)
```

For a detailed view of the system components, read the [Architecture Guide](docs/architecture.md).

---

## 🛠️ Tech Stack
- **Frontend Dashboard:** [Streamlit](https://streamlit.io/)
- **Backend Logic:** Python 3.10+
- **Database Engine:** SQLite
- **Local AI Model:** [Ollama](https://ollama.com/) running `llama3.2`
- **Dynamic Visualizations:** Plotly
- **Testing Framework:** Pytest

---

## 💾 Installation & Setup

### 1. Clone/Open the Workspace
Open the project directory in your terminal:
```bash
cd NL-To-SQL-Agent
```

### 2. Install Python Dependencies
Install requirements via `pip`:
```bash
pip install -r requirements.txt
```

### 3. Initialize the SQLite Database
Generate the synthetic sales dataset CSV and create/populate the SQLite database file:
```bash
python create_db.py
```
This reads from `sample_data/sales.csv` and builds `database/sales.db` with 35 transaction rows.

---

## 🚀 Running the Application

### Option A: Run with Local Ollama AI (Recommended)
1. Download and install [Ollama](https://ollama.com/).
2. Pull the lightweight `llama3.2` model in your terminal:
   ```bash
   ollama pull llama3.2
   ```
3. Start the Streamlit application:
   ```bash
   streamlit run app.py
   ```

### Option B: Run in Fallback/Mock Mode (No Ollama Required)
If you don't have Ollama or `llama3.2` downloaded, the application is **designed to work immediately out of the box**!
1. Start the Streamlit application:
   ```bash
   streamlit run app.py
   ```
2. The agent will detect that Ollama is offline and automatically activate its internal **rule-based fallback engine** to answer the sample analytical questions.
3. You can toggle fallback mode at any time using the sidebar checkmark in the dashboard.

---

## 💡 Sample Questions
You can select or type these example queries in the dashboard to test the agent's translation and visualization accuracy:
- **Total sales by region** (Generates a Bar chart)
- **Highest selling product** (Generates a Bar/Pie chart)
- **Average sales** (Displays KPI metric)
- **Monthly sales trend** (Generates a Line chart)
- **Top 5 products by revenue** (Generates a Bar chart)

---

## 🧪 Running Automated Tests
The project contains unit tests validating schema parsing, security filters, execution paths, and Plotly heuristics. Run them using pytest:
```bash
pytest
```

---

## 🛡️ Security Features (SQL Validator)
To ensure database integrity, the validator blocks DML and DDL commands. 
- **Allowed:** `SELECT` queries and CTE expressions starting with `WITH`.
- **Blocked:** `DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `TRUNCATE`, `CREATE`, and `REPLACE` commands.
- Multi-statement queries separated by semicolons (stacked queries) are blocked to prevent SQL Injection.
- Any blocked or unsafe query will show a warning in the UI and automatically assign a **0% Confidence Score**.

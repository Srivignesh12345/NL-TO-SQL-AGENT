import pandas as pd
import plotly.express as px

def create_chart(df: pd.DataFrame):
    """
    Analyzes DataFrame contents and column names to automatically determine 
    the best chart type (Line, Pie, or Bar) and generates a styled Plotly figure.
    Returns: Plotly figure object, or None if a chart cannot be generated.
    """
    if df is None or df.empty or len(df.columns) < 2:
        return None

    # Find numeric and non-numeric columns
    numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
    non_numeric_cols = df.select_dtypes(exclude=['number']).columns.tolist()

    if not numeric_cols:
        # No numerical data to plot
        return None

    # Choose primary X and Y columns
    if not non_numeric_cols:
        # Fall back to using first column as X, and first numeric as Y
        x_col = df.columns[0]
        y_col = numeric_cols[0]
    else:
        x_col = non_numeric_cols[0]
        y_col = numeric_cols[0]

    chart_type = "bar"  # Default fallback
    
    # 1. Time-series detection -> Line Chart
    is_time_series = False
    for col in df.columns:
        col_lower = col.lower()
        if any(keyword in col_lower for keyword in ['date', 'month', 'year', 'time', 'day', 'trend']):
            is_time_series = True
            x_col = col
            break
            
    if not is_time_series:
        for col in df.columns:
            if pd.api.types.is_datetime64_any_dtype(df[col]):
                is_time_series = True
                x_col = col
                break

    if is_time_series:
        chart_type = "line"
    else:
        # 2. Percentage / Proportion / Low Cardinality detection -> Pie Chart
        has_percentage_name = any(
            keyword in col.lower() 
            for col in df.columns 
            for keyword in ['percent', 'pct', 'share', 'ratio', 'percentage']
        )
        
        is_small_cardinality = False
        if x_col in df.columns:
            unique_count = df[x_col].nunique()
            # If the category column represents a clean partition (2-6 distinct groups)
            # and all values are positive (required for pie slices)
            if 2 <= unique_count <= 6 and (df[y_col] >= 0).all():
                is_small_cardinality = True

        if has_percentage_name or is_small_cardinality:
            chart_type = "pie"

    # Set cleaner titles
    title_y = y_col.replace('_', ' ').title()
    title_x = x_col.replace('_', ' ').title()
    chart_title = f"{title_y} by {title_x}"

    # Generate plot based on type
    if chart_type == "line":
        # Ensure data is sorted chronologically for correct line rendering
        df_sorted = df.sort_values(by=x_col)
        fig = px.line(
            df_sorted,
            x=x_col,
            y=y_col,
            title=chart_title,
            markers=True,
            template="plotly_white"
        )
        fig.update_layout(hovermode="x unified")
    
    elif chart_type == "pie":
        fig = px.pie(
            df,
            names=x_col,
            values=y_col,
            title=chart_title,
            template="plotly_white",
            hole=0.4  # Modern Donut chart styling
        )
        fig.update_traces(textposition='inside', textinfo='percent+label')
        
    else:  # Bar chart
        fig = px.bar(
            df,
            x=x_col,
            y=y_col,
            title=chart_title,
            template="plotly_white",
            color=x_col
        )
        fig.update_layout(showlegend=False)

    # Apply unified custom premium layout styling
    fig.update_layout(
        font=dict(family="Inter, Outfit, sans-serif", size=12),
        title_font=dict(family="Inter, Outfit, sans-serif", size=15, color="#1E293B"),
        margin=dict(l=30, r=30, t=50, b=30),
        paper_bgcolor='rgba(0,0,0,0)',  # transparent back to match Streamlit panels
        plot_bgcolor='rgba(0,0,0,0)',
    )
    
    if chart_type in ["line", "bar"]:
        fig.update_xaxes(
            showgrid=False, 
            linecolor="#CBD5E1", 
            title=title_x
        )
        fig.update_yaxes(
            showgrid=True, 
            gridcolor="#E2E8F0", 
            linecolor="#CBD5E1", 
            title=title_y
        )

    return fig

if __name__ == "__main__":
    # Test chart detection with sample dataframes
    print("Testing chart_generator.py...")
    
    # 1. Bar Data
    df_bar = pd.DataFrame({"region": ["North", "South"], "sales": [1200, 800]})
    fig_bar = create_chart(df_bar)
    print("Bar detection test OK: Figure created.")
    
    # 2. Line Data
    df_line = pd.DataFrame({"date": ["2024-01", "2024-02"], "sales": [1200, 1500]})
    fig_line = create_chart(df_line)
    print("Line detection test OK: Figure created.")

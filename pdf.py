from fpdf import FPDF
import plotly.io as pio
import plotly.express as px
import pandas as pd
import tempfile
import os
import time

class PDF(FPDF):
    def header(self):
        self.set_font('Arial', 'B', 12)
        self.cell(0, 10, 'CDR Investigative Analysis Dashboard', 0, 1, 'C')

    def footer(self):
        self.set_y(-15)
        self.set_font('Arial', 'I', 8)
        self.cell(0, 10, f'Page {self.page_no()}', 0, 0, 'C')

def retry_unlink(file_path, retries=3, delay=0.5):
    """Attempt to delete a file with retries to handle Windows file lock issues."""
    for _ in range(retries):
        try:
            os.unlink(file_path)
            return
        except PermissionError:
            time.sleep(delay)
    print(f"Warning: Could not delete temporary file {file_path}")

def is_valid_df(obj, required_cols):
    """True only if obj is a non-empty pandas DataFrame with required columns."""
    return (
        isinstance(obj, pd.DataFrame)
        and not obj.empty
        and all(col in obj.columns for col in required_cols)
    )

def generate_dashboard_pdf(
    tables,
    graph_img,
    map_img,
    activity_hour_chart,
    type_distribution_chart,
    temporal_chart,
    grayscale=False
):
    pdf = PDF()
    pdf.add_page()
    pdf.set_font('Arial', '', 10)

    # Debug prints (helps you find which chart is coming as a string)
    print("[PDF] activity_hour_chart type:", type(activity_hour_chart), "value:", activity_hour_chart)
    print("[PDF] type_distribution_chart type:", type(type_distribution_chart), "value:", type_distribution_chart)
    print("[PDF] temporal_chart type:", type(temporal_chart), "value:", temporal_chart)

    # Add tables
    for title, df in tables.items():
        if isinstance(df, pd.DataFrame) and not df.empty:
            pdf.set_font('Arial', 'B', 12)
            pdf.cell(0, 10, title, 0, 1)
            pdf.set_font('Arial', '', 10)

            col_widths = [max(pdf.get_string_width(str(col)) + 4, 20) for col in df.columns]

            for _, row in df.iterrows():
                for val, width in zip(row, col_widths):
                    pdf.cell(width, 10, str(val)[:30], 1)
                pdf.ln()

            pdf.ln(10)

    # Add charts
    if is_valid_df(activity_hour_chart, ["hour", "Events"]):
        with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as temp_img:
            temp_img_path = temp_img.name

        fig = px.bar(activity_hour_chart, x="hour", y="Events", title="Activity by Hour")
        pio.write_image(fig, temp_img_path)

        pdf.set_font('Arial', 'B', 12)
        pdf.cell(0, 10, "Activity by Hour Chart", 0, 1)
        pdf.image(temp_img_path, w=180)
        pdf.ln(10)

        retry_unlink(temp_img_path)

    if is_valid_df(type_distribution_chart, ["Type", "Count"]):
        with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as temp_img:
            temp_img_path = temp_img.name

        fig = px.pie(type_distribution_chart, names="Type", values="Count", title="Type Distribution")
        fig.update_layout(
            font=dict(color="black", size=20, family="Arial"),
            legend=dict(font=dict(size=18, family="Arial", color="black"))
        )
        fig.update_traces(textfont=dict(size=18, family="Arial", color="black"))

        pio.write_image(fig, temp_img_path)

        pdf.set_font('Arial', 'B', 12)
        pdf.cell(0, 10, "Type Distribution Chart", 0, 1)
        pdf.image(temp_img_path, w=180)
        pdf.ln(10)

        retry_unlink(temp_img_path)

    if is_valid_df(temporal_chart, ["date", "Events"]):
        with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as temp_img:
            temp_img_path = temp_img.name

        fig = px.line(temporal_chart, x="date", y="Events", title="Daily Activity")
        pio.write_image(fig, temp_img_path)

        pdf.set_font('Arial', 'B', 12)
        pdf.cell(0, 10, "Daily Activity Chart", 0, 1)
        pdf.image(temp_img_path, w=180)
        pdf.ln(10)

        retry_unlink(temp_img_path)

    # Add social graph and movement map
    if graph_img and isinstance(graph_img, (str, os.PathLike)) and os.path.exists(graph_img):
        pdf.set_font('Arial', 'B', 12)
        pdf.cell(0, 10, "Social Graph", 0, 1)
        pdf.image(graph_img, w=180)
        pdf.ln(10)
    else:
        pdf.set_font('Arial', 'I', 10)
        pdf.cell(0, 10, "Social Graph: Not available", 0, 1)
        pdf.ln(10)

    if map_img and isinstance(map_img, (str, os.PathLike)) and os.path.exists(map_img):
        pdf.set_font('Arial', 'B', 12)
        pdf.cell(0, 10, "Movement Map", 0, 1)
        pdf.image(map_img, w=180)
        pdf.ln(10)
    else:
        pdf.set_font('Arial', 'I', 10)
        pdf.cell(0, 10, "Movement Map: Not available", 0, 1)
        pdf.ln(10)

    output_path = "cdr_dashboard.pdf"
    pdf.output(output_path)
    return output_path

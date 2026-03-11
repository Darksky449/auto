from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml.ns import qn
from docx.enum.text import WD_UNDERLINE
import os
import time
import math
import pandas as pd
from PIL import Image   # ✅ NEW

# -------------------- UTILS --------------------

def retry_unlink(file_path, retries=3, delay=0.5):
    for _ in range(retries):
        try:
            os.unlink(file_path)
            return
        except PermissionError:
            time.sleep(delay)
    print(f"Warning: Could not delete temporary file {file_path}")

def clean_df_for_docx(df):
    def safe_str(val):
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            return "-"
        if pd.isnull(val):
            return "-"
        sval = str(val)
        if sval.lower() in ['inf', '-inf', 'nan']:
            return "-"
        return sval[:500]
    return df.applymap(safe_str)

def set_global_arial_font(doc):
    style = doc.styles['Normal']
    style.font.name = 'Arial'
    style.font.size = Pt(12)
    style._element.rPr.rFonts.set(qn('w:eastAsia'), 'Arial')
    for paragraph in doc.paragraphs:
        paragraph.style = style
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    paragraph.style = style

def add_bold_underline_heading(doc, text, number):
    heading = doc.add_paragraph()
    run_num = heading.add_run(f"{number}.   ")
    run_num.font.name = 'Arial'
    run_num.font.size = Pt(12)

    run_head = heading.add_run(text)
    run_head.font.name = 'Arial'
    run_head.font.size = Pt(12)
    run_head.bold = True
    run_head.underline = True
    heading.style = doc.styles['Normal']
    heading.paragraph_format.keep_with_next = True
    return heading

# -------------------- FIX FOR BLACK IMAGES --------------------
def ensure_white_background(img_path: str) -> str:
    """
    Ensures image has white background (fixes black image issue in Word).
    Returns safe image path. Now handles JPG output.
    """
    try:
        img = Image.open(img_path)

        # Always convert to RGBA for safety
        img = img.convert("RGBA")

        # Composite with white background
        white_bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        combined = Image.alpha_composite(white_bg, img).convert("RGB")

        safe_path = img_path.replace(".png", "").replace(".jpg", "") + "_whitebg.jpg"  # Save as JPG
        combined.save(safe_path, format="JPEG", quality=95)  # High quality
        return safe_path

    except Exception as e:
        print(f"Image fix failed for {img_path}: {e}")
        return img_path
# -------------------- MAIN DOCX FUNCTION --------------------

def generate_dashboard_docx(
    tables, graph_img, map_img, activity_hour_chart,
    type_distribution_chart, temporal_chart, grayscale=False, a_number=None
):
    doc = Document()
    set_global_arial_font(doc)

    section_number = 1

    # -------- TITLE --------
    from docx.enum.text import WD_COLOR_INDEX

    title = doc.add_paragraph()
    if a_number:
        run = title.add_run(f"CDR ANALYSIS - {a_number}")
    else:
        run = title.add_run("CDR ANALYSIS")

    run.bold = True
    run.font.size = Pt(20)
    run.font.color.rgb = RGBColor(255, 0, 0)
    run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    run.font.name = 'Arial'
    title.alignment = 0
    title.paragraph_format.keep_with_next = True

    # -------- TABLES --------
    for tab_title, df in tables.items():
        if not df.empty:
            df = df.rename(columns=lambda x: "Ser" if x == "#" else x)
            df = clean_df_for_docx(df)
            add_bold_underline_heading(doc, tab_title, section_number)
            section_number += 1

            table = doc.add_table(rows=1, cols=len(df.columns))
            table.style = 'Table Grid'
            hdr_cells = table.rows[0].cells
            for i, col in enumerate(df.columns):
                run = hdr_cells[i].paragraphs[0].add_run(str(col))
                run.bold = True
                run.font.name = 'Arial'
                run.font.size = Pt(12)

            for _, row in df.iterrows():
                row_cells = table.add_row().cells
                for i, val in enumerate(row):
                    row_cells[i].text = str(val)

    # -------- CHARTS --------
    chart_items = [
        ("Activity by Hour Chart", activity_hour_chart),
        ("Type Distribution Chart", type_distribution_chart),
        ("Daily Activity Chart", temporal_chart),
    ]

    for chart_title, chart_path in chart_items:
        add_bold_underline_heading(doc, chart_title, section_number)
        section_number += 1

        if chart_path and os.path.exists(chart_path):
            safe_path = ensure_white_background(chart_path)  # ✅ FIX APPLIED
            doc.add_picture(safe_path, width=Inches(6))
        else:
            doc.add_paragraph(f"Missing image: {chart_title}")

    # -------- SOCIAL GRAPH --------
    add_bold_underline_heading(doc, "Social Graph", section_number)
    section_number += 1
    if graph_img and os.path.exists(graph_img):
        safe_path = ensure_white_background(graph_img)
        doc.add_picture(safe_path, width=Inches(6))
    else:
        doc.add_paragraph("Missing image: Social Graph")

    # -------- MOVEMENT MAP --------
    add_bold_underline_heading(doc, "Movement Map", section_number)
    section_number += 1
    if map_img and os.path.exists(map_img):
        safe_path = ensure_white_background(map_img)
        doc.add_picture(safe_path, width=Inches(6))
    else:
        doc.add_paragraph("Missing image: Movement Map")

    set_global_arial_font(doc)

    output_path = "cdr_dashboard.docx"
    retry_unlink(output_path)
    doc.save(output_path)
    print(f"Docx saved to: {output_path}")
    return output_path

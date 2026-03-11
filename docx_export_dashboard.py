import os
import json
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import phonenumbers
from phonenumbers.phonenumberutil import NumberParseException


# -----------------------
# Formatting + cache
# -----------------------

def format_number(number, default_country="PK"):
    """
    Format a phone number to E.164 format (e.g., +923123456789 or +447712345678).
    Prioritizes international if adding '+' makes it valid; falls back to PK assumptions.
    """
    number = str(number).replace(" ", "").strip()

    # If already starts with '+', return as is (assume international)
    if number.startswith("+"):
        return number

    # Step 1: Try adding '+' and parse as international (global, no default country)
    potential_intl = "+" + number
    try:
        parsed = phonenumbers.parse(potential_intl, None)
        if phonenumbers.is_valid_number(parsed):
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except NumberParseException:
        pass

    # Step 2: Fallback to PK-specific formatting
    if len(number) == 10 and number.startswith('3'):  # e.g., 3123456789 → +923123456789
        pk_number = "+92" + number
    elif len(number) == 11 and number.startswith('03'):  # e.g., 03123456789 → +923123456789
        pk_number = "+92" + number[1:]
    elif len(number) == 12 and number.startswith('92'):  # e.g., 923123456789 → +923123456789
        pk_number = "+" + number
    else:
        pk_number = "+92" + number  # Last resort

    try:
        parsed = phonenumbers.parse(pk_number, "PK")
        if phonenumbers.is_valid_number(parsed):
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except NumberParseException:
        pass

    # If all fails, return the international attempt (even if invalid, to avoid wrong prefix)
    return potential_intl


def load_cache(cache_file="eyecon_cache.json"):
    """Load cached Eyecon results from a JSON file."""
    try:
        if os.path.exists(cache_file):
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}
    except Exception:
        return {}


def save_cache(cache, cache_file="eyecon_cache.json"):
    """Save Eyecon results to a JSON cache file."""
    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
    except Exception:
        pass


# -----------------------
# RapidAPI key helper
# -----------------------

def _get_rapidapi_key():
    """
    1) Streamlit secrets if available
    2) Environment variable fallback
    """
    try:
        import streamlit as st
        if hasattr(st, "secrets") and "RAPIDAPI_KEY" in st.secrets:
            return st.secrets["RAPIDAPI_KEY"]
    except Exception:
        pass

    key = os.getenv("RAPIDAPI_KEY")
    if key:
        return key

    raise RuntimeError("RAPIDAPI_KEY not found. Set it in Streamlit secrets or as an environment variable.")


# -----------------------
# Robust threaded fetch
# -----------------------

_EYECON_URL = "https://eyecon.p.rapidapi.com/api/v1/search"


def _parse_and_validate(original_number: str):
    """
    Returns:
      (original_number, (code, local_number), None) on success
      (original_number, None, error_string) on failure
    """
    try:
        sanitized = format_number(original_number)
        parsed = phonenumbers.parse(sanitized, None)  # Use None for global/international parsing
        if not phonenumbers.is_valid_number(parsed):
            return original_number, None, f"Invalid phone number: {sanitized}"

        code = str(parsed.country_code)
        local_number = str(parsed.national_number)
        return original_number, (code, local_number), None

    except NumberParseException:
        return original_number, None, f"Invalid phone number format: {original_number}"
    except Exception as e:
        return original_number, None, f"Parse error: {e}"


def _request_with_retries(
        session: requests.Session,
        headers: dict,
        code: str,
        local_number: str,
        max_retries: int = 4,
        base_backoff: float = 1.0,
):
    """
    Calls Eyecon endpoint with retries for 429 / transient errors.
    """
    params = {"code": code, "number": local_number}

    for attempt in range(max_retries + 1):
        try:
            resp = session.get(_EYECON_URL, headers=headers, params=params, timeout=(5, 25))

            # Rate limit
            if resp.status_code == 429:
                retry_after = resp.headers.get("Retry-After")
                wait = float(retry_after) if retry_after else (base_backoff * (2 ** attempt))
                time.sleep(min(wait, 60))
                continue

            # Transient server errors
            if 500 <= resp.status_code < 600:
                wait = base_backoff * (2 ** attempt)
                time.sleep(min(wait, 30))
                continue

            resp.raise_for_status()
            return resp.json()

        except (requests.Timeout, requests.ConnectionError):
            wait = base_backoff * (2 ** attempt)
            time.sleep(min(wait, 30))
        except requests.HTTPError:
            # Non-retriable HTTP errors (mostly 4xx other than 429)
            try:
                return {"status": False, "message": f"HTTP {resp.status_code}: {resp.text[:200]}"}
            except Exception:
                return {"status": False, "message": "HTTP error"}
        except Exception as e:
            return {"status": False, "message": f"Request error: {e}"}

    return {"status": False, "message": "Failed: retries exhausted"}


def _format_eyecon_response(response_data: dict):
    """
    Convert API JSON into your old 'result string' format.
    """
    try:
        if response_data.get("status"):
            data = response_data.get("data", {}) or {}

            full_name = data.get("fullName", "N/A")
            other_names = [n.get("name") for n in data.get("otherNames", []) if n.get("name")]
            facebook_url = (data.get("facebookID", {}) or {}).get("url", "")

            parts = [f"Full Name: {full_name}"]
            if other_names:
                parts.append("Other Names: " + ", ".join(other_names))
            if facebook_url:
                parts.append("Facebook: " + facebook_url)

            return " | ".join(parts)

        return f"Failed: {response_data.get('message', 'Unknown error')}"
    except Exception as e:
        return f"Failed: parse error {e}"


# -----------------------
# IMPORTANT: keep OLD def name
# -----------------------

def fetch_eyecon_results(
        numbers,
        cache_file="eyecon_cache.json",
        max_workers=6,
        save_every=10,
):
    """
    Fetch Eyecon API results for a list of numbers.
    Returns dict: {original_number: result_string}

    Faster than old version:
    - ThreadPoolExecutor for I/O parallelism
    - Session reuse
    - Retries with exponential backoff for 429/5xx/timeouts
    - Periodic cache writes instead of writing every call

    Tune:
      - max_workers: 4-8 is typical. If you get many 429, reduce it.
      - save_every: write cache every N completed fetches.
    """
    cache = load_cache(cache_file)
    cache_lock = threading.Lock()

    # Keep input order uniqueness without losing original mapping keys
    unique_numbers = list(dict.fromkeys(numbers))

    headers = {
        "x-rapidapi-key": _get_rapidapi_key(),
        "x-rapidapi-host": "eyecon.p.rapidapi.com",
    }

    results_dict = {}

    # Pre-parse + validate + filter cached
    jobs = []
    for num in unique_numbers:
        if num in cache:
            results_dict[num] = cache[num]
            continue

        orig, parsed, err = _parse_and_validate(num)
        if err:
            results_dict[orig] = err
            with cache_lock:
                cache[orig] = err
            continue

        code, local_number = parsed
        jobs.append((orig, code, local_number))

    # Nothing to fetch (all cached/invalid)
    if not jobs:
        save_cache(cache, cache_file)
        return results_dict

    session = requests.Session()

    completed = 0
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(_request_with_retries, session, headers, code, local): orig
            for (orig, code, local) in jobs
        }

        for fut in as_completed(future_map):
            orig = future_map[fut]
            try:
                response_data = fut.result()
                result = _format_eyecon_response(response_data)
            except Exception as e:
                result = f"API error: {e}"

            results_dict[orig] = result
            with cache_lock:
                cache[orig] = result

            completed += 1
            if completed % save_every == 0:
                with cache_lock:
                    save_cache(cache, cache_file)

    # Final flush
    with cache_lock:
        save_cache(cache, cache_file)

    return results_dict


import os
import pandas as pd
import numpy as np
from docx import Document
from docx.shared import Inches, Mm, Pt, RGBColor
from docx.enum.section import WD_ORIENT
from docx.oxml import parse_xml


def generate_multi_insights(common_nums, common_locs, common_imeis, intl, wl_table, temporal, fc=None, hopping=None, suspicious=None, type_counts=None, meeting_table=None):
    insights = []

    # --- Enhanced IMEI section ---
    if common_imeis:
        imei_list = list(common_imeis)
        imei_str = ", ".join(imei_list[:3]) + (" ..." if len(imei_list) > 3 else "")
        insights.append(f"Shared IMEIs: {imei_str}")

    # --- Enhanced Common locations/numbers section ---
    nums_line = ""
    if common_nums is not None and not common_nums.empty:
        nums_line += f"Common numbers: {len(common_nums)}"

    if common_locs:
        if nums_line: nums_line += "; "
        nums_line += f"Common locations: {len(common_locs)}"

    if nums_line:
        insights.append(nums_line)

    # --- Map-based insights ---
    if meeting_table is not None and meeting_table != "No meetings found in the analyzed data.":
        # Handle the new insights format (string instead of DataFrame)
        if isinstance(meeting_table, str):
            # Extract key insights from the string
            insights.append("Meeting Analysis:")
            # Count meetings mentioned
            meeting_count = meeting_table.count("meetings")
            if meeting_count > 0:
                insights.append(f"Total meetings analyzed: {meeting_count}")

            # Extract participant count if mentioned
            if "Unique participants:" in meeting_table:
                import re
                match = re.search(r"Unique participants: (\d+)", meeting_table)
                if match:
                    insights.append(f"Unique participants: {match.group(1)}")

            # Extract location count if mentioned
            if "Different locations:" in meeting_table:
                import re
                match = re.search(r"Different locations: (\d+)", meeting_table)
                if match:
                    insights.append(f"Meeting locations: {match.group(1)}")
        else:
            # Handle legacy DataFrame format
            total_meetings = len(meeting_table)
            total_participants = meeting_table['Participants'].sum()
            avg_participants = round(total_participants / total_meetings, 1)

            # Find most active meeting location
            if 'Total Visits' in meeting_table.columns:
                most_active = meeting_table.loc[meeting_table['Total Visits'].idxmax()]
                insights.append(f"Meetings detected: {total_meetings} (avg {avg_participants} participants)")
                insights.append(f"Most active location: {most_active['Total Visits']} visits")

            # Time-based insights
            if 'Timeframe' in meeting_table.columns:
                timeframes = meeting_table['Timeframe'].tolist()
                morning_meetings = sum(1 for tf in timeframes if '06' in tf or '07' in tf or '08' in tf or '09' in tf)
                afternoon_meetings = sum(1 for tf in timeframes if '12' in tf or '13' in tf or '14' in tf or '15' in tf)
                evening_meetings = sum(1 for tf in timeframes if '18' in tf or '19' in tf or '20' in tf or '21' in tf)

                if morning_meetings > 0:
                    insights.append(f"Morning meetings: {morning_meetings}")
                if afternoon_meetings > 0:
                    insights.append(f"Afternoon meetings: {afternoon_meetings}")
                if evening_meetings > 0:
                    insights.append(f"Evening meetings: {evening_meetings}")

    # --- Enhanced Watchlist/international/suspicious ---
    other_pts = []
    if wl_table is not None and not wl_table.empty:
        watchlist_count = wl_table['Match'].nunique()
        other_pts.append(f"Watchlist matches: {watchlist_count}")
    if intl is not None and not intl.empty:
        intl_count = intl['BNumber'].nunique()
        other_pts.append(f"International contacts: {intl_count}")
    if suspicious is not None and not suspicious.empty:
        flagged_count = len(suspicious[(suspicious['time_diff'] >= 29) & (suspicious['time_diff'] <= 31)])
        if flagged_count > 0:
            other_pts.append(f"~30min intervals: {flagged_count} events")
    if other_pts:
        insights.append("; ".join(other_pts))

    # --- Temporal patterns ---
    if temporal is not None and not temporal.empty:
        # Add temporal pattern insights if available
        if 'hour' in temporal.columns:
            peak_hour = temporal.loc[temporal['Events'].idxmax(), 'hour']
            insights.append(f"Peak activity hour: {peak_hour:02d}:00")

    return insights[:6]  # Increased limit to accommodate more insights

# ... (the rest of your code is unchanged) ...

def format_date(date):
    try:
        return date.strftime("%-d %b %y")
    except Exception:
        day = str(date.day)
        return f"{day} {date.strftime('%b %y')}"

def add_picture_with_red_border(paragraph, img_path, width_inches=2.5, height_inches=None):
    # Optimized image addition with error handling
    try:
        if not os.path.exists(img_path):
            return False

        run = paragraph.add_run()
        pic = run.add_picture(img_path, width=Inches(width_inches), height=Inches(height_inches) if height_inches else None)
        inline_shape = pic._inline
        graphic = inline_shape.xpath('.//a:graphic')[0]
        pic_node = graphic.xpath('.//pic:pic')[0]
        ln_xml = """
            <a:ln xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="19050">
              <a:solidFill>
                <a:srgbClr val="FF0000"/>
              </a:solidFill>
            </a:ln>
        """
        sppr = pic_node.xpath('./pic:spPr')[0]
        for old_ln in sppr.xpath('./a:ln'):
            sppr.remove(old_ln)
        sppr.append(parse_xml(ln_xml))
        return True
    except Exception:
        return False

def top_locations_table(df, n=5):
    # Try to build a richer address for locations if possible
    loc_col = None
    # Combine Location + Address if both present
    if 'Location' in df.columns and 'Address' in df.columns:
        df['Location_Full'] = df['Location'].astype(str) + ', ' + df['Address'].astype(str)
        loc_col = 'Location_Full'
    else:
        # Fall back to best available
        for col in ['Location', 'LOC', 'CELL', 'Location/CELL']:
            if col in df.columns:
                loc_col = col
                break
        else:
            if 'LAT' in df.columns and 'LON' in df.columns:
                df['Location_str'] = df['LAT'].astype(str) + ", " + df['LON'].astype(str)
                loc_col = 'Location_str'
    if loc_col:
        loc_counts = df[loc_col].value_counts().reset_index()
        loc_counts.columns = ['Location', 'Count']
        return loc_counts.head(n)
    else:
        return None

def add_dataframe_limited(cell, df, max_rows=5, max_cols=3, small_font=False):
    # Optimized table creation
    if df is None or df.empty:
        return None

    import pandas as pd
    df = df.copy()

    # Optimized column filtering
    ser_cols = [col for col in df.columns if str(col).strip().lower() in ("ser", "serial", "#")]
    df = df.drop(columns=ser_cols, errors='ignore')

    if df.shape[1] > max_cols:
        df = df.iloc[:, :max_cols]
        df.columns = list(df.columns[:-1]) + ['...']

    df = df.head(max_rows)

    # Create table efficiently
    table = cell.add_table(rows=1, cols=len(df.columns))
    table.style = 'Table Grid'
    table.allow_autofit = False

    # Set column widths efficiently
    font_size = Pt(7 if small_font else 9)
    for i, col in enumerate(df.columns):
        table.columns[i].width = Mm(15) if str(col).strip().lower() == "count" else Mm(65)
        cell = table.rows[0].cells[i]
        cell.text = str(col)
        # Apply formatting once
        for run in cell.paragraphs[0].runs:
            run.font.name = 'Arial'
            run.font.size = font_size
            run.bold = True

    # Add data rows efficiently
    for _, row in df.iterrows():
        row_cells = table.add_row().cells
        for i, item in enumerate(row):
            cell = row_cells[i]
            cell.text = str(item)[:60] if pd.notnull(item) else "-"
            # Apply formatting once
            for run in cell.paragraphs[0].runs:
                run.font.name = 'Arial'
                run.font.size = font_size

    return table




def generate_single_insights(tc, fc, entropy, reciprocity, burst, intl, hopping, activity_hour_df, type_counts, temporal, wl=None, suspicious=None, df=None):
    insights = []

    # Optimized IMEI processing - only if hopping data exists
    imei_line = "No IMEI device switching was observed in this dataset."
    if hopping is not None and not hopping.empty:
        imei_col = [col for col in hopping.columns if 'IMEI' in col.upper()]
        if imei_col:
            # Use more efficient unique extraction
            imeis_used = set(str(i).strip() for i in hopping[imei_col[0]].dropna().unique() if str(i).strip())
            if imeis_used:
                imei_list = list(imeis_used)[:3]  # Limit to first 3
                imei_str = ", ".join(imei_list) + (" ..." if len(imeis_used) > 3 else "")
                imei_line = f"The analysis identified usage of the following IMEIs: {imei_str}."
    insights.append(imei_line)

    # Top caller (if exists) - optimized
    if fc is not None and not fc.empty:
        try:
            top_caller = f"The most active caller was {fc.iloc[0]['BNumber']}, making a total of {fc.iloc[0]['Total Calls']} calls."
            insights.append(top_caller)
        except (KeyError, IndexError):
            pass

    # Most active day - optimized to avoid expensive datetime operations
    most_active_day = ""
    if df is not None and not df.empty and 'Time' in df.columns:
        try:
            # Use more efficient datetime processing
            time_col = df['Time'].dropna()
            if len(time_col) > 0:
                # Sample the data for faster processing if it's large
                sample_size = min(10000, len(time_col))
                if len(time_col) > sample_size:
                    time_col = time_col.sample(n=sample_size, random_state=42)

                # Convert to datetime more efficiently
                dt_col = pd.to_datetime(time_col, errors='coerce')
                valid_dates = dt_col.dropna()

                if len(valid_dates) > 0:
                    # Get date counts more efficiently
                    date_counts = valid_dates.dt.date.value_counts()
                    if len(date_counts) > 0:
                        peak_day = date_counts.index[0]
                        peak_count = date_counts.iloc[0]
                        most_active_day = f"The highest activity occurred on {format_date(pd.to_datetime(str(peak_day)))} with {peak_count} communication events."
        except Exception:
            pass  # Skip if there are any issues

    if most_active_day:
        insights.append(most_active_day)

    # International numbers - optimized
    if intl is not None and not intl.empty and 'BNumber' in intl.columns:
        num_intl = intl['BNumber'].nunique()
        if num_intl > 0:
            insights.append(f"Communication with {num_intl} international number(s) was detected in this record set.")
        else:
            insights.append("No international numbers were found in the available data.")
    else:
        insights.append("No international numbers were found in the available data.")

    # Watchlist - optimized
    if wl is not None and not wl.empty and 'Match' in wl.columns:
        num_wl = wl['Match'].nunique()
        if num_wl > 0:
            insights.append(f"{num_wl} number(s) in the data were found on the provided watchlist, please review these carefully.")
        else:
            insights.append("None of the numbers or IMEIs matched the current watchlist.")
    else:
        insights.append("None of the numbers or IMEIs matched the current watchlist.")

    # Suspicious patterns - optimized
    suspicious_line = "No distinct periodic communication timing patterns detected."
    if suspicious is not None and not suspicious.empty and 'time_diff' in suspicious.columns:
        try:
            from collections import Counter
            # Use more efficient processing
            valid_gaps = suspicious['time_diff'].dropna()
            if len(valid_gaps) > 0:
                rounded_gaps = valid_gaps.round()
                gap_counts = Counter(rounded_gaps)
                # Find the most common nonzero gap
                common_gaps = [(g, c) for g, c in gap_counts.items() if g > 0]
                if common_gaps:
                    # Sort by frequency descending
                    common_gaps.sort(key=lambda x: -x[1])
                    most_common_gap, freq = common_gaps[0]
                    if freq >= 3:
                        # More efficient BNumber processing
                        flagged = suspicious[suspicious['time_diff'].round() == most_common_gap]
                        if not flagged.empty:
                            top_bn = flagged['BNumber'].value_counts().head(3)
                            if len(top_bn) > 0:
                                number_str = ", ".join(f"{n} ({c}x)" for n, c in top_bn.items())
                                suspicious_line = (
                                    f"Detected {freq} events with a regular interval of ~{int(most_common_gap)} minutes"
                                    f", involving top 3: {number_str}. This may indicate routine or periodic behavior in calls."
                                )
        except Exception:
            pass  # Skip if there are any issues

    insights.append(suspicious_line)

    # Short calls - optimized
    if burst is not None and not burst.empty:
        insights.append(f"A total of {len(burst)} short duration calls (≤10s) were observed, which may indicate brief signaling or missed calls.")

    # Movement entropy - optimized
    if entropy is not None and not entropy.empty and 'Normalized Entropy' in entropy.columns:
        try:
            high_entropy = entropy[entropy['Normalized Entropy'] > 0.7]
            if not high_entropy.empty:
                insights.append(f"High movement entropy observed for {high_entropy.iloc[0]['ANumber']} indicates varied location patterns.")
        except Exception:
            pass

    return insights[:7]






def export_dashboard_docx_grid(
    insights,
    fc=None, burst=None, intl=None, hopping=None, type_counts=None, wl=None,
    activity_hour_fig_path=None, type_dist_fig_path=None, temporal_fig_path=None,
    graph_img_path=None, map_img_path=None,
    is_multi=False,
    multi_fc=None, multi_common_locs=None, multi_imeis=None, multi_wl=None,
    multi_graph_img_path=None, multi_map_img_path=None,
    a_number=None,
    analysis_date=None,
    single_cdr_df=None,
    loc_table=None,
    high_res_map_img_path=None  # TEMPORARY: High-resolution map for page 2
):
    # Build dynamic title - optimized
    from datetime import datetime

    formatted_date = datetime.today().strftime("%d %b %y").upper()
    number_str = str(a_number).upper() if a_number else "UNKNOWN"
    dashboard_title = f"CDR ANALYSIS - {number_str} ({formatted_date})"

    # Create document with optimized settings
    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_height = Mm(297)
    section.page_width = Mm(420)
    section.left_margin = Mm(17.7)  # 5mm + 12.7mm (half inch) for binding
    section.right_margin = Mm(5)
    section.top_margin = Mm(5)
    section.bottom_margin = Mm(5)

    # Optimized title creation
    p = doc.add_paragraph()
    p.alignment = 1
    run = p.add_run(dashboard_title)
    run.bold = True
    run.font.underline = True
    run.font.name = 'Arial'
    run.font.size = Pt(16)
    run.font.color.rgb = RGBColor(128, 0, 0)
    run.font.highlight_color = 7

    # Set default style once
    style = doc.styles['Normal']
    style.font.name = 'Arial'
    style.font.size = Pt(9)

    grid_table = doc.add_table(rows=2, cols=4 if is_multi else 3)
    grid_table.allow_autofit = False
    if is_multi:
        for i in range(4):
            grid_table.columns[i].width = Inches(3.0) if i < 2 else Inches(4.5)
    else:
        for i in range(3):
            grid_table.columns[i].width = Inches(4.5) if i < 2 else Inches(7.5)
    for i in range(2):
        grid_table.rows[i].height = Inches(3.5)

    if not is_multi:
        cell = grid_table.cell(0, 0)
        section_num = 1

        heading = cell.add_paragraph()
        heading_run1 = heading.add_run(f"{section_num}. ")
        heading_run1.font.underline = False
        heading_run1.font.name = "Arial"
        heading_run1.font.size = Pt(10)
        boldu = heading.add_run("Key Insights")
        boldu.bold = True
        boldu.underline = True
        boldu.font.name = "Arial"
        boldu.font.size = Pt(10)
        section_num += 1

        for i, ins in enumerate(insights, 1):
            keylabel = chr(96 + i) + ".   "
            p = cell.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.5)
            p.paragraph_format.first_line_indent = -Inches(0.25)
            run = p.add_run(keylabel + ins)
            run.font.name = 'Arial'
            run.font.size = Pt(9)

        if fc is not None and not fc.empty:
            heading2 = cell.add_paragraph()
            heading2_run1 = heading2.add_run(f"{section_num}. ")
            heading2_run1.font.underline = False
            heading2_run1.font.name = "Arial"
            heading2_run1.font.size = Pt(10)
            boldu2 = heading2.add_run("Frequent Callers")
            boldu2.bold = True
            boldu2.underline = True
            boldu2.font.name = "Arial"
            boldu2.font.size = Pt(10)
            section_num += 1
            # Modify Eyecon Name column to show only the full name
            eyecon_col = [col for col in fc.columns if 'eyecon' in col.lower()]
            if eyecon_col:
                eyecon_col = eyecon_col[0]
                fc[eyecon_col] = fc[eyecon_col].apply(
                    lambda x: x.split('|')[0].strip().replace('Full Name: ', '') if pd.notna(x) and '|' in str(x) else x
                )
                fc = fc.rename(columns={eyecon_col: 'Eyecon'})
            add_dataframe_limited(cell, fc, max_rows=5, max_cols=5, small_font=False)  # Increased max_cols to 5 to show Eyecon Name

        if loc_table is not None and not loc_table.empty:
            heading3 = cell.add_paragraph()
            heading3_run1 = heading3.add_run(f"{section_num}. ")
            heading3_run1.font.underline = False
            heading3_run1.font.name = "Arial"
            heading3_run1.font.size = Pt(10)
            boldu3 = heading3.add_run("Frequent Locations")
            boldu3.bold = True
            boldu3.underline = True
            boldu3.font.name = "Arial"
            boldu3.font.size = Pt(10)
            section_num += 1
            add_dataframe_limited(cell, loc_table, max_rows=5, max_cols=2, small_font=True)

        cell = grid_table.cell(0, 1)
        heading = cell.add_paragraph()
        heading_run1 = heading.add_run(f"{section_num}. ")
        heading_run1.font.underline = False
        heading_run1.font.name = "Arial"
        heading_run1.font.size = Pt(10)
        boldu = heading.add_run("Type Distribution")
        boldu.bold = True
        boldu.underline = True
        boldu.font.name = "Arial"
        boldu.font.size = Pt(10)
        section_num += 1
        if type_dist_fig_path and os.path.exists(type_dist_fig_path):
            add_picture_with_red_border(cell.add_paragraph(), type_dist_fig_path, width_inches=4.5, height_inches=2)

        heading = cell.add_paragraph()
        heading_run1 = heading.add_run(f"{section_num}. ")
        heading_run1.font.underline = False
        heading_run1.font.name = "Arial"
        heading_run1.font.size = Pt(10)
        boldu = heading.add_run("Activity by Hour")
        boldu.bold = True
        boldu.underline = True
        boldu.font.name = "Arial"
        boldu.font.size = Pt(10)
        section_num += 1
        if activity_hour_fig_path and os.path.exists(activity_hour_fig_path):
            add_picture_with_red_border(cell.add_paragraph(), activity_hour_fig_path, width_inches=4.5, height_inches=2)

        if intl is not None and not intl.empty:
            # Create summary table for international contacts
            intl_summary = intl['BNumber'].value_counts().reset_index()
            intl_summary.columns = ['BNumber', 'Total Calls']
            intl_summary = intl_summary.sort_values('Total Calls', ascending=False)

            if 'Eyecon Name' in intl.columns:
                eyecon_df = intl[['BNumber', 'Eyecon Name']].drop_duplicates('BNumber').set_index('BNumber')
                intl_summary = intl_summary.join(eyecon_df, on='BNumber')
                intl_summary['Eyecon Name'] = intl_summary['Eyecon Name'].apply(
                    lambda x: x.split('|')[0].strip().replace('Full Name: ', '') if pd.notna(x) and '|' in str(x) else x
                )
                intl_summary = intl_summary.rename(columns={'Eyecon Name': 'Eyecon'})

            if 'Eyecon' not in intl_summary.columns:
                numbers = intl_summary['BNumber'].tolist()
                eyecon_results = fetch_eyecon_results(numbers)
                intl_summary['Eyecon_raw'] = intl_summary['BNumber'].map(eyecon_results)
                intl_summary['Eyecon'] = intl_summary['Eyecon_raw'].apply(
                    lambda x: x.split('|')[0].strip().replace('Full Name: ', '') if pd.notna(x) and '|' in str(x) else x
                )
                intl_summary = intl_summary.drop(columns=['Eyecon_raw'], errors='ignore')

            intl_summary = intl_summary[['BNumber', 'Total Calls', 'Eyecon']]

            heading_intl = cell.add_paragraph()
            heading_intl_run1 = heading_intl.add_run(f"{section_num}. ")
            heading_intl_run1.font.underline = False
            heading_intl_run1.font.name = "Arial"
            heading_intl_run1.font.size = Pt(10)
            boldu_intl = heading_intl.add_run("International Contacts")
            boldu_intl.bold = True
            boldu_intl.underline = True
            boldu_intl.font.name = "Arial"
            boldu_intl.font.size = Pt(10)
            section_num += 1
            add_dataframe_limited(cell, intl_summary, max_rows=5, max_cols=5, small_font=False)

        cell = grid_table.cell(0, 2)
        heading = cell.add_paragraph()
        heading_run1 = heading.add_run(f"{section_num}. ")
        heading_run1.font.underline = False
        heading_run1.font.name = "Arial"
        heading_run1.font.size = Pt(10)
        boldu = heading.add_run("Interactive Social Graph")
        boldu.bold = True
        boldu.underline = True
        boldu.font.name = "Arial"
        boldu.font.size = Pt(10)
        section_num += 1
        if graph_img_path and os.path.exists(graph_img_path):
            add_picture_with_red_border(cell.add_paragraph(), graph_img_path, width_inches=6, height_inches=3.5)

        cell = grid_table.cell(1, 0)
        heading = cell.add_paragraph()
        heading_run1 = heading.add_run(f"{section_num}. ")
        heading_run1.font.underline = False
        heading_run1.font.name = "Arial"
        heading_run1.font.size = Pt(10)
        boldu = heading.add_run("Temporal Patterns")
        boldu.bold = True
        boldu.underline = True
        boldu.font.name = "Arial"
        boldu.font.size = Pt(10)
        section_num += 1
        if temporal_fig_path and os.path.exists(temporal_fig_path):
            add_picture_with_red_border(cell.add_paragraph(), temporal_fig_path, width_inches=4.5, height_inches=3)

        cell = grid_table.cell(1, 1)
        cell.merge(grid_table.cell(1, 2))
        heading = cell.add_paragraph()
        heading_run1 = heading.add_run(f"{section_num}. ")
        heading_run1.font.underline = False
        heading_run1.font.name = "Arial"
        heading_run1.font.size = Pt(10)
        boldu = heading.add_run("Movement Map")
        boldu.bold = True
        boldu.underline = True
        boldu.font.name = "Arial"
        boldu.font.size = Pt(10)
        # Optimized image processing with error handling
        if map_img_path and os.path.exists(map_img_path):
            add_picture_with_red_border(cell.add_paragraph(), map_img_path, width_inches=7.5, height_inches=3)

    else:
        cell = grid_table.cell(0, 0)
        heading = cell.add_paragraph()
        heading_run1 = heading.add_run("1. ")
        heading_run1.font.underline = False
        heading_run1.font.name = "Arial"
        heading_run1.font.size = Pt(10)
        boldu = heading.add_run("Key Insights")
        boldu.bold = True
        boldu.underline = True
        boldu.font.name = "Arial"
        boldu.font.size = Pt(10)
        for i, ins in enumerate(insights, 1):
            keylabel = chr(96 + i) + ".   "
            p = cell.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.5)
            p.paragraph_format.first_line_indent = -Inches(0.25)
            run = p.add_run(keylabel + ins)
            run.font.name = 'Arial'
            run.font.size = Pt(9)

        if multi_fc is not None and not multi_fc.empty:
            heading2 = cell.add_paragraph()
            heading2_run1 = heading2.add_run("2. ")
            heading2_run1.font.underline = False
            heading2_run1.font.name = "Arial"
            heading2_run1.font.size = Pt(10)
            boldu2 = heading2.add_run("Common Numbers")
            boldu2.bold = True
            boldu2.underline = True
            boldu2.font.name = "Arial"
            boldu2.font.size = Pt(10)
            # Modify Eyecon Name column to show only the full name (for multi_fc as well, if applicable)
            eyecon_col = [col for col in multi_fc.columns if 'eyecon' in col.lower()]
            if eyecon_col:
                eyecon_col = eyecon_col[0]
                multi_fc[eyecon_col] = multi_fc[eyecon_col].apply(
                    lambda x: x.split('|')[0].strip().replace('Full Name: ', '') if pd.notna(x) and '|' in str(x) else x
                )
                multi_fc = multi_fc.rename(columns={eyecon_col: 'Eyecon'})
            add_dataframe_limited(cell, multi_fc, max_rows=5, max_cols=5)

        if multi_common_locs is not None and not multi_common_locs.empty:
            heading3 = cell.add_paragraph()
            heading3_run1 = heading3.add_run("3. ")
            heading3_run1.font.underline = False
            heading3_run1.font.name = "Arial"
            heading3_run1.font.size = Pt(10)
            boldu3 = heading3.add_run("Common Locations")
            boldu3.bold = True
            boldu3.underline = True
            boldu3.font.name = "Arial"
            boldu3.font.size = Pt(10)
            add_dataframe_limited(cell, multi_common_locs, max_rows=5, max_cols=3)

            # Add color legend under common locations table
            legend_heading = cell.add_paragraph()
            legend_heading_run = legend_heading.add_run("Color Legend")
            legend_heading_run.bold = True
            legend_heading_run.font.name = "Arial"
            legend_heading_run.font.size = Pt(9)

            # Add legend items
            legend_items = [
                ("🔴 Red", "2 people"),
                ("🟠 Orange", "3 people"),
                ("🔵 Blue", "4 people"),
                ("🟢 Green", "5+ people")
            ]

            for color, desc in legend_items:
                p = cell.add_paragraph()
                run = p.add_run(f"{color}: {desc}")
                run.font.name = "Arial"
                run.font.size = Pt(8)
                p.paragraph_format.left_indent = Inches(0.2)
                p.paragraph_format.space_after = Pt(3)

            # Add size explanation
            size_p = cell.add_paragraph()
            size_run = size_p.add_run("💡 Larger circles = more participants")
            size_run.font.name = "Arial"
            size_run.font.size = Pt(7)
            size_p.paragraph_format.left_indent = Inches(0.2)

        # STEP 1: Merge the four top-right cells into one large cell
        top_right = grid_table.cell(0, 2).merge(grid_table.cell(0, 3))
        bottom_right = grid_table.cell(1, 2).merge(grid_table.cell(1, 3))
        merged_cell = top_right.merge(bottom_right)

        # STEP 2: Add "4. Social Graph" heading + image
        h4 = merged_cell.add_paragraph()
        r4 = h4.add_run("4. ")
        r4.underline = False
        r4.font.name = "Arial"
        r4.font.size = Pt(10)
        sg = h4.add_run("Social Graph of Common Numbers")
        sg.bold = True
        sg.underline = True
        sg.font.name = "Arial"
        sg.font.size = Pt(10)
        if multi_graph_img_path and os.path.exists(multi_graph_img_path):
            add_picture_with_red_border(merged_cell.add_paragraph(), multi_graph_img_path, width_inches=7.5, height_inches=2.5)

        # STEP 3: Add "5. Mapping of Common Locations" heading + image
        h5 = merged_cell.add_paragraph()
        r5 = h5.add_run("5. ")
        r5.underline = False
        r5.font.name = "Arial"
        r5.font.size = Pt(10)
        mp = h5.add_run("Mapping of Common Locations (Same Date/Time)")
        mp.bold = True
        mp.underline = True
        mp.font.name = "Arial"
        mp.font.size = Pt(10)
        if multi_map_img_path and os.path.exists(multi_map_img_path):
            add_picture_with_red_border(merged_cell.add_paragraph(), multi_map_img_path, width_inches=7.5, height_inches=3.5)

    # TEMPORARY: Add Page 2 with High-Resolution Map
    if high_res_map_img_path and os.path.exists(high_res_map_img_path):
        # Add page break
        doc.add_page_break()

        # Page 2 heading
        page2_heading = doc.add_paragraph()
        page2_heading.alignment = 1  # Center alignment
        page2_run = page2_heading.add_run("MOVEMENT MAP")
        page2_run.bold = True
        page2_run.font.name = 'Arial'
        page2_run.font.size = Pt(16)
        page2_run.font.color.rgb = RGBColor(128, 0, 0)

        # Add high-resolution map at full page dimensions
        # A3 landscape: 420mm x 297mm = 16.54" x 11.69"
        # Account for margins: 16.54" - 0.35" = 16.19" width, 11.69" - 0.2" = 11.49" height
        add_picture_with_red_border(
            doc.add_paragraph(),
            high_res_map_img_path,
            width_inches=15.19,
            height_inches=10.5
        )

    docx_file = "cdr_dashboard_a3.docx"
    doc.save(docx_file)
    return docx_file
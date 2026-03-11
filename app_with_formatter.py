import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import folium
from streamlit_folium import st_folium
import io
import base64
from datetime import datetime, timedelta
import time
import os
from selenium import webdriver
import plotly.io as pio

# Import analysis modules
import analysis_single
import analysis_multi
import geo
import geo_enhanced_multi as geo_enhanced
import pdf
import docx_export
import docx_export_dashboard
from docx_export_dashboard import export_dashboard_docx_grid, generate_single_insights, generate_multi_insights
import watchlist
import performance_monitor

# Import specific functions from analysis_single
from analysis_single import suspicious_time_diff_histogram, suspicious_timeline_scatter

# Function definitions moved to top
def get_image_path(fig, filename):
    if fig is not None:
        path = f"{filename}.png"
        # Check if this is an A3 export
        is_a3 = "a3_export" in filename
        fig = prepare_plotly_for_export(fig, is_a3=is_a3)
        # Hide legend for social graph export
        if filename.startswith("graph_"):
            fig.update_layout(showlegend=False)
        pio.write_image(fig, path)
        return path
    return None

def get_map_path(map_object, filename):
    if map_object:
        html_path = f"{filename}.html"
        img_path = f"{filename}.png"

        map_object.save(html_path)
        try:
            options = webdriver.ChromeOptions()
            options.add_argument('--headless')
            options.add_argument('--window-size=1200,800')
            driver = webdriver.Chrome(options=options)
            driver.get("file://" + os.path.abspath(html_path))
            time.sleep(2)
            driver.save_screenshot(img_path)
            return img_path
        except Exception as e:
            st.warning(f"Failed to convert map to PNG: {e}. Map will be omitted from export.")
            return None
    return None

def get_high_res_map_path(map_object, filename):
    """Generate high-resolution map for page 2 printing"""
    if map_object:
        html_path = f"{filename}_high_res.html"
        img_path = f"{filename}_high_res.png"

        map_object.save(html_path)
        try:
            options = webdriver.ChromeOptions()
            options.add_argument('--headless')
            # Much larger window for high resolution
            options.add_argument('--window-size=2400,1600')  # 2x current size
            driver = webdriver.Chrome(options=options)
            driver.get("file://" + os.path.abspath(html_path))
            time.sleep(3)  # Longer wait for larger rendering
            driver.save_screenshot(img_path)
            return img_path
        except Exception as e:
            st.warning(f"Failed to convert high-res map to PNG: {e}")
            return None
    return None

def prepare_plotly_for_export(fig, is_a3=False):
    if fig is not None:
        if is_a3:
            # Original A3 settings for all charts
            fig.update_layout(
                width=1200,
                height=800,
                margin=dict(l=60, r=60, t=60, b=60),
                font=dict(size=14, family="Arial", weight="bold"),
                legend=dict(
                    font=dict(size=12, family="Arial", weight="bold")
                )
            )
        else:
            fig.update_layout(
                width=800,
                height=600,
                margin=dict(l=50, r=50, t=50, b=50)
            )
    return fig
# THIS MUST BE THE FIRST STREAMLIT COMMAND
st.set_page_config(page_title="CDR Analysis Platform", layout="wide")

import os

def login_gate():
    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False

    if st.session_state.logged_in:
        return

    st.title("🔐 Login")
    user = st.text_input("Login ID")
    pw = st.text_input("Password", type="password")

    if st.button("Login"):
        if user == st.secrets["APP_USER"] and pw == st.secrets["APP_PASS"]:
            st.session_state.logged_in = True
            st.rerun()
        else:
            st.error("Wrong ID or password")

    st.stop()

#login_gate()


def main_app():
    # Your app logic here
    st.title("Welcome to the CDR Analysis Platform")
    # More Streamlit commands...
    # Consolidated CSS for stable layout
    st.markdown("""
        <style>
        * { font-family: Arial, sans-serif !important; }
        
        /* Stable layout container */
        .main .block-container {
            padding: 1rem !important;
            max-width: 100% !important;
        }
        
        /* Consistent title styling */
        .stTitle {
            font-size: 2.5rem !important;
            font-weight: bold !important;
            margin: 0.5rem 0 !important;
            padding: 0 !important;
            color: white !important;
        }
        
        /* Stable spacing for all elements */
        [data-testid="stVerticalBlock"] > div {
            gap: 0.5rem !important;
            margin: 0 !important;
            padding: 0 !important;
        }
        
        /* Consistent element containers */
        .element-container {
            margin: 0.25rem 0 !important;
            padding: 0 !important;
        }
        
        /* Stable table containers */
        .stDataFrame {
            margin: 0.5rem 0 !important;
            padding: 0 !important;
        }
        
        /* Consistent button styling */
        .stButton {
            margin: 0.25rem 0 !important;
            padding: 0 !important;
        }
        
        /* Stable map containers */
        .stFolium, .stMap, .stPlotlyChart {
            margin: 0.5rem 0 !important;
            padding: 0 !important;
        }
        
        /* Consistent headers */
        .stHeader, .stSubheader {
            margin: 0.5rem 0 !important;
            padding: 0 !important;
        }
        
        /* Remove excessive spacing */
        .stMarkdown {
            margin: 0.25rem 0 !important;
            padding: 0 !important;
        }
        
        /* Stable file upload area */
        .stFileUploader {
            margin: 0.5rem 0 !important;
            padding: 0 !important;
        }
        
        /* Consistent sidebar */
        .css-1d391kg {
            padding: 1rem !important;
        }
        
        /* Prevent layout shifts during loading */
        .stSpinner {
            margin: 0.5rem 0 !important;
            padding: 0 !important;
        }
        
        /* Stable info boxes */
        .stInfo, .stWarning, .stError {
            margin: 0.5rem 0 !important;
            padding: 0.5rem !important;
        }
        </style>
        """, unsafe_allow_html=True)

    # Consistent title display
    st.title("📊 CDR Analysis Platform")


def limit_table(df, row_limit):
    if isinstance(df, pd.DataFrame) and not df.empty and row_limit != "All":
        return df.head(int(row_limit))
    return df

# --- Update prepare_plotly_for_export for ALL plot types ---


@st.cache_data(ttl=3600)  # Cache for 1 hour
def load_data(uploaded_files):
    """
    Optimized data loading with better memory management and caching
    """
    import re

    def create_flexible_column_mapping():
        """
        Create a comprehensive column mapping that handles all possible variations
        of column names including different cases, spacing, and common variations.
        """

        # Define all possible variations for each column type
        column_variations = {
            'ANumber': [
                'anumber', 'a_number', 'a number', 'anumber', 'a_numb', 'a numb',
                'ANUMBER', 'A_NUMBER', 'A NUMBER', 'ANUMB', 'A_NUMB', 'A NUMB',
                'ANumber', 'ANumber', 'ANumber', 'ANumber', 'ANumber', 'ANumber',
                'aparty', 'a_party', 'a party', 'APARTY', 'A_PARTY', 'A PARTY',
                'AParty', 'AParty', 'AParty', 'AParty', 'AParty', 'AParty',
                'caller', 'CALLER', 'Caller', 'Caller', 'Caller', 'Caller',
                'from', 'FROM', 'From', 'From', 'From', 'From',
                'source', 'SOURCE', 'Source', 'Source', 'Source', 'Source'
            ],

            'BNumber': [
                'bnumber', 'b_number', 'b number', 'bnumber', 'b_numb', 'b numb',
                'BNUMBER', 'B_NUMBER', 'B NUMBER', 'BNUMB', 'B_NUMB', 'B NUMB',
                'BNumber', 'BNumber', 'BNumber', 'BNumber', 'BNumber', 'BNumber',
                'bparty', 'b_party', 'b party', 'BPARTY', 'B_PARTY', 'B PARTY',
                'BParty', 'BParty', 'BParty', 'BParty', 'BParty', 'BParty',
                'called', 'CALLED', 'Called', 'Called', 'Called', 'Called',
                'to', 'TO', 'To', 'To', 'To', 'To',
                'destination', 'DESTINATION', 'Destination', 'Destination', 'Destination', 'Destination'
            ],

            'AName': [
                'aname', 'a_name', 'a name', 'aname', 'a_nam', 'a nam',
                'ANAME', 'A_NAME', 'A NAME', 'ANAM', 'A_NAM', 'A NAM',
                'AName', 'AName', 'AName', 'AName', 'AName', 'AName',
                'caller_name', 'CALLER_NAME', 'Caller_Name', 'Caller_Name', 'Caller_Name', 'Caller_Name',
                'from_name', 'FROM_NAME', 'From_Name', 'From_Name', 'From_Name', 'From_Name',
                'source_name', 'SOURCE_NAME', 'Source_Name', 'Source_Name', 'Source_Name', 'Source_Name'
            ],

            'BName': [
                'bname', 'b_name', 'b name', 'bname', 'b_nam', 'b nam',
                'BNAME', 'B_NAME', 'B NAME', 'BNAM', 'B_NAM', 'B NAM',
                'BName', 'BName', 'BName', 'BName', 'BName', 'BName',
                'called_name', 'CALLED_NAME', 'Called_Name', 'Called_Name', 'Called_Name', 'Called_Name',
                'to_name', 'TO_NAME', 'To_Name', 'To_Name', 'To_Name', 'To_Name',
                'destination_name', 'DESTINATION_NAME', 'Destination_Name', 'Destination_Name', 'Destination_Name', 'Destination_Name'
            ],

            'Time': [
                'time', 'TIME', 'Time', 'Time', 'Time', 'Time',
                'datetime', 'DATETIME', 'DateTime', 'DateTime', 'DateTime', 'DateTime',
                'date_time', 'DATE_TIME', 'Date_Time', 'Date_Time', 'Date_Time', 'Date_Time',
                'timestamp', 'TIMESTAMP', 'Timestamp', 'Timestamp', 'Timestamp', 'Timestamp',
                'call_time', 'CALL_TIME', 'Call_Time', 'Call_Time', 'Call_Time', 'Call_Time',
                'event_time', 'EVENT_TIME', 'Event_Time', 'Event_Time', 'Event_Time', 'Event_Time'
            ],

            'Date': [
                'date', 'DATE', 'Date', 'Date', 'Date', 'Date',
                'call_date', 'CALL_DATE', 'Call_Date', 'Call_Date', 'Call_Date', 'Call_Date',
                'event_date', 'EVENT_DATE', 'Event_Date', 'Event_Date', 'Event_Date', 'Event_Date'
            ],

            'Duration': [
                'duration', 'DURATION', 'Duration', 'Duration', 'Duration', 'Duration',
                'dur', 'DUR', 'Dur', 'Dur', 'Dur', 'Dur',
                'length', 'LENGTH', 'Length', 'Length', 'Length', 'Length',
                'call_duration', 'CALL_DURATION', 'Call_Duration', 'Call_Duration', 'Call_Duration', 'Call_Duration',
                'talk_time', 'TALK_TIME', 'Talk_Time', 'Talk_Time', 'Talk_Time', 'Talk_Time'
            ],

            'Type': [
                'type', 'TYPE', 'Type', 'Type', 'Type', 'Type',
                'call_type', 'CALL_TYPE', 'Call_Type', 'Call_Type', 'Call_Type', 'Call_Type',
                'event_type', 'EVENT_TYPE', 'Event_Type', 'Event_Type', 'Event_Type', 'Event_Type',
                'category', 'CATEGORY', 'Category', 'Category', 'Category', 'Category',
                'service', 'SERVICE', 'Service', 'Service', 'Service', 'Service'
            ],

            'IMEI': [
                'imei', 'IMEI', 'Imei', 'Imei', 'Imei', 'Imei',
                'device_id', 'DEVICE_ID', 'Device_Id', 'Device_Id', 'Device_Id', 'Device_Id',
                'equipment_id', 'EQUIPMENT_ID', 'Equipment_Id', 'Equipment_Id', 'Equipment_Id', 'Equipment_Id'
            ],

            'IMSI': [
                'imsi', 'IMSI', 'Imsi', 'Imsi', 'Imsi', 'Imsi',
                'subscriber_id', 'SUBSCRIBER_ID', 'Subscriber_Id', 'Subscriber_Id', 'Subscriber_Id', 'Subscriber_Id',
                'sim_id', 'SIM_ID', 'Sim_Id', 'Sim_Id', 'Sim_Id', 'Sim_Id'
            ],

            'LAT': [
                'lat', 'LAT', 'Lat', 'Lat', 'Lat', 'Lat',
                'latitude', 'LATITUDE', 'Latitude', 'Latitude', 'Latitude', 'Latitude',
                'lat_coord', 'LAT_COORD', 'Lat_Coord', 'Lat_Coord', 'Lat_Coord', 'Lat_Coord'
            ],

            'LON': [
                'lon', 'LON', 'Lon', 'Lon', 'Lon', 'Lon',
                'longitude', 'LONGITUDE', 'Longitude', 'Longitude', 'Longitude', 'Longitude',
                'lon_coord', 'LON_COORD', 'Lon_Coord', 'Lon_Coord', 'Lon_Coord', 'Lon_Coord'
            ],

            'CELL': [
                'cell', 'CELL', 'Cell', 'Cell', 'Cell', 'Cell',
                'cellid', 'CELLID', 'CellId', 'CellId', 'CellId', 'CellId',
                'cell_id', 'CELL_ID', 'Cell_Id', 'Cell_Id', 'Cell_Id', 'Cell_Id',
                'tower', 'TOWER', 'Tower', 'Tower', 'Tower', 'Tower',
                'base_station', 'BASE_STATION', 'Base_Station', 'Base_Station', 'Base_Station', 'Base_Station'
            ],

            'Location': [
                'location', 'LOCATION', 'Location', 'Location', 'Location', 'Location',
                'loc', 'LOC', 'Loc', 'Loc', 'Loc', 'Loc',
                'place', 'PLACE', 'Place', 'Place', 'Place', 'Place',
                'area', 'AREA', 'Area', 'Area', 'Area', 'Area',
                'site', 'SITE', 'Site', 'Site', 'Site', 'Site'
            ]
        }

        # Create the mapping dictionary
        column_mapping = {}
        for standard_name, variations in column_variations.items():
            for variation in variations:
                # Remove all non-alphanumeric characters and convert to lowercase for matching
                clean_variation = re.sub(r'[^a-zA-Z0-9]', '', variation.lower())
                column_mapping[clean_variation] = standard_name

        return column_mapping

    def normalize_column_name(column_name):
        """
        Normalize a column name by removing special characters and converting to lowercase
        """
        return re.sub(r'[^a-zA-Z0-9]', '', column_name.lower())

    def map_columns_flexible(df):
        """
        Map columns using flexible matching that handles all variations
        """
        column_mapping = create_flexible_column_mapping()

        rename_dict = {}
        for col in df.columns:
            normalized_col = normalize_column_name(col)
            if normalized_col in column_mapping:
                rename_dict[col] = column_mapping[normalized_col]

        if rename_dict:
            df.rename(columns=rename_dict, inplace=True)

        return df

    # Use tuple for immutable cache key
    file_contents = tuple((f.name, f.getvalue()) for f in uploaded_files)

    dfs = []

    for name, content in file_contents:
        from io import BytesIO
        try:
            # First, read the CSV to check column structure
            df_check = pd.read_csv(BytesIO(content), nrows=1)

            # Check if Time column exists before parsing dates (check both original and mapped names)
            parse_dates_cols = []
            if 'Time' in df_check.columns or 'time' in df_check.columns:
                # Use the actual column name that exists
                time_col = 'Time' if 'Time' in df_check.columns else 'time'
                parse_dates_cols = [time_col]

            # Optimize CSV reading with specific dtypes and usecols
            df = pd.read_csv(
                BytesIO(content),
                dtype={
                    'ANumber': 'string', 'BNumber': 'string', 'IMEI': 'string', 'IMSI': 'string',
                    'CELL': 'string', 'LAT': 'float64', 'LON': 'float64', 'Duration': 'float64'
                },
                parse_dates=parse_dates_cols,
                date_format='mixed',  # Use modern date_format instead of deprecated date_parser
                low_memory=False  # Better for smaller files
            )
        except Exception as e:
            st.error(f"Failed to read {name}: {e}")
            continue

        # Optimize column renaming
        df['file_id'] = name

        # Apply flexible column mapping
        df = map_columns_flexible(df)

        # Optimize data types
        numeric_cols = ['LAT', 'LON', 'Duration']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')

        dfs.append(df)

    return dfs

@st.cache_data
def get_all_watchlists():
    return watchlist.load_all_watchlists(".")

# Add comprehensive caching for all analysis functions
@st.cache_data(ttl=1800)
def cached_top_contacts(df, row_limit):
    return analysis_single.top_contacts(df, row_limit)

@st.cache_data(ttl=1800)
def cached_frequent_calls(df, row_limit):
    return analysis_single.frequent_calls(df, row_limit)

@st.cache_data(ttl=1800)
def cached_international_numbers(df):
    return analysis_single.international_numbers(df)

@st.cache_data(ttl=1800)
def cached_missed_calls(df):
    return analysis_single.missed_calls_odd_times(df)

@st.cache_data(ttl=1800)
def cached_burst_calls(df):
    return analysis_single.burst_short_calls(df)

@st.cache_data(ttl=1800)
def cached_hopping(df):
    return analysis_single.imei_imsi_hopping(df)

@st.cache_data(ttl=1800)
def cached_entropy(df):
    return analysis_single.calculate_entropy_location(df)

@st.cache_data(ttl=1800)
def cached_reciprocity(df):
    return analysis_single.reciprocity_ratios(df)

@st.cache_data(ttl=1800)
def cached_watchlist(df, wl_numbers, wl_imeis, wl_imsis):
    return watchlist.check_against_watchlists(df, wl_numbers, wl_imeis, wl_imsis)

@st.cache_data(ttl=1800)
def cached_short_codes(df):
    return analysis_single.short_code_interactions(df)

@st.cache_data(ttl=1800)
def cached_suspicious(df):
    return analysis_single.suspicious_timing(df)

@st.cache_data(ttl=1800)
def cached_temporal(df):
    return analysis_single.temporal_patterns(df)

@st.cache_data(ttl=1800)
def cached_activity_hour(df):
    return analysis_single.activity_by_hour(df)

@st.cache_data
def run_common_numbers(dfs, min_files, row_limit): return analysis_multi.common_numbers(dfs, min_files=min_files, row_limit=row_limit)
@st.cache_data
def run_common_locations(dfs, min_files): return analysis_multi.common_locations(dfs, min_files=min_files)
@st.cache_data
def run_common_imeis(dfs, min_files): return analysis_multi.common_imeis(dfs, min_files=min_files)
@st.cache_data
def run_international_numbers_all(dfs): return analysis_multi.international_numbers_all(dfs, analysis_single.is_international_number)
@st.cache_data
def run_watchlist_matches_all(dfs, wl_numbers, wl_imeis, wl_imsis): return analysis_multi.watchlist_matches_all(dfs, wl_numbers, wl_imeis, wl_imsis)


# ============================================================
# CDR FORMATTER (Streamlit version of CDR_formator.py)
# Adds a second workflow: map columns -> convert -> download
# ============================================================

STANDARD_COLUMNS = [
    "id", "type", "anumber", "AName", "bnumber", "BName",
    "time", "duration", "imei", "imsi",
    "location", "lat", "lon"
]

def _formatter_process_df(df: pd.DataFrame) -> pd.DataFrame:
    """Apply the same post-processing rules used in CDR_formator.py."""
    df = df.copy()

    # Normalize "type" column for Incoming/Outgoing values
    if 'type' in df.columns:
        df['type'] = df['type'].apply(
            lambda x: (str(x).strip() + " call")
            if str(x).strip() in ["InComing", "Outgoing"] else x
        )

    def parse_lat_lon(row, col):
        if col in row and isinstance(row[col], str):
            parts = row[col].split('|')
            parts = [p.strip() for p in parts if p.strip()]
            if len(parts) == 2:
                row['lat'] = parts[0]
                row['lon'] = parts[1]
            elif len(parts) == 3:
                # location|lat|lon
                row['location'] = parts[0] if 'location' in row else row.get('location', None)
                row['lat'] = parts[1]
                row['lon'] = parts[2]
        return row

    if 'lat' in df.columns:
        df = df.apply(lambda row: parse_lat_lon(row, 'lat'), axis=1)

    if 'lon' in df.columns:
        df = df.apply(lambda row: parse_lat_lon(row, 'lon'), axis=1)

    # Attempt to convert lat and lon to float if possible
    if 'lat' in df.columns:
        df['lat'] = pd.to_numeric(df['lat'], errors='coerce')
    if 'lon' in df.columns:
        df['lon'] = pd.to_numeric(df['lon'], errors='coerce')

    return df

def _formatter_convert_df(input_df: pd.DataFrame, mapping: dict) -> pd.DataFrame:
    """Create a standardized dataframe from input_df based on mapping."""
    output_df = pd.DataFrame()
    output_df["id"] = range(1, len(input_df) + 1)

    # Map other columns
    for std_col in STANDARD_COLUMNS[1:]:
        if std_col in mapping and mapping[std_col] in input_df.columns:
            output_df[std_col] = input_df[mapping[std_col]]
        else:
            output_df[std_col] = None

    # Default names for AName/BName if not mapped but numbers are mapped
    need_name_map = False
    if "AName" not in mapping and "anumber" in mapping:
        need_name_map = True
    if "BName" not in mapping and "bnumber" in mapping:
        need_name_map = True

    if need_name_map:
        unique_nums = set()
        if "anumber" in mapping and mapping["anumber"] in input_df.columns:
            unique_nums.update(input_df[mapping["anumber"]].dropna().astype(str))
        if "bnumber" in mapping and mapping["bnumber"] in input_df.columns:
            unique_nums.update(input_df[mapping["bnumber"]].dropna().astype(str))

        sorted_nums = sorted(unique_nums)
        num_to_index = {num: i + 1 for i, num in enumerate(sorted_nums)}

        if "AName" not in mapping and "anumber" in mapping:
            output_df["AName"] = output_df["anumber"].astype(str).map(
                lambda x: f"Aname_{num_to_index.get(x, 'Unknown')}" if pd.notna(x) else "Unknown"
            )

        if "BName" not in mapping and "bnumber" in mapping:
            output_df["BName"] = output_df["bnumber"].astype(str).map(
                lambda x: f"Bname_{num_to_index.get(x, 'Unknown')}" if pd.notna(x) else "Unknown"
            )

    # If 'time' wasn't mapped but a start-time like column was mapped (common legacy naming),
    # try to populate 'time' from any mapped column that looks like time/date.
    if output_df.get("time") is None or output_df["time"].isna().all():
        # Candidate columns in output_df that might already contain time
        for cand in ["starttime", "StartTime", "call_time", "timestamp", "date_time", "datetime"]:
            if cand in output_df.columns and output_df[cand].notna().any():
                output_df["time"] = output_df[cand]
                break

    output_df = _formatter_process_df(output_df)

    # Enforce final output order exactly as required
    for col in STANDARD_COLUMNS:
        if col not in output_df.columns:
            output_df[col] = None
    output_df = output_df[STANDARD_COLUMNS]

    return output_df

def formatter_ui():
    st.header("🧩 CDR Formatter")
    st.caption("Upload a CSV/Excel file, map your columns to the standard schema, preview, then download a standardized CSV.")

    fmt_file = st.file_uploader(
        "Upload input file (CSV / Excel)",
        type=["csv", "xlsx", "xls"],
        accept_multiple_files=False,
        key="formatter_uploader"
    )

    if not fmt_file:
        st.info("Please upload one file to begin formatting.")
        return

    # Load input
    try:
        if fmt_file.name.lower().endswith(".csv"):
            input_df = pd.read_csv(fmt_file)
        else:
            input_df = pd.read_excel(fmt_file)
    except Exception as e:
        st.error(f"Failed to read file: {e}")
        return

    st.success(f"Loaded: {fmt_file.name} — {len(input_df):,} rows, {len(input_df.columns)} columns")

    input_cols = list(input_df.columns)

    st.subheader("Column Mapping")
    st.caption("For each standard column, select which column from your input file should map into it. Leave '(None)' to skip.")

    # Mapping widgets in 3 columns (similar to the Tk layout)
    mapping = {}
    opts = ["(None)"] + input_cols

    cols = st.columns(3)
    per_col = (len(STANDARD_COLUMNS) + 2) // 3

    for i, std_col in enumerate(STANDARD_COLUMNS):
        col_idx = i // per_col
        with cols[col_idx]:
            default_idx = 0
            sel = st.selectbox(
                f"{std_col}",
                options=opts,
                index=default_idx,
                key=f"fmt_map_{std_col}"
            )
            if sel != "(None)":
                mapping[std_col] = sel

    # Convert + preview
    try:
        output_df = _formatter_convert_df(input_df, mapping)
    except Exception as e:
        st.error(f"Conversion failed: {e}")
        return

    st.subheader("Standard Format Preview")
    st.caption("Preview of the standardized output (all rows are converted; display below is limited for performance).")
    st.dataframe(output_df.head(500), use_container_width=True)

    csv_bytes = output_df.to_csv(index=False).encode("utf-8")
    out_name = f"{os.path.splitext(fmt_file.name)[0]}_standard.csv"
    st.download_button(
        "⬇️ Download Standardized CSV",
        data=csv_bytes,
        file_name=out_name,
        mime="text/csv",
        key="formatter_download"
    )

# Sidebar: select which workflow to run
st.sidebar.markdown("### 🧭 Mode")
app_mode = st.sidebar.radio(
    "Choose a section:",
    ["Analysis", "CDR Formatter"],
    index=0,
    key="app_mode_selector"
)

if app_mode == "CDR Formatter":
    formatter_ui()
    st.stop()

uploaded_files = st.file_uploader("Upload CDR CSV(s)", accept_multiple_files=True)
if not uploaded_files:
    st.info("Please upload one or more CDR CSV files to begin analysis.")
    st.stop()

# Main content container for stability
with st.container():
    dfs = load_data(uploaded_files)


    # ================================================
    # FINAL & PERMANENT PHONE NUMBER CLEANUP
    # This fixes 923645000020.0 → 923645000020 forever
    # ================================================
    def clean_phone_final(x):
        """Convert any garbage number (float/scientific → clean string"""
        if pd.isna(x):
            return ""
        try:
            if isinstance(x, (int, float)):
                return str(int(x))
            s = str(x).strip()
            if 'e' in s.lower():
                return str(int(float(x)))
            return s.split('.')[0]  # removes .0, .00, .000 etc.
        except:
            return ""


    # Apply to ALL dataframes (single + multi-file mode)
    for i in range(len(dfs)):
        df = dfs[i]
        if 'anumber' in df.columns:
            dfs[i]['anumber'] = df['anumber'].apply(clean_phone_final)
        if 'bnumber' in df.columns:
            dfs[i]['bnumber'] = df['bnumber'].apply(clean_phone_final)
        # Also clean uppercase versions if they exist (some files use ANumber/BNumber)
        if 'ANumber' in df.columns:
            dfs[i]['ANumber'] = df['ANumber'].apply(clean_phone_final)
        if 'BNumber' in df.columns:
            dfs[i]['BNumber'] = df['BNumber'].apply(clean_phone_final)

    st.success("CDR files loaded and phone numbers cleaned successfully!")





    wl_numbers, wl_imeis, wl_imsis, _ = get_all_watchlists()

    st.sidebar.markdown("### ➡️ Analysis Settings")
    night_start = st.sidebar.number_input(
        "Night starts at (24h):", 0, 23, 18, key="night_start_num"
    )
    night_end = st.sidebar.number_input(
        "Night ends at (24h):", 0, 23, 6, key="night_end_num"
    )
    row_limit = st.sidebar.selectbox(
        "Row limit for tables:", [10, 20, 50, "All"], index=0, key="row_limit_select"
    )

    # Add toggle for community rectangles in Analysis Settings
    show_community_rectangles = st.sidebar.checkbox("Show Community Groups (Dashed Rectangles)", value=False, help="Toggle to show/hide community grouping rectangles in the social graph")

    min_files = 1

    if len(dfs) > 1:
        min_files_slider_max = max(2, len(dfs))
        if len(dfs) == 2:
            min_files = 2
            st.sidebar.markdown(f"Minimum files for commonality: {min_files} (only 2 files uploaded)")
        else:
            min_files = st.sidebar.slider(
                "Minimum files for commonality:",
                2,
                min_files_slider_max,
                2,
                key="min_files_slider"  # <-- add unique key!
            )

    st.sidebar.markdown("### Movement Map Date Range")
    if dfs:
        df_temp = pd.concat(dfs, ignore_index=True)
        if 'Time' in df_temp.columns:
            df_temp['dt'] = pd.to_datetime(df_temp['Time'], errors='coerce')
            min_date = df_temp['dt'].min().date() if not df_temp['dt'].isna().all() else datetime.now().date()
            max_date = df_temp['dt'].max().date() if not df_temp['dt'].isna().all() else datetime.now().date()
        else:
            min_date = max_date = datetime.now().date()
    else:
        min_date = max_date = datetime.now().date()

    date_range = st.sidebar.date_input("Select date range for map:", [min_date, max_date], min_value=min_date, max_value=max_date)
    st.sidebar.markdown("### Movement Map Labeling Sensitivity")
    min_dist_km = st.sidebar.slider("Minimum distance (km) between numbered points:", 0, 50, 5, 1)
    min_time_hr = st.sidebar.slider("Minimum time gap (hours) between numbered points (0 = all points):", 0, 24, 1, 1)


def show_analysis_section(header, caption, df_or_fig, kind="dataframe", empty_msg="No data found."):
    st.header(header)
    st.caption(caption)
    if kind == "dataframe":
        if isinstance(df_or_fig, pd.DataFrame) and not df_or_fig.empty:
            st.dataframe(df_or_fig, use_container_width=True)
        else:
            st.info(empty_msg)
    elif kind == "plot":
        if df_or_fig is not None:
            st.plotly_chart(df_or_fig, use_container_width=True)
        else:
            st.info(empty_msg)

# ---------- SINGLE CDR ANALYSIS ----------
if not dfs:
    st.error("No valid CDR files were loaded. Please check your file format and try again.")
    st.stop()

if len(dfs) == 1:
    base_name = os.path.splitext(uploaded_files[0].name)[0]
    # Analysis container for stability
    with st.container():
        df = dfs[0].copy()
        bname_map = {}

        # Create comprehensive mapping for both A and B numbers
        if 'ANumber' in df.columns and 'AName' in df.columns:
            a_mapping = df[['ANumber', 'AName']].dropna().set_index('ANumber')['AName'].to_dict()
            bname_map.update(a_mapping)

        if 'BNumber' in df.columns and 'BName' in df.columns:
            b_mapping = df[['BNumber', 'BName']].dropna().set_index('BNumber')['BName'].to_dict()
            bname_map.update(b_mapping)
        file_titles = {'default': os.path.splitext(uploaded_files[0].name)[0]}
        map_df = df.copy()
        if 'Time' in map_df.columns:
            map_df['dt'] = pd.to_datetime(map_df['Time'], errors='coerce')
            if date_range and len(date_range) == 2:
                start_date, end_date = date_range
                map_df = map_df[map_df['dt'].dt.date.between(start_date, end_date)]

        tc = cached_top_contacts(df.copy(), row_limit)
        fc = cached_frequent_calls(df.copy(), row_limit)
        intl = cached_international_numbers(df.copy())
        missed = cached_missed_calls(df.copy())
        burst = cached_burst_calls(df.copy())
        hopping = cached_hopping(df.copy())
        entropy = cached_entropy(df.copy())
        reciprocity = cached_reciprocity(df.copy())
        wl = cached_watchlist(df.copy(), wl_numbers, wl_imeis, wl_imsis)
        short_codes = cached_short_codes(df.copy())
        suspicious = cached_suspicious(df.copy())
        temporal = cached_temporal(df.copy())

        show_analysis_section("Top Contacts 📞", "Numbers contacted most often (calls/texts).", tc, empty_msg="No top contacts found in this CDR.")
        show_analysis_section("Frequent Calls 🔍", "Numbers called most frequently (texts excluded).", fc, empty_msg="No frequent calls found.")
        activity_hour_df = cached_activity_hour(df.copy())
        activity_hour_fig = None
        if not activity_hour_df.empty:
            activity_hour_fig = px.bar(
            activity_hour_df,
            x="hour",
            y="Events",
            color="color",
            color_discrete_map="identity",
            title="Activity by Hour"
            )
        if activity_hour_fig is not None:
            activity_hour_fig.update_layout(showlegend=False, plot_bgcolor="white")

        show_analysis_section("Activity by Hour ⏰", "Distribution of all communications by hour.", activity_hour_fig, kind="plot", empty_msg="No activity data to display.")

        if 'Type' in df.columns:
           type_counts = df['Type'].value_counts().reset_index()
           type_counts.columns = ['Type', 'Count']

        # Define a color mapping (adjust keys as per your data!)
           color_map = {
           # Calls (bold, warm tones)
           'callout': '#FF0000',      # Pure Red (outgoing - urgent)
           'callin': '#FFA500',       # Lime Green (incoming - answered)

           # SMS (cool, vibrant tones)
           'smsout': '#1E90FF',       # Dodger Blue (outgoing - clear action)
           'smsin': '#A9A9A9',        # Medium Purple (incoming - distinct from blue)

           # Messaging/Data (branded & tech-inspired)
           'whatsapp': '#25D366',     # WhatsApp Green (brand-aligned)
           'data': '#8A2BE2',         # Blue Violet (tech/data vibe)

           # Miscellaneous (neutral)
           'other': '#A9A9A9',        # Dark Gray (muted, secondary)
           }


        # Use the color map. Any Type not in color_map gets a default color
           type_dist_fig = px.pie(
           type_counts,
           names='Type',
           values='Count',
           title="Type Distribution",
           color='Type',
           color_discrete_map=color_map
           ) if not type_counts.empty else None
           type_dist_fig.update_layout(
               showlegend=True,
               plot_bgcolor="white",
               font=dict(color="black", size=20, family="Arial", weight="bold"),
               legend=dict(
                   font=dict(size=18, family="Arial", color="black", weight="bold")
               )
           )
           # Update text labels font
           type_dist_fig.update_traces(
               textfont=dict(size=18, family="Arial", color="black", weight="bold")
           )
        else:
           type_dist_fig = None

        show_analysis_section(
           "Call/SMS Type Distribution",
           "Pie chart breakdown by type (calls, SMS, etc.).",
           type_dist_fig,
           kind="plot",
           empty_msg="No 'Type' column found in data."
           )


        show_analysis_section("International Numbers 🌍", "All valid international (non-Pakistani) numbers.", intl, empty_msg="No international numbers found.")
        show_analysis_section("Missed Calls at Odd Times 🕐", "Missed calls during late-night or early-morning.", missed, empty_msg="No missed calls at odd times found.")
        show_analysis_section("Burst Short Calls 🚦", "Very short duration calls (10s or less).", burst, empty_msg="No burst short calls found.")
        show_analysis_section("IMEI/IMSI Hopping 🔄", "Same number used with multiple devices/SIMs.", hopping, empty_msg="No IMEI/IMSI hopping detected.")
        show_analysis_section("Movement Entropy 📊", "How predictable/unpredictable movement is (Higher Value: Less Predictable Mov)", entropy, empty_msg="No movement entropy data available.")
        show_analysis_section("Communication Imbalance 📡", "Highly one-sided communication pairs.", reciprocity, empty_msg="No significant imbalances found.")
        show_analysis_section("W1 List 🚨", "Numbers/IMEIs/IMSIs found on W1 List.", wl, empty_msg="No W1 matches found.")

        import plotly.graph_objects as go

        if isinstance(temporal, pd.DataFrame) and not temporal.empty:
           fig = go.Figure()
           # Use clear, different colors for Calls and SMS
           color_map = {
           'Call': '#922B21',  # Muted deep red
           'SMS': '#2874A6',   # Muted steel blue
           }
        if isinstance(temporal, pd.DataFrame) and 'Call' in temporal.columns:
            fig.add_trace(go.Scatter(
                x=temporal['date'], y=temporal['Call'],
                mode='lines+markers', name='Calls',
                line=dict(color=color_map['Call'], width=3),
                marker=dict(symbol='circle', size=7, color=color_map['Call'])
            ))
        if isinstance(temporal, pd.DataFrame) and 'SMS' in temporal.columns:
            fig.add_trace(go.Scatter(
                x=temporal['date'], y=temporal['SMS'],
                mode='lines+markers', name='SMS',
                line=dict(color=color_map['SMS'], width=3, dash='dot'),
                marker=dict(symbol='square', size=7, color=color_map['SMS'])
            ))
            fig.update_layout(
            title="Daily Activity: Calls vs. SMS",
            xaxis_title="Date",
            yaxis_title="Activity Count",
            plot_bgcolor="white",
            legend_title="Type",
            hovermode="x unified",
            font=dict(family="Arial", size=12)
            )
            show_analysis_section(
            "Temporal Activity Patterns 📅",
            "Communication activity per day.",
            fig, kind="plot", empty_msg="No temporal data available."
            )
        else:
            show_analysis_section(
            "Temporal Activity Patterns 📅",
            "Communication activity per day.",
            None, kind="plot", empty_msg="No temporal data available."
            )

        # Suspicious Timing: table (with row limit) and chart(s)
        show_analysis_section(
            "Suspicious Timing Patterns ⏱️",
            "Regular-interval (e.g. every 30min) communications.",
            limit_table(suspicious, row_limit),
            empty_msg="No suspicious timing patterns detected."
        )
        # If any suspicious data, show charts as well
        if not suspicious.empty:
            suspicious_hist = suspicious_time_diff_histogram(suspicious)
            suspicious_timeline = suspicious_timeline_scatter(suspicious)
            if suspicious_hist:
                st.plotly_chart(suspicious_hist, use_container_width=True)
            if suspicious_timeline:
                st.plotly_chart(suspicious_timeline, use_container_width=True)

        show_analysis_section("Short Code Interactions 📟", "Interactions with short codes (4-5 digits).", short_codes, empty_msg="No short code interactions found.")

        # Define tables for export
        tables = {
           "Top Contacts": limit_table(tc, row_limit),
           "Frequent Calls": limit_table(fc, row_limit),
           "International Numbers": limit_table(intl, row_limit),
           "Missed Calls at Odd Times": limit_table(missed, row_limit),
           "Burst Short Calls": limit_table(burst, row_limit),
           "IMEI/IMSI Hopping": limit_table(hopping, row_limit),
           "Movement Entropy": limit_table(entropy, row_limit),
           "Communication Imbalance": limit_table(reciprocity, row_limit),
           "Watchlist Matches": limit_table(wl, row_limit),
           "Short Code Interactions": limit_table(short_codes, row_limit),
        }

        # Social Graph section - Consolidated layout
        with st.container():
            st.header("Social Graph 🔗")
            st.caption("Network of connections: larger circles = more connections.")
            node_limit_str = st.selectbox("Show social graph for:", ["Top 20", "Top 30", "Top 50", "All"], index=0)
            top_n = 20 if node_limit_str == "All" else int(node_limit_str.split()[1])
            if {'ANumber','BNumber'}.issubset(df.columns):
                graph_fig = geo.build_link_graph_geo(df, top_n=top_n, mode="single", file_ids={uploaded_files[0].name:uploaded_files[0].name}, bname_map=bname_map, file_titles=file_titles, show_community_rectangles=show_community_rectangles)
            else:
                graph_fig = None
                st.info("Not enough data to display social graph.")

            if graph_fig is not None:
                st.plotly_chart(graph_fig, use_container_width=True)

        # Movement Map section - Consolidated layout to eliminate blank space
        with st.container():
            st.header("Movement Map (BTS) 🗺️")
            st.caption("Visualizes locations colored by day/night. Red star = most frequent night location (probable home).")

            # Add color legend directly under the caption
            st.markdown("""
            **🎨 Color Guide:**
            - ⚫ **Black**: Night Activities
            - 🟠 **Orange**: Day Activities  
            - 🔴 **Red Star**: Probable Home Location
            """)

            with st.spinner("🗺️ Generating movement map..."):
                map_obj = geo.plot_map(map_df, night_start, night_end, min_dist_km=min_dist_km, min_time_hr=min_time_hr, mode="single")

            if map_obj:
                st_folium(map_obj, width=1200, height=600, returned_objects=[])
            else:
                st.info("No valid location/time data for map.")

            # Export section immediately after map with minimal spacing
            st.markdown("### 📤 Export Dashboard")

            # Use columns for compact layout
            export_col1, export_col2, export_col3 = st.columns(3)

            with export_col1:
                if st.button("Export Dashboard PDF", key="pdf_export_single"):
                    with st.spinner("Generating PDF..."):
                        # Use cached images if available, otherwise generate
                        graph_img_path = get_image_path(graph_fig, "graph_export")
                        map_img_path = get_map_path(map_obj, "map_export")
                        activity_hour_path = get_image_path(activity_hour_fig if 'activity_hour_fig' in locals() else None, "activity_hour_export")
                        type_dist_path = get_image_path(type_dist_fig if 'type_dist_fig' in locals() else None, "type_dist_export")
                        temporal_path = get_image_path(fig if 'fig' in locals() else None, "temporal_export")
                        pdf_path = pdf.generate_dashboard_pdf(
                            tables=tables, graph_img=graph_img_path, map_img=map_img_path,
                            activity_hour_chart=activity_hour_path,
                            type_distribution_chart=type_dist_path,
                            temporal_chart=temporal_path
                        )
                        with open(pdf_path, "rb") as f:
                            st.download_button("Download PDF", f, file_name=f"{base_name}.pdf")

            with export_col2:
                if st.button("Export Dashboard DOCX", key="docx_export_single"):
                    with st.spinner("Generating DOCX..."):
                        graph_img_path = get_image_path(graph_fig, "graph_export")
                        map_img_path = get_map_path(map_obj, "map_export")
                        activity_hour_path = get_image_path(activity_hour_fig if 'activity_hour_fig' in locals() else None, "activity_hour_export")
                        type_dist_path = get_image_path(type_dist_fig if 'type_dist_fig' in locals() else None, "type_dist_export")
                        temporal_path = get_image_path(fig if 'fig' in locals() else None, "temporal_export")
                        docx_path = docx_export.generate_dashboard_docx(
                            tables=tables, graph_img=graph_img_path, map_img=map_img_path,
                            activity_hour_chart=activity_hour_path,
                            type_distribution_chart=type_dist_path,
                            temporal_chart=temporal_path,
                            a_number=df['ANumber'].iloc[0] if 'ANumber' in df.columns and not df['ANumber'].empty else "UNKNOWN"
                        )
                        with open(docx_path, "rb") as f:
                            st.download_button("Download DOCX", f, file_name=f"{base_name}_a4.docx")

            with export_col3:
                if st.button("Export A3 Dashboard DOCX", key="a3_export_single"):
                    with st.spinner("Generating A3 DOCX..."):
                        graph_img_path = get_image_path(graph_fig, "graph_a3_export")
                        map_img_path = get_map_path(map_obj, "map_a3_export")
                        # TEMPORARY: Generate high-resolution map for page 2
                        high_res_map_img_path = get_high_res_map_path(map_obj, "map_a3_export")
                        activity_hour_path = get_image_path(activity_hour_fig if 'activity_hour_fig' in locals() else None, "activity_hour_a3_export")
                        type_dist_path = get_image_path(type_dist_fig if 'type_dist_fig' in locals() else None, "type_dist_a3_export")
                        temporal_path = get_image_path(fig if 'fig' in locals() else None, "temporal_a3_export")
                        insights = generate_single_insights(tc, fc, entropy, reciprocity, burst, intl, hopping, activity_hour_df, type_counts if 'type_counts' in locals() else None, temporal, wl, suspicious, df)
                        loc_table = docx_export_dashboard.top_locations_table(df, n=5)
                        a_number = df['ANumber'].iloc[0] if 'ANumber' in df.columns and not df['ANumber'].empty else "UNKNOWN"
                        docx_path = export_dashboard_docx_grid(
                            insights=insights,
                            fc=fc.head(5),
                            burst=burst,
                            intl=intl,
                            hopping=hopping,
                            type_counts=type_counts if 'type_counts' in locals() else None,
                            wl=wl,
                            type_dist_fig_path=type_dist_path,
                            activity_hour_fig_path=activity_hour_path,
                            graph_img_path=graph_img_path,
                            map_img_path=map_img_path,
                            temporal_fig_path=temporal_path,
                            single_cdr_df=df,
                            loc_table=loc_table,
                            is_multi=False,
                            a_number=a_number,
                            high_res_map_img_path=high_res_map_img_path  # TEMPORARY: High-res map for page 2
                        )
                        with open(docx_path, "rb") as f:
                            st.download_button("Download A3 Dashboard DOCX", f, file_name=f"{base_name}_a3.docx")



# ---------- MULTI-CDR ANALYSIS ----------
elif len(dfs) > 1:

    min_files_slider_max = max(2, len(dfs))
    if len(dfs) == 2:
        min_files = 2
        st.sidebar.markdown(f"Minimum files for commonality: {min_files} (only 2 files uploaded)")
    else:
        min_files = st.sidebar.slider("Minimum files for commonality:", 2, min_files_slider_max, 2)

    st.sidebar.markdown("### Common Location Time Window")
    common_loc_time_window = st.sidebar.slider(
        "Max time gap (hours) to count a meeting at a common location:",
        min_value=0, max_value=24, value=1, step=1,
        help="If two different files have events at the same location within this number of hours, it will be considered a 'meeting'."
    )
    df_union = pd.concat(dfs, ignore_index=True)
    bname_map = {}

    # Create comprehensive mapping for both A and B numbers
    if 'ANumber' in df_union.columns and 'AName' in df_union.columns:
        a_mapping = df_union[['ANumber', 'AName']].dropna().set_index('ANumber')['AName'].to_dict()
        bname_map.update(a_mapping)

    if 'BNumber' in df_union.columns and 'BName' in df_union.columns:
        b_mapping = df_union[['BNumber', 'BName']].dropna().set_index('BNumber')['BName'].to_dict()
        bname_map.update(b_mapping)
    file_titles = {f.name: os.path.splitext(f.name)[0] for f in uploaded_files}
    map_df_union = df_union.copy()
    map_df_union['dt'] = pd.to_datetime(map_df_union['Time'], errors='coerce')
    if date_range and len(date_range) == 2:
        start_date, end_date = date_range
        map_df_union = map_df_union[map_df_union['dt'].dt.date.between(start_date, end_date)]

    common_nums = run_common_numbers(dfs, min_files, row_limit)
    common_locs = run_common_locations(dfs, min_files)
    if common_locs:
        loc_table = analysis_multi.table_from_set("Location/CELL", common_locs, dfs=dfs, file_ids={f.name: f.name for f in uploaded_files}, title="CDRs", row_limit=row_limit)
    else:
        loc_table = pd.DataFrame()
    common_imeis = run_common_imeis(dfs, min_files)
    if common_imeis:
        imei_table = analysis_multi.table_from_set("IMEI", common_imeis, dfs=dfs, file_ids={f.name: f.name for f in uploaded_files}, title="CDRs", row_limit=row_limit)
    else:
        imei_table = pd.DataFrame()
    intl = run_international_numbers_all(dfs)
    wl_table = run_watchlist_matches_all(dfs, wl_numbers, wl_imeis, wl_imsis)

    show_analysis_section("Common Numbers Across Files (CDRs)", f"Numbers present in at least {min_files} of the uploaded files.", common_nums, empty_msg=f"No numbers found in at least {min_files} files.")
    show_analysis_section("Common Locations/Cells Across Files (CDRs)", f"Cell towers present in at least {min_files} files.", loc_table, empty_msg=f"No common locations found in at least {min_files} files.")
    show_analysis_section("Common IMEIs Across Files (CDRs)", f"IMEIs present in at least {min_files} files.", imei_table, empty_msg=f"No common IMEIs found in at least {min_files} files.")
    show_analysis_section("International Numbers (All Files) 🌍", "All international numbers found in any file.", intl, empty_msg="No international numbers found.")
    show_analysis_section("W1 List (All Files) 🚨", "W1 hits across all uploaded files.", wl_table, empty_msg="No W1 matches found.")

    # Hierarchical Association Graph - Consolidated layout
    with st.container():
        st.header("Hierarchical Association Graph 🔗")
        st.caption(f"Focus on key Key Actors (mobile numbers) and their relationships across {len(dfs)} files.")

        # Add guiding information about groups and communities
        st.markdown("""
        **📋 Graph Interpretation Guide:**
        - **Dashed Rectangles**: Enclose communities/groups of closely connected contacts
        - **Node Colors**: Indicate Key Actor importance and cross-file presence
        - **Node Size**: Reflects connection count and influence level
        - **Connections**: Show communication relationships between contacts
        - **Bridge Nodes**: Orange nodes that connect different communities (high betweenness centrality)
        - **Betweenness Centrality**: Purple nodes act as critical communication bridges between groups
        - **PageRank Influence**: Red shades indicate nodes with high communication influence
        """)

        # Analysis controls
        # Simplified interface - only social graph needed
        st.caption("🔍 Social graph analysis focuses on cross-file Key Actors and their communication patterns.")

        graph_fig = None
        if {'ANumber','BNumber'}.issubset(df_union.columns):
           file_counts = analysis_multi.number_file_counts(dfs)
           graph_fig = geo.build_link_graph_geo(
            df_union,
            top_n=50,  # Increased to show more nodes
            mode="multi",
            highlight_nodes=None,  # Remove highlight filter to show all Key Actors
            file_counts=file_counts,
            file_ids={f.name: f.name for f in uploaded_files},
            bname_map=bname_map,
            file_titles=file_titles,
            show_community_rectangles=show_community_rectangles
            )

        # Enhanced social graph with Key Actor focus
        if graph_fig is not None:
           st.plotly_chart(graph_fig, use_container_width=True)
        else:
           st.info("Not enough data for social graph.")

        # Social Graph Only - No additional charts needed
        if len(dfs) > 1:
            st.info("📊 Social graph shows cross-file Key Actors and their communication patterns.")

    # Add meeting analysis summary
    if common_locs and len(common_locs) > 0:
        with st.spinner("🗺️ Generating meeting map..."):
            # Clear cache to ensure new colors are applied
            st.cache_data.clear()
            # Add cache-busting parameter to force refresh with new colors
            map_obj, meeting_table = geo_enhanced.plot_enhanced_multi_map(
        map_df_union,
        night_start,
        night_end,
        min_dist_km=min_dist_km,
        min_time_hr=common_loc_time_window,
        mode="multi",
        common_locations=common_locs
        )

        if map_obj is not None:
                # Use container to control spacing tightly - include header, caption, and color guide
                with st.container():
                    # 1) Put the header & caption inside the container
                    st.header("Movement Map of Common Locations (BTS) 🗺️ - Time Based Window")
                    st.caption("Locations where users from different files appeared at the same time.")

                    # 2) Add color guide inside container
                    st.markdown("""
                    **🎨 Color Guide:**
                    - 🔴 **Dark Red**: 2 people meeting
                    - 🟠 **Dark Orange**: 3 people meeting  
                    - 🔵 **Navy Blue**: 4 people meeting
                    - 🟢 **Dark Green**: 5+ people meeting
                    
                    **💡 Circle Size:** Larger circles indicate more participants
                    """)

                    # 3) The map
                    try:
                        st_folium(map_obj, width=1200, height=600, returned_objects=[])
                    except Exception as e:
                        st.error(f"Map rendering error: {e}")
                        st.info("Trying to display map with fallback settings...")
                        # Create a simple fallback map
                        import folium
                        fallback_map = folium.Map(
                            location=[30.3753, 69.3451],  # Pakistan center
                            zoom_start=6,
                            prefer_canvas=True
                        )
                        st_folium(fallback_map, width=1200, height=600, returned_objects=[])

                    # 4) Meeting insights directly below
                    if meeting_table is not None and meeting_table != "No meetings found in the analyzed data.":
                        st.markdown("### 🧠 Meeting Analysis Insights")
                        # Replace single newlines with double newlines for proper markdown formatting
                        formatted_insights = meeting_table.replace('\n', '\n\n')
                        st.markdown(formatted_insights)
                    else:
                        st.info("No meetings found to analyze.")

                    # 5) Export controls right after with minimal spacing
                    st.markdown("### 📤 Export Dashboard")

                    # Define tables for export
                    tables = {
                       "Common Numbers (CDRs)": limit_table(common_nums, row_limit),
                       "Common Locations/Cells (CDRs)": limit_table(loc_table, row_limit),
                       "Common IMEIs (CDRs)": limit_table(imei_table, row_limit),
                       "International Numbers (All Files)": limit_table(intl, row_limit),
                       "Watchlist Matches (All Files)": limit_table(wl_table, row_limit),
                    }

                    col1, col2, col3 = st.columns(3)

                    with col1:
                        if st.button("Export Dashboard PDF", key="pdf_export"):
                            with st.spinner("Generating PDF..."):
                                graph_img_path = get_image_path(graph_fig, "graph_export")
                                map_img_path = get_map_path(map_obj, "map_export")
                                activity_hour_path = get_image_path(activity_hour_fig if 'activity_hour_fig' in locals() else None, "activity_hour_export")
                                type_dist_path = get_image_path(type_dist_fig if 'type_dist_fig' in locals() else None, "type_dist_export")
                                temporal_path = get_image_path(fig if 'fig' in locals() else None, "temporal_export")
                                pdf_path = pdf.generate_dashboard_pdf(
                                    tables=tables, graph_img=graph_img_path, map_img=map_img_path,
                                    activity_hour_chart=activity_hour_path,
                                    type_distribution_chart=type_dist_path,
                                    temporal_chart=temporal_path
                                )
                                with open(pdf_path, "rb") as f:
                                    st.download_button("Download PDF", f, file_name="cdr_dashboard.pdf")

                    with col2:
                        if st.button("Export Dashboard DOCX", key="docx_export"):
                            with st.spinner("Generating DOCX..."):
                                graph_img_path = get_image_path(graph_fig, "graph_export")
                                map_img_path = get_map_path(map_obj, "map_export")
                                activity_hour_path = get_image_path(activity_hour_fig if 'activity_hour_fig' in locals() else None, "activity_hour_export")
                                type_dist_path = get_image_path(type_dist_fig if 'type_dist_fig' in locals() else None, "type_dist_export")
                                temporal_path = get_image_path(fig if 'fig' in locals() else None, "temporal_export")
                                docx_path = docx_export.generate_dashboard_docx(
                                    tables=tables, graph_img=graph_img_path, map_img=map_img_path,
                                    activity_hour_chart=activity_hour_path,
                                    type_distribution_chart=type_dist_path,
                                    temporal_chart=temporal_path,
                                    a_number=f"MULTI-{len(uploaded_files)}_FILES"
                                )
                                with open(docx_path, "rb") as f:
                                    st.download_button("Download DOCX", f, file_name="cdr_dashboard.docx")

                    with col3:
                        if st.button("Export A3 Dashboard DOCX"):
                            with st.spinner("Generating A3 DOCX..."):
                                graph_img_path = get_image_path(graph_fig, "graph_a3_export")
                                map_img_path = get_map_path(map_obj, "map_a3_export")
                                activity_hour_path = get_image_path(activity_hour_fig if 'activity_hour_fig' in locals() else None, "activity_hour_a3_export")
                                type_dist_path = get_image_path(type_dist_fig if 'type_dist_fig' in locals() else None, "type_dist_a3_export")
                                temporal_path = get_image_path(fig if 'fig' in locals() else None, "temporal_a3_export")
                                if len(dfs) == 1:
                                    insights = generate_single_insights(tc, fc, entropy, reciprocity, burst, intl, hopping, activity_hour_df, type_counts if 'type_counts' in locals() else None, temporal, wl, suspicious, df)
                                    loc_table = docx_export_dashboard.top_locations_table(df, n=5)
                                    a_number = df['ANumber'].iloc[0] if 'ANumber' in df.columns and not df['ANumber'].empty else "UNKNOWN"
                                    docx_path = export_dashboard_docx_grid(
                                        insights=insights,
                                        fc=fc.head(5),
                                        burst=burst,
                                        intl=intl,
                                        hopping=hopping,
                                        type_counts=type_counts if 'type_counts' in locals() else None,
                                        wl=wl,
                                        type_dist_fig_path=type_dist_path,
                                        activity_hour_fig_path=activity_hour_path,
                                        graph_img_path=graph_img_path,
                                        map_img_path=map_img_path,
                                        temporal_fig_path=temporal_path,
                                        single_cdr_df=df,
                                        loc_table=loc_table,
                                        is_multi=False,
                                        a_number=a_number
                                    )
                                else:
                                    # TEMPORARY: Generate high-resolution map for page 2
                                    high_res_map_img_path = get_high_res_map_path(map_obj, "map_a3_export")
                                    insights = generate_multi_insights(common_nums, common_locs, common_imeis, intl, wl_table, None, meeting_table=meeting_table)
                                    # For multi-mode, use file names as ANumber identifier
                                    file_names = [f.name for f in uploaded_files]
                                    a_number = f"MULTI-{len(file_names)}_FILES" if len(file_names) > 3 else f"MULTI-{'_'.join([f.replace('.csv', '').replace('.xlsx', '') for f in file_names])}"
                                    docx_path = export_dashboard_docx_grid(
                                        insights=insights,
                                        is_multi=True,
                                        multi_fc=common_nums,
                                        multi_common_locs=analysis_multi.table_from_set("Location/CELL", common_locs, dfs=dfs, title="CDRs"),
                                        multi_wl=wl_table,
                                        multi_graph_img_path=graph_img_path,
                                        multi_map_img_path=map_img_path,
                                        high_res_map_img_path=high_res_map_img_path,  # TEMPORARY: High-res map for page 2
                                        a_number=a_number
                                    )
                                with open(docx_path, "rb") as f:
                                    st.download_button("Download A3 Dashboard DOCX", f, file_name="cdr_dashboard_a3.docx")
        else:
            st.info("No valid common location/time data for map.")

# Export section is now handled within the map container to eliminate blank space

# Main execution - only if run directly
if __name__ == "__main__":
    main_app()



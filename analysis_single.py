#analysis_single.py

import pandas as pd
import phonenumbers
from collections import Counter
import numpy as np
import docx_export_dashboard
from docx_export_dashboard import format_date
from datetime import datetime
import eyecon
import plotly.express as px
def format_time(dt):
    """Format time as HHMM (e.g., 1430 for 2:30 PM)."""
    return dt.strftime("%H%M")

def is_valid_number(num):
    try:
        num_str = str(num).strip()
        
        # Handle scientific notation (e.g., 6.40302E+13)
        if 'E' in num_str or 'e' in num_str:
            return False
            
        # Additional checks for garbage data
        if len(num_str) < 7 or len(num_str) > 15:  # Mobile numbers should be 7-15 digits
            return False
        #if num_str.startswith('0') or num_str.startswith('+'):
         #   return False
        if not num_str.isdigit():  # Must be all digits
            return False
        if num_str.startswith('555') or num_str.startswith('444'):  # Common garbage prefixes
            return False
        if len(set(num_str)) < 3:  # Avoid repetitive numbers like 1111111
            return False
        
        # For Pakistani numbers, add +92 prefix if not present
        if len(num_str) == 10 and num_str.startswith('3'):  # Pakistani mobile format
            num_str = '+92' + num_str
        elif len(num_str) == 11 and num_str.startswith('03'):  # Pakistani mobile format with 0
            num_str = '+92' + num_str[1:]
        elif len(num_str) == 12 and num_str.startswith('92'):  # Pakistani mobile format with 92
            num_str = '+' + num_str
        elif len(num_str) == 13 and num_str.startswith('+92'):  # Already formatted
            pass
        else:
            # Try with +92 prefix for other cases
            if not num_str.startswith('+'):
                num_str = '+92' + num_str
            
        n = phonenumbers.parse(num_str, "PK")
        return phonenumbers.is_valid_number(n)
    except Exception:
        return False


def is_international_number(num):
    try:
        num_str = str(int(float(num))).strip()  # Clean to digits only

        # Place print here: after num_str is successfully defined
        print(f"Testing {num_str} → PK valid? {phonenumbers.is_valid_number(n_pk) if 'n_pk' in locals() else 'N/A'}")

        # Step 1: Try as Pakistani (with existing normalization if needed)
        n_pk = phonenumbers.parse(num_str, "PK")
        if phonenumbers.is_valid_number(n_pk) and phonenumbers.region_code_for_number(n_pk) == "PK":
            return False  # Valid Pakistani → not international
    except:
        # Do not place the original print here, as num_str may not be defined if exception occurred on num_str line
        # Instead, use a modified print with original num
        print(f"Testing {num} → PK valid? N/A (Exception occurred)")
        pass  # Not valid Pakistani → try international

    # Step 2: Try as international (add + prefix)
    try:
        n_int = phonenumbers.parse("+" + num_str, None)  # None = international format
        if phonenumbers.is_valid_number(n_int):
            region = phonenumbers.region_code_for_number(n_int)
            # Optional: Place another print here for international check
            print(f"Testing {num_str} → International valid? {phonenumbers.is_valid_number(n_int)}")
            return region is not None and region != "PK"
    except:
        # Safe print without num_str if needed
        print(f"Testing {num} → International valid? N/A (Exception occurred)")
        pass

    return False



def top_contacts(df, row_limit="All"):
    """
    Generate a table of top contacts by frequency of interaction.
    Adds an Eyecon column with API results for the limited set initially.
    """
    df = df.copy()
    if 'BNumber' not in df.columns:
        return pd.DataFrame(columns=["#", "BNumber", "BName", "Count", "Eyecon"])
    df['BNumber'] = df['BNumber'].astype(str)
    df = df[df['BNumber'].apply(is_valid_number)]
    tc = (df.groupby(['BNumber', 'BName'])
          .size().reset_index(name='Count')
          .sort_values('Count', ascending=False))
    tc = tc.reset_index(drop=True)
    tc.insert(0, "#", range(1, 1 + len(tc)))

    limited_tc = tc if row_limit == "All" else tc.head(int(row_limit))
    unique_numbers = limited_tc['BNumber'].astype(str).unique()
    eyecon_results = eyecon.fetch_eyecon_results(unique_numbers)
    tc['Eyecon'] = tc['BNumber'].astype(str).map(lambda x: eyecon_results.get(x, ""))

    if row_limit != "All":
        tc = tc.head(int(row_limit))

    return tc

def frequent_calls(df, row_limit="All"):
    """
    Generate a table of frequent call recipients.
    Adds an Eyecon column with API results for the limited set initially.
    """
    df = df.copy()
    if 'BNumber' not in df.columns or 'Type' not in df.columns:
        return pd.DataFrame(columns=["#", "BNumber", "BName", "Total Calls", "Eyecon"])
    df['BNumber'] = df['BNumber'].astype(str)
    df = df[df['Type'].str.contains('call|voice', case=False, na=False) & df['BNumber'].apply(is_valid_number)]
    fc = (df.groupby(['BNumber', 'BName'])
          .size().reset_index(name='Total Calls')
          .sort_values('Total Calls', ascending=False))
    fc = fc.reset_index(drop=True)
    fc.insert(0, "#", range(1, 1 + len(fc)))

    limited_fc = fc if row_limit == "All" else fc.head(int(row_limit))
    unique_numbers = limited_fc['BNumber'].astype(str).unique()
    eyecon_results = eyecon.fetch_eyecon_results(unique_numbers)
    fc['Eyecon'] = fc['BNumber'].astype(str).map(lambda x: eyecon_results.get(x, ""))

    if row_limit != "All":
        fc = fc.head(int(row_limit))

    return fc

def activity_by_hour(df):
    df = df.copy()
    if 'Time' not in df.columns:
        return pd.DataFrame(columns=["#", "hour", "Events", "color"])
    df['dt'] = pd.to_datetime(df['Time'], errors='coerce')
    df = df.dropna(subset=['dt'])
    df['hour'] = df['dt'].dt.hour
    ah = df.groupby('hour').size().reset_index(name='Events')
    ah = ah.reset_index(drop=True)
    ah.insert(0, "#", range(1, 1 + len(ah)))
    # Assign colors
    sorted_ah = ah.sort_values(by='Events', ascending=False)
    top3_hours = sorted_ah['hour'].values[:3]
    next3_hours = sorted_ah['hour'].values[3:6]
    def assign_color(hour):
        if hour in top3_hours:
            return '#800000'  # Maroon Red
        elif hour in next3_hours:
            return '#FFA500'  # Orange
        else:
            return '#A9A9A9'  # Light Gray
    ah['color'] = ah['hour'].apply(assign_color)
    return ah


def international_numbers(df):
    df = df.copy()
    if not {'ANumber', 'BNumber', 'AName', 'BName', 'Type', 'Time'}.issubset(df.columns):
        return pd.DataFrame(columns=["#", "ANumber", "AName", "BNumber", "BName", "Type", "Time"])

    df['BNumber'] = df['BNumber'].astype(str)
    intl_mask = df['BNumber'].apply(is_international_number)
    intl = df[intl_mask][['ANumber', 'AName', 'BNumber', 'BName', 'Type', 'Time']].drop_duplicates()

    # --- NEW: Fetch Eyecon for unique international BNumbers ---
    if not intl.empty:
        unique_bnumbers = intl['BNumber'].astype(str).unique().tolist()
        eyecon_results = eyecon.fetch_eyecon_results(unique_bnumbers)

        # Function to extract Full Name from Eyecon result string
        def extract_full_name(result):
            if not result or "Failed" in result:
                return np.nan
            parts = result.split(" | ")
            for p in parts:
                if p.startswith("Full Name: "):
                    name = p[11:].strip()
                    return name if name and name != "N/A" else np.nan
            return np.nan

        # Map Eyecon full names to a temporary column
        intl['Eyecon_Name'] = intl['BNumber'].astype(str).map(
            lambda x: extract_full_name(eyecon_results.get(x, ""))
        )

        # Update BName with Eyecon name (overwrite if Eyecon has a value)
        intl['BName'] = intl.apply(
            lambda row: row['Eyecon_Name'] if pd.notnull(row['Eyecon_Name']) else row['BName'],
            axis=1
        )

        # Alternative: If you want to fill only if original BName is NaN/empty (keep original otherwise)
        # intl['BName'] = intl['BName'].combine_first(intl['Eyecon_Name'])

        # Drop the temporary column
        intl = intl.drop(columns=['Eyecon_Name'])

    # --- END OF NEW CODE ---

    intl = intl.reset_index(drop=True)
    intl.insert(0, "#", range(1, 1 + len(intl)))
    return intl

def missed_calls_odd_times(df):
    df = df.copy()
    if not {'ANumber', 'BNumber', 'Time', 'Type'}.issubset(df.columns):
        return pd.DataFrame(columns=["#", "ANumber", "BNumber", "Type", "Time"])
    df['ANumber'] = df['ANumber'].astype(str)
    df['BNumber'] = df['BNumber'].astype(str)
    df = df[df['ANumber'].apply(is_valid_number) & df['BNumber'].apply(is_valid_number)]
    df['dt'] = pd.to_datetime(df['Time'], errors='coerce')
    missed = df[df['Type'].str.contains('missed', case=False, na=False) & (
        (df['dt'].dt.hour >= 22) | (df['dt'].dt.hour <= 6)
    )][['ANumber', 'BNumber', 'Type', 'Time']].drop_duplicates()
    missed = missed.reset_index(drop=True)
    missed.insert(0, "#", range(1, 1 + len(missed)))
    return missed
#
def burst_short_calls(df):
    df = df.copy()
    if not {'ANumber', 'BNumber', 'Type', 'Duration'}.issubset(df.columns):
        return pd.DataFrame(columns=["#", "ANumber", "BNumber", "Count"])  # Updated columns for consistency

    df['ANumber'] = df['ANumber'].astype(str)
    df['BNumber'] = df['BNumber'].astype(str)
    df = df[df['ANumber'].apply(is_valid_number) & df['BNumber'].apply(is_valid_number)]
    short_calls = df[
        df['Type'].str.contains('call|voice', case=False, na=False) &
        (pd.to_numeric(df['Duration'], errors='coerce') <= 15)
    ].copy()
    if short_calls.empty:
        return pd.DataFrame(columns=["#", "ANumber", "BNumber", "Count"])  # Early return with consistent columns

    # Concatenate 'ANumber' and 'BNumber' to count unique pairs
    short_calls['call_pair'] = short_calls.apply(
        lambda x: tuple(sorted((x['ANumber'], x['BNumber']))), axis=1
    )
    burst = short_calls.groupby('call_pair').size().reset_index(name='Count')
    burst = burst[burst['Count'] >= 3].copy()

    # Add this check to handle empty burst
    if burst.empty:
        return pd.DataFrame(columns=["#", "ANumber", "BNumber", "Count"])

    burst[['ANumber', 'BNumber']] = pd.DataFrame(burst['call_pair'].tolist(), index=burst.index)
    burst = burst.drop('call_pair', axis=1)
    burst = burst.sort_values('Count', ascending=False).reset_index(drop=True)
    burst.insert(0, "#", range(1, 1 + len(burst)))
    return burst

def is_valid_imei(imei):
    try:
        imei_str = str(int(float(imei)))
        return len(imei_str) in [14, 15] and imei_str != '0'
    except Exception:
        return False

def is_valid_imsi(imsi):
    try:
        imsi_str = str(int(float(imsi)))
        return len(imsi_str) == 15 and imsi_str != '0'
    except Exception:
        return False

def imei_imsi_hopping(df):
    df = df.copy()
    results = []
    # IMEI hopping (same ANumber, multiple IMEIs)
    if 'ANumber' in df.columns and 'IMEI' in df.columns:
        df['ANumber'] = df['ANumber'].astype(str)
        df['IMEI'] = df['IMEI'].astype(str)
        df = df[df['ANumber'].apply(is_valid_number) & df['IMEI'].apply(is_valid_imei)]
        imei_grouped = (
            df.groupby('ANumber')['IMEI']
            .agg([
                ('Count', lambda x: pd.Series(x).nunique()),
                ('IMEIs', lambda x: ', '.join(sorted(set(str(i) for i in x if pd.notnull(i)))))
            ])
            .reset_index()
        )
        imei_grouped = imei_grouped[imei_grouped['Count'] > 1]
        imei_grouped['Type'] = 'IMEI Hopping'
        results.append(imei_grouped[['ANumber', 'IMEIs', 'Count', 'Type']])
    # IMSI hopping (same ANumber, multiple IMSIs)
    if 'ANumber' in df.columns and 'IMSI' in df.columns:
        df['IMSI'] = df['IMSI'].astype(str)
        df = df[df['IMSI'].apply(is_valid_imsi)]
        imsi_grouped = (
            df.groupby('ANumber')['IMSI']
            .agg([
                ('Count', lambda x: pd.Series(x).nunique()),
                ('IMSIs', lambda x: ', '.join(sorted(set(str(i) for i in x if pd.notnull(i)))))
            ])
            .reset_index()
        )
        imsi_grouped = imsi_grouped[imsi_grouped['Count'] > 1]
        imsi_grouped['Type'] = 'IMSI Hopping'
        results.append(imsi_grouped[['ANumber', 'IMSIs', 'Count', 'Type']])
    if results:
        hopping = pd.concat(results, ignore_index=True)
        hopping = hopping.reset_index(drop=True)
        hopping.insert(0, "#", range(1, 1 + len(hopping)))
        return hopping
    # Standardize output columns
    return pd.DataFrame(columns=["#", "ANumber", "IMEIs", "IMSIs", "Count", "Type"])


def calculate_temporal_df(df):
    df = df.copy()
    if 'time' not in df.columns and 'Time' not in df.columns:
        return pd.DataFrame()

    time_col = 'time' if 'time' in df.columns else 'Time'
    type_col = 'type' if 'type' in df.columns else 'Type'

    df['dt'] = pd.to_datetime(df[time_col], errors='coerce')
    df = df.dropna(subset=['dt'])
    df['date'] = df['dt'].dt.date

    # Create a clean, lower-case type column
    df['clean_type'] = df[type_col].astype(str).str.lower()

    # Map known types to categories
    def categorize_event(t):
        t = t.lower()
        if 'call' in t or 'voice' in t:
            return 'Call'
        elif 'sms' in t or 'message' in t:
            return 'SMS'
        elif 'data' in t or t == 'data':
            return 'Data'
        else:
            return 'Other'

    df['mode'] = df['clean_type'].apply(categorize_event)

    # Now count ALL relevant events (Call, SMS, Data)
    relevant = df[df['mode'].isin(['Call', 'SMS', 'Data'])]

    if relevant.empty:
        return pd.DataFrame(columns=['date', 'Call', 'SMS', 'Data'])

    counts = (relevant.groupby(['date', 'mode'])
              .size()
              .unstack(fill_value=0)
              .reset_index())

    # Ensure all three columns exist
    for col in ['Call', 'SMS', 'Data']:
        if col not in counts.columns:
            counts[col] = 0

    # Reorder columns
    counts = counts[['date', 'Call', 'SMS', 'Data']]

    return counts

def calculate_entropy_location(df):
    df = df.copy()
    if 'ANumber' not in df.columns or 'LAT' not in df.columns or 'LON' not in df.columns:
        return pd.DataFrame(columns=["#", "ANumber", "Entropy"])
    
    df = df.dropna(subset=['ANumber', 'LAT', 'LON'])
    
    def shannon_entropy(df_series):
        counts = df_series.value_counts()
        probabilities = counts / len(df_series)
        return -np.sum(probabilities * np.log2(probabilities))

    entropy_df = (df.groupby('ANumber')[['LAT', 'LON']]
                  .apply(lambda x: shannon_entropy(x.apply(tuple, axis=1)))
                  .reset_index(name='Entropy'))
    
    entropy_df = entropy_df.sort_values(by='Entropy', ascending=False)
    entropy_df = entropy_df.reset_index(drop=True)
    entropy_df.insert(0, "#", range(1, 1 + len(entropy_df)))
    return entropy_df

def reciprocity_ratios(df):
    df = df.copy()
    if 'ANumber' not in df.columns or 'BNumber' not in df.columns:
        return pd.DataFrame(columns=["#", "ANumber", "BNumber", "Reciprocity Ratio"])
    df = df[['ANumber', 'BNumber']].drop_duplicates()
    
    def count_reciprocal(df_group):
        count_a_to_b = df_group[(df_group['ANumber'] == current_a) & (df_group['BNumber'] == current_b)].shape[0]
        count_b_to_a = df_group[(df_group['ANumber'] == current_b) & (df_group['BNumber'] == current_a)].shape[0]
        return count_a_to_b, count_b_to_a

    ratios = []
    for _, row in df.iterrows():
        current_a = row['ANumber']
        current_b = row['BNumber']
        
        # Check if the pair has already been processed to avoid duplicates
        if any(
            (r['ANumber'] == current_b and r['BNumber'] == current_a) or
            (r['ANumber'] == current_a and r['BNumber'] == current_b) for r in ratios
        ):
            continue

        a_to_b_count = df[(df['ANumber'] == current_a) & (df['BNumber'] == current_b)].shape[0]
        b_to_a_count = df[(df['ANumber'] == current_b) & (df['BNumber'] == current_a)].shape[0]

        total_count = a_to_b_count + b_to_a_count
        if total_count > 0:
            reciprocity = min(a_to_b_count, b_to_a_count) / total_count
            ratios.append({
                "ANumber": current_a,
                "BNumber": current_b,
                "Reciprocity Ratio": reciprocity
            })

    result_df = pd.DataFrame(ratios).sort_values(by='Reciprocity Ratio', ascending=False)
    result_df = result_df.reset_index(drop=True)
    result_df.insert(0, "#", range(1, 1 + len(result_df)))
    return result_df

# In analysis_single.py

# In analysis_single.py

import plotly.graph_objects as go

def temporal_patterns(df):
    """Calculate temporal patterns and return DataFrame for processing"""
    return calculate_temporal_df(df)


def suspicious_timing(df, threshold=3, tolerance=2):
    """
    Detects suspiciously regular intervals in call records.
    - Returns all intervals (rounded) that repeat >= threshold times (ignoring 0/minor diffs).
    - tolerance: minutes within which gaps are grouped as "the same"
    """
    df = df.copy()
    if 'Time' not in df.columns or 'ANumber' not in df.columns or 'BNumber' not in df.columns:
        return pd.DataFrame(columns=["#", "ANumber", "BNumber", "BName", "Type", "Time", "time_diff", "interval_group"])
    df['ANumber'] = df['ANumber'].astype(str)
    df['BNumber'] = df['BNumber'].astype(str)
    df = df[df['ANumber'].apply(is_valid_number) & df['BNumber'].apply(is_valid_number)]
    df['dt'] = pd.to_datetime(df['Time'], errors='coerce')
    df = df.dropna(subset=['dt']).sort_values('dt')
    df['time_diff'] = df['dt'].diff().dt.total_seconds() / 60
    # Ignore first row (NaN), and 0/negative gaps
    valid = df[(df['time_diff'].notna()) & (df['time_diff'] > 0)]
    if valid.empty:
        return pd.DataFrame(columns=["#", "ANumber", "BNumber", "BName", "Type", "Time", "time_diff", "interval_group"])

    # Group time_diffs by rounding and grouping close intervals
    rounded_gaps = valid['time_diff'].round()
    # Map each event to its interval group (e.g., 29-31 as "30 min")
    interval_labels = []
    for gap in rounded_gaps:
        found = False
        for grp in interval_labels:
            if abs(gap - grp) <= tolerance:
                found = True
                interval_labels.append(grp)  # Assign to existing group
                break
        if not found:
            interval_labels.append(gap)  # New group
    valid = valid.copy()
    valid['interval_group'] = [int(g) for g in interval_labels]

    # Count events in each interval_group
    counts = valid['interval_group'].value_counts()
    flagged_groups = counts[counts >= threshold].index.tolist()

    if flagged_groups:
        suspicious = valid[valid['interval_group'].isin(flagged_groups)].copy()
        if 'BName' not in suspicious.columns:
            suspicious['BName'] = None
        suspicious = suspicious[['ANumber', 'BNumber', 'BName', 'Type', 'Time', 'time_diff', 'interval_group']].reset_index(drop=True)
        suspicious.insert(0, "#", range(1, 1 + len(suspicious)))
        return suspicious
    else:
        # Always include BName and interval_group for plotting consistency
        return pd.DataFrame(columns=["#", "ANumber", "BNumber", "BName", "Type", "Time", "time_diff", "interval_group"])

import plotly.express as px

def suspicious_time_diff_histogram(suspicious_df):
    import plotly.express as px
    import pandas as pd
    if suspicious_df.empty or 'time_diff' not in suspicious_df.columns or 'BNumber' not in suspicious_df.columns:
        return None

    temp = suspicious_df.copy()
    if 'BName' in temp.columns:
        temp['Contact'] = temp.apply(
            lambda x: f"{x['BName']} ({x['BNumber']})" if pd.notnull(x['BName']) and str(x['BName']).strip() != "" else str(x['BNumber']),
            axis=1
        )
    else:
        temp['Contact'] = temp['BNumber'].astype(str)

    temp['Rounded Gap (min)'] = temp['time_diff'].round()

    # Only keep patterns that repeat (≥2 times for that contact+gap)
    grp = temp.groupby(['Contact', 'Rounded Gap (min)']).size().reset_index(name='Events')
    grp = grp[grp['Events'] >= 2]
    grp = grp[grp['Rounded Gap (min)'] > 0]

    if grp.empty:
        import plotly.graph_objects as go
        return go.Figure().add_annotation(
            text="No repetitive intervals detected.",
            xref="paper", yref="paper",
            showarrow=False, font=dict(size=18)
        )

    fig = px.bar(
        grp,
        x='Rounded Gap (min)',
        y='Events',
        color='Contact',
        barmode='group',
        title='Suspicious Intervals by Contact',
        labels={
            "Rounded Gap (min)": "Gap Interval (minutes)",
            "Events": "Count",
            "Contact": "BName (BNumber)"
        }
    )

    fig.update_layout(
        xaxis_title="Interval (minutes)",
        yaxis_title="Frequency (events)",
        plot_bgcolor="white",
        showlegend=False
    )

    fig.update_traces(
        hovertemplate='<b>%{customdata[0]}</b><br>Gap: %{x} min<br>Events: %{y}',
        customdata=grp[['Contact']]
    )

    return fig








import plotly.express as px

def suspicious_timeline_scatter(suspicious_df):
    """
    Timeline scatter: shows when (date/time) the suspicious repetitive gaps occur and how big they are,
    with BName (BNumber) shown on hover.
    Only gaps (per contact) that occur at least twice are shown.
    """
    import plotly.express as px
    import pandas as pd
    import plotly.graph_objects as go

    if suspicious_df.empty or 'Time' not in suspicious_df or 'time_diff' not in suspicious_df:
        return None

    temp = suspicious_df.copy()
    temp['dt'] = pd.to_datetime(temp['Time'], errors='coerce')

    # Prepare contact display
    if 'BName' in temp.columns and 'BNumber' in temp.columns:
        temp['Contact'] = temp.apply(
            lambda x: f"{x['BName']} ({x['BNumber']})" if pd.notnull(x['BName']) and str(x['BName']).strip() != "" else str(x['BNumber']),
            axis=1
        )
    else:
        temp['Contact'] = temp['BNumber'].astype(str) if 'BNumber' in temp.columns else ""

    # Round gap to nearest integer for grouping
    temp['Gap_rounded'] = temp['time_diff'].round()

    # Only show repetitive gaps (same contact, same gap, appears ≥2 times)
    patn = temp.groupby(['Contact', 'Gap_rounded']).size().reset_index(name='count')
    repetitive = patn[patn['count'] >= 2]

    if repetitive.empty:
        fig = go.Figure()
        fig.add_annotation(
            text="No repetitive timing patterns detected.",
            xref="paper", yref="paper", showarrow=False, font=dict(size=18)
        )
        return fig

    # Join back to data to keep only repetitive events
    temp = pd.merge(temp, repetitive[['Contact', 'Gap_rounded']], on=['Contact', 'Gap_rounded'], how='inner')

    fig = px.scatter(
        temp,
        x='dt',
        y='time_diff',
        color='Type' if 'Type' in temp.columns else None,
        title="Suspicious Events Timeline (repetitive gaps only)",
        labels={
            "dt": "Event Time",
            "time_diff": "Gap from Previous (minutes)",
            "Contact": "Contact"
        },
        hover_data={
            "Contact": True,
            "time_diff": True,
            "dt": "|%Y-%m-%d %H:%M"
        }
    )

    fig.update_layout(
        yaxis_title="Gap from Previous (minutes)",
        xaxis_title="Date/Time",
        plot_bgcolor="white"
    )

    return fig





def short_code_interactions(df):
    df = df.copy()
    if 'BNumber' not in df.columns or 'Type' not in df.columns:
        return pd.DataFrame(columns=["#", "BNumber", "Count", "Service"])

    df['BNumber'] = df['BNumber'].astype(str)
    mask = (df['BNumber'].str.len() < 7) & (df['Type'].str.contains('sms|call|voice', case=False, na=False))
    short_codes = df[mask]

    if short_codes.empty:
        return pd.DataFrame(columns=["#", "BNumber", "Count", "Service"])

    counts = short_codes.groupby('BNumber').size().reset_index(name='Count')
    counts = counts.sort_values(by='Count', ascending=False).reset_index(drop=True)
    counts.insert(0, "#", range(1, 1 + len(counts)))

    # Load service mappings from CSV
    mapping_file = "smscodes.csv"
    service_map = {}

    try:
        df_map = pd.read_csv(mapping_file)
        df_map['Code'] = df_map['Code'].astype(str).str.strip()
        df_map['Service'] = df_map['Service'].astype(str).str.strip()
        service_map = dict(zip(df_map['Code'], df_map['Service']))
    except Exception as e:
        print(f"Error reading mapping CSV: {e}")

    counts['BNumber'] = counts['BNumber'].astype(str).str.strip()
    counts['Service'] = counts['BNumber'].map(service_map).fillna("Unknown")

    return counts

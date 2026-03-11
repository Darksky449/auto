import pandas as pd
import os
import glob

WATCHLIST_PATTERNS = ["watchlist*.csv"]

def _find_watchlist_files(folder="."):
    files = []
    for pattern in WATCHLIST_PATTERNS:
        files.extend(glob.glob(os.path.join(folder, pattern)))
    return files

def load_all_watchlists(folder="."):
    files = _find_watchlist_files(folder)
    numbers, imeis, imsis = set(), set(), set()
    found = False
    for fname in files:
        try:
            df = pd.read_csv(fname, dtype=str)
            if 'number' in df.columns:
                numbers.update(df['number'].dropna().astype(str).str.strip())
                found = True
            if 'imei' in df.columns:
                imeis.update(df['imei'].dropna().astype(str).str.strip())
                found = True
            if 'imsi' in df.columns:
                imsis.update(df['imsi'].dropna().astype(str).str.strip())
                found = True
        except Exception as e:
            print(f"[watchlist.py] Warning: Could not load '{fname}': {e}")
    return numbers, imeis, imsis, found

def check_against_watchlists(df, wl_numbers, wl_imeis, wl_imsis):
    hits = []
    for col in ['ANumber', 'BNumber']:
        if col in df.columns:
            for n in set(df[col].astype(str)):
                if n in wl_numbers:
                    hits.append({'Match': n, 'Type': 'Number', 'Column': col})
    if 'IMEI' in df.columns:
        for imei in set(df['IMEI'].astype(str)):
            if imei in wl_imeis:
                hits.append({'Match': imei, 'Type': 'IMEI', 'Column': 'IMEI'})
    if 'IMSI' in df.columns:
        for imsi in set(df['IMSI'].astype(str)):
            if imsi in wl_imsis:
                hits.append({'Match': imsi, 'Type': 'IMSI', 'Column': 'IMSI'})
    hits_df = pd.DataFrame(hits)
    if not hits_df.empty:
        hits_df = hits_df.reset_index(drop=True)
        hits_df.insert(0, "#", range(1, 1 + len(hits_df)))
    else:
        hits_df = pd.DataFrame(columns=["#", "Match", "Type", "Column"])
    return hits_df

def watchlist_summary(folder="."):
    files = _find_watchlist_files(folder)
    out = []
    for fname in files:
        try:
            df = pd.read_csv(fname, dtype=str)
            info = {"File": os.path.basename(fname)}
            for col in ['number', 'imei', 'imsi']:
                if col in df.columns:
                    info[col] = df[col].dropna().nunique()
            out.append(info)
        except Exception as e:
            out.append({"File": os.path.basename(fname), "Error": str(e)})
    df = pd.DataFrame(out)
    df = df.reset_index(drop=True)
    df.insert(0, "#", range(1, 1 + len(df)))
    return df
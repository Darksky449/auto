import sqlite3
import pandas as pd
import phonenumbers
import hashlib
from datetime import datetime

DB_PATH = "cdr_analysis.db"

def connect():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def setup_schema():
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS cdr_records (
                ANumber TEXT, BNumber TEXT,
                AName TEXT, BName TEXT,
                Time TEXT, Type TEXT,
                Duration TEXT,
                IMEI TEXT, IMSI TEXT,
                LAT REAL, LON REAL,
                batch_id TEXT, 
                file_name TEXT,
                import_date TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS matching_index (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                value TEXT NOT NULL,
                type TEXT CHECK(type IN ('number', 'imei', 'imsi')) NOT NULL,
                first_seen_batch TEXT,
                first_seen_file TEXT,
                import_date TEXT,
                tags TEXT DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS uploaded_files_hash (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_hash TEXT UNIQUE,
                file_name TEXT,
                uploaded_on TEXT
            )
        """)
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_matching_unique 
            ON matching_index(value, type);
        """)

def calculate_file_hash(file):
    file.seek(0)
    content = file.read()
    file.seek(0)
    return hashlib.md5(content).hexdigest()

def import_cdr_csv(csv_file, batch_id=None, file_name=None):
    file_hash = calculate_file_hash(csv_file)
    with connect() as conn:
        cur = conn.execute("SELECT uploaded_on FROM uploaded_files_hash WHERE file_hash=?", (file_hash,))
        row = cur.fetchone()
        if row:
            raise ValueError(f"Duplicate file detected. This CDR was already uploaded on {row[0]}.")
    if not batch_id:
        batch_id = "batch_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    if not file_name:
        file_name = getattr(csv_file, 'name', str(csv_file))
    today = datetime.now().date().isoformat()
    df = pd.read_csv(csv_file, sep=None, engine='python')
    df.rename(columns={'Dur': 'Duration'}, inplace=True)
    df.columns = df.columns.str.strip().str.replace('\ufeff','')
    expected = ['ANumber', 'BNumber', 'AName', 'BName', 'Time', 'Type', 'Duration', 'IMEI', 'IMSI', 'LAT', 'LON']
    df = df[[col for col in expected if col in df.columns]]
    df['batch_id'] = batch_id
    df['file_name'] = file_name
    df['import_date'] = today
    with connect() as conn:
        conn.execute("INSERT INTO uploaded_files_hash (file_hash, file_name, uploaded_on) VALUES (?, ?, ?)",
                     (file_hash, file_name, today))
        df.to_sql('cdr_records', conn, if_exists='append', index=False)
    update_matching_index(df, batch_id, file_name)
    return batch_id

def update_matching_index(df, batch_id, file_name):
    today = datetime.now().date().isoformat()
    with connect() as conn:
        for col, typ in [('ANumber', 'number'), ('BNumber', 'number'), ('IMEI', 'imei'), ('IMSI', 'imsi')]:
            if col in df.columns:
                unique_vals = set(df[col].dropna().unique())
                for val in unique_vals:
                    try:
                        conn.execute("""
                            INSERT OR IGNORE INTO matching_index
                            (value, type, first_seen_batch, first_seen_file, import_date)
                            VALUES (?, ?, ?, ?, ?)
                        """, (str(val), typ, batch_id, file_name, today))
                    except Exception as e:
                        print(f"Insert failed for {val}: {e}")

def is_valid_number(num):
    try:
        n = phonenumbers.parse(str(int(float(num))), "PK")
        return phonenumbers.is_valid_number(n)
    except:
        return False

def get_top_contacts():
    with connect() as conn:
        df = pd.read_sql("SELECT BNumber, BName, batch_id FROM cdr_records", conn)
        if 'BNumber' not in df.columns or df.empty:
            return pd.DataFrame()
        df = df[df['BNumber'].apply(is_valid_number)]
        df['batch_count'] = df.groupby('BNumber')['batch_id'].transform(lambda x: x.nunique())
        top = df.groupby(['BNumber', 'BName', 'batch_count']).size().reset_index(name='cnt').sort_values(by='cnt', ascending=False).head(10)
        top = top.reset_index(drop=True)
        top.insert(0, '#', range(1, 1 + len(top)))
        return top

def get_frequent_contacts():
    with connect() as conn:
        df = pd.read_sql("SELECT BNumber, BName, Type, batch_id FROM cdr_records WHERE Type LIKE 'call%'", conn)
        if 'BNumber' not in df.columns or df.empty:
            return pd.DataFrame()
        df = df[df['BNumber'].apply(is_valid_number)]
        df['batch_count'] = df.groupby('BNumber')['batch_id'].transform(lambda x: x.nunique())
        frequent = df.groupby(['BNumber', 'BName', 'batch_count']).size().reset_index(name='total_calls').sort_values(by='total_calls', ascending=False).head(10)
        frequent = frequent.reset_index(drop=True)
        frequent.insert(0, '#', range(1, 1 + len(frequent)))
        return frequent

def get_short_codes():
    with connect() as conn:
        df = pd.read_sql("SELECT BNumber FROM cdr_records", conn)
        if 'BNumber' not in df.columns or df.empty:
            return pd.DataFrame()
        shortcodes = df[df['BNumber'].astype(str).str.match(r'^\d{4,5}$')]
        short = shortcodes.groupby('BNumber').size().reset_index(name='cnt').sort_values(by='cnt', ascending=False)
        short = short.reset_index(drop=True)
        short.insert(0, '#', range(1, 1 + len(short)))
        return short

def get_irregular_numbers():
    with connect() as conn:
        df = pd.read_sql("SELECT BNumber FROM cdr_records", conn)
        if 'BNumber' not in df.columns or df.empty:
            return pd.DataFrame()
        irregular = df[~df['BNumber'].apply(is_valid_number) & ~df['BNumber'].astype(str).str.match(r'^\d{4,5}$')]
        irr = irregular.groupby('BNumber').size().reset_index(name='cnt').sort_values(by='cnt', ascending=False)
        irr = irr.reset_index(drop=True)
        irr.insert(0, '#', range(1, 1 + len(irr)))
        return irr

def get_call_edges_with_common():
    with connect() as conn:
        df = pd.read_sql("SELECT ANumber, BNumber, batch_id FROM cdr_records WHERE Type LIKE 'call%'", conn)
        if 'BNumber' not in df.columns or df.empty:
            return []
        df = df[df['BNumber'].apply(is_valid_number)]
        counts = df.groupby('BNumber')['batch_id'].nunique()
        common_numbers = counts[counts > 1].index.tolist()
        edges = []
        for _, row in df.iterrows():
            weight = 3 if row['BNumber'] in common_numbers else 1
            edges.append((row['ANumber'], row['BNumber'], weight))
        return edges

def get_all_records():
    with connect() as conn:
        return pd.read_sql("SELECT * FROM cdr_records", conn)

def get_all_locations():
    with connect() as conn:
        return pd.read_sql(
            "SELECT LAT, LON, Type, Time FROM cdr_records WHERE LAT IS NOT NULL AND LON IS NOT NULL",
            conn
        ).to_dict(orient='records')

def find_previous_occurrences(value, typ):
    with connect() as conn:
        q = conn.execute("""
            SELECT first_seen_batch, first_seen_file, import_date, tags
            FROM matching_index
            WHERE value = ? AND type = ?
        """, (value, typ))
        return q.fetchall()
import pandas as pd
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


# ✅ ADD THIS
STANDARD_COLUMNS = [
    "id", "AName", "BName", "anumber", "bnumber",
    "type", "starttime", "endtime", "duration",
    "location", "lat", "lon"
]

class CDRConverter:
    def __init__(self, root):
        self.root = root
        self.root.title("CDR File Converter")
        self.root.geometry("700x730")

        # Set modern theme
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TLabel', font=('Arial', 12))
        style.configure('TButton', font=('Arial', 12))
        style.configure('TCombobox', font=('Arial', 10))

        # Main paned window for resizable sections
        self.main_pane = ttk.PanedWindow(root, orient=tk.VERTICAL)
        self.main_pane.pack(fill=tk.BOTH, expand=True)

        # Top frame: Standard format display
        self.top_frame = ttk.Frame(self.main_pane, padding=10)
        self.main_pane.add(self.top_frame)

        ttk.Label(self.top_frame, text="Standard Format Preview (All Rows):", font=("Arial", 12, "bold")).pack(
            anchor=tk.W)

        self.standard_tree_frame = ttk.Frame(self.top_frame)
        self.standard_tree_frame.pack(fill=tk.BOTH, expand=True)

        self.standard_vscroll = ttk.Scrollbar(self.standard_tree_frame, orient="vertical")
        self.standard_vscroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.standard_hscroll = ttk.Scrollbar(self.standard_tree_frame, orient="horizontal")
        self.standard_hscroll.pack(side=tk.BOTTOM, fill=tk.X)

        self.standard_tree = ttk.Treeview(self.standard_tree_frame, columns=STANDARD_COLUMNS, show='headings',
                                          height=20)
        self.standard_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        for col in STANDARD_COLUMNS:
            self.standard_tree.heading(col, text=col)
            self.standard_tree.column(col, width=100, anchor='center')

        self.standard_tree.configure(yscrollcommand=self.standard_vscroll.set, xscrollcommand=self.standard_hscroll.set)
        self.standard_vscroll.configure(command=self.standard_tree.yview)
        self.standard_hscroll.configure(command=self.standard_tree.xview)

        # Middle frame: Load input file and convert buttons
        self.middle_frame = ttk.Frame(self.main_pane, padding=10)
        self.main_pane.add(self.middle_frame)

        self.load_button = ttk.Button(self.middle_frame, text="Load Input File (CSV/Excel)",
                                      command=self.load_input_file)
        self.load_button.pack(side=tk.LEFT)

        self.input_file_label = ttk.Label(self.middle_frame, text="No file loaded", font=("Arial", 10))
        self.input_file_label.pack(side=tk.LEFT, pady=5, padx=10)

        self.convert_button = ttk.Button(self.middle_frame, text="Convert to Standard Format",
                                         command=self.convert_file, state=tk.DISABLED)
        self.convert_button.pack(side=tk.RIGHT, padx=10)

        # Bottom frame: Column mapping
        self.bottom_frame = ttk.Frame(self.main_pane, padding=10)
        self.main_pane.add(self.bottom_frame)

        ttk.Label(self.bottom_frame, text="Map Standard Columns to Input Columns:", font=("Arial", 12, "bold")).pack(
            anchor=tk.W)

        self.mapping_frame = ttk.Frame(self.bottom_frame)
        self.mapping_frame.pack(fill=tk.BOTH, expand=True)

        self.mappings = {}
        self.input_df = None
        self.input_columns = []

        # Create mapping widgets initially with empty options
        num_per_col = (len(STANDARD_COLUMNS) + 2) // 3  # Approximately 5 per column
        for i, std_col in enumerate(STANDARD_COLUMNS):
            col_set = i // num_per_col
            row = i % num_per_col

            label_col = col_set * 2
            combo_col = label_col + 1

            ttk.Label(self.mapping_frame, text=f"{std_col}:", font=("Arial", 10)).grid(row=row, column=label_col,
                                                                                       sticky=tk.W, padx=5, pady=2)

            combo = ttk.Combobox(self.mapping_frame, values=["(None)"], state="readonly")
            combo.grid(row=row, column=combo_col, sticky=tk.W, padx=5, pady=2)
            combo.current(0)
            combo.bind("<<ComboboxSelected>>", lambda e: self.update_standard_display())

            self.mappings[std_col] = combo

    def process_df(self, df):
        """Process the dataframe for lat/lon parsing and type adjustments."""
        if 'type' in df.columns:
            df['type'] = df['type'].apply(lambda x: x + " call" if str(x).strip() in ["InComing", "Outgoing"] else x)

        def parse_lat_lon(row, col):
            if col in row and isinstance(row[col], str):
                parts = row[col].split('|')
                parts = [p.strip() for p in parts if p.strip()]
                if len(parts) == 2:
                    row['lat'] = parts[0]
                    row['lon'] = parts[1]
                elif len(parts) == 3:
                    row['location'] = parts[0] if 'location' in row else row['location']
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

    def update_standard_display(self):
        for item in self.standard_tree.get_children():
            self.standard_tree.delete(item)

        if self.input_df is None:
            return

        mapping_dict = {}
        for std_col, combo in self.mappings.items():
            selected = combo.get()
            if selected != "(None)":
                mapping_dict[std_col] = selected

        preview_len = len(self.input_df)
        if preview_len == 0:
            return

        output_preview = pd.DataFrame()

        # Generate id for preview
        output_preview['id'] = range(1, preview_len + 1)

        # Map other columns for preview
        for std_col in STANDARD_COLUMNS[1:]:
            if std_col in mapping_dict:
                output_preview[std_col] = self.input_df[mapping_dict[std_col]]
            else:
                output_preview[std_col] = None

        # Handle default names for AName and BName if not mapped
        need_name_map = False
        if 'AName' not in mapping_dict and 'anumber' in mapping_dict:
            need_name_map = True
        if 'BName' not in mapping_dict and 'bnumber' in mapping_dict:
            need_name_map = True

        if need_name_map:
            unique_nums = set()
            if 'anumber' in mapping_dict:
                unique_nums.update(self.input_df[mapping_dict['anumber']].dropna().astype(str))
            if 'bnumber' in mapping_dict:
                unique_nums.update(self.input_df[mapping_dict['bnumber']].dropna().astype(str))
            sorted_nums = sorted(unique_nums)
            num_to_index = {num: i + 1 for i, num in enumerate(sorted_nums)}

            if 'AName' not in mapping_dict and 'anumber' in mapping_dict:
                output_preview['AName'] = output_preview['anumber'].astype(str).map(
                    lambda x: f"Aname_{num_to_index.get(x, 'Unknown')}" if pd.notna(x) else 'Unknown')

            if 'BName' not in mapping_dict and 'bnumber' in mapping_dict:
                output_preview['BName'] = output_preview['bnumber'].astype(str).map(
                    lambda x: f"Bname_{num_to_index.get(x, 'Unknown')}" if pd.notna(x) else 'Unknown')

        # Apply additional processing
        output_preview = self.process_df(output_preview)

        # Insert preview rows into Treeview
        for _, row in output_preview.iterrows():
            self.standard_tree.insert('', 'end', values=tuple(row))

    def load_input_file(self):
        file_path = filedialog.askopenfilename(
            title="Select Input File",
            filetypes=[("CSV/Excel Files", "*.csv;*.xlsx;*.xls")]
        )
        if not file_path:
            return

        try:
            if file_path.endswith('.csv'):
                self.input_df = pd.read_csv(file_path)
            elif file_path.endswith(('.xlsx', '.xls')):
                self.input_df = pd.read_excel(file_path)
            else:
                raise ValueError("Unsupported file format")

            self.input_columns = list(self.input_df.columns)
            self.input_file_label.config(text="Loaded")

            # Update combobox values
            for std_col, combo in self.mappings.items():
                combo['values'] = ["(None)"] + self.input_columns
                combo.current(0)

            self.update_standard_display()
            self.convert_button.config(state=tk.NORMAL)

        except Exception as e:
            messagebox.showerror("Error", f"Failed to load file: {str(e)}")

    def convert_file(self):
        if self.input_df is None:
            messagebox.showerror("Error", "No input file loaded")
            return

        mapping_dict = {}
        for std_col, combo in self.mappings.items():
            selected = combo.get()
            if selected != "(None)":
                mapping_dict[std_col] = selected

        try:
            output_df = pd.DataFrame()

            # Generate id sequentially
            output_df['id'] = range(1, len(self.input_df) + 1)

            # Map other columns
            for std_col in STANDARD_COLUMNS[1:]:
                if std_col in mapping_dict:
                    output_df[std_col] = self.input_df[mapping_dict[std_col]]
                else:
                    output_df[std_col] = None  # Default to None

            # Handle default names for AName and BName if not mapped
            if ('AName' not in mapping_dict and 'anumber' in mapping_dict) or (
                    'BName' not in mapping_dict and 'bnumber' in mapping_dict):
                unique_nums = set()
                if 'anumber' in mapping_dict:
                    output_df['anumber'] = output_df['anumber'].astype(str)
                    unique_nums.update(output_df['anumber'].dropna())
                if 'bnumber' in mapping_dict:
                    output_df['bnumber'] = output_df['bnumber'].astype(str)
                    unique_nums.update(output_df['bnumber'].dropna())
                sorted_nums = sorted(unique_nums)
                num_to_index = {num: i + 1 for i, num in enumerate(sorted_nums)}

                if 'AName' not in mapping_dict and 'anumber' in mapping_dict:
                    output_df['AName'] = output_df['anumber'].map(
                        lambda x: f"Aname_{num_to_index[x]}" if pd.notna(x) and x in num_to_index else 'Unknown')

                if 'BName' not in mapping_dict and 'bnumber' in mapping_dict:
                    output_df['BName'] = output_df['bnumber'].map(
                        lambda x: f"Bname_{num_to_index[x]}" if pd.notna(x) and x in num_to_index else 'Unknown')

            # Apply additional processing
            output_df = self.process_df(output_df)

            # Save output
            save_path = filedialog.asksaveasfilename(
                title="Save Standard CSV",
                defaultextension=".csv",
                filetypes=[("CSV Files", "*.csv")]
            )
            if save_path:
                output_df.to_csv(save_path, index=False)
                messagebox.showinfo("Success", f"Converted file saved to: {save_path}")

        except Exception as e:
            messagebox.showerror("Error", f"Conversion failed: {str(e)}")

if __name__ == "__main__":
    root = tk.Tk()
    app = CDRConverter(root)
    root.mainloop()

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import sqlite3
import json
from datetime import datetime

class BernardDBExplorer(tk.Tk):
    def __init__(self, db_path='BernardBrain.db'):
        super().__init__()
        self.title("Bernard Memory Database Explorer")
        self.geometry("1100x700")
        self.db_path = db_path
        self.conn = None
        self.table_names = []
        self.current_table = None
        self.create_widgets()
        self.connect_db()
        self.load_tables()

    def create_widgets(self):
        # Table selection
        self.table_combo = ttk.Combobox(self, state='readonly')
        self.table_combo.grid(row=0, column=0, padx=10, pady=10, sticky='w')
        self.table_combo.bind('<<ComboboxSelected>>', self.on_table_select)

        # Row count label
        self.row_count_label = ttk.Label(self, text="Rows: 0")
        self.row_count_label.grid(row=0, column=1, padx=10, pady=10, sticky='w')

        # Search
        ttk.Label(self, text="Search:").grid(row=0, column=2, padx=5, pady=10, sticky='e')
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(self, textvariable=self.search_var, width=40)
        self.search_entry.grid(row=0, column=3, padx=5, pady=10, sticky='w')
        self.search_entry.bind('<Return>', self.on_search)
        self.search_btn = ttk.Button(self, text="Search", command=self.on_search)
        self.search_btn.grid(row=0, column=4, padx=5, pady=10, sticky='w')
        self.reset_btn = ttk.Button(self, text="Reset", command=self.on_reset)
        self.reset_btn.grid(row=0, column=5, padx=5, pady=10, sticky='w')

        # Table display placeholder (will be created dynamically)
        self.tree = None
        self.ysb = None
        self.xsb = None
        self.create_treeview([])

        # Row details
        self.details_text = scrolledtext.ScrolledText(self, height=12, font=('Consolas', 11))
        self.details_text.grid(row=3, column=0, columnspan=7, padx=10, pady=10, sticky='nsew')
        self.details_text.config(state='disabled')

        # Configure grid weights
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(3, weight=1)

    def create_treeview(self, columns):
        # Destroy old tree and scrollbars if they exist
        if self.tree is not None:
            self.tree.destroy()
        if hasattr(self, 'ysb') and self.ysb is not None:
            self.ysb.destroy()
        if hasattr(self, 'xsb') and self.xsb is not None:
            self.xsb.destroy()
        # Create new treeview
        self.tree = ttk.Treeview(self, columns=columns, show='headings')
        self.tree.grid(row=1, column=0, columnspan=6, sticky='nsew')
        self.tree.bind('<Double-1>', self.on_row_double_click)
        # Scrollbars
        self.ysb = ttk.Scrollbar(self, orient='vertical', command=self.tree.yview)
        self.ysb.grid(row=1, column=6, sticky='ns')
        self.tree.configure(yscroll=self.ysb.set)
        self.xsb = ttk.Scrollbar(self, orient='horizontal', command=self.tree.xview)
        self.xsb.grid(row=2, column=0, columnspan=6, sticky='ew')
        self.tree.configure(xscroll=self.xsb.set)

    def connect_db(self):
        print(f"[BernardDBExplorer] Starting, connecting to DB: {self.db_path}")
        try:
            self.conn = sqlite3.connect(self.db_path)
            print("[BernardDBExplorer] Database connection established.")
        except Exception as e:
            print(f"[BernardDBExplorer] Database connection failed: {e}")
            messagebox.showerror("Database Error", str(e))
            self.destroy()

    def load_tables(self):
        try:
            c = self.conn.cursor()
            c.execute("SELECT name FROM sqlite_master WHERE type='table'")
            self.table_names = [row[0] for row in c.fetchall()]
            print(f"[BernardDBExplorer] Tables found: {self.table_names}")
            self.table_combo['values'] = self.table_names
            if self.table_names:
                self.table_combo.current(0)
                self.on_table_select()
            else:
                print("[BernardDBExplorer] No tables found in the database.")
                messagebox.showwarning("No Tables Found", "No tables were found in the database.")
        except Exception as e:
            print(f"[BernardDBExplorer] Error loading tables: {e}")
            messagebox.showerror("Error Loading Tables", str(e))

    def on_table_select(self, event=None):
        table = self.table_combo.get()
        if not table:
            return
        self.current_table = table
        self.populate_table()

    def populate_table(self, search_filter=None):
        c = self.conn.cursor()
        # Get columns
        try:
            c.execute(f"PRAGMA table_info({self.current_table})")
            columns = [row[1] for row in c.fetchall()]
            self.create_treeview(columns)
            for col in columns:
                self.tree.heading(col, text=col)
                self.tree.column(col, width=160, anchor='w')
            # Query rows
            query = f"SELECT * FROM {self.current_table}"
            params = ()
            if search_filter:
                # Search all text columns
                text_cols = columns
                like_clauses = [f"{col} LIKE ?" for col in text_cols]
                query += " WHERE " + " OR ".join(like_clauses)
                params = tuple([f"%{search_filter}%"] * len(text_cols))
            query += " ORDER BY ROWID DESC LIMIT 200"
            c.execute(query, params)
            rows = c.fetchall()
            self.row_count_label.config(text=f"Rows: {len(rows)}")
            for row in rows:
                self.tree.insert('', 'end', values=row)
        except Exception as e:
            messagebox.showerror("Error Populating Table", str(e))

    def on_search(self, event=None):
        search_term = self.search_var.get().strip()
        if search_term:
            self.populate_table(search_term)
        else:
            self.populate_table()

    def on_reset(self):
        self.search_var.set("")
        self.populate_table()

    def on_row_double_click(self, event):
        item = self.tree.selection()
        if not item:
            return
        row = self.tree.item(item[0])['values']
        columns = self.tree['columns']
        details = ""
        for col, val in zip(columns, row):
            details += f"{col}: {val}\n"
            # Try to pretty-print JSON fields
            try:
                parsed = json.loads(str(val))
                pretty = json.dumps(parsed, indent=2, ensure_ascii=False)
                details += f"\n[Parsed JSON for {col}]:\n{pretty}\n"
            except Exception:
                pass
        self.details_text.config(state='normal')
        self.details_text.delete('1.0', tk.END)
        self.details_text.insert(tk.END, details)
        self.details_text.config(state='disabled')

if __name__ == "__main__":
    app = BernardDBExplorer()
    app.mainloop()

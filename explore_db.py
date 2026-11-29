import sqlite3

import pandas as pd

conn = sqlite3.connect("olist.db")

tables = pd.read_sql(
    "SELECT name FROM sqlite_master WHERE type='table'", conn
)["name"].tolist()

for t in tables:
    print("=" * 70)
    print("TABLE:", t)
    cols = pd.read_sql(f"PRAGMA table_info({t})", conn)
    print("Columns:", ", ".join(cols["name"]))
    print(pd.read_sql(f"SELECT * FROM {t} LIMIT 2", conn).to_string())

conn.close()
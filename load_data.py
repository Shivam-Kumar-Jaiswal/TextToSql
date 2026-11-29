import os
import sqlite3
import sys
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "data"
DB_FINAL = BASE / "olist.db"
DB_TMP = BASE / "olist_building.db"

EXPECTED_TABLES = {
    "customers", "geolocation", "order_items", "order_payments",
    "order_reviews", "orders", "products", "sellers",
    "product_category_name_translation",
}

csv_files = sorted(DATA_DIR.glob("*.csv"))
print("Looking in:", DATA_DIR)
print("CSV files found:", len(csv_files))
for f in csv_files:
    print("  -", f.name)
if len(csv_files) != 9:
    sys.exit("\nERROR: expected 9 CSV files. Re-download or re-extract the dataset.")

if DB_TMP.exists():
    DB_TMP.unlink()

conn = sqlite3.connect(DB_TMP)
loaded = {}

for path in csv_files:
    table = path.stem.replace("olist_", "").replace("_dataset", "")
    df = pd.read_csv(path)
    df.to_sql(table, conn, index=False)
    loaded[table] = len(df)
    print(f"Loaded {table:36s} {len(df):>10,} rows")

indexes = [
    "CREATE INDEX idx_orders_id ON orders(order_id)",
    "CREATE INDEX idx_orders_cust ON orders(customer_id)",
    "CREATE INDEX idx_items_order ON order_items(order_id)",
    "CREATE INDEX idx_items_prod ON order_items(product_id)",
    "CREATE INDEX idx_items_seller ON order_items(seller_id)",
    "CREATE INDEX idx_pay_order ON order_payments(order_id)",
    "CREATE INDEX idx_rev_order ON order_reviews(order_id)",
    "CREATE INDEX idx_prod_id ON products(product_id)",
    "CREATE INDEX idx_cust_id ON customers(customer_id)",
]
for sql in indexes:
    conn.execute(sql)

conn.commit()
conn.close()

# Only replace the real database if everything loaded
missing = EXPECTED_TABLES - set(loaded)
if missing:
    sys.exit(f"\nERROR: these tables did not load: {sorted(missing)}. "
             f"The old olist.db was NOT touched.")

try:
    os.replace(DB_TMP, DB_FINAL)
except PermissionError:
    sys.exit("\nERROR: olist.db is open in another program. Close it and run again. "
             "The new database is saved as olist_building.db.")

print(f"\nDone! {len(loaded)} tables saved to {DB_FINAL}")
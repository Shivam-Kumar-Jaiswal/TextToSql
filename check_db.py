import sqlite3
from pathlib import Path

EXPECTED = {
    "customers": 99441, "geolocation": 1000163, "order_items": 112650,
    "order_payments": 103886, "order_reviews": 99224, "orders": 99441,
    "products": 32951, "sellers": 3095,
    "product_category_name_translation": 71,
}

path = Path("olist.db").resolve()
print("Database file:", path)
print("Exists:", path.exists())
if not path.exists():
    raise SystemExit("olist.db not found. Run load_data.py from this folder.")
print("Size (MB):", round(path.stat().st_size / 1e6, 1), "(healthy is ~100+)")

conn = sqlite3.connect(str(path))
found = [r[0] for r in conn.execute(
    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]

print(f"\nTables found: {len(found)} of {len(EXPECTED)}")
for name in sorted(EXPECTED):
    if name in found:
        n = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        status = "OK" if n == EXPECTED[name] else "WRONG COUNT"
        print(f"  {status:12s} {name:36s} {n:>10,}")
    else:
        print(f"  MISSING      {name}")
conn.close()
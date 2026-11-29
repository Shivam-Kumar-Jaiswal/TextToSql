import sqlite3
import pandas as pd

conn = sqlite3.connect("olist.db")
query = """
SELECT t.product_category_name_english AS category,
       ROUND(SUM(oi.price), 2) AS revenue
FROM order_items oi
JOIN products p ON oi.product_id = p.product_id
JOIN product_category_name_translation t
     ON p.product_category_name = t.product_category_name
GROUP BY category
ORDER BY revenue DESC
LIMIT 5
"""
print(pd.read_sql(query, conn))
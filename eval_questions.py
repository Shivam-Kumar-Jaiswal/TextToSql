import sqlite3

import pandas as pd

QUESTIONS = [
    # ---------- EASY (one table) ----------
    {"id": 1, "level": "easy",
     "question": "How many orders are there in total?",
     "gold_sql": "SELECT COUNT(*) FROM orders;"},
    {"id": 2, "level": "easy",
     "question": "How many sellers are there?",
     "gold_sql": "SELECT COUNT(*) FROM sellers;"},
    {"id": 3, "level": "easy",
     "question": "How many products are in the catalog?",
     "gold_sql": "SELECT COUNT(*) FROM products;"},
    {"id": 4, "level": "easy",
     "question": "What is the average review score?",
     "gold_sql": "SELECT ROUND(AVG(review_score), 2) FROM order_reviews;"},

    # ---------- MEDIUM (filters, grouping, dates) ----------
    {"id": 5, "level": "medium",
     "question": "How many orders were canceled?",
     "gold_sql": "SELECT COUNT(*) FROM orders WHERE order_status = 'canceled';"},
    {"id": 6, "level": "medium",
     "question": "What is the total revenue from item prices across all orders?",
     "gold_sql": "SELECT ROUND(SUM(price), 2) FROM order_items;"},
    {"id": 7, "level": "medium",
     "question": "Which payment type is used most often?",
     "gold_sql": """SELECT payment_type FROM order_payments
                    GROUP BY payment_type ORDER BY COUNT(*) DESC LIMIT 1;"""},
    {"id": 8, "level": "medium",
     "question": "Which state has the most unique customers?",
     "gold_sql": """SELECT customer_state FROM customers
                    GROUP BY customer_state
                    ORDER BY COUNT(DISTINCT customer_unique_id) DESC LIMIT 1;"""},
    {"id": 9, "level": "medium",
     "question": "How many orders were placed in 2017?",
     "gold_sql": """SELECT COUNT(*) FROM orders
                    WHERE strftime('%Y', order_purchase_timestamp) = '2017';"""},

    # ---------- HARD (joins across 2 to 3 tables) ----------
    {"id": 10, "level": "hard",
     "question": "What are the top 5 product categories by revenue? Use English names.",
     "gold_sql": """SELECT t.product_category_name_english
                    FROM order_items oi
                    JOIN products p ON oi.product_id = p.product_id
                    JOIN product_category_name_translation t
                         ON p.product_category_name = t.product_category_name
                    GROUP BY t.product_category_name_english
                    ORDER BY SUM(oi.price) DESC LIMIT 5;"""},
    {"id": 11, "level": "hard",
     "question": "What percentage of delivered orders arrived after the estimated delivery date?",
     "gold_sql": """SELECT ROUND(100.0 * SUM(CASE WHEN order_delivered_customer_date
                           > order_estimated_delivery_date THEN 1 ELSE 0 END)
                    / COUNT(*), 2)
                    FROM orders WHERE order_status = 'delivered';"""},
    {"id": 12, "level": "hard",
     "question": "Which seller state has the highest total revenue?",
     "gold_sql": """SELECT s.seller_state
                    FROM order_items oi
                    JOIN sellers s ON oi.seller_id = s.seller_id
                    GROUP BY s.seller_state
                    ORDER BY SUM(oi.price) DESC LIMIT 1;"""},
]


def run_gold(conn, sql):
    return conn.execute(sql).fetchall()


if __name__ == "__main__":
    conn = sqlite3.connect("file:olist.db?mode=ro", uri=True)
    rows = []
    for q in QUESTIONS:
        result = run_gold(conn, q["gold_sql"])
        rows.append({"id": q["id"], "level": q["level"],
                     "question": q["question"], "gold_result": str(result)})
    print(pd.DataFrame(rows).to_string(index=False, max_colwidth=60))
    conn.close()
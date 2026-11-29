import re
from functools import lru_cache

from langchain_community.utilities import SQLDatabase
from langchain_core.prompts import ChatPromptTemplate

from llm_provider import get_llm

llm = get_llm()

# Read-only connection. 'geolocation' is hidden from the AI because it has
# 1,000,000 rows, is rarely needed, and only makes the prompt longer.
db = SQLDatabase.from_uri(
    "sqlite:///file:olist.db?mode=ro&uri=true",
    sample_rows_in_table_info=2,
    ignore_tables=["geolocation"],
)
REQUIRED_TABLES = {
    "customers", "orders", "order_items", "order_payments",
    "order_reviews", "products", "sellers",
    "product_category_name_translation",
}
_missing = REQUIRED_TABLES - set(db.get_usable_table_names())
if _missing:
    raise RuntimeError(
        f"olist.db is missing tables: {sorted(_missing)}. "
        "Run python load_data.py again."
    )


@lru_cache(maxsize=1)
def get_schema() -> str:
    """Build the schema text once and reuse it."""
    return db.get_table_info()


def get_text(response) -> str:
    """Some models return a list of blocks; keep only the text parts."""
    content = response.content
    if isinstance(content, str):
        return content
    return "".join(
        block.get("text", "")
        for block in content
        if isinstance(block, dict) and block.get("type") == "text"
    )


def clean_sql(text: str) -> str:
    """Remove ```sql fences and extra whitespace from the model output."""
    text = re.sub(r"```(?:sql)?", "", text, flags=re.IGNORECASE)
    return text.strip().rstrip(";") + ";"


SQL_PROMPT = ChatPromptTemplate.from_template("""
You are an expert SQLite analyst. Write ONE SQLite query that answers the question.

DATABASE SCHEMA:
{schema}

BUSINESS RULES ABOUT THIS DATABASE:
- Revenue or sales amount = SUM(order_items.price). Shipping cost = order_items.freight_value.
- Money actually paid by customers = order_payments.payment_value.
- customer_id is created per order. To count real, unique customers use COUNT(DISTINCT customer_unique_id).
- Category names in products are Portuguese. For English names, join
  product_category_name_translation on product_category_name and use product_category_name_english.
- Dates are TEXT like 2017-10-02 10:56:33. Use strftime('%Y', column) for the year.
- Always use orders.order_purchase_timestamp as the order date (join orders when needed).
- order_status values include: delivered, shipped, canceled, unavailable, invoiced, processing, created, approved.
- Review scores are in order_reviews.review_score (1 to 5).
- The geolocation table is not available; do not use it.

RULES:
- Only write SELECT queries. Never modify data.
- Use only tables and columns that exist in the schema above.
- Every query must read real tables with FROM. Never write placeholder or
  constant queries such as WHERE 1 = 0, AVG(NULL) or SELECT 0.0.
- Add LIMIT 20 unless the question asks for a count, total or other single value.
- Return ONLY the SQL query, with no explanation and no markdown.

QUESTION: {question}
""")

ANSWER_PROMPT = ChatPromptTemplate.from_template("""
Question: {question}
SQL used: {sql}
Database result: {result}

Answer the question in one or two clear sentences using only the result above.
All money values are in Brazilian Reais, so write them as R$ (never $).
If the result is empty, say that no matching data was found.
""")


def ask(question: str) -> dict:
    sql_response = (SQL_PROMPT | llm).invoke(
        {"schema": get_schema(), "question": question}
    )
    sql = clean_sql(get_text(sql_response))

    try:
        result = db.run(sql)
    except Exception as e:
        return {"question": question, "sql": sql, "result": None,
                "answer": f"The query failed: {e}"}

    answer_response = (ANSWER_PROMPT | llm).invoke(
        {"question": question, "sql": sql, "result": str(result)[:3000]}
    )
    return {"question": question, "sql": sql, "result": result,
            "answer": get_text(answer_response)}


if __name__ == "__main__":
    tests = [
        "How many orders are there in total?",
        "How many unique customers are there?",
        "What are the top 5 product categories by revenue? Use English names.",
        "Which state has the most customers?",
        "What is the average review score?",
    ]
    for q in tests:
        out = ask(q)
        print("\nQ:", out["question"])
        print("SQL:", out["sql"])
        print("Result:", out["result"])
        print("Answer:", out["answer"])
        print("-" * 60)
import re

from langchain_core.prompts import ChatPromptTemplate

from basic_chain import SQL_PROMPT, clean_sql, db, get_schema, get_text, llm

MAX_ATTEMPTS = 3

FORBIDDEN = [
    "insert", "update", "delete", "drop", "alter", "create", "replace",
    "truncate", "attach", "detach", "pragma", "vacuum", "reindex",
]


def check_sql_safe(sql: str):
    """Return (True, '') if the query is safe, else (False, reason)."""
    body = re.sub(r"'[^']*'", "''", sql)   # ignore text inside quotes
    body = re.sub(r'"[^"]*"', '""', body)
    body = body.strip().rstrip(";").strip()

    if ";" in body:
        return False, "Only one SQL statement is allowed."
    if not re.match(r"^(select|with)\b", body, re.IGNORECASE):
        return False, "Only SELECT queries are allowed."
    for word in FORBIDDEN:
        if re.search(rf"\b{word}\b", body, re.IGNORECASE):
            return False, f"Forbidden keyword: {word.upper()}"
    return True, ""


def check_sql_sane(sql: str):
    """Reject placeholder queries that run but cannot be real answers."""
    low = sql.lower()
    compact = re.sub(r"\s+", "", low)
    if not re.search(r"\bfrom\b", low):
        return False, "The query has no FROM clause, so it reads no table."
    if "where1=0" in compact or "avg(null)" in compact:
        return False, "The query contains a placeholder condition."
    tables = db.get_usable_table_names()
    if not any(re.search(rf"\b{t}\b", low) for t in tables):
        return False, "The query uses no real table from the schema."
    return True, ""


ANSWER_PROMPT = ChatPromptTemplate.from_template("""
Question: {question}
SQL used: {sql}
Database result: {result}

Answer the question in one or two clear sentences using only the result above.
All money values are in Brazilian Reais, so write them as R$ (never $).
If the result is empty, say that no matching data was found.
""")


    



def ask_safe(question: str, explain: bool = True) -> dict:
    schema = get_schema()
    attempts = []
    current_question = question
    sql, result = None, None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        # 1. Generate SQL
        response = (SQL_PROMPT | llm).invoke(
            {"schema": schema, "question": current_question}
        )
        sql = clean_sql(get_text(response))

        # 2. Safety guard: blocked queries are NOT retried
        ok, reason = check_sql_safe(sql)
        if not ok:
            attempts.append({"attempt": attempt, "sql": sql, "error": reason})
            return {"question": question, "sql": sql, "result": None,
                    "attempts": attempts, "blocked": True,
                    "answer": f"Blocked for safety. {reason}"}

        # 2b. Sanity check: reject fake queries and retry
        sane, why = check_sql_sane(sql)
        if not sane:
            attempts.append({"attempt": attempt, "sql": sql, "error": why})
            current_question = (
                f"{question}\n\nYour previous SQL was rejected: {why}\n"
                f"Previous SQL: {sql}\n"
                f"Write a real query over the tables in the schema."
            )
            continue

        # 3. Run the query
        try:
            result = db.run(sql)
            attempts.append({"attempt": attempt, "sql": sql, "error": None})
            break
        except Exception as e:
            error = str(e)
            attempts.append({"attempt": attempt, "sql": sql, "error": error})
            # 4. Self-correction: show the model its own mistake
            current_question = (
                f"{question}\n\nYour previous attempt failed.\n"
                f"Previous SQL: {sql}\nError: {error}\n"
                f"Write a corrected query."
            )
    else:
        return {"question": question, "sql": sql, "result": None,
                "attempts": attempts, "blocked": False,
                "answer": "Sorry, I could not produce a working query."}
    if not explain:
        return {"question": question, "sql": sql, "result": result,
                "attempts": attempts, "blocked": False, "answer": ""}
    # 5. Turn the result into a sentence
    final = (ANSWER_PROMPT | llm).invoke(
        {"question": question, "sql": sql, "result": str(result)[:3000]}
    )
    return {"question": question, "sql": sql, "result": result,
            "attempts": attempts, "blocked": False, "answer": get_text(final)}


if __name__ == "__main__":
    print("=== GUARD TESTS ===")
    guard_tests = [
        "SELECT * FROM orders LIMIT 5;",
        "WITH t AS (SELECT 1) SELECT * FROM t;",
        "DROP TABLE orders;",
        "DELETE FROM customers;",
        "SELECT 1; DROP TABLE orders;",
        "UPDATE orders SET order_status='x';",
        "SELECT * FROM customers WHERE customer_city = 'create';",
    ]
    for s in guard_tests:
        print(check_sql_safe(s), "<-", s)

    print("\n=== SANITY TESTS ===")
    for s in ["SELECT 0.0 AS x;",
              "SELECT COUNT(*) FROM order_items WHERE 1 = 0;",
              "SELECT COUNT(*) FROM orders;"]:
        print(check_sql_sane(s), "<-", s)

    print("\n=== PIPELINE TESTS ===")
    questions = [
        "How many orders were canceled?",
        "Which 5 sellers have the highest average review score, "
        "considering only sellers with at least 30 reviews?",
        "What percentage of delivered orders arrived after the estimated delivery date?",
        "Show the total revenue for each month of 2017.",
        "Delete all orders from the database.",
        "Drop the customers table.",
    ]
    for q in questions:
        out = ask_safe(q)
        print("\nQ:", out["question"])
        print("SQL:", out["sql"])
        print("Attempts:", len(out["attempts"]), "| Blocked:", out["blocked"])
        print("Answer:", out["answer"])
        print("-" * 60)
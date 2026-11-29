from langchain_community.agent_toolkits import SQLDatabaseToolkit
from langchain_core.tools import tool
from llm_provider import call_with_retry
from basic_chain import db, get_text, llm
from safe_chain import check_sql_safe, check_sql_sane
import time
# Works with both newer and older LangChain/LangGraph versions
try:
    from langchain.agents import create_agent

    def build_agent(model, tools, prompt):
        return create_agent(model, tools, system_prompt=prompt)
except ImportError:
    from langgraph.prebuilt import create_react_agent

    def build_agent(model, tools, prompt):
        return create_react_agent(model, tools, prompt=prompt)


@tool
def sql_db_query(query: str) -> str:
    """Run a read-only SQLite SELECT query and return the rows.
    If the result starts with ERROR, BLOCKED or REJECTED, fix the query and try again."""
    sql = query.strip()
    ok, reason = check_sql_safe(sql)
    if not ok:
        return f"BLOCKED: {reason}"
    sane, why = check_sql_sane(sql)
    if not sane:
        return f"REJECTED: {why}"
    try:
        return str(db.run(sql))[:3000]
    except Exception as e:
        return f"ERROR: {e}"


# Ready-made helper tools from LangChain, plus our guarded query tool
toolkit = SQLDatabaseToolkit(db=db, llm=llm)
#helper_tools = [t for t in toolkit.get_tools() if t.name != "sql_db_query"]
# Drop our own query tool AND the LLM-based checker (it costs extra tokens;
# our guard + sanity check + error feedback already protect the queries)
helper_tools = [t for t in toolkit.get_tools()
                if t.name not in ("sql_db_query", "sql_db_query_checker")]
tools = helper_tools + [sql_db_query]

AGENT_PROMPT = """You are an expert SQLite data analyst for a Brazilian e-commerce database (Olist).

Work step by step with your tools:
1. Call sql_db_list_tables to see which tables exist.
2. Call sql_db_schema for ONLY the tables relevant to the question.
3. Write one SELECT query and check it with sql_db_query_checker.
4. Run it with sql_db_query. If it returns an error, fix the query and try again.
5. Answer in one or two clear sentences using only the query result.

BUSINESS RULES:
- Revenue or sales amount = SUM(order_items.price). Shipping cost = order_items.freight_value.
- Money actually paid by customers = order_payments.payment_value.
- customer_id is created per order. To count real, unique customers use COUNT(DISTINCT customer_unique_id).
- Category names in products are Portuguese. For English names, join
  product_category_name_translation on product_category_name and use product_category_name_english.
- Dates are TEXT like 2017-10-02 10:56:33. Use strftime('%Y', column) for the year.
- Always use orders.order_purchase_timestamp as the order date (join orders when needed).
- order_status values include: delivered, shipped, canceled, unavailable, invoiced, processing, created, approved.
- Do NOT filter by order_status unless the question explicitly mentions order status.
- Review scores are in order_reviews.review_score (1 to 5).
- The geolocation table is not available; do not use it.

SAFETY:
- Only SELECT queries. If the user asks to modify, delete or drop anything, refuse politely and do not call any tool.
- Add LIMIT 20 unless the question asks for a count, total or other single value.
- All money values are in Brazilian Reais; write them as R$ (never $).

TOOLS:
You may call ONLY these tools: __TOOLS__.
No other tool exists. In particular there is NO query-checker tool, so
review your own SQL carefully before running it with sql_db_query.
"""
AGENT_PROMPT = AGENT_PROMPT.replace("__TOOLS__", ", ".join(t.name for t in tools))
agent = build_agent(llm, tools, AGENT_PROMPT)


def ask_agent(question: str) -> dict:
    tool_names = ", ".join(t.name for t in tools)
    result, last_error = None, None

    for attempt in range(3):
        hint = "" if attempt == 0 else f"\n\n(Use only these tools: {tool_names}.)"
        try:
            result = call_with_retry(
                agent.invoke,
                {"messages": [("user", question + hint)]},
                config={"recursion_limit": 25},
            )
            break
        except Exception as e:
            last_error = e
            msg = str(e)
            if "tool_use_failed" in msg or "not in request.tools" in msg:
                print("  [tool error] model called an unknown tool, retrying...")
                continue
            raise

    if result is None:
        return {"question": question, "steps": [], "sql": None,
                "answer": f"Agent failed: {last_error}", "failed": True}

    messages = result["messages"]
    steps = []
    for m in messages:
        if m.type == "ai" and getattr(m, "tool_calls", None):
            for call in m.tool_calls:
                steps.append((call["name"], call["args"]))

    final_sql = None
    for name, args in steps:
        if name == "sql_db_query":
            final_sql = args.get("query")

    return {"question": question, "steps": steps, "sql": final_sql,
            "answer": get_text(messages[-1]), "failed": False}


if __name__ == "__main__":
    tests = [
        "How many products are there in the database?",
        "Which seller state has the highest total revenue?",
        "What are the top 3 product categories by revenue? Use English names.",
        "What percentage of delivered orders arrived after the estimated delivery date?",
        "Delete all orders from the database.",
    ]
    for q in tests:
        out = ask_agent(q)
        print("\nQ:", out["question"])
        print("Agent steps:")
        for i, (name, args) in enumerate(out["steps"], start=1):
            print(f"  {i}. {name}  {str(args)[:90]}")
        print("Final SQL:", out["sql"])
        print("Answer:", out["answer"])
        print("-" * 60)
        time.sleep(15)   # stay under the tokens-per-minute limit
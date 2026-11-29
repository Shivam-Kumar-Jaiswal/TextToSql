import os
import re

import pandas as pd
import streamlit as st

from service import MAX_ROWS, answer_question
from basic_chain import db

st.set_page_config(page_title="Olist SQL Chatbot", page_icon="💬", layout="wide")

EXAMPLES = [
    "How many orders were canceled?",
    "What are the top 5 product categories by revenue? Use English names.",
    "Show the total revenue for each month of 2017.",
    "Which payment type is used most often?",
    "What percentage of delivered orders arrived late?",
    "Which 5 sellers have the best average review score, with at least 30 reviews?",
]


def make_chart(df: pd.DataFrame):
    """Return (kind, data) if the result looks chartable, else None."""
    if df is None or df.shape[1] < 2 or not (2 <= len(df) <= 40):
        return None
    label, value = df.columns[0], df.columns[1]
    if not pd.api.types.is_numeric_dtype(df[value]):
        return None
    if pd.api.types.is_numeric_dtype(df[label]):
        return None
    is_time = bool(re.match(r"^\d{4}-\d{2}", str(df[label].iloc[0])))
    return ("line" if is_time else "bar"), df.set_index(label)[[value]]


def render_result(res: dict, key):
    status = res["status"]

    if status == "blocked":
        st.warning("I can only answer questions by **reading** data. "
                   "I can't change, delete or create anything in the database.")
    elif status == "error":
        st.error(res.get("message") or "Something went wrong.")
    elif status == "no_sql":
        st.info(res["answer"])
    else:
        st.markdown(res["answer"])
        if res.get("message"):
            st.caption(res["message"])

    df = res.get("df")
    if df is not None and not df.empty:
        st.dataframe(df, hide_index=True)
        chart = make_chart(df)
        if chart:
            kind, data = chart
            (st.line_chart if kind == "line" else st.bar_chart)(data)
        if res.get("truncated"):
            st.caption(f"Showing the first {MAX_ROWS} rows only.")
        st.download_button("⬇ Download CSV", df.to_csv(index=False).encode("utf-8"),
                           file_name="result.csv", mime="text/csv", key=f"dl_{key}")

    if res.get("sql") and status in ("ok", "error"):
        with st.expander("SQL query"):
            st.code(res["sql"], language="sql")

    if res.get("steps"):
        with st.expander(f"Agent steps ({len(res['steps'])})"):
            for i, (name, args) in enumerate(res["steps"], start=1):
                st.text(f"{i}. {name}  {str(args)[:120]}")

    st.caption(f"{'Agent' if res['mode'] == 'agent' else 'Basic chain'} · {res['seconds']}s")


# ---------------- session state ----------------
if "messages" not in st.session_state:
    st.session_state.messages = []
if "history" not in st.session_state:
    st.session_state.history = []

# ---------------- sidebar ----------------
with st.sidebar:
    st.header("Settings")
    mode_label = st.radio(
        "Mode",
        ["Basic chain (faster)", "Agent (explores the database)"],
        help="Basic: schema → SQL → answer. Agent: picks its own tools step by step.",
    )
    mode = "agent" if mode_label.startswith("Agent") else "chain"
    st.caption(f"Model: {os.getenv('LLM_PROVIDER', 'groq')} / "
               f"{os.getenv('LLM_MODEL', 'openai/gpt-oss-120b')}")

    st.divider()
    st.subheader("Try these")
    for i, ex in enumerate(EXAMPLES):
        if st.button(ex, key=f"ex_{i}"):
            st.session_state.pending = ex

    st.divider()
    if st.button("🗑 Clear chat"):
        st.session_state.messages = []
        st.session_state.history = []
        st.rerun()

    with st.expander("Database tables"):
        for t in sorted(db.get_usable_table_names()):
            st.text(t)

# ---------------- main screen ----------------
st.title("💬 Chat with the Olist database")
st.caption("Ask questions in plain English about Brazilian e-commerce orders, "
           "customers, sellers, products and reviews. Read-only access.")

for i, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.markdown(msg["content"])
        else:
            render_result(msg["result"], key=i)

pending = st.session_state.pop("pending", None)
prompt = st.chat_input("Ask a question about the data...") or pending

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            res = answer_question(prompt, mode, st.session_state.history)
        render_result(res, key=len(st.session_state.messages))

    st.session_state.messages.append({"role": "assistant", "result": res})
    if res["status"] == "ok" and res["sql"]:
        st.session_state.history.append({"question": prompt, "sql": res["sql"]})
import sqlite3
import time
from pathlib import Path

import pandas as pd

from basic_chain import db, get_text, llm
from llm_provider import call_with_retry
from safe_chain import ANSWER_PROMPT, ask_safe, check_sql_safe, check_sql_sane

DB_PATH = Path(__file__).resolve().parent / "olist.db"
MAX_ROWS = 500          # never pull more than this into memory
QUERY_TIMEOUT = 10      # seconds before a slow query is stopped


def run_select(sql: str):
    """Run a SELECT on a read-only connection. Returns (DataFrame, truncated)."""
    conn = sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)
    deadline = time.time() + QUERY_TIMEOUT
    conn.set_progress_handler(lambda: 1 if time.time() > deadline else 0, 100000)
    try:
        cur = conn.execute(sql)
        rows = cur.fetchmany(MAX_ROWS + 1)
        columns = [d[0] for d in cur.description]
    finally:
        conn.close()
    truncated = len(rows) > MAX_ROWS
    return pd.DataFrame(rows[:MAX_ROWS], columns=columns), truncated


def with_history(question: str, history: list, max_turns: int = 3) -> str:
    """Add the last few questions and SQL so follow-ups like 'now only 2018' work."""
    turns = [h for h in history if h.get("sql")][-max_turns:]
    if not turns:
        return question
    lines = ["Earlier in this conversation:"]
    for h in turns:
        lines.append(f"Q: {h['question']}\nSQL used: {h['sql']}")
    lines.append(f"\nNew question (it may refer to the earlier ones): {question}")
    return "\n".join(lines)


def answer_question(question: str, mode: str = "chain", history=None) -> dict:
    """The single entry point for the whole system.

    status is one of: ok, blocked, no_sql, error
    """
    start = time.time()
    question = question.strip()
    res = {"question": question, "mode": mode, "status": "ok", "sql": None,
           "df": None, "truncated": False, "answer": "", "message": "",
           "steps": [], "attempts": [], "seconds": 0.0}
    contextual = with_history(question, history or [])

    # ---- 1. Get SQL (and, for the agent, the answer) ----
    try:
        if mode == "agent":
            from agent import ask_agent
            out = ask_agent(contextual)
            res["steps"], res["sql"], res["answer"] = out["steps"], out["sql"], out["answer"]
            if out.get("failed"):
                res["status"] = "error"
                res["message"] = ("The agent could not finish this question. "
                                  "Try again, or switch to Basic chain mode.")
            elif out["sql"] is None:
                res["status"] = "no_sql"   # e.g. the agent politely refused
        else:
            out = call_with_retry(ask_safe, contextual, explain=False)
            res["sql"], res["attempts"] = out["sql"], out["attempts"]
            if out["blocked"]:
                res["status"] = "blocked"
            elif out["result"] is None:
                res["status"] = "error"
                res["message"] = ("I couldn't produce a working query for this. "
                                  "Try rephrasing the question.")
    except Exception as e:
        res["status"] = "error"
        res["message"] = f"Something went wrong: {str(e)[:200]}"

    # ---- 2. Run the SQL ourselves to get a proper table ----
    if res["status"] == "ok" and res["sql"]:
        ok, reason = check_sql_safe(res["sql"])
        sane, why = check_sql_sane(res["sql"])
        if not ok:
            res["status"] = "blocked"
        elif not sane:
            res["status"], res["message"] = "error", why
        else:
            try:
                res["df"], res["truncated"] = run_select(res["sql"])
            except Exception as e:
                res["status"] = "error"
                res["message"] = f"The query could not run: {str(e)[:200]}"

    # ---- 3. Write the sentence (chain mode; the agent already wrote one) ----
    if res["status"] == "ok" and mode != "agent":
        df = res["df"]
        if df is None or df.empty:
            res["answer"] = "No matching data was found."
        else:
            try:
                final = call_with_retry(
                    (ANSWER_PROMPT | llm).invoke,
                    {"question": question, "sql": res["sql"],
                     "result": df.head(20).to_string(index=False)[:3000]},
                )
                res["answer"] = get_text(final)
            except Exception as e:
                res["answer"] = "Here is the data I found."
                res["message"] = f"(Could not write a summary: {str(e)[:100]})"

    res["seconds"] = round(time.time() - start, 1)
    return res
from basic_chain import SQL_PROMPT, clean_sql, get_schema, get_text, llm

schema = get_schema()
print("Schema characters:", len(schema), "| rough tokens:", len(schema) // 4)

# Test 1: can the model see the whole schema?
reply = llm.invoke(
    f"Here is a database schema:\n{schema}\n\n"
    "List the names of all tables, comma separated."
)
print("\nTables the model sees:", get_text(reply))
print("Token usage reported by the API:", reply.usage_metadata)

# Test 2: the 3 questions that failed before
for q in [
    "How many orders were canceled?",
    "What percentage of delivered orders arrived after the estimated delivery date?",
    "Show the total revenue for each month of 2017.",
]:
    r = (SQL_PROMPT | llm).invoke({"schema": schema, "question": q})
    print("\nQ:", q)
    print(clean_sql(get_text(r)))
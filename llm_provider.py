import os

from dotenv import load_dotenv

load_dotenv()


def get_llm():
    """One place to choose the model. Change .env, not the code."""
    provider = os.getenv("LLM_PROVIDER", "groq").lower()
    model = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")

    if provider == "groq":
        from langchain_groq import ChatGroq
        return ChatGroq(model=model, temperature=0)

    from langchain_google_genai import ChatGoogleGenerativeAI
    return ChatGoogleGenerativeAI(model=model, temperature=0)
import time


def call_with_retry(fn, *args, tries=6, wait=20, **kwargs):
    """Call fn; if the API says 'rate limit', wait and try again."""
    for attempt in range(1, tries + 1):
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            text = (type(e).__name__ + " " + str(e)).lower()
            if "429" in text or "ratelimit" in text or "rate limit" in text:
                print(f"  [rate limit] waiting {wait}s "
                      f"(try {attempt}/{tries})...")
                time.sleep(wait)
            else:
                raise
    raise RuntimeError("Still rate limited after several retries.")
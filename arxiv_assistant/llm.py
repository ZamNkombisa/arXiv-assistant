from time import time

from langchain_groq import ChatGroq

from .config import settings


def get_llm(model: str | None = None) -> ChatGroq:
    """The language model used to write answers. Temperature 0 keeps answers as steady as possible."""
    return ChatGroq(
        model=model or settings.llm_model,
        api_key=settings.groq_api_key,
        temperature=0,
    )

def short_error(e: Exception) -> str:
    return f"{type(e).__name__}: {str(e)[:200]}"

def call_with_retry(fn, label: str, attempts: int = 4):
    """Call fn(). On a per-minute rate limit, wait and try again. A daily limit is raised at once."""
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as e:
            text = str(e)
            if "per day" in text or attempt == attempts:
                raise
            is_limit = "429" in text or "RateLimit" in type(e).__name__
            wait = 20 * attempt if is_limit else 1
            print(f"[{label}] {type(e).__name__}, waiting {wait}s (attempt {attempt})")
            time.sleep(wait)

if __name__ == "__main__":
    reply = get_llm().invoke("Say hello in exactly five words.")
    print(reply.content)
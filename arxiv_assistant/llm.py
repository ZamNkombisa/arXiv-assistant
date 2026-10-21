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

if __name__ == "__main__":
    reply = get_llm().invoke("Say hello in exactly five words.")
    print(reply.content)
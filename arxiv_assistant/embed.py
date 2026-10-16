import numpy as np

from .config import settings

_model = None


def get_model():
    """Load the model once and reuse it. Loading takes seconds, so we never do it per call."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(settings.embed_model, device="cpu")
    return _model


def embed_passages(texts: list[str]) -> np.ndarray:
    """Turn a list of texts into an array of normalised 384-number vectors."""
    vectors = get_model().encode(
        texts,
        batch_size=settings.embed_batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return np.asarray(vectors, dtype=np.float32)

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def embed_query(text: str) -> np.ndarray:
    return embed_passages([QUERY_PREFIX + text])[0]


if __name__ == "__main__":
    sentences = [
        "How do I find relevant documents for a search query?",
        "Retrieving documents that match a user's question",
        "The cat sat on the warm windowsill",
    ]
    vectors = embed_passages(sentences)
    print("shape:", vectors.shape)

    similarity = vectors @ vectors.T
    print("similarity of sentence 0 vs 1:", round(float(similarity[0, 1]), 2))
    print("similarity of sentence 0 vs 2:", round(float(similarity[0, 2]), 2))
    print("similarity of sentence 1 vs 2:", round(float(similarity[1, 2]), 2))
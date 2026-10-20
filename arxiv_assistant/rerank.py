from .config import settings

_model = None


def get_reranker():
    global _model
    if _model is None:
        from sentence_transformers import CrossEncoder

        _model = CrossEncoder(settings.rerank_model, device="cpu")
    return _model


def rerank(query: str, candidates: list[dict], limit: int) -> list[dict]:
    """Score each (query, chunk) pair together and return the best `limit` chunks."""
    if not candidates:
        return []

    pairs = [(query, f"{c['title']}. {c['text']}") for c in candidates]
    scores = get_reranker().predict(pairs)

    ranked = sorted(zip(candidates, scores), key=lambda pair: pair[1], reverse=True)
    return [{**chunk, "rerank_score": float(score)} for chunk, score in ranked[:limit]]
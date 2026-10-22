import argparse

from .db import connect
from .embed import embed_query
from .rerank import rerank
import re

RRF_K = 60

DENSE_SQL = """
SELECT c.id, c.arxiv_id, c.section, c.page, c.text, p.title,
       1 - (c.embedding <=> %s) AS score
FROM chunks c JOIN papers p USING (arxiv_id)
ORDER BY c.embedding <=> %s
LIMIT %s
"""

KEYWORD_SQL = """
SELECT c.id, c.arxiv_id, c.section, c.page, c.text, p.title,
       ts_rank(c.tsv, q) AS score
FROM chunks c JOIN papers p USING (arxiv_id),
     websearch_to_tsquery('english', %s) q
WHERE c.tsv @@ q
ORDER BY score DESC
LIMIT %s
"""


def dense_search(conn, query: str, limit: int) -> list[dict]:
    vector = embed_query(query)
    return conn.execute(DENSE_SQL, (vector, vector, limit)).fetchall()


COMMON_SHARE = 0.20  # a word in more than 5% of chunks is too common to help rank

_doc_freq: dict[str, int] | None = None
_total_chunks = 0


def doc_freq(conn) -> tuple[dict[str, int], int]:
    """Count how many chunks each word appears in. Computed once, then cached."""
    global _doc_freq, _total_chunks
    if _doc_freq is None:
        rows = conn.execute("SELECT word, ndoc FROM ts_stat('SELECT tsv FROM chunks')").fetchall()
        _doc_freq = {r["word"]: r["ndoc"] for r in rows}
        _total_chunks = conn.execute("SELECT count(*) AS n FROM chunks").fetchone()["n"]
    return _doc_freq, _total_chunks


def keyword_terms(conn, query: str) -> list[str]:
    """Pick the query words distinctive enough to search for. Common words only add noise."""
    freq, total = doc_freq(conn)
    words = [w for w in re.findall(r"\w[\w-]*", query) if w.lower() != "or"]

    distinctive, everything = [], []
    for word in words:
        lexemes = [
            r["lexeme"]
            for r in conn.execute(
                "SELECT lexeme FROM unnest(to_tsvector('english', %s))", (word,)
            ).fetchall()
        ]
        counts = [freq[lexeme] for lexeme in lexemes if lexeme in freq]
        if not counts:
            continue
        everything.append(word)
        if min(counts) / total <= COMMON_SHARE:
            distinctive.append(word)

    return distinctive or everything


def keyword_search(conn, query: str, limit: int) -> list[dict]:
    terms = keyword_terms(conn, query)
    if not terms:
        return []
    return conn.execute(KEYWORD_SQL, (" or ".join(terms), limit)).fetchall()


def rrf_fuse(rankings: dict[str, list[dict]], k: int = RRF_K) -> list[dict]:
    """Merge ranked lists by position. Each list adds 1 / (k + rank) to a chunk's score."""
    scores: dict[int, float] = {}
    rows: dict[int, dict] = {}
    ranks: dict[int, dict[str, int]] = {}

    for name, ranking in rankings.items():
        for rank, row in enumerate(ranking, start=1):
            chunk_id = row["id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
            rows.setdefault(chunk_id, row)
            ranks.setdefault(chunk_id, {})[name] = rank

    fused = []
    for chunk_id in sorted(scores, key=scores.get, reverse=True):
        fused.append({**rows[chunk_id], "score": scores[chunk_id], "ranks": ranks[chunk_id]})
    return fused


def hybrid_search(conn, query: str, limit: int, candidates: int = 20) -> list[dict]:
    dense = dense_search(conn, query, candidates)
    keyword = keyword_search(conn, query, candidates)
    return rrf_fuse({"dense": dense, "keyword": keyword})[:limit]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--mode", choices=["dense", "keyword", "hybrid"], default="hybrid")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--rerank", action="store_true", help="hybrid search, then cross-encoder rerank")
    args = parser.parse_args()

    searches = {"dense": dense_search, "keyword": keyword_search, "hybrid": hybrid_search}
    with connect() as conn:
        if args.rerank:
            candidates = hybrid_search(conn, args.query, limit=20)
            for position, c in enumerate(candidates, start=1):
                c["fused_rank"] = position
            results = rerank(args.query, candidates, args.limit)
            for r in results:
                r["score"] = r["rerank_score"]
        else:
            results = searches[args.mode](conn, args.query, args.limit)

    if not results:
        print("no results")
    for position, r in enumerate(results, start=1):
        print(f"\n{position}. [{r['score']:.4f}] {r['title']}")
        print(f"   {r['arxiv_id']} | {r['section']} | page {r['page']}")
        if "fused_rank" in r:
            print(f"   was #{r['fused_rank']} before reranking")
        if "ranks" in r:
            found_by = ", ".join(f"{name} #{rank}" for name, rank in r["ranks"].items())
            print(f"   found by: {found_by}")
        print(f"   {r['text'][:200]}...")
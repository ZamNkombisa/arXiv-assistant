import argparse

from .db import connect
from .embed import embed_query

DENSE_SQL = """
SELECT c.arxiv_id, c.section, c.page, c.text, p.title,
       1 - (c.embedding <=> %s) AS score
FROM chunks c JOIN papers p USING (arxiv_id)
ORDER BY c.embedding <=> %s
LIMIT %s
"""

KEYWORD_SQL = """
SELECT c.arxiv_id, c.section, c.page, c.text, p.title,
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


def keyword_search(conn, query: str, limit: int) -> list[dict]:
    return conn.execute(KEYWORD_SQL, (query, limit)).fetchall()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--mode", choices=["dense", "keyword"], default="dense")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()

    with connect() as conn:
        search = dense_search if args.mode == "dense" else keyword_search
        results = search(conn, args.query, args.limit)

    if not results:
        print("no results")
    for rank, r in enumerate(results, start=1):
        print(f"\n{rank}. [{r['score']:.3f}] {r['title']}")
        print(f"   {r['arxiv_id']} | {r['section']} | page {r['page']}")
        print(f"   {r['text'][:220]}...")
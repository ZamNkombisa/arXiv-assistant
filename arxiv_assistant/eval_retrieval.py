import json
import time
from pathlib import Path

from .db import connect
from .rerank import rerank
from .search import dense_search, hybrid_search, keyword_search

GOLD = Path("eval/gold.jsonl")
OUT = Path("eval/retrieval_results.json")
K = 10


def load_gold(conn) -> list[dict]:
    """Read the gold questions and look up each correct chunk's database id."""
    records = [json.loads(line) for line in GOLD.read_text(encoding="utf-8").splitlines() if line.strip()]
    usable = []
    for r in records:
        row = conn.execute(
            "SELECT id FROM chunks WHERE arxiv_id = %s AND chunk_index = %s",
            (r["arxiv_id"], r["chunk_index"]),
        ).fetchone()
        if row:
            r["chunk_id"] = row["id"]
            usable.append(r)
        else:
            print(f"warning: {r['id']} points at a chunk that no longer exists, skipping")
    return usable


def run_dense(conn, query):
    return dense_search(conn, query, K)


def run_keyword(conn, query):
    return keyword_search(conn, query, K)


def run_hybrid(conn, query):
    return hybrid_search(conn, query, limit=K, candidates=20)


def run_hybrid_rerank(conn, query):
    fused = hybrid_search(conn, query, limit=20, candidates=20)
    return rerank(query, fused, K)


METHODS = {
    "dense": run_dense,
    "keyword": run_keyword,
    "hybrid": run_hybrid,
    "hybrid+rerank": run_hybrid_rerank,
}


def rank_of(rows: list[dict], chunk_id: int) -> int | None:
    for position, row in enumerate(rows, start=1):
        if row["id"] == chunk_id:
            return position
    return None


def main() -> None:
    with connect() as conn:
        gold = load_gold(conn)
        print(f"evaluating {len(gold)} questions\n")

        # Warm-up: the first call loads the models, which would distort the timings.
        for run in METHODS.values():
            run(conn, gold[0]["question"])

        details: dict[str, dict] = {}
        rows_out = []

        for name, run in METHODS.items():
            ranks, seconds = [], []
            for q in gold:
                start = time.perf_counter()
                results = run(conn, q["question"])
                seconds.append(time.perf_counter() - start)
                ranks.append(rank_of(results, q["chunk_id"]))

            n = len(ranks)
            hit = lambda k: sum(1 for r in ranks if r is not None and r <= k) / n
            mrr = sum(1 / r for r in ranks if r is not None) / n
            rows_out.append((name, hit(1), hit(5), hit(10), mrr, 1000 * sum(seconds) / n))
            details[name] = {q["id"]: r for q, r in zip(gold, ranks)}

    print(f"{'method':<16}{'hit@1':>8}{'hit@5':>8}{'hit@10':>8}{'MRR':>8}{'ms/query':>10}")
    for name, h1, h5, h10, mrr, ms in rows_out:
        print(f"{name:<16}{h1:>8.2f}{h5:>8.2f}{h10:>8.2f}{mrr:>8.3f}{ms:>10.0f}")

    OUT.write_text(json.dumps(details, indent=2), encoding="utf-8")
    print(f"\nper-question ranks saved to {OUT}")

    missed = [qid for qid, rank in details["hybrid+rerank"].items() if rank is None]
    print(f"hybrid+rerank missed {len(missed)} questions entirely: {', '.join(missed) or 'none'}")


if __name__ == "__main__":
    main()
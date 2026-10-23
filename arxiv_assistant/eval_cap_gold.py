from .db import connect
from .eval_retrieval import load_gold, run_hybrid_rerank

EVIDENCE = 5


def apply_cap(rows: list[dict], cap: int, limit: int = EVIDENCE) -> list[dict]:
    """Keep results in rank order, skipping a paper's extra chunks once it has `cap` of them."""
    kept, per_paper = [], {}
    for row in rows:
        paper = row["arxiv_id"]
        if cap and per_paper.get(paper, 0) >= cap:
            continue
        per_paper[paper] = per_paper.get(paper, 0) + 1
        kept.append(row)
        if len(kept) == limit:
            break
    return kept


def main() -> None:
    caps = [0, 3, 2]  # 0 means no cap
    with connect() as conn:
        gold = load_gold(conn)
        print(f"retrieving for {len(gold)} questions\n")
        results = {q["id"]: run_hybrid_rerank(conn, q["question"]) for q in gold}

    print(f"{'cap':<8}{'right chunk first':>19}{'right chunk in top 5':>22}{'right paper in top 5':>22}")
    lost: dict[int, list[str]] = {}
    for cap in caps:
        first = in_top5 = paper_in_top5 = 0
        lost[cap] = []
        for q in gold:
            kept = apply_cap(results[q["id"]], cap)
            ids = [r["id"] for r in kept]
            first += bool(ids) and ids[0] == q["chunk_id"]
            hit = q["chunk_id"] in ids
            in_top5 += hit
            paper_in_top5 += any(r["arxiv_id"] == q["arxiv_id"] for r in kept)
            if not hit:
                lost[cap].append(q["id"])
        label = "no cap" if cap == 0 else f"cap {cap}"
        print(f"{label:<8}{first:>14}/{len(gold)}{in_top5:>17}/{len(gold)}{paper_in_top5:>17}/{len(gold)}")

    base = set(lost[0])
    for cap in caps[1:]:
        newly_lost = sorted(set(lost[cap]) - base)
        print(f"\ncap {cap} loses the right chunk on: {', '.join(newly_lost) or 'no extra questions'}")


if __name__ == "__main__":
    main()
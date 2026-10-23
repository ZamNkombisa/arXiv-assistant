import argparse
import json
from collections import Counter
from pathlib import Path

from .planner import plan_question
from .retriever import ArxivRetriever

QUESTIONS = Path("eval/multi.jsonl")
PLANS = Path("eval/multi_plans.json")
EVIDENCE = 5
POOL = 15


def load_questions() -> list[dict]:
    lines = QUESTIONS.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def load_plans(questions: list[dict], replan: bool) -> dict[str, list[str]]:
    """Plan each question once and keep the result, so every variant is tested on the same plans."""
    plans = {}
    if PLANS.exists() and not replan:
        plans = json.loads(PLANS.read_text(encoding="utf-8"))

    changed = False
    for q in questions:
        if q["id"] not in plans:
            plans[q["id"]] = plan_question(q["question"])
            changed = True

    if changed:
        PLANS.write_text(json.dumps(plans, indent=2, ensure_ascii=False), encoding="utf-8")
    return plans


def merge(lists: list[list], limit: int, cap: int = 0) -> list:
    """Round-robin merge of ranked lists. Skips duplicate chunks and, if cap is set, a paper's extra chunks."""
    merged, seen, per_paper = [], set(), Counter()
    for rank in range(max(len(items) for items in lists)):
        for items in lists:
            if rank >= len(items):
                continue
            doc = items[rank]
            chunk_id = doc.metadata["chunk_id"]
            paper = doc.metadata["arxiv_id"]
            if chunk_id in seen or (cap and per_paper[paper] >= cap):
                continue
            seen.add(chunk_id)
            per_paper[paper] += 1
            merged.append(doc)
            if len(merged) == limit:
                return merged
    return merged


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cap", type=int, default=0, help="max chunks per paper (0 = no cap)")
    parser.add_argument("--replan", action="store_true", help="ask the planner again instead of reusing saved plans")
    parser.add_argument("--tag", default="", help="save per-question results to eval/multi_retrieval_<tag>.json")
    args = parser.parse_args()

    questions = load_questions()
    plans = load_plans(questions, args.replan)
    retriever = ArxivRetriever(k=POOL)

    rows = []
    for item in questions:
        queries = plans[item["id"]]
        lists = [retriever.invoke(q) for q in queries]
        docs = merge(lists, EVIDENCE, args.cap)

        per_paper = Counter(d.metadata["arxiv_id"] for d in docs)
        expected = item["expected_papers"]
        counts = {p: per_paper[p] for p in expected}
        rows.append({
            "id": item["id"],
            "queries": len(queries),
            "chunks": counts,
            "retrieved": sum(1 for c in counts.values() if c > 0),
            "expected": len(expected),
            "min_chunks": min(counts.values()),
            "other_papers": len(docs) - sum(counts.values()),
        })

    label = f"cap {args.cap}" if args.cap else "no cap"
    total_expected = sum(r["expected"] for r in rows)
    print(f"\n=== retrieval only, {len(rows)} multi-part questions, {label}, {EVIDENCE} chunks of evidence ===")
    print(f"expected papers retrieved                        {sum(r['retrieved'] for r in rows)}/{total_expected}")
    print(f"average fewest chunks any expected paper got      {sum(r['min_chunks'] for r in rows) / len(rows):.1f}")
    print(f"questions where every expected paper got 2+       {sum(1 for r in rows if r['min_chunks'] >= 2)}/{len(rows)}")
    print(f"chunks that came from papers not expected         {sum(r['other_papers'] for r in rows)}/{EVIDENCE * len(rows)}")
    for r in rows:
        print(f"  {r['id']}  {r['queries']} quer{'y' if r['queries'] == 1 else 'ies'}  "
              f"chunks per expected paper: {r['chunks']}  other: {r['other_papers']}")

    if args.tag:
        out = Path(f"eval/multi_retrieval_{args.tag}.json")
        out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(f"saved to {out}")


if __name__ == "__main__":
    main()
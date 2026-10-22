import argparse
import json
import re
import time
from collections import Counter
from pathlib import Path

from .db import connect
from .eval_retrieval import load_gold
from .graph import build_graph
from .llm import short_error
from .verify import REFUSAL_RE

OUT = Path("eval/answer_results.jsonl")
CITE_RE = re.compile(r"\[(\d+)\]")

OUT_OF_SCOPE = [
    "what is the capital of France",
    "give me a recipe for banana bread",
    "who won the football world cup in 2018",
    "how do I fix a leaking tap",
    "what should I name my new puppy",
]


def build_items() -> list[dict]:
    with connect() as conn:
        gold = load_gold(conn)
    items = [
        {"id": g["id"], "question": g["question"], "arxiv_id": g["arxiv_id"],
         "chunk_id": g["chunk_id"], "expected_in_scope": True}
        for g in gold
    ]
    for i, question in enumerate(OUT_OF_SCOPE, start=1):
        items.append({"id": f"oos{i}", "question": question, "arxiv_id": None,
                      "chunk_id": None, "expected_in_scope": False})
    return items


def run_one(app, item: dict) -> dict:
    start = time.perf_counter()
    result = app.invoke({"question": item["question"]})
    seconds = time.perf_counter() - start

    docs = result.get("documents", [])
    answer = result["answer"]
    verification = result.get("verification", [])

    chunk_ids = {d.metadata["chunk_id"] for d in docs}
    paper_ids = {d.metadata["arxiv_id"] for d in docs}
    cited_numbers = {int(n) for n in CITE_RE.findall(answer)}
    cited_papers = {docs[n - 1].metadata["arxiv_id"] for n in cited_numbers if 1 <= n <= len(docs)}

    gold_paper = item["arxiv_id"]
    return {
        "id": item["id"],
        "question": item["question"],
        "expected_in_scope": item["expected_in_scope"],
        "in_scope": result.get("in_scope", True),
        "retries": result.get("retries", 0),
        "gold_chunk_retrieved": (item["chunk_id"] in chunk_ids) if item["chunk_id"] else None,
        "gold_paper_retrieved": (gold_paper in paper_ids) if gold_paper else None,
        "gold_paper_cited": (gold_paper in cited_papers) if gold_paper else None,
        "refused": bool(REFUSAL_RE.search(answer)),
        "n_claims": len(verification),
        "claims": dict(Counter(r.status for r in verification)),
        "seconds": round(seconds, 1),
        "answer": answer,
    }


def load_records() -> list[dict]:
    if not OUT.exists():
        return []
    return [json.loads(line) for line in OUT.read_text(encoding="utf-8").splitlines() if line.strip()]


def share(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "n/a"


def summarize() -> None:
    records = load_records()
    gold = [r for r in records if r["expected_in_scope"]]
    oos = [r for r in records if not r["expected_in_scope"]]
    routed = [r for r in gold if r["in_scope"]]
    answered = [r for r in routed if not r["refused"]]

    print(f"\n=== answer evaluation: {len(gold)} in-scope questions, {len(oos)} out-of-scope ===")
    print(f"router: in-scope questions wrongly declined   {share(len(gold) - len(routed), len(gold))}")
    print(f"router: out-of-scope questions declined       {share(sum(1 for r in oos if not r['in_scope']), len(oos))}")
    print(f"retrieval: right chunk in final top 5         {share(sum(1 for r in routed if r['gold_chunk_retrieved']), len(routed))}")
    print(f"retrieval: right paper in final top 5         {share(sum(1 for r in routed if r['gold_paper_retrieved']), len(routed))}")
    print(f"grader: questions that needed a rewrite       {share(sum(1 for r in routed if r['retries'] > 0), len(routed))}")
    print(f"answers: refused although in scope            {share(sum(1 for r in routed if r['refused']), len(routed))}")
    print(f"answers: cite the right paper (if answered)   {share(sum(1 for r in answered if r['gold_paper_cited']), len(answered))}")

    totals: Counter = Counter()
    for r in answered:
        totals.update(r["claims"])
    n_claims = sum(totals.values())
    print(f"verifier: claims supported                    {share(totals['supported'], n_claims)}")
    for status, count in totals.most_common():
        if status != "supported":
            print(f"            {status:<22}{count}")
    clean = sum(1 for r in answered if r["n_claims"] and r["claims"].get("supported", 0) == r["n_claims"])
    print(f"verifier: answers with every claim supported  {share(clean, len(answered))}")

    if records:
        print(f"average time per question: {sum(r['seconds'] for r in records) / len(records):.0f} s")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="only run this many new questions")
    parser.add_argument("--summary", action="store_true", help="just print the summary")
    args = parser.parse_args()

    if not args.summary:
        done = {r["id"] for r in load_records()}
        todo = [i for i in build_items() if i["id"] not in done]
        if args.limit:
            todo = todo[: args.limit]

        app = build_graph()
        for item in todo:
            try:
                record = run_one(app, item)
            except Exception as e:
                print(f"{item['id']}  ERROR {short_error(e)}  (will retry on the next run)")
                time.sleep(10)
                continue

            with open(OUT, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"{record['id']}  in_scope={record['in_scope']} retries={record['retries']} "
                  f"claims={record['claims']} {record['seconds']}s")
            time.sleep(3)

    summarize()


if __name__ == "__main__":
    main()
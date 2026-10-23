import argparse
import json
import re
import time
from collections import Counter
from pathlib import Path

from .graph import build_graph
from .llm import short_error

CITE_RE = re.compile(r"\[(\d+)\]")


def load_questions() -> list[dict]:
    lines = Path("eval/multi.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def measure(item: dict, result: dict) -> dict:
    docs = result.get("documents", [])
    answer = result["answer"]
    expected = item["expected_papers"]

    chunks_per_paper = Counter(d.metadata["arxiv_id"] for d in docs)
    cited_numbers = {int(n) for n in CITE_RE.findall(answer)}
    cited_papers = {docs[n - 1].metadata["arxiv_id"] for n in cited_numbers if 1 <= n <= len(docs)}

    return {
        "id": item["id"],
        "expected": len(expected),
        "retrieved": sum(1 for p in expected if chunks_per_paper[p] > 0),
        "cited": sum(1 for p in expected if p in cited_papers),
        "min_chunks": min(chunks_per_paper[p] for p in expected),
        "chunks": {p: chunks_per_paper[p] for p in expected},
        "total_chunks": len(docs),
        "answer": answer,
    }


def summarize(records: list[dict], tag: str) -> None:
    n = len(records)
    expected = sum(r["expected"] for r in records)
    balanced = sum(1 for r in records if r["min_chunks"] >= 2)

    print(f"\n=== multi-part questions ({tag}): {n} questions ===")
    print(f"expected papers retrieved      {sum(r['retrieved'] for r in records)}/{expected}")
    print(f"expected papers cited          {sum(r['cited'] for r in records)}/{expected}")
    print(f"average fewest chunks any expected paper got   {sum(r['min_chunks'] for r in records) / n:.1f}")
    print(f"questions where every expected paper got 2+ chunks   {balanced}/{n}")
    print(f"average chunks in the final evidence   {sum(r['total_chunks'] for r in records) / n:.1f}")
    for r in records:
        print(f"  {r['id']}  chunks per expected paper: {r['chunks']}")


def load_done(path: Path) -> dict:
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    return {r["id"]: r for r in (json.loads(line) for line in lines if line.strip())}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True, help="name for this run, e.g. baseline")
    args = parser.parse_args()

    out = Path(f"eval/multi_{args.tag}.jsonl")
    done = load_done(out)
    app = build_graph()

    for item in load_questions():
        if item["id"] in done:
            continue
        try:
            result = app.invoke({"question": item["question"]})
        except Exception as e:
            print(f"{item['id']}  ERROR {short_error(e)}")
            if "per day" in str(e):
                print("daily token limit reached, stopping. Run the same command later to resume.")
                break
            continue

        record = measure(item, result)
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        done[item["id"]] = record
        print(f"{item['id']}  done")
        time.sleep(3)

    summarize(list(done.values()), args.tag)


if __name__ == "__main__":
    main()
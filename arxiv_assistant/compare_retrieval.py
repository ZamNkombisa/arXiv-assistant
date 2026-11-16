import json
from pathlib import Path

BEFORE = Path("eval/retrieval_results_before.json")
AFTER = Path("eval/retrieval_results.json")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def metrics(ranks: list) -> tuple:
    n = len(ranks)

    def hit(k: int) -> int:
        return sum(1 for r in ranks if r is not None and r <= k)

    mrr = sum(1 / r for r in ranks if r is not None) / n
    return hit(1), hit(5), hit(10), mrr, n


def main() -> None:
    before, after = load(BEFORE), load(AFTER)
    first = next(iter(after))
    ids = sorted(set(before[first]) & set(after[first]))
    print(f"comparing on the {len(ids)} questions that appear in both runs\n")
    print(f"{'method':<16}{'run':<8}{'rank 1':>8}{'top 5':>8}{'top 10':>8}{'MRR':>8}")

    for method in after:
        for label, data in (("before", before), ("after", after)):
            h1, h5, h10, mrr, n = metrics([data[method][i] for i in ids])
            print(f"{method:<16}{label:<8}{h1:>5}/{n}{h5:>5}/{n}{h10:>5}/{n}{mrr:>8.3f}")

    method = "hybrid+rerank"
    print(f"\nquestions whose rank changed for {method} (before -> after, None means not in the top 10):")
    for i in ids:
        b, a = before[method][i], after[method][i]
        if b != a:
            print(f"   {i}: {b} -> {a}")


if __name__ == "__main__":
    main()
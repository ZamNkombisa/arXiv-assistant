import argparse
import json
import re
import shutil
from pathlib import Path

from .db import connect

GOLD = Path("eval/gold.jsonl")
BACKUP = Path("eval/gold_before_cleanup.jsonl")
OK = 0.6     # most of the old passage is inside the new chunk
CHECK = 0.3  # partly there, probably split across two chunks


def shingles(text: str, n: int = 3) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def containment(old: set, new: set) -> float:
    return len(old & new) / len(old) if old else 0.0


def status_of(score: float) -> str:
    return "ok" if score >= OK else "check" if score >= CHECK else "lost"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="update eval/gold.jsonl (dry run otherwise)")
    parser.add_argument("--drop", default="", help="comma separated question ids to remove, e.g. q004,q011")
    args = parser.parse_args()

    records = [json.loads(l) for l in GOLD.read_text(encoding="utf-8").splitlines() if l.strip()]
    drop = {d.strip() for d in args.drop.split(",") if d.strip()}

    results = []
    with connect() as conn:
        for rec in records:
            if rec["id"] in drop:
                continue
            old_text = rec.get("old_source_text", rec["source_text"])
            chunks = conn.execute(
                "SELECT chunk_index, section, page, text FROM chunks "
                "WHERE arxiv_id = %s AND section <> 'Abstract' ORDER BY chunk_index",
                (rec["arxiv_id"],),
            ).fetchall()
            old = shingles(old_text)
            scored = sorted(((containment(old, shingles(c["text"])), c) for c in chunks), key=lambda x: -x[0])
            best_score, best = scored[0]
            second_score, second = scored[1] if len(scored) > 1 else (0.0, None)
            results.append((rec, old_text, best_score, best, second_score, second))

    counts = {"ok": 0, "check": 0, "lost": 0}
    print(f"{'id':<6}{'old':>5} -> {'new':<5}{'score':>6}  status   section")
    for rec, old_text, score, best, score2, second in results:
        status = status_of(score)
        counts[status] += 1
        old_index = rec.get("old_chunk_index", rec["chunk_index"])
        extra = ""
        if status != "ok" and second is not None:
            extra = f"   (next best: chunk {second['chunk_index']}, {score2:.2f})"
        print(f"{rec['id']:<6}{old_index:>5} -> {best['chunk_index']:<5}{score:>6.2f}  {status:<7}  "
              f"{best['section'][:40]}{extra}")

    print(f"\nok {counts['ok']}, check {counts['check']}, lost {counts['lost']}")

    for rec, old_text, score, best, score2, second in results:
        if status_of(score) == "ok":
            continue
        print(f"\n--- {rec['id']} needs a look (best score {score:.2f}) ---")
        print(f"QUESTION: {rec['question']}")
        print(f"OLD PASSAGE: {old_text[:260]}")
        print(f"BEST NEW CHUNK ({best['chunk_index']}): {best['text'][:260]}")
        if second is not None:
            print(f"NEXT CHUNK ({second['chunk_index']}): {second['text'][:260]}")

    if not args.write:
        print("\ndry run, nothing written. Add --write once every question is ok or dropped.")
        return

    if counts["check"] or counts["lost"]:
        print("\nnot writing: some questions are not ok. Fix them or pass --drop with their ids.")
        return

    if not BACKUP.exists():
        shutil.copy(GOLD, BACKUP)
    with open(GOLD, "w", encoding="utf-8") as f:
        for rec, old_text, score, best, _, _ in results:
            rec.setdefault("old_chunk_index", rec["chunk_index"])
            rec.setdefault("old_source_text", old_text)
            rec.update(chunk_index=best["chunk_index"], section=best["section"], page=best["page"],
                       source_text=best["text"], remap_containment=round(score, 2))
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"\nwrote {len(results)} questions to {GOLD}; the old file is saved as {BACKUP}")


if __name__ == "__main__":
    main()
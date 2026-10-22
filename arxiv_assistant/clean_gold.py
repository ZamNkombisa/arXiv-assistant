import json
from pathlib import Path

DROP = {
    "q001", "q003", "q005", "q006", "q007", "q009", "q012", "q013", "q015", "q016",
    "q018", "q020", "q023", "q025", "q029", "q031", "q038", "q039", "q045",
}

kept = []
for line in Path("eval/gold_draft.jsonl").read_text(encoding="utf-8").splitlines():
    record = json.loads(line)
    if record["id"] not in DROP:
        kept.append(record)

with open("eval/gold.jsonl", "w", encoding="utf-8") as f:
    for record in kept:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

print(f"kept {len(kept)} of 50 questions")
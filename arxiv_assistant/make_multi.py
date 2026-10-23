import json
from pathlib import Path

QUESTIONS = [
    ("m1", "How do the Hy-Memory and TEM papers each approach memory for LLM agents, and how do they differ?",
     ["2610.22196", "2610.21900"]),
    ("m2", "Which papers in the collection evaluate agents on realistic engineering or delivery tasks, and what do they measure?",
     ["2610.22350", "2610.22039", "2610.22344"]),
    ("m3", "How do the Librarian Agents paper and the long-context reasoning paper each address difficulty with long inputs?",
     ["2610.22273", "2610.22067"]),
    ("m4", "What do FEB-30 and TEM suggest about how agent memory should be evaluated?",
     ["2610.22209", "2610.21900"]),
    ("m5", "How do AutoSFT and HTN-Orchestrate each use multiple agents or subagents?",
     ["2610.22194", "2610.22195"]),
]

Path("eval").mkdir(exist_ok=True)
with open("eval/multi.jsonl", "w", encoding="utf-8") as f:
    for qid, question, papers in QUESTIONS:
        f.write(json.dumps({"id": qid, "question": question, "expected_papers": papers}) + "\n")
print(f"wrote {len(QUESTIONS)} multi-part questions to eval/multi.jsonl")
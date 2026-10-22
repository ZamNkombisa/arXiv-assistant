import json
import time
from pathlib import Path

from pydantic import BaseModel

from .config import settings
from .db import connect
from .llm import get_llm, short_error

OUT = Path("eval/gold_draft.jsonl")

CHUNK_SQL = """
SELECT DISTINCT ON (c.arxiv_id)
       c.arxiv_id, c.chunk_index, c.section, c.page, c.text, p.title
FROM chunks c JOIN papers p USING (arxiv_id)
WHERE c.section <> 'Abstract' AND c.n_words >= 100
ORDER BY c.arxiv_id, random()
"""

PROMPT = """You are writing a test question for a search assistant over research papers.
Below is a passage from one paper. Write ONE question that this passage answers.

Rules:
- The question must be answerable from the passage alone.
- It must be self-contained: a reader who has not seen the paper should understand what it asks.
  Identify the work by its topic or named method, never by saying "this paper" or "the passage".
- Do not use the paper's title and do not copy phrases from the passage. Reword it the way a
  researcher searching for the answer would.
- Ask about a specific fact, method, result, definition or reason. Not "what is the main idea".
- One sentence.

Paper title (for your context only, do not repeat it): {title}
Section: {section}

Passage:
{text}"""


class GeneratedQuestion(BaseModel):
    question: str


def generate(row: dict) -> str | None:
    llm = get_llm(settings.judge_model).with_structured_output(GeneratedQuestion, method="json_schema")
    prompt = PROMPT.format(title=row["title"], section=row["section"], text=row["text"])

    for attempt in (1, 2):
        try:
            return llm.invoke(prompt).question.strip()
        except Exception as e:
            print(f"  generation failed (attempt {attempt}): {short_error(e)}")
    return None


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    with connect() as conn:
        rows = conn.execute(CHUNK_SQL).fetchall()

    written = 0
    with open(OUT, "w", encoding="utf-8") as f:
        for row in rows:
            question = generate(row)
            if not question:
                print(f"skipped {row['arxiv_id']}")
                continue

            record = {
                "id": f"q{written + 1:03d}",
                "question": question,
                "arxiv_id": row["arxiv_id"],
                "chunk_index": row["chunk_index"],
                "section": row["section"],
                "page": row["page"],
                "title": row["title"],
                "source_text": row["text"],
            }
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            written += 1
            print(f"{record['id']}  {question}")
            time.sleep(1)

    print(f"\nwrote {written} questions to {OUT}")


if __name__ == "__main__":
    main()
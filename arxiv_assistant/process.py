import argparse

from .chunk import Chunk, chunk_sections
from .config import settings
from .db import connect
from .download import pdf_path
from .embed import embed_passages
from .parse import extract_pages, split_sections

INSERT_CHUNK = """
INSERT INTO chunks (arxiv_id, version, chunk_index, section, page, text, n_words, embedding)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""


def build_chunks(paper: dict) -> list[Chunk]:
    sections = split_sections(extract_pages(str(pdf_path(paper))))
    body = chunk_sections(sections, settings.chunk_words, settings.chunk_overlap_words)
    if not body:
        raise ValueError("no usable text found in the PDF")

    abstract = Chunk(
        index=0,
        section="Abstract",
        page=1,
        text=paper["abstract"],
        n_words=len(paper["abstract"].split()),
    )
    chunks = [abstract, *body]
    for i, chunk in enumerate(chunks):
        chunk.index = i
    return chunks


def store_chunks(conn, paper: dict, chunks: list[Chunk], vectors) -> None:
    conn.execute("DELETE FROM chunks WHERE arxiv_id = %s", (paper["arxiv_id"],))
    rows = [
        (paper["arxiv_id"], paper["version"], c.index, c.section, c.page, c.text, c.n_words, v)
        for c, v in zip(chunks, vectors)
    ]
    with conn.cursor() as cur:
        cur.executemany(INSERT_CHUNK, rows)


def run(limit: int) -> None:
    with connect() as conn:
        papers = conn.execute(
            "SELECT * FROM papers WHERE state = 'downloaded' "
            "ORDER BY published DESC LIMIT %s",
            (limit,),
        ).fetchall()

        for paper in papers:
            try:
                chunks = build_chunks(paper)
                vectors = embed_passages(
                    [f"{paper['title']}. {c.section}. {c.text}" for c in chunks]
                )
                store_chunks(conn, paper, chunks, vectors)
                conn.execute(
                    "UPDATE papers SET state = 'embedded', attempts = 0, "
                    "last_error = NULL, updated_at = now() WHERE arxiv_id = %s",
                    (paper["arxiv_id"],),
                )
                print(f"ok      {paper['arxiv_id']}  {len(chunks)} chunks")
            except Exception as e:
                conn.rollback()
                attempts = paper["attempts"] + 1
                if attempts >= settings.max_attempts:
                    conn.execute(
                        "UPDATE papers SET state = 'failed', failed_stage = 'downloaded', "
                        "attempts = %s, last_error = %s, updated_at = now() "
                        "WHERE arxiv_id = %s",
                        (attempts, str(e)[:500], paper["arxiv_id"]),
                    )
                else:
                    conn.execute(
                        "UPDATE papers SET attempts = %s, last_error = %s, "
                        "updated_at = now() WHERE arxiv_id = %s",
                        (attempts, str(e)[:500], paper["arxiv_id"]),
                    )
                print(f"FAILED  {paper['arxiv_id']} (attempt {attempts}): {e}")

            conn.commit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    run(args.limit)
import argparse
import time

import httpx

from .config import settings
from .db import connect


def pdf_path(paper: dict):
    name = f"{paper['arxiv_id'].replace('/', '_')}v{paper['version']}.pdf"
    return settings.data_dir / "pdfs" / name


def download_pdf(paper: dict) -> None:
    dest = pdf_path(paper)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")

    with httpx.stream("GET", paper["pdf_url"], follow_redirects=True, timeout=60) as response:
        response.raise_for_status()
        with open(tmp, "wb") as f:
            for block in response.iter_bytes():
                f.write(block)

    with open(tmp, "rb") as f:
        if f.read(5) != b"%PDF-":
            tmp.unlink()
            raise ValueError("response was not a PDF")

    tmp.replace(dest)


def run(limit: int) -> None:
    with connect() as conn:
        papers = conn.execute(
            "SELECT * FROM papers WHERE state = 'discovered' "
            "ORDER BY published DESC LIMIT %s",
            (limit,),
        ).fetchall()

        for paper in papers:
            try:
                download_pdf(paper)
                conn.execute(
                    "UPDATE papers SET state = 'downloaded', attempts = 0, "
                    "last_error = NULL, updated_at = now() WHERE arxiv_id = %s",
                    (paper["arxiv_id"],),
                )
                print(f"ok      {paper['arxiv_id']}")
            except Exception as e:
                attempts = paper["attempts"] + 1
                if attempts >= settings.max_attempts:
                    conn.execute(
                        "UPDATE papers SET state = 'failed', failed_stage = 'discovered', "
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
            time.sleep(settings.request_delay_s)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    run(args.limit)
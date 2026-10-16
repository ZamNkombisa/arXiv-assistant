import argparse

from .arxiv_client import search_recent
from .db import connect

UPSERT_PAPER = """
INSERT INTO papers (arxiv_id, version, title, authors, abstract, categories,
                    published, updated, pdf_url)
VALUES (%(arxiv_id)s, %(version)s, %(title)s, %(authors)s, %(abstract)s,
        %(categories)s, %(published)s, %(updated)s, %(pdf_url)s)
ON CONFLICT (arxiv_id) DO UPDATE SET
  version      = EXCLUDED.version,
  title        = EXCLUDED.title,
  authors      = EXCLUDED.authors,
  abstract     = EXCLUDED.abstract,
  categories   = EXCLUDED.categories,
  updated      = EXCLUDED.updated,
  pdf_url      = EXCLUDED.pdf_url,
  state        = 'discovered',
  failed_stage = NULL,
  attempts     = 0,
  last_error   = NULL,
  updated_at   = now()
WHERE papers.version < EXCLUDED.version
"""


def discover(limit: int) -> tuple[int, int]:
    """Fetch recent papers and store them. Returns (papers seen, new or updated)."""
    seen = 0
    changed = 0
    with connect() as conn:
        for paper in search_recent(limit):
            cur = conn.execute(UPSERT_PAPER, paper)
            changed += cur.rowcount
            seen += 1
            if seen % 100 == 0:
                conn.commit()
    return seen, changed


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()

    seen, changed = discover(args.limit)
    print(f"seen {seen}, new or updated {changed}")
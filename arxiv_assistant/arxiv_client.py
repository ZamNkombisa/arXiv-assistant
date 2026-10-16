import re
from collections.abc import Iterator

import arxiv

from .config import settings

VERSION_RE = re.compile(r"^(?P<id>.+?)v(?P<version>\d+)$")


def search_recent(limit: int) -> Iterator[dict]:
    """Yield the most recently submitted papers in the configured categories."""
    query = " OR ".join(f"cat:{c}" for c in settings.categories)

    client = arxiv.Client(page_size=100, delay_seconds=settings.request_delay_s, num_retries=3)
    search = arxiv.Search(
        query=query,
        max_results=limit,
        sort_by=arxiv.SortCriterion.SubmittedDate,
        sort_order=arxiv.SortOrder.Descending,
    )

    for result in client.results(search):
        match = VERSION_RE.match(result.get_short_id())
        if not match:
            continue
        yield {
            "arxiv_id": match["id"],
            "version": int(match["version"]),
            "title": " ".join(result.title.split()),
            "authors": [a.name for a in result.authors],
            "abstract": " ".join(result.summary.split()),
            "categories": list(result.categories),
            "published": result.published,
            "updated": result.updated,
            "pdf_url": result.pdf_url,
        }


if __name__ == "__main__":
    for paper in search_recent(limit=5):
        print(paper["arxiv_id"], f"v{paper['version']}", "|", paper["title"])
        print("   ", ", ".join(paper["categories"]), "|", paper["published"].date())
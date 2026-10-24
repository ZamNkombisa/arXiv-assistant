from .db import connect
from .download import pdf_path
from .parse import extract_pages, split_sections

STANDARD = {
    "introduction", "conclusion", "conclusions", "related work", "experiments",
    "results", "method", "methods", "discussion", "limitations", "background",
}


def main() -> None:
    with connect() as conn:
        papers = conn.execute(
            "SELECT arxiv_id, version FROM papers WHERE state = 'embedded' ORDER BY arxiv_id"
        ).fetchall()
        rows = conn.execute(
            "SELECT DISTINCT arxiv_id, section FROM chunks WHERE section <> 'Abstract'"
        ).fetchall()

    before: dict[str, set[str]] = {}
    for r in rows:
        before.setdefault(r["arxiv_id"], set()).add(r["section"])

    n_before = n_after = stamps_left = 0
    removed, added, lost_standard = [], [], []

    for p in papers:
        path = pdf_path(p)
        if not path.exists():
            print(f"missing PDF for {p['arxiv_id']}")
            continue
        titles = {s.title for s in split_sections(extract_pages(str(path)))}
        old = before.get(p["arxiv_id"], set())

        n_before += len(old)
        n_after += len(titles)
        removed += [(p["arxiv_id"], t) for t in sorted(old - titles)]
        added += [(p["arxiv_id"], t) for t in sorted(titles - old)]
        lost = sorted(t for t in old - titles if t.lower() in STANDARD)
        if lost:
            lost_standard.append((p["arxiv_id"], lost))
        stamps_left += sum(1 for t in titles if "arxiv:" in t.lower() or "[cs." in t.lower())

    print(f"section titles: {n_before} before, {n_after} after, {stamps_left} still contain a stamp")
    print(f"removed {len(removed)}, added {len(added)}")

    print("\nA. standard headings that disappeared (should be none):")
    for arxiv_id, titles in lost_standard:
        print(f"   {arxiv_id}  {titles}")
    if not lost_standard:
        print("   none")

    print("\nB. a sample of removed titles (check that none is a real heading):")
    step = max(1, len(removed) // 40)
    for arxiv_id, title in removed[::step][:40]:
        print(f"   {arxiv_id} | {title[:90]}")

    print("\nC. a sample of added titles (these should be the cleaned versions):")
    for arxiv_id, title in added[: min(15, len(added))]:
        print(f"   {arxiv_id} | {title[:90]}")


if __name__ == "__main__":
    main()
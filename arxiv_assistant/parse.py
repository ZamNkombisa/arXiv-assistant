import re
import sys
from dataclasses import dataclass, field

import pymupdf

KNOWN_HEADINGS = {
    "abstract", "introduction", "related work", "background", "preliminaries",
    "method", "methods", "methodology", "approach", "model", "experiments",
    "experimental setup", "results", "discussion", "analysis", "conclusion",
    "conclusions", "limitations", "references", "bibliography",
}
STOP_HEADINGS = {"references", "bibliography"}
NUMBERED_HEADING = re.compile(r"^\d+(?:\.\d+)*\.?\s+[A-Z]")


@dataclass
class Section:
    title: str
    page: int
    lines: list[tuple[int, str]] = field(default_factory=list)  # (page, text)


def extract_pages(pdf_path: str) -> list[str]:
    """Return the text of each page, in reading order."""
    with pymupdf.open(pdf_path) as doc:
        return [page.get_text("text", sort=True) for page in doc]


def clean_lines(page_text: str) -> list[str]:
    """Tidy one page: fix spacing, drop junk lines, and rejoin hyphenated words."""
    lines: list[str] = []
    for raw in page_text.splitlines():
        line = " ".join(raw.split())
        if not line or line.isdigit():
            continue
        if lines and lines[-1].endswith("-") and line[0].islower():
            lines[-1] = lines[-1][:-1] + line
        else:
            lines.append(line)
    return lines


def is_heading(line: str) -> bool:
    if len(line) > 100:
        return False
    if line.lower().rstrip(":") in KNOWN_HEADINGS:
        return True
    if not NUMBERED_HEADING.match(line):
        return False
    return not line.endswith(".") and len(line.split()) <= 12


def split_sections(pages: list[str]) -> list[Section]:
    sections: list[Section] = []
    front: list[tuple[int, str]] = []
    current: Section | None = None

    for page_no, text in enumerate(pages, start=1):
        for line in clean_lines(text):
            if is_heading(line):
                title = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", line).rstrip(":")
                if title.lower() in STOP_HEADINGS:
                    return _finish(sections, front)
                current = Section(title=title, page=page_no)
                sections.append(current)
            elif current is not None:
                current.lines.append((page_no, line))
            else:
                front.append((page_no, line))

    return _finish(sections, front)


def _finish(sections: list[Section], front: list[tuple[int, str]]) -> list[Section]:
    sections = [s for s in sections if s.title.lower() != "abstract" and s.lines]
    if not sections and front:
        return [Section(title="Body", page=1, lines=front)]
    return sections


if __name__ == "__main__":
    pages = extract_pages(sys.argv[1])
    sections = split_sections(pages)

    print(f"{len(pages)} pages, {len(sections)} sections")
    for s in sections:
        words = sum(len(text.split()) for _, text in s.lines)
        print(f"  page {s.page:>2} | {words:>5} words | {s.title}")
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
NUMBERED_HEADING = re.compile(r"^\d+(?:\.\d+)*\.?\s+[A-Z][^\n]{1,90}$")
NUMBER_PREFIX = re.compile(r"^\d+(?:\.\d+)*\.?\s+")

# arXiv prints a stamp like "arXiv:2610.22300v1 [cs.LG] 15 Oct 2026" down the side of page one.
STAMP_RE = re.compile(
    r"arXiv:\s?\d{4}\.\d{4,5}v\d+(?:\s*\[[A-Za-z.\-]+\])?(?:\s+\d{1,2}\s+[A-Z][a-z]{2}\s+\d{4})?"
)
CATEGORY_TAG_RE = re.compile(r"\[(?:cs|stat|math|eess|q-bio|q-fin|physics|econ)\.[A-Za-z\-]+\]")

# Words that show up in sentences but almost never in a heading.
SENTENCE_WORDS = {
    "is", "are", "was", "were", "we", "our", "that", "which", "these", "those",
    "this", "can", "will", "has", "have", "been", "be", "not",
}
# A heading never ends on one of these, a wrapped sentence often does.
TRAILING_WORDS = {
    "and", "or", "of", "the", "to", "with", "that", "for", "in", "a", "an", "is",
    "are", "as", "by", "on", "at", "from", "which", "when", "where", "but",
}

SINGLE_WORD_HEADINGS = KNOWN_HEADINGS | {
    "evaluation", "overview", "appendix", "acknowledgments", "acknowledgements",
    "datasets", "baselines", "training", "implementation", "motivation", "setup",
    "ethics", "benchmarks", "contributions",
}
NUMERIC_TOKEN = re.compile(r"^[+\-−]?\d[\d,]*(?:\.\d+)?%?$")
ABBREVIATIONS = re.compile(r"\b(?:vs|e\.g|i\.e|etc)\.", re.IGNORECASE)


@dataclass
class Section:
    title: str
    page: int
    lines: list[tuple[int, str]] = field(default_factory=list)  # (page, text)


def extract_pages(pdf_path: str) -> list[str]:
    """Return the text of each page, in reading order."""
    with pymupdf.open(pdf_path) as doc:
        return [page.get_text("text", sort=True) for page in doc]


def strip_stamps(line: str) -> str:
    return CATEGORY_TAG_RE.sub("", STAMP_RE.sub("", line))


def clean_lines(page_text: str) -> list[str]:
    """Tidy one page: remove margin stamps, fix spacing, drop junk lines, rejoin hyphenated words."""
    lines: list[str] = []
    for raw in page_text.splitlines():
        line = " ".join(strip_stamps(raw).split())
        if not line or line.isdigit():
            continue
        if lines and lines[-1].endswith("-") and line[0].islower():
            lines[-1] = lines[-1][:-1] + line
        else:
            lines.append(line)
    return lines


def heading_text_ok(title: str) -> bool:
    """Real headings are short noun phrases. Wrapped body lines, table rows and labels are not."""
    words = title.split()
    if not 1 <= len(words) <= 10:
        return False
    if len(words) == 1 and words[0].lower().strip(".:") not in SINGLE_WORD_HEADINGS:
        return False
    last = words[-1].lower().strip(".,;:()")
    if title.endswith((",", ";", "-")) or last in TRAILING_WORDS:
        return False
    if sum(1 for w in words if NUMERIC_TOKEN.match(w)) >= 2:
        return False
    if re.search(r"[|=@]|(?<![A-Za-z])[+\-−]\d+\.\d+|\d{4,}", title):
        return False
    if re.search(r"\.\s+[A-Z]", ABBREVIATIONS.sub("", title)):
        return False
    if any(w.lower() in SENTENCE_WORDS for w in words):
        return False
    return True


def is_heading(line: str) -> bool:
    if len(line) > 100:
        return False
    if line.lower().rstrip(":") in KNOWN_HEADINGS:
        return True
    if not NUMBERED_HEADING.match(line):
        return False
    return not line.endswith(".") and heading_text_ok(NUMBER_PREFIX.sub("", line))


def split_sections(pages: list[str]) -> list[Section]:
    sections: list[Section] = []
    front: list[tuple[int, str]] = []
    current: Section | None = None

    for page_no, text in enumerate(pages, start=1):
        for line in clean_lines(text):
            if is_heading(line):
                title = NUMBER_PREFIX.sub("", line).rstrip(":")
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
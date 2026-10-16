from dataclasses import dataclass

from .config import settings
from .parse import Section


@dataclass
class Chunk:
    index: int
    section: str
    page: int
    text: str
    n_words: int


def chunk_sections(
    sections: list[Section],
    target_words: int,
    overlap_words: int,
    min_words: int = 30,
) -> list[Chunk]:
    """Slide a fixed-size window over each section. Chunks never cross sections."""
    if overlap_words >= target_words:
        raise ValueError("overlap_words must be smaller than target_words")

    step = target_words - overlap_words
    chunks: list[Chunk] = []

    for section in sections:
        words: list[str] = []
        pages: list[int] = []
        for page, line in section.lines:
            for word in line.split():
                words.append(word)
                pages.append(page)

        if len(words) < 10:
            continue

        start = 0
        while start < len(words):
            end = min(start + target_words, len(words))
            if len(words) - end < min_words:
                end = len(words)

            chunks.append(
                Chunk(
                    index=0,
                    section=section.title,
                    page=pages[start],
                    text=" ".join(words[start:end]),
                    n_words=end - start,
                )
            )

            if end == len(words):
                break
            start += step

    for i, chunk in enumerate(chunks):
        chunk.index = i
    return chunks


if __name__ == "__main__":
    import sys

    from .parse import extract_pages, split_sections

    sections = split_sections(extract_pages(sys.argv[1]))
    chunks = chunk_sections(sections, settings.chunk_words, settings.chunk_overlap_words)

    sizes = [c.n_words for c in chunks]
    print(f"{len(chunks)} chunks | words per chunk: "
          f"min {min(sizes)}, avg {sum(sizes) // len(sizes)}, max {max(sizes)}")

    a, b = chunks[0], chunks[1]
    print(f"\nchunk 0 ({a.section}, page {a.page}) ends with:")
    print("  ..." + " ".join(a.text.split()[-40:]))
    print(f"\nchunk 1 ({b.section}, page {b.page}) starts with:")
    print("  " + " ".join(b.text.split()[:40]) + "...")
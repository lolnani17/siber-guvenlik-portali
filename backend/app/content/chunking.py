import re
from dataclasses import dataclass

from app.content.parsing import PageText

# Word counts approximate tokens (~1.3 tokens/word) so chunking needs no tokenizer.
DEFAULT_TARGET_WORDS = 450
DEFAULT_OVERLAP_WORDS = 60
_PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")


@dataclass(frozen=True)
class ChunkDraft:
    ordinal: int
    content: str
    page_start: int
    page_end: int


@dataclass(frozen=True)
class _Paragraph:
    page: int
    words: list[str]


def _paragraphs(pages: list[PageText], max_words: int) -> list[_Paragraph]:
    paragraphs: list[_Paragraph] = []
    for page in pages:
        for block in _PARAGRAPH_SPLIT.split(page.text):
            words = block.split()
            # Very long blocks (no blank lines) are split so one chunk never explodes.
            for start in range(0, len(words), max_words):
                if words[start : start + max_words]:
                    paragraphs.append(_Paragraph(page.page, words[start : start + max_words]))
    return paragraphs


def chunk_pages(
    pages: list[PageText],
    *,
    target_words: int = DEFAULT_TARGET_WORDS,
    overlap_words: int = DEFAULT_OVERLAP_WORDS,
) -> list[ChunkDraft]:
    """Greedy paragraph packing with word overlap; every chunk keeps its page range."""
    if overlap_words >= target_words:
        raise ValueError("overlap_words must be smaller than target_words")

    chunks: list[ChunkDraft] = []
    buffer: list[tuple[int, str]] = []  # (page, word)
    carried = 0  # leading overlap words repeated from the previous chunk

    def flush() -> None:
        if not buffer:
            return
        chunks.append(
            ChunkDraft(
                ordinal=len(chunks),
                content=" ".join(word for _, word in buffer),
                # Cite where this chunk's new text begins, not where the overlap came from.
                page_start=buffer[min(carried, len(buffer) - 1)][0],
                page_end=buffer[-1][0],
            )
        )

    for paragraph in _paragraphs(pages, target_words):
        new_words = len(buffer) - carried
        crosses_page = bool(buffer) and paragraph.page != buffer[-1][0]
        # Prefer page boundaries once the chunk is reasonably full: keeps citations exact.
        if buffer and (
            len(buffer) + len(paragraph.words) > target_words
            or (crosses_page and new_words >= target_words // 2)
        ):
            flush()
            buffer = buffer[-overlap_words:] if overlap_words else []
            carried = len(buffer)
        buffer.extend((paragraph.page, word) for word in paragraph.words)
    flush()
    return chunks

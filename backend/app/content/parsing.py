import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pymupdf

# Zero-width and bidi control characters can hide prompt-injection text (architecture §9.4).
_INVISIBLE = re.compile("[​-‏‪-‮⁠-⁤﻿­]")
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")
_SPACES = re.compile(r"[ \t ]+")
_BLANK_LINES = re.compile(r"\n{3,}")
# Table-of-contents rows ("3.3 Chief Information Officer ....... 14") match every query weakly.
_DOT_LEADER = re.compile(r"(\.\s?){5,}\s*\w*\s*$")
_DIGITS = re.compile(r"\d+")
# A line on at least this share of pages is a running header/footer, not content.
_BOILERPLATE_SHARE = 0.5
_BOILERPLATE_MIN_PAGES = 5


@dataclass(frozen=True)
class PageText:
    page: int  # 1-based, as printed by PDF viewers
    text: str


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _INVISIBLE.sub("", text)
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    text = _SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.splitlines())
    return _BLANK_LINES.sub("\n\n", text).strip()


def _line_key(line: str) -> str:
    return _DIGITS.sub("#", line.strip().lower())


def strip_boilerplate(raw_pages: list[str]) -> list[str]:
    """Drop running headers/footers (page numbers ignored) and table-of-contents rows."""
    page_lines = [clean_text(text).splitlines() for text in raw_pages]
    counts: dict[str, int] = {}
    for lines in page_lines:
        for key in {_line_key(line) for line in lines if line.strip()}:
            counts[key] = counts.get(key, 0) + 1
    repeated = set()
    if len(page_lines) >= _BOILERPLATE_MIN_PAGES:
        limit = len(page_lines) * _BOILERPLATE_SHARE
        repeated = {key for key, count in counts.items() if count >= limit}
    return [
        clean_text(
            "\n".join(
                line
                for line in lines
                if _line_key(line) not in repeated and not _DOT_LEADER.search(line)
            )
        )
        for lines in page_lines
    ]


def extract_pdf_pages(path: Path) -> list[PageText]:
    with pymupdf.open(path) as document:
        raw_pages = [page.get_text("text", sort=True) for page in document]
    return [
        PageText(page=index + 1, text=text)
        for index, text in enumerate(strip_boilerplate(raw_pages))
        if text
    ]

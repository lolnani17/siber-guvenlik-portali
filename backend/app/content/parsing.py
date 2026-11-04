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


def extract_pdf_pages(path: Path) -> list[PageText]:
    pages: list[PageText] = []
    with pymupdf.open(path) as document:
        for index, page in enumerate(document):
            text = clean_text(page.get_text("text", sort=True))
            if text:
                pages.append(PageText(page=index + 1, text=text))
    return pages

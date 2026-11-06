from pathlib import Path

import pymupdf
import pytest

from app.content.chunking import chunk_pages
from app.content.parsing import PageText, clean_text, extract_pdf_pages


def test_clean_text_removes_invisible_characters_and_joins_hyphenated_words():
    assert clean_text("fire-\nwall gizli​metin  \t boşluk") == "firewall gizlimetin boşluk"


def test_chunks_keep_page_ranges_and_overlap():
    pages = [PageText(page=1, text="a " * 300), PageText(page=2, text="b " * 300)]
    chunks = chunk_pages(pages, target_words=400, overlap_words=50)

    assert [c.ordinal for c in chunks] == list(range(len(chunks)))
    assert chunks[0].page_start == 1
    assert chunks[-1].page_end == 2
    assert all(len(c.content.split()) <= 400 for c in chunks)
    # Overlap: the second chunk starts with the last 50 words of the first.
    assert chunks[1].content.split()[:50] == chunks[0].content.split()[-50:]


def test_page_start_ignores_words_carried_over_from_the_previous_page():
    pages = [PageText(page=1, text="a " * 400), PageText(page=2, text="b " * 300)]
    chunks = chunk_pages(pages, target_words=450, overlap_words=60)

    assert (chunks[1].page_start, chunks[1].page_end) == (2, 2)
    assert chunks[1].content.startswith("a ")  # overlap text is still included


def test_reasonably_full_chunk_breaks_at_page_boundary_but_small_pages_merge():
    full = chunk_pages(
        [PageText(page=1, text="a " * 300), PageText(page=2, text="b " * 20)],
        target_words=450,
        overlap_words=0,
    )
    small = chunk_pages(
        [PageText(page=1, text="a " * 50), PageText(page=2, text="b " * 50)],
        target_words=450,
        overlap_words=0,
    )

    assert [(c.page_start, c.page_end) for c in full] == [(1, 1), (2, 2)]
    assert [(c.page_start, c.page_end) for c in small] == [(1, 2)]


def test_long_paragraph_without_breaks_is_split():
    chunks = chunk_pages([PageText(page=3, text="kelime " * 1000)], target_words=200, overlap_words=0)
    assert len(chunks) == 5
    assert {c.page_start for c in chunks} == {3}


def test_overlap_must_be_smaller_than_target():
    with pytest.raises(ValueError):
        chunk_pages([PageText(page=1, text="x")], target_words=10, overlap_words=10)


def test_extract_pdf_pages_returns_one_based_page_numbers(tmp_path: Path):
    path = tmp_path / "sample.pdf"
    with pymupdf.open() as document:
        for body in ("Birinci sayfa: firewall", "", "Üçüncü sayfa: phishing"):
            page = document.new_page()
            if body:
                page.insert_text((72, 72), body)
        document.save(path)

    pages = extract_pdf_pages(path)

    assert [p.page for p in pages] == [1, 3]  # empty page skipped, numbering preserved
    assert "firewall" in pages[0].text


def test_running_headers_and_toc_rows_are_removed():
    from app.content.parsing import strip_boilerplate

    topics = ["Firewall", "Phishing", "Kriptografi", "Yedekleme", "Denetim", "Risk"]
    pages = [f"NIST SP 800-12 REV. 1\n{topic} anlatılır\nSayfa {n}" for n, topic in enumerate(topics)]
    pages[0] += "\n3.3 Chief Information Officer ........................ 14"
    cleaned = strip_boilerplate(pages)

    assert cleaned[0] == "Firewall anlatılır"
    assert all("NIST SP" not in text and "Sayfa" not in text for text in cleaned)

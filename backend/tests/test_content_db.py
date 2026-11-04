"""Integration test for ingest + hybrid search on an isolated pgvector test database.

Runs only with COURSE_TEST_DATABASE_URL (a loopback database whose name contains "test",
migrated to head), like the tutor_api and courses tests. It never touches the developer's
portal database: an interrupted run there would leave a course-less "Test Notu" that
seed_demo_course.py would then attach to the demo course.
"""

import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pymupdf
import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.content import service
from app.content.models import Document
from app.core.config import Settings
from tests.rag_fakes import fake_embed

TEST_DATABASE_URL = os.getenv("COURSE_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="Set COURSE_TEST_DATABASE_URL to an isolated test database."
)


def _settings(**overrides) -> Settings:
    parsed = urlsplit(TEST_DATABASE_URL)
    name = unquote(parsed.path.lstrip("/")).lower()
    if "test" not in name or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        pytest.fail("COURSE_TEST_DATABASE_URL must be a loopback database whose name has 'test'.")
    return Settings(_env_file=None, database_url=TEST_DATABASE_URL, **overrides)


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    path = tmp_path / "ders-notu.pdf"
    bodies = [
        "Firewall ag trafigini kurallara gore filtreleyen bir guvenlik bilesenidir.",
        "Phishing saldirisi kullaniciyi sahte e-posta ile kandirarak parola calmayi amaclar.",
        "SQL injection, kullanici girdisinin sorguya dogrudan eklenmesiyle olusan bir zafiyettir.",
    ]
    with pymupdf.open() as document:
        for index, body in enumerate(bodies):
            # ~400 words per page so each page becomes its own chunk, like a real book page.
            filler = " ".join(f"dolgu{index}" for _ in range(400))
            page = document.new_page()
            page.insert_textbox(page.rect + (36, 36, -36, -36), f"{body}\n\n{filler}", fontsize=5)
        document.save(path)
    return path


@pytest.mark.anyio
async def test_ingest_then_search_returns_the_right_page(monkeypatch, pdf):
    monkeypatch.setattr(service.gateway, "embed", fake_embed)
    settings = _settings(embedding_model="test/fake-embed")
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    sha256 = service._sha256(pdf)
    try:
        async with sessions() as session:
            try:
                document = await service.ingest_pdf(
                    session, pdf, title="Test Notu", settings=settings
                )
                again = await service.ingest_pdf(session, pdf, title="Test Notu", settings=settings)
                assert again.id == document.id  # same file is not ingested twice

                results = [
                    result
                    for result in await service.search(
                        session, "phishing saldirisi nedir", top_k=40, settings=settings
                    )
                    if result.document_id == document.id
                ]
                assert results[0].page_start == 2
                assert results[0].similarity > results[-1].similarity

                # Vectors of another embedding model are never compared with this query.
                other_model = _settings(embedding_model="test/another-model")
                assert not [
                    result
                    for result in await service.search(
                        session, "phishing saldirisi nedir", top_k=40, settings=other_model
                    )
                    if result.document_id == document.id
                ]
            finally:
                await session.rollback()
                await session.execute(delete(Document).where(Document.sha256 == sha256))
                await session.commit()
    finally:
        await engine.dispose()

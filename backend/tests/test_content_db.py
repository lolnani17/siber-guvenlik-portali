"""Integration test against the real pgvector database; skipped when it is not running."""

import asyncio
from pathlib import Path

import pymupdf
import pytest
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.content import service
from app.content.models import Document
from app.core.config import Settings, get_settings
from tests.rag_fakes import fake_embed


def _database_ready() -> bool:
    async def probe() -> bool:
        engine = create_async_engine(get_settings().database_url)
        try:
            async with engine.connect() as connection:
                return bool(
                    await connection.scalar(text("SELECT to_regclass('public.chunks') IS NOT NULL"))
                )
        except Exception:
            return False
        finally:
            await engine.dispose()

    return asyncio.run(probe())


pytestmark = pytest.mark.skipif(not _database_ready(), reason="pgvector DB with migrations not available")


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
    settings = Settings()
    engine = create_async_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions() as session:
            sha256 = service._sha256(pdf)
            try:
                document = await service.ingest_pdf(
                    session, pdf, title="Test Notu", settings=settings
                )
                again = await service.ingest_pdf(session, pdf, title="Test Notu", settings=settings)
                assert again.id == document.id  # same file is not ingested twice

                # The dev DB may hold other documents (e.g. real course sources); judge ours only.
                results = [
                    result
                    for result in await service.search(
                        session, "phishing saldirisi nedir", top_k=40, settings=settings
                    )
                    if result.document_id == document.id
                ]
                assert results[0].page_start == 2
                assert results[0].similarity > results[-1].similarity
            finally:
                await session.rollback()
                await session.execute(delete(Document).where(Document.sha256 == sha256))
                await session.commit()
    finally:
        await engine.dispose()

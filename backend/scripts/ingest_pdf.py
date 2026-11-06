"""Index a PDF for the RAG tutor.

Usage (from backend/):
    python scripts/ingest_pdf.py path/to/book.pdf --title "Kitap adı" [--course-id UUID]
"""

import argparse
import asyncio
from pathlib import Path
from uuid import UUID

from app.content.service import ingest_pdf
from app.db.session import SessionFactory, engine


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--title", required=True)
    parser.add_argument("--course-id", type=UUID)
    args = parser.parse_args()

    try:
        async with SessionFactory() as session:
            document = await ingest_pdf(session, args.pdf, title=args.title, course_id=args.course_id)
            print(f"document_id={document.id} pages={document.page_count} title={document.title!r}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

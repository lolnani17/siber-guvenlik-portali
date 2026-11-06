"""Ask the RAG tutor from the terminal (no auth; local development only).

Usage (from backend/):
    python scripts/ask.py "SQL injection nedir?" [--course-id UUID] [--show-sources]
"""

import argparse
import asyncio
from uuid import UUID

from app.content.service import search
from app.db.session import SessionFactory, engine
from app.tutor.service import answer_question


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("question")
    parser.add_argument("--course-id", type=UUID)
    parser.add_argument("--show-sources", action="store_true", help="print retrieved chunks")
    args = parser.parse_args()

    try:
        async with SessionFactory() as session:
            if args.show_sources:
                for chunk in await search(session, args.question, course_id=args.course_id):
                    print(f"- {chunk.title} s.{chunk.page_start} sim={chunk.similarity:.3f}: "
                          f"{chunk.content[:120]}...")
                print()
            result = await answer_question(session, args.question, course_id=args.course_id)
    finally:
        await engine.dispose()

    print(result.answer, "\n")
    for citation in result.citations:
        print(f"[{citation.index}] {citation.title}, s. {citation.page}")
    print(f"\nsource_found={result.source_found} model={result.model} "
          f"tokens={result.tokens_in}/{result.tokens_out} latency_ms={result.latency_ms}")


if __name__ == "__main__":
    asyncio.run(main())

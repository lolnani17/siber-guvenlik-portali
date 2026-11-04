"""Run the RAG eval set and print retrieval / answer metrics (roadmap A-07).

Each line of the JSONL file:
    {"question": "...", "answerable": true, "expected_pages": [12, 13], "expected_title": "..."}
    {"question": "...", "answerable": false}

Usage (from backend/):
    python scripts/run_eval.py evals/rag_eval.jsonl [--out evals/report.json]
"""

import argparse
import asyncio
import json
from pathlib import Path

from app.content.service import search
from app.db.session import SessionFactory, engine
from app.tutor.service import answer_question


def _pages(chunk_or_citation) -> set[int]:
    start = chunk_or_citation.page_start if hasattr(chunk_or_citation, "page_start") else chunk_or_citation.page
    return set(range(start, chunk_or_citation.page_end + 1))


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    items = [json.loads(line) for line in args.dataset.read_text("utf-8").splitlines() if line.strip()]

    rows = []
    try:
        async with SessionFactory() as session:
            for item in items:
                expected = set(item.get("expected_pages", []))
                retrieved = await search(session, item["question"])
                result = await answer_question(session, item["question"])
                cited = set().union(*(_pages(c) for c in result.citations)) if result.citations else set()
                rows.append({
                    "question": item["question"],
                    "answerable": item["answerable"],
                    "retrieval_hit": bool(expected & set().union(*(_pages(c) for c in retrieved)))
                    if expected and retrieved else False,
                    "source_found": result.source_found,
                    "citation_hit": bool(expected & cited),
                    "answer": result.answer,
                    "tokens_in": result.tokens_in,
                    "tokens_out": result.tokens_out,
                })
    finally:
        await engine.dispose()

    answerable = [r for r in rows if r["answerable"]]
    unanswerable = [r for r in rows if not r["answerable"]]

    def rate(values: list[bool]) -> str:
        return f"{sum(values)}/{len(values)} ({100 * sum(values) / len(values):.0f}%)" if values else "-"

    print(f"retrieval hit@k         : {rate([r['retrieval_hit'] for r in answerable])}")
    print(f"answered with citation  : {rate([r['source_found'] for r in answerable])}")
    print(f"citation on right page  : {rate([r['citation_hit'] for r in answerable])}")
    print(f"correct 'bulamadım'     : {rate([not r['source_found'] for r in unanswerable])}")
    print(f"total tokens (in/out)   : {sum(r['tokens_in'] or 0 for r in rows)}/"
          f"{sum(r['tokens_out'] or 0 for r in rows)}")
    if args.out:
        args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), "utf-8")


if __name__ == "__main__":
    asyncio.run(main())

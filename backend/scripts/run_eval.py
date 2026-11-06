"""Run the RAG eval set and print retrieval / answer metrics (roadmap A-07).

Each line of the JSONL file:
    {"question": "...", "answerable": true, "expected_pages": [12, 13], "expected_title": "..."}
    {"question": "...", "answerable": false}

Usage (from backend/):
    python scripts/run_eval.py evals/rag_eval.jsonl [--course-id UUID] [--out evals/report.json]
    python scripts/run_eval.py evals/rag_eval.jsonl --retrieval-only   # no LLM; calibrates
                                                                        # RAG_MIN_SIMILARITY
"""

import argparse
import asyncio
import json
from pathlib import Path
from uuid import UUID

from app.content.service import search
from app.db.session import SessionFactory, engine
from app.llm.gateway import LLMError
from app.tutor.service import answer_question


def _pages(chunk_or_citation) -> set[int]:
    start = chunk_or_citation.page_start if hasattr(chunk_or_citation, "page_start") else chunk_or_citation.page
    return set(range(start, chunk_or_citation.page_end + 1))


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--course-id", type=UUID,
        help="course whose documents to search; without it, only course-less documents",
    )
    parser.add_argument(
        "--pause", type=float, default=0.0,
        help="seconds to wait between questions (free-tier per-minute limits)",
    )
    parser.add_argument("--retrieval-only", action="store_true")
    args = parser.parse_args()
    items = [json.loads(line) for line in args.dataset.read_text("utf-8").splitlines() if line.strip()]
    if args.retrieval_only:
        await calibrate(items, args.course_id)
        return

    rows = []
    try:
        async with SessionFactory() as session:
            for index, item in enumerate(items):
                if index and args.pause:
                    await asyncio.sleep(args.pause)
                expected = set(item.get("expected_pages", []))
                retrieved = await search(session, item["question"], course_id=args.course_id)
                try:
                    result = await answer_question(
                        session, item["question"], course_id=args.course_id
                    )
                except LLMError:
                    # One failed provider call (quota, outage) must not lose the whole run;
                    # it is reported separately and excluded from the answer metrics.
                    rows.append({"question": item["question"], "answerable": item["answerable"],
                                 "error": "llm_unavailable"})
                    continue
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
                    "latency_ms": result.latency_ms,
                })
    finally:
        await engine.dispose()

    failed = [r for r in rows if r.get("error")]
    rows_ok = [r for r in rows if not r.get("error")]
    answerable = [r for r in rows_ok if r["answerable"]]
    unanswerable = [r for r in rows_ok if not r["answerable"]]

    def rate(values: list[bool]) -> str:
        return f"{sum(values)}/{len(values)} ({100 * sum(values) / len(values):.0f}%)" if values else "-"

    print(f"retrieval hit@k         : {rate([r['retrieval_hit'] for r in answerable])}")
    print(f"answered with citation  : {rate([r['source_found'] for r in answerable])}")
    print(f"citation on right page  : {rate([r['citation_hit'] for r in answerable])}")
    print(f"correct 'bulamadım'     : {rate([not r['source_found'] for r in unanswerable])}")
    print(f"LLM call failed         : {len(failed)}/{len(rows)}")
    print(f"total tokens (in/out)   : {sum(r['tokens_in'] or 0 for r in rows_ok)}/"
          f"{sum(r['tokens_out'] or 0 for r in rows_ok)}")
    latencies = sorted(r["latency_ms"] for r in rows_ok if r["latency_ms"])
    if latencies:
        print(f"LLM latency median/max  : {latencies[len(latencies) // 2]}/{latencies[-1]} ms")
    if args.out:
        args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), "utf-8")


async def calibrate(items: list[dict], course_id: UUID | None) -> None:
    """Print the best vector similarity per question and the threshold that separates best."""
    scored = []
    try:
        async with SessionFactory() as session:
            for item in items:
                retrieved = await search(session, item["question"], course_id=course_id)
                expected = set(item.get("expected_pages", []))
                hit = bool(expected & set().union(*(_pages(c) for c in retrieved))) if retrieved else False
                top = max((c.similarity for c in retrieved), default=0.0)
                scored.append((top, item["answerable"]))
                mark = ("hit " if hit else "MISS") if item["answerable"] else "out "
                print(f"{top:.3f} {mark} {item['question']}")
    finally:
        await engine.dispose()

    def accuracy(threshold: float) -> int:
        return sum((top >= threshold) == answerable for top, answerable in scored)

    candidates = sorted({round(top, 3) for top, _ in scored})
    best = max(candidates, key=accuracy)
    print(f"best RAG_MIN_SIMILARITY ≈ {best} ({accuracy(best)}/{len(scored)} correct gate decisions)")


if __name__ == "__main__":
    asyncio.run(main())

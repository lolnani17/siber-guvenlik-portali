# RAG eval sets

`rag_eval.example.jsonl` shows the format only. The real set (min. 30 questions, roadmap A-07)
is written from the teacher's approved material: each answerable question lists the page(s)
where the answer is, and ~20% of questions must be unanswerable from the material so the
"Ders kaynaklarında bu konuda bilgi bulamadım." behaviour is measured too.

Run from `backend/` after ingesting the material:

    python scripts/run_eval.py evals/rag_eval.jsonl --out evals/report.json

Do not commit copyrighted book text into eval files; questions and page numbers are enough.

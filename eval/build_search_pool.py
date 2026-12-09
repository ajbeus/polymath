"""Collect search results to label blind (see search/plan.md). Refuses to overwrite existing labels.

    backend/.venv/Scripts/python eval/build_search_pool.py
"""

import csv
import hashlib
import json
import os

os.environ.setdefault("POLYMATH_BUILD", "full")

from common import EVAL_DIR, db, read_pool, write_pool  # noqa: E402

import reranker  # noqa: E402
from app import service  # noqa: E402


def main() -> None:
    if any(r["label"].strip() for r in read_pool("search")):
        raise SystemExit("eval/search/pool.csv already has labels; not overwriting it")
    with (EVAL_DIR / "search" / "questions.csv").open(encoding="utf-8") as f:
        questions = list(csv.DictReader(f))
    rows, systems = [], {}
    for q in questions:
        words = [p.id for p in service._ask_words(q["question"], q["lens"]).results]
        with db.connect() as con:
            papers = {r["id"]: r for r in con.execute(
                "SELECT p.* FROM paper_lens pl JOIN papers p ON p.id = pl.paper_id WHERE pl.lens_id = ?", (q["lens"],))}
            match, _ = service._fts_query(q["question"])
            hits = [r[0] for r in con.execute(
                "SELECT id FROM papers_fts WHERE papers_fts MATCH ? ORDER BY bm25(papers_fts, 0, 4.0, 1.0) LIMIT 200", (match,))]
        judged = reranker.judge(q["question"], {i: (r["title"], r["abstract"]) for i, r in papers.items()}, hits)
        scores = dict(judged)
        model = [i for i, p in judged if p >= reranker.POSSIBLE][:5]
        low = [i for i, p in judged if p < reranker.POSSIBLE][-2:]
        systems[q["qid"]] = {"words": words, "model": model, "scores": {i: round(p, 4) for i, p in judged}}
        picked = sorted(set(words + model + low), key=lambda i: hashlib.sha256(f"{q['qid']}{i}".encode()).hexdigest())
        for i in picked:
            rows.append({"id": f"{q['qid']}|{i}", "title": papers[i]["title"], "abstract": papers[i]["abstract"],
                         "label": "", "notes": q["question"]})
        print(q["qid"], "words", len(words), "model", len(model), "to label", len(picked),
              "unscored words hits", sum(i not in scores for i in words))
    write_pool("search", rows)
    (EVAL_DIR / "search" / "systems.json").write_text(json.dumps(systems, indent=1), encoding="utf-8")
    print(len(rows), "rows to label")


if __name__ == "__main__":
    main()

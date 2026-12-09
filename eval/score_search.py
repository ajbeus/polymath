"""Score search and any LLM judge against the human labels in search/pool.csv (see search/plan.md).

    backend/.venv/Scripts/python eval/score_search.py

A judge is any file search/judge_<name>.csv with columns id,label (0/1/2).
"""

import csv
import json

import numpy as np

from common import EVAL_DIR, read_pool


def weighted_kappa(a: list[int], b: list[int]) -> float:
    seen = np.zeros((3, 3))
    for x, y in zip(a, b):
        seen[x, y] += 1
    weights = np.array([[(i - j) ** 2 / 4 for j in range(3)] for i in range(3)])
    expected = np.outer(seen.sum(1), seen.sum(0)) / seen.sum()
    return float(1 - (weights * seen).sum() / (weights * expected).sum())


def main() -> None:
    pool = read_pool("search")
    human = {r["id"]: int(r["label"]) for r in pool if r["label"].strip()}
    print(f"human labels: {len(human)}/{len(pool)}")
    if not human:
        return
    systems = json.loads((EVAL_DIR / "search" / "systems.json").read_text(encoding="utf-8"))
    qid = lambda row_id: row_id.split("|")[0]
    partial = {qid(r["id"]) for r in pool if not r["label"].strip()}
    done = [q for q in systems if q not in partial]
    print(f"fully labeled questions: {len(done)}/{len(systems)}")
    human = {k: v for k, v in human.items() if qid(k) in done}
    systems = {q: systems[q] for q in done}
    if not done:
        return
    for name in ("words", "model"):
        strict, lenient = [], []
        for qid, s in systems.items():
            got = [human.get(f"{qid}|{i}", 0) for i in s[name][:5]]
            strict.append(sum(g == 2 for g in got) / 5)
            lenient.append(sum(g >= 1 for g in got) / 5)
        print(f"  {name:6s} search  P@5 relevant {np.mean(strict):.2f}   relevant-or-related {np.mean(lenient):.2f}")
    for label, lo, hi in (("rated >= 0.5", 0.5, 2), ("rated 0.1-0.5", 0.1, 0.5), ("rated < 0.1", -1, 0.1)):
        got = [v for k, v in human.items() if lo <= systems[k.split("|")[0]]["scores"].get(k.split("|", 1)[1], -9) < hi]
        if got:
            print(f"  reranker {label:14s} n={len(got):3d}  relevant-or-related {np.mean([g >= 1 for g in got]):.2f}")
    for path in sorted((EVAL_DIR / "search").glob("judge_*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as f:
            judge = {r["id"]: int(r["label"]) for r in csv.DictReader(f) if r["label"].strip()}
        ids = [i for i in human if i in judge]
        a, b = [human[i] for i in ids], [judge[i] for i in ids]
        print(f"  {path.stem}: n={len(ids)}  exact agreement {np.mean([x == y for x, y in zip(a, b)]):.2f}  "
              f"weighted kappa {weighted_kappa(a, b):.2f}")
        for name in ("words", "model"):  # exploratory: does the judge order the two searches as the labels do?
            got = [[judge.get(f"{q}|{i}", 0) for i in s[name][:5]] for q, s in systems.items()]
            print(f"      by this judge, {name:6s} P@5 relevant {np.mean([sum(g == 2 for g in x) / 5 for x in got]):.2f}   "
                  f"relevant-or-related {np.mean([sum(g >= 1 for g in x) / 5 for x in got]):.2f}")


if __name__ == "__main__":
    main()

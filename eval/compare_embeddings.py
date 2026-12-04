"""Compare local embedding rankers with the keyword order on human labels. See embedding_plan.md.

    backend/.venv/Scripts/python eval/compare_embeddings.py worm
"""

import sys

from common import get_lens, rank_score, read_pool
from run_eval import ndcg_at_k

from app import embed


def ranks(scores: dict[str, float]) -> dict[str, int]:
    return {i: n for n, i in enumerate(sorted(scores, key=lambda i: (-scores[i], i)), 1)}


def main() -> None:
    lens_id = sys.argv[1] if len(sys.argv) > 1 else "worm"
    lens = get_lens(lens_id)
    labels = {r["id"]: int(r["label"]) for r in read_pool(lens_id) if r["label"].strip()}
    keyword = {i: s for i in labels if (s := rank_score(lens_id, i)) is not None}
    ids = list(keyword)
    relevance = next(c.description for c in lens.rubric if c.id == "relevance")
    rankers = {"keyword (live)": keyword}
    for name, model in (("bge-small", embed.BGE), ("specter2", embed.SPECTER)):
        vecs = embed.paper_vectors(model, ids)
        query = (embed.BGE_QUERY_PREFIX + f"{lens.name}. {lens.description} {relevance}" if model == embed.BGE
                 else embed.paper_text(model, lens.name, f"{lens.description} {relevance}"))
        q = embed.encode(model, [query])[0]
        rankers[name] = {i: float(vecs[i] @ q) for i in ids}
    a, b = ranks(rankers["keyword (live)"]), ranks(rankers["bge-small"])
    rankers["hybrid kw+bge"] = {i: 1 / (60 + a[i]) + 1 / (60 + b[i]) for i in ids}

    print(f"lens={lens_id}  human labels: {len(labels)}  passing the filter: {len(ids)}")
    print(f"{'ranker':18s}{'P@5':>6}{'P@10':>6}{'P@5 len':>9}{'P@10 len':>10}{'nDCG@5':>8}{'nDCG@10':>9}")
    for name, s in rankers.items():
        top = [labels[i] for i in sorted(ids, key=lambda i: (-s[i], i))]
        p = lambda k, ok: sum(ok(l) for l in top[:k]) / k
        print(f"{name:18s}{p(5, lambda l: l == 2):6.2f}{p(10, lambda l: l == 2):6.2f}{p(5, bool):9.2f}{p(10, bool):10.2f}"
              f"{ndcg_at_k(top, list(labels.values()), 5):8.3f}{ndcg_at_k(top, list(labels.values()), 10):9.3f}")


if __name__ == "__main__":
    main()

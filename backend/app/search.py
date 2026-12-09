"""Question search: word search (BM25) and a local embedding model, merged by reciprocal rank fusion.

On the SciFact and NFCorpus benchmarks this beat word search alone, and a larger cross-encoder reranker
did no better (eval/benchmarks/plan.md). It orders papers; it does not judge whether any of them
answers the question.
"""

import numpy as np

from . import embed
from .rank import RRF_K

DEPTH = 100  # how far down each of the two rankings counts, as in the benchmark


def rank(question: str, ids: list[str], word_hits: list[str]) -> list[str]:
    """`ids` is the search scope and `word_hits` the word search's ranking of it. Returns ids best first."""
    if not ids:
        return []
    vecs = embed.paper_vectors(embed.BGE, ids)
    ids = [i for i in ids if i in vecs]
    q = embed.encode(embed.BGE, [embed.BGE_QUERY_PREFIX + question])[0]
    near = [ids[n] for n in np.argsort(-(np.vstack([vecs[i] for i in ids]) @ q))[:DEPTH]]
    score: dict[str, float] = {}
    for ranking in (word_hits[:DEPTH], near):
        for n, i in enumerate(ranking, 1):
            score[i] = score.get(i, 0) + 1 / (RRF_K + n)
    return sorted(score, key=lambda i: (-score[i], i))

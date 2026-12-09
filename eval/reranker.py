"""The cross-encoder search the app used until 2026-12-09, kept so its results can be reproduced
(bench.py, build_search_pool.py). It was no better than the simpler method now in backend/app/search.py."""

import re
from functools import lru_cache

import numpy as np

import common  # noqa: F401  (puts backend/ on the import path)

from app import embed

RERANKER = "BAAI/bge-reranker-base"
SEMANTIC, WORDS = 16, 10
POSSIBLE = 0.1


@lru_cache(maxsize=1)
def load():
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    return (AutoTokenizer.from_pretrained(RERANKER),
            AutoModelForSequenceClassification.from_pretrained(RERANKER).eval())


def judge(question: str, allowed: dict[str, tuple[str, str]], word_hits: list[str]) -> list[tuple[str, float]]:
    """(paper id, 0..1 relevance) best first. `allowed` maps id -> (title, abstract) for the search scope."""
    import torch
    if not allowed:
        return []
    ids = list(allowed)
    vecs = embed.paper_vectors(embed.BGE, ids)
    q = embed.encode(embed.BGE, [embed.BGE_QUERY_PREFIX + question])[0]
    near = [ids[i] for i in np.argsort(-(np.vstack([vecs[i] for i in ids]) @ q))[:SEMANTIC]]
    picked: dict[str, str] = {}  # title key -> id, so preprint and journal copies are judged once
    for i in near + [w for w in word_hits if w in allowed][:WORDS]:
        picked.setdefault(re.sub(r"\W+", "", allowed[i][0].lower()), i)
    chosen = list(picked.values())
    tok, net = load()
    with torch.no_grad():
        x = tok([[question, f"{allowed[i][0]}. {allowed[i][1]}"] for i in chosen],
                padding=True, truncation=True, max_length=512, return_tensors="pt")
        p = torch.sigmoid(net(**x).logits[:, 0]).tolist()
    return sorted(zip(chosen, p), key=lambda t: -t[1])

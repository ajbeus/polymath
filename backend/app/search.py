"""Question search: gather candidates by meaning and by words, then let a local cross-encoder judge
each one against the question. The cut-offs below were picked from a handful of sample questions and
have NOT been validated against labels."""

import re
from functools import lru_cache

import numpy as np

from . import embed

RERANKER = "BAAI/bge-reranker-base"
SEMANTIC, WORDS = 16, 10
RELEVANT, POSSIBLE = 0.5, 0.1


@lru_cache(maxsize=1)
def _load():
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    return (AutoTokenizer.from_pretrained(RERANKER),
            AutoModelForSequenceClassification.from_pretrained(RERANKER).eval())


def verdict(p: float) -> str:
    return "Relevant" if p >= RELEVANT else "Possibly relevant" if p >= POSSIBLE else "Probably not relevant"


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
    tok, net = _load()
    with torch.no_grad():
        x = tok([[question, f"{allowed[i][0]}. {allowed[i][1]}"] for i in chosen],
                padding=True, truncation=True, max_length=512, return_tensors="pt")
        p = torch.sigmoid(net(**x).logits[:, 0]).tolist()
    return sorted(zip(chosen, p), key=lambda t: -t[1])

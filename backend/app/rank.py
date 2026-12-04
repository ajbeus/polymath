"""Orders a lens's candidates. Used by the digest and by the evaluation harness, so both agree.

A lens with "ranker": "hybrid" combines the stage-1 keyword score with a local embedding model's
similarity to the lens description (reciprocal rank fusion). It beat keyword order on the worm labels
(see eval/embedding_plan.md); it has not been tested on other lenses.
"""

import logging

from . import embed
from .models import LensConfig

RRF_K = 60


def _query(lens: LensConfig) -> str:
    relevance = next((c.description for c in lens.rubric if c.id == "relevance"), "")
    return embed.BGE_QUERY_PREFIX + f"{lens.name}. {lens.description} {relevance}"


def _ranks(scores: dict[str, float]) -> dict[str, int]:
    return {i: n for n, i in enumerate(sorted(scores, key=lambda i: (-scores[i], i)), 1)}


def similarity(lens: LensConfig, ids: list[str]) -> dict[str, float]:
    vecs = embed.paper_vectors(embed.BGE, ids)
    q = embed.encode(embed.BGE, [_query(lens)])[0]
    return {i: float(vecs[i] @ q) for i in ids}


def order(lens: LensConfig, keyword: dict[str, float]) -> tuple[list[str], str]:
    """Ids best first, plus the name of the method actually used."""
    if lens.ranker == "hybrid" and keyword:
        try:
            a, b = _ranks(keyword), _ranks(similarity(lens, list(keyword)))
            fused = {i: 1 / (RRF_K + a[i]) + 1 / (RRF_K + b[i]) for i in keyword}
            return sorted(keyword, key=lambda i: (-fused[i], i)), "hybrid"
        except Exception:  # model not installed or not downloaded: keep serving, and say so
            logging.getLogger(__name__).exception("embedding ranker unavailable")
    return sorted(keyword, key=lambda i: (-keyword[i], i)), "keyword"

"""API models. JSON is camelCase and mirrors frontend/src/types.ts.

Where the real backend cannot yet produce a value the mock faked, the field is Optional
(see Evaluation, SourceStatus.last_ingest_at) and the front end must handle null.
"""

from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

SourceId = Literal["arxiv", "pubmed", "biorxiv"]
# Every string a client can send has a length limit, so one request cannot fill the disk or stall the server.
ShortId = Annotated[str, Field(max_length=200)]
Question = Annotated[str, Field(min_length=1, max_length=500)]


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class RubricCriterion(CamelModel):
    id: str
    label: str
    weight: float
    description: str


class Lens(CamelModel):
    id: str
    name: str
    short_name: str
    description: str
    sources: list[SourceId]
    keywords: list[str]
    ask_examples: list[str] = []
    rubric: list[RubricCriterion]
    accent: str
    builds: list[str]
    order: int


class LensConfig(Lens):
    """A lens as stored on disk: the public fields plus backend-only ingest settings."""

    arxiv: Optional[dict] = None    # {"categories": [...], "useKeywords": bool}
    pubmed: Optional[dict] = None   # {"query": "..."}
    filter: Optional[str] = None    # name of a lens-specific scorer in app/filters
    ranker: Optional[str] = None    # "hybrid" = keyword + local embedding order (app/rank.py)


class Paper(CamelModel):
    id: str
    lens_id: str
    title: str
    authors: list[str]
    source: SourceId
    date: str
    score: float
    summary: str
    why_matched: str
    # Only criteria that have actually been scored appear here. Stage 1 scores relevance only.
    rubric: dict[str, float]
    # Rubric ids filled by the local model (local_scorer.py) rather than by Claude.
    estimated: list[str] = []
    url: Optional[str] = None
    is_sample: bool = False


class SinceLastVisit(CamelModel):
    text: str
    new_papers: int
    reranked: int


class Digest(CamelModel):
    lens_id: str
    week_of: str
    generated_at: str
    summary: str
    since_last_visit: SinceLastVisit
    recommended: list[Paper]
    others: list[Paper]
    is_sample: bool = False


class AskRequest(CamelModel):
    question: Question
    lens_id: Optional[ShortId] = None


class AskResult(CamelModel):
    question: str
    lens_id: Optional[str]
    results: list[Paper]
    took_ms: int
    note: str
    is_sample: bool = False


class LinkPaper(CamelModel):
    id: str
    url: Optional[str] = None
    lens_id: str
    title: str
    source: SourceId
    date: str
    is_sample: bool = False


class CrossLensLink(CamelModel):
    id: str
    method: str
    explanation: str
    lens_ids: list[str]
    papers: list[LinkPaper]
    strength: float
    is_sample: bool = False


class FeedbackEvent(CamelModel):
    paper_id: ShortId
    lens_id: ShortId
    action: Literal["read", "skip", "save"]
    active: bool
    at: ShortId


class SourceStatus(CamelModel):
    source: SourceId
    indexed: int
    added_last24h: int = Field(alias="addedLast24h")
    last_ingest_at: Optional[str]
    state: Literal["ok", "delayed", "error"]


class PerLens(CamelModel):
    lens_id: str
    indexed: int


class Evaluation(CamelModel):
    k: int
    precision_at_k: float
    ndcg: float
    citation_validity: float
    coverage: dict[str, float]
    labeled_queries: int
    last_run_at: str


class CostDay(CamelModel):
    date: str
    usd: float
    tokens_in: int
    tokens_out: int


class Cost(CamelModel):
    budget_usd_per_day: float
    days: list[CostDay]


class SystemStatus(CamelModel):
    is_sample: bool = False
    last_ingest_at: Optional[str]
    next_ingest_at: Optional[str]
    sources: list[SourceStatus]
    per_lens: list[PerLens]
    evaluation: Optional[Evaluation]  # null until the eval harness exists
    cost: Cost


class MapPoint(CamelModel):
    id: str
    x: float
    y: float
    lens_id: str
    title: str
    url: Optional[str] = None
    source: SourceId
    date: str


class MapQuality(CamelModel):
    k: int
    tsne_neighbours_kept: float
    pca_neighbours_kept: float
    same_lens_neighbours: float


class PaperMap(CamelModel):
    built_at: str
    quality: MapQuality
    points: list[MapPoint]


class AnswerRequest(CamelModel):
    question: Question
    lens_id: Optional[ShortId] = None
    writer: Literal["local", "claude"] = "local"
    fresh: bool = False  # write again instead of using a saved answer (local writer only)


class ExplainRequest(CamelModel):
    paper_ids: list[ShortId] = Field(min_length=2, max_length=2)
    writer: Literal["local", "claude"] = "local"
    fresh: bool = False


class Explanation(CamelModel):
    text: str
    writer: Literal["local", "claude"]
    model: str
    took_ms: int
    saved: bool = False


class Evidence(CamelModel):
    source: int
    sentence: str  # the closest sentence in that source, copied from it


class AnswerSentence(CamelModel):
    text: str
    evidence: list[Evidence]  # empty means the sentence has no citation


class AnswerSource(CamelModel):
    n: int
    id: str
    lens_id: str
    title: str
    url: Optional[str] = None
    source: SourceId
    date: str


class Answer(CamelModel):
    question: str
    writer: Literal["local", "claude"]
    model: str
    sentences: list[AnswerSentence]
    sources: list[AnswerSource]
    invalid_citations: int
    took_ms: int
    saved: bool = False

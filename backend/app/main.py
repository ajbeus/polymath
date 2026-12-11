"""FastAPI app. Same six endpoints as the PolymathApi interface in frontend/src/api/index.ts.

Run from backend/:  uvicorn app.main:app --reload --port 8000
"""

import json
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import StreamingResponse

from . import answer, db, embed, papermap, service
from .config import ALLOWED_HOSTS, BUILD, CORS_ORIGINS
from .lenses import get_lens
from .models import (AnswerRequest, AskRequest, AskResult, CrossLensLink, Digest, ExplainRequest, FeedbackEvent,
                     Lens, PaperMap, SystemStatus)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    threading.Thread(target=_warm_up, daemon=True).start()
    yield


def _warm_up() -> None:
    """Load the embedding model in the background so the first search is not slow."""
    try:
        embed.encode(embed.BGE, ["warm up"])
    except Exception:  # no models installed: requests fall back on their own
        logging.getLogger(__name__).warning("model warm-up skipped", exc_info=True)


app = FastAPI(title="Polymath API", version="0.1.0", lifespan=lifespan)
# There is no login, so refuse requests addressed to any other name: otherwise a web page whose domain is
# re-pointed at 127.0.0.1 (DNS rebinding) could read the index and spend the Claude budget.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
# Any localhost port is allowed so Vite can pick a free one; extra origins come from CORS_ORIGINS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"ok": True, "build": BUILD}


@app.get("/lenses", response_model=list[Lens])
def get_lenses():
    return service.lenses()


@app.get("/lenses/{lens_id}/digest", response_model=Digest)
def get_digest(lens_id: str):
    result = service.digest(lens_id)
    if result is None:
        raise HTTPException(404, f"Unknown lens: {lens_id}")
    return result


@app.post("/ask", response_model=AskResult)
def post_ask(req: AskRequest):
    if req.lens_id and not get_lens(req.lens_id):
        raise HTTPException(404, f"Unknown lens: {req.lens_id}")
    return service.ask(req.question, req.lens_id)


def _events(events) -> StreamingResponse:
    """One JSON object per line, sent as the model writes. Failures arrive as an "error" line."""
    def lines():
        try:
            for event in events:
                yield json.dumps(event) + "\n"
        except answer.Unavailable as e:
            yield json.dumps({"type": "error", "detail": str(e)}) + "\n"
        except Exception:
            logging.getLogger(__name__).exception("generation failed")
            yield json.dumps({"type": "error", "detail": "Something failed while writing. See the backend log."}) + "\n"
    return StreamingResponse(lines(), media_type="application/x-ndjson")


@app.post("/answer")
def post_answer(req: AnswerRequest):
    if req.lens_id and not get_lens(req.lens_id):
        raise HTTPException(404, f"Unknown lens: {req.lens_id}")
    # only the free writer may rewrite a saved answer, so a click cannot spend money twice
    return _events(answer.stream(req.question, req.lens_id, req.writer, req.fresh and req.writer == "local"))


@app.post("/links/explain")
def post_explain(req: ExplainRequest):
    return _events(answer.explain(req.paper_ids, req.writer, req.fresh and req.writer == "local"))


@app.post("/feedback", status_code=204)
def post_feedback(event: FeedbackEvent):
    service.save_feedback(event)


@app.get("/links", response_model=list[CrossLensLink])
def get_links(lens: str, limit: int = Query(3, ge=1, le=10)):
    return service.links(lens, limit)


@app.get("/map", response_model=PaperMap | None)
def get_map():
    return papermap.load()


@app.get("/status", response_model=SystemStatus)
def get_status():
    return service.status()

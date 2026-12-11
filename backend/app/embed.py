"""Local embedding models (run on this machine; no API cost). Vectors are cached in the database.

    python -m app.embed              # embed every stored paper with the default model

Used for cross-lens links (links.py) and the ranking experiment (eval/compare_embeddings.py).
It does not change the digest order.
"""

import sys
import threading
from functools import lru_cache

import numpy as np

from . import db

BGE = "BAAI/bge-small-en-v1.5"
SPECTER = "allenai/specter2_base"
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
# transformers imports its classes lazily and two threads doing that at once can fail with ImportError
# (seen when a request arrived while the server was still warming up). Load one model at a time.
load_lock = threading.RLock()


@lru_cache(maxsize=2)
def _load(model: str):
    with load_lock:
        from transformers import AutoModel, AutoTokenizer  # slow import, only when needed
        return AutoTokenizer.from_pretrained(model), AutoModel.from_pretrained(model).eval()


def encode(model: str, texts: list[str], batch: int = 16) -> np.ndarray:
    """Unit-length vectors. Both models are used with CLS pooling."""
    import torch
    tok, net = _load(model)
    out = []
    for i in range(0, len(texts), batch):
        x = tok(texts[i:i + batch], padding=True, truncation=True, max_length=512, return_tensors="pt")
        with torch.no_grad():
            v = net(**x).last_hidden_state[:, 0]
        out.append(torch.nn.functional.normalize(v, dim=1).numpy())
    return np.vstack(out).astype(np.float32)


def paper_text(model: str, title: str, abstract: str) -> str:
    return f"{title}{_load(model)[0].sep_token}{abstract}" if model == SPECTER else f"{title}. {abstract}"


def paper_vectors(model: str, ids: list[str] | None = None, progress: bool = False) -> dict[str, np.ndarray]:
    """Vectors for the given papers (default: all), computing and storing any that are missing."""
    db.init_db()
    with db.connect() as con:
        rows = con.execute("SELECT id, title, abstract FROM papers").fetchall()
        have = {r["paper_id"]: np.frombuffer(r["vector"], dtype=np.float32) for r in con.execute(
            "SELECT paper_id, vector FROM embeddings WHERE model = ?", (model,))}
    wanted = {r["id"] for r in rows} if ids is None else set(ids)
    missing = [r for r in rows if r["id"] in wanted and r["id"] not in have]
    for i in range(0, len(missing), 64):
        chunk = missing[i:i + 64]
        vecs = encode(model, [paper_text(model, r["title"], r["abstract"]) for r in chunk])
        with db.connect() as con:  # commit per chunk so an interrupted run resumes
            con.executemany("INSERT OR REPLACE INTO embeddings (paper_id, model, vector) VALUES (?,?,?)",
                            [(r["id"], model, v.tobytes()) for r, v in zip(chunk, vecs)])
        have.update({r["id"]: v for r, v in zip(chunk, vecs)})
        if progress:
            print(f"  embedded {min(i + 64, len(missing))}/{len(missing)}", flush=True)
    return {i: have[i] for i in wanted if i in have}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"{len(paper_vectors(BGE, progress=True))} papers have {BGE} vectors")

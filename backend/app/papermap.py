"""A 2-D map of the indexed papers, laid out from their embeddings with t-SNE (written here in PyTorch,
after van der Maaten and Hinton, 2008). Papers with similar abstracts land near each other.

    python -m app.papermap          # recompute after ingesting (a few minutes on a laptop CPU)

The result is written next to the database. The quality numbers saved with it say how much of each
paper's 10-nearest-neighbour list survives the squeeze to 2-D, with plain PCA as the baseline.
"""

import json
import re
import sys

import numpy as np

from . import db, embed
from .config import DB_PATH
from .lenses import load_lenses

MAP_PATH = DB_PATH.parent / "map.json"
SEED, PERPLEXITY, ITERATIONS, K = 455, 30.0, 750, 10


def _affinities(d2, perplexity: float):
    """Symmetric neighbour probabilities; each point's bandwidth is found by bisection."""
    import torch
    n = d2.shape[0]
    target = float(np.log(perplexity))
    lo, hi = torch.full((n, 1), 1e-20), torch.full((n, 1), 1e20)
    beta = torch.ones((n, 1))
    diagonal = torch.eye(n, dtype=torch.bool)
    d2 = d2 - d2.masked_fill(diagonal, float("inf")).min(1, keepdim=True).values  # for numerical range
    for _ in range(60):
        logits = (-d2 * beta).masked_fill(diagonal, float("-inf"))
        log_p = torch.log_softmax(logits, 1)
        p = log_p.exp()
        entropy = -(p * log_p.masked_fill(diagonal, 0)).sum(1, keepdim=True)
        too_flat = entropy > target
        lo, hi = torch.where(too_flat, beta, lo), torch.where(too_flat, hi, beta)
        beta = torch.where(hi < 1e19, (lo + hi) / 2, beta * 2)
    return ((p + p.T) / (2 * n)).clamp_min(1e-12)


def tsne(x: np.ndarray, progress: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """(t-SNE coordinates, PCA coordinates). Starts from PCA, so the layout is repeatable."""
    import torch
    torch.manual_seed(SEED)
    data = torch.from_numpy(x - x.mean(0))
    _, _, v = torch.pca_lowrank(data, q=50, center=False, niter=6)
    reduced = data @ v
    pca = reduced[:, :2].clone()
    p = _affinities(torch.cdist(reduced, reduced) ** 2, PERPLEXITY)
    n = len(x)
    y = pca / pca[:, 0].std() * 1e-4
    velocity, gains = torch.zeros_like(y), torch.ones_like(y)
    rate = max(n / 12, 200.0)
    for it in range(ITERATIONS):
        early = it < 250
        num = 1 / (1 + torch.cdist(y, y) ** 2)
        num.fill_diagonal_(0)
        q = (num / num.sum()).clamp_min(1e-12)
        w = (p * (12 if early else 1) - q) * num
        grad = 4 * (w.sum(1, keepdim=True) * y - w @ y)
        gains = torch.where((grad > 0) == (velocity > 0), gains * 0.8, gains + 0.2).clamp_min(0.01)
        velocity = (0.5 if early else 0.8) * velocity - rate * gains * grad
        y = y + velocity
        y = y - y.mean(0)
        if progress and (it + 1) % 100 == 0:
            print(f"  t-SNE {it + 1}/{ITERATIONS}  KL {float((p * (p / q).log()).sum()):.3f}", flush=True)
    return y.numpy(), pca.numpy()


def _neighbours(x: np.ndarray) -> np.ndarray:
    import torch
    t = torch.from_numpy(x)
    d = torch.cdist(t, t)
    d.fill_diagonal_(float("inf"))
    return d.topk(K, largest=False).indices.numpy()


def build(progress: bool = True) -> dict:
    db.init_db()
    ids = [l.id for l in load_lenses()]
    with db.connect() as con:
        rows = con.execute(
            f"SELECT p.id, p.title, p.url, p.source, p.published, pl.lens_id FROM paper_lens pl "
            f"JOIN papers p ON p.id = pl.paper_id WHERE pl.lens_id IN ({','.join('?' * len(ids))}) "
            f"ORDER BY pl.score DESC, p.id", ids).fetchall()
    unique: dict[str, object] = {}  # one dot per title: preprint and journal copies, and multi-lens papers
    for r in rows:
        unique.setdefault(re.sub(r"\W+", "", r["title"].lower()), r)
    rows = sorted(unique.values(), key=lambda r: r["id"])
    vecs = embed.paper_vectors(embed.BGE, [r["id"] for r in rows])
    x = np.vstack([vecs[r["id"]] for r in rows])
    print(f"{len(rows)} papers", flush=True)
    y, pca = tsne(x, progress)

    truth = _neighbours(x)
    lens = np.array([r["lens_id"] for r in rows])
    kept = lambda flat: float(np.mean([len(set(a) & set(b)) / K for a, b in zip(truth, _neighbours(flat))]))
    quality = {"k": K, "tsneNeighboursKept": kept(y), "pcaNeighboursKept": kept(pca),
               "sameLensNeighbours": float((lens[truth] == lens[:, None]).mean())}
    y = y / np.abs(y).max()
    result = {"builtAt": db.now_iso(), "quality": quality, "points": [
        {"id": r["id"], "x": round(float(a), 4), "y": round(float(b), 4), "lensId": r["lens_id"],
         "title": r["title"], "url": r["url"], "source": r["source"], "date": r["published"]}
        for r, (a, b) in zip(rows, y)]}
    MAP_PATH.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return quality


def load() -> dict | None:
    """The saved map, limited to the lenses in this build."""
    if not MAP_PATH.exists():
        return None
    data = json.loads(MAP_PATH.read_text(encoding="utf-8"))
    allowed = {l.id for l in load_lenses()}
    data["points"] = [p for p in data["points"] if p["lensId"] in allowed]
    return data


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print({k: round(v, 3) for k, v in build().items()})

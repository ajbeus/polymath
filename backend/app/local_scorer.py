"""A small local model that imitates Claude's rubric scores, so unscored papers can get estimates for free.

    python -m app.local_scorer            # cross-validate, then train on all scored papers and save

Ridge regression on cached bge-small embeddings. It can only be as good as the scores it copies; see
eval/local_scorer_plan.md for the rule that decides which criteria are shown. Never used for ordering.
"""

import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import db, embed
from .config import LENS_DIR
from .models import LensConfig

MODEL_PATH = Path(__file__).with_name("local_scorer.json")
CRITERIA = ("relevance", "novelty", "rigor", "accessibility")
LAMBDAS = (0.3, 1.0, 3.0, 10.0, 30.0)


def all_lenses() -> list[LensConfig]:
    """Every lens on disk, whatever the build, so training does not depend on VITE_BUILD."""
    return sorted((LensConfig.model_validate(json.loads(p.read_text(encoding="utf-8")))
                   for p in LENS_DIR.glob("*/*.json")), key=lambda l: l.order)


def lens_vector(lens: LensConfig) -> np.ndarray:
    return embed.encode(embed.BGE, [f"{lens.name}. {lens.description}"])[0]


def features(paper: np.ndarray, lens: np.ndarray, onehot: np.ndarray) -> np.ndarray:
    # The paper itself, how it overlaps this lens, and which lens (lets each lens have its own average).
    return np.concatenate([paper, paper * lens, [float(paper @ lens) * 4], onehot, [1.0]])


def fit(x: np.ndarray, y: np.ndarray, lam: float) -> np.ndarray:
    penalty = lam * np.eye(x.shape[1])
    penalty[-1, -1] = 0  # do not shrink the intercept
    return np.linalg.solve(x.T @ x + penalty, x.T @ y)


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    def rank(v):
        order = np.argsort(v, kind="stable")
        r = np.empty(len(v))
        r[order] = np.arange(len(v))
        for value in np.unique(v):  # tied values share their average rank
            r[v == value] = r[v == value].mean()
        return r
    return float(np.corrcoef(rank(a), rank(b))[0, 1])


def load_data():
    db.init_db()
    lenses = {l.id: l for l in all_lenses()}
    ids = list(lenses)
    with db.connect() as con:
        rows = con.execute("SELECT paper_id, lens_id, rubric FROM llm_scores ORDER BY paper_id, lens_id").fetchall()
    rows = [r for r in rows if r["lens_id"] in lenses]
    vecs = embed.paper_vectors(embed.BGE, [r["paper_id"] for r in rows])
    lvecs = {i: lens_vector(l) for i, l in lenses.items()}
    x = np.vstack([features(vecs[r["paper_id"]], lvecs[r["lens_id"]], np.eye(len(ids))[ids.index(r["lens_id"])])
                   for r in rows]).astype(np.float64)
    y = np.array([[json.loads(r["rubric"])[c] for c in CRITERIA] for r in rows])
    return ids, rows, x, y


def folds(groups: np.ndarray, k: int, seed: int) -> list[np.ndarray]:
    unique = np.unique(groups)
    np.random.default_rng(seed).shuffle(unique)
    return [np.isin(groups, part) for part in np.array_split(unique, k)]


def cross_validate(rows, x, y) -> dict:
    groups = np.array([r["paper_id"] for r in rows])
    lens_of = np.array([r["lens_id"] for r in rows])
    pred, base = np.zeros_like(y), np.zeros_like(y)
    for test in folds(groups, 5, seed=0):
        train = ~test
        for c in range(y.shape[1]):
            errors = []
            for lam in LAMBDAS:  # inner folds use training papers only
                e = 0.0
                for inner in folds(groups[train], 4, seed=1):
                    w = fit(x[train][~inner], y[train][~inner, c], lam)
                    e += np.abs(x[train][inner] @ w - y[train][inner, c]).sum()
                errors.append(e)
            lam = LAMBDAS[int(np.argmin(errors))]
            pred[test, c] = np.clip(x[test] @ fit(x[train], y[train, c], lam), 0, 1)
        for lens in np.unique(lens_of[test]):
            seen = train & (lens_of == lens)
            base[test & (lens_of == lens)] = y[seen].mean(0) if seen.any() else y[train].mean(0)
    report = {}
    for c, name in enumerate(CRITERIA):
        mae, bmae = float(np.abs(pred[:, c] - y[:, c]).mean()), float(np.abs(base[:, c] - y[:, c]).mean())
        rho = spearman(pred[:, c], y[:, c])
        report[name] = {"mae": round(mae, 3), "baseline_mae": round(bmae, 3), "spearman": round(rho, 3),
                        "baseline_spearman": round(spearman(base[:, c], y[:, c]), 3),
                        "shown": bool(mae <= 0.9 * bmae and rho >= 0.4)}
    return report


def train() -> dict:
    ids, rows, x, y = load_data()
    report = cross_validate(rows, x, y)
    groups = np.array([r["paper_id"] for r in rows])
    weights = {}
    for c, name in enumerate(CRITERIA):
        errors = [sum(np.abs(x[t] @ fit(x[~t], y[~t, c], lam) - y[t, c]).sum() for t in folds(groups, 5, 0))
                  for lam in LAMBDAS]
        weights[name] = [round(float(v), 6) for v in fit(x, y[:, c], LAMBDAS[int(np.argmin(errors))])]
    counts = {i: sum(r["lens_id"] == i for r in rows) for i in ids}
    MODEL_PATH.write_text(json.dumps({"lenses": ids, "trained_on": len(rows), "per_lens": counts,
                                      "cross_validation": report, "weights": weights}), encoding="utf-8")
    return {"examples": len(rows), "per_lens": counts, "cross_validation": report}


@lru_cache(maxsize=1)
def _model():
    return json.loads(MODEL_PATH.read_text(encoding="utf-8")) if MODEL_PATH.exists() else None


@lru_cache(maxsize=16)
def _lens_vector_cached(name: str, description: str) -> np.ndarray:
    return embed.encode(embed.BGE, [f"{name}. {description}"])[0]


def estimate(lens: LensConfig, ids: list[str]) -> dict[str, dict[str, float]]:
    """{paper id: {criterion: 0..1}} for novelty/rigor/accessibility that passed the rule; {} if no model."""
    m = _model()
    if not m or lens.id not in m["lenses"] or not ids:
        return {}
    names = [c for c in CRITERIA[1:] if m["cross_validation"][c]["shown"]]
    if not names:
        return {}
    vecs = embed.paper_vectors(embed.BGE, ids)
    lvec = _lens_vector_cached(lens.name, lens.description)
    onehot = np.eye(len(m["lenses"]))[m["lenses"].index(lens.id)]
    x = np.vstack([features(vecs[i], lvec, onehot) for i in ids])
    preds = {c: np.clip(x @ np.array(m["weights"][c]), 0, 1) for c in names}
    return {i: {c: round(float(preds[c][n]), 2) for c in names} for n, i in enumerate(ids)}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(json.dumps(train(), indent=2))

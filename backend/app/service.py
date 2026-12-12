"""Builds API responses from the database. Everything here is real data; nothing is invented.

Stage-1 limits to keep in mind (see scoring.py): scores come from keyword rules and BM25, only the
`relevance` criterion is scored, summaries are the paper's own abstract text, and "why this matched"
reports the actual terms or rules that fired.
"""

import json
import logging
import math
import re
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone

from . import db, links as link_finder, local_scorer, rank, search
from .config import DIGEST_DAYS, MIN_DIGEST, WIDE_DIGEST_DAYS
from .lenses import get_lens, load_lenses
from .models import (AskResult, Cost, CostDay, Digest, FeedbackEvent, Paper, PerLens, SinceLastVisit,
                     SourceStatus, SystemStatus)

SOURCES = ("arxiv", "pubmed", "biorxiv")
STOP = {"what", "the", "are", "and", "for", "about", "any", "how", "does", "with", "new", "recent",
        "latest", "paper", "papers", "on", "in", "of", "to", "is", "a", "an"}


def _summary(abstract: str, limit: int = 420) -> str:
    """The paper's own words: the first sentences of its abstract, cut at `limit` characters."""
    text = re.sub(r"\s+", " ", abstract).strip()
    if not text:
        return "No abstract available."
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return cut[: end + 1] if end > limit * 0.5 else cut.rsplit(" ", 1)[0] + "…"


def _paper(row: sqlite3.Row, lens_id: str, score: float, why: str, rubric: dict) -> Paper:
    return Paper(
        id=row["id"], lens_id=lens_id, title=row["title"], authors=json.loads(row["authors"]),
        source=row["source"], date=row["published"], score=score, summary=_summary(row["abstract"]),
        why_matched=why, rubric=rubric, url=row["url"], is_sample=False)


def _add_estimates(papers: list[Paper]) -> int:
    """Fill missing rubric criteria from the local model. Returns how many papers got any."""
    filled = 0
    for lens_id in {p.lens_id for p in papers}:
        lens = get_lens(lens_id)
        todo = [p for p in papers if p.lens_id == lens_id and any(c.id not in p.rubric for c in lens.rubric)]
        try:
            guesses = local_scorer.estimate(lens, [p.id for p in todo])
        except Exception:  # missing model or libraries: leave them unscored
            logging.getLogger(__name__).exception("local scorer unavailable")
            continue
        for p in todo:
            new = {k: v for k, v in guesses.get(p.id, {}).items() if k not in p.rubric}
            p.rubric.update(new)
            p.estimated = list(new)
            filled += bool(new)
    return filled


def lenses():
    return list(load_lenses())


def digest(lens_id: str) -> Digest | None:
    lens = get_lens(lens_id)
    if not lens:
        return None
    today = date.today()
    # A quiet lens gets a longer look-back: if the normal window holds fewer than MIN_DIGEST papers, use the wide one.
    for days in (DIGEST_DAYS, max(DIGEST_DAYS, WIDE_DIGEST_DAYS)):
        cutoff = (today - timedelta(days=days)).isoformat()
        with db.connect() as con:
            rows = con.execute(
                # The ring score is the stage-1 keyword score; the order comes from rank.order (see rank.py).
                # Claude's rubric and sentence are shown where they exist but do not affect the order.
                "SELECT p.*, pl.score AS final_score, COALESCE('Claude: ' || s.summary, pl.why) AS final_why, "
                "COALESCE(s.rubric, pl.rubric) AS final_rubric, s.paper_id IS NOT NULL AS by_claude "
                "FROM paper_lens pl JOIN papers p ON p.id = pl.paper_id "
                "LEFT JOIN llm_scores s ON s.paper_id = pl.paper_id AND s.lens_id = pl.lens_id "
                "WHERE pl.lens_id = ? AND p.published >= ? ORDER BY p.published DESC",
                (lens_id, cutoff)).fetchall()

        by_id = {r["id"]: r for r in rows}
        ids, method = rank.order(lens, {i: r["final_score"] for i, r in by_id.items()})
        # A preprint and its journal copy share a title: keep only the better-ranked one.
        unique: dict[str, sqlite3.Row] = {}
        for i in ids:
            unique.setdefault(re.sub(r"\W+", "", by_id[i]["title"].lower()), by_id[i])
        if len(unique) >= MIN_DIGEST:
            break
    window = days
    rows = list(unique.values())[:40]
    papers = [_paper(r, lens_id, r["final_score"], r["final_why"], json.loads(r["final_rubric"])) for r in rows]

    with db.connect() as con:
        last_visit = db.get_meta(con, f"last_visit:{lens_id}")
        new_since = con.execute(
            "SELECT COUNT(*) FROM paper_lens pl JOIN papers p ON p.id = pl.paper_id "
            "WHERE pl.lens_id = ? AND p.ingested_at > ?", (lens_id, last_visit or "0")).fetchone()[0]
        db.set_meta(con, f"last_visit:{lens_id}", db.now_iso())

    if papers:
        by_source = {s: sum(1 for p in papers if p.source == s) for s in SOURCES}
        parts = ", ".join(f"{n} from {s}" for s, n in by_source.items() if n)
        n_claude = sum(r["by_claude"] for r in rows)
        ranking = ("Ranked by combining a keyword score with a local embedding model." if method == "hybrid"
                   else "Ranked by a keyword-based score.")
        if n_claude:
            ranking += f" {n_claude} also show Claude's rubric estimates, which do not affect the order."
        n_local = _add_estimates(papers)
        if n_local:
            ranking += f" {n_local} show local-model estimates, marked ~."
        summary = f"{len(papers)} papers matched {lens.name} in the last {window} days ({parts}). {ranking}"
    else:
        summary = (f"No matching papers in the last {window} days. "
                   f"Run `python -m app.ingest --lens {lens_id}` to pull some.")
    if last_visit:
        visit_text = f"{new_since} new matching papers were indexed since your last visit."
    else:
        visit_text = "First visit to this lens: nothing to compare against yet."

    monday = today - timedelta(days=today.weekday())
    return Digest(
        lens_id=lens_id, week_of=monday.isoformat(), generated_at=db.now_iso(), summary=summary,
        since_last_visit=SinceLastVisit(text=visit_text, new_papers=new_since if last_visit else 0, reranked=0),
        recommended=papers[:4], others=papers[4:], is_sample=False)


def _fts_query(question: str) -> tuple[str, list[str]]:
    toks = [t for t in re.findall(r"[a-z0-9]+", question.lower()) if len(t) > 2 and t not in STOP]
    return " OR ".join(f'"{t}"' for t in toks), toks


def ask(question: str, lens_id: str | None) -> AskResult:
    try:
        return _ask_hybrid(question, lens_id)
    except Exception:  # model not installed or not downloaded: plain word search, which says so
        logging.getLogger(__name__).exception("embedding search unavailable")
        return _ask_words(question, lens_id)


def retrieve(question: str, lens_id: str | None, k: int = 5) -> list[tuple[sqlite3.Row, list[str]]]:
    """The top k papers for a question, each with the question's words found in it."""
    lens_ids = [lens_id] if lens_id else [l.id for l in load_lenses()]  # build-limited
    marks = ",".join("?" * len(lens_ids))
    match, toks = _fts_query(question)
    with db.connect() as con:
        rows: dict[str, sqlite3.Row] = {}
        for r in con.execute(
                f"SELECT p.*, pl.lens_id AS lens_id, pl.score AS lens_score, s.rubric AS claude_rubric "
                f"FROM paper_lens pl JOIN papers p ON p.id = pl.paper_id "
                f"LEFT JOIN llm_scores s ON s.paper_id = pl.paper_id AND s.lens_id = pl.lens_id "
                f"WHERE pl.lens_id IN ({marks}) ORDER BY pl.score DESC", lens_ids):
            rows.setdefault(r["id"], r)
        word_hits = [r[0] for r in con.execute(
            "SELECT id FROM papers_fts WHERE papers_fts MATCH ? ORDER BY bm25(papers_fts, 0, 4.0, 1.0)",
            (match,)) if r[0] in rows] if match else []
    found, seen = [], set()
    for i in search.rank(question, list(rows), word_hits):
        r = rows[i]
        title = re.sub(r"\W+", "", r["title"].lower())
        if title in seen:  # listed once, even across preprint and journal copies
            continue
        seen.add(title)
        text = f"{r['title']} {r['abstract']}".lower()
        found.append((r, [t for t in toks if t in text]))
        if len(found) == k:
            break
    return found


def _ask_hybrid(question: str, lens_id: str | None) -> AskResult:
    started = time.time()
    results = []
    for r, hit in retrieve(question, lens_id):
        why = (f"Contains your words ({', '.join(hit)}); order also reflects closeness in meaning." if hit
               else "Close in meaning to your question, though it does not use your words.")
        # score and rubric describe the paper within its lens, as in the digest, not the question
        rubric = json.loads(r["claude_rubric"]) if r["claude_rubric"] else {"relevance": r["lens_score"]}
        results.append(_paper(r, r["lens_id"], r["lens_score"], why, rubric))
    _add_estimates(results)
    note = ("Ordered by combining word search with a local embedding model. These are the closest matches in the "
            "index; whether they answer your question is for you to judge. The scores shown describe each paper "
            "within its lens, not your question." if results else "There are no papers in the index to search yet.")
    return AskResult(question=question, lens_id=lens_id, results=results,
                     took_ms=int((time.time() - started) * 1000), note=note, is_sample=False)


def _ask_words(question: str, lens_id: str | None) -> AskResult:
    started = time.time()
    match, toks = _fts_query(question)
    results: list[Paper] = []
    if match:
        lens_ids = [lens_id] if lens_id else [l.id for l in load_lenses()]  # never another build's lenses
        lens_filter = f"AND pl.lens_id IN ({','.join('?' * len(lens_ids))})"
        args = [match] + lens_ids
        with db.connect() as con:
            rows = con.execute(
                f"SELECT p.*, pl.lens_id AS lens_id, bm25(papers_fts, 0, 4.0, 1.0) AS rank "
                f"FROM papers_fts JOIN papers p ON p.id = papers_fts.id "
                f"JOIN paper_lens pl ON pl.paper_id = p.id "
                f"WHERE papers_fts MATCH ? {lens_filter} ORDER BY rank LIMIT 60", args).fetchall()
        seen = set()
        for r in rows:
            title = re.sub(r"\W+", "", r["title"].lower())
            if title in seen:  # listed once, even across lenses or preprint and journal copies
                continue
            seen.add(title)
            strength = -r["rank"]  # bm25() is negative; larger magnitude = better match
            score = round(1 - math.exp(-strength / 6), 3)
            text = f"{r['title']} {r['abstract']}".lower()
            hit = [t for t in toks if t in text]
            why = f"Matched your terms in the title or abstract: {', '.join(hit)}." if hit else "Text match."
            results.append(_paper(r, r["lens_id"], score, why, {"relevance": score}))
            if len(results) == 5:
                break
    note = "Word search only (BM25 over titles and abstracts): the embedding model is not available."
    if not results:
        note = "No papers in the local index match those terms. Try other words, or run an ingest first."
    return AskResult(question=question, lens_id=lens_id, results=results,
                     took_ms=int((time.time() - started) * 1000), note=note, is_sample=False)


def links(lens_id: str, limit: int) -> list:
    return link_finder.find(lens_id, limit)


def save_feedback(ev: FeedbackEvent) -> None:
    with db.connect() as con:
        con.execute("INSERT INTO feedback (paper_id, lens_id, action, active, at) VALUES (?,?,?,?,?)",
                    (ev.paper_id, ev.lens_id, ev.action, int(ev.active), ev.at))


def status() -> SystemStatus:
    since24 = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    sources: list[SourceStatus] = []
    with db.connect() as con:
        for s in SOURCES:
            indexed = con.execute("SELECT COUNT(*) FROM papers WHERE source = ?", (s,)).fetchone()[0]
            added = con.execute("SELECT COUNT(*) FROM papers WHERE source = ? AND ingested_at > ?", (s, since24)).fetchone()[0]
            last = con.execute(
                "SELECT finished_at, error FROM ingest_runs WHERE source = ? AND finished_at IS NOT NULL "
                "ORDER BY id DESC LIMIT 1", (s,)).fetchone()
            if last is None:
                state = "delayed"  # never ingested
            elif last["error"]:
                state = "error"
            else:
                age = datetime.now(timezone.utc) - datetime.strptime(last["finished_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                state = "ok" if age < timedelta(hours=36) else "delayed"
            sources.append(SourceStatus(source=s, indexed=indexed, addedLast24h=added,
                                        last_ingest_at=last["finished_at"] if last else None, state=state))
        per_lens = [
            PerLens(lens_id=l.id, indexed=con.execute(
                "SELECT COUNT(*) FROM paper_lens WHERE lens_id = ?", (l.id,)).fetchone()[0])
            for l in load_lenses()]
        last_any = con.execute("SELECT MAX(finished_at) FROM ingest_runs WHERE error IS NULL").fetchone()[0]
    with db.connect() as con:
        days = [CostDay(date=r["d"], usd=r["usd"], tokens_in=r["i"], tokens_out=r["o"]) for r in con.execute(
            "SELECT substr(at, 1, 10) AS d, SUM(usd) AS usd, SUM(tokens_in) AS i, SUM(tokens_out) AS o "
            "FROM llm_spend GROUP BY d ORDER BY d DESC LIMIT 14")][::-1]
    return SystemStatus(
        is_sample=False, last_ingest_at=last_any, next_ingest_at=None, sources=sources, per_lens=per_lens,
        evaluation=None, cost=Cost(budget_usd_per_day=0, days=days))

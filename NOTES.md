# NOTES

Handoff notes for Polymath (CSE 455). Keep this short and current. Last updated 2026-11-18.

## Architecture
- `frontend/`: React + TS + Vite + Tailwind v4. Talks only to `src/api/index.ts` (`PolymathApi`). If `VITE_API_URL` is set it uses `src/api/http.ts` (real backend, no sample badges); otherwise `src/api/mock.ts` (JSON fixtures, fake delay, "Sample data" badges everywhere). Mock mode is the safe demo default.
- `backend/`: FastAPI + SQLite (FTS5). Same six endpoints as `PolymathApi`: `/lenses`, `/lenses/{id}/digest`, `/ask`, `/feedback`, `/links`, `/status`. JSON is camelCase, mirroring `frontend/src/types.ts`.
  - `app/sources/` arxiv.py, pubmed.py (fetch + parse), `app/filters/worm_voc.py` (lens-specific scorer), `app/scoring.py` (stage-1 lens assignment), `app/ingest.py` (CLI), `app/service.py` (response building).
- `lenses/{showcase,full}/<id>.json`: lens configs (shared). Backend-only fields: `arxiv`, `pubmed`, `filter`.
- `frontend/src/api/fixtures/{showcase,full}/`: mock data per lens. `eval/`: empty (harness not built).
- `abstract_parser.py` (repo root): original worm parser, untouched. Its logic was ported into the backend; safe to delete.
- Details and commands also in `CLAUDE.md`.

## Decisions
- One flag, `VITE_BUILD` (`showcase` default, or `full`), in the root `.env`; it controls both front end and backend. Showcase = worm, fusion, math, with no full-only data bundled.
- App name and assistant name (default "Ada") are env config, never hardcoded.
- Placeholder papers are obviously fake (`SAMPLE-` ids, no URLs). Real data never invents citations.
- Backend stage 1 = keyword rules + BM25. Only the `relevance` criterion is scored; other rubric criteria are absent, not faked. Summaries are the paper's own abstract text.
- Worm lens: C. elegans must be named (plant-parasitic nematode papers are rejected). Parser weights are otherwise unchanged apart from two bug fixes: `chemota[cx]` stem and excluding "volatile anesthetic".
- API port is 8765 (8000 was already in use on this machine).

## How to run
Front end (from `frontend/`; copy `.env.example` to root `.env` first):
```
npm install
npm run dev:showcase      # or dev:full
npm run dev:live          # against the real backend at http://127.0.0.1:8765 (start the backend first)
npm run build:showcase    # typecheck + build; also build:full
```
Backend (bash syntax, from `backend/`; PowerShell versions below; venv already created):
```
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m app.ingest --source arxiv --days 14 --max 200
.venv/Scripts/python -m app.ingest --source pubmed --lens worm --days 60
.venv/Scripts/python -m app.ingest --rescore       # after editing lens keywords or filters
.venv/Scripts/python -m uvicorn app.main:app --port 8765
```
Eval (from repo root): `backend/.venv/Scripts/python eval/run_eval.py worm` (add `--use-guesses` for unlabeled smoke test); `eval/build_pool.py worm` grows the pool.
**Demo:** `demo.cmd` / `demo.ps1 [-Refresh] [-Build showcase]` starts backend (8765) + front end (5180, live mode), opens the browser, Enter stops both. Logs in `demo-logs/` (git-ignored).
**PowerShell** (the user's shell; bash env-prefix like `VITE_BUILD=full cmd` does not work there). From `backend\`:
```powershell
$env:VITE_BUILD = "full"      # this window only; or set it in the root .env
.venv\Scripts\python -m app.ingest --source biorxiv --days 14
.venv\Scripts\python -m uvicorn app.main:app --port 8765
```
From `frontend\`: `npm run dev:live`. From repo root: `backend\.venv\Scripts\python eval
un_eval.py worm --use-guesses`.
DB lives at `backend/data/polymath.sqlite` (git-ignored). Optional env: `NCBI_API_KEY`, `CONTACT_EMAIL`, `DIGEST_DAYS`, `POLYMATH_DB`.

## What's left
**2026-12-07, final week:** user stopped search labeling at 37/102 (4 complete questions: worm, fusion, math, space). Word search P@5 0.80/1.00 (relevant / or related) vs model search 0.75/0.85. Reranker cut-offs failed (rated <0.1 still 86% related-or-better, n=14). Qwen3-4B judge: weighted kappa 0.31, below the 0.6 bar, so not usable. Labels were lenient (27 of 37 = relevant), which limits what the sample can show.

**2026-12-07, second judge attempt** (rules in `eval/search/plan.md`, written first): UMBRELA's zero-shot prompt, same Qwen3-4B. Weighted kappa 0.45 (first prompt 0.31), exact agreement 0.68 both, n=34, still below the 0.6 bar. Leans generous: 7 of 8 papers labeled 'related' graded relevant. Exploratory: it orders word search above model search, as the labels do (P@5 1.00 vs 0.85). The run was stopped at 101/102 and the last paper graded separately with the same settings.

**2026-12-07, labels replaced by public benchmarks** (user is done labeling; rules in `eval/benchmarks/plan.md`, `eval/bench.py`). nDCG@10 words / embeddings / fused: NFCorpus 0.319 / 0.344 / 0.366; SciFact 0.700 / 0.706 / 0.732. Fused beats words on both (95% intervals +0.032..+0.062 and +0.010..+0.054); embeddings alone only on NFCorpus. Title-to-abstract check on all six lenses: top-5 0.98-1.00 for every quick method, too near the ceiling to compare them. Reranker finished later the same day: SciFact 0.730, NFCorpus 0.347; above words on both, but against fused (exploratory) -0.002 [-0.026, +0.024] and -0.019 [-0.035, -0.004]. On the lenses it also found the paper in the top 5 every time. TREC-COVID not downloaded, so the judge was not tested on a benchmark.

**2026-12-09, blend with the reranker** (rule C in `eval/benchmarks/plan.md`): RRF of fused and reranked. SciFact 0.742 vs fused 0.732 (+0.010 [-0.006, +0.027]), NFCorpus 0.355 vs 0.366 (-0.011 [-0.024, +0.001]). Failed the rule, so not adopted.

**2026-12-09, question search switched** (user approved) to words + embeddings (RRF, top 100 each). Reranker removed from the app and Docker image, kept in `eval/reranker.py`. Verdict labels and the score ring are gone from results. Worm digest harness unchanged (ranker=hybrid, nDCG@10 0.782).
**2026-12-04 (later):** compact one-column UI (expandable rows, tabs, lens dropdown). Ask = embedding + BM25 candidates judged by `bge-reranker-base` (not evaluated; needs a labeled question set). Local rubric scorer trained on 541 Claude-scored (paper, lens) pairs, 5-fold CV agreement with Claude (MAE vs lens-average baseline): novelty .086 vs .098 (rho .48), accessibility .085 vs .122 (rho .76), relevance .133 vs .187 (rho .76), all pass; rigor .082 vs .091 (rho .45) narrowly fails the 10% rule and is not shown. Rescore no longer drops other-build lenses. Claude spend $7.20 total (authorization ceiling about $7.40: ask before more). `llm_score` has `--digest` and `--sample N`. Next ideas: validate search cut-offs, try an open LLM scorer on the Nitro/Spark, check Anthropic terms on training from model output.
**2026-12-04:** added local embeddings (`bge-small`, cached in table `embeddings`; `python -m app.embed`). Worm digest now uses keyword + embedding rank fusion: P@5 strict 0.80 (same), nDCG@10 0.782 vs 0.692 keyword (47 labels; best of 3 candidates, so optimistic; `eval/compare_embeddings.py`). `run_eval.py worm --keyword` is the old baseline. Also: retraction notices excluded, duplicate titles merged, cross-lens links by similarity (unevaluated), Docker (`docker-compose.yml`; pins `opentelemetry-api<1.46`). Don't run `demo.cmd` and the containers at once (same ports). Fusion lens lets in unrelated math papers: check its arXiv matching. Hardware for bigger models: Acer Nitro 17 (GPU), school NVIDIA Spark.
**Stage 2 built (2026-12-02):** `python -m app.llm_score --lens worm [--pool|--days N] [--estimate] [--budget 5]` (from `backend/`). Claude Opus 5.5, effort low, title+abstract only, about 1.3 cents per paper; $1.15 spent of the user's $5 cap. Scores live in `llm_scores`, spend in `llm_spend`. Digest orders by the stage-1 keyword score and shows Claude's rubric bars and sentence without using them for order. New ingests are NOT scored automatically. Only the worm lens is scored; Ask does not use these scores.
**Result (2026-12-02), 47 human labels, one lens, one non-expert:** LLM rubric scoring did not improve ranking over the keyword baseline. Keyword vs Claude blend: P@5 strict 0.80 vs 0.40, P@10 strict 0.50 vs 0.40, nDCG@5 0.85 vs 0.65, nDCG@10 0.70 vs 0.59; Claude was better on P@5 lenient (1.00 vs 0.80). Claude relevance only: nDCG@10 0.66. So the digest was switched back to keyword order. `run_eval.py worm --llm` reproduces the Claude ranking. Small pool: one paper moves P@5 by 0.20.
**2026-12-02:** user hand-labeled 30/120 worm papers (`eval/label.py` is the labeling page) and OK'd proceeding. Human-only baseline: P@10 strict 0.90, nDCG@10 0.91, kept precision 0.63 (only 3 rejected papers in the 30). Stage 2 needs `ANTHROPIC_API_KEY`, a spend cap, and OK for abstract-only rigor.
1. **Eval set: harness built, labels need the user.** `eval/worm/pool.csv` has 120 papers (70 kept + 50 rejected by the worm filter). The `claude_guess` column is Claude's unreviewed first pass (31 relevant, 19 related, 70 not). **User chose to run on the guesses for now (2026-11-18) and will review labels later: remind them before the worm filter is tuned or stage 2 is built.** To make them human labels, fill the `label` column (0/1/2; see `eval/README.md`; check rows with a "Claude unsure" note first). Run `backend/.venv/Scripts/python eval/run_eval.py worm` after any ranking change. Smoke-test result with guesses: P@10 strict 0.80, nDCG@10 0.86, filter recall 0.97 strict / 0.90 lenient, kept precision 0.64 (NOT a measurement). Not built: per-question (Ask) eval, coverage vs chatbot, wiring results into `/status`, labeled sets for fusion/math.
2. ~~Wire front end to backend~~ done: `http.ts`, `VITE_API_URL`, UI shows "n/a" for unscored criteria and handles null evaluation/ingest times and empty links. Verified in the browser with live data (digest, ask, feedback saved to SQLite, system page).
3. **Stage 2 ranking:** Claude scores novelty/rigor/accessibility against the lens rubric (needs `ANTHROPIC_API_KEY`; track token cost for the status page).
4. ~~bioRxiv ingest~~ done (`app/sources/biorxiv.py`, no key). The API has no search, so `--source biorxiv` scans every preprint in the window (~3300 per 14 days) and stores only lens matches; `--max` caps matches per lens. compbio hit the 200 cap, so raise `--max` if wanted. Worm lens: 4 bioRxiv matches, all C. elegans but only loosely odor-related. Comp bio has no PubMed query yet.
5. **Worm filter tuning:** passing mentions of "odor"/"chemotaxis" still pass as "maybe" (seizure, lifespan papers); aging penalty can sink real chemosensation papers; consider an odorant-compound list. Tune against the eval set, not by hand.
6. **Cross-lens links** (endpoint returns `[]`), feedback-driven re-ranking, scheduled nightly ingest, voice button (disabled).
7. Untested: arXiv ingest for compbio/space/aisafety lenses; full build against the backend.
8. Backend CORS allows any localhost port. Preview configs for backend and `frontend-live` are in `.claude/launch.json`.

**Pitfall:** `app.ingest --rescore` (and ingest) in the showcase build drops full-only lens assignments. Rescore with `VITE_BUILD=full` to restore (done 2026-12-04). Not yet fixed in code.

**LLM-as-judge validation (set up 2026-12-04):** `eval/search/` has 82 query-paper pairs to label blind (`eval/label.py search`), rule in `search/plan.md`, `score_search.py` reports search P@5, reranker cut-offs, and kappa for any `judge_<name>.csv`. No judge run yet (needs a choice: local model download, or Claude with new spend approval). On the 44 worm labels, Claude relevance: Spearman 0.41 vs keyword 0.30; AUC related-or-better 0.75 vs 0.63; AUC directly relevant 0.68 both.

**2026-12-10, cited answers and paper map**. Answers: local Qwen3-4B default, Claude optional, citations validated and evidence sentence shown; not evaluated for correctness. Local is about 30 s to read the sources plus 0.26 s per token. Map: own t-SNE, 10-NN preserved 0.355 vs PCA 0.052; same-lens neighbours 0.90.

**2026-12-10, security pass** (own code, tested on a database copy). Fixed: parallel requests could overspend the Claude cap (10 went out where 1 should; introduced with streaming that day); no Host check (DNS rebinding); no length limits on inputs; unbounded queue for the local writer; local model obeyed instructions planted in an abstract (a reminder after the sources stops commands); a malformed address crashed the app; NCBI key could appear in saved ingest errors. Clean: SQL and word-search injection, cross-site requests, showcase hiding full lenses, secrets in files and git history. Open: a false claim planted in an abstract is still repeated; no login (localhost only); containers run as root; some packages have published advisories.

# Polymath

A multi-topic science literature assistant (CSE 455 course project). It pulls papers from arXiv, PubMed and bioRxiv, sorts them into topics ("lenses"), ranks a weekly digest, answers questions from its own index, and shows similar work across fields.

Every paper it shows comes from its own index with a real ID, so it cannot invent a citation.

## What it does

- **Weekly digest per lens**, with expandable paper rows and a "why this matched" line
- **Rubric scores** (relevance, novelty, rigor, accessibility) estimated from the abstract
- **Search:** ask a question; word search and a local embedding model together order the matches
- **Cited answers** (experimental): a language model writes a short answer from the top five abstracts, and each citation opens the closest sentence of its source
- **Why are these related?** (experimental): a model explains what two linked papers from different fields share; local answers appear as they are written
- **Paper map:** every paper as a dot, similar abstracts close together, with your search results marked
- **Related fields:** the closest abstract in each other lens (experimental)
- **Saved papers** and a **system page** with ingest status and API spend

Six lenses: C. elegans worm lab, fusion and energy, mathematics, computational biology, space and astronomy, AI safety.

## The AI inside

| Part | Model | Where it runs |
|---|---|---|
| Worm-lens ranking (with a keyword score) | `BAAI/bge-small-en-v1.5` embeddings | local CPU |
| Question search (with word search) | `BAAI/bge-small-en-v1.5` embeddings | local CPU |
| Cited answers (default writer) | `Qwen/Qwen3-4B` | local CPU |
| Cited answers (optional second writer) | Claude | API, capped spend |
| Paper map | t-SNE written in this project, on the embeddings | local CPU |
| Reranker (tested, not used) | `BAAI/bge-reranker-base` | evaluation only |
| Novelty and accessibility estimates | ridge regression trained in this project | local CPU |
| Rubric scores and one-line reasons | Claude | API, run by hand |
| Experimental judge (evaluation only) | `Qwen/Qwen3-4B` | local CPU |

## Results

Our own labels are from one non-expert on small samples, so treat those differences as indications. The public benchmarks are larger and labeled by others.

**Digest ranking, worm lens (47 labels)**

| Ranker | Precision@5 (relevant) | nDCG@10 |
|---|---|---|
| Keyword rules | 0.80 | 0.69 |
| Claude rubric blend | 0.40 | 0.59 |
| Keyword + embeddings (live) | 0.80 | 0.78 |

The embedding hybrid was the best of three candidates on the same labels, so 0.78 is probably optimistic. Only the worm lens has an evaluated ranker; the others use keyword order.

**Local scoring model** (5-fold cross-validation on 541 Claude scores): mean error 0.086 for novelty and 0.085 for accessibility, against 0.098 and 0.122 for guessing the average. Rigor narrowly missed the bar and is not shown. This measures agreement with Claude, not correctness.

**Public benchmarks** (no labels of ours; [BEIR](https://github.com/beir-cellar/beir) SciFact and NFCorpus, nDCG@10):

| Method | SciFact (300 queries) | NFCorpus (323 queries) |
|---|---|---|
| Word search | 0.700 | 0.319 |
| Embeddings | 0.706 | 0.344 |
| **Both combined (what question search uses)** | **0.732** | **0.366** |
| Reranker | 0.730 | 0.347 |

Combining the two beat word search on both, and so did the reranker; the reranker was no better than the simpler combination (level on SciFact, worse on NFCorpus). These test the search methods on health and general science, not the lenses or the weekly digest.

**Reranker and LLM judge on our labels** (37 labels, 4 complete questions): word search did at least as well as the reranker search (precision@5 0.80 vs 0.75), and the model's relevance cut-offs did not hold up. The local judge agreed with the human labels too little to be used: weighted kappa 0.31 with our own prompt and 0.45 on a second attempt with the published [UMBRELA](https://github.com/castorini/umbrela) prompt (bar 0.6).

Rules for each comparison were written before its results: `eval/embedding_plan.md`, `eval/local_scorer_plan.md`, `eval/search/plan.md`, `eval/benchmarks/plan.md`.

**Paper map** (2,784 papers): 36% of each paper's 10 nearest neighbours stay neighbours in 2-D, against 5% for PCA. Cited answers have not been evaluated for correctness.

## Run it

You need Docker Desktop. From the repo root in PowerShell:

```powershell
$env:POLYMATH_BUILD = "full"
```

```powershell
docker compose up -d --build
```

Open `http://localhost:5180`. Leave out the first line for the showcase build (worm lab, fusion, math).

A fresh clone has an empty database. Set up Python and pull papers first:

```powershell
python -m venv backend\.venv
```

```powershell
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
```

```powershell
cd backend; .venv\Scripts\python -m app.ingest --source arxiv; .venv\Scripts\python -m app.ingest --source pubmed --lens worm; .venv\Scripts\python -m app.ingest --source biorxiv; cd ..
```

Without Docker, `demo.cmd` runs the same app (run `npm install` in `frontend\` once). Do not run both at once. The front end alone (`npm run dev` in `frontend\`) shows clearly labeled sample data.

The map is computed once after ingesting: `python -m app.papermap` from `backend\`. The local answer writer needs the Qwen3-4B model (about 8 GB) in the Hugging Face cache.

Claude scoring and Claude answers are optional and cost money: put `ANTHROPIC_API_KEY` in `.env` (copy `.env.example`), then see `python -m app.llm_score --help` from `backend\`.

## How it fits together

```
arXiv / PubMed / bioRxiv -> ingest -> SQLite (text + embeddings)
  -> keyword filter per lens -> ranking -> FastAPI -> React front end
Alongside: Claude scorer, local scorer, evaluation harness
```

```
frontend/   React + TypeScript + Vite + Tailwind
backend/    FastAPI + SQLite: ingest, ranking, search, scoring
lenses/     one config file per topic
eval/       labels, plans and evaluation scripts
```

## Not built

Scheduled ingest (papers are pulled by hand), learning from read/save/skip feedback, a comparison against general chatbots, a check of whether cited answers are faithful, and voice.

## License

TBD

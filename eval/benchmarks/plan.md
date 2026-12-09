# Evaluation without our own labels (written 2026-12-07, before any of these runs)

The user is not an expert in these topics and has stopped labeling. Two substitutes, neither of which
needs a label from us.

Systems, built from the app's own parts:
- **words**: SQLite FTS5 BM25, title weight 4, abstract 1, the app's query cleaning.
- **embeddings**: `bge-small-en-v1.5` cosine similarity.
- **fused**: reciprocal rank fusion (k=60) of the two.
- **reranked**: the app's model search: top 16 by embeddings plus top 10 by words, ordered by
  `bge-reranker-base`.

## A. Public benchmarks (BEIR copies; need a download)
SciFact, NFCorpus, TREC-COVID, test split. Measures: nDCG@10 (primary), precision@5, recall@10, with a
95% bootstrap interval over queries for each system's difference from **words**. A system counts as
better only if that interval excludes zero. Unjudged documents count as not relevant.

LLM judge, TREC-COVID only (it has graded 0/1/2 human judgments, including explicit zeros): a random
sample of 40 judged pairs per grade (seed 455), both prompts (ours and UMBRELA's), Qwen3-4B, UMBRELA
mapping as in `../search/plan.md`. Quadratic-weighted kappa, usable at 0.6 or more. The sample is
balanced by grade, so its kappa does not describe the natural mix of grades.

## B. Known-item check on our own lenses (no download)
Each paper's title is the query, and the search is over abstracts only, within that lens. Success is
finding the paper the title came from. Up to 50 papers per lens (seed 455), repeated titles dropped.
Measures: found first, found in top 5, MRR@10.

What B does not show: whether results are useful to a reader, or anything about the weekly digest.
Titles share words with their abstracts, so it is an easy task that favors word matching. It checks that
search works in every lens, including those with no public benchmark.

## C. Keeping the reranker (written 2026-12-09, before computing it)

Added after seeing A. One candidate only, **blended**: reciprocal rank fusion (k=60) of the **fused**
ranking and the **reranked** top 10, from the saved rankings. It replaces plain fusion in the app only
if its nDCG@10 beats **fused** on at least one of SciFact and NFCorpus (95% interval above zero) and is
not clearly worse on the other. The same queries chose the question, so a pass is mildly optimistic.

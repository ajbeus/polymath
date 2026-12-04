# Polymath: class presentation notes

## The one-sentence pitch
A literature assistant that pulls new papers from arXiv, PubMed and bioRxiv and ranks them for different research topics ("lenses").

## How it works
1. **Ingest:** About 2,480 real papers stored in SQLite.
2. **Filter:** keyword rules per lens (the worm lens uses a custom C. elegans odor parser). Retraction notices are excluded.
3. **Rank (worm lens):** keyword score combined with a local embedding model (`bge-small`), merged by reciprocal rank fusion. Runs on a laptop CPU.
4. **Explain:** for scored papers, Claude estimates relevance, novelty, rigor and accessibility from the abstract. Shown, not used for order.
5. **Deploy:** two Docker containers, one command.

## Result worth showing
47 human labels, worm lens:

| Ranker | Strict P@5 | nDCG@10 |
|---|---|---|
| Keyword only | 0.80 | 0.69 |
| Claude rubric blend (earlier run) | 0.40 | 0.59 |
| bge-small embeddings only | 0.40 | 0.77 |
| SPECTER2 embeddings only | 0.40 | 0.67 |
| **Keyword + bge-small hybrid** | **0.80** | **0.78** |

Takeaway: the big LLM did not beat keywords; a small local model *combined* with keywords did. We measured instead of assuming. The rule for switching was written before the results (`eval/embedding_plan.md`).

## Say these limits out loud
- One lens, 47 labels from one non-expert.
- Three candidates were compared on the same labels, so the winner's score is probably optimistic.
- One paper moves a top-5 score by 0.20.
- No model has been trained yet; these are pretrained models.
- Cross-lens links measure similar wording and have not been evaluated.
- Claude's rubric scores come from abstracts only.

## Demo script (about 3 minutes)
Demo the worm lens. The percentage ring is the keyword score, so it is not in descending order under the hybrid ranker. The fusion lens currently lets in unrelated math papers, so skip its panel.

1. Start: `docker compose up -d` and open http://localhost:5180
2. Worm lens: digest, score tooltip, rubric bars and the "Claude:" sentence (only on papers Claude has scored; newer ones show "n/a").
3. Ask: "Which volatile compounds attract C. elegans?" (keyword search, not embeddings yet).
4. "Similar work in other fields" panel.
5. System page: sources and Claude spend.

## Next
Label more papers, train a relevance classifier on the embeddings, semantic search for Ask, evaluate the other lenses, larger models on a GPU.

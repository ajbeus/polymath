# Polymath: class presentation notes

## The one-sentence pitch
A literature assistant that pulls new papers from arXiv, PubMed and bioRxiv and ranks them for different research topics ("lenses").

## How it works
1. **Ingest:** About 2,480 real papers stored in SQLite.
2. **Filter:** keyword rules per lens (the worm lens uses a custom C. elegans odor parser). Retraction notices are excluded.
3. **Rank (worm lens):** keyword score combined with a local embedding model (`bge-small`), merged by reciprocal rank fusion. Runs on a laptop CPU.
4. **Explain:** Claude estimates relevance, novelty, rigor and accessibility from the abstract. Shown, not used for order.
5. **Our own model:** a small model trained on 541 of those scores estimates novelty and accessibility for new papers at no cost (marked `~`).
6. **Search:** a local model judges each candidate's relevance to your question.
7. **Deploy:** two Docker containers, one command.

## The trained model (5-fold cross-validation, agreement with Claude)
| Score | Error | Guessing the average | Shown? |
|---|---|---|---|
| Novelty | 0.086 | 0.098 | yes |
| Accessibility | 0.085 | 0.122 | yes |
| Rigor | 0.082 | 0.091 | no, just short of the 10% improvement required |

This measures how well it copies Claude, not whether either is right.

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
- Only the small scoring model was trained here; the embedding and search models are pretrained.
- Search relevance has not been evaluated.
- Cross-lens links measure similar wording and have not been evaluated.
- Claude's rubric scores come from abstracts only.

## Demo script (about 3 minutes)
Lead with the worm lens, the only one with an evaluated ranker. The ring is the keyword score, so it is not in descending order there.

1. Start: `docker compose up -d`, open http://localhost:5180, wait about 30 seconds for the models to load.
2. Worm lens: click a title to expand it; show the scores and the "Claude:" sentence.
3. Search "Which volatile compounds attract C. elegans?", then "recipes for sourdough bread" (it finds nothing). Each search takes several seconds.
4. "Related fields" tab (experimental).
5. System page: sources and Claude spend.

## Next
Label more papers, evaluate search and the other lenses, try an open language model as scorer on a GPU.

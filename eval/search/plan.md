# Search and judge validation (written 2026-12-04, before any label or judge output was seen)

Pool: 12 questions, two per lens (changed from 10 unbalanced ones the same day, before any human label
existed and without looking at judge output). Only fully labeled questions are scored. For each: the top 5 of word search, the top 5 of the relevance-model search, and
2 candidates the model scored low. Labeled blind (no system, score or order shown):
2 = answers or is directly about the question, 1 = related, 0 = not relevant.

Reported against human labels only:
- Search: mean precision@5 (relevant = 2, and relevant-or-related), word search vs relevance-model search.
  Missing result slots count as not relevant.
- Reranker cut-offs: share of papers rated >= 0.5 and 0.1-0.5 that a human marked relevant or related.
- Any LLM judge: Cohen's kappa (quadratic weights) and exact agreement with the human labels.
  A judge is usable for unlabeled items only if weighted kappa is at least 0.6.

Limits: questions written by the assistant, one non-expert labeler, small sample. Judges see only the
question, title and abstract, and must not be the model being evaluated.

## Second judge attempt (written 2026-12-07, before running it)

Added after the first judge (own prompt, weighted kappa 0.31) failed, so this is a second try on the
same labels and must be reported as one.

- Prompt: UMBRELA's `qrel_zeroshot_bing`, unchanged (github.com/castorini/umbrela, Apache-2.0).
  Query = the question; passage = title and abstract. Same local model, Qwen3-4B, greedy generation.
- Grades 0-3 map to ours as 3 -> 2, 2 -> 2, 1 -> 1, 0 -> 0. Output with no "##final score" is left
  unlabeled and counted.
- Measure and bar are unchanged: quadratic-weighted kappa, usable only at 0.6 or more.
- Extra, exploratory: precision@5 of both searches computed from the judge's grades, to see whether it
  puts the two systems in the same order as the human labels.
- No further prompt, mapping or model changes will be chosen from these results on this laptop. A larger
  model on other hardware would be a third, separately reported attempt.

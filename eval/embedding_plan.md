# Embedding ranker experiment (rule written 2026-12-04, before any result was seen)

Candidates, ranked among papers that pass the lens filter, judged on human labels in worm/pool.csv:
1. keyword (current digest order, baseline)
2. BAAI/bge-small-en-v1.5, cosine similarity to the lens description
3. allenai/specter2_base, same (a text query is outside its paper-to-paper design)
4. hybrid: reciprocal rank fusion (k=60) of 1 and 2

Rule: a candidate replaces the keyword order only if nDCG@10 is higher AND strict P@5 is not lower.
If several qualify, take the highest nDCG@10.

Limits: one lens, ~47 labels from one non-expert, and picking the best of three candidates on the same
labels flatters the winner. Query text is fixed from the lens config and is not tuned.

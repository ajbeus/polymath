# Local rubric scorer (rule written 2026-12-04, before any result was seen)

A ridge regression on bge-small embeddings, trained to imitate Claude's rubric scores.
Evaluated by 5-fold cross-validation grouped by paper; regularisation chosen inside the training folds.
Baseline: predict the training average for that lens.

A criterion's predictions are shown in the app only if, on held-out papers,
mean absolute error is at least 10% lower than the baseline AND Spearman correlation is at least 0.4.

This measures agreement with Claude, not correctness. Relevance is evaluated but never replaces the
keyword score. Predictions never affect paper order.

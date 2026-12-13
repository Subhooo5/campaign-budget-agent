# Model choice (samples only, 2026-12-13)

Gates: (1) directive extraction matches the hand labels in data/evidence/question_labels.json; (2) every model-written
rationale and finding passes the number check; (3) no scored column regresses against the naive baseline.

| model | gate 1 (dev, 30 sentences) | gate 2 (37 rows) | gate 3 | creative presence (dev) | creative ad id (dev) |
|---|---|---|---|---|---|
| claude-haiku-5-5 | 30/30 | 37/37 | pass | 27/29 | 2/4 |
| claude-sonnet-5-5 | 30/30 | 37/37 | pass | 29/29 | 3/4 |

First pass (before tightening three kind definitions in prompts/question_system.md): Haiku 28/30, Sonnet 27/30 on gate 1.

Ledger totals for the final sample run of each model (every call that produced the rows, cached replays at their recorded cost):

| model | calls | retried attempts | input tokens | output tokens | cache-read tokens | recorded cost |
|---|---|---|---|---|---|---|
| haiku | 153 | 0 | 245,192 | 52,376 | 156,580 | $0.0553 |
| sonnet | 153 | 0 | 227,681 | 42,453 | 157,574 | $0.9699 |

Chosen: claude-haiku-5-5, the cheaper model that passes all three gates. Trade-off: Sonnet produced a creative
recommendation for two more dev samples.

## Final run model (user decision, 2026-12-13): claude-opus-5-5

The submitted output.csv will be produced by Opus, overriding the cheapest-passing rule above. Not run yet: no model
calls are made until Phase 4 is complete.

| model | gate 1 | gate 2 | gate 3 | estimated full-run cost | estimated wall time |
|---|---|---|---|---|---|
| claude-opus-5-5 | pending | pending | pending | about $10 (range $7–15) | about 10 minutes |

Estimate basis: the final Haiku run's recorded tokens (1.11M input, 0.29M output, 1.21M cache-read, 14K cache-write)
at Opus 5.5 prices ($4 / $20 per million, cache reads $0.20, writes $5): $10.55 at equal token counts. Lower if Opus
needs fewer writer retries (Haiku retried 275 of 500 rows; Sonnet retried 5 of 37 samples), higher by up to 1.35x if
its tokenizer counts more tokens for the same text.


# Token usage and cost report

Run: the final full run that produced the submitted `output.csv` (ledger `analysis/reports/usage_ledger_final.json`), 500 scored requests. Provider: Anthropic (Claude API).

Every API attempt is recorded, including attempts that failed validation and were retried. Calls served from the recorded-response cache are counted separately and carry the usage and cost of the original paid call. Decisions are made by code; the model describes media, parses sentences no template covers, reads placement notes and writes prose.

The run was resumed twice: the first live invocation stopped when the API account's credit balance ran out, and a later invocation re-wrote the few rows whose plans changed after three bug fixes. Every call that completed was cached, so in the final invocation most calls appear as replays; their usage and cost are the original paid call's, including failed attempts. The two requests rejected for the credit balance returned no tokens and are not in this ledger.

### Run that produced output.csv

| model | logical calls | API attempts | failed attempts | replayed from cache | input tokens | output tokens | cache-read tokens | cache-write tokens | total tokens | est. cost (USD) |
|---|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 683 | 709 | 26 | 705 | 811,684 | 204,974 | 917,103 | 41,980 | 1,975,741 | 7.7395 |
| **total** | 683 | 709 | 26 | 705 | 811,684 | 204,974 | 917,103 | 41,980 | 1,975,741 | 7.7395 |

| metric | value |
|---|---|
| total tokens (input + output + cache read + cache write) | 1,975,741 |
| average tokens per request | 3,951.5 |
| estimated total cost | $7.7395 |
| estimated cost per request | $0.01548 |

### By stage

| stage | logical calls | API attempts | failed attempts | est. cost (USD) |
|---|---|---|---|---|
| media | 88 | 88 | 0 | 1.0930 |
| question | 44 | 50 | 6 | 0.4504 |
| requirement | 51 | 52 | 1 | 0.0932 |
| writer | 500 | 519 | 19 | 6.1030 |

## Evaluator

The evaluator's sampled prose judge makes its own calls (label `evaluator:`). They are reported here only and are excluded from the totals above.

### Evaluator model-judge pass (separate; not part of the run that produced output.csv)

| model | logical calls | API attempts | failed attempts | replayed from cache | input tokens | output tokens | cache-read tokens | cache-write tokens | total tokens | est. cost (USD) |
|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 60 | 60 | 0 | 60 | 62,214 | 4,359 | 34,692 | 588 | 101,853 | 0.0088 |
| **total** | 60 | 60 | 0 | 60 | 62,214 | 4,359 | 34,692 | 588 | 101,853 | 0.0088 |


## Prices

Anthropic pricing page, https://platform.claude.com/docs/en/about-claude/pricing, fetched 2026-12-13 (no last-updated date shown). USD per million tokens: Opus 5.5 $4 input / $20 output / $0.20 cache read / $5 5-minute cache write; Sonnet 5.5 $2 / $10 / $0.10 / $2.50; Haiku 5.5 (prompts up to 100K tokens) $0.10 / $0.50 / $0.01 / $0.125. Every prompt in these runs is far below 100K tokens.


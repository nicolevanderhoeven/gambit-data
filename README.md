# gambit-data

Private recordings for the Observability Gambit talk (Open Source Summit Japan, 7 Dec 2026).
Code lives in the public repo sonalgaud12/Observability-Gambit; this repo holds only run data.

Each run is a **release** with one archive attached. An archive holds:

- `data/traces/traces.jsonl`: raw OTLP spans, including prompt and answer content. Refill any backend with `make replay`.
- `data/moves.jsonl`, `data/games.jsonl`: the dataset for `gambit analyze` and `gambit serve`.
- `out/`: the analysis report and model from that run.

Keep this repo **private**: the trace files contain full prompts and model answers.

| Release | Model | Games | Date |
|---|---|---|---|
| pilot-1 | Claude Haiku 4.5 (`claude-haiku-4-5-20251001`) | 5 | 2026-11-10 |
| pilot-2 | OpenAI `gpt-5.4-mini` | 5 | 2026-11-10 |
| real-1-claude-haiku-4-5 | Claude Haiku 4.5 (`claude-haiku-4-5-20251001`) | 200 | 2026-11-11 |
| real-1-gpt-5.4-mini | OpenAI `gpt-5.4-mini` | 200 | 2026-11-11 |
| real-1-claude-sonnet-5-5 | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | 200 | 2026-11-11/12 |
| real-1-claude-haiku-5-5 | Claude Haiku 5.5 (`claude-haiku-5-5`) | 200 | 2026-11-11 |
| real-1-qwen3-14b-awq | Qwen3-14B-AWQ (vLLM, thinking off) | 200 | 2026-11-11 |
| real-2-claude-haiku-5-5 | Claude Haiku 5.5 (`claude-haiku-5-5`, native client, `--effort medium`, visible thinking captured) | 200 | 2026-11-22/23 |
| real-2-gpt-5.4-mini | OpenAI `gpt-5.4-mini` (Responses client, `--effort low`, reasoning summaries captured) | 200 | 2026-11-23 |

The real-2 archives (same layout) hold the first runs with model reasoning captured (`gen_ai.usage.reasoning.output_tokens` and the reasoning text). They hold the 200 games' spans only; logs and metrics are not included.

Run notes are in `runs/`. To fetch an archive: `gh release download <tag> --repo nicolevanderhoeven/gambit-data`.

## Results

The analysis of the real-1 runs (200 games each for Claude Haiku 4.5, gpt-5.4-mini, Claude Sonnet 5.5 and Claude Haiku 5.5) is in [`results/real-1/`](results/real-1/):

- [`report.md`](results/real-1/report.md): findings, method, costs, caveats and recommendations.
- [`clickhouse-results.txt`](results/real-1/clickhouse-results.txt): output of the SQL correlation queries.
- [`stratified-auc.txt`](results/real-1/stratified-auc.txt), [`stratified-auc-per-move.txt`](results/real-1/stratified-auc-per-move.txt): blunder-prediction AUC with move number matched.

In short: trace features predict blunders only for the models that think before answering (matched AUC 0.60 to 0.66); for Haiku 4.5 and gpt-5.4-mini they add nothing beyond move number.

The follow-up, [`results/difficulty-real-1/`](results/difficulty-real-1/), adds Stockfish position difficulty as a control and stratifier (no new model calls): difficulty alone predicts a blunder at AUC about 0.78, and for Sonnet 5.5 and Haiku 5.5 the trace signal shrinks but survives (matched latency AUC 0.65 and 0.60, +0.02 to +0.03 held-out AUC over position + difficulty).

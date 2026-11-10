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

Run notes are in `runs/`. To fetch an archive: `gh release download <tag> --repo nicolevanderhoeven/gambit-data`.

# Position difficulty as a control for "can traces predict a blunder?" (real-1 follow-up)

Follow-up to [`results/real-1/`](../real-1/), run 2026-11-12. It asks whether the trace signal found in real-1 (latency and token counts predicting a blunder) survives once Stockfish's own measure of position difficulty is controlled for. No model or API calls; only local Stockfish 15.1 over the 9,935 unique contested positions in the real-1 recordings (four API models plus Qwen3-14B).

Headline (matched on move number; full table and caveats in [`report.md`](report.md)):

| | Haiku 4.5 | gpt-5.4-mini | Sonnet 5.5 | Haiku 5.5 | Qwen3-14B |
|---|---|---|---|---|---|
| Latency AUC, matched on move number | 0.441 | 0.516 | 0.667 | 0.618 | 0.599 |
| ... also matched on difficulty | 0.447 | 0.490 | 0.646 | 0.604 | 0.591 |
| Held-out AUC gain of trace features over position + difficulty | -0.001 | +0.004 | +0.024 | +0.028 | +0.011 |
| Difficulty-only held-out AUC | 0.786 | 0.782 | 0.787 | 0.765 | n/a in this table, see `logistic_oof_auc.csv` |

Position difficulty is the strongest single predictor of a blunder (AUC about 0.77 to 0.79). For the thinking models (Sonnet 5.5, Haiku 5.5) latency and output tokens still carry a smaller signal on top of it; for Haiku 4.5 and gpt-5.4-mini there is none. Observational only.

## Files

- `report.md`: findings, method, caveats, reproduction. `analysis_tables.md`: every table behind it.
- `difficulty_by_position.csv`: one row per unique FEN with all difficulty measures.
- `logistic_oof_auc.csv`, `stratified_auc.csv`: cross-validated AUCs for the six feature sets, and move/difficulty-matched AUCs.
- `raw/difficulty_raw.jsonl.gz`: raw per-position Stockfish output (2 MB, so kept in git rather than a release).
- `code/`: `Dockerfile`, `uniq.py`, `difficulty.py`, `build_table.py`, `analysis.py`.

## Inputs and rerun

Inputs are each real-1 run's `data/moves.jsonl` (in the real-1 release archives: `gh release download real-1-<model> --repo nicolevanderhoeven/gambit-data`), unpacked as `<root>/og-real-runs/<model>/data/moves.jsonl` and `<root>/og-qwen-runs/qwen3-14b-awq/data/moves.jsonl`. The scripts were written against the original working directory and hardcode that root (`R` in `code/uniq.py` and `code/analysis.py`; `analysis.py` expects it mounted at `/data`); edit `R` to your unpack location. See "Reproduce" in `report.md` for the commands:

```
docker build -t og-difficulty-sf code/
python3 code/uniq.py
docker run --rm -v $PWD:/w og-difficulty-sf python difficulty.py out/fens_contested.txt out/difficulty_raw.jsonl 4
python3 code/build_table.py out/difficulty_raw.jsonl out/difficulty_table.csv
docker run --rm -v $PWD:/w -v <root>:/data:ro og-difficulty-sf python analysis.py out/difficulty_table.csv out/res 200
```

The `report.md` text mentions the original local paths; they are provenance only.

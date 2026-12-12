# Paper v1: one frozen set of numbers

Every number the Observability Gambit paper (arXiv v1) quotes, rebuilt by one script from public data only. The results used to sit in about a dozen reports, and a few of them disagreed. This folder picks one definition for each number, states it, and lists the earlier numbers that change ([`changes.md`](changes.md)).

- [`paper_numbers.csv`](paper_numbers.csv): one row per number. It gives the value, its 95% interval, n moves, n blunders, the pool (14 or 9 OG settings, 43 Kaggle models, Lichess humans, the judge sample), the matching, and the length measure where one applies.
- [`paper_numbers.md`](paper_numbers.md): the same table rendered for reading.
- [`changes.md`](changes.md): the definitions chosen where reports disagreed, each earlier number that changes, and the Opus 5.5 0.666 against 0.70 question.
- `code/`: the script and its modules. `raw/`: the judge scores this folder adds (numbers only).

## Run it

From the repository root:

```sh
uv run --python 3.12 --with pandas==3.1.2,pyarrow==26.0.1,scikit-learn==1.9.1,scipy==1.18.1,numpy==2.2.4 python results/paper-v1/code/run.py
```

The run writes intermediate files to `results/paper-v1/work/` (git ignores it) and then rewrites `paper_numbers.csv` and `paper_numbers.md`. Finished steps are reused; pass `--fresh` to start again. `--boot` sets the bootstrap reps (default 200, as in every earlier report). `--nproc` sets the worker count for the pooled step (default 4). On an 8-core laptop the full run takes about 45 minutes, most of it in the Lichess and Kaggle steps. Results do not depend on the machine: every random draw is seeded. Keep the pinned versions: scikit-learn 1.10 removed the `penalty` argument that the Lichess script's odds-ratio model uses.

Offline checks (the estimator test skips unless the libraries above are installed): `python3 -m unittest discover -s tests`.

## Inputs (all public)

| Study | Files | Also published as |
|---|---|---|
| Observability Gambit (OG): 14 settings, 2,200 games | `hf/moves/real-{1,2,3}.parquet`, `hf/games/`, `hf/positions/difficulty.parquet` | [nicolevdh/observability-gambit](https://huggingface.co/datasets/nicolevdh/observability-gambit) (`hf-v1`) |
| Kaggle Game Arena replication: 43 models | `results/kaggle-replication/raw/kaggle_{moves,positions}.csv.gz` | [nicolevdh/kaggle-game-arena-chess-graded](https://huggingface.co/datasets/nicolevdh/kaggle-game-arena-chess-graded) |
| Lichess human baseline | `results/lichess-human-baseline/raw/lichess_{moves,positions}.csv.gz` | (Lichess database, CC0) |
| LLM judges on 2,002 OG moves | `results/paper-v1/raw/judge_{moves,scores}.csv.gz` | new in this folder |

`raw/judge_moves.csv.gz` lists the 2,002 judged moves: trace id, setting, game, ply, move number, Stockfish grade, centipawn loss, the sampling weight, and the session length in tokens. It also marks the 200-move follow-up subset. The trace ids join to the Hugging Face `moves` table. `raw/judge_scores.csv.gz` holds one row per judge answer from Claude Sonnet 5.5, Claude Haiku 5.5 and GPT-6 Luna: question, read (`A0` is the main run; `A_r1` to `A_r3` repeat the same call; `B_r1` is the session with the agent's reasoning removed; `low_`, `none_` and `high_` are other judge efforts), the 0/1/2 level, and P(pass). No prompts, reasoning text or judge explanations are included.

## How each study is computed

The per-setting and per-model numbers come from the **existing scripts, run unchanged**:

- OG and Kaggle: `results/kaggle-replication/code/analysis.py`. For OG, each setting is one "model". `code/prepare.py` rebuilds the script's input format from the Hugging Face parquet files.
- Lichess: `results/lichess-human-baseline/code/analysis.py`, on its input format rebuilt from `raw/`.

`code/prepare.py` unpacks the packed CSVs that this repo keeps back into the JSON-lines and difficulty-table files that the VM jobs fed those scripts. The packed difficulty measures were rounded to 4 decimals, so a few Kaggle and Lichess AUCs differ from the VM runs by up to about 0.0002. Every OG per-setting point estimate is unchanged.

The pooled numbers (`code/pooled.py`) and the judge numbers (`code/judges.py`) use the same definitions as the reports they replace. The AUC, the pooled matched AUC, the bootstrap, the binning and the out-of-fold model are imported from `code/estimators.py`. That file is a verbatim copy of the functions in the Kaggle and Lichess scripts, and `tests/test_paper_v1.py` fails if its outputs differ from the originals' (it needs numpy, scipy, scikit-learn and pandas; without them it skips).

## Definitions

- **Contested move:** \|eval before\| ≤ 400 cp at depth 14. **Blunder:** a win-chance drop of 0.3 or more (Lichess scale, Stockfish 15.1, depth 14).
- **Difficulty index:** per setting, model or Lichess cell (rating band × speed), the out-of-fold logistic blunder risk from nine Stockfish measures. The folds are 5, grouped by game, with 5 repeats.
- **Matched AUC** (the headline telemetry measure): AUC within strata of 11 move-number bins × difficulty-index tertiles, nested inside each setting or model. Strata are pooled, weighted by blunder × non-blunder pairs, and strata with fewer than 5 of either class are dropped. "Matched on move number only" drops the tertiles. "Unmatched" scores within each setting or model only.
- **Pools:** "OG, 14 settings" pools every setting. "OG, 9 settings" pools the real-2 and real-3 settings that recorded reasoning tokens (the explorer Page's pool: 16,762 contested moves, 2,228 blunders, 1,200 games). OG reasoning-token rows always use the 9 settings, because real-1 recorded none. Every row names its pool.
- **Difficulty bands:** easy, medium and hard are the three tertiles of the difficulty index. "5 / 10 bands" replaces the tertiles with quintiles or deciles. **Game stage:** opening is full moves 1–15, middlegame 16–40, endgame 41 and later.
- **Held-out gain:** grouped 5-fold out-of-fold AUC of position + difficulty + telemetry, minus position + difficulty, with a paired game bootstrap. The telemetry set is what the study recorded. For OG and Kaggle that is log latency, time to first token (Kaggle only), log output, reasoning and input tokens, number of calls and the length-cap flag. For Lichess it is log time spent.
- **Judges:** the alarm is 1 − P(pass). The contrast is blunder against best/good moves on the 2,002-move sample (672 blunders, 630 best/good; complete cases per judge and question). **Length-matched** means within quintiles of **session tokens**. That one length measure is used for every judge row here. **Recall at 10% false flags** is the best recall of blunders with at most 10% of best/good moves flagged. Judge intervals resample games within setting, with 1,000 reps for the main table and 2,000 for the 200-move follow-ups, as in those reports.
- **Intervals:** 95% percentile intervals from resampling whole games, seeded.

## What is not here

- Judges other than Claude Sonnet 5.5, Claude Haiku 5.5 and GPT-6 Luna. Adding another judge's scores to `raw/judge_scores.csv.gz` adds its rows; the code needs no change.
- The in-sample alert-budget table, the "erasure at high effort" spread table, and the self-relative latency spike detector are not frozen here. The paper needs them held out and with intervals (new analysis). The within-position test needs new data.

# Combined monitors: context, difficulty, telemetry and an LLM judge on the same moves

**Status: pre-registration.** This file fixes the models, the sample, the contrasts and the metrics before the analysis is run. Results will be added below the line in a later commit; nothing above that line will change once results exist.

**This is a re-analysis of existing data.** It makes no new model calls. Every input is already in this repository: the Observability Gambit moves in `hf/` (published as [nicolevdh/observability-gambit](https://huggingface.co/datasets/nicolevdh/observability-gambit)) and the judge scores in `results/paper-v1/raw/`.

## The question

The explorer Page's step-up chart (paper-v1 rows `og9.stepup.*`) combines context (the position's own facts), Stockfish's difficulty rating of the position, and telemetry (latency, reasoning tokens) in a held-out logistic model. All three together predict blunders best. Stockfish's grade of the move itself cannot be a predictor, because it defines the blunder label.

An evaluation that a production agent could have is an LLM judge that grades the agent's answer from its session. On the 2,002-move judge sample (paper-v1 Table 6: blunders against best or good moves), Claude Sonnet 5.5's alarm reaches AUC 0.908, against 0.544 for session length once matched. The step-up and the judge results used different samples and contrasts, so the combination has never been measured.

This analysis measures context, difficulty, telemetry and the judge **on the same moves and the same contrast**, and shows what each step adds.

## Sample and contrasts

- **Moves:** the 2,002-move judge sample in `results/paper-v1/raw/judge_moves.csv.gz` (14 settings, 143 moves per setting, at most 2 per game, 1,370 games). Every move is contested (|eval before| ≤ 400 cp).
- **Primary contrast:** blunder (672) against best or good (630), as in paper-v1 Table 6. Inaccuracies and mistakes are left out.
- **Secondary contrast:** blunder against every non-blunder in the sample (672 against 1,330). The sample over-represents blunders, mistakes and inaccuracies, so this contrast is also reported with the AUC weighted by the sample's `stratum_weight` (a weighted Mann-Whitney AUC of the same held-out predictions; the models are fitted unweighted).
- **Complete cases:** for each judge and question, the moves that judge's answer could be parsed for. All six models for that judge are fitted and scored on the same moves, so every comparison is paired.

## Features (paper-v1 definitions, reused unchanged)

All features are computed on the full OG data (29,644 contested moves, 14 settings) exactly as paper-v1 does (`results/paper-v1/code/pooled.py`: `load_og`, `prep`, `step_up`), then joined to the judge sample by trace id.

- **Context (C):** move number, log legal-move count, in check, material balance (the step-up's position features).
- **Difficulty (D):** the difficulty index: per setting, the out-of-fold logistic blunder risk from the nine Stockfish position measures (5 folds grouped by game, 5 repeats). It rates the position, not the move played.
- **Telemetry (T):** log latency and log reasoning tokens, each z-scored within setting (the step-up's telemetry). real-1 recorded no reasoning tokens, so its reasoning feature is 0 for every move.
- **Judge (J):** the alarm 1 − P(pass), read `A0` (one read), for one judge and one question. Judges: Claude Sonnet 5.5, Claude Haiku 5.5, GPT-6 Luna. Questions: the standard (`outcome`) question and the custom (`strong_move`) question, each analysed separately.

## Models (pre-registered list)

Six nested logistic models, fitted per judge and question:

| # | Model | Features |
|---|---|---|
| 1 | context | C |
| 2 | context + difficulty | C, D |
| 3 | context + difficulty + telemetry | C, D, T |
| 4 | judge alone | J |
| 5 | judge + context + difficulty | J, C, D |
| 6 | all | J, C, D, T |

Fitting: the paper-v1 estimator (`results/paper-v1/code/estimators.py`: `oof`, `fit_pred`): logistic regression, features standardized on the training fold, C = 1, balanced class weights. Predictions are out of fold: 5 folds grouped by game (a game never spans training and test), 5 repeats with seeds 100 to 104, predictions averaged over repeats. The label is the contrast's blunder flag.

## Metrics

- **Held-out AUC** of each model's out-of-fold prediction.
- **Recall at 10% false flags:** the best recall of blunders with at most 10% of the contrast's non-blunders flagged, over all thresholds of the prediction (paper-v1's `rec10`).
- **Increments** (paired, on the same moves and the same bootstrap draws), in AUC and in recall at 10% false flags:
  - difficulty adds to context: 2 − 1
  - telemetry adds to context + difficulty: 3 − 2
  - the judge alone against context + difficulty + telemetry: 4 − 3
  - context + difficulty add to the judge: 5 − 4
  - telemetry adds to judge + context + difficulty: 6 − 5
  - the judge adds to context + difficulty + telemetry: 6 − 3
- **95% intervals:** percentile intervals from 2,000 resamples of whole games (cluster = setting + game), stratified by setting, seed 20261212, as in paper-v1's judge table. The out-of-fold predictions are held fixed across resamples (as in the step-up). An increment's interval comes from the same draws as both of its models.

## Headline

The headline table is Claude Sonnet 5.5, standard (`outcome`) question, primary contrast: each model's AUC and recall at 10% false flags, and each increment with its interval. Every other judge, question and contrast is reported in full in the same format. No judge, question or model is dropped after seeing results.

## Secondary: averaging judge reads (200-move follow-up subset)

Repeat reads exist only for the 200-move follow-up subset (100 blunders, 100 best/good). There, the six models are repeated with the judge feature replaced by the mean P(pass) over the available `A` reads (`A0`, `A_r1` to `A_r3`; four reads for GPT-6 Luna and Claude Haiku 5.5, three or four for Claude Sonnet 5.5), and, for comparison on the same 200 moves, with the single read `A0`. Primary contrast only. This subset is small, so its intervals will be wide; it is reported as a check on single-read noise, not as a headline.

## What would change the reading

There is no pass threshold. An increment is called a gain when its 95% interval lies above 0, a loss when it lies below 0, and no detectable change otherwise.

## Run it

From the repository root:

```sh
uv run --python 3.12 --with pandas==3.1.2,pyarrow==26.0.1,scikit-learn==1.9.1,scipy==1.18.1,numpy==2.2.4 python results/combined-monitors/code/run.py
```

---

*Results will be added below this line.*

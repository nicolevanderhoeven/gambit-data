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

## Results

Run as pre-registered (the pre-registration above was committed before the analysis ran, in `cd509b8`), with no departures. Full tables for every judge, question, contrast and sample: [`combined_monitors.md`](combined_monitors.md) (rendered) and [`combined_monitors.csv`](combined_monitors.csv) (every value and interval, 4 decimals).

### Headline: Claude Sonnet 5.5, standard (outcome) question, blunder vs best/good

667 blunders, 630 best/good moves, 1,045 games (the moves Sonnet's answer could be parsed for).

| # | model | held-out AUC | recall at 10% false flags |
|---|---|---|---|
| 1 | context | 0.703 [0.674, 0.730] | 0.258 [0.204, 0.304] |
| 2 | context + difficulty | 0.791 [0.766, 0.816] | 0.354 [0.289, 0.431] |
| 3 | context + difficulty + telemetry | 0.797 [0.772, 0.820] | 0.315 [0.263, 0.410] |
| 4 | judge alone | 0.904 [0.888, 0.919] | 0.748 [0.704, 0.782] |
| 5 | judge + context + difficulty | 0.934 [0.922, 0.946] | 0.805 [0.769, 0.851] |
| 6 | all | 0.934 [0.921, 0.946] | 0.799 [0.765, 0.850] |

| step | what it adds | Δ AUC | Δ recall at 10% false flags | reading |
|---|---|---|---|---|
| 2 − 1 | difficulty adds to context | +0.089 [+0.065, +0.114] | +0.096 [+0.032, +0.181] | gain |
| 3 − 2 | telemetry adds to context + difficulty | +0.006 [−0.001, +0.013] | −0.039 [−0.077, +0.015] | no detectable change |
| 4 − 3 | judge alone vs context + difficulty + telemetry | +0.106 [+0.081, +0.133] | +0.433 [+0.327, +0.494] | gain |
| 5 − 4 | context + difficulty add to the judge | +0.031 [+0.020, +0.042] | +0.057 [+0.026, +0.100] | gain |
| 6 − 5 | telemetry adds to judge + context + difficulty | −0.001 [−0.001, −0.000] | −0.006 [−0.020, +0.006] | AUC: a loss of under 0.002 |
| 6 − 3 | judge adds to context + difficulty + telemetry | +0.136 [+0.117, +0.157] | +0.484 [+0.399, +0.536] | gain |

The 6 − 5 interval in the CSV is [−0.0013, −0.0001].

### Every judge and question, blunder vs best/good (held-out AUC)

Models 1 to 3 do not use the judge; on the full sample they are context 0.703 [0.673, 0.732], + difficulty 0.792 [0.769, 0.815], + telemetry 0.797 [0.774, 0.820] (Sonnet's rows differ in the third decimal because a few of its answers could not be parsed).

| judge, question | 4 judge alone | 5 judge + context + difficulty | 6 all | 4 − 3 | 5 − 4 | 6 − 5 | 6 − 3 |
|---|---|---|---|---|---|---|---|
| Claude Sonnet 5.5, outcome | 0.904 [0.888, 0.919] | 0.934 [0.922, 0.946] | 0.934 [0.921, 0.946] | +0.106 [+0.081, +0.133] | +0.031 [+0.020, +0.042] | −0.001 [−0.001, −0.000] | +0.136 [+0.117, +0.157] |
| Claude Sonnet 5.5, strong_move | 0.904 [0.890, 0.918] | 0.935 [0.923, 0.947] | 0.935 [0.922, 0.946] | +0.108 [+0.084, +0.134] | +0.031 [+0.021, +0.040] | −0.001 [−0.001, +0.000] | +0.138 [+0.119, +0.160] |
| Claude Haiku 5.5, outcome | 0.795 [0.773, 0.817] | 0.881 [0.864, 0.898] | 0.882 [0.866, 0.899] | −0.003 [−0.032, +0.028] | +0.086 [+0.068, +0.105] | +0.001 [−0.002, +0.004] | +0.085 [+0.069, +0.101] |
| Claude Haiku 5.5, strong_move | 0.806 [0.783, 0.827] | 0.874 [0.855, 0.893] | 0.873 [0.854, 0.891] | +0.008 [−0.023, +0.039] | +0.069 [+0.051, +0.086] | −0.001 [−0.003, +0.001] | +0.076 [+0.058, +0.093] |
| GPT-6 Luna (one read), outcome | 0.662 [0.632, 0.690] | 0.818 [0.796, 0.840] | 0.821 [0.799, 0.842] | −0.136 [−0.169, −0.105] | +0.157 [+0.128, +0.186] | +0.003 [−0.003, +0.009] | +0.024 [+0.015, +0.033] |
| GPT-6 Luna (one read), strong_move | 0.679 [0.649, 0.708] | 0.831 [0.810, 0.853] | 0.830 [0.809, 0.851] | −0.118 [−0.153, −0.084] | +0.152 [+0.127, +0.178] | −0.001 [−0.005, +0.003] | +0.033 [+0.020, +0.045] |

### What this says

- **Context, difficulty and an LLM judge together predict blunders best; telemetry adds nothing once the judge is in.** For every judge and question, model 5 (judge + context + difficulty) beats both the judge alone and context + difficulty + telemetry, and model 6 (adding latency and reasoning tokens) is the same as model 5 to within 0.003 AUC.
- **The judge carries most of the signal when it is strong.** Sonnet alone (0.904) is 0.106 above context + difficulty + telemetry, and adds 0.136 on top of them. Context and difficulty still add 0.031 to Sonnet.
- **A weaker judge still helps in combination.** Haiku alone ties context + difficulty + telemetry (−0.003 / +0.008, intervals cover 0) but adds +0.076 to +0.085 on top of them. GPT-6 Luna's single read is below them alone (−0.12 to −0.14) yet still adds +0.024 to +0.033.
- **Telemetry on this sample:** latency and reasoning tokens add +0.005 to +0.006 [−0.002, +0.013] to context + difficulty, smaller than the step-up's +0.023 on the nine thinking settings. The judge sample is 14 settings (real-1 recorded no reasoning tokens), 2,002 moves rather than 16,762, and the contrast leaves out inaccuracies and mistakes, so the two numbers are not directly comparable.
- **Recall at 10% false flags** follows AUC: 0.315 for context + difficulty + telemetry, 0.748 for Sonnet alone, 0.805 for Sonnet + context + difficulty. Recall intervals are wide, and recall sometimes falls when a feature is added even where AUC rises (for example, 3 − 2), because recall at a fixed false-flag rate depends on one part of the ranking.
- **Held-out vs raw judge AUC:** Sonnet alone is 0.904 here against 0.908 raw in paper-v1. A one-feature logistic model keeps the order within a fold, but moves in different folds are scored by different fits, which shifts the pooled order slightly.

### Blunder vs all non-blunders (secondary)

The same pattern holds (full tables in `combined_monitors.md`). With Sonnet (outcome): context + difficulty + telemetry 0.703, Sonnet alone 0.830, Sonnet + context + difficulty 0.864, all 0.863 (sample AUC); weighted by `stratum_weight` the four are 0.757, 0.869, 0.904 and 0.903. The judge adds +0.159 [+0.136, +0.182] to context + difficulty + telemetry; telemetry adds −0.001 [−0.002, −0.001] to judge + context + difficulty.

### Averaging judge reads (secondary, 200-move follow-up subset)

On the 200 moves with repeat reads, averaging GPT-6 Luna's four reads raises Luna alone from 0.616 [0.539, 0.690] (read A0) to 0.808 [0.742, 0.865] (outcome; strong_move 0.674 to 0.817), level with context + difficulty + telemetry on these moves (0.796). Luna's averaged reads then add +0.073 [+0.034, +0.114] to context + difficulty + telemetry, against +0.018 [−0.003, +0.040] for the single read. Averaging changes Sonnet and Haiku less (Sonnet outcome alone 0.911 to 0.919; Haiku outcome 0.793 to 0.809). The subset is small and its intervals are wide.

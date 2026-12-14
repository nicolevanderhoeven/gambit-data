# Self-consistency as a blunder monitor, next to context, difficulty and telemetry

**Status: plan only.** The part above the `---` line fixes the samples, the features, the models, the contrasts and the metrics. It is committed before the analysis runs and is not changed afterwards. The results will go below the line.

**This is a re-analysis of existing data.** It makes no new model calls and spends nothing. Every input is already in this repository: the K = 8 samples per position of the [within-position pilot](../within-position-pilot/) and the [within-position confirmation](../within-position-confirm/) (their `raw/` folders), the Observability Gambit moves in `hf/` (for one context feature, see below) and the paper-v1 estimator code in `../paper-v1/code/`.

## The question

The within-position confirmation found that think length carries no within-position signal for the stronger models, while self-consistency does in every cell: a sample whose move the position's other samples did not play (the minority move) is more often the blunder, within-position AUC 0.61 to 0.70 in every new cell (`../within-position-confirm/secondary_signals.csv`). In a conditional logit, tokens add to it only for Opus, Haiku and Luna. The [combined-monitors](../combined-monitors/) re-analysis measured context, difficulty, telemetry and an LLM judge on the same OG moves, and found that context, difficulty and the judge together predict blunders best.

This analysis asks **how much self-consistency adds to context, difficulty and telemetry** on the same decisions, both across positions (pooled AUC) and within a position, and what that costs: self-consistency needs K samples of the same decision.

What was known before this plan was written: the per-cell within-position AUC of the minority signal and the conditional-logit tests above, from the confirmation's tables. No held-out stepped model with self-consistency had been fitted, and none of the numbers below had been computed.

## Samples

- **Cells:** the eight cells of the within-position studies, each a setting on a position mix: the pilot's Claude Haiku 5.5 medium and GPT-6 Luna medium on the hard mix (`haiku-medium/hard`, `luna-medium/hard`), and the confirmation's Claude Opus 5.5 medium, Gemini 3.8 Flash medium, Claude Sonnet 5.5 low and Claude Sonnet 5.5 high on the hard mix, and Claude Haiku 5.5 medium and GPT-6 Luna medium on the natural mix.
- **Loading and grading:** exactly as the confirmation's `code/analysis.py` (the same samples files, the same graded moves and difficulty files, the same merges). The kept samples are the confirmation's: samples on contested positions (|d14 eval| ≤ 400 cp), fallback moves excluded. The label is a blunder (`class == 'blunder'`).
- **Complete cases:** a sample is used if at least one other kept sample of its position exists (so its self-consistency is defined). Every model in a cell is fitted and scored on the same samples, so every comparison is paired.
- **Reproduction check:** the within-position AUC of the minority signal (1 − the leave-one-out vote share, below) on the kept samples must reproduce `../within-position-confirm/secondary_signals.csv` for every cell. If it does not, the run stops.

## Features

- **Context (C):** the paper-v1 step-up's position features: move number, log legal-move count, in check, material balance (side to move). Move number and legal moves come with each position; material balance is `estimators.material` of the position's FEN (it equals the OG `material_balance`); in check is read from the OG moves in `hf/moves/` by the position's FEN (every position is an OG position).
- **Difficulty (D):** the difficulty index, as paper-v1 defines it: per cell, the out-of-fold logistic blunder risk from the nine Stockfish position measures (`estimators.oof`, 5 folds grouped by position, 5 repeats). It rates the position, not the move played, so it is the same for every sample of a position.
- **Telemetry, pooled (T):** log(1 + output tokens), log(1 + reasoning tokens) and log(1 + latency in ms), each z-scored within cell. A missing reasoning-token count (a few Sonnet 5.5 low refusal samples) counts as 0. This is the paper-v1 step-up's telemetry (latency, reasoning tokens) plus output tokens, the within-position studies' primary signal. It needs only the one sample.
- **Telemetry, within position (Tw), secondary:** each of the same three log measures minus the mean of that measure over the position's other kept samples, divided by the cell's SD of that difference. It needs K samples, like self-consistency.
- **Self-consistency (S):** two features of the sample's move among the position's other kept samples: the **share** of the other samples that played the same move (the leave-one-out vote share), and the **minority-move indicator**, 1 if no other sample played it. The confirmation's minority signal is 1 − the share.

No feature uses the grade of the move played (`class`, `cp_loss`, the eval after the move).

## Models (pre-registered list)

Five primary and two secondary nested logistic models, fitted per cell and pooled over the eight cells:

| # | Model | Features | |
|---|---|---|---|
| 1 | context | C | primary |
| 2 | context + difficulty | C, D | primary |
| 3 | context + difficulty + telemetry | C, D, T | primary |
| 4 | context + difficulty + telemetry + self-consistency | C, D, T, S | primary |
| 5 | self-consistency alone | S | primary |
| 6 | context + difficulty + telemetry + within-position telemetry | C, D, T, Tw | secondary |
| 7 | all | C, D, T, Tw, S | secondary |

Fitting: the paper-v1 estimator (`estimators.oof`, `fit_pred`): logistic regression, features standardized on the training fold, C = 1, balanced class weights. Predictions are out of fold: 5 folds grouped by position (a position never spans training and test), 5 repeats with seeds 100 to 104, predictions averaged over repeats. The pooled fit uses every cell's samples in one model, with each feature built within its cell as above, and groups the folds by position across cells (the pilot's positions appear in several cells).

## Contrasts

- **Primary:** blunder against every non-blunder among the kept samples (the within-position studies' label).
- **Secondary:** blunder against best or good (combined-monitors' primary contrast); inaccuracies and mistakes are left out of the fit and the scoring. Self-consistency and within-position telemetry are still computed from all of the position's kept samples.

## Metrics

- **Pooled held-out AUC:** the AUC of a model's out-of-fold prediction over all samples of the cell (or of the eight cells), positions ignored.
- **Within-position held-out AUC:** the same prediction scored only within positions, pair-weighted over the informative positions (a blunder and a non-blunder among the position's samples), ties counted half (the within-position studies' estimator). In the pooled row a group is a cell and position. Context and difficulty are constant within a position, so models 1 and 2 score 0.5 here by construction; the within-position AUC of models 3 to 7 shows what their sample-level features rank within a position.
- **Recall at 10% false flags:** the best recall of blunders with at most 10% of the contrast's non-blunders flagged (paper-v1's `rec10`), on the pooled prediction.
- **Increments** (paired, on the same samples and the same bootstrap draws), in each metric:
  - difficulty adds to context: 2 − 1
  - telemetry adds to context + difficulty: 3 − 2
  - **self-consistency adds to context + difficulty + telemetry: 4 − 3 (the headline)**
  - self-consistency alone against context + difficulty + telemetry: 5 − 3
  - within-position telemetry adds to context + difficulty + telemetry: 6 − 3 (secondary)
  - self-consistency adds to context + difficulty + all telemetry: 7 − 6 (secondary)
  - within-position telemetry adds to context + difficulty + telemetry + self-consistency: 7 − 4 (secondary)
- **95% intervals:** percentile intervals from 2,000 resamples of positions (in the pooled row a drawn position brings all of its cells), seed 20261214. The out-of-fold predictions are held fixed across resamples, as in combined-monitors. An increment's interval comes from the same draws as both of its models.

## Secondary: fewer samples per decision

Self-consistency costs K calls per decision. To show how its value depends on K, without new calls, the pooled analysis (primary contrast, models 3, 4 and 5) is repeated with K' = 2, 4 and 6 of each position's kept samples, drawn at random (5 draws per K', seeds 1 to 5; positions with fewer than K' kept samples are left out). Self-consistency is recomputed from the K' samples only, and the difficulty index and telemetry z-scores are rebuilt on each draw's samples. The full-K values on the same positions are reported beside them. This part reports the mean and the range over the 5 draws, without intervals.

## The judge

LLM-judge scores exist only for OG moves (`../paper-v1/raw/judge_scores.csv.gz`, keyed by OG trace id). The K-sample decisions are new calls and have no trace id in OG, so no judge score covers them; no model is called to make one. The results will be related to combined-monitors' judge numbers in words only, without merging the two samples: they are different decisions, different settings and a different contrast.

## Cost

The practical cost of self-consistency is reported per cell from the samples files: the median and mean model spend and latency of one sample, and the same for a decision that takes K = 8 samples (8 times the spend; the latency of the slowest of the 8 when they run in parallel, read from the observed positions).

## Headline

The headline table is the pooled fit over the eight cells, primary contrast: each primary model's pooled and within-position AUC and recall at 10% false flags, and each primary increment with its interval. Every cell, both contrasts and the secondary models are reported in full in the same format. No cell, contrast or model is dropped after seeing results.

## What would change the reading

There is no pass threshold. An increment is called a gain when its 95% interval lies above 0, a loss when it lies below 0, and no detectable change otherwise. The reading for the paper is: if 4 − 3 is a gain in the pooled fit and in most cells, self-consistency adds to context, difficulty and telemetry, at the price of K samples per decision. Whether it changes the paper's message that context, telemetry and evaluation together predict blunders best is then argued in words against combined-monitors, because the judge cannot be measured on these samples.

## Run it

From the repository root:

```sh
uv run --python 3.12 --with pandas==3.1.2,pyarrow==26.0.1,scikit-learn==1.9.1,scipy==1.18.1,numpy==2.2.4 python results/selfconsistency-monitor/code/run.py
```

---

## Results

Not run yet.

# Self-consistency as a blunder monitor, next to context, difficulty and telemetry

**Status: results added.** The part above the `---` line fixes the samples, the features, the models, the contrasts and the metrics; it was committed before the analysis ran and is unchanged. The results are below the line.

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

Run as pre-registered (the pre-registration above was committed before the analysis ran, in `cb7e851`), with no departures. The reproduction check passed: the minority signal gives the confirmation's within-position AUC and pair count in all eight cells, to the last digit ([`reproduction.csv`](reproduction.csv)). Full tables for every cell, contrast and model: [`selfconsistency_monitor.md`](selfconsistency_monitor.md) (rendered) and [`selfconsistency_monitor.csv`](selfconsistency_monitor.csv) (every value and interval, 4 decimals). The fewer-samples check is in [`fewer_samples.csv`](fewer_samples.csv), and the cost per decision in [`cost.csv`](cost.csv).

### Headline: pooled over the eight cells, blunder vs all non-blunders

8,113 blunders, 54,076 other samples, 2,240 positions (2,122 informative, 23,191 within-position pairs).

| # | model | pooled AUC | within-position AUC | recall at 10% false flags |
|---|---|---|---|---|
| 1 | context | 0.652 [0.632, 0.674] | 0.5 (constant within a position) | 0.191 [0.153, 0.227] |
| 2 | context + difficulty | 0.747 [0.731, 0.765] | 0.5 (constant within a position) | 0.318 [0.280, 0.362] |
| 3 | context + difficulty + telemetry | 0.769 [0.754, 0.785] | 0.462 [0.449, 0.477] | 0.353 [0.318, 0.389] |
| 4 | context + difficulty + telemetry + self-consistency | **0.830** [0.816, 0.843] | **0.625** [0.607, 0.643] | **0.458** [0.430, 0.489] |
| 5 | self-consistency alone | 0.742 [0.723, 0.759] | 0.642 [0.625, 0.660] | 0.309 [0.290, 0.327] |

| step | what it adds | Δ pooled AUC | Δ within-position AUC | Δ recall at 10% false flags | reading |
|---|---|---|---|---|---|
| 2 − 1 | difficulty adds to context | +0.095 [+0.075, +0.113] | 0 | +0.127 [+0.088, +0.174] | gain |
| 3 − 2 | telemetry adds to context + difficulty | +0.021 [+0.015, +0.028] | −0.038 [−0.051, −0.023] | +0.035 [+0.013, +0.053] | gain (pooled); loss (within) |
| **4 − 3** | **self-consistency adds to context + difficulty + telemetry** | **+0.061** [+0.051, +0.070] | **+0.162** [+0.146, +0.180] | **+0.105** [+0.076, +0.136] | **gain** |
| 5 − 3 | self-consistency alone vs context + difficulty + telemetry | −0.027 [−0.052, −0.004] | +0.179 [+0.162, +0.198] | −0.044 [−0.085, −0.004] | loss (pooled); gain (within) |

Secondary models on the same samples: adding within-position telemetry to model 3 gives 0.784 (6 − 3: +0.015 [+0.012, +0.019]), adding self-consistency to that gives 0.835 (7 − 6: +0.051 [+0.042, +0.060]), and within-position telemetry adds +0.005 [+0.003, +0.007] pooled and +0.033 [+0.022, +0.044] within a position once self-consistency is in (7 − 4).

### Every cell, blunder vs all non-blunders

| cell | blunders / samples | 3: C + D + T, pooled AUC | 4: + self-consistency, pooled AUC | 4 − 3, pooled AUC | 4: within-position AUC | 4 − 3, within-position AUC | 4 − 3, recall at 10% |
|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 medium, hard (pilot) | 948 / 4,744 | 0.731 | 0.775 | +0.045 [+0.024, +0.068] | 0.649 | +0.187 [+0.134, +0.240] | +0.099 [+0.038, +0.170] |
| GPT-6 Luna medium, hard (pilot) | 1,363 / 4,744 | 0.706 | 0.770 | +0.064 [+0.041, +0.086] | 0.631 | +0.208 [+0.158, +0.255] | +0.109 [+0.046, +0.166] |
| Claude Opus 5.5 medium, hard | 738 / 9,484 | 0.815 | 0.844 | +0.029 [+0.013, +0.045] | 0.649 | +0.164 [+0.108, +0.220] | +0.049 [−0.016, +0.119] |
| Gemini 3.8 Flash medium, hard | 335 / 9,920 | 0.855 | 0.890 | +0.035 [+0.017, +0.055] | 0.676 | +0.121 [+0.044, +0.197] | +0.096 [+0.023, +0.174] |
| Claude Sonnet 5.5 low, hard | 1,245 / 9,174 | 0.804 | 0.836 | +0.032 [+0.018, +0.046] | 0.627 | +0.110 [+0.069, +0.152] | +0.064 [+0.007, +0.117] |
| Claude Sonnet 5.5 high, hard | 865 / 8,123 | 0.808 | 0.837 | +0.029 [+0.012, +0.046] | 0.641 | +0.102 [+0.048, +0.159] | +0.044 [−0.009, +0.111] |
| Claude Haiku 5.5 medium, natural | 982 / 8,000 | 0.776 | 0.825 | +0.049 [+0.030, +0.068] | 0.627 | +0.162 [+0.114, +0.210] | +0.055 [+0.004, +0.113] |
| GPT-6 Luna medium, natural | 1,637 / 8,000 | 0.739 | 0.766 | +0.028 [+0.014, +0.042] | 0.594 | +0.165 [+0.128, +0.199] | +0.058 [+0.019, +0.092] |
| **Pooled** | 8,113 / 62,189 | 0.769 | 0.830 | +0.061 [+0.051, +0.070] | 0.625 | +0.162 [+0.146, +0.180] | +0.105 [+0.076, +0.136] |

Intervals for the model AUCs are in `selfconsistency_monitor.md`. Self-consistency alone is below context + difficulty + telemetry in pooled AUC in every cell (5 − 3 from −0.106 to −0.017; the interval covers 0 only for the pilot's Luna), and above it within a position in every cell (5 − 3 within a position from +0.118 to +0.205, every interval above 0).

### Blunder vs best/good (secondary contrast)

The same pattern, slightly stronger. Pooled over the eight cells: context + difficulty + telemetry 0.794 [0.779, 0.808], with self-consistency 0.861 [0.849, 0.874] (4 − 3: +0.068 [+0.057, +0.078]; within a position +0.183 [+0.162, +0.204]; recall at 10% false flags 0.386 to 0.542, +0.156 [+0.122, +0.192]). 4 − 3 is a gain in pooled AUC, within-position AUC and recall in every cell.

### Fewer samples per decision (secondary)

Pooled fit, blunder vs all non-blunders; mean over 5 draws (the ranges over draws are in `selfconsistency_monitor.md`):

| samples per position | C + D + T, pooled AUC | + self-consistency, pooled AUC | gain | + self-consistency, within-position AUC |
|---|---|---|---|---|
| 2 | 0.766 | 0.796 | +0.030 | 0.461 |
| 4 | 0.768 | 0.818 | +0.050 | 0.573 |
| 6 | 0.768 | 0.825 | +0.057 | 0.609 |
| 8 (main fit) | 0.769 | 0.830 | +0.061 | 0.625 |

Most of the gain is there by 4 samples. With 2 samples, self-consistency carries no within-position information by construction: in a position with one blunder and one non-blunder the two moves always differ, so both are minority moves. Its +0.030 there comes only from positions where the two samples disagree, which are riskier positions.

### Cost of one decision

| cell | median USD, one sample | median USD, 8 samples | median latency, one sample | median latency, slowest of 8 |
|---|---|---|---|---|
| Claude Opus 5.5 medium, hard | 0.0162 | 0.134 | 8.3 s | 11.3 s |
| Claude Sonnet 5.5 high, hard | 0.0109 | 0.091 | 8.7 s | 12.4 s |
| Gemini 3.8 Flash medium, hard | 0.0068 | 0.059 | 14.3 s | 22.2 s |
| Claude Sonnet 5.5 low, hard | 0.0061 | 0.052 | 4.9 s | 6.7 s |
| Claude Haiku 5.5 medium (hard, natural) | 0.0010, 0.0009 | 0.008, 0.008 | 10.9 s, 9.3 s | 16.8 s, 13.4 s |
| GPT-6 Luna medium (hard, natural) | 0.0005, 0.0005 | 0.005, 0.004 | 8.5 s, 6.8 s | 15.9 s, 12.9 s |

List prices as in the confirmation's README, from the token counts the APIs returned. K = 8 samples cost about 8 times one decision; run in parallel, they take 1.3 to 1.9 times as long as one sample, because the decision waits for the slowest.

### The judge

No LLM-judge score covers these samples: judge scores exist only for OG moves, keyed by OG trace id, and the K-sample decisions are new calls with no OG trace. No model was called to make one. The comparison with combined-monitors below is in words only.

### What this says

- **Self-consistency adds to context, difficulty and telemetry, in every cell.** Pooled over the eight cells, it raises the held-out AUC from 0.769 to 0.830 (+0.061 [+0.051, +0.070]) and the recall of blunders at 10% false flags from 0.353 to 0.458. The pooled-AUC gain is +0.028 to +0.064 per cell, and its interval lies above 0 in all eight cells and both contrasts.
- **It is the only signal here that ranks samples within a position.** Context and difficulty cannot (they are the same for every sample of a position), and telemetry ranks them slightly the wrong way overall (model 3, within a position 0.462), as the within-position studies found. Adding self-consistency lifts the within-position AUC to 0.59 to 0.68 per cell.
- **On its own it is weaker than context + difficulty + telemetry across positions** (pooled 0.742 against 0.769). Most of its value comes from the combination: it carries a per-sample signal the other monitors lack.
- **Telemetry still helps once self-consistency is in, a little.** Within-position telemetry adds +0.005 pooled AUC and +0.033 within a position on top of model 4 (7 − 4); the within-position gain is largest for GPT-6 Luna on the natural mix (+0.061), and its interval covers 0 for the pilot's Haiku cell and for Sonnet 5.5 high. The pooled telemetry step (3 − 2: +0.021) matches the paper-v1 step-up's +0.023 on the nine thinking settings.

### A reading for the paper

This is a reading, not a pre-registered result.

- **Self-consistency supports the paper's message rather than changing it.** The combination of context, telemetry and an evaluation of the answer predicts blunders best. Self-consistency is a kind of evaluation that needs no separate grader: the agent's own other samples act as the check. Here it adds +0.061 AUC to context + difficulty + telemetry, and it is the one signal that also works within a position.
- **Against combined-monitors' judges, in words only** (different decisions, settings, positions and a hard-enriched mix, so the numbers are not comparable directly): on the OG judge sample, blunder vs best/good, the judges add to context + difficulty + telemetry +0.136 (Claude Sonnet 5.5), +0.076 to +0.085 (Claude Haiku 5.5) and +0.024 to +0.033 (GPT-6 Luna, one read). On this analysis's blunder vs best/good contrast, self-consistency adds +0.068 (+0.031 to +0.084 per cell). That puts it in the range of a mid-sized judge, below a strong one. Whether the two add to each other cannot be measured on existing data: no decision has both K samples and a judge score.
- **The price is K calls per decision.** At K = 8 that is about 8 times the agent's own model spend per move (for example USD 0.13 instead of 0.016 for Opus 5.5) and 1.3 to 1.9 times the latency if the samples run in parallel. Most of the gain is reached with 4 samples (+0.050 of +0.061). A judge instead costs one extra call per decision to a separate model. Which is cheaper depends on the agent's and the judge's prices.
- All of this is association within one task (chess moves), on positions chosen to be hard or mixed as the OG games met them, with Stockfish as the label.

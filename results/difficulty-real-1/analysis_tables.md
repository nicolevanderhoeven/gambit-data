<!-- claude-haiku-4-5: 1338 contested moves joined to difficulty, 0 without a difficulty row -->
<!-- gpt-5.4-mini: 1407 contested moves joined to difficulty, 0 without a difficulty row -->
<!-- claude-sonnet-5-5: 5568 contested moves joined to difficulty, 0 without a difficulty row -->
<!-- claude-haiku-5-5: 3355 contested moves joined to difficulty, 0 without a difficulty row -->
<!-- qwen3-14b-awq: 1214 contested moves joined to difficulty, 0 without a difficulty row -->
## A. Sanity checks

| Model | contested moves | blunders | moves w/o difficulty row | corr(my d14, grader eval_before) | within 25 cp |
|---|---|---|---|---|---|
| claude-haiku-4-5 | 1338 | 272 | 0 | 0.995 | 93% |
| gpt-5.4-mini | 1407 | 290 | 0 | 0.995 | 93% |
| claude-sonnet-5-5 | 5568 | 427 | 0 | 0.993 | 86% |
| claude-haiku-5-5 | 3355 | 373 | 0 | 0.994 | 89% |
| qwen3-14b-awq | 1214 | 264 | 0 | 0.994 | 94% |

## B. Is difficulty related to blunders, and to the traces?

Blunder rate by difficulty quintile (1 = easiest). Difficulty index = within-model out-of-fold predicted blunder risk from the Stockfish difficulty features alone (cross-fitted by game).

| Model | Q1 | Q2 | Q3 | Q4 | Q5 | AUC of index alone | AUC n_near_50 (fewer=harder, sign flipped) | AUC wc_swing_8_14 | AUC frac_blunder_moves |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-4-5 | 1.1% | 5.2% | 20.5% | 31.8% | 42.9% | 0.786 | 0.673 | 0.592 | 0.789 |
| gpt-5.4-mini | 3.9% | 5.7% | 18.9% | 27.0% | 47.5% | 0.782 | 0.641 | 0.594 | 0.798 |
| claude-sonnet-5-5 | 0.5% | 1.8% | 4.8% | 11.3% | 19.8% | 0.787 | 0.729 | 0.616 | 0.777 |
| claude-haiku-5-5 | 0.7% | 5.2% | 7.0% | 15.8% | 26.8% | 0.765 | 0.675 | 0.628 | 0.767 |
| qwen3-14b-awq | 0.4% | 6.6% | 24.4% | 33.3% | 44.0% | 0.784 | 0.704 | 0.626 | 0.795 |

Spearman correlation between difficulty and the traces (contested moves): does the model spend longer on harder positions?

| Model | latency vs index | out-tokens vs index | latency vs n_near_50 | latency vs wc_swing_8_14 | latency vs frac_blunder_moves | latency vs move_number |
|---|---|---|---|---|---|---|
| claude-haiku-4-5 | +0.25 | +0.43 | -0.14 | +0.03 | +0.26 | +0.26 |
| gpt-5.4-mini | +0.22 | +0.41 | -0.21 | +0.12 | +0.22 | +0.30 |
| claude-sonnet-5-5 | +0.34 | +0.35 | -0.35 | +0.23 | +0.25 | +0.65 |
| claude-haiku-5-5 | +0.47 | +0.47 | -0.35 | +0.28 | +0.29 | +0.77 |
| qwen3-14b-awq | +0.55 | +0.58 | -0.41 | +0.21 | +0.54 | +0.57 |

## C. Stratified AUC (matched on move number and on difficulty)

### Latency and output tokens

Pooled within-stratum AUC (weighted by blunder x non-blunder pairs per stratum), 95% CI from a bootstrap over games. `cov` = share of within-stratum pairs in strata with at least 5 blunders and 5 non-blunders.

| Strata | claude-haiku-4-5 | gpt-5.4-mini | claude-sonnet-5-5 | claude-haiku-5-5 | qwen3-14b-awq |
|---|---|---|---|---|---|

**log_latency**

| Strata | claude-haiku-4-5 | gpt-5.4-mini | claude-sonnet-5-5 | claude-haiku-5-5 | qwen3-14b-awq |
|---|---|---|---|---|---|
| move number only (fine, as the real-1 report) | 0.442 [0.384, 0.483] cov 100% | 0.506 [0.464, 0.541] cov 100% | 0.656 [0.620, 0.686] cov 100% | 0.602 [0.566, 0.646] cov 100% | 0.595 [0.548, 0.643] cov 99% |
| move number only (11 bins) | 0.441 [0.395, 0.493] cov 100% | 0.516 [0.470, 0.561] cov 100% | 0.667 [0.638, 0.691] cov 100% | 0.618 [0.583, 0.648] cov 100% | 0.599 [0.551, 0.645] cov 99% |
| 11 move bins x n_near_50 (1 / 2-3 / 4+) | 0.433 [0.377, 0.490] cov 100% | 0.497 [0.454, 0.547] cov 97% | 0.655 [0.622, 0.686] cov 97% | 0.616 [0.586, 0.646] cov 97% | 0.575 [0.524, 0.635] cov 98% |
| 11 move bins x wc_swing_8_14 (tertiles) | 0.445 [0.402, 0.486] cov 99% | 0.508 [0.462, 0.561] cov 95% | 0.662 [0.629, 0.685] cov 99% | 0.609 [0.569, 0.641] cov 98% | 0.600 [0.552, 0.656] cov 99% |
| 11 move bins x frac_blunder_moves (tertiles) | 0.452 [0.401, 0.499] cov 99% | 0.503 [0.449, 0.557] cov 96% | 0.647 [0.617, 0.677] cov 98% | 0.604 [0.574, 0.645] cov 96% | 0.597 [0.550, 0.652] cov 98% |
| 11 move bins x difficulty index (tertiles) | 0.447 [0.393, 0.497] cov 99% | 0.490 [0.444, 0.537] cov 96% | 0.646 [0.618, 0.677] cov 97% | 0.604 [0.565, 0.642] cov 96% | 0.591 [0.532, 0.644] cov 98% |
| 11 move bins x difficulty index w/o eval (tertiles) | 0.443 [0.394, 0.492] cov 98% | 0.494 [0.450, 0.544] cov 96% | 0.647 [0.612, 0.675] cov 97% | 0.608 [0.572, 0.643] cov 96% | 0.599 [0.547, 0.642] cov 99% |
| 6 coarse move bins x difficulty index (quintiles) | 0.455 [0.404, 0.506] cov 97% | 0.527 [0.476, 0.565] cov 99% | 0.637 [0.606, 0.670] cov 98% | 0.610 [0.578, 0.644] cov 97% | 0.629 [0.583, 0.674] cov 99% |

**log_out_tok**

| Strata | claude-haiku-4-5 | gpt-5.4-mini | claude-sonnet-5-5 | claude-haiku-5-5 | qwen3-14b-awq |
|---|---|---|---|---|---|
| move number only (fine, as the real-1 report) | 0.471 [0.415, 0.516] cov 100% | 0.523 [0.482, 0.566] cov 100% | 0.656 [0.623, 0.689] cov 100% | 0.601 [0.560, 0.642] cov 100% | 0.599 [0.567, 0.632] cov 99% |
| move number only (11 bins) | 0.472 [0.427, 0.520] cov 100% | 0.534 [0.492, 0.573] cov 100% | 0.666 [0.635, 0.695] cov 100% | 0.617 [0.592, 0.647] cov 100% | 0.605 [0.568, 0.647] cov 99% |
| 11 move bins x n_near_50 (1 / 2-3 / 4+) | 0.462 [0.410, 0.522] cov 100% | 0.517 [0.465, 0.569] cov 97% | 0.656 [0.628, 0.688] cov 97% | 0.613 [0.580, 0.648] cov 97% | 0.622 [0.573, 0.661] cov 98% |
| 11 move bins x wc_swing_8_14 (tertiles) | 0.465 [0.410, 0.511] cov 99% | 0.525 [0.485, 0.581] cov 95% | 0.661 [0.628, 0.690] cov 99% | 0.608 [0.571, 0.636] cov 98% | 0.606 [0.565, 0.649] cov 99% |
| 11 move bins x frac_blunder_moves (tertiles) | 0.475 [0.429, 0.529] cov 99% | 0.508 [0.466, 0.554] cov 96% | 0.647 [0.613, 0.679] cov 98% | 0.603 [0.566, 0.636] cov 96% | 0.604 [0.563, 0.648] cov 98% |
| 11 move bins x difficulty index (tertiles) | 0.477 [0.426, 0.525] cov 99% | 0.508 [0.460, 0.553] cov 96% | 0.646 [0.613, 0.673] cov 97% | 0.604 [0.569, 0.638] cov 96% | 0.604 [0.566, 0.640] cov 98% |
| 11 move bins x difficulty index w/o eval (tertiles) | 0.472 [0.427, 0.523] cov 98% | 0.508 [0.462, 0.554] cov 96% | 0.647 [0.616, 0.675] cov 97% | 0.608 [0.570, 0.644] cov 96% | 0.605 [0.557, 0.646] cov 99% |
| 6 coarse move bins x difficulty index (quintiles) | 0.493 [0.445, 0.547] cov 97% | 0.558 [0.510, 0.605] cov 99% | 0.637 [0.603, 0.667] cov 98% | 0.609 [0.574, 0.643] cov 97% | 0.635 [0.595, 0.671] cov 99% |

### Latency residual: slowdown beyond what the position and its difficulty explain

log-latency regressed (OLS, per model) on move number (spline-ish: move, move^2, log move), the position features and all difficulty features; the residual's AUC, matched on the 11 move-number bins. 0.5 = the residual says nothing about blunders.

| Model | residual AUC (11 move bins) | raw latency AUC (same strata) |
|---|---|---|
| claude-haiku-4-5 | 0.431 [0.383, 0.468] | 0.441 |
| gpt-5.4-mini | 0.502 [0.462, 0.543] | 0.516 |
| claude-sonnet-5-5 | 0.601 [0.564, 0.628] | 0.667 |
| claude-haiku-5-5 | 0.583 [0.548, 0.621] | 0.618 |
| qwen3-14b-awq | 0.514 [0.469, 0.553] | 0.599 |

## D. Logistic models, with and without difficulty (grouped 5-fold out-of-fold AUC, 5 repeats; CI = bootstrap over games)

| Model | A position | B position+difficulty | C position+trace | D position+difficulty+trace | E difficulty only | F trace only |
|---|---|---|---|---|---|---|
| claude-haiku-4-5 | 0.794 [0.766, 0.819] | 0.816 [0.791, 0.842] | 0.795 [0.772, 0.822] | 0.815 [0.787, 0.841] | 0.786 [0.761, 0.813] | 0.789 [0.763, 0.817] |
| gpt-5.4-mini | 0.743 [0.715, 0.774] | 0.798 [0.775, 0.821] | 0.744 [0.718, 0.773] | 0.802 [0.781, 0.825] | 0.782 [0.753, 0.807] | 0.726 [0.705, 0.752] |
| claude-sonnet-5-5 | 0.689 [0.659, 0.716] | 0.811 [0.794, 0.829] | 0.761 [0.740, 0.781] | 0.835 [0.817, 0.852] | 0.787 [0.765, 0.811] | 0.746 [0.726, 0.769] |
| claude-haiku-5-5 | 0.724 [0.700, 0.749] | 0.789 [0.769, 0.810] | 0.761 [0.736, 0.786] | 0.817 [0.797, 0.835] | 0.765 [0.739, 0.786] | 0.731 [0.707, 0.754] |
| qwen3-14b-awq | 0.798 [0.770, 0.825] | 0.816 [0.789, 0.841] | 0.814 [0.789, 0.836] | 0.827 [0.807, 0.851] | 0.784 [0.761, 0.809] | 0.807 [0.789, 0.829] |

Trace signal added on top of each baseline (difference in out-of-fold AUC; paired bootstrap over games):

| Model | trace added to position (C-A) | trace added to position+difficulty (D-B) | share surviving (D-B)/(C-A) | difficulty added to position (B-A) | difficulty added to position+trace (D-C) |
|---|---|---|---|---|---|
| claude-haiku-4-5 | +0.001 [-0.005, +0.006] | -0.001 [-0.005, +0.002] | n/a (no baseline gain) | +0.022 [+0.005, +0.038] | +0.020 [+0.007, +0.039] |
| gpt-5.4-mini | +0.001 [-0.009, +0.009] | +0.004 [-0.002, +0.009] | n/a (no baseline gain) | +0.055 [+0.033, +0.084] | +0.058 [+0.037, +0.079] |
| claude-sonnet-5-5 | +0.072 [+0.045, +0.099] | +0.024 [+0.013, +0.034] | 33% [24, 46] | +0.122 [+0.094, +0.151] | +0.074 [+0.060, +0.090] |
| claude-haiku-5-5 | +0.037 [+0.020, +0.058] | +0.028 [+0.016, +0.040] | 76% [58, 116] | +0.065 [+0.042, +0.089] | +0.056 [+0.039, +0.075] |
| qwen3-14b-awq | +0.016 [+0.002, +0.030] | +0.011 [+0.003, +0.020] | 68% [39, 116] | +0.018 [+0.003, +0.033] | +0.013 [-0.000, +0.026] |

Likelihood-ratio test for the trace block (unpenalised, in-sample, df = non-constant trace features):

| Model | trace added to position: LR chi2 (df), p | trace added to position+difficulty: LR chi2 (df), p |
|---|---|---|
| claude-haiku-4-5 | 12.0 (7), p=0.1 | 4.5 (7), p=0.73 |
| gpt-5.4-mini | 15.5 (6), p=0.017 | 14.3 (6), p=0.027 |
| claude-sonnet-5-5 | 218.5 (8), p=8.1e-43 | 111.9 (8), p=1.5e-20 |
| claude-haiku-5-5 | 119.3 (7), p=1.1e-22 | 100.3 (7), p=9.4e-19 |
| qwen3-14b-awq | 87.8 (6), p=8.8e-17 | 60.2 (6), p=4.1e-11 |

### D2. Same models on the repo's own train/test split (FNV-1a game-id hash, 30% of games held out), as in `gambit analyze`

| Model | test games | A position | B +difficulty | C +trace | D +difficulty+trace |
|---|---|---|---|---|---|
| claude-haiku-4-5 | 66 | 0.793 [0.742, 0.848] | 0.816 [0.770, 0.870] | 0.791 [0.735, 0.848] | 0.818 [0.767, 0.861] |
| gpt-5.4-mini | 76 | 0.745 [0.701, 0.791] | 0.815 [0.778, 0.850] | 0.759 [0.719, 0.803] | 0.823 [0.781, 0.857] |
| claude-sonnet-5-5 | 65 | 0.723 [0.674, 0.769] | 0.841 [0.814, 0.867] | 0.750 [0.714, 0.787] | 0.843 [0.812, 0.874] |
| claude-haiku-5-5 | 56 | 0.724 [0.681, 0.775] | 0.791 [0.746, 0.833] | 0.768 [0.725, 0.803] | 0.823 [0.789, 0.865] |
| qwen3-14b-awq | 54 | 0.768 [0.706, 0.840] | 0.812 [0.745, 0.871] | 0.793 [0.743, 0.853] | 0.831 [0.789, 0.884] |

## E. Adjusted odds ratio of a blunder per 1 SD of log latency / log output tokens

Controls: move number, log legal moves, check, material (as in the real-1 report), versus the same plus all difficulty features. Contested positions.

| Model | feature | OR (real-1 controls) | OR (+ difficulty controls) |
|---|---|---|---|
| claude-haiku-4-5 | log_latency | 0.94 [0.77, 1.11] | 0.94 [0.78, 1.13] |
| claude-haiku-4-5 | log_out_tok | 1.04 [0.86, 1.24] | 1.02 [0.85, 1.20] |
| gpt-5.4-mini | log_latency | 1.18 [1.06, 1.37] | 1.16 [1.05, 1.35] |
| gpt-5.4-mini | log_out_tok | 1.31 [1.13, 1.47] | 1.25 [1.10, 1.46] |
| claude-sonnet-5-5 | log_latency | 2.91 [2.57, 3.29] | 2.44 [2.12, 2.87] |
| claude-sonnet-5-5 | log_out_tok | 3.65 [3.02, 4.47] | 2.96 [2.53, 3.72] |
| claude-haiku-5-5 | log_latency | 2.61 [2.19, 3.10] | 2.59 [2.16, 3.09] |
| claude-haiku-5-5 | log_out_tok | 3.16 [2.55, 3.92] | 3.11 [2.49, 3.95] |
| qwen3-14b-awq | log_latency | 2.41 [1.74, 3.44] | 2.03 [1.60, 2.85] |
| qwen3-14b-awq | log_out_tok | 3.98 [2.47, 12.92] | 3.23 [1.90, 10.09] |

## F. Does the trace signal live in the hard positions only?

Latency / output-token AUC matched on the 11 move-number bins, computed separately within difficulty-index tertiles (1 = easiest third, 3 = hardest third). Bootstrap over games.

| Model | feature | easy (T1) | medium (T2) | hard (T3) | blunder rate T1 / T2 / T3 |
|---|---|---|---|---|---|
| claude-haiku-4-5 | log_latency | 0.410 [0.164, 0.643] | 0.465 [0.373, 0.545] | 0.436 [0.369, 0.497] | 2.5% / 20.0% / 38.6% |
| claude-haiku-4-5 | log_out_tok | 0.412 [0.142, 0.701] | 0.495 [0.428, 0.589] | 0.467 [0.411, 0.520] | 2.5% / 20.0% / 38.6% |
| gpt-5.4-mini | log_latency | 0.531 [0.333, 0.795] | 0.457 [0.379, 0.538] | 0.510 [0.452, 0.562] | 4.3% / 17.1% / 40.5% |
| gpt-5.4-mini | log_out_tok | 0.524 [0.278, 0.696] | 0.516 [0.439, 0.595] | 0.501 [0.439, 0.555] | 4.3% / 17.1% / 40.5% |
| claude-sonnet-5-5 | log_latency | 0.545 [0.357, 0.772] | 0.647 [0.592, 0.706] | 0.648 [0.615, 0.689] | 1.0% / 5.1% / 16.9% |
| claude-sonnet-5-5 | log_out_tok | 0.564 [0.391, 0.793] | 0.651 [0.591, 0.706] | 0.646 [0.614, 0.681] | 1.0% / 5.1% / 16.9% |
| claude-haiku-5-5 | log_latency | 0.749 [0.179, 0.819] | 0.595 [0.538, 0.654] | 0.607 [0.555, 0.643] | 2.1% / 8.7% / 22.5% |
| claude-haiku-5-5 | log_out_tok | 0.728 [0.295, 0.869] | 0.594 [0.531, 0.648] | 0.607 [0.561, 0.643] | 2.1% / 8.7% / 22.5% |
| qwen3-14b-awq | log_latency | nan [0.241, 0.466] | 0.582 [0.511, 0.649] | 0.599 [0.541, 0.650] | 1.2% / 23.0% / 41.0% |
| qwen3-14b-awq | log_out_tok | nan [0.580, 0.674] | 0.637 [0.575, 0.683] | 0.571 [0.521, 0.611] | 1.2% / 23.0% / 41.0% |

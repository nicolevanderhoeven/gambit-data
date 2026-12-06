# Kaggle Game Arena replication of the OG telemetry test

Run 6 Dec 2026. The question is the one the OG analysis asked about its own games: once position difficulty is accounted for, does how long a model takes on a move (or how many reasoning tokens it spends) predict a blunder? Here it is asked of an independent public dataset: Kaggle's Game Arena chess games (`kaggle/chess-text-gameplay`, CC BY 4.0, https://www.kaggle.com/datasets/kaggle/chess-text-gameplay). That data has per-call telemetry but no move grades, so every move was graded with Stockfish first. There were no model calls. The only spend was one spot VM.

## Summary

| Finding | Verdict | Evidence |
|---|---|---|
| Latency predicts a blunder beyond move number and position difficulty, in every model | **Solid** | All 43 Kaggle models: matched AUC 0.60 to 0.75. Every 95% interval is above 0.5 (lowest lower bound 0.557). Pooled over models: 0.666 [0.662, 0.670]. |
| Position difficulty is still the stronger predictor | **Solid** | The difficulty index alone reaches AUC 0.74 to 0.85 per model, against 0.60 to 0.75 for latency. |
| The trace adds a small held-out gain over position plus difficulty | **Solid** | +0.019 to +0.069 out-of-fold AUC in all 43 models, every interval above 0. OG measured +0.02 to +0.03. |
| Latency, reasoning tokens, output tokens and time to first token are one signal; number of calls is not | **Solid** | Within each model, latency and reasoning tokens correlate at Spearman 0.89 to 1.00. Their matched AUCs differ by a median of −0.002. Time to first token is 40 to 100% of the latency (the first visible token arrives after the reasoning), so it is not a separate signal here. Number of calls is a separate, near-chance signal (pooled matched AUC 0.503, per model 0.495 to 0.541), because 99.19% of moves used one call. |
| The models in both datasets agree | **Solid** for Opus 5.5, Sonnet 5.5, Haiku 5.5 and GPT-6 Luna. **Suggestive** for GPT-5.4 mini. | Opus 5.5: 0.665 against OG's 0.666. Sonnet 5.5: 0.672 against 0.646 and 0.657. Haiku 5.5: 0.617 against 0.593 to 0.631. Luna: 0.636 against 0.570 (low) and 0.595 (medium), with overlapping intervals. GPT-5.4 mini is higher on Kaggle: 0.683 against 0.598 at OG's low effort and 0.490 with reasoning off. |
| Models that blunder less carry a stronger signal | **Suggestive** | Across the 43 models, Spearman −0.69 (p < 0.001) between blunder rate and matched AUC. This is cross-model and confounded by opponent strength and by base rate. |
| The signal fades as models reason more | **Not supported** across models; **not testable** within a model | Across models, median reasoning tokens against matched AUC gives Spearman −0.28 (p = 0.07). Kaggle records only each provider's default effort, so OG's Luna-high result (0.49) cannot be tested here. Kaggle's Luna (default effort) gives 0.636. |
| "Only thinking models carry the signal" | **Not testable** | Every Kaggle model reasons on 64 to 100% of its moves. There is no non-thinking contrast like OG's Haiku 4.5 or gpt-5.4-mini with reasoning off. |

Observational only. Kaggle's games are LLM against LLM, so each model faces different opponents and reaches different positions.

## Data

- 10,992 episode files (538 MB zip, 4.8 GB unzipped), downloaded on the VM with the Kaggle API. Every game was replayed with python-chess against the episode's own state history, and no game failed to replay (`extract_log.txt`).
- 946,931 LLM moves. 867,696 of them (92%) carry `call_details` telemetry; only those are analysed.
- 631,813 unique positions were graded.
- 495,386 contested moves with telemetry (|eval before| ≤ 400 cp at depth 14). 26,908 of them are blunders.
- 43 agent names covering 45 model ids. "Gemini 4 Carbon" and "Grok 4.3" each appear under two ids; they are grouped by agent name. Every model has at least 178 contested blunders.

Per move, telemetry is taken from Kaggle's `call_details`:
- latency is the sum of `duration_secs` over the move's calls, a retry after an illegal answer included;
- time to first token is the first call's `first_token_secs`;
- prompt, generation and reasoning tokens are summed over the calls.

Prompts, responses and reasoning text are not kept, only the length of the visible thoughts.

## Method (the same as OG unless stated)

- **Engine.** Stockfish 15.1 from Debian 12 apt, the build OG's difficulty pass used. Threads 1, Hash 64, a fresh hash for every search.
- **Labels.** As in OG's `internal/game/grade.go`:
  - every position is evaluated at depth 14 (the OG grader's depth) from the side to move;
  - the win-chance drop is measured on the Lichess [-1, 1] scale;
  - a blunder is a drop of 0.3 or more; a mate scores as mate, and a stalemate or a draw OpenSpiel declared scores 0.
  - **Depth 14 searched a median of 100,950 nodes per position** (mean 136,855; p10 13,405; p90 295,026). That is about 3.4 times the paper scout pilot's 30,000-node setting. 14% of positions finish depth 14 in under 30,000 nodes; those are simple positions.
- **Label check at depth 20.** 8,000 random contested moves were re-graded at depth 20 (median 821,468 nodes per position; `label_check_depth20.md`):
  - blunder-label agreement 98.8%, Cohen's kappa 0.882;
  - 92.5% of depth-14 blunders are also blunders at depth 20;
  - the blunder rate is 5.34% at depth 14 against 5.78% at depth 20.
- **Difficulty.** OG's measures (`og-difficulty/code/difficulty.py`): depth 4 and depth 8 evals, depth-12 MultiPV 10, and every legal move's child scored at depth 8. These were computed for the 204,981 contested positions that an LLM move with telemetry was played from (`code/build_table.py` is unchanged from OG).
  - The difficulty index is per model: out-of-fold logistic blunder risk from the nine measures (5-fold, grouped by game, 5 repeats, the same seeds as OG).
  - A second, engine-only score is not fitted on labels: the mean percentile rank of `frac_blunder_moves`, `-n_safe_wc30`, `wc_swing_8_14` and `-frac_ok_wc10`, as in the paper scout.
- **Matched AUC** (`og-runs-difficulty-tab/code/analysis3.py`): pooled within-stratum AUC, weighted by blunder × non-blunder pairs, with strata of fewer than 5 of either class dropped.
  - Strata are 11 move-number bins (m11), 11 bins × difficulty-index tertiles (m11xdiff, the headline), or 11 bins × engine-only tertiles (m11xeng).
  - The 95% intervals come from 200 bootstrap reps over whole games.
  - The pooled estimate uses strata within each model.
- **Held-out gain.** Grouped 5-fold out-of-fold AUC of position + difficulty + trace, minus position + difficulty. Trace = log latency, log time to first token, log output, reasoning and prompt tokens, number of calls, and finish = length. The interval is a paired bootstrap over games.

## Results

The full tables are in `tables.md`, `kaggle_per_model.csv`, `kaggle_pooled.csv` and `og_comparison.csv`.

**Pooled over 43 models (495,386 contested moves, 26,908 blunders):**

| Signal | Matched on move number | … and difficulty index | … and engine-only difficulty |
|---|---|---|---|
| Latency | 0.669 [0.665, 0.673] | **0.666 [0.662, 0.670]** | 0.675 [0.671, 0.679] |
| Reasoning tokens | 0.673 [0.669, 0.677] | 0.669 [0.666, 0.673] | 0.679 [0.675, 0.683] |
| Output tokens | 0.673 [0.670, 0.677] | 0.669 [0.666, 0.673] | 0.679 [0.675, 0.683] |
| Time to first token | 0.669 [0.666, 0.673] | 0.665 [0.661, 0.670] | 0.675 [0.671, 0.679] |
| Number of calls | 0.503 [0.502, 0.504] | 0.503 [0.502, 0.504] | 0.504 [0.502, 0.504] |

Number of calls is close to chance. 99.19% of the 495,386 contested moves used one call and 4,034 used two (a retry after an illegal answer). Per model the matched AUC (m11xdiff) is 0.495 to 0.541, median 0.501. In 9 of the 43 models the interval excludes 0.5, and the largest is Claude Opus 4.8 at 0.541 [0.526, 0.555]. The pooled AUC is 0.503, so a retry carries a very small signal, far below latency or tokens. The per-model values are in `kaggle_per_model.csv` (`n_calls_*` columns) and `tables.md`.

Matching on difficulty barely moves the Kaggle AUCs: the median per-model change from m11 to m11xdiff is −0.004. OG's real-1 Sonnet 5.5 dropped by 0.02 under the same control. The engine-only score, which is not fitted on labels, gives slightly higher AUCs than the fitted index, so the result does not depend on the fitted index.

**The models in both datasets:** latency, matched on move number × difficulty tertiles, 95% CI.

| Model | OG run | OG (n contested / blunders) | Kaggle (n / blunders) |
|---|---|---|---|
| Claude Opus 5.5 | real-3 medium | 0.666 [0.626, 0.723] (2,247 / 184) | 0.665 [0.639, 0.690] (8,718 / 447) |
| Claude Sonnet 5.5 | real-1 | 0.646 [0.609, 0.677] (5,568 / 427) | 0.672 [0.654, 0.694] (11,460 / 739) |
| Claude Sonnet 5.5 | real-3 medium | 0.657 [0.610, 0.718] (1,887 / 195) | same |
| Claude Haiku 5.5 | real-1 / real-2 medium / real-3 low / high | 0.604 / 0.631 / 0.593 / 0.595 | 0.617 [0.598, 0.637] (9,931 / 948) |
| GPT-6 Luna | real-3 low / medium / high | 0.570 / 0.595 / **0.492** | 0.636 [0.612, 0.663] (6,829 / 684) |
| GPT-5.4 mini | real-1 (reasoning off) / real-2 low | 0.490 / 0.598 [0.551, 0.638] | 0.683 [0.655, 0.712] (4,656 / 499) |

Kaggle's run of each model is at the provider's default effort ("@default" in the model ids). It is against other LLMs, with Kaggle's prompt and no tools. OG's runs play Stockfish at about 1400 Elo with OG's prompt and the `legal_moves` and `threats` tools. Despite these differences, the Anthropic models reproduce within the intervals. Kaggle's GPT-5.4 mini (median 9,727 reasoning tokens per move) reasons far more than OG's low-effort run, which may explain its higher AUC.

## Deviations from the plan

- **Machine.** c3d-highcpu-30 (30 vCPU, the closest compute-optimised spot shape to 32 and the cheapest per core in us-central1), not 32 vCPU.
- **Model count.** 43 agent names and 45 model ids, not the 46 the scout's sample suggested.
- **Depth.** Fixed depth 14 rather than a node limit, to match the OG grader. It is deeper than the pilot's 30k nodes for 86% of positions. The depth-20 check was added because the budget allowed it.
- **Difficulty coverage.** Difficulty was computed only for contested positions that a move with telemetry was played from (204,981), not for every position. That is all the analysis uses.
- **Pooled subsets.** The "reasoning share > 50%" pooled subset in `kaggle_pooled.csv` equals "all models", because every Kaggle model reasons.
- **Not done.** No Lichess human baseline, and no within-position test: the Kaggle positions are not repeated by design.

## Cost and timing

One spot VM, `og-kaggle-replication` (c3d-highcpu-30, us-central1-a, 50 GB balanced disk). It had a 6-hour max run duration and was deleted on stop. A private bucket held the checkpoints.

| Stage | Time (UTC) |
|---|---|
| VM created | 03:04:41 |
| Download | 03:05:53 to 03:05:58 |
| Extraction | 03:05:58 to 03:09:46 |
| Depth-14 pass: 631,813 positions | 03:09:46 to 04:23:13 (72 min) |
| Difficulty pass: 204,981 positions | 04:23:13 to 05:53:06 (90 min) |
| Depth-20 check | 05:53:17 to 06:01:32 |
| Analysis, then packing | 06:01:32 to 06:06:59 |
| VM and bucket deleted, verified | 06:10:49 |

Estimated spend, at list spot prices from the Cloud Billing catalogue:
- 3.10 VM-hours at $0.279 an hour ($0.213 vCPU, $0.056 RAM, $0.007 disk, $0.003 IP) is $0.87;
- about 0.5 GB of egress to the Mac is $0.06;
- bucket storage is under $0.01.

The total is **about $0.93 of the $20 approved**.

The Kaggle token was piped to the VM over SSH, never printed, and deleted from the VM right after the download. Its absence was verified before the VM was deleted. No firewall rule was added or changed.

## Files

- `kaggle_per_model.csv`: one row per model, with blunders, difficulty AUC, the matched AUCs of all five signals (latency, reasoning, output tokens, time to first token, number of calls) (m11, m11xdiff, m11xeng) with intervals and coverage, and the held-out gain.
- `kaggle_pooled.csv`, `og_comparison.csv`, `tables.md`: the pooled estimates, the OG comparison, and every table above.
- `rho_per_model.csv`: per model, the Spearman correlation of latency with reasoning tokens and with time to first token, and the median share of latency spent before the first token.
- `label_check_depth20.md`: the depth-20 label check.
- `og_run_overall.csv`: OG's per-run results (from `og-runs-difficulty-tab/out/all/run_overall.csv`), the comparison input.
- `raw/kaggle_moves.csv.gz`: every graded LLM move (946,931). It has the ids, mover, opponent, SAN and UCI, `pos_before` and `pos_after`, the evals, win-chance drop, class, depth-14 best move and telemetry.
- `raw/kaggle_positions.csv.gz`: every graded position (631,813). It has the FEN, depth-14 eval, best move and nodes, plus the OG difficulty measures where computed.
- `code/`:
  - `extract.py` (episodes to moves);
  - `plan.py` (work order, labels, depth-20 sample);
  - `grade.py` (resumable Stockfish passes);
  - `build_table.py` (unchanged from OG);
  - `analysis.py`, `deepcheck.py` and `pack.py`;
  - `vm_startup.sh`, `vm_run.sh` and `vm_after.sh` (the VM job).
- `extract_log.txt`, `vm_run_log.txt`, `analysis_log.txt`: the logs.

## Reproduce

On a Debian 12 machine with `apt install stockfish` (15.1) and a venv with `chess numpy scipy scikit-learn pandas kaggle`, run `code/vm_run.sh gs://<bucket>` and then `code/vm_after.sh gs://<bucket>`. They need a Kaggle API token at `/opt/og/kaggle_token`, which is deleted after the download, and the code under `/opt/og/code`.

To re-run only the analysis from the committed files, rebuild `graded_moves.jsonl.gz` and `difficulty_table.csv` from the two `raw/` CSVs, or run `analysis.py` on the VM outputs.

The local rerun that added number of calls reproduced every matched-AUC value and interval exactly. The held-out-gain columns (`oof_pos_diff_trace`, `oof_gain` and their intervals) moved by at most about 2e-6 in 5 models, from solver floating-point noise, so no number shown to 3 decimals changed.

The dataset is CC BY 4.0: Kaggle, "Chess Text Gameplay" (Game Arena). Attribution is required when the derived data is shared.

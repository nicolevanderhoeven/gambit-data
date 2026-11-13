# Position difficulty as a control for "can traces predict a blunder?" (real-1 follow-up)

Scout report, 2026-11-12. Inputs: the real-1 runs (`data/og-real-runs/<model>/data/moves.jsonl`, four API models) and Qwen3-14B (`data/og-qwen-runs/qwen3-14b-awq/data/moves.jsonl`). Sonal's repo (`sonalgaud12/Observability-Gambit` at `f9bc7e2`) was read only, for the feature and grader definitions. No model or API calls, no spend; only local Stockfish. Nothing pushed, no PRs, no comments.

## Findings

1. **Position difficulty is a strong predictor of blunders, and it is bigger than the trace signal.** Using only Stockfish-derived difficulty features, the out-of-fold AUC for "will this move be a blunder" is **0.77 to 0.79** for all five models. The blunder rate climbs from 0.4 to 3.9% in the easiest fifth of positions to 20 to 48% in the hardest fifth. Adding difficulty to the repo's position features lifts held-out AUC by +0.12 (Sonnet 5.5), +0.065 (Haiku 5.5), +0.055 (gpt-5.4-mini), +0.022 (Haiku 4.5), +0.018 (Qwen). The trace features never added more than +0.07 on their own.
2. **The thinking models do slow down on hard positions**, so the worry in the real-1 report was justified. Spearman correlation of log-latency with the difficulty index: Qwen +0.55, Haiku 5.5 +0.47, Sonnet 5.5 +0.34, Haiku 4.5 +0.25, gpt-5.4-mini +0.22. Output tokens correlate +0.35 to +0.58.
3. **But the trace signal does not go away once difficulty is controlled for. It shrinks, by an amount that depends on the model and on how you measure it.**

   | | Haiku 4.5 | gpt-5.4-mini | Sonnet 5.5 | Haiku 5.5 | Qwen3-14B |
   |---|---|---|---|---|---|
   | Latency AUC matched on move number (11 bins) | 0.441 | 0.516 | 0.667 | 0.618 | 0.599 |
   | ... also matched on difficulty (tertiles of the index) | 0.447 | 0.490 | **0.646** | **0.604** | **0.591** |
   | Adjusted OR per 1 SD log-latency, real-1 controls | 0.94 | 1.18 | 2.91 | 2.61 | 2.41 |
   | ... plus difficulty controls | 0.94 | 1.16 | **2.44** | **2.59** | **2.03** |
   | Adjusted OR per 1 SD log output tokens, real-1 controls | 1.04 | 1.31 | 3.65 | 3.16 | 3.98 |
   | ... plus difficulty controls | 1.02 | 1.25 | **2.96** | **3.11** | **3.23** |
   | Held-out AUC gained by adding the trace block to position features (C-A) | +0.001 | +0.001 | +0.072 | +0.037 | +0.016 |
   | ... to position + difficulty (D-B) | -0.001 | +0.004 | **+0.024 [+0.013, +0.034]** | **+0.028 [+0.016, +0.040]** | **+0.011 [+0.003, +0.020]** |
   | Share of the trace gain that survives | none to start with | none to start with | 33% [24, 46] | 76% [58, 116] | 68% [39, 116] |
   | Likelihood-ratio p for the trace block, given position + difficulty | 0.73 | 0.027 | 1e-20 | 9e-19 | 4e-11 |

   - **Haiku 5.5: most of the signal survives** (76% of the held-out gain, OR 2.61 to 2.59, matched AUC 0.618 to 0.604).
   - **Sonnet 5.5: a real but smaller signal.** The odds ratio and matched AUC lose a few points (2.91 to 2.44; 0.667 to 0.646), but the incremental held-out AUC falls to a third (+0.072 to +0.024), because difficulty alone already takes the position-only model from 0.689 to 0.811, leaving less room. The remaining gain is still clearly above zero.
   - **Qwen3-14B (thinking off): the weakest case.** Matched AUC and ORs mostly survive, but the part of latency that difficulty does not explain has an AUC of 0.514 [0.469, 0.553], so its latency is largely a difficulty proxy; output tokens keep a small independent gain (+0.011). Qwen's latency is also noisy (shared GPU).
   - **Haiku 4.5 and gpt-5.4-mini: nothing before, nothing after.** gpt-5.4-mini's trace block has a nominal LR p of 0.027 but adds +0.004 AUC [-0.002, +0.009]; I would not call that a signal.
4. **"Slowdown beyond what the position explains" still carries information for the thinking models.** Regressing log-latency on move number, position features and all difficulty features and taking the residual, the residual's move-matched AUC is 0.601 [0.564, 0.628] for Sonnet 5.5 and 0.583 [0.548, 0.621] for Haiku 5.5 (raw latency: 0.667, 0.618). So a model that is slower than usual *for that kind of position* is more likely to be about to err. For Qwen it is 0.514 (no signal), for Haiku 4.5 0.431 and gpt-5.4-mini 0.502.
5. **The signal is not confined to the hardest positions.** For Sonnet 5.5 the move-matched latency AUC is 0.647 in the middle difficulty tertile and 0.648 in the hardest tertile; for Haiku 5.5 0.595 and 0.607. The easiest tertile has only about 1 to 2% blunders (CIs too wide to say anything).

### What the talk can now claim

- **Can claim:** "For models that think before answering (Sonnet 5.5, Haiku 5.5), how long they take on a move predicts a blunder *even among positions of the same difficulty and move number*: matched AUC about 0.60 to 0.65, odds ratio about 2.4 to 3.1 per standard deviation of log-latency or output tokens. Controlling for Stockfish's own measure of how hard the position is cuts that effect somewhat (about a sixth of the Sonnet 5.5 log odds ratio, almost none of Haiku 5.5's) but does not remove it." This is a stronger claim than before, because the "it's just harder positions" explanation has now been tested, and it explains part but not all.
- **Can claim:** "Position difficulty itself is the single best predictor of a blunder (AUC about 0.78), and traces add a few AUC points on top of it for the thinking models (+0.024 Sonnet 5.5, +0.028 Haiku 5.5)." Honest framing for the talk: the telemetry is a supplement, not the main predictor.
- **Can claim:** "For non-thinking models (Haiku 4.5, gpt-5.4-mini), latency and tokens carry no blunder signal beyond position, with or without difficulty."
- **Cannot claim:** that traces *cause* or reliably *warn of* blunders. Everything here is observational. It is still possible that both slowness and blunders come from a factor I did not measure (for example, positions that are hard for an LLM in ways Stockfish does not rank as hard, such as long tactical lines or unusual structures).
- **Cannot claim:** a deployable warning system. The incremental AUC is +0.01 to +0.03 over a model that already knows the position difficulty, and difficulty needs an engine on every position, which a normal LLM-observability setup does not have. Without an engine, the position-only baseline is the relevant comparison, and there the trace gain is +0.04 to +0.07 (Haiku 5.5, Sonnet 5.5).
- **Say with care:** the repo's own fixed 30% test split (D2 below, 54 to 76 held-out games) shows no gain from traces over position + difficulty for Sonnet 5.5 (0.841 to 0.843). The five-fold cross-validated estimate above uses all games and has tighter intervals; quote the cross-validated number, and mention that a small fixed split can disagree.

## Method

**Positions.** The 30,482 agent moves across the five models contain 12,882 contested moves (|eval before| <= 400 cp, the repo's definition and the only moves that real-1 analysed) on **9,935 unique positions** (`fen_before`). All of them were analysed; every contested move joins to a difficulty row (0 dropped, see `analysis_tables.md` section A).

**Engine.** Stockfish 15.1 from a local Docker image (`og-difficulty-sf`, Debian bookworm apt Stockfish, the same source as the repo's image; `Threads 1`, `Hash 64`, as in the repo's `runner.go:121`), a fresh hash for every search so results do not depend on order. The image was built only for this task and removed at the end. Sanity check against the grader: my depth-14 evaluation of `fen_before` correlates with the stored `eval_before_cp` at 0.993 to 0.995, within 25 cp in 86 to 94% of positions (the stored values came from searches that kept hash state between moves, so exact equality is not expected).

**Difficulty measures** (all properties of the position, none depends on the move the model played, so there is no leakage from the label):

| Measure | Definition | Why this choice |
|---|---|---|
| (a) `n_near_25/50/100` | Number of moves, among the top 10 lines of a depth-12 MultiPV search, whose score is within 25/50/100 cp of the best | **50 cp is the primary margin**: it is about the repo's "inaccuracy" threshold (0.1 drop on the winning-chance scale = 54 cp from an equal position), so "n_near_50" counts the moves that would not even be flagged. Depth 12 and 10 lines because MultiPV 10 at depth 14 took 4 to 20x longer in a test (2.5 to 11 s per position on this loaded laptop). The 25 and 100 cp counts are in the table but not used in the models. 22% of positions saturate (all 10 lines within 50 cp; true count >= 10), flagged `n_near_50_saturated`. |
| (b) `swing_8_14_cp`, `wc_swing_8_14` | Absolute change in the side-to-move's eval between a depth-8 and a depth-14 search, in cp and on the repo's winning-chance scale | Depth 14 is the grader's depth, so this says how much the eval moves between a shallow look and the label-quality look; depth 8 is shallow enough to be often wrong (the best move changes in 38% of positions) and cheap. `swing_4_14` and the best-move-changed flags (`best_changed_8_14`, `best_changed_4_14`) use depth 4 and 8. |
| (c) `gap_top2_cp` | Best minus second-best line (depth 12), capped at 500 | How forced the best move is (500 = only move or huge gap). |
| (d) `frac_blunder_moves`, `frac_ok_wc10`, `n_ok_wc10`, `n_safe_wc30` | Every legal move scored by a depth-8 search of the resulting position; fraction of legal moves that would lose >= 0.3 (blunder) or < 0.1 (not even an inaccuracy) of winning chances relative to the best legal move | The only measure covering all legal moves ("how many ways are there to go wrong"). Depth 8 for cost. |
| `abs_eval` | the stored `eval_before_cp` in pawns | an engine-derived facet of difficulty; dropped in a sensitivity variant |

The **difficulty index** is a logistic regression of "blunder" on the nine measures `log n_near_50, log gap, wc_swing_8_14, wc_swing_4_14, best_changed_8_14, best_changed_4_14, frac_blunder_moves, frac_ok_wc10, abs_eval`, fitted per model with out-of-fold (5-fold, grouped by game, 5 repeats) predictions, so a move is never scored by a model that saw its game. A variant without `abs_eval` is reported alongside.

**Analyses** (script `code/analysis.py`, full output `analysis_tables.md`):
- *Matched AUC.* The real-1 stratified AUC (pooled within strata, weighted by blunder x non-blunder pairs, game-cluster bootstrap, 200 reps, strata with fewer than 5 of either class dropped) with strata made finer: move number alone (reproducing the real-1 numbers: 0.656, 0.602, 0.442, 0.506, 0.595 for latency), 11 move-number bins, and 11 bins x difficulty tertiles for each single measure and for the index. Coverage after dropping thin strata is 95 to 99% (printed in every cell).
- *Residual latency.* OLS of log-latency on move number (linear, square, log), position features and all difficulty measures; AUC of the residual, matched on move-number bins.
- *Logistic models* A position (repo's 4 features), B position + difficulty, C position + trace (the repo's trace features except the always-zero reasoning-token count), D position + difficulty + trace, E difficulty only, F trace only. Standardised, L2, class-balanced; 5-fold grouped cross-validation, 5 repeats averaged; CI = bootstrap over games, paired for differences. Also the likelihood-ratio test of the trace block (unpenalised, in sample), and a replay of the repo's own split (FNV-1a hash of the game id, 30% held out, section D2: it reproduces the real-1 game counts 65 and 56 and the position/position+trace AUCs 0.723/0.750 and 0.724/0.768 against real-1's 0.721/0.750 and 0.721/0.764, within 0.004, for Sonnet and Haiku 5.5).
- *Adjusted odds ratios* per 1 SD of log-latency / log output tokens with the real-1 controls and with difficulty added (100 bootstrap reps).
- *Where the signal lives:* latency AUC within difficulty-index tertiles.

## Numbers

Full tables with confidence intervals: `analysis_tables.md`. The most useful ones:

**Contested moves and sanity (section A).** Haiku 4.5 1,338 moves / 272 blunders; gpt-5.4-mini 1,407 / 290; Sonnet 5.5 5,568 / 427; Haiku 5.5 3,355 / 373; Qwen3-14B 1,214 / 264.

**Difficulty distribution (9,935 positions).** Legal moves: median 33. `n_near_50`: median 4; exactly 1 near-best move in 1,993 positions (20%); 10 or more in 2,177 (22%). Best move at depth 8 differs from depth 14 in 38% of positions; median eval swing 20 cp, mean 31 cp.

**Blunder rate by difficulty-index quintile (Q1 easiest to Q5 hardest) and AUC of the index alone:**

| Model | Q1 | Q2 | Q3 | Q4 | Q5 | AUC |
|---|---|---|---|---|---|---|
| Haiku 4.5 | 1.1% | 5.2% | 20.5% | 31.8% | 42.9% | 0.786 |
| gpt-5.4-mini | 3.9% | 5.7% | 18.9% | 27.0% | 47.5% | 0.782 |
| Sonnet 5.5 | 0.5% | 1.8% | 4.8% | 11.3% | 19.8% | 0.787 |
| Haiku 5.5 | 0.7% | 5.2% | 7.0% | 15.8% | 26.8% | 0.765 |
| Qwen3-14B | 0.4% | 6.6% | 24.4% | 33.3% | 44.0% | 0.784 |

Single measures alone: AUC of fewer near-best moves 0.64 to 0.73, of eval swing 0.59 to 0.63, of the fraction of blunder moves 0.77 to 0.80.

**Held-out AUC, 5-fold grouped CV (section D):**

| Model | A position | B + difficulty | C + trace | D + difficulty + trace | E difficulty only | F trace only |
|---|---|---|---|---|---|---|
| Haiku 4.5 | 0.794 | 0.816 | 0.795 | 0.815 | 0.786 | 0.789 |
| gpt-5.4-mini | 0.743 | 0.798 | 0.744 | 0.802 | 0.782 | 0.726 |
| Sonnet 5.5 | 0.689 | 0.811 | 0.761 | **0.835** | 0.787 | 0.746 |
| Haiku 5.5 | 0.724 | 0.789 | 0.761 | **0.817** | 0.765 | 0.731 |
| Qwen3-14B | 0.798 | 0.816 | 0.814 | 0.827 | 0.784 | 0.807 |

Intervals (about +/- 0.025 to 0.03 on each cell) are in `analysis_tables.md`. Difficulty adds to position+trace as well: +0.074 Sonnet 5.5 [0.060, 0.090], +0.056 Haiku 5.5, +0.058 gpt-5.4-mini, +0.020 Haiku 4.5, +0.013 Qwen (CI includes 0).

**Move-matched AUC, output tokens, same 6 coarse move bins, without then with the difficulty index in quintiles** (these use the coarse bins, which give a more generous baseline than the 11-bin table in the findings; the drop is the point): Haiku 4.5 0.559 to 0.493; gpt-5.4-mini 0.617 to 0.558; Sonnet 5.5 0.662 to 0.637; Haiku 5.5 0.626 to 0.609; Qwen 0.711 to 0.635. Latency: 0.497 to 0.455, 0.560 to 0.527, 0.662 to 0.637, 0.627 to 0.610, 0.705 to 0.629. Qwen drops the most; its coarse-bin baseline is higher than its 11-bin one, so part of that drop is the coarse bins leaving move-number variation inside each stratum.

**Latency AUC by difficulty tertile (11 move bins), easy / medium / hard:** Sonnet 5.5 0.545 [0.357, 0.772] / 0.647 [0.592, 0.706] / 0.648 [0.615, 0.689]; Haiku 5.5 0.749 [0.179, 0.819] / 0.595 [0.538, 0.654] / 0.607 [0.555, 0.643]; Qwen n/a / 0.582 / 0.599; Haiku 4.5 and gpt-5.4-mini 0.41 to 0.53 throughout.

## Caveats and limits

- **Observational.** Same as the real-1 report; controlling for measured difficulty is not the same as controlling for all difficulty.
- **Difficulty here is Stockfish's difficulty.** Positions that are hard *for an LLM* but not for an engine (for example needing a long calculation) are not captured; whatever is left in the trace signal may include those. This is also why the surviving signal should not be called causal.
- **Possible over- and under-control.** The index is fitted on the blunder label per model, so it is the model's own empirical blunder-proneness in that kind of position. If a model slows down because it recognises a hard position, that is a signal the monitor would legitimately like to keep, and the index removes it; this makes my "survives" numbers conservative. On the other hand, the tertile and quintile strata are coarse, leaving residual confounding within strata, which makes them optimistic. The logistic and odds-ratio views use difficulty continuously, and agree with the strata on the direction. I did not test other margins or depths beyond the ones in the table; `n_near_25` and `n_near_100` are computed but not used.
- **Shared engine and depth with the label.** Difficulty and the blunder label both come from the same Stockfish at about the same depth, so positions where the engine's eval is unstable (large swing) also have noisier labels. I did not separate the two.
- **Depth shortcuts.** The near-best count uses depth 12 (not the grader's 14) and the all-legal-moves fraction uses depth 8, both to keep the sweep to under 2 hours on 4 CPUs of a loaded laptop. The saturation at 10 lines affects 22% of positions at the 50 cp margin (51% at 100 cp).
- **Selection.** Only positions the models reached against a 1400-Elo Stockfish; stronger models reach later positions, and the contested filter excludes decided games. Move number was matched, game phase beyond that was not.
- **Small cells.** The easy tertile has 1 to 4% blunders, so the "easy position" AUC intervals are very wide; Haiku 4.5 has only 272 blunders and gpt-5.4-mini 290, so "no signal" means "no signal detectable at this size" (CIs on matched AUCs are about +/-0.05).
- **Qwen** was run on a shared GPU with thinking off, so its latency is noisier than the API models'.
- The repo's own fixed split gives a different (smaller, and not significant) trace gain for Sonnet 5.5 than the cross-validated one; both are in the tables.

## Recommendations

1. **For the talk:** use the claims above, in that order: difficulty is the main predictor; traces add a modest, real, partly-surviving signal for thinking models; nothing for non-thinking ones. Quote Sonnet 5.5 and Haiku 5.5 numbers with difficulty controlled (OR about 2.4 to 2.6 per SD of latency; +0.024 to +0.028 AUC), not the raw 0.74.
2. **Cheap next step, no new model calls:** repeat the per-position sweep at the grader's own depth 14 for the MultiPV lines and with the 25 and 100 cp margins for the 9,935 positions (roughly 3 to 5 times the per-position cost of the depth-12 lines, so several more hours of laptop time at this load), to show the result is not an artefact of depth 12 or the 50 cp margin.
3. **If the talk wants a stronger causal story:** run the same positions through the models repeatedly at a fixed position set (the same FEN to every model, several samples each, so position difficulty is fixed by design and only the sampled thinking varies). That needs new model calls (Sonnet 5.5 cost about $0.014 per move in real-1, so about $7 per 500 moves; order of magnitude only; not run).
4. **Upstream suggestion, only for Sonal's consideration (nothing proposed):** `gambit analyze` could emit a difficulty control next to the position model when Stockfish is available; the per-position table here uses only data the repo already records plus a Stockfish call.

## Reproduce

All scripts are in `code/`. The container image is built only for this task (name `og-difficulty-sf`; `code/Dockerfile`).

```
docker build -t og-difficulty-sf code/                       # Stockfish 15.1 + python-chess + scikit-learn
python3 code/uniq.py                                         # dedupe contested FENs -> out/fens_contested.txt (9,935)
docker run --rm -v $PWD:/w og-difficulty-sf python difficulty.py out/fens_contested.txt out/difficulty_raw.jsonl 4
python3 code/build_table.py out/difficulty_raw.jsonl out/difficulty_table.csv      # = difficulty_by_position.csv
docker run --rm -v $PWD:/w -v /Users/nic/git/firstmate/data:/data:ro og-difficulty-sf python analysis.py out/difficulty_table.csv out/res 200
```

Timings on the shared laptop (load average 27 to 166 at the time): about 1 position/s with 4 workers (single-line d14 about 0.5 s; whole per-position budget about 3 s of one core), 9,935 positions in under 1 h 45 min (started 17:19, done before 19:01 local); the analysis with 200 bootstrap reps took 41 seconds on 6 CPUs once the engine sweep was no longer competing for them.

Intermediate checks run: the engine sweep was timed before choosing depths (d14 single line 0.47 s; d14 MultiPV 20 about 11 s under load, hence MultiPV 10 at depth 12); `analysis.py` was dry-run once on a **random placeholder** difficulty table to test the code paths (its numbers were discarded and appear nowhere in the report), and it reproduced the real-1 move-matched AUCs and repo split sizes before the real table was used.

## Files (`/Users/nic/git/firstmate/data/og-difficulty/`)

- `report.md` (this file)
- `difficulty_by_position.csv`: one row per unique contested position (9,935): FEN, legal move count, `n_near_25/50/100` (+ saturation flags), `gap_top2_cp`, depth-4/8/14 evals, eval swings in cp and on the winning-chance scale, best-move-changed flags, `n_ok_wc10`, `frac_ok_wc10`, `n_safe_wc30`, `frac_blunder_moves`. Join to `moves.jsonl` on `fen_before` = `fen`.
- `stratified_auc.csv`: stratified AUC tables, per model x feature x strata variant, with 95% CI and pair coverage.
- `analysis_tables.md`: every table, as printed by the analysis (sections A to F), including the logistic models, LR tests, repo-split replay, odds ratios.
- `logistic_oof_auc.csv`: out-of-fold AUC per model and logistic specification.
- `raw/difficulty_raw.jsonl.gz`: the raw engine output per position (MultiPV lines, child evals).
- `code/`: `Dockerfile`, `uniq.py`, `difficulty.py`, `build_table.py`, `analysis.py`.
- Scanned for key material (API-key, token, Bearer and private-key patterns) before finishing: 0 hits. The files contain only chess positions and statistics. This is a pattern scan, not a guarantee.

## Cleanup

All Docker resources I created (containers `og-difficulty-run`, `og-difficulty-analysis`, `og-difficulty-timing`, `og-difficulty-test`, and the image `og-difficulty-sf`) were removed; no compose projects or volumes were created. I did not touch other containers.

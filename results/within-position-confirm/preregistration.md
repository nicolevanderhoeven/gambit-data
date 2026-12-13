# Within-position confirmation: pre-registration

Written and committed on 12 Dec 2026, **before the main run**. The commit that adds this file comes before the commit that adds any main-run data, so the git history shows the order. Before it, a smoke test (12 samples) and a dry run (480 samples) were run for plumbing and pricing only; their numbers are below. No association between think length and blunders was computed on them, and their samples are not part of the analysis.

## Question

The within-position pilot ([`../within-position-pilot`](../within-position-pilot/)) asked the same OG position 8 times per model. Within a position, the longer think was *less* often the blunder: within-position AUC of output tokens 0.449 for Claude Haiku 5.5 medium and 0.418 for GPT-6 Luna medium, against 0.655 and 0.605 pooled over positions on the same samples. Its limits: two settings, two vendors, one effort level each, and a hard-enriched position mix.

**This confirmation asks whether that reversal holds for a third vendor (Gemini), for the paper's headline setting (Claude Opus 5.5 medium, OG pooled AUC 0.666), for one model at two reasoning levels (Claude Sonnet 5.5 low and high), and on positions mixed the way the OG games met them (the natural mix).**

## Hypotheses

- **H1 (primary, pooled):** over the four new settings on the hard mix, the pair-weighted within-position AUC of output tokens is below 0.5 (the pilot's reversal replicates).
- **H2 (per cell):** in each of the six new cells (below), the within-position AUC differs from 0.5; the pilot's direction predicts below 0.5.
- **H3 (natural mix):** for Haiku 5.5 medium and Luna medium, the within-position AUC is below 0.5 on the natural mix too.

## Cells

A cell is a setting on a position mix. Six new cells are sampled; the pilot's two cells are reused unchanged, not re-sampled.

| Cell | Model, API, setting | Positions | Status |
|---|---|---|---|
| `opus-medium/hard` | Claude Opus 5.5 (`claude-opus-5-5`), Anthropic Messages API, `output_config.effort` medium | hard mix | new |
| `gemini-medium/hard` | Gemini 3.8 Flash (`gemini-3.8-flash`), Gemini API (generativelanguage, `google-genai` 3.9.0, not Vertex AI; the Gemini API has no region setting), `thinking_level` MEDIUM with `include_thoughts` | hard mix | new |
| `sonnet-low/hard` | Claude Sonnet 5.5 (`claude-sonnet-5-5`), effort low | hard mix | new |
| `sonnet-high/hard` | Claude Sonnet 5.5, effort high | hard mix | new |
| `haiku-medium/natural` | Claude Haiku 5.5, effort medium (the pilot's client and setting) | natural mix | new |
| `luna-medium/natural` | GPT-6 Luna, OpenAI Responses API, reasoning effort medium (the pilot's client and setting) | natural mix | new |
| `haiku-medium/hard`, `luna-medium/hard` | the pilot's 4,744 + 4,744 kept samples on its 593 positions | hard mix | reused |

Gemini 3.8 Flash was chosen as the current Gemini model in the same tier as Haiku and Luna: the Gemini API lists it with thinking, it reports thought tokens (`thoughts_token_count`) and returns thought summaries, and Google describes it as its most intelligent Flash model. Gemini 4 Carbon (most capable) and Gemini 4 Hydrogen were smoke-tested at about USD 0.023 and 0.016 per sample, against 0.007 for 3.8 Flash.

Strong models are not run on the natural mix. There they blunder in about 0 to 3% of samples (dry run below), so almost no position has both a blunder and a non-blunder among its 8 samples, and a ±0.03 interval would need several thousand positions per setting.

## Method kept from the pilot

Everything that makes the two studies combine is the pilot's: the runner's decision loop, prompt, tools (`legal_moves`, `threats`), 2 tool rounds, 3 illegal-move retries and fallback; K = 8 samples per position; the 16,384-token cap per call; provider-default temperature; streaming calls; Stockfish 15.1 (Debian 12 build) depth 14, Threads 1, Hash 64, blunder = win-chance drop ≥ 0.3, contested = |eval| ≤ 400 cp, the nine difficulty measures; the exclusions; the pair-weighted within-position AUC with a bootstrap over positions and a permutation test within positions; Holm correction; every secondary analysis. The changes to the code are listed in each file's docstring:

- `code/runner.py`: the new settings and the Gemini client; a hard spend cap over the whole confirmation (below); the usage of calls finished before a transport error is now priced and counted; refusals are counted with their category.
- `code/grade.py`: reads several, gzipped or CSV input files.
- `code/analysis.py`: the pilot's statistics per cell (validated: on the pilot's committed data it gives the pilot's numbers exactly), plus the pooled tests and contrasts below.
- `code/select_natural.py`, `code/select_extra_hard.py`, `code/plan.py`, `code/run_main.sh`: new (positions and sizing).

## Positions

- **Hard mix:** the pilot's 593 contested positions (phase 1), then up to **760 extra hard positions** (`raw/positions_hard_extra.jsonl.gz`, ids `h0000` to `h0759`) drawn with the pilot's method (`code/select_extra_hard.py`, seed 20261214): the same risk index, quintiles and allocation per quintile (61 / 91 / 137 / 190 / 281, easiest first), excluding the pilot's 600 and the natural positions. The pool keeps only positions whose Stockfish 15.1 depth-14 eval in the Hugging Face difficulty table is within 400 cp (the filter the pilot's Deviations said it lacked), so none should drop out. Ids are in random order, so any first n are a random subset of the draw.
- **Natural mix:** **1,000 positions** (`raw/positions_natural.jsonl.gz`, ids `n0000` to `n0999`; `code/select_natural.py`, seed 20261213) drawn by sampling OG contested agent moves uniformly (28,747 moves on 21,440 positions, with at least 2 legal moves and an HF depth-14 eval within 400 cp, the pilot's 600 left out), skipping repeats, so a position is drawn about as often as the OG agents met it. Each keeps the history of the game of the move that drew it. The risk index is the pilot's (refitted; every pilot position's risk and stratum checked equal). Per stratum, easiest first: 245 / 196 / 180 / 201 / 178 (the hard mix: 8 / 12 / 18 / 25 / 37%).

## Sizing and spend (fixed now)

**Cap: USD 450 of model calls in total, at list price from the reported usage**, including the USD 3.38 already spent on the smoke test and the dry run. List prices per million input / output tokens (reasoning billed as output): Opus 5.5 USD 4 / 20, Sonnet 5.5 2 / 10, Haiku 5.5 0.10 / 0.50, GPT-6 Luna 0.10 / 0.50, Gemini 3.8 Flash 0.75 / 3.75 (paid-tier standard price, valid through 31 Dec 2026).

The precision target is a 95% interval of about ±0.03 per cell. From the pilot, the half-width is about 1.91 / √(within-position pairs) (Haiku 2,688 pairs gave ±0.037, Luna 3,763 gave ±0.031). A beta-binomial fitted to the pilot's per-position blunder counts gives about 3.0 pairs per position at the new settings' hard-mix blunder rate (about 11% in the dry run), so ±0.03 needs about 1,350 positions per setting: the 593 of phase 1 plus about 760 extra.

| Dry run (20 positions x 2 samples per cell) | USD per sample | Blunder rate (n = 40) |
|---|---|---|
| Opus 5.5 medium, hard / natural | 0.0162 / 0.0157 | 12.5% / 2.5% |
| Gemini 3.8 Flash medium, hard / natural | 0.0072 / 0.0073 | 10% / 0% |
| Sonnet 5.5 low, hard / natural | 0.0062 / 0.0053 | 11% / 2.5% |
| Sonnet 5.5 high, hard / natural | 0.0099 / 0.0093 | 12.5% / 0% |
| Haiku 5.5 medium, natural | 0.0009 | 12.5% |
| GPT-6 Luna medium, natural | 0.0005 | 22.5% |
| (Haiku 5.5 low / high, hard; priced for an option not taken) | 0.0007 / 0.0014 | 15% / 20% |

Budgets per cell (the runner stops a cell at its budget; together USD 438.5, plus the 3.38 spent, leaves about USD 8 under the cap for samples in flight when a cell stops):

| Cell | Budget USD | Projected positions | Projected 95% half-width |
|---|---|---|---|
| `opus-medium/hard` | 174 | 1,353 | ±0.030 |
| `sonnet-high/hard` | 106 | 1,353 | ±0.030 |
| `gemini-medium/hard` | 77 | 1,353 | ±0.031 |
| `sonnet-low/hard` | 66 | 1,353 | ±0.030 |
| `haiku-medium/natural` | 9.5 | 1,000 | ±0.033 |
| `luna-medium/natural` | 5.5 | 1,000 | ±0.027 |

**Rule for the extra hard positions (`code/plan.py`):** each hard cell first samples the 593 phase-1 positions. Then the number of extra positions is what its remaining budget buys at its own phase-1 cost per sample with a 5% margin, n = min(760, ⌊(budget − spent) / (8 × cost per sample × 1.05)⌋), and the first n extra positions in id order are sampled. The rule reads only costs, never a move, a grade or a token count.

**Hard stop:** every runner sums the spend in every run directory (smoke test, dry run, all cells) at its start and every 20 samples, and starts no new sample once that total plus USD 3 reaches USD 450. A cell's own budget also stops it. If a cell stops early, the analysis runs on what was collected (positions with fewer than 8 samples are kept; a sensitivity analysis uses only positions with all 8) and the shortfall is reported. If the projected total passes USD 450, positions are cut, not the cap.

There is no interim look at the outcome: the analysis runs once, after every cell finishes. The run order is shuffled within each cell, and all six cells run at the same time (`code/run_main.sh`).

## Data kept and exclusions (the pilot's, fixed now)

- **Positions:** only those whose recomputed depth-14 eval has |cp| ≤ 400.
- **Samples:** kept if the model chose the move; **fallback moves are excluded**. In the dry run Claude Sonnet 5.5 at effort low returned a mid-answer refusal (`stop_reason` "refusal", from its safety classifiers) in 3 of 40 hard-mix samples, and each of those 3 ended in a fallback; no other cell had a refusal. Refusals are not retried on another model. They are counted per cell, and a sensitivity analysis drops every sample with a refusal. If more than 10% of a cell's samples end in a fallback, its reading is reported as possibly biased by that exclusion.
- Samples with illegal attempts, a call cut at the cap, or a non-transient API error are kept in the primary analysis and dropped in sensitivity analyses. Transport failures redraw the sample (counted in `errors.jsonl`).
- **Informative positions:** for a within-position statistic, only positions with at least one blunder and one non-blunder among their kept samples contribute.

## Primary analysis

- **Signal:** output tokens of the decision, summed over its calls (reasoning or thought tokens included, as billed).
- **Per cell (H2, H3):** the pilot's within-position AUC (share of within-position (blunder, non-blunder) pairs where the blunder has more output tokens, ties half), 95% percentile bootstrap over positions (2,000 reps), two-sided permutation test within positions (5,000 reps), **Holm over the six new cells**, and the conditional logit (odds ratio per within-position SD of log tokens). The pilot's two cells are reported alongside, outside the family.
- **Pooled (H1):** the same pair-weighted AUC over all informative (cell, position) groups of the four new hard-mix cells; 95% bootstrap resampling positions with all of their cells (2,000 reps); two-sided permutation within each group (5,000 reps). Projected half-width about ±0.015.

**Reading (fixed now), per cell and for the pooled test:**

- Within-position signal **present** if p < 0.05 (Holm-adjusted for cells) and AUC > 0.5; **reversed** if p < 0.05 and AUC < 0.5.
- Size, mirrored around 0.5: a distance of at least 0.10 is strong, 0.05 to 0.10 moderate, under 0.05 weak.
- **No useful within-position signal** if the 95% CI includes 0.5 and lies within 0.45 to 0.55.
- **H1 confirmed** if the pooled test reads "reversed". **H1 contradicted** if it reads "present". Otherwise H1 is not confirmed and the per-cell results are reported as they are.
- H3 is read from the two natural cells and from the natural pool (below).

## Secondary analyses (reported in full, not used for the primary claims)

1. **Reasoning level:** Sonnet 5.5 high minus low within-position AUC (same positions: paired bootstrap over positions), with a 95% CI.
2. **Mix:** natural minus hard within-position AUC for Haiku 5.5 medium and for Luna medium (independent positions: independent bootstrap), and the natural pool (both natural cells together).
3. **All six hard cells pooled**, the pilot's two included.
4. Everything the pilot reported, per cell: the within-position AUC of reasoning tokens, latency, time to the first answer token, time to the first streamed event, input tokens, chat calls and tool calls; per difficulty stratum; the pooled AUC (positions ignored) and the AUC matched on the 5 strata on the same samples; the between-position Spearman correlations; the longest-minus-shortest blunder gap (Hassid et al.); self-consistency (leave-one-out minority share, and whether tokens add to it in a conditional logit).
5. Sensitivity, per cell: no illegal-attempt samples; no capped samples; no API-error samples; **no refusal samples**; fallbacks included and graded; only positions with all 8 kept; "mistake or worse" (drop ≥ 0.2) as the label; single-call samples only; and for the new hard cells, the pilot's positions only and the extra positions only.

## Deviations

Any change after this commit is listed here, with the reason, in a later commit.

Added after the main run (the code and the plan above are unchanged; `code/` is byte-for-byte the code of the pre-registration commit):

- **Precision fell short of the projection.** The hard-mix blunder rates of the new settings were lower than in the 20-position dry run (Gemini 3.8 Flash 3.4% against 10%, Opus 5.5 7.8% against 12.5%, Sonnet 5.5 low 13.6% and high 10.7%), so fewer positions were informative: 183 (Opus), 101 (Gemini), 305 (Sonnet low), 214 (Sonnet high) instead of the roughly 400 projected. The achieved 95% half-widths are ±0.048, ±0.059, ±0.034 and ±0.039 for the four hard cells, ±0.036 and ±0.028 for the two natural cells, and ±0.024 for the pooled test (projected ±0.03 per cell and ±0.015 pooled). The rules above were applied as written.
- **Extra hard positions per cell, by the pre-registered cost rule:** 599 for Opus, 647 for Gemini, 603 for Sonnet low and 426 for Sonnet high (fewer than the 760 drawn, because the phase-1 cost per sample was 5% to 29% above the dry run's). Opus and Sonnet high then reached their budgets just before the end of phase 2, so 48 and 27 of their positions have fewer than 8 samples (4,740 of 4,792 and 3,379 of 3,408 phase-2 samples). As pre-registered, these are kept, and the "positions with all 8 kept" sensitivity row reports them dropped (Opus 0.489, Sonnet high 0.535).
- **Sonnet 5.5 low:** 424 samples had a refusal, all in the `reasoning_extraction` category, and 393 of them ended in a fallback (4.1% of the cell's samples, and every fallback of the cell), under the pre-registered 10% flag. No other cell had a refusal. Gemini had 9 transport-error redraws; no other cell had any.
- **Grading:** Docker Desktop stopped during the grading pass (the machine was heavily loaded). The resumable pass was run again with the same image and settings once Docker was back; the 2,240 positions and every sampled move are graded once. All 2,240 positions were contested under the recomputed evaluation.
- **Stale docstring example:** the usage example in the `code/runner.py` docstring shows `--cap-usd 120`. It is stale; the run used `CAP=450`, set in `code/run_main.sh`.
- Total model spend USD 438.74, under the USD 450 cap; the cap's abort never fired.

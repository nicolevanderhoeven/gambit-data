# Within-position confirmation (12 Dec 2026)

A pre-registered confirmation of the [within-position pilot](../within-position-pilot/). The pilot found that within the same chess position, the sample with the longer think is *less* often the blunder (within-position AUC of output tokens 0.449 for Claude Haiku 5.5 medium and 0.418 for GPT-6 Luna medium, against 0.655 and 0.605 pooled over positions). This run asks whether that holds for a third vendor (Gemini), for the paper's headline setting (Claude Opus 5.5 medium), for one model at two reasoning levels (Claude Sonnet 5.5 low and high), and on positions mixed the way the OG games met them (the natural mix). The plan, the sizing and the readings are in [`preregistration.md`](preregistration.md), committed before the main run.

Six new cells, 53,095 move decisions, K = 8 samples per position; the pilot's 9,488 kept samples are reused, not re-sampled. Model spend USD 438.74 at list price (cap USD 450), of which USD 3.38 was the smoke test and the dry run. No cloud machine was used.

## Result

**Pre-registered reading: H1 is not confirmed.** Over the four new settings on the hard mix, the within-position AUC is 0.517 [0.493, 0.541] (permutation p = 0.07). Its interval lies within 0.45 to 0.55, so it reads "no useful within-position signal". No single new hard-mix cell is significant after Holm correction. The reversal does hold again for GPT-6 Luna on the natural mix (0.407, Holm p = 0.001), and for Haiku and Luna pooled on the natural mix (0.432, p = 0.0002).

| Cell | Within-position AUC, output tokens (primary) | Holm p (6 cells) | Reading | Pooled AUC, positions ignored | Informative positions / pairs | Blunder rate |
|---|---|---|---|---|---|---|
| Claude Opus 5.5 medium, hard | 0.492 [0.442, 0.539] | 1.0 | not significant | 0.749 [0.713, 0.787] | 183 / 1,979 | 7.8% |
| Gemini 3.8 Flash medium, hard | 0.554 [0.498, 0.616] | 0.24 | not significant | 0.771 [0.732, 0.813] | 101 / 1,065 | 3.4% |
| Claude Sonnet 5.5 low, hard | 0.506 [0.472, 0.540] | 1.0 | no useful signal | 0.746 [0.720, 0.773] | 305 / 2,925 | 13.6% |
| Claude Sonnet 5.5 high, hard | 0.535 [0.496, 0.574] | 0.24 | not significant | 0.756 [0.725, 0.789] | 214 / 2,328 | 10.7% |
| Claude Haiku 5.5 medium, natural | 0.470 [0.434, 0.505] | 0.24 | not significant | 0.720 [0.693, 0.746] | 311 / 3,326 | 12.3% |
| GPT-6 Luna medium, natural | **0.407** [0.378, 0.435] | 0.001 | **reversed, moderate** | 0.672 [0.649, 0.696] | 439 / 5,117 | 20.5% |
| *Pilot: Haiku 5.5 medium, hard* | *0.449 [0.412, 0.486]* | | *(pilot: reversed)* | *0.655* | *248 / 2,688* | *20.0%* |
| *Pilot: Luna medium, hard* | *0.418 [0.387, 0.451]* | | *(pilot: reversed)* | *0.605* | *321 / 3,763* | *28.7%* |

| Pooled test (`pooled.csv`) | Within-position AUC | p |
|---|---|---|
| **Four new settings, hard mix (H1, primary)** | **0.517** [0.493, 0.541] | 0.073 |
| All six settings, hard mix (with the pilot) | 0.479 [0.462, 0.497] | 0.002 |
| Haiku and Luna, natural mix (H3) | 0.432 [0.408, 0.454] | 0.0002 |

An AUC below 0.5 means the blunder sample usually had the shorter think. Intervals are 95% bootstrap over positions; "not significant" means p ≥ 0.05 after Holm correction, with an interval too wide for the "no useful signal" reading.

Reading, using the pre-registered rules:

- **H1 (the pilot's reversal on new models): not confirmed.** The pooled estimate sits slightly above 0.5. By cell, Opus 5.5 is near 0.5 (0.492), Sonnet 5.5 low is at 0.506 ("no useful signal"), and Gemini 3.8 Flash (0.554, unadjusted p = 0.049) and Sonnet 5.5 high (0.535, unadjusted p = 0.055) lean the other way. None of them reaches significance after Holm correction. The conditional logit agrees: odds ratio per within-position SD of log tokens 0.96 for Opus, 1.19 [1.04, 1.36] for Gemini, 1.08 and 1.10 for Sonnet low and high.
- **H3 (natural mix): Luna reversed, Haiku in the same direction but not significant.** The natural pool is reversed (0.432). Natural minus hard, from the secondary contrasts: Haiku +0.021 [−0.031, 0.072] and Luna −0.011 [−0.055, 0.029]. The pilot's two settings give about the same within-position AUC on both mixes.
- **Reasoning level (secondary):** Sonnet 5.5 high minus low is +0.029 [−0.022, 0.078], with no clear difference.
- **Between positions, length tracks difficulty strongly in every cell.** The pooled AUC on the same samples is 0.67 to 0.77, above the OG matched range, while the within-position AUC is 0.41 to 0.55. A position's mean log tokens correlates with its blunder rate (Spearman 0.33 to 0.55; `extra.csv`). For all six settings, then, a longer think goes with a harder position. Only the pilot's two settings also show the shorter sample as the riskier one within a position.
- **Self-consistency is the within-position signal that holds everywhere:** the within-position AUC of the minority move (a sample whose move the position's other samples did not play) is 0.61 to 0.70 in every new cell (`secondary_signals.csv`). Tokens add to it in a conditional logit for Opus, Haiku and Luna (likelihood-ratio p < 0.001), but not for Gemini or Sonnet (p 0.08 to 0.87).
- **Secondary length signals** match the primary in each cell: reasoning tokens, latency and time to the first answer token are below 0.5 for Haiku and Luna (0.41 to 0.47), near 0.5 for Opus and Sonnet low, and above 0.5 for Gemini and Sonnet high (0.52 to 0.57).
- **Sensitivity** (`sensitivity.csv`): no variant changes a reading. Opus on the pilot's positions alone gives 0.455 [0.391, 0.522], and on the extra positions alone 0.531 [0.464, 0.600], both intervals including 0.5. Sonnet 5.5 low without its 424 refusal samples gives 0.504. Those refusals all came from Anthropic's `reasoning_extraction` safety classifier, and 393 of them (4.1% of the cell) ended in a fallback move, which the analysis excludes; no other cell had a refusal.

What this suggests for the paper, as a reading and not a pre-registered result: the pilot's "shorter think, riskier sample" does not generalise. In the stronger and newer settings tested here, think length carries no within-position information about a blunder that the confirmation can detect; at most it is weakly positive for Gemini and Sonnet high. What does generalise is the between-position pattern, where think length follows position difficulty, and self-consistency within a position. All of this is association in one task, not causation.

## Precision against the plan

The pre-registration projected about ±0.03 per cell from a 20-position dry run. The hard-mix blunder rates of the strong models came out lower than in the dry run: Gemini 3.4% against 10%, Opus 7.8% against 12.5%. So fewer positions had both a blunder and a non-blunder among their 8 samples. The achieved 95% half-widths are ±0.048 for Opus, ±0.059 for Gemini, ±0.034 for Sonnet low, ±0.039 for Sonnet high, ±0.036 for Haiku natural, ±0.028 for Luna natural, and ±0.024 for the H1 pool (projected ±0.015). The conclusions above are limited accordingly: an effect of the pilot's size (about 0.05 to 0.08 below 0.5) would have been visible in the pool, but a small per-model effect may not be.

## Design

- **Cells:** Claude Opus 5.5 (`claude-opus-5-5`) at effort medium, Claude Sonnet 5.5 (`claude-sonnet-5-5`) at effort low and high, Gemini 3.8 Flash (`gemini-3.8-flash`) through the Gemini API (generativelanguage endpoint, `google-genai` 3.9.0, not Vertex AI; that API has no region setting) at thinking level medium with thought summaries, all on the hard mix; Claude Haiku 5.5 and GPT-6 Luna at medium, with the pilot's clients, on the natural mix. Gemini 3.8 Flash is the current Flash-tier Gemini model, the same tier as Haiku and Luna. Opus, Sonnet and Gemini are not run on the natural mix, because they blunder there in about 0 to 3% of samples.
- **Hard mix:** the pilot's 593 contested positions, then extra positions drawn with the pilot's method (`code/select_extra_hard.py`: the same risk index, quintiles and allocation, the pilot's and the natural positions excluded). The number of extra positions per cell was set by the pre-registered cost rule (`code/plan.py`), from each cell's phase-1 cost: 599 for Opus, 647 for Gemini, 603 for Sonnet low and 426 for Sonnet high. That gives 1,192, 1,240, 1,196 and 1,019 positions.
- **Natural mix:** 1,000 positions drawn by sampling OG contested agent moves uniformly (`code/select_natural.py`), so a position is drawn about as often as the OG agents met it; 25% of them are in the easiest risk quintile, against 8% of the hard mix.
- **Sampling, grading, analysis:** the pilot's (`code/runner.py`, `code/grade.py` with Stockfish 15.1 depth 14 in `code/Dockerfile`, `code/analysis.py`), with the changes listed in each file's docstring. On the pilot's data, `analysis.py` reproduces the pilot's numbers exactly. All 2,240 positions were contested under the recomputed evaluation. Bootstrap: 2,000 reps over positions (1,000 for secondary rows, 500 for the pooled and matched AUCs). Permutation: 5,000 reps within positions or within (cell, position) groups.
- **Spend control:** a hard cap over every run (smoke test, dry run and all cells), checked by every runner at its start and every 20 samples, and a budget per cell.

## Spend

| | Samples | USD (list price, from reported usage) |
|---|---|---|
| Smoke tests (runner checks, 3 Gemini models priced) | 12 | 0.16 |
| Dry run (20 positions x 2 per cell and mix, 12 cells) | 480 | 3.22 |
| Opus 5.5 medium, hard | 9,484 | 174.31 |
| Sonnet 5.5 high, hard | 8,123 | 106.32 |
| Gemini 3.8 Flash medium, hard | 9,920 | 76.63 |
| Sonnet 5.5 low, hard | 9,568 | 65.56 |
| Haiku 5.5 medium, natural | 8,000 | 7.67 |
| GPT-6 Luna medium, natural | 8,000 | 4.87 |
| **Total** | | **438.74** |

List prices per million input / output tokens, with reasoning billed as output: Opus 5.5 USD 4 / 20, Sonnet 5.5 2 / 10, Haiku 5.5 and Luna 0.10 / 0.50, Gemini 3.8 Flash 0.75 / 3.75 (Gemini API paid-tier standard price through 31 Dec 2026). These figures come from the token counts the APIs returned, including the calls of samples later redrawn after a transport error; they are not invoices. Grading ran locally in Docker.

## Deviations from the pre-registration

Listed in full in [`preregistration.md`](preregistration.md#deviations). In short: the precision fell short of the plan (above). Opus and Sonnet high reached their budgets just before the end of their extra positions, leaving 48 and 27 positions with fewer than 8 samples; these are kept, as pre-registered. Docker stopped during grading and the resumable grading pass was run again. The code is byte-for-byte the code committed with the pre-registration.

## Files

- `preregistration.md`: the plan, committed before the main run, and its deviations.
- `code/`: `select_natural.py`, `select_extra_hard.py`, `plan.py`, `run_main.sh`, `runner.py` and `run.sh` (keys come only from the environment), `grade.py` and `Dockerfile`, `analysis.py`.
- `raw/positions_hard_extra.jsonl.gz` and `raw/positions_natural.jsonl.gz`: the new positions with their move history, stratum, risk index and source game. The pilot's positions are in `../within-position-pilot/raw/`.
- `raw/samples_graded.csv.gz`: the 53,095 new samples with telemetry, move, grade and difficulty measures (no reasoning text). `raw/moves_graded.jsonl.gz` and `raw/difficulty.jsonl.gz`: the Stockfish output.
- `tables.md` and the CSVs (`descriptives`, `primary`, `pooled`, `contrasts`, `secondary_signals`, `by_stratum`, `sensitivity`, `extra`): the results. `analysis_log.txt` and `run_log.txt` show what ran.
- To rebuild the tables from the committed files: `code/analysis.py ../within-position-pilot/raw/positions.jsonl.gz,raw/positions_hard_extra.jsonl.gz,raw/positions_natural.jsonl.gz raw,../within-position-pilot/raw <out_dir> ../within-position-pilot/raw/samples_graded.csv.gz raw/samples_graded.csv.gz`.
- The full exchanges, with the reasoning and thought summaries, are kept outside this repo and are not published here.

## Source, licence and changes

The positions and move histories come from the Observability Gambit dataset (`hf/`, CC BY 4.0). The runner ports code from the Observability Gambit harness (Apache-2.0); see [`NOTICE.md`](NOTICE.md). All moves were generated by the AI models named above, and the labels by Stockfish.

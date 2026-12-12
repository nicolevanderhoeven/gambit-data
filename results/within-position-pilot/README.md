# Within-position pilot (12 Dec 2026)

The same chess position asked 8 times per model, to test whether a longer think predicts a blunder **within the same position**. The OG games and the Kaggle replication cannot separate that from position difficulty, because there every position is played once. The analysis was pre-registered in [`preregistration.md`](preregistration.md) and committed before the main run.

2 settings x 600 OG positions x 8 samples = 9,600 move decisions. Model spend USD 8.44 at list price (cap USD 25). No cloud machine was used.

## Result

**Pre-registered reading: reversed, for both settings.** Within a position, the sample with the longer think is less often the blunder, not more (within-position AUC 0.449 and 0.418, p < 0.05 with AUC < 0.5). On the same samples, the pooled AUC with positions ignored is 0.655 and 0.605. That contrast is consistent with the pooled signal coming largely from differences between positions. It does not show that the earlier OG and Kaggle matched AUCs (0.60 to 0.67) are purely difficulty: those data had one sample per position, and this pilot's positions are a hard-enriched mix drawn from the OG positions.

| | Claude Haiku 5.5, medium | GPT-6 Luna, medium |
|---|---|---|
| **Within-position AUC, output tokens (primary)** | **0.449** [0.411, 0.485] | **0.418** [0.388, 0.450] |
| Permutation p, Holm-adjusted (2 settings) | 0.002 | 0.0004 |
| Conditional logit, odds ratio per within-position SD of log tokens | 0.88 [0.80, 0.96] | 0.74 [0.68, 0.81] |
| Pooled AUC, same samples, positions ignored | 0.655 [0.618, 0.691] | 0.605 [0.575, 0.636] |
| AUC matched on the 5 difficulty strata | 0.626 [0.582, 0.668] | 0.588 [0.557, 0.623] |
| Longest minus shortest sample, blunder rate (Hassid et al.) | −0.10 [−0.19, −0.02] | −0.14 [−0.21, −0.07] |
| Within-position AUC, minority move (self-consistency) | 0.657 [0.613, 0.705] | 0.603 [0.562, 0.642] |
| Informative positions (blunders and non-blunders among their 8) / within-position pairs | 248 / 2,688 | 321 / 3,763 |
| Blunder rate (contested samples) | 20.0% | 28.7% |

An AUC below 0.5 means the blunder sample usually had the *shorter* think. Intervals are 95% bootstrap over positions.

Reading, using the pre-registered rules:

- **Primary:** the result for both settings is "reversed" (p < 0.05 with AUC < 0.5). Mirrored around 0.5, the size is weak for Haiku (0.051 below 0.5, at the edge of moderate) and moderate for Luna (0.082 below).
- **The pooled and matched AUCs (0.59 to 0.66) fall in the OG range** (0.60 to 0.67) on these same samples, and the within-position AUC is below 0.5. This is consistent with the warning in EsfandyariDoulabi et al. (arXiv 2610.05572) that pooled AUROC is largely difficulty. The pilot does not decompose the earlier matched AUCs.
- **Between positions, length still tracks difficulty.** A position's mean log tokens correlates with its blunder rate (Spearman 0.43 for Haiku, 0.45 for Luna) and with the engine risk index (0.24, 0.18). Within positions, tokens vary less than between positions (SD of log tokens 0.27 against 0.54 for Haiku, 0.51 against 0.71 for Luna).
- **Every secondary length signal agrees in sign:** reasoning tokens 0.446 and 0.418; latency 0.464 and 0.429; time to the first answer token 0.463 and 0.430. Time to the first streamed event, input tokens, chat calls and tool calls are near 0.5 (`secondary_signals.csv`).
- **Self-consistency is the within-position signal that works:** a sample whose move the position's other samples did not play is more often a blunder (0.66 and 0.60). Tokens still add to it in a conditional logit (likelihood-ratio p < 1e-6), in the same negative direction (odds ratio per SD 0.77 and 0.64 with the minority share in the model).
- **Robust to every pre-registered sensitivity check** (`sensitivity.csv`): without samples that had illegal attempts, without API-error samples, with "mistake or worse" as the label (0.469 and 0.422). Haiku's single-call samples alone give 0.490 [0.421, 0.560] (116 positions; Luna almost always calls a tool). No sample hit the 16,384-token cap, and no fallback move was needed.
- **By difficulty stratum** (`by_stratum.csv`): below 0.5 in all 5 strata for both models. It is furthest below 0.5 in the easier strata (few positions there) and closest in the hardest (Haiku 0.47, Luna 0.44).

What this suggests for the paper, as a reading and not a pre-registered result: think length is associated with position difficulty, and it does not identify the bad sample among repeated tries of the same step, where the shorter try is the riskier one. This is an association in two settings at one effort level each, in one task; it is not causal. The effort ladder and other vendors (gaps G1/G2) are still open.

## Design

- **Positions:** 600 of the 22,212 OG contested positions with at least 2 legal moves (`code/select_positions.py`, seed 20261212), stratified by quintile of a blunder-risk index fitted on the nine Stockfish difficulty measures, and drawn 48 / 72 / 108 / 150 / 222 from easiest to hardest. Each keeps the move history of one OG game it occurred in, rebuilt from the Hugging Face `moves` table and checked against the FEN. 593 were contested under the recomputed evaluation and enter the analysis (see Deviations).
- **Sampling (`code/runner.py`):** a Python port of the OG agent's move decision: the same prompt and tools (`legal_moves`, `threats`), 2 tool rounds, 3 illegal-move retries. Claude Haiku 5.5 runs on the Anthropic Messages API with adaptive thinking (summarized) and effort medium. GPT-6 Luna runs on the OpenAI Responses API with reasoning effort medium and summary auto. Provider-default temperature, a 16,384-token cap per call, and streaming calls to time the first token. The 9,600 tasks ran in shuffled order, 16 at a time per setting. A transport error (429, 5xx, connection, a stream silent for 180 s) redraws the sample: 22 Haiku and 21 Luna samples were redrawn, none more than once per position.
- **Per sample:** latency, time to the first streamed event, time to the first answer token, input, output and reasoning tokens, chat and tool calls, illegal attempts, the move, and its grade.
- **Grading (`code/grade.py`, `code/Dockerfile`):** Stockfish 15.1 (Debian 12 build), depth 14, Threads 1, Hash 64, a fresh hash per search, blunder = win-chance drop ≥ 0.3, contested = |eval| ≤ 400 cp, and the nine difficulty measures: the settings of `results/kaggle-replication` and `results/lichess-human-baseline`. 599 of the 600 recomputed position evals equal the Hugging Face difficulty table exactly (one differs by 26 cp).
- **Analysis (`code/analysis.py`):** as pre-registered. Bootstrap: 2,000 reps over positions (1,000 for secondary rows and 500 for the pooled and matched AUCs). Permutation: 5,000 reps within positions.

## Spend

| | Samples | USD (list price, from reported usage) |
|---|---|---|
| Smoke tests (runner checks) | 14 | 0.012 |
| Dry run (20 positions x 2 per setting) | 80 | 0.060 |
| Main run, Claude Haiku 5.5 medium | 4,800 | 5.226 |
| Main run, GPT-6 Luna medium | 4,800 | 3.147 |
| **Total** | | **8.44** |

Both models are priced at USD 0.10 / 0.50 per million input / output tokens, with reasoning billed as output. These figures come from the token counts the APIs returned, not from invoices. Calls aborted by transport errors are not in the totals. Grading ran locally in Docker (about 20 minutes on 4 cores).

## Deviations from the pre-registration

- **7 of the 600 positions are not contested under the recomputed evaluation** (|d14| > 400 cp), so the pre-registered rule drops them, leaving 593. The pre-registration expected none to drop out. They had been contested under the OG games' own grading, which used another Stockfish build for some batches, but their Stockfish 15.1 evaluation in the Hugging Face difficulty table was already over 400 cp. The selection script should have filtered on that column. The rule itself was applied as written.
- 7 samples (5 Haiku, 2 Luna) were redrawn 6 times without success during a short network outage, and were filled by a second run of the same resumable command once the main run finished.

No other change: all code in `code/` is byte-for-byte the code committed with the pre-registration.

## Files

- `preregistration.md`: the plan, committed before the main run.
- `code/`: `select_positions.py`, `runner.py` and `run.sh` (keys come only from the environment), `grade.py` and `Dockerfile`, `analysis.py`.
- `raw/positions.jsonl.gz`: the 600 positions with their move history, stratum, risk index and source game (run, game id, ply in the Hugging Face dataset).
- `raw/samples_graded.csv.gz`: all 9,600 samples with telemetry, move, grade and difficulty measures (no reasoning text). `raw/moves_graded.jsonl.gz` and `raw/difficulty.jsonl.gz`: the Stockfish output.
- `tables.md` and the CSVs (`descriptives`, `primary`, `secondary_signals`, `by_stratum`, `sensitivity`, `extra`): the results. `analysis_log.txt` and `run_log.txt` show what ran.
- The full exchanges, with Anthropic's thinking summaries and OpenAI's reasoning summaries, are kept outside this repo and are not published here.

## Source, licence and changes

The positions and move histories come from the Observability Gambit dataset (`hf/`, CC BY 4.0). The runner ports code from the Observability Gambit harness (Apache-2.0); see [`NOTICE.md`](NOTICE.md). All moves were generated by the AI models named above, and the labels by Stockfish.

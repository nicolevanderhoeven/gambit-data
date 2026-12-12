# Within-position pilot: pre-registration

Written and committed on 12 Dec 2026, **before the main run**. The commit that adds this file comes before the commit that adds any main-run data, so the git history shows the order. The dry run (below) was used only for cost, error rates and the blunder rate; no association between think length and blunders was computed on it. Its samples are not part of the analysis.

## Question

In the OG games and the Kaggle replication, a longer think (latency, tokens) goes with a blunder even after matching on move number and engine difficulty: matched AUC 0.60 to 0.67. But every position there was played once, so a remaining part of that signal could still be position difficulty that the engine measures miss. EsfandyariDoulabi et al. (arXiv 2610.05572) show that pooled AUROC for agent failure is mostly difficulty, and that a difficulty oracle is at chance within a task.

**This pilot asks: within the same position, are the samples where the model thinks longer more often blunders?** Difficulty is fixed by design, because the same position is asked 8 times.

## Design

- **Settings (2):** Claude Haiku 5.5 (`claude-haiku-5-5`, Anthropic Messages API, adaptive thinking with summarized display, `output_config.effort` medium) and GPT-6 Luna (`gpt-6-luna`, OpenAI Responses API, `reasoning.effort` medium, summary auto). Provider-default temperature.
- **One client, one prompt, one cap:** `code/runner.py`, a Python port of the OG agent's move decision (system prompt, user prompt, the `legal_moves` and `threats` tools, 2 tool rounds, 3 illegal-move retries, then a flagged random fallback). Output cap 16,384 tokens per call for both settings (twice the OG games' 8,192, to reduce censoring). Calls stream, to record time to first token.
- **Positions (600):** drawn from the 22,212 OG contested positions with at least 2 legal moves (`code/select_positions.py`, seed 20261212). Stratified by a blunder-risk index (a logistic fit of the OG blunder label on the nine difficulty measures) into quintiles, drawn 48 / 72 / 108 / 150 / 222 from easiest to hardest, so that many positions are mixed (some blunders, some not). Each position keeps the move history of one OG game in which it occurred, so the prompt is the one an OG agent saw. The list is `raw/positions.jsonl.gz`.
- **Samples:** K = 8 per position per setting, 4,800 per setting, 9,600 in all. Each sample is an independent API call sequence. The 9,600 tasks run in a shuffled order, so the 8 samples of a position are spread over the run.
- **Grading (`code/grade.py`):** Stockfish 15.1 (Debian 12 build, in `code/Dockerfile`), depth 14, Threads 1, Hash 64, a fresh hash per search: the settings of the Kaggle replication and the Lichess baseline. Win-chance drop `max(0, wc(before) − wc(after))`, `wc(cp) = 2/(1+exp(−0.00368208·cp)) − 1` with cp clamped to ±1,000. **Blunder: drop ≥ 0.3.** The same pass computes the nine difficulty measures for every position.

## Data kept and exclusions (fixed before the run)

- **Positions:** only those whose recomputed depth-14 eval has |cp| ≤ 400 (contested). All 600 were contested in the OG grading with the same settings, so none is expected to drop out.
- **Samples:** a sample is kept if the model itself chose the move. **Fallback moves** (no legal move after 3 retries, or every attempt failed with an API error) are **excluded**, because the move is not the model's.
- Samples with illegal attempts, a call cut at the cap, or a non-transient API error are kept in the primary analysis and dropped in sensitivity analyses.
- **Transport failures** (HTTP 429 or 5xx, connection errors, a stream silent for 180 s) abort the sample, which is queued again and redrawn; they are counted in `errors.jsonl`. This keeps retry waits and stalls out of the latency. It could bias the sample if stalls were linked to long thinks; the count of redraws per position is reported.
- **Informative positions:** for a within-position statistic, only positions with at least one blunder and at least one non-blunder among their kept samples contribute (the others have no within-position pairs).

## Primary analysis

- **Signal:** output tokens of the decision (summed over its calls; reasoning tokens included, as billed). This is the most direct measure of think length; latency carries provider and network load as well.
- **Statistic:** within-position AUC: over all pairs (blunder sample, non-blunder sample) of the same position, the share where the blunder has more output tokens (ties count half). Equivalently, per-position AUCs averaged with weights equal to each position's number of pairs.
- **Interval:** 95% percentile bootstrap over positions, 2,000 replicates.
- **Test:** two-sided permutation test of AUC = 0.5, shuffling the signal within each position, 5,000 replicates.
- **Multiplicity:** Holm correction over the two settings.
- **Second estimate of the same effect:** conditional logistic regression (position fixed effects) of blunder on log output tokens, standardised by the within-position SD; odds ratio per SD with a Wald 95% CI.

**Reading, per setting (fixed now):**

- Within-position signal **present** if the Holm-adjusted p < 0.05 and AUC > 0.5; **reversed** if p < 0.05 and AUC < 0.5.
- Size: AUC ≥ 0.60 strong (the level of the OG matched AUCs); 0.55 to 0.60 moderate; 0.50 to 0.55 weak.
- **No useful within-position signal** if the 95% CI includes 0.5 and its upper end is below 0.55. That outcome would support 2610.05572's warning for this task: the OG and Kaggle signal would be mostly residual difficulty.
- Expected precision: about 0.02 to 0.03 for the AUC's standard error, from roughly 200 to 300 informative positions per setting (the dry-run blunder rates were 17.5% for Haiku and 30% for Luna). So an effect of about 0.56 or more should be detectable; a smaller one may not be.

## Secondary analyses (reported in full, not used for the primary claim)

1. The same within-position AUC for reasoning tokens, latency, time to the first answer token, time to the first streamed event, input tokens, chat calls and tool calls.
2. Within-position AUC per difficulty stratum (the 5 risk quintiles).
3. **Context for the difficulty question:** on the same samples, the pooled AUC (ignoring position) and the AUC matched on the 5 strata, to compare with the within-position AUC. Also the between-position Spearman correlation of a position's mean log tokens with its blunder rate and with the risk index.
4. **Shortest against longest** (Hassid et al.): in each informative position, the blunder rate of the longest sample minus that of the shortest (ties averaged); mean with a bootstrap CI.
5. **Self-consistency:** each sample's leave-one-out vote share (the share of the position's other kept samples that played the same move). Within-position AUC of the minority share; conditional logit with both the minority share and log tokens, with a likelihood-ratio test of whether tokens add to agreement.
6. **Sensitivity** for the primary signal: no samples with illegal attempts; no capped samples; no samples with an API error; fallbacks included and graded; only positions with all 8 samples kept; label "mistake or worse" (drop ≥ 0.2); single-call samples only.

## Spend and stopping

- Hard cap: USD 25 of model calls in total, at list price from the reported usage (both models USD 0.10 / 0.50 per million input / output tokens). The runner stops a setting at USD 11 (smoke test and dry run cost about USD 0.07 together).
- Dry run (20 positions x 2 samples per setting): USD 0.036 for Haiku and 0.024 for Luna, which projects to about USD 4.4 and USD 2.9 for the main run. Under the cap, so the main run goes ahead.
- If a setting stops at its budget, the analysis runs on what was collected and the shortfall is reported.
- There is no interim look at the outcome: the analysis runs once, after both settings finish.

## Deviations

Any change after this commit is listed here, with the reason, in a later commit.

Added after the main run (the code and the plan above are unchanged):

- 7 of the 600 positions were not contested under the recomputed Stockfish 15.1 evaluation (|d14| > 400 cp), so the rule above dropped them, leaving 593, where none had been expected to drop out. Their OG-game grading (another Stockfish build for some batches) had them as contested, but the Stockfish 15.1 value in the Hugging Face difficulty table was already over 400 cp. The selection script should have filtered on that column.
- 7 samples (5 Haiku, 2 Luna) were redrawn 6 times without success during a short network outage, and were filled by a second run of the same resumable command after the main run.

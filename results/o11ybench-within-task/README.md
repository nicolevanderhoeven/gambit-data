# o11y-bench within-task test (12 Dec 2026)

The second domain for the OG telemetry question, run on Grafana Labs' public o11y-bench leaderboard trials: **compared with the other attempts by the same model setting on the same task, is a failed attempt longer, wordier or busier?** The test was pre-registered in [`preregistration.md`](preregistration.md), committed before any data was extracted. No benchmark runs and no model calls.

Data: 24,978 trials from the Hugging Face dataset [`grafanalabs/o11y-bench-leaderboard`](https://huggingface.co/datasets/grafanalabs/o11y-bench-leaderboard) at commit `1bb342a1258d74e447253d005bcc08538c9f3741`:
- **1.1:** 14,016 trials, 73 settings (model x effort), 64 tasks x 3 attempts.
- **1.0:** 10,962 trials, 58 settings, 63 tasks x 3 attempts.

The two versions use different graders, so they are analysed as two replications. Fail = reward < 1. Timeouts and crashes are excluded (175 trials in 1.1, 339 in 1.0). That leaves 930 (1.1) and 854 (1.0) mixed cells: a setting x task with at least one failed and one passed attempt.

## Result

| | o11y-bench 1.1 | o11y-bench 1.0 | Chess, for comparison |
|---|---|---|---|
| **Within task** (primary): agent elapsed time | 0.510 [0.468, 0.560], Holm p = 0.47 | **0.460** [0.407, 0.509], Holm p = 0.025 | none: positions do not repeat |
| **Within task** (primary): output tokens | 0.516 [0.464, 0.572], Holm p = 0.47 | 0.472 [0.424, 0.522], Holm p = 0.15 | |
| Difficulty thirds (the chess control): elapsed time / output tokens | 0.571 / 0.573 | 0.582 / 0.601 | Latency matched on move number x difficulty thirds: OG reasoning settings 0.57 to 0.67 (GPT-6 Luna high 0.49), Kaggle 0.666 pooled, Lichess humans 0.610 |
| Across tasks, within a setting: elapsed time / output tokens | 0.682 / 0.687 | 0.674 / 0.700 | |
| Across minus within, elapsed time | +0.172 [+0.089, +0.245] | +0.213 [+0.134, +0.295] | |
| Task difficulty alone | 0.817 [0.767, 0.854] | 0.843 [0.791, 0.888] | Difficulty index alone: 0.74 to 0.85 |
| Held-out gain of the trace over setting + task difficulty | +0.001 [−0.001, +0.002] | −0.000 [−0.001, +0.001] | +0.02 to +0.03 (OG), +0.019 to +0.069 (Kaggle), +0.008 (Lichess) |

AUC above 0.5 means failed attempts have larger values. The intervals are 95% percentile intervals from a bootstrap over whole tasks; p-values come from a within-cell permutation test, Holm-adjusted over the 4 primary tests.

In short:

1. **Within the same task, the agent's own telemetry does not flag the failed attempt.** In 1.1 neither primary feature differs from chance. In 1.0 the one significant result runs the other way: failed attempts were slightly *shorter* in elapsed time (AUC 0.460, Holm-adjusted p = 0.025). The data do not say why. Output tokens lean the same way (0.472) but are not significant after Holm.
2. **Within a task there is no positive signal; the across-task signal goes away once the exact task is matched.** Within a setting, failed attempts look clearly longer (AUC 0.67 to 0.70). Matching on task-difficulty thirds, the chess style of control, still leaves 0.57 to 0.60, and B is not shown to differ from C (in 1.1 the B minus C intervals include 0). Matching on the exact task removes the rest: across minus within is +0.17 to +0.23, with every interval above 0. Task difficulty alone predicts failure at 0.82 to 0.84, and adding the trace to setting + difficulty gains nothing held out (+0.001).
3. **Of 22 secondary tests, none passes the Benjamini-Hochberg adjustment in the larger direction.** In 1.1 the largest is the longest step gap, 0.535 [0.494, 0.578] (q = 0.09). In 1.0, input tokens (0.458, q = 0.030) and time per step (0.456, q = 0.030) are significant, again with failed attempts smaller.
4. **The sensitivity checks agree:**
   - with timeouts and crashes kept, 1.1 elapsed is 0.524;
   - with fail = reward < 0.5, 0.516;
   - with a bootstrap over settings, 0.510;
   - with only full 3-attempt cells, 0.510.

   Settings without reasoning are no different (1.1 elapsed: 0.444 without reasoning, 0.520 with). Per setting, the intervals are too wide to say anything (`per_setting.csv`).

**What this means for the paper.** On o11y-bench, telemetry that predicts failure across tasks stops predicting it within a task. The control used in chess (difficulty thirds) leaves a residual of 0.57 to 0.60 here, about the size of the chess matched AUCs. That is a warning that a coarse difficulty control can leave chess-sized confounding behind. It is not proof that the chess signal is confounded: the chess difficulty index is per position and fitted, while the o11y-bench tertiles are coarse thirds of 64 task-level rates, and chess positions do not repeat, so the exact-task match has no chess counterpart.

**Limits.**
- **Power.** The pre-registered intervals (chess convention, below) have a standard error of about 0.025, so the test can only rule out within-task effects of about 0.57 or more. The upper bounds are 0.560 (1.1 elapsed), 0.572 (1.1 output tokens), 0.509 and 0.522 (1.0). So a chess-sized effect of 0.57 is ruled out for 1.1 elapsed time and for both 1.0 features, but not quite for 1.1 output tokens.
- **Not recorded.** The harness does not record reasoning tokens separately, time to first token, or model latency apart from tool time. Output tokens include reasoning, and elapsed time includes tool time.
- **Attempts.** Three attempts per cell. Most cells of strong models are all-pass (73% in 1.1).

## Interval convention (not pre-registered note)

The pre-registered interval follows the chess code: when a task is drawn k times, its copies land in the same strata (as concatenating resampled indices does in `pooled()`), so a within-task cell weighs k². In chess the strata span many games, so this hardly matters. Here every stratum sits inside one task, so it widens the interval. The usual cluster bootstrap of a ratio keeps the copies as separate strata (weight k). That gives standard errors of 0.014 to 0.017, matching the scout's, and narrower intervals:

| | Pre-registered (chess) | Copies kept apart |
|---|---|---|
| 1.1 elapsed | [0.468, 0.560] | [0.482, 0.538] |
| 1.1 output tokens | [0.464, 0.572] | [0.483, 0.550] |
| 1.0 elapsed | [0.407, 0.509] | [0.428, 0.492] |
| 1.0 output tokens | [0.424, 0.522] | [0.442, 0.504] |

With copies kept apart, every upper bound is 0.550 or lower. The permutation p-values, which decide the tests, do not depend on this choice.

## Deviations from the pre-registration

- **Trial count.** 1.0 has 10,962 trials, not the 10,774 the scout counted. Job `openai-qwen3-8-27b-off-k3` (189 trials) sits one folder deeper than the others, and the extractor finds trial folders at any depth. 1.1 matches (14,016).
- **Settings.** A setting is its job folder, as section 3 says. The first analysis run keyed settings on model id x effort instead. That split two 1.0 Gemini jobs in two, because one trial in each records `google/` instead of `gemini/` as its model-id prefix. This was seen in the first run's counts and fixed before the estimates were read. No model x effort has more than one job.
- **Decision column.** The code first marked a signal "present" only when the AUC was above 0.5. Section 8 says Holm-adjusted p < 0.05 in either direction (the test is two-sided), so the column was corrected after the estimates were seen, and the direction is now shown separately. Under the pre-registered rule, 1.0 elapsed time is a signal, in the reverse direction.
- **Grader errors (rule 3).** Only 1.1 records an outcome per criterion; no 1.1 trial has an `error` outcome. 1.0 records only scores and explanations, so rule 3 cannot apply there. A broader check for any field starting with "error" matched only criterion names (for example "Error-level log lines match Loki"), so it was not used, and that column is not in the table.
- **Agent elapsed time in 1.0.** `elapsed_seconds` is missing in 36 of the 58 1.0 jobs, so P1 uses the pre-registered fallback, the trajectory's timestamp span (6,690 of 10,623 kept 1.0 trials). The source is the same for every trial within a job, so no cell mixes them.
- **Power (section 12).** That section expected a standard error of 0.012 to 0.018, taken from the scout, whose bootstrap kept copies apart. With the pre-registered chess convention it is about 0.025 (see above).
- **Expectation (section 11).** 1.0 elapsed time, 0.460, is just below the expected range of 0.47 to 0.56. The across-task prediction held: every A − C contrast is positive, with its interval above 0.
- **Data access.** The Hugging Face git server answers at most 16 objects per fetch, and it rate-limits anonymous clients after about 900 requests. So the blobs were fetched 5 trials at a time, paced, over about 2.5 hours.

## Files

- **`preregistration.md`:** the plan, committed before the data was extracted.
- **`within_task_auc.csv`:** primary and secondary tests (level C). Columns: AUC, interval, permutation p, Holm or Benjamini-Hochberg adjusted p, direction, and the 0.55 and 0.57 bounds.
- **`matching_levels.csv`, `across_minus_within.csv`:**
  - the three matching levels, A (setting), B (setting x difficulty third) and C (setting x task), for every feature, plus task difficulty alone;
  - the A − C and B − C contrasts with paired intervals.
- **`conditional_logit.csv`:** odds ratio per within-cell SD of log(1 + x), with cell fixed effects. 1.1 elapsed is 1.108 [1.008, 1.230]; the others include 1.
- **`heldout_gain.csv`:** out-of-fold AUC of setting + task difficulty, with and without the trace.
- **`secondary_and_sensitivity.csv`, `per_setting.csv`:** pre-registration sections 10.3 to 10.6.
- **`interval_note_not_preregistered.csv`:** the interval comparison above.
- **`tables.md`:** every table, plus the exclusion counts.
- **`analysis_log.txt`:** the analysis run's log.
- **`raw/o11ybench_trials.csv.gz`:** the derived per-trial table, 24,978 rows and 29 columns:
  - ids: version, model folder, job, trial, task name and model id;
  - effort, start time, reward and exception type;
  - grader-error flag and grading status;
  - the telemetry features (preregistration section 6).

  It contains no prompts, rubric text, truth, answers, reasoning text, tool output or local paths.
- **`code/extract.py`:** builds the table from a blobless clone at the pinned commit.
- **`code/analysis.py`:** everything else. It checks that its fast estimators equal the chess `pooled()` on the full sample and on resamples.
- **`LICENSE-APACHE-2.0.txt`:** the licence of the source data.

## Reproduce

```sh
git clone --filter=blob:none --depth 1 --no-checkout https://huggingface.co/datasets/grafanalabs/o11y-bench-leaderboard hfclone
git -C hfclone rev-parse HEAD   # must be 1bb342a1258d74e447253d005bcc08538c9f3741 (extract.py checks)
O11Y_PACE_S=8 python3 code/extract.py hfclone trials.csv.gz          # or 6 workers: copy hfclone 6 times, add "<i> 6"
python3 code/analysis.py raw/o11ybench_trials.csv.gz out 2000 10000  # numpy, pandas, scipy
```

`analysis.py` runs directly on the committed `raw/o11ybench_trials.csv.gz`. The `grading_error_text` column that `extract.py` also writes is not used.

## Source, licence and changes

Data: **o11y-bench by Grafana Labs**, leaderboard submissions, Hugging Face dataset [`grafanalabs/o11y-bench-leaderboard`](https://huggingface.co/datasets/grafanalabs/o11y-bench-leaderboard), commit `1bb342a1258d74e447253d005bcc08538c9f3741` (accessed 12 Dec 2026). It is licensed under the [Apache License 2.0](LICENSE-APACHE-2.0.txt). The benchmark itself is at <https://github.com/grafana/o11y-bench>.

**Changes made:** for each trial, `result.json`, `agent/trajectory.json` and `verifier/grading_details.json` were read and reduced to one row of ids, outcome and numeric telemetry features (`code/extract.py`). Prompts, rubric criteria, truth files, answers, reasoning text, tool output and every other file were not kept. The raw trials are not redistributed: fetch them from the dataset above.

The derived table `raw/o11ybench_trials.csv.gz` is a derivative of Apache-2.0 data and is provided under the Apache License 2.0. The code and the result tables are under this repo's CC BY 4.0. This analysis is not endorsed by Grafana Labs' o11y-bench team. The trajectories were generated by the AI models named in the dataset.

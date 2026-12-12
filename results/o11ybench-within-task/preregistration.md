# Pre-registration: does an agent's own telemetry predict a failed attempt within the same o11y-bench task?

Written and committed on 12 Dec 2026, before the per-trial table for this analysis was extracted and before any analysis code was run. Whatever changes after this commit is listed under "Deviations" in the README, with the reason.

## 1. Question

In the chess work (OG real runs, the Kaggle Game Arena replication and the Lichess human baseline), the question was: once position difficulty is accounted for, does how long a model takes on a move predict a blunder? The answer was a matched AUC of about 0.60 to 0.67 for models that reason.

Here the same question is asked of an agent doing observability tasks: **compared with the other attempts by the same model setting on the same task, is a failed attempt longer, wordier or busier?** Matching on the task is the o11y-bench version of matching on position difficulty, and it is a stricter control: each attempt is compared only with attempts at exactly the same task.

## 2. Data

- **Source.** Hugging Face dataset [`grafanalabs/o11y-bench-leaderboard`](https://huggingface.co/datasets/grafanalabs/o11y-bench-leaderboard), Apache-2.0, not gated, pinned at commit **`1bb342a1258d74e447253d005bcc08538c9f3741`** (last modified 2026-12-09). It holds the Harbor job folder of every o11y-bench leaderboard run, released by Grafana Labs.
- **Files read per trial:** `result.json` (reward, tokens, cost, phase timestamps, exception), `agent/trajectory.json` (steps, per-step timestamps and tokens, tool calls and outputs, reasoning text) and `verifier/grading_details.json` (per-criterion outcomes, read only to detect grader errors).
- **Versions.** 1.1 (14,016 trials, 73 model x effort settings, 64 tasks x 3 attempts) and 1.0 (10,774 trials, 58 settings, 63 tasks x 3 attempts). The two versions use different graders and are not comparable, so **they are analysed separately, as two replications.** A pooled estimate (strata inside a version) is secondary.
- **Nothing new is run.** No benchmark runs, no model calls. Raw trials are not redistributed: only a derived per-trial feature table without task text (prompts, rubric, truth, answers and reasoning text are not kept), the code and the result tables.

**What was already seen.** An exploratory scout (12 Dec 2026, not pre-registered, its scripts not kept) ran a version of this test on the same data. It found pooled across-task AUCs of 0.65 to 0.70 for output tokens, tool calls, steps and time within a model setting, but within-task AUCs of about 0.50 to 0.53 in 1.1 (output tokens 0.516 [0.481, 0.552], wall-clock 0.525 [0.502, 0.550], longest step gap 0.534) and 0.47 to 0.50 in 1.0, with 930 and 846 mixed cells after excluding timeouts and crashes. This pre-registration is therefore a confirmatory re-analysis with fixed rules, not a first look. The primary features below are chosen to match the chess signals (latency and output tokens), not because they were the largest in the scout: the longest step gap, the scout's largest 1.1 value, is secondary.

## 3. Units

- **Trial:** one attempt by one model setting at one task.
- **Setting:** one version x model x reasoning effort, identified by its job folder (for example `anthropic-claude-haiku-5-5-high-k3`). If a setting has more than one job folder, they are merged.
- **Cell:** one setting x one task. The leaderboard runs 3 attempts per cell.
- **Mixed cell:** a cell with at least one failed and one passed attempt among the trials that remain after exclusions. Only mixed cells carry within-task information.

## 4. Outcome

- **Fail** = reward < 1.0, where reward is `verifier_result.rewards.reward` in `result.json` (0 to 1, weighted across rubric criteria). **Pass** = reward = 1.0. Failing is the positive class, as a blunder is in chess.
- Sensitivity: fail = reward < 0.5.

## 5. Exclusions

Primary analysis, applied in this order and counted in the README:

1. Trials with no reward.
2. Trials whose `exception_info` is not null: `AgentTimeoutError` (the 600 s cap), `NonZeroAgentExitCodeError` (the agent crashed) or any other exception. A timeout fails by construction and caps the time features, so it says nothing about telemetry.
3. Trials with a grader error: any criterion outcome in `grading_details.json` that starts with `error`. The label is then about the judge, not the agent.
4. Trials whose trajectory is missing, does not parse, or has no agent step.
5. For each feature separately, trials where that feature is missing (for example cost recorded as 0, or no reasoning text in a setting that never returns any; see section 6).

Cells keep whatever trials remain. A cell with 2 remaining trials still counts if one passed and one failed.

Sensitivity: rule 2 dropped (timeouts and crashes kept, with the features they have).

## 6. Features

All features are per trial. The estimators are rank-based, so a log transform changes nothing; features are stored raw.

**Primary (2), chosen as the analogues of the chess signals:**

| Id | Feature | Definition | Chess analogue |
|---|---|---|---|
| P1 | Agent elapsed time | `final_metrics.extra.elapsed_seconds` in the trajectory: the agent loop's own clock, model time plus tool time. If absent, the last step timestamp minus the first. | Latency per move |
| P2 | Output tokens | `agent_result.n_output_tokens` in `result.json` (completion tokens, reasoning tokens included). If absent, `final_metrics.total_completion_tokens`. | Output and reasoning tokens (one signal in chess: Spearman 0.89 to 1.00 with latency) |

**Secondary (11):**

| Id | Feature | Definition |
|---|---|---|
| S1 | Agent execution time | `agent_execution.finished_at` minus `started_at` in `result.json` (adds runner start-up to P1) |
| S2 | Tool calls | `final_metrics.extra.total_tool_calls`, else the count of tool calls in the steps (chess analogue: number of calls) |
| S3 | Agent steps | number of steps with `source` = `agent` |
| S4 | Longest step gap | largest gap between consecutive step timestamps, from the user prompt to the last agent step |
| S5 | Largest step output | largest `metrics.completion_tokens` of any agent step |
| S6 | Input tokens | `agent_result.n_input_tokens` (context consumed, cached tokens included) |
| S7 | Reasoning text length | total characters of `reasoning_content` over the agent steps; missing for every trial of a setting in which no trial has any reasoning text |
| S8 | Tool output size | total characters of tool observation content |
| S9 | Cost | `agent_result.cost_usd`; missing when 0 or absent (Fireworks, most OpenRouter and self-hosted models record 0) |
| S10 | Time per step | P1 / S3 |
| S11 | Output tokens per step | P2 / S3 |

**Not recorded by the harness, so not analysed:** reasoning tokens as a separate count, time to first token, model latency apart from tool time (a step's timestamp is taken after its tools run), logprobs, temperature and seed. The chess "reasoning tokens" and "time to first token" signals have no separate o11y-bench analogue.

## 7. The within-task estimator (primary)

The chess matched AUC (`results/kaggle-replication/code/analysis.py`, `pooled()`), with the cell as the stratum:

- In each mixed cell c, AUC_c is the share of (failed, passed) attempt pairs in which the failed attempt has the larger feature value, with ties counted as half (rank AUC with mid-ranks, as `auc()` in the chess code).
- The pooled within-task AUC is the pair-weighted mean, sum over c of w_c x AUC_c divided by sum of w_c, with w_c = n_fail x n_pass. Equivalently: the share of all within-cell (failed, passed) pairs in which the failed attempt has the larger value.
- 0.5 means no information beyond the cell. Above 0.5 means failed attempts are longer or larger.
- **Deviation from chess, forced by the data:** chess drops strata with fewer than 5 of either class. A cell here has at most 3 attempts, so that rule would drop every cell; the minimum here is 1 of each class. The across-task strata in section 9 are large and keep the chess minimum of 5.

**Interval.** 95% percentile bootstrap, resampling whole tasks with replacement (each task brings all of its cells from every setting in the version), as chess resamples whole games. B = 2,000 (chess used 200; the method is the same, and more reps cost nothing here). The random seed is fixed per estimate from a CRC32 of its description, as in the chess code. Sensitivity: resample whole settings instead of tasks.

## 8. Tests and multiple comparisons

**Primary family (4 tests):** P1 and P2, in 1.1 and in 1.0.

- H0: the within-task AUC is 0.5.
- The p-value comes from a within-cell permutation test: the fail labels are permuted among the attempts of each cell (which is exact under the null that, within a cell, the outcome is unrelated to the feature), 10,000 permutations, two-sided (|AUC − 0.5| at least as large as observed).
- Holm-Bonferroni over the 4 tests at family-wise alpha 0.05.
- **Decision rule:** a signal is "present" if its Holm-adjusted p < 0.05. The 95% bootstrap interval is reported with every estimate, as in chess.
- **Bounds on the effect:** for each primary estimate the README says whether the upper end of the 95% interval is below 0.55 (the smallest within-task effect of interest) and below 0.57 (the smallest matched latency AUC of any reasoning setting in the OG chess runs, GPT-6 Luna at low effort). An interval below 0.57 rules out a chess-sized effect.

**Secondary features:** S1 to S11 in both versions (22 tests), with the same permutation p-values and Benjamini-Hochberg q-values over those 22. They are reported as secondary and do not change the primary conclusion.

**Everything else** in sections 9 and 10 is reported with intervals only and no test.

## 9. The across-task comparison

To show how much of the apparent signal is task difficulty, the same pair-weighted AUC is computed on the same trials (the primary exclusions) with three levels of matching:

| Level | Strata | Chess analogue |
|---|---|---|
| A. Across tasks | setting | matched on move number only (m11) |
| B. Difficulty thirds | setting x task-difficulty tertile | m11 x difficulty tertiles (m11xdiff, the chess headline) |
| C. Within task (primary) | setting x task | none: chess positions do not repeat |

- **Task difficulty** for a trial is the failure rate of its task among the trials of all other settings of the same version (leave its own setting out), so a trial's own outcome and its setting's outcomes never enter its difficulty. Tertiles are cut per setting, as chess cuts per model.
- Levels A and B keep the chess minimum of 5 of each class per stratum.
- **Difficulty alone.** The AUC of task difficulty itself at level A, the analogue of the chess "difficulty index alone".
- **Contrast.** A − C for P1 and P2 in each version, with a 95% interval from the same task bootstrap (A and C computed on the same resample). Prediction: A − C is positive, with its interval above 0.
- Interval method as in section 7 (task bootstrap, B = 2,000).

## 10. Secondary analyses (intervals only)

1. **Conditional logistic regression** with a fixed effect per cell, one model per primary feature. The feature is log(1 + x), centred within the cell and scaled by the pooled within-cell standard deviation, and the odds ratio is per one within-cell SD. Interval from the task bootstrap (B = 1,000).
2. **Held-out gain**, the analogue of the chess "trace over position + difficulty". Logistic regression, out-of-fold AUC with 5 folds grouped by task, 5 repeats. Base model: setting indicators + logit of task difficulty. Full model: base + log(1 + x) of P1, P2, S2, S3 and S4. Gain = full − base, with a paired task bootstrap (B = 200) of the out-of-fold predictions.
3. **Reasoning versus no reasoning.** Within-task AUC of P1 and P2 for settings with effort `off`, `none` or `minimal` against all other settings, the analogue of the chess finding that only reasoning models carry the signal.
4. **Per setting.** Within-task AUC of P1 and P2 for each setting, descriptive only: a setting has a median of about 13 mixed cells, too few for a per-setting claim.
5. **Pooled over versions** (strata inside a version).
6. **Sensitivity:** (i) timeouts and crashes kept; (ii) fail = reward < 0.5; (iii) bootstrap over settings instead of tasks; (iv) only cells with all 3 attempts kept.

## 11. Pre-stated expectations

From the scout, before running this analysis: the within-task AUC of P1 and P2 lies between 0.47 and 0.56 in both versions, and the across-task AUC (level A) is at least 0.10 higher. If the within-task intervals exclude 0.57, the conclusion for the paper is that on o11y-bench the apparent telemetry signal is almost entirely task difficulty, unlike chess, where a matched signal survives.

## 12. Power

From the scout: the task-bootstrap standard error of a pooled within-task AUC is about 0.012 to 0.018 per version, so with 80% power and two-sided alpha 0.05 an AUC of about 0.535 to 0.55 would be detected. A chess-sized effect (0.60) would be detected easily. Per setting, the standard error is about 0.07 to 0.1, which is why section 10.4 is descriptive.

## 13. Licence and credit

The data is from o11y-bench by Grafana Labs, released under the Apache License 2.0. The derived table credits the dataset, links it at the pinned commit, includes the licence text and states what was changed. The o11y-bench code and task specs on GitHub are AGPL-3.0; none of that code is copied here.

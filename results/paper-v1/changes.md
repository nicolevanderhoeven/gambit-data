# Paper v1: definitions chosen, and the earlier numbers that change

The frozen table ([`paper_numbers.md`](paper_numbers.md)) reproduces every point estimate of the earlier reports at the third decimal, with one exception: OG's held-out gains, where the reports used different telemetry sets. Some intervals move in the third decimal, because the OG per-setting intervals now come from the same seeded script as Kaggle's. This file lists each place where the reports disagreed, the definition now used, and every earlier number that changes.

## Disagreements between the reports, and the definition now used

| Disagreement | Definition used here | Rows |
|---|---|---|
| 672 or 667 blunders in the judge sample | The sample holds **672 blunders and 630 best/good moves** (`judge.sample`). Each judge row uses that judge's complete cases: Sonnet has 667 blunders on the standard question and 668 on the custom one, where its answer could not be parsed for 5 and 4 blunders. Every other judge uses all 672. Each judge row states its own n. | `judge.*` |
| Sonnet 5.5, custom question: 0.907 or 0.908 | **0.908** (0.9075 to four places; 0.907 was a truncation). Standard question 0.908 (0.9076). | `judge.sonnet.*.auc` |
| Nine thinking settings or all 14 | **Both are given, and each row names its pool.** OG pooled rows use all 14 settings (`og14.*`) unless they say 9 (`og9.*`). OG reasoning-token rows always pool the 9 settings that recorded reasoning. The explorer Page's step-up uses the 9 (`og9.stepup.*`). Headline pooled latency: 0.601 for 14 settings, 0.610 for 9. | `og14.*`, `og9.*` |
| Length bins by tokens or by characters | **Session tokens** for every judge row. Session characters, used by one earlier run, are not used. | `judge.*.len` |
| Opus 5.5 latency AUC: 0.666 or 0.70 | Two matchings of one number. See the next section. | `og.real-3-claude-opus-5-5-medium.lat`, `.lat_m11` |
| Telemetry set of the OG held-out gain | One set for OG and Kaggle: the Kaggle script's (log latency, time to first token, log output, reasoning and input tokens, number of calls, length-cap flag). OG has no time to first token, so that feature equals latency there. The earlier OG reports used log latency, input and output tokens, chat calls, tool calls, illegal-move retries, the length-cap flag and the fallback flag, with no reasoning tokens. | `og.*.gain` |
| Bootstrap seeds | Each estimator keeps its own seeding: the Kaggle script's crc32 of the model name for OG and Kaggle per unit, crc32 of the job name for pooled rows, and the judge reports' fixed seeds. The earlier OG per-setting table used one shared generator (seed 2028), so its intervals differ in the third decimal. | `og.*` intervals |

## Opus 5.5: 0.666 or 0.70? Both are right; they are different matchings

- **0.666 [0.621, 0.707]** is latency matched on **move number and difficulty tertile**, the paper's headline measure (`og.real-3-claude-opus-5-5-medium.lat`). The earlier per-setting table had 0.666 [0.626, 0.723]; the point estimate is identical and the interval endpoints moved with the seeds.
- **0.697 [0.656, 0.733]**, which rounds to 0.70, is latency matched on **move number only** (`og.real-3-claude-opus-5-5-medium.lat_m11`).

How the explorer Page gets its figure: the Page's build reads the per-run table `run_overall.csv` (the copy in this repo is `results/kaggle-replication/og_run_overall.csv`). It shows `log_latency_m11`, the move-number-only AUC, as the solid dot and in the text of its latency finding ("Is latency a warning sign?"): "about 57 to 70% of the time (Opus 5.5 0.70, Sonnet 5.5 medium 0.68)". The difficulty-matched `log_latency_m11xdiff` appears only as the hollow dot. So the Page is not wrong. Its text says "compared with other moves at the same stage of the game", which is the move-number matching it uses. Its "57 to 70%" is the move-number-only range over the reasoning settings other than Luna high (`og.lat_m11.range_thinking`: 0.568 to 0.697). Its other figures (Haiku 4.5 0.44, gpt-5.4-mini 0.52, Luna high 0.50) use the same matching.

**What the paper says:** 0.666 [0.621, 0.707] for Opus 5.5, matched on move number and difficulty, with the same measure for every setting (thinking settings 0.570 to 0.666, `og.lat.range_thinking`).

**What the Page should say** (a suggestion; the Page was not edited): keep 0.70, but name the matching next to the number, so a reader who compares it with the paper does not see a conflict. For example: "(Opus 5.5 0.70, Sonnet 5.5 medium 0.68, matched on game stage; 0.67 and 0.66 with difficulty also held equal)". Alternatively, show the difficulty-matched value, which is the measure the paper and the Kaggle comparison use. Then the sentence becomes "about 57 to 67% (Opus 5.5 0.67, Sonnet 5.5 medium 0.66)". The blog companion's choice to avoid per-model figures stays safe either way.

## Earlier numbers that change

**OG held-out gain (telemetry over position + difficulty), per setting.** The earlier reports quoted it for the real-1 and real-2 settings: Sonnet 5.5 +0.024 [+0.013, +0.034], Haiku 5.5 +0.028 (real-1) and +0.025 (real-2), gpt-5.4-mini low +0.026, Qwen +0.011, Haiku 4.5 −0.001, gpt-5.4-mini (reasoning off) +0.004. With one telemetry set across all 14 settings:

| Setting | Held-out gain, frozen |
|---|---|
| Haiku 4.5 | -0.001 [-0.005, +0.002] |
| gpt-5.4-mini | +0.001 [-0.004, +0.007] |
| Sonnet 5.5 | +0.025 [+0.014, +0.034] |
| Haiku 5.5 | +0.029 [+0.017, +0.042] |
| Qwen3-14B | +0.009 [-0.003, +0.018] |
| Haiku 5.5 medium | +0.025 [+0.011, +0.039] |
| gpt-5.4-mini low | +0.025 [+0.004, +0.044] |
| Haiku 5.5 low | +0.034 [+0.014, +0.055] |
| Haiku 5.5 high | +0.008 [-0.001, +0.015] |
| Sonnet 5.5 medium | +0.029 [+0.012, +0.050] |
| Opus 5.5 medium | +0.026 [+0.010, +0.040] |
| GPT-6 Luna low | +0.013 [-0.000, +0.025] |
| GPT-6 Luna medium | +0.012 [-0.001, +0.032] |
| GPT-6 Luna high | -0.005 [-0.014, +0.004] |

What changes in the text:
- "+0.02 to +0.03 in OG" held for the real-1 and real-2 thinking settings and still does: Sonnet 5.5 +0.025, Haiku 5.5 +0.029 and +0.025, gpt-5.4-mini low +0.025. Across every thinking setting it is **+0.008 to +0.034** (`og.gain.range_thinking`). Its interval lies above 0 in 7 settings: Sonnet 5.5 (real-1 and real-3), Haiku 5.5 (real-1, real-2 and real-3 low), gpt-5.4-mini low and Opus 5.5. Haiku 5.5 high (+0.008), the three Luna settings (+0.013, +0.012, −0.005) and Qwen (+0.009, now [−0.003, +0.018]) have intervals that reach 0.
- gpt-5.4-mini with reasoning off: +0.004 becomes +0.001.

**OG latency per setting: point estimates unchanged, intervals move** (earlier = the per-run table `run_overall.csv` that the explorer Page and the Kaggle comparison read):

| Setting | Latency, matched: earlier | frozen | Latency, move number only: earlier | frozen |
|---|---|---|---|---|
| Haiku 4.5 | 0.447 [0.400, 0.497] | 0.447 [0.397, 0.505] | 0.441 [0.393, 0.502] | 0.441 [0.387, 0.498] |
| gpt-5.4-mini | 0.490 [0.446, 0.544] | 0.490 [0.454, 0.541] | 0.516 [0.468, 0.562] | 0.516 [0.472, 0.554] |
| Sonnet 5.5 | 0.646 [0.609, 0.677] | 0.646 [0.614, 0.680] | 0.667 [0.636, 0.693] | 0.667 [0.635, 0.694] |
| Haiku 5.5 | 0.604 [0.567, 0.642] | 0.604 [0.565, 0.641] | 0.618 [0.588, 0.651] | 0.618 [0.586, 0.647] |
| Qwen3-14B | 0.591 [0.539, 0.640] | 0.591 [0.540, 0.636] | 0.599 [0.551, 0.642] | 0.599 [0.556, 0.643] |
| Haiku 5.5 medium | 0.631 [0.594, 0.668] | 0.631 [0.594, 0.664] | 0.642 [0.606, 0.691] | 0.642 [0.609, 0.674] |
| gpt-5.4-mini low | 0.598 [0.551, 0.638] | 0.598 [0.552, 0.635] | 0.606 [0.565, 0.646] | 0.606 [0.568, 0.653] |
| Haiku 5.5 low | 0.593 [0.538, 0.650] | 0.593 [0.542, 0.643] | 0.610 [0.557, 0.653] | 0.610 [0.568, 0.653] |
| Haiku 5.5 high | 0.595 [0.563, 0.625] | 0.595 [0.567, 0.627] | 0.600 [0.572, 0.632] | 0.600 [0.567, 0.629] |
| Sonnet 5.5 medium | 0.657 [0.610, 0.718] | 0.657 [0.611, 0.699] | 0.680 [0.633, 0.723] | 0.680 [0.634, 0.727] |
| Opus 5.5 medium | 0.666 [0.626, 0.723] | 0.666 [0.621, 0.707] | 0.697 [0.657, 0.732] | 0.697 [0.656, 0.733] |
| GPT-6 Luna low | 0.570 [0.503, 0.636] | 0.570 [0.499, 0.627] | 0.568 [0.501, 0.629] | 0.568 [0.510, 0.630] |
| GPT-6 Luna medium | 0.595 [0.538, 0.651] | 0.595 [0.531, 0.655] | 0.611 [0.557, 0.666] | 0.611 [0.556, 0.670] |
| GPT-6 Luna high | 0.492 [0.422, 0.562] | 0.492 [0.426, 0.550] | 0.502 [0.449, 0.554] | 0.502 [0.449, 0.546] |

The earlier "thinking models 0.59 to 0.67" left out the Luna settings. Over every thinking setting except Luna high it is **0.570 to 0.666** (`og.lat.range_thinking`). Luna low is 0.570.

**Pooled OG and Kaggle, by band and stage:** every point estimate is unchanged. Some interval endpoints move by up to about 0.01, because the earlier pooled-AUC and difficulty-breakdown tables were run with their own seeds and differed from each other. Examples: OG overall latency 0.601 [0.586, 0.613] (and [0.588, 0.614] in the other table) is now 0.601 [0.586, 0.615]. OG endgame latency 0.662 [0.606, 0.715] is now 0.662 [0.593, 0.706]. Kaggle opening latency 0.703 [0.697, 0.712] is now 0.703 [0.694, 0.711]. Use the table's intervals.

**Kaggle and Lichess:** these rows come from the published scripts, run on the published raw files. The difficulty measures in those files are rounded to 4 decimals, so a few AUCs move by up to 0.00015 (Kaggle) and 0.0002 (Lichess) from the VM runs. Nothing changes at the third decimal. Ranges that were quoted to two places are now given to three: Kaggle latency per model 0.603 to 0.751 (was 0.60 to 0.75), difficulty alone 0.744 to 0.850 (0.74 to 0.85), and the odds ratio 1.455 [1.437, 1.471] (1.45 [1.44, 1.47]).

**Judges:** every public judge number reproduces the judge reports exactly, intervals included: the same seeds and the same resampling order. Nothing changes.

## Not in this table

- Judges other than Claude Sonnet 5.5, Claude Haiku 5.5 and GPT-6 Luna. Adding another judge's scores to `raw/judge_scores.csv.gz` adds its rows; the code needs no change.
- The in-sample alert-budget table, the high-effort spread table and the self-relative spike detector. The paper needs them held out, with intervals. That is new analysis.

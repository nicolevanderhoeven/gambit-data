# Observability Gambit real-1: 200 games each on four API models (plus Qwen from the other worker)

Repo: sonalgaud12/Observability-Gambit at `f9bc7e2` (read-only: no commits, pushes, PRs or comments to it). Run 2026-11-11 15:17 UTC to 2026-11-12 05:40 UTC from a disposable worktree. Common settings: Stockfish opponent Elo 1400, grader depth 14, content capture on, the pilots' `--temperature -1`, a 300,000-token per-game stop (see "Local patches"), `--max-tokens 2048` for Haiku 4.5 and gpt-5.4-mini, `--max-tokens 4096` for Sonnet 5.5 and Haiku 5.5.

## TL;DR

- **All four batches finished: 200 games per model, 0 aborted runs, no spend pause.** Actual spend (from the app's own token counts at list price, not an invoice): Haiku 4.5 **$16.36**, gpt-5.4-mini **$5.27**, Sonnet 5.5 **$160.53** (the captain raised its cap from $150 to $175), Haiku 5.5 **$8.34**. Total **$190.50**.
- **Can traces predict when an LLM blunders? It depends on the model, and the honest answer is "only for the thinking models, and only modestly".**
  - **Haiku 4.5 and gpt-5.4-mini: no.** Latency and output tokens look predictive in raw numbers (output-token AUC 0.63 and 0.65 in contested positions), but that is entirely move number. Matched on move number the AUCs are 0.44 to 0.52, and the held-out model with trace features beats position-only by -0.003 AUC (Haiku 4.5) and +0.011 (gpt-5.4-mini).
  - **Sonnet 5.5 and Haiku 5.5: yes, a real but moderate signal.** Matched on move number, latency AUC is **0.656 [0.627, 0.687] (Sonnet 5.5)** and **0.602 [0.558, 0.642] (Haiku 5.5)**; output tokens give the same. Adding trace features to position features raises held-out test AUC from 0.721 to 0.750 (Sonnet) and 0.721 to 0.764 (Haiku 5.5). Useful, not a crystal ball.
  - **Model-call count and illegal-move retries are weak.** Illegal-move retries are the most notable: blunder rate with a retry vs without, in contested positions, was 15.5% vs 7.2% (Sonnet), 23.5% vs 10.8% (Haiku 5.5), 42.9% (n=14) vs 20.4% (gpt), and the wrong direction for Haiku 4.5 (12.7% vs 20.7%). The retry flag is rare and its AUC is only 0.50 to 0.53.
- **Caveat that applies to everything:** these are observational correlations. A model that thinks longer on harder positions will both take longer and blunder more often, so latency may partly be a position-difficulty proxy that the move-number matching does not remove. It does tell you when to be suspicious, which is what the talk asks.
- **Blunder rates (contested positions, |eval before| <= 400 cp):** Haiku 4.5 20.3%, gpt-5.4-mini 20.6%, **Haiku 5.5 11.1%, Sonnet 5.5 7.7%**, Qwen3-14B 21.7%. The thinking models blunder about half as often, but they also play much longer games, so the comparison is not like-for-like (see below).
- **Sonnet 5.5 is the only model that wins:** 41 wins, 137 losses, 7 draws, 15 unfinished. The others won 0 (Haiku 4.5, gpt-5.4-mini), 3 (Haiku 5.5, plus 12 games stopped by the token rule), 0 (Qwen).
- **Recordings pushed (captain-approved) to the private repo `nicolevanderhoeven/gambit-data`**: commit https://github.com/nicolevanderhoeven/gambit-data/commit/7dc5776 plus five releases (below). Scanned for key material before the push (0 hits). The repo is PRIVATE (checked before and after the push).
- **`real-1` added to the `run` variable of the `gambit-tempo` dashboard** (one-line change, reversible; see "Dashboard").

## Per-model results

| | Haiku 4.5 | gpt-5.4-mini | Sonnet 5.5 | Haiku 5.5 |
|---|---|---|---|---|
| Model id (confirmed in provider's model list) | `claude-haiku-4-5-20251001` | `gpt-5.4-mini` | `claude-sonnet-5-5` | `claude-haiku-5-5` |
| Games | 200 | 200 | 200 | 200 |
| Agent result | 0 W / 200 L | 0 W / 199 L / 1 D | **41 W** / 137 L / 7 D / 15 unfinished (14 MaxPlies, 1 token stop) | 3 W / 185 L / 12 unfinished (token stop) |
| Plies per game (mean) | 42.6 | 44.5 | 112.7 | 74.8 |
| Agent moves | 4,210 | 4,399 | 11,249 | 7,433 |
| Blunders / all moves | 278 = **6.6%** [6.1, 7.1] | 294 = **6.7%** [6.1, 7.3] | 486 = **4.3%** [3.9, 4.8] | 398 = **5.4%** [4.8, 5.9] |
| Blunders / contested moves | 272/1,338 = **20.3%** [19.0, 21.4] | 290/1,407 = **20.6%** [19.3, 21.9] | 427/5,568 = **7.7%** [7.0, 8.5] | 373/3,355 = **11.1%** [10.2, 11.9] |
| Move classes (best/good/inacc./mistake/blunder) | 1066 / 2443 / 346 / 77 / 278 | 939 / 2706 / 344 / 116 / 294 | 3707 / 5694 / 983 / 379 / 486 | 1973 / 4065 / 751 / 246 / 398 |
| Illegal attempts / fallbacks / LLM errors | 183 / 1 / 0 | 77 / 0 / 1 | 743 / 2 / 2 | 166 / 0 / 0 |
| Moves flagged `finish_length` (hit max-tokens) | 0 | 0 | 83 | 53 |
| Input tokens / output tokens | 8.96 M / 1.48 M | 4.47 M / 0.43 M | 13.59 M / 13.34 M | 12.79 M / 14.12 M |
| Per move: in / out tokens, chat calls | 2,128 / 351, 2.04 | 1,016 / 97, 2.02 | 1,208 / 1,185, 1.14 | 1,720 / 1,899, 1.70 |
| Latency per move: mean / median / p95 | 3.99 / 3.90 / 5.5 s | 2.33 / 2.25 / 3.1 s | 10.90 / 9.16 / 25.7 s | 10.58 / 9.96 / 21.6 s |
| Reasoning tokens reported | 0 | 0 | 0 | 0 |
| Largest game | 160k tokens | 121k | 303k | 304k |
| Games stopped by the token rule | 0 | 0 | 1 | 12 |
| Spend (list price) | **$16.36** ($0.082/game) | **$5.27** ($0.026/game) | **$160.53** ($0.80/game) | **$8.34** ($0.042/game) |
| Wall time (parallel) | about 2 h 25 (3) | about 1 h 55 (3) | about 12 h 25 (3) | about 6 h 05 (4) |

Notes:
- Blunder CIs are bootstrapped over games (cluster bootstrap), not over moves.
- "Contested" is the repo's definition (|eval before| <= 400 cp): in a decided game no move can register as a blunder. The two thinking models play much longer games (mean 113 and 75 plies vs 43 to 45), so a larger share of their moves are later in the game and in contested-but-calmer positions; the contested rate partly reflects game length and is not a clean skill comparison. Sonnet 5.5's lower rate is also consistent with it simply playing better (it wins 41 games), which is what "thinking is on by default" would suggest.
- The 1-game check counts as game 1 of the 200, so each model has 1 check game (agent white) plus 199 batch games (index alternates colour, so 100 white / 100 black or 101/99).
- Reasoning tokens are reported as 0 for all four models on these endpoints, so thinking cost is visible only as output tokens and latency (as in pilot 3).
- Qwen3-14B-AWQ (other worker, thinking off, `/Users/nic/git/firstmate/data/og-qwen-runs/report.md`): 200 games, 0 wins, 3,191 moves, 270 blunders = 8.5% of moves, 21.7% of contested moves; mean 16 agent moves per game. Included in the push and in the stratified table below.

### Costs and pricing sources (fetched 2026-11-11)

- Anthropic: https://platform.claude.com/docs/en/about-claude/pricing (base input/output per MTok): Haiku 4.5 $1 / $5; **Sonnet 5.5 $2 / $10**; **Haiku 5.5 $0.10 / $0.50 for prompts up to 100,000 tokens** (our prompts are about 1 to 3k tokens, so the base tier applies; it is $0.50 / $2.50 above 100k).
- OpenAI: https://developers.openai.com/api/docs/pricing, Standard tier: gpt-5.4-mini $0.75 input, $0.075 cached input, $4.50 output per MTok. I applied no cached-input discount, so the $5.27 is an upper bound.
- Spend is computed from `moves.jsonl` token counts (`_infra/spend.py`), not from the providers' invoices or dashboards. The Anthropic compat route does no prompt caching. Compare with the Anthropic/OpenAI dashboards before quoting externally. Tokens of games interrupted mid-flight would be missing, but no game was interrupted.
- Qwen VM: about $1.5 (estimate from the other worker's report); no API spend.
- **The $150 pause rule:** Sonnet 5.5 projected to about $144 to $160 from the 20-game mark ($0.72 to $0.80/game), so I told firstmate at 20/200 and the captain raised its limit to $175 (inbox message 002). A watchdog (`_infra/watchdog.sh`, checks recorded spend every 5 min) was set to stop a model at $140 recorded (Sonnet: $172) to leave room for in-flight games. It never fired. Final Sonnet spend $160.53.

## Do traces predict a blunder?

All on contested positions. Code: `_infra/stats.py` (raw and adjusted), `_infra/strat.py` (stratified), `_infra/analysis/` (ClickHouse). Outputs: `<model>/out/stats.txt`, `stratified-auc-per-move.txt`, `clickhouse-results.txt`, and each model's `out/report.md` from `gambit analyze`.

### 1. Raw AUC (higher feature value goes with blunder; 0.5 = nothing), cluster-bootstrap 95% CI

| Feature | Haiku 4.5 | gpt-5.4-mini | Sonnet 5.5 | Haiku 5.5 |
|---|---|---|---|---|
| decision latency | 0.542 [0.506, 0.578] | 0.582 [0.551, 0.610] | **0.744 [0.721, 0.766]** | **0.733 [0.709, 0.756]** |
| output tokens | 0.627 [0.593, 0.658] | 0.652 [0.621, 0.679] | **0.743 [0.722, 0.764]** | **0.733 [0.709, 0.755]** |
| chat-call count | 0.489 [0.479, 0.499] | 0.506 [0.499, 0.516] | 0.539 [0.523, 0.556] | **0.629 [0.605, 0.657]** |
| illegal-move retries | 0.489 [0.477, 0.498] | 0.507 [0.499, 0.517] | 0.534 [0.519, 0.549] | 0.515 [0.505, 0.526] |

Adjusted odds ratio of a blunder per 1 SD (of log latency / log output tokens), controlling linearly for move number, legal-move count, material and check:

| | Haiku 4.5 | gpt-5.4-mini | Sonnet 5.5 | Haiku 5.5 |
|---|---|---|---|---|
| latency | 0.94 [0.75, 1.11] | 1.18 [1.05, 1.35] | **2.91 [2.55, 3.40]** | **2.61 [2.30, 3.05]** |
| output tokens | 1.04 [0.81, 1.25] | 1.31 [1.15, 1.48] | **3.66 [3.05, 4.39]** | **3.15 [2.55, 3.86]** |
| chat calls | 0.96 [0.74, 1.13] | 1.04 [0.91, 1.19] | 1.18 [1.08, 1.27] | 1.35 [1.23, 1.52] |
| illegal retries | 0.96 [0.75, 1.12] | 1.07 [0.94, 1.19] | 1.18 [1.09, 1.26] | 1.13 [1.03, 1.22] |

(`tool_calls` adjusted ORs are meaningless for the non-thinking models: the feature is nearly constant at 2 per move, which makes the fit quasi-separable; ignore them.)

### 2. The confound, and the fair number

Blunders cluster in the first few moves (these models walk into a lost position against Stockfish quickly), and early moves are also faster and shorter. A feature can look predictive just because it tracks move number. So the stricter test is the AUC within a single move-number stratum, pooled (weighted by the number of blunder/non-blunder pairs per stratum), strata being each move number 1 to 12, then 13 to 20, 21 to 40 and 41+:

| Feature (stratified AUC [95% CI]) | Haiku 4.5 | gpt-5.4-mini | Sonnet 5.5 | Haiku 5.5 | Qwen3-14B |
|---|---|---|---|---|---|
| latency | 0.442 [0.388, 0.491] | 0.506 [0.466, 0.546] | **0.656 [0.627, 0.687]** | **0.602 [0.558, 0.642]** | 0.595 [0.549, 0.646] |
| output tokens | 0.471 [0.426, 0.520] | 0.523 [0.477, 0.564] | **0.656 [0.622, 0.682]** | **0.601 [0.568, 0.643]** | 0.599 [0.556, 0.639] |
| chat calls | 0.504 [0.494, 0.516] | 0.502 [0.493, 0.511] | 0.529 [0.511, 0.550] | 0.525 [0.495, 0.552] | 0.533 [0.511, 0.552] |
| illegal retries | 0.504 [0.493, 0.516] | 0.502 [0.494, 0.510] | 0.524 [0.504, 0.544] | 0.506 [0.494, 0.519] | 0.517 [0.502, 0.539] |

Reading: for Haiku 4.5 and gpt-5.4-mini nothing survives matching (CIs include 0.5, Haiku 4.5's latency is even slightly below 0.5). For Sonnet 5.5 and Haiku 5.5 the latency and output-token signal survives at 0.60 to 0.66; model-call count and retries fall to about 0.50 to 0.53 (Sonnet's retry AUC of 0.524 [0.504, 0.544] is the one marginally-above-chance case). Qwen, thinking off, sits at 0.60 for latency and tokens (GPU contention adds noise). The matched analysis does not control for how hard the position is, so for the thinking models some of the effect is "the model thinks longer when the position is hard".

### 3. Held-out models from the repo's own `gambit analyze` (split by game, 95% CI)

| Test AUC | Haiku 4.5 | gpt-5.4-mini | Sonnet 5.5 | Haiku 5.5 |
|---|---|---|---|---|
| position only | 0.795 (0.744 to 0.847) | 0.750 (0.705 to 0.795) | 0.721 (0.667 to 0.770) | 0.721 (0.670 to 0.772) |
| trace only | 0.785 | 0.750 | 0.725 | 0.722 |
| position + trace | 0.792 (0.738 to 0.846) | 0.761 (0.715 to 0.808) | **0.750 (0.709 to 0.788)** | **0.764 (0.722 to 0.802)** |
| position + history (previous moves' traces) | 0.799 | 0.750 | 0.763 | 0.768 |

Trace features add about +0.03 (Sonnet) and +0.04 (Haiku 5.5) AUC over position alone, and nothing for the other two. The CIs overlap, since the test sets are small (56 to 66 games), so I call this suggestive, not proven. The "forecast" model (position plus the history of previous moves' traces) matches or beats position + trace for Sonnet, which is the talk's "warning before move 23" idea; same caveat. The repo's own alert recall/precision at the 15% alert threshold for Haiku 5.5: 41% recall, 28% precision on a 11% base rate.

### 4. ClickHouse (local, replayed from the raw recordings)

All 27,291 `chess.move` traces (sum of the four models) loaded into one ClickHouse from the raw OTLP files via a replay Collector; the repo's `sql/correlation.sql` and a latency-decile query (`_infra/analysis/decile.sql`) run on it. Full output in `clickhouse-results.txt`. Cross-checked: the ClickHouse per-model blunder and contested counts equal the JSONL counts exactly.

- **Pooled blunder rate by illegal attempts (contested)**: 0 retries 11.4% (n=11,169), 1 retry 17.0% (476), 2 retries 21.1% (19). Pooled, so partly Simpson's-paradox mixing of model difficulty and game length; see the per-model numbers above.
- **Latency decile (contested blunder %, decile 1 to 10)**:
  - Sonnet 5.5: 0, 0.7, 2.2, 3.6, 6.1, 8.6, 9.9, 12.0, 14.0, **19.6** (latency 0.6 s up to 133 s).
  - Haiku 5.5: 0, 0.3, 3.3, 7.4, 9.8, 11.9, 16.4, 17.6, 22.4, **22.1**.
  - gpt-5.4-mini: 12.1, 18.4, 19.1, 17.0, 17.0, 21.3, 22.0, 24.3, 25.7, **29.3**.
  - Haiku 4.5: 16.4, 17.2, 17.9, 22.4, 17.2, 19.4, 22.4, 27.6, 18.0, 24.8 (no clean trend).
  - The steep rise for the thinking models is real in the data but the stratified AUC above says how much of it survives move-number matching (about 0.60 to 0.66, a weaker effect than the raw deciles suggest). The 0% bottom deciles are near-instant moves (openings and forced moves).
- **Previous-three-move latency by outcome class** (correlation.sql query 3, pooled): average prior latency 6.6 s before "good" moves, 7.0 s "best", 8.5 s "inaccuracy", 8.3 s "blunder", 8.7 s "mistake" (pooled over all four models and so also driven by which model plays which kind of game; see the per-model features above for model-specific signal).

### 5. Haiku 5.5 versus the others (thinking-heavy vs not)

- 5x to 20x the output tokens per move (1,899 vs 351 and 97), 2.5x to 4.5x the latency (10.6 s vs 4.0 and 2.3 s), but 4x cheaper than Haiku 4.5 per game ($0.042 vs $0.082) because of its $0.50 output price. Sonnet 5.5 is similar in thinking (1,185 output tokens per move, 10.9 s) but 20x the price of Haiku 5.5 per game ($0.80).
- Haiku 5.5 plays about 1.75x longer games than Haiku 4.5 (75 vs 43 plies), wins 3 games (and 12 of the games hit the 300k-token stop while still going), against 0 for Haiku 4.5.
- Contested blunder rate 11.1% (Haiku 5.5) vs 20.3% (Haiku 4.5) and 20.6% (gpt), but see the caveat about game length. Sonnet 5.5 is the only one that wins reliably (41 wins).
- Haiku 5.5 truncated its thinking on 53 moves at `--max-tokens 4096` (`finish_length`), Sonnet 5.5 on 83 moves. Those moves are in the dataset; if they cluster on blunders they bias latency effects upward. I did not check this.
- Haiku 5.5 is the only model where the number of model calls per move (chat calls, AUC 0.63 raw) is a meaningful raw predictor, but that fades to 0.525 after move-number matching.

## What I did

1. **Models confirmed against the providers' lists** (read-only `/v1/models` calls): Anthropic lists `claude-haiku-4-5-20251001`, `claude-sonnet-5-5`, `claude-haiku-5-5`; OpenAI lists `gpt-5.4-mini`. The run uses those ids.
2. **Image:** built the repo's Docker image from the worktree (Stockfish inside) as `og-real-agent` after applying the local patches below.
3. **Per-model stack:** one lean Collector per model (compose project `og-real-<model>`, no host ports, no ClickHouse/Jaeger/Prometheus), writing the raw OTLP-JSON file to `<model>/data/traces/traces.jsonl` and exporting to Grafana Cloud with the pilot-3 transforms (`gambit.prompt.input/output` copy, `agento11y.record=true`, resource `gambit.run=real-1`, `gambit.model=<model>`). Config in `_infra/collector.yaml`, compose in `_infra/compose.yaml`, driver in `_infra/run.sh`. Keys come only from `/Users/nic/git/firstmate/.env`, loaded inside `run.sh` and passed to containers by name (`-e GAMBIT_API_KEY`, and `OG_GRAFANA_OTLP_TOKEN` in the same process as compose); nothing printed or written.
4. **1-game check first, for every model**, then `play 199` in the background: Haiku 4.5 (27 moves, clean), gpt-5.4-mini (19 moves, clean), Sonnet 5.5 (39 moves, $0.48, clean), Haiku 5.5 (25 moves, clean). The Collector log was checked for `Exporting failed` / `Dropping data` after each check game: 0.
5. **Concurrency:** Haiku 4.5 + gpt-5.4-mini first (parallel 3 each), Sonnet 5.5 as gpt finished (parallel 3), Haiku 5.5 (parallel 4) as soon as the captain lifted the two-model limit (inbox 001). A second worker (`og-qwen-*`) ran against a GPU VM at the same time; compose project names are distinct (`og-real-*` vs `og-qwen-*`). Laptop load at the start went above 140 (8 cores), so I capped every container of mine at 2 CPUs (`docker update --cpus 2`), after which load fell to 70 to 90 and, later, 6 to 8.
6. **Analysis:** `gambit analyze --data data --out out` per model (via the image), plus my `stats.py`/`strat.py`, plus the ClickHouse replay (`_infra/analysis/`).
7. **Archives, scan, push** as described below.

### Local patches (worktree only, never committed or pushed to Sonal's repo)

Diff saved in `/Users/nic/git/firstmate/data/og-real-runs/local-patches.diff`.
1. `internal/llm/openai.go`: send `max_completion_tokens` instead of `max_tokens` when `BaseURL` contains `api.openai.com` (same patch as the pilot; only gpt-5.4-mini needed it, the Anthropic route never used the branch).
2. `internal/game/runner.go`: **the "per-game token stop rule" is not in the repo** (I grepped for it; the pilots just never reached the limit). I added it locally: before each agent move, if the game's input plus output tokens so far exceed 300,000, stop the game and record method `TokenCap`. Because the check happens between moves, a game can end slightly above 300k (largest: 304,105). 13 games ended this way (12 Haiku 5.5, 1 Sonnet 5.5). Results for those games are "unfinished" in the table above; their moves are included in all analyses.

## Incidents and honest gaps

- **Spans from the Sonnet 5.5 Collector: one "Exporting failed / Dropping data" log line.** I saw `1` from the log grep right before tearing the Collector down, and the container log is gone after teardown, so I cannot show the line. I checked completeness in Grafana Cloud instead (TraceQL metrics through `gcx --context observabilitygambit`): per game, the Cloud has **all 200 Sonnet games and 11,250 `chess.move` spans against 11,249 locally** (one game, `g20261112T004951-0123`, has 101 vs 100; no game has fewer in Cloud than locally). So nothing was lost; the line was a retried transient. The other three models: 0 export failures in the log and Cloud counts equal local (4,210, 4,399, 7,433). The Cloud count right after the batch finished read low (9,884 of 11,249), which was ingestion lag that settled within the hour.
- **Haiku 5.5 and Sonnet 5.5 hit `finish_length`** on 53 and 83 moves at 4,096 max tokens; 2 fallbacks and 2 LLM errors on Sonnet, 1 fallback on Haiku 4.5, 1 LLM error on gpt-5.4-mini.
- **Not tested / not available:** `reasoning_effort`/thinking-budget settings (the repo cannot set them; reasoning tokens stay 0), temperatures other than the provider default, an equal-length or equal-position comparison across models, adjustment for position difficulty beyond move number, and provider invoices.
- **Duplicated trace content is large:** Sonnet 5.5 traces are about 9.7 MB compressed in the archive (96 MB raw); Haiku 5.5 about 7.5 MB (80 MB raw).

## Dashboard

The `gambit-tempo` dashboard's `run` variable is a custom list; I changed its query from `pilot-1,pilot-2,pilot-3` to `pilot-1,pilot-2,pilot-3,real-1` with `gcx --context observabilitygambit dashboards update gambit-tempo` (confirmed by `get`). To revert, set the query back to `pilot-1,pilot-2,pilot-3`; the pre-change manifest is `dashboard-gambit-tempo.before.json` (its `resourceVersion` is stale, so re-fetch before updating). All five real-1 models share the single run value `real-1` and differ by `gambit.model` (`claude-haiku-4-5`, `gpt-5.4-mini`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `qwen3-14b-awq`).

## Recordings and push

- Local: `/Users/nic/git/firstmate/data/og-real-runs/<model>/` (`data/traces/traces.jsonl`, `data/moves.jsonl`, `data/games.jsonl`, `out/` with `report.md`, `model.json`, `stats.txt`, `batch.log` one level up), and `archive/real-1-<model>.tar.gz` for the four models (4.3 to 9.7 MB each, the same layout as the repo's README: `data/` and `out/`). Raw OTLP, no rotation (each under 200 MB).
- **Key-material scan before the push** (`_infra/scan.py`): for all five archives (my four plus Qwen's `/Users/nic/git/firstmate/data/og-qwen-runs/archive/real-1-qwen3-14b-awq.tar.gz`), it streams every file in the tar and searches for the exact values of every `.env` entry of 8+ characters and for patterns (Anthropic/OpenAI `sk-` keys, `glc_` tokens, AWS key ids, private-key headers, Bearer/Basic authorization values, Slack/GitHub tokens). Result: **0 hits in all five**. A positive control (a synthetic `sk-ant-...` string in a tar) was caught by the scanner. The run notes and README text were also scanned (0 hits). This does not guarantee that no secret could be present, only that none of those formats or exact values was found.
- **Push (captain-approved, inbox 003)**, over HTTPS with the `gh` credential into a fresh clone: confirmed `nicolevanderhoeven/gambit-data` is PRIVATE before and after, one commit https://github.com/nicolevanderhoeven/gambit-data/commit/7dc5776 on `main` (README table plus five `runs/real-1-<model>.md` notes), and five releases, each with its archive, matching how the repo takes pilots (one release per run, notes in `runs/`):
  - https://github.com/nicolevanderhoeven/gambit-data/releases/tag/real-1-claude-haiku-4-5
  - https://github.com/nicolevanderhoeven/gambit-data/releases/tag/real-1-gpt-5.4-mini
  - https://github.com/nicolevanderhoeven/gambit-data/releases/tag/real-1-claude-sonnet-5-5
  - https://github.com/nicolevanderhoeven/gambit-data/releases/tag/real-1-claude-haiku-5-5
  - https://github.com/nicolevanderhoeven/gambit-data/releases/tag/real-1-qwen3-14b-awq
- Nothing was pushed to Sonal's repo; no PRs or comments anywhere.

## Cleanup

All my Docker resources are gone: the per-model compose projects (`og-real-claude-haiku-4-5`, `og-real-gpt-5-4-mini`, `og-real-claude-sonnet-5-5`, `og-real-claude-haiku-5-5`), the analysis stack (`og-real-analysis`: ClickHouse plus replay Collector) and the `og-real-agent` image; verified 0 containers, networks, volumes and images named `og-real*` remain. The watchdog process is stopped. I did not touch the `obsidian-*`, `shared-mysql` and `traefik-proxy` containers or any `og-qwen*` resources. The worktree clone of `gambit-data` (`gd/`) is scratch and is discarded with the worktree.

## Recommendations

1. **For the talk:** the defensible claim is "for models that think before answering, how long and how much they thought on a move predicts a blunder about as well as 0.60 to 0.66 AUC after matching move number, and trace features add 3 to 4 AUC points over the position alone; for non-thinking models, nothing beyond move number." Say it with the observational caveat. Do not claim a warning system from these numbers (alert precision 28% at 41% recall for Haiku 5.5 on an 11% base rate is a weak classifier).
2. **Best next analysis (cheap, no new model calls):** add Stockfish position difficulty (for example the number of near-best moves, or the eval swing at depth 14 vs depth 8) as a control and as a stratifier, to separate "the model slowed down because the position was hard" from "the model slowed down because it was about to err". All data needed is already in `moves.jsonl` plus the raw FENs.
3. **A re-run after Sonal adds the remaining GenAI semconv** is only needed for fields that cannot be recovered at replay, mainly real thinking tokens (reasoning tokens are 0 on every call here). Everything else (latency, calls, tokens, prompts, answers) is in the raw recordings and can be replayed with `make replay`.
4. **Upstream suggestions for Sonal** (I have proposed nothing): send `max_completion_tokens` to OpenAI (5 lines, the local patch), add a per-game token budget (13 of 400 Anthropic-model games needed one), expose a thinking/reasoning-effort setting, and record per-call `finish_reason` (only a per-move flag exists today). Consider `--max-tokens 8192` for Sonnet 5.5 and Haiku 5.5, since 53 and 83 moves hit 4,096.
5. **If more Sonnet 5.5 data is wanted:** budget about $0.80 per game ($160 per 200).

## Reproduce

```
# per model, from /Users/nic/git/firstmate/data/og-real-runs/_infra (keys loaded inside the script)
./run.sh <tag> up                 # start the Collector (tags: claude-haiku-4-5 gpt-5.4-mini claude-sonnet-5-5 claude-haiku-5-5)
./run.sh <tag> play 1 1           # 1-game check, then check the Collector log for export failures
./run.sh <tag> play 199 <par>     # the batch
python3 spend.py                  # spend per model from moves.jsonl
python3 stats.py <tag>            # raw AUC, quartile and adjusted ORs
python3 strat.py                  # move-number-stratified AUCs (all models + Qwen)
./run.sh <tag> down
# repo analysis: docker run --rm -v <model>/data:/app/data -v <model>/out:/app/out og-real-agent analyze --data data --out out
```

## Files (`/Users/nic/git/firstmate/data/og-real-runs/`)

`report.md` (this file) · `<model>/data`, `<model>/out`, `<model>/batch.log` · `archive/` · `clickhouse-results.txt` · `stratified-auc.txt` (coarse strata), `stratified-auc-per-move.txt` (used above) · `local-patches.diff` · `dashboard-gambit-tempo.before.json` · `_infra/` (compose, Collector config, `run.sh`, `spend.py`, `stats.py`, `strat.py`, `scan.py`, `watchdog.sh`, `analysis/` with ClickHouse replay and SQL).

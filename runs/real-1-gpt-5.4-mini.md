# real-1-gpt-5.4-mini: OpenAI gpt-5.4-mini, 200 games, 2026-11-11

Settings: `--games 200 --parallel 3 --temperature -1 --max-tokens 2048`, model `gpt-5.4-mini`, Stockfish opponent Elo 1400, grader depth 14, content capture on. Needed the local `max_completion_tokens` patch (not in the code repo) and a local 300,000-token per-game stop (never triggered).
Result: 0 wins, 199 losses, 1 draw (fivefold repetition); 4,399 agent moves; 294 blunders (6.7% of moves, 20.6% of contested moves); 77 illegal attempts, 0 fallbacks, 1 LLM error; 4.47M in / 0.43M out tokens; 0 reasoning tokens reported; USD 5.27 at list price ($0.75 / $4.50 per MTok).
Grafana Cloud: `gambit.run=real-1`, `gambit.model=gpt-5.4-mini`.

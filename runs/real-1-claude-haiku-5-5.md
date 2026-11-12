# real-1-claude-haiku-5-5: Claude Haiku 5.5, 200 games, 2026-11-11

Settings: `--games 200 --parallel 4 --temperature -1 --max-tokens 4096`, model `claude-haiku-5-5`, Stockfish opponent Elo 1400, grader depth 14, content capture on, local 300,000-token per-game stop (triggered in 12 games; those games are recorded with method `TokenCap`).
Result: 3 wins, 185 losses, 12 unfinished (token stop); 7,433 agent moves; 398 blunders (5.4% of moves, 11.1% of contested moves); 166 illegal attempts, 0 fallbacks, 0 LLM errors, 53 moves flagged `finish_length`; 12.79M in / 14.12M out tokens (thinking billed as output; reasoning tokens reported as 0); USD 8.34 at list price ($0.10 / $0.50 per MTok, prompts up to 100k tokens).
Grafana Cloud: `gambit.run=real-1`, `gambit.model=claude-haiku-5-5`.

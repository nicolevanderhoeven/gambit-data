# real-1-claude-sonnet-5-5: Claude Sonnet 5.5, 200 games, 2026-11-11/12

Settings: `--games 200 --parallel 3 --temperature -1 --max-tokens 4096`, model `claude-sonnet-5-5` on the Anthropic OpenAI-compatible endpoint, Stockfish opponent Elo 1400, grader depth 14, content capture on, local 300,000-token per-game stop (triggered once).
Result: 41 wins, 137 losses, 7 draws, 15 unfinished (14 hit the 200-ply limit, 1 hit the token stop); 11,249 agent moves; 486 blunders (4.3% of moves, 7.7% of contested moves); 743 illegal attempts, 2 fallbacks, 2 LLM errors, 83 moves flagged `finish_length`; 13.59M in / 13.34M out tokens (thinking is billed as output; reasoning tokens reported as 0); USD 160.53 at list price ($2 / $10 per MTok). Spend limit raised to USD 175 by the captain.
Grafana Cloud: `gambit.run=real-1`, `gambit.model=claude-sonnet-5-5`.

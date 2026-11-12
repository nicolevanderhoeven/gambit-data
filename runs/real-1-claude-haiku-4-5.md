# real-1-claude-haiku-4-5: Claude Haiku 4.5, 200 games, 2026-11-11

Settings: `--games 200 --parallel 3 --temperature -1 --max-tokens 2048`, model `claude-haiku-4-5-20251001` on the Anthropic OpenAI-compatible endpoint, Stockfish opponent Elo 1400, grader depth 14, content capture on, unmodified code except a local 300,000-token per-game stop (never triggered).
Result: 0 wins, 200 losses (all checkmate); 4,210 agent moves; 278 blunders (6.6% of moves, 20.3% of contested moves); 183 illegal attempts, 1 fallback, 0 LLM errors; 8.96M in / 1.48M out tokens; USD 16.36 at list price ($1 / $5 per MTok).
Grafana Cloud: `gambit.run=real-1`, `gambit.model=claude-haiku-4-5`.

# real-1-qwen3-14b-awq: Qwen3-14B-AWQ (open weights, vLLM on a GCP GPU VM), 200 games, 2026-11-11

Settings: `--games 200 --parallel 3 --temperature -1 --max-tokens 2048`, thinking off, Stockfish opponent Elo 1400, grader depth 14, content capture on.
Result: 0 wins, 200 losses (all checkmate); 3,191 agent moves; 270 blunders (8.5% of moves, 21.7% of contested moves); 159 illegal attempts on 152 moves, 0 fallbacks, 0 LLM errors; 4.24M in / 0.11M out tokens; no API spend, VM about USD 1.5 (estimate).
Grafana Cloud: `gambit.run=real-1`, `gambit.model=qwen3-14b-awq`.

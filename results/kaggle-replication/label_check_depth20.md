# Label check: depth 14 against depth 20

Random sample of 8000 contested LLM moves with telemetry (seed 3), re-graded at depth 20 (Stockfish 15.1, Threads 1, Hash 64, fresh hash per search).

| | value |
|---|---|
| moves | 8000 |
| blunder rate, depth 14 | 5.34% |
| blunder rate, depth 20 | 5.78% |
| blunder label agreement | 98.76% |
| Cohen's kappa (blunder) | 0.882 |
| depth-14 blunders also blunders at depth 20 | 92.5% |
| depth-20 blunders also blunders at depth 14 | 85.5% |
| correlation of win-chance drop | 0.953 |
| median nodes per depth-20 search (before-move position) | 821468 |
| still contested at depth 20 | 96.8% |

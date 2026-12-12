# Label check: depth 14 against depth 20

Random sample of 8000 contested human moves (seed 3), re-graded at depth 20 (Stockfish 15.1, Threads 1, Hash 64, fresh hash per search).

| | value |
|---|---|
| moves | 8000 |
| blunder rate, depth 14 | 6.01% |
| blunder rate, depth 20 | 6.28% |
| blunder label agreement | 98.29% |
| Cohen's kappa (blunder) | 0.852 |
| depth-14 blunders also blunders at depth 20 | 87.9% |
| depth-20 blunders also blunders at depth 14 | 84.3% |
| correlation of win-chance drop | 0.946 |
| median nodes per depth-20 search (before-move position) | 811011 |
| still contested at depth 20 | 97.2% |

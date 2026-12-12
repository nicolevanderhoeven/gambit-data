| Measure | Humans, low band | Humans, mid band | Humans, high band | Humans, all | Kaggle, 43 models | OG, 14 settings |
|---|---|---|---|---|---|---|
| Contested moves / blunders | 89,617 / 8,531 | 135,108 / 8,766 | 208,704 / 8,431 | 433,429 / 25,728 | 495,386 / 26,908 | 29,644 / 3,854 |
| Time (latency) matched AUC, move number x difficulty thirds | 0.588 [0.580, 0.595] | 0.603 [0.597, 0.611] | 0.620 [0.613, 0.627] | 0.610 [0.606, 0.615] | 0.666 [0.662, 0.670] | 0.45 to 0.67 across settings (Opus 0.666; the lowest are runs without reasoning and Luna high) |
| Time (latency) matched AUC, move number only | 0.585 [0.577, 0.593] | 0.594 [0.586, 0.601] | 0.610 [0.604, 0.617] | 0.601 [0.596, 0.605] | 0.669 [0.665, 0.673] | 0.44 to 0.70 |
| Own-pace time (time relative to the player's median), matched AUC | 0.600 [0.594, 0.609] | 0.620 [0.613, 0.627] | 0.629 [0.621, 0.635] | 0.622 [0.618, 0.627] | n/a | n/a |
| Difficulty alone, unmatched AUC | 0.766 [0.761, 0.772] | 0.778 [0.774, 0.783] | 0.790 [0.785, 0.795] | 0.782 [0.779, 0.785] | 0.74 to 0.85 per model | 0.74 to 0.81 |
| Held-out gain of time over position + difficulty | +0.007 [+0.006, +0.008] | +0.007 [+0.006, +0.009] | +0.010 [+0.008, +0.011] | +0.008 [+0.008, +0.009] | +0.019 to +0.069 per model | +0.02 to +0.03 |

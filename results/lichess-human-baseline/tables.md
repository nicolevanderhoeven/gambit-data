# Lichess human baseline: tables

```
{
 "moves_dropped_time_below_minus_2s": 8,
 "moves_graded": 541206,
 "games": 9969,
 "players": 17983,
 "contested": 433429,
 "contested_without_difficulty_row": 0,
 "cells": {
  "low_blitz": {
   "contested": 62298,
   "blunders": 5721
  },
  "low_rapid": {
   "contested": 27319,
   "blunders": 2810
  },
  "mid_blitz": {
   "contested": 98545,
   "blunders": 6319
  },
  "mid_rapid": {
   "contested": 36563,
   "blunders": 2447
  },
  "high_blitz": {
   "contested": 158902,
   "blunders": 6238
  },
  "high_rapid": {
   "contested": 49802,
   "blunders": 2193
  }
 }
}
```

Bootstrap: 200 reps over whole games (players for the rows marked "player"). Matched = 11 move-number bins x tertiles of the per-cell difficulty index (m11xdiff). Strata lie inside one cell (band x speed).

## Cells

| Cell | games | players | contested | blunders | rate | median time (s) | time 0 s | time <= 1 s | median rating | median clock (s) | difficulty AUC (unmatched) | engine-only AUC | rho(time, difficulty) | rho(time, swing 8-14) | rho(time, move no.) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| low_blitz | 1815 | 3512 | 62298 | 5721 | 9.2% | 3 | 5% | 24% | 1241 | 180 | 0.766 | 0.755 | 0.20 | 0.12 | 0.34 |
| low_rapid | 784 | 1524 | 27319 | 2810 | 10.3% | 5 | 2% | 13% | 1240 | 560 | 0.766 | 0.752 | 0.16 | 0.10 | 0.25 |
| mid_blitz | 2271 | 4293 | 98545 | 6319 | 6.4% | 2 | 7% | 31% | 1745 | 177 | 0.780 | 0.765 | 0.22 | 0.12 | 0.40 |
| mid_rapid | 776 | 1509 | 36563 | 2447 | 6.7% | 5 | 2% | 15% | 1745 | 546 | 0.768 | 0.752 | 0.17 | 0.11 | 0.31 |
| high_blitz | 3391 | 5582 | 158902 | 6238 | 3.9% | 2 | 9% | 35% | 2140 | 168 | 0.792 | 0.769 | 0.22 | 0.12 | 0.40 |
| high_rapid | 932 | 1598 | 49802 | 2193 | 4.4% | 5 | 3% | 16% | 2112 | 528 | 0.772 | 0.752 | 0.18 | 0.12 | 0.29 |

## Matched AUC, subset "all", game clusters

| Scope | signal | strata | contested | blunders | coverage | AUC [95% CI] |
|---|---|---|---|---|---|---|
| all bands | log_time | m11 | 433429 | 25728 | 100% | 0.601 [0.596, 0.605] |
| all bands | log_time | m11xdiff | 433429 | 25728 | 100% | 0.610 [0.606, 0.615] |
| all bands | log_time | m11xeng | 433429 | 25728 | 100% | 0.613 [0.608, 0.617] |
| all bands | log_time | m11xd5 | 433429 | 25728 | 100% | 0.614 [0.609, 0.618] |
| all bands | log_time | m11xd10 | 433429 | 25728 | 100% | 0.612 [0.607, 0.617] |
| all bands | log_time | m11xdiffxclk | 433429 | 25728 | 100% | 0.614 [0.608, 0.620] |
| all bands | log_time | m11xdiffxelo | 433429 | 25728 | 100% | 0.610 [0.605, 0.615] |
| all bands | rel_time | m11 | 433429 | 25728 | 100% | 0.610 [0.606, 0.615] |
| all bands | rel_time | m11xdiff | 433429 | 25728 | 100% | 0.622 [0.618, 0.627] |
| all bands | rel_time | m11xeng | 433429 | 25728 | 100% | 0.624 [0.620, 0.629] |
| all bands | rel_time | m11xd5 | 433429 | 25728 | 100% | 0.626 [0.621, 0.630] |
| all bands | rel_time | m11xd10 | 433429 | 25728 | 100% | 0.624 [0.619, 0.629] |
| all bands | rel_time | m11xdiffxclk | 433429 | 25728 | 100% | 0.623 [0.617, 0.629] |
| all bands | rel_time | m11xdiffxelo | 433429 | 25728 | 100% | 0.622 [0.617, 0.627] |
| all bands | log_frac | m11 | 433429 | 25728 | 100% | 0.605 [0.600, 0.610] |
| all bands | log_frac | m11xdiff | 433429 | 25728 | 100% | 0.611 [0.606, 0.616] |
| all bands | log_frac | m11xeng | 433429 | 25728 | 100% | 0.613 [0.608, 0.618] |
| all bands | log_frac | m11xd5 | 433429 | 25728 | 100% | 0.614 [0.610, 0.618] |
| all bands | log_frac | m11xd10 | 433429 | 25728 | 100% | 0.612 [0.607, 0.617] |
| all bands | log_frac | m11xdiffxclk | 433429 | 25728 | 100% | 0.612 [0.607, 0.617] |
| all bands | log_frac | m11xdiffxelo | 433429 | 25728 | 100% | 0.611 [0.607, 0.616] |
| all bands | neg_clock | m11 | 433429 | 25728 | 100% | 0.531 [0.526, 0.537] |
| all bands | neg_clock | m11xdiff | 433429 | 25728 | 100% | 0.518 [0.513, 0.523] |
| all bands | neg_clock | m11xeng | 433429 | 25728 | 100% | 0.519 [0.513, 0.525] |
| all bands | neg_clock | m11xd5 | 433429 | 25728 | 100% | 0.517 [0.512, 0.522] |
| all bands | neg_clock | m11xd10 | 433429 | 25728 | 100% | 0.515 [0.510, 0.520] |
| all bands | neg_clock | m11xdiffxclk | 433429 | 25728 | 100% | 0.508 [0.502, 0.514] |
| all bands | neg_clock | m11xdiffxelo | 433429 | 25728 | 100% | 0.521 [0.515, 0.527] |
| low band | log_time | m11 | 89617 | 8531 | 100% | 0.585 [0.577, 0.593] |
| low band | log_time | m11xdiff | 89617 | 8531 | 100% | 0.588 [0.580, 0.595] |
| low band | log_time | m11xeng | 89617 | 8531 | 100% | 0.590 [0.582, 0.597] |
| low band | log_time | m11xd5 | 89617 | 8531 | 100% | 0.589 [0.583, 0.596] |
| low band | log_time | m11xd10 | 89617 | 8531 | 100% | 0.588 [0.581, 0.596] |
| low band | log_time | m11xdiffxclk | 89617 | 8531 | 100% | 0.588 [0.580, 0.595] |
| low band | log_time | m11xdiffxelo | 89617 | 8531 | 100% | 0.587 [0.579, 0.594] |
| low band | rel_time | m11 | 89617 | 8531 | 100% | 0.591 [0.585, 0.599] |
| low band | rel_time | m11xdiff | 89617 | 8531 | 100% | 0.600 [0.594, 0.609] |
| low band | rel_time | m11xeng | 89617 | 8531 | 100% | 0.602 [0.595, 0.609] |
| low band | rel_time | m11xd5 | 89617 | 8531 | 100% | 0.603 [0.596, 0.610] |
| low band | rel_time | m11xd10 | 89617 | 8531 | 100% | 0.602 [0.595, 0.608] |
| low band | rel_time | m11xdiffxclk | 89617 | 8531 | 100% | 0.600 [0.591, 0.608] |
| low band | rel_time | m11xdiffxelo | 89617 | 8531 | 100% | 0.600 [0.593, 0.607] |
| low band | log_frac | m11 | 89617 | 8531 | 100% | 0.588 [0.581, 0.596] |
| low band | log_frac | m11xdiff | 89617 | 8531 | 100% | 0.588 [0.580, 0.596] |
| low band | log_frac | m11xeng | 89617 | 8531 | 100% | 0.590 [0.582, 0.597] |
| low band | log_frac | m11xd5 | 89617 | 8531 | 100% | 0.589 [0.582, 0.596] |
| low band | log_frac | m11xd10 | 89617 | 8531 | 100% | 0.588 [0.580, 0.595] |
| low band | log_frac | m11xdiffxclk | 89617 | 8531 | 100% | 0.587 [0.580, 0.596] |
| low band | log_frac | m11xdiffxelo | 89617 | 8531 | 100% | 0.587 [0.580, 0.594] |
| low band | neg_clock | m11 | 89617 | 8531 | 100% | 0.531 [0.520, 0.540] |
| low band | neg_clock | m11xdiff | 89617 | 8531 | 100% | 0.519 [0.510, 0.529] |
| low band | neg_clock | m11xeng | 89617 | 8531 | 100% | 0.520 [0.510, 0.529] |
| low band | neg_clock | m11xd5 | 89617 | 8531 | 100% | 0.518 [0.510, 0.527] |
| low band | neg_clock | m11xd10 | 89617 | 8531 | 100% | 0.517 [0.507, 0.525] |
| low band | neg_clock | m11xdiffxclk | 89617 | 8531 | 100% | 0.513 [0.504, 0.521] |
| low band | neg_clock | m11xdiffxelo | 89617 | 8531 | 100% | 0.519 [0.509, 0.527] |
| mid band | log_time | m11 | 135108 | 8766 | 100% | 0.594 [0.586, 0.601] |
| mid band | log_time | m11xdiff | 135108 | 8766 | 100% | 0.603 [0.597, 0.611] |
| mid band | log_time | m11xeng | 135108 | 8766 | 100% | 0.604 [0.596, 0.611] |
| mid band | log_time | m11xd5 | 135108 | 8766 | 100% | 0.607 [0.600, 0.613] |
| mid band | log_time | m11xd10 | 135108 | 8766 | 100% | 0.607 [0.599, 0.614] |
| mid band | log_time | m11xdiffxclk | 135108 | 8766 | 100% | 0.606 [0.598, 0.613] |
| mid band | log_time | m11xdiffxelo | 135108 | 8766 | 100% | 0.603 [0.596, 0.612] |
| mid band | rel_time | m11 | 135108 | 8766 | 100% | 0.607 [0.601, 0.615] |
| mid band | rel_time | m11xdiff | 135108 | 8766 | 100% | 0.620 [0.613, 0.627] |
| mid band | rel_time | m11xeng | 135108 | 8766 | 100% | 0.621 [0.612, 0.628] |
| mid band | rel_time | m11xd5 | 135108 | 8766 | 100% | 0.623 [0.617, 0.630] |
| mid band | rel_time | m11xd10 | 135108 | 8766 | 100% | 0.624 [0.617, 0.631] |
| mid band | rel_time | m11xdiffxclk | 135108 | 8766 | 100% | 0.619 [0.613, 0.627] |
| mid band | rel_time | m11xdiffxelo | 135108 | 8766 | 100% | 0.620 [0.614, 0.628] |
| mid band | log_frac | m11 | 135108 | 8766 | 100% | 0.601 [0.594, 0.609] |
| mid band | log_frac | m11xdiff | 135108 | 8766 | 100% | 0.607 [0.599, 0.615] |
| mid band | log_frac | m11xeng | 135108 | 8766 | 100% | 0.608 [0.601, 0.616] |
| mid band | log_frac | m11xd5 | 135108 | 8766 | 100% | 0.610 [0.603, 0.617] |
| mid band | log_frac | m11xd10 | 135108 | 8766 | 100% | 0.610 [0.601, 0.617] |
| mid band | log_frac | m11xdiffxclk | 135108 | 8766 | 100% | 0.604 [0.596, 0.610] |
| mid band | log_frac | m11xdiffxelo | 135108 | 8766 | 100% | 0.607 [0.600, 0.614] |
| mid band | neg_clock | m11 | 135108 | 8766 | 100% | 0.538 [0.529, 0.547] |
| mid band | neg_clock | m11xdiff | 135108 | 8766 | 100% | 0.527 [0.518, 0.536] |
| mid band | neg_clock | m11xeng | 135108 | 8766 | 100% | 0.528 [0.518, 0.536] |
| mid band | neg_clock | m11xd5 | 135108 | 8766 | 100% | 0.526 [0.518, 0.535] |
| mid band | neg_clock | m11xd10 | 135108 | 8766 | 100% | 0.524 [0.514, 0.532] |
| mid band | neg_clock | m11xdiffxclk | 135108 | 8766 | 100% | 0.505 [0.496, 0.514] |
| mid band | neg_clock | m11xdiffxelo | 135108 | 8766 | 100% | 0.528 [0.520, 0.537] |
| high band | log_time | m11 | 208704 | 8431 | 100% | 0.610 [0.604, 0.617] |
| high band | log_time | m11xdiff | 208704 | 8431 | 100% | 0.620 [0.613, 0.627] |
| high band | log_time | m11xeng | 208704 | 8431 | 100% | 0.623 [0.616, 0.630] |
| high band | log_time | m11xd5 | 208704 | 8431 | 100% | 0.624 [0.616, 0.631] |
| high band | log_time | m11xd10 | 208704 | 8431 | 100% | 0.621 [0.614, 0.629] |
| high band | log_time | m11xdiffxclk | 208704 | 8431 | 100% | 0.623 [0.615, 0.632] |
| high band | log_time | m11xdiffxelo | 208704 | 8431 | 100% | 0.619 [0.612, 0.629] |
| high band | rel_time | m11 | 208704 | 8431 | 100% | 0.617 [0.609, 0.624] |
| high band | rel_time | m11xdiff | 208704 | 8431 | 100% | 0.629 [0.621, 0.635] |
| high band | rel_time | m11xeng | 208704 | 8431 | 100% | 0.632 [0.626, 0.640] |
| high band | rel_time | m11xd5 | 208704 | 8431 | 100% | 0.633 [0.625, 0.640] |
| high band | rel_time | m11xd10 | 208704 | 8431 | 100% | 0.630 [0.623, 0.638] |
| high band | rel_time | m11xdiffxclk | 208704 | 8431 | 100% | 0.630 [0.620, 0.638] |
| high band | rel_time | m11xdiffxelo | 208704 | 8431 | 100% | 0.629 [0.622, 0.636] |
| high band | log_frac | m11 | 208704 | 8431 | 100% | 0.612 [0.605, 0.620] |
| high band | log_frac | m11xdiff | 208704 | 8431 | 100% | 0.619 [0.613, 0.626] |
| high band | log_frac | m11xeng | 208704 | 8431 | 100% | 0.622 [0.615, 0.629] |
| high band | log_frac | m11xd5 | 208704 | 8431 | 100% | 0.622 [0.615, 0.629] |
| high band | log_frac | m11xd10 | 208704 | 8431 | 100% | 0.619 [0.610, 0.625] |
| high band | log_frac | m11xdiffxclk | 208704 | 8431 | 100% | 0.621 [0.612, 0.630] |
| high band | log_frac | m11xdiffxelo | 208704 | 8431 | 100% | 0.619 [0.613, 0.627] |
| high band | neg_clock | m11 | 208704 | 8431 | 100% | 0.527 [0.519, 0.536] |
| high band | neg_clock | m11xdiff | 208704 | 8431 | 100% | 0.513 [0.505, 0.522] |
| high band | neg_clock | m11xeng | 208704 | 8431 | 100% | 0.514 [0.504, 0.521] |
| high band | neg_clock | m11xd5 | 208704 | 8431 | 100% | 0.511 [0.502, 0.517] |
| high band | neg_clock | m11xd10 | 208704 | 8431 | 100% | 0.509 [0.501, 0.517] |
| high band | neg_clock | m11xdiffxclk | 208704 | 8431 | 100% | 0.509 [0.500, 0.521] |
| high band | neg_clock | m11xdiffxelo | 208704 | 8431 | 100% | 0.519 [0.509, 0.528] |
| low_blitz | log_time | m11 | 62298 | 5721 | 100% | 0.584 [0.575, 0.592] |
| low_blitz | log_time | m11xdiff | 62298 | 5721 | 100% | 0.586 [0.577, 0.595] |
| low_blitz | rel_time | m11 | 62298 | 5721 | 100% | 0.593 [0.585, 0.600] |
| low_blitz | rel_time | m11xdiff | 62298 | 5721 | 100% | 0.601 [0.592, 0.609] |
| low_rapid | log_time | m11 | 27319 | 2810 | 100% | 0.590 [0.580, 0.603] |
| low_rapid | log_time | m11xdiff | 27319 | 2810 | 100% | 0.595 [0.583, 0.607] |
| low_rapid | rel_time | m11 | 27319 | 2810 | 100% | 0.585 [0.574, 0.599] |
| low_rapid | rel_time | m11xdiff | 27319 | 2810 | 100% | 0.596 [0.585, 0.609] |
| mid_blitz | log_time | m11 | 98545 | 6319 | 100% | 0.593 [0.585, 0.601] |
| mid_blitz | log_time | m11xdiff | 98545 | 6319 | 100% | 0.603 [0.595, 0.611] |
| mid_blitz | rel_time | m11 | 98545 | 6319 | 100% | 0.608 [0.601, 0.616] |
| mid_blitz | rel_time | m11xdiff | 98545 | 6319 | 100% | 0.621 [0.612, 0.627] |
| mid_rapid | log_time | m11 | 36563 | 2447 | 100% | 0.597 [0.584, 0.610] |
| mid_rapid | log_time | m11xdiff | 36563 | 2447 | 100% | 0.606 [0.592, 0.617] |
| mid_rapid | rel_time | m11 | 36563 | 2447 | 100% | 0.600 [0.589, 0.614] |
| mid_rapid | rel_time | m11xdiff | 36563 | 2447 | 100% | 0.614 [0.601, 0.629] |
| high_blitz | log_time | m11 | 158902 | 6238 | 100% | 0.609 [0.600, 0.617] |
| high_blitz | log_time | m11xdiff | 158902 | 6238 | 100% | 0.619 [0.612, 0.627] |
| high_blitz | rel_time | m11 | 158902 | 6238 | 100% | 0.616 [0.607, 0.623] |
| high_blitz | rel_time | m11xdiff | 158902 | 6238 | 100% | 0.628 [0.621, 0.635] |
| high_rapid | log_time | m11 | 49802 | 2193 | 100% | 0.622 [0.607, 0.636] |
| high_rapid | log_time | m11xdiff | 49802 | 2193 | 100% | 0.633 [0.620, 0.646] |
| high_rapid | rel_time | m11 | 49802 | 2193 | 100% | 0.629 [0.616, 0.645] |
| high_rapid | rel_time | m11xdiff | 49802 | 2193 | 100% | 0.643 [0.631, 0.657] |

## Sensitivity subsets (time, m11xdiff)

| Scope | subset | contested | blunders | AUC [95% CI] |
|---|---|---|---|---|
| all bands | all | 433429 | 25728 | 0.610 [0.606, 0.615] |
| low band | all | 89617 | 8531 | 0.588 [0.580, 0.595] |
| mid band | all | 135108 | 8766 | 0.603 [0.597, 0.611] |
| high band | all | 208704 | 8431 | 0.620 [0.613, 0.627] |
| all bands | move >= 11 | 259682 | 21202 | 0.612 [0.607, 0.617] |
| all bands | no premoves (time > 0) | 406120 | 25263 | 0.601 [0.597, 0.606] |
| all bands | not computer-analysed games | 370217 | 22460 | 0.609 [0.603, 0.614] |
| all bands | increment games | 115091 | 6065 | 0.612 [0.604, 0.623] |
| all bands | no-increment games | 318338 | 19663 | 0.617 [0.610, 0.622] |
| all bands | both clocks > 180 s | 195561 | 11188 | 0.611 [0.606, 0.617] |
| low band | move >= 11 | 46350 | 6157 | 0.587 [0.577, 0.597] |
| low band | no premoves (time > 0) | 86029 | 8401 | 0.582 [0.575, 0.590] |
| low band | not computer-analysed games | 79178 | 7490 | 0.588 [0.579, 0.596] |
| low band | increment games | 29319 | 2405 | 0.598 [0.582, 0.611] |
| low band | no-increment games | 60298 | 6126 | 0.592 [0.584, 0.601] |
| low band | both clocks > 180 s | 54009 | 4822 | 0.594 [0.586, 0.604] |
| mid band | move >= 11 | 81654 | 7447 | 0.604 [0.595, 0.612] |
| mid band | no premoves (time > 0) | 127270 | 8615 | 0.596 [0.588, 0.603] |
| mid band | not computer-analysed games | 121971 | 7949 | 0.605 [0.598, 0.614] |
| mid band | increment games | 36587 | 2113 | 0.604 [0.590, 0.615] |
| mid band | no-increment games | 98521 | 6653 | 0.608 [0.601, 0.617] |
| mid band | both clocks > 180 s | 68121 | 3740 | 0.608 [0.598, 0.618] |
| high band | move >= 11 | 131678 | 7598 | 0.621 [0.613, 0.629] |
| high band | no premoves (time > 0) | 192821 | 8247 | 0.609 [0.600, 0.616] |
| high band | not computer-analysed games | 169068 | 7021 | 0.617 [0.610, 0.624] |
| high band | increment games | 49185 | 1547 | 0.629 [0.611, 0.643] |
| high band | no-increment games | 159519 | 6884 | 0.625 [0.618, 0.633] |
| high band | both clocks > 180 s | 73431 | 2626 | 0.630 [0.617, 0.640] |

## Player-cluster bootstrap (m11xdiff)

| Scope | signal | AUC [95% CI, players resampled] |
|---|---|---|
| all bands | log_time | 0.610 [0.606, 0.615] |
| all bands | rel_time | 0.622 [0.617, 0.627] |
| low band | log_time | 0.588 [0.581, 0.595] |
| low band | rel_time | 0.600 [0.593, 0.607] |
| mid band | log_time | 0.603 [0.596, 0.611] |
| mid band | rel_time | 0.620 [0.612, 0.626] |
| high band | log_time | 0.620 [0.613, 0.627] |
| high band | rel_time | 0.629 [0.622, 0.636] |

## Difficulty index alone

| Scope | strata | AUC [95% CI] |
|---|---|---|
| all bands | unmatched (within cell) | 0.782 [0.779, 0.785] |
| all bands | matched on move number | 0.726 [0.722, 0.730] |
| low band | unmatched (within cell) | 0.766 [0.761, 0.772] |
| low band | matched on move number | 0.723 [0.715, 0.728] |
| mid band | unmatched (within cell) | 0.778 [0.774, 0.783] |
| mid band | matched on move number | 0.726 [0.719, 0.732] |
| high band | unmatched (within cell) | 0.790 [0.785, 0.795] |
| high band | matched on move number | 0.727 [0.720, 0.733] |
| low_blitz | unmatched (within cell) | 0.766 [0.761, 0.771] |
| low_blitz | matched on move number | 0.723 [0.716, 0.730] |
| low_rapid | unmatched (within cell) | 0.766 [0.757, 0.774] |
| low_rapid | matched on move number | 0.723 [0.713, 0.733] |
| mid_blitz | unmatched (within cell) | 0.780 [0.774, 0.785] |
| mid_blitz | matched on move number | 0.726 [0.718, 0.733] |
| mid_rapid | unmatched (within cell) | 0.768 [0.760, 0.776] |
| mid_rapid | matched on move number | 0.728 [0.717, 0.739] |
| high_blitz | unmatched (within cell) | 0.792 [0.787, 0.798] |
| high_blitz | matched on move number | 0.728 [0.721, 0.734] |
| high_rapid | unmatched (within cell) | 0.772 [0.763, 0.781] |
| high_rapid | matched on move number | 0.718 [0.706, 0.731] |

## Held-out gain of time over position + difficulty (grouped 5-fold OOF AUC)

| Scope | trace | AUC position+difficulty | AUC with trace | gain [95% CI] |
|---|---|---|---|---|
| all bands | time | 0.804 | 0.813 | 0.008 [0.008, 0.009] |
| all bands | time + relative time + clock share + both clocks | 0.804 | 0.816 | 0.012 [0.011, 0.013] |
| low band | time | 0.784 | 0.790 | 0.007 [0.006, 0.008] |
| low band | time + relative time + clock share + both clocks | 0.784 | 0.794 | 0.010 [0.009, 0.012] |
| mid band | time | 0.803 | 0.810 | 0.007 [0.006, 0.009] |
| mid band | time + relative time + clock share + both clocks | 0.803 | 0.814 | 0.012 [0.010, 0.013] |
| high band | time | 0.813 | 0.823 | 0.010 [0.008, 0.011] |
| high band | time + relative time + clock share + both clocks | 0.813 | 0.826 | 0.013 [0.011, 0.014] |
| low_blitz | time | 0.784 | 0.790 | 0.006 [0.005, 0.008] |
| low_blitz | time + relative time + clock share + both clocks | 0.784 | 0.794 | 0.010 [0.008, 0.012] |
| low_rapid | time | 0.782 | 0.791 | 0.008 [0.006, 0.011] |
| low_rapid | time + relative time + clock share + both clocks | 0.782 | 0.793 | 0.010 [0.008, 0.013] |
| mid_blitz | time | 0.805 | 0.812 | 0.007 [0.006, 0.008] |
| mid_blitz | time + relative time + clock share + both clocks | 0.805 | 0.817 | 0.012 [0.010, 0.014] |
| mid_rapid | time | 0.789 | 0.797 | 0.008 [0.005, 0.010] |
| mid_rapid | time + relative time + clock share + both clocks | 0.789 | 0.800 | 0.011 [0.008, 0.014] |
| high_blitz | time | 0.815 | 0.824 | 0.009 [0.008, 0.011] |
| high_blitz | time + relative time + clock share + both clocks | 0.815 | 0.827 | 0.012 [0.011, 0.014] |
| high_rapid | time | 0.797 | 0.809 | 0.013 [0.009, 0.016] |
| high_rapid | time + relative time + clock share + both clocks | 0.797 | 0.814 | 0.017 [0.014, 0.021] |

## Odds ratio of a blunder per 1 SD of the signal (logistic regression with difficulty logit, log move number, both clocks, cell)

| Scope | signal | odds ratio [95% CI] |
|---|---|---|
| all bands | log_time | 1.45 [1.44, 1.47] |
| all bands | rel_time | 1.51 [1.49, 1.53] |
| low band | log_time | 1.38 [1.35, 1.41] |
| low band | rel_time | 1.44 [1.40, 1.47] |
| mid band | log_time | 1.46 [1.42, 1.49] |
| mid band | rel_time | 1.52 [1.49, 1.57] |
| high band | log_time | 1.51 [1.47, 1.54] |
| high band | rel_time | 1.54 [1.51, 1.57] |

## Blunder rate by time spent and difficulty third (within band)

| Band | time | all | easiest third | middle third | hardest third | moves |
|---|---|---|---|---|---|---|
| low | 0 s | 3.6% | 0.7% | 5.1% | 7.6% | 3588 |
| low | 1 s | 4.4% | 1.0% | 4.6% | 10.7% | 15131 |
| low | 2-3 s | 7.1% | 1.4% | 6.2% | 14.7% | 25734 |
| low | 4-7 s | 10.8% | 1.9% | 8.0% | 21.0% | 21454 |
| low | 8-15 s | 14.2% | 2.4% | 9.1% | 26.7% | 14899 |
| low | 16+ s | 16.7% | 2.7% | 10.1% | 29.6% | 8811 |
| mid | 0 s | 1.9% | 0.3% | 1.8% | 5.0% | 7838 |
| mid | 1 s | 3.0% | 0.6% | 2.7% | 7.8% | 27634 |
| mid | 2-3 s | 4.9% | 0.8% | 3.9% | 10.2% | 39836 |
| mid | 4-7 s | 8.2% | 1.4% | 5.0% | 16.2% | 28949 |
| mid | 8-15 s | 10.1% | 1.5% | 6.0% | 19.3% | 19225 |
| mid | 16+ s | 13.0% | 2.0% | 7.3% | 23.7% | 11626 |
| high | 0 s | 1.2% | 0.2% | 1.1% | 2.7% | 15883 |
| high | 1 s | 1.7% | 0.2% | 1.5% | 4.7% | 47607 |
| high | 2-3 s | 3.0% | 0.4% | 2.1% | 6.6% | 58547 |
| high | 4-7 s | 5.1% | 0.8% | 3.1% | 10.2% | 41492 |
| high | 8-15 s | 7.3% | 1.0% | 3.9% | 14.1% | 27363 |
| high | 16+ s | 8.8% | 1.4% | 4.7% | 16.1% | 17812 |

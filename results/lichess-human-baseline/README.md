# Lichess human baseline (11 Dec 2026)

The OG matched-AUC test, run on human games from the Lichess database: does the time a player spent on a move predict a blunder once move number and position difficulty are matched? Same engine (Stockfish 15.1, depth 14), same blunder label (win-chance drop of 0.3 or more), same contested filter (|eval| <= 400 cp) and same nine difficulty measures as `results/kaggle-replication`. No model calls. About USD 1.7 of spot-VM time.

Data: the first 1.5 GB (about 62 hours, from 1 Nov 2026) of `lichess_db_standard_rated_2026-11.pgn.zst`, sampled to 9,969 rated blitz and rapid games in three rating bands (both players 1000-1399, 1600-1899, 2000+). 541,206 human moves with both clocks over 60 s, 433,429 of them contested, 25,728 blunders. Lichess game data is CC0.

| | Humans, low | Humans, mid | Humans, high | Humans, all | Kaggle (43 models) |
|---|---|---|---|---|---|
| Time matched AUC (move number x difficulty thirds) | 0.588 [0.580, 0.595] | 0.603 [0.597, 0.611] | 0.620 [0.613, 0.627] | 0.610 [0.606, 0.615] | 0.666 [0.662, 0.670] |
| Held-out gain of time over position + difficulty | +0.007 | +0.007 | +0.010 | +0.008 [+0.008, +0.009] | +0.019 to +0.069 per model |

Read the full write-up in the firstmate report (`data/og-lichess-human-baseline/report.md`); every table is in [`tables.md`](tables.md) and the CSVs, and the side-by-side with Kaggle and OG is in [`comparison.md`](comparison.md).

## Files

- `code/`: `extract.py` (PGN stream to one row per move, with time spent), `grade.py`, `plan.py`, `build_table.py` (as in the Kaggle replication), `analysis.py` (matched AUC, held-out gain, odds ratios, sensitivity subsets), `deepcheck.py`, `pack.py`, `compare.py`, `pilot_stats.py`, `rates.json` (per-cell sampling rates), `vm_*.sh` (the VM job).
- `raw/lichess_moves.csv.gz`, `raw/lichess_positions.csv.gz`: every graded move and position (no usernames; players and games are integers made in this run; Lichess game ids are not kept).
- `lichess_*.csv`, `tables.md`, `comparison.md`: results. `label_check_depth20.md`: depth 14 against depth 20 on 8,000 contested moves (98.3% agreement, kappa 0.85).
- `sizing_pilot.txt`, `extract_log.txt`, `run_log.txt`, `after_log.txt`, `analysis_log.txt`: how the sample was sized and what ran.

## Source, licence and changes

Derived from the [Lichess open database](https://database.lichess.org) (CC0). Changes: games filtered and sampled as described in `code/extract.py`, replayed with python-chess, every kept move graded with Stockfish 15.1 at depth 14, nine difficulty measures computed for contested positions. Usernames, game ids and clock text were not kept. Not endorsed by Lichess. The moves were played by humans.

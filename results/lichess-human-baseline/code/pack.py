"""Write the compact, committed copies of the graded data.

usage: pack.py graded_moves.jsonl.gz eval14.jsonl difficulty_table.csv outdir
writes outdir/lichess_positions.csv.gz  one row per unique position: pos_id, FEN, depth-14 eval and best move, nodes searched,
                                        and the OG difficulty measures where computed (contested positions a kept move was played from)
       outdir/lichess_moves.csv.gz      one row per graded human move: ids, band/speed cell, rating, grade, time spent and clocks;
                                        fen_before / fen_after -> pos_before / pos_after
No usernames and no Lichess game ids: players and games are integers handed out in this run only.
"""
import sys, gzip, json, csv
import pandas as pd

MOVES, E14, TABLE, OUT = sys.argv[1:5]
ev = {}
for l in open(E14):
    try: r = json.loads(l)
    except Exception: continue
    if 'd14_cp' in r: ev[r['fen']] = (r['d14_cp'], r['d14_best'], r.get('d14_nodes'))
diff = pd.read_csv(TABLE).drop_duplicates('fen').set_index('fen')
fens = sorted(ev); pid = {f: i for i, f in enumerate(fens)}
dcols = [c for c in diff.columns if c not in ('d14_cp',)]
with gzip.open(f'{OUT}/lichess_positions.csv.gz', 'wt', compresslevel=9, newline='') as f:
    w = csv.writer(f); w.writerow(['pos_id', 'fen', 'd14_cp', 'd14_best', 'd14_nodes'] + dcols)
    for fen in fens:
        cp, best, nodes = ev[fen]
        extra = [diff.at[fen, c] for c in dcols] if fen in diff.index else [''] * len(dcols)
        extra = [round(x, 4) if isinstance(x, float) else x for x in extra]
        w.writerow([pid[fen], fen, cp, best, nodes] + extra)
cols = ['game', 'cell', 'band', 'speed', 'tc', 'inc', 'base', 'analysed', 'ply', 'move_number', 'color', 'player', 'elo', 'opp_elo', 'san', 'uci',
        'pos_before', 'pos_after', 'terminal_after', 'eval_before_cp', 'eval_after_cp', 'win_chance_drop', 'class', 'best_uci',
        'legal_move_count', 'in_check', 'time_s', 'clk_s', 'opp_clk_s']
n = 0
with gzip.open(MOVES, 'rt') as fi, gzip.open(f'{OUT}/lichess_moves.csv.gz', 'wt', compresslevel=9, newline='') as fo:
    w = csv.writer(fo); w.writerow(cols)
    for l in fi:
        m = json.loads(l); m['pos_before'] = pid.get(m['fen_before'], ''); m['pos_after'] = pid.get(m['fen_after'], '')
        m['win_chance_drop'] = round(m['win_chance_drop'], 4)
        w.writerow([m.get(c, '') if m.get(c) is not None else '' for c in cols]); n += 1
print(len(fens), 'positions,', n, 'moves')

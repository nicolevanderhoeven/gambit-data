"""Label check: re-grade a random sample of contested moves at a deeper fixed depth and compare with the depth-14 labels.

usage: deepcheck.py graded_moves.jsonl.gz moves_deep.txt deep.jsonl out.md
"""
import sys, gzip, json, math
import numpy as np
sys.path.insert(0, __file__.rsplit('/', 1)[0]); from plan import wc, classify, MATE

G, M, D, OUT = sys.argv[1:5]
pick = {tuple(l.rstrip('\n').split('\t')) for l in open(M) if l.strip()}
deep = {}
for l in open(D):
    try: r = json.loads(l)
    except Exception: continue
    if 'deep_cp' in r: deep[r['fen']] = r
rows = []; depth = None
for l in gzip.open(G, 'rt'):
    m = json.loads(l)
    if (str(m['episode_id']), str(m['ply'])) not in pick: continue
    b = deep.get(m['fen_before'])
    if b is None: continue
    t = m['terminal_after']
    if t == 'checkmate': ea = MATE
    elif t is not None: ea = 0
    else:
        a = deep.get(m['fen_after'])
        if a is None: continue
        ea = -a['deep_cp']
    depth = b['deep_depth']
    drop = wc(b['deep_cp']) - wc(ea)
    rows.append((m['class'] == 'blunder', drop >= 0.3, m['win_chance_drop'], drop, abs(b['deep_cp']) <= 400, b['deep_nodes']))
a = np.array(rows, dtype=object)
y14 = a[:, 0].astype(bool); yd = a[:, 1].astype(bool); n = len(a)
agree = (y14 == yd).mean(); po = agree; pe = y14.mean() * yd.mean() + (1 - y14.mean()) * (1 - yd.mean()); kappa = (po - pe) / (1 - pe)
both = (y14 & yd).sum()
corr = np.corrcoef(a[:, 2].astype(float), a[:, 3].astype(float))[0, 1]
txt = [f'# Label check: depth 14 against depth {depth}\n',
       f'Random sample of {n} contested LLM moves with telemetry (seed 3), re-graded at depth {depth} (Stockfish 15.1, Threads 1, Hash 64, fresh hash per search).\n',
       '| | value |', '|---|---|',
       f'| moves | {n} |', f'| blunder rate, depth 14 | {y14.mean()*100:.2f}% |', f'| blunder rate, depth {depth} | {yd.mean()*100:.2f}% |',
       f'| blunder label agreement | {agree*100:.2f}% |', f"| Cohen's kappa (blunder) | {kappa:.3f} |",
       f'| depth-14 blunders also blunders at depth {depth} | {both / max(1, y14.sum())*100:.1f}% |',
       f'| depth-{depth} blunders also blunders at depth 14 | {both / max(1, yd.sum())*100:.1f}% |',
       f'| correlation of win-chance drop | {corr:.3f} |',
       f'| median nodes per depth-{depth} search (before-move position) | {int(np.median(a[:, 5].astype(float)))} |',
       f'| still contested at depth {depth} | {a[:, 4].astype(bool).mean()*100:.1f}% |']
open(OUT, 'w').write('\n'.join(txt) + '\n'); print('\n'.join(txt))

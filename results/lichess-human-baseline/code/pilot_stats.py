"""Sizing pilot: from a small extract (all eligible games, rate 1) and a depth-14 grading of a random sample of its moves,
print per cell: eligible games per MB of dump, kept moves per game, share contested, blunder rate among contested moves.

usage: pilot_stats.py moves.jsonl.gz eval14.jsonl sample_fens_out.txt   (first call, no eval14 yet: writes the sample FENs)
"""
import sys, gzip, json, random, collections, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan import wc, classify, MATE, load_eval
M, E, FOUT = sys.argv[1:4]
rows = [json.loads(l) for l in gzip.open(M, 'rt')]
random.Random(5).shuffle(rows)
by = collections.defaultdict(list)
for r in rows: by[r['cell']].append(r)
samp = {c: v[:2500] for c, v in by.items()}
if not os.path.exists(E) or os.path.getsize(E) == 0:
    fens = set()
    for v in samp.values():
        for r in v:
            fens.add(r['fen_before'])
            if r['terminal_after'] is None: fens.add(r['fen_after'])
    open(FOUT, 'w').write('\n'.join(sorted(fens)) + '\n'); print(len(fens), 'positions to grade'); sys.exit()
ev = load_eval(E)
print('cell        kept_moves  graded  contested%  blunder%(of contested)  median_time_s  t<=0%')
for c, v in sorted(samp.items()):
    n = con = bl = 0; ts = []
    for r in v:
        eb = ev.get(r['fen_before']); t = r['terminal_after']
        ea = MATE if t == 'checkmate' else 0 if t else (None if r['fen_after'] not in ev else -ev[r['fen_after']]['d14_cp'])
        if eb is None or ea is None: continue
        n += 1
        if abs(eb['d14_cp']) > 400: continue
        con += 1; bl += (wc(eb['d14_cp']) - wc(ea)) >= 0.3; ts.append(r['time_s'])
    ts.sort()
    print(f'{c:12s} {len(by[c]):8d} {n:8d}  {con/max(n,1)*100:6.1f}   {bl/max(con,1)*100:6.2f}   {ts[len(ts)//2] if ts else 0:5.0f}   {sum(t <= 0 for t in ts)/max(len(ts),1)*100:5.1f}')

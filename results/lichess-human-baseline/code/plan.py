"""Order the Stockfish work, and label moves once the depth-14 pass is in.

usage: plan.py order-a  moves.jsonl.gz fens_all.txt fens_a.txt
       plan.py order-b  moves.jsonl.gz eval14.jsonl fens_b.txt       (contested positions a kept human move was played from)
       plan.py label    moves.jsonl.gz eval14.jsonl graded_moves.jsonl.gz
       plan.py order-deep graded_moves.jsonl.gz N fens_deep.txt moves_deep.txt
                                                                     a random sample of N contested moves: their before and
                                                                     after positions, for the depth-20 label check

Positions are handed out in a fixed random order, so a run cut short still holds an unbiased sample of every cell.

Labels follow the OG grader (internal/game/grade.go) exactly as in results/kaggle-replication: eval before and after the move
at depth 14 from the mover's point of view, win-chance drop on the Lichess [-1, 1] scale, blunder >= 0.3, mistake >= 0.2,
inaccuracy >= 0.1, otherwise best (played the depth-14 best move) or good. A checkmating move scores mate, a move into
stalemate, insufficient material, fivefold or 75-move scores 0.
"""
import sys, gzip, json, math, random

MATE = 10000

def wc(cp):
    c = max(-1000, min(1000, cp)); return 2 / (1 + math.exp(-0.00368208 * c)) - 1

def classify(drop, best):
    return 'blunder' if drop >= 0.3 else 'mistake' if drop >= 0.2 else 'inaccuracy' if drop >= 0.1 else 'best' if best else 'good'

def moves(p):
    with gzip.open(p, 'rt') as f:
        for l in f: yield json.loads(l)

def load_eval(p):
    E = {}
    for l in open(p):
        try: r = json.loads(l)
        except Exception: continue
        if 'd14_cp' in r: E[r['fen']] = r
    return E

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'order-a':
        allf = sorted({l.strip() for l in open(sys.argv[3]) if l.strip()}); random.Random(1).shuffle(allf)
        open(sys.argv[4], 'w').write('\n'.join(allf) + '\n'); print(len(allf), 'positions')
    elif cmd == 'order-b':
        E = load_eval(sys.argv[3]); allf = set()
        for m in moves(sys.argv[2]):
            e = E.get(m['fen_before'])
            if e is None or abs(e['d14_cp']) > 400: continue
            allf.add(m['fen_before'])
        out = sorted(allf); random.Random(2).shuffle(out)
        open(sys.argv[4], 'w').write('\n'.join(out) + '\n'); print(len(out), 'contested positions')
    elif cmd == 'order-deep':
        pool = [(m['game'], m['ply'], m['fen_before'], m['fen_after'] if m['terminal_after'] is None else None)
                for m in moves(sys.argv[2]) if abs(m['eval_before_cp']) <= 400]
        r = random.Random(3); r.shuffle(pool); pick = pool[:int(sys.argv[3])]; fens = []
        for _, _, a, b in pick: fens += [a] + ([b] if b else [])
        fens = list(dict.fromkeys(fens))
        open(sys.argv[4], 'w').write('\n'.join(fens) + '\n')
        open(sys.argv[5], 'w').write('\n'.join(f'{e}\t{p}' for e, p, _, _ in pick) + '\n')
        print(len(pick), 'moves,', len(fens), 'positions')
    elif cmd == 'label':
        E = load_eval(sys.argv[3]); n = miss = 0
        with gzip.open(sys.argv[4], 'wt') as fo:
            for m in moves(sys.argv[2]):
                eb = E.get(m['fen_before'])
                t = m['terminal_after']
                if t == 'checkmate': ea = MATE
                elif t is not None: ea = 0
                else:
                    x = E.get(m['fen_after']); ea = None if x is None else -x['d14_cp']
                if eb is None or ea is None: miss += 1; continue
                b = eb['d14_cp']; drop = wc(b) - wc(ea)
                m.update(eval_before_cp=b, eval_after_cp=ea, cp_loss=b - ea, win_chance_drop=drop, best_uci=eb['d14_best'],
                         **{'class': classify(drop, m['uci'] == eb['d14_best'])})
                fo.write(json.dumps(m) + '\n'); n += 1
        print(n, 'moves labelled,', miss, 'without both evals')

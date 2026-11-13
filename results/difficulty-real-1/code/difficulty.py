"""Per-position difficulty with local Stockfish. Usage: difficulty.py fens.txt out.jsonl [workers] [limit]"""
import sys, json, math, time, multiprocessing as mp
import chess, chess.engine
K = 10          # MultiPV lines at the deep depth
D_DEEP, D_SHALLOW, D_VSHALLOW, D_MPV = 14, 8, 4, 12
MATE = 10000

def wc(cp):  # same logistic as internal/game/grade.go
    c = max(-1000, min(1000, cp)); return 2/(1+math.exp(-0.00368208*c)) - 1

def cp_of(info):
    return info['score'].pov(info['score'].turn).score(mate_score=MATE)

def work(args):
    wid, fens, outp = args
    import os
    done = set()
    if os.path.exists(outp):
        for l in open(outp):
            try: done.add(json.loads(l)['fen'])
            except Exception: pass
    eng = chess.engine.SimpleEngine.popen_uci('/usr/games/stockfish')
    eng.configure({'Threads': 1, 'Hash': 64})
    L = chess.engine.Limit
    with open(outp, 'a') as fo:
        for fen in fens:
            if fen in done: continue
            b = chess.Board(fen)
            nlegal = b.legal_moves.count()
            row = {'fen': fen, 'legal': nlegal}
            if nlegal == 0:
                fo.write(json.dumps(row) + '\n'); continue
            for tag, d in (('d4', D_VSHALLOW), ('d8', D_SHALLOW), ('d14', D_DEEP)):
                i = eng.analyse(b, L(depth=d), game=object())
                row[tag + '_cp'] = cp_of(i); row[tag + '_best'] = i['pv'][0].uci()
            k = min(K, nlegal)
            infos = eng.analyse(b, L(depth=D_MPV), multipv=k, game=object())
            row['mpv_cp'] = [cp_of(x) for x in infos]
            row['mpv_moves'] = [x['pv'][0].uci() for x in infos]
            row['mpv_k'] = k
            # every legal move, scored by a depth-8 search of the child position (mover's view)
            g = object(); kids = {}
            for m in list(b.legal_moves):
                b.push(m)
                if b.is_checkmate(): kids[m.uci()] = MATE
                elif b.is_stalemate() or b.is_insufficient_material(): kids[m.uci()] = 0
                else:
                    ii = eng.analyse(b, L(depth=D_SHALLOW), game=g)
                    kids[m.uci()] = -cp_of(ii)
                b.pop()
            row['kids_d8'] = kids
            fo.write(json.dumps(row) + '\n'); fo.flush()
    eng.quit()
    return outp

if __name__ == '__main__':
    fens = [l.strip() for l in open(sys.argv[1]) if l.strip()]
    out = sys.argv[2]; nw = int(sys.argv[3]); lim = int(sys.argv[4]) if len(sys.argv) > 4 else None
    if lim: fens = fens[::max(1, len(fens)//lim)][:lim]
    t = time.time()
    chunks = [fens[i::nw] for i in range(nw)]
    with mp.Pool(nw) as p:
        parts = p.map(work, [(i, c, f'{out}.part{i}') for i, c in enumerate(chunks)])
    with open(out, 'w') as fo:
        for pth in parts:
            fo.write(open(pth).read())
    print('done', len(fens), 'positions', f'{time.time()-t:.1f}s')

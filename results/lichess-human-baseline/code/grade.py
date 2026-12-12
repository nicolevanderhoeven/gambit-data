"""Stockfish passes over the Lichess positions, resumable (re-running skips FENs already in the output).

usage: grade.py eval14 fens.txt out.jsonl [workers]        depth-14 eval of every position (the OG grader's depth)
       grade.py deep fens.txt out.jsonl [workers]            depth-DEEP_DEPTH (default 20) eval, for the label check
       grade.py difficulty fens.txt out.jsonl eval14.jsonl [workers]
                                                           the OG difficulty measures (same as og-difficulty difficulty.py:
                                                           depth 4 and 8 evals, depth-12 MultiPV 10, every legal move's child at
                                                           depth 8), with d14 taken from the eval14 pass

Engine settings as in OG: Threads 1, Hash 64, a fresh hash (ucinewgame) for every search except the child sweep, which
shares one hash per position, exactly as og-difficulty/code/difficulty.py. Results stream to out.jsonl as they finish, so
a preempted run resumes where it stopped. Input order is kept as the priority order (chunks are handed out in order).
"""
import sys, os, json, time, multiprocessing as mp
import chess, chess.engine

SF = os.environ.get('SF', '/usr/games/stockfish')
K = 10
D_DEEP, D_SHALLOW, D_VSHALLOW, D_MPV = 14, 8, 4, 12
MATE = 10000
CHUNK = 20

def cp_of(info):
    return info['score'].pov(info['score'].turn).score(mate_score=MATE)

_eng = None
def engine():
    global _eng
    if _eng is None:
        _eng = chess.engine.SimpleEngine.popen_uci(SF, timeout=300)
        _eng.configure({'Threads': 1, 'Hash': 64})
    return _eng

def eval14(fens):
    eng = engine(); L = chess.engine.Limit; out = []
    for fen in fens:
        b = chess.Board(fen)
        if b.is_game_over(claim_draw=False) and not any(b.legal_moves):
            out.append({'fen': fen, 'legal': 0}); continue
        i = eng.analyse(b, L(depth=D_DEEP), game=object())
        out.append({'fen': fen, 'legal': b.legal_moves.count(), 'd14_cp': cp_of(i), 'd14_best': i['pv'][0].uci(),
                    'd14_nodes': i.get('nodes'), 'd14_depth': i.get('depth'), 'd14_mate': i['score'].pov(b.turn).mate()})
    return out

DEEP = int(os.environ.get('DEEP_DEPTH', '20'))
def deep(fens):
    eng = engine(); L = chess.engine.Limit; out = []
    for fen in fens:
        b = chess.Board(fen)
        if not any(b.legal_moves): out.append({'fen': fen, 'legal': 0}); continue
        i = eng.analyse(b, L(depth=DEEP), game=object())
        out.append({'fen': fen, 'deep_depth': DEEP, 'deep_cp': cp_of(i), 'deep_best': i['pv'][0].uci(), 'deep_nodes': i.get('nodes')})
    return out

D14 = {}
def init_diff(path):
    global D14
    for l in open(path):
        try:
            r = json.loads(l)
            if 'd14_cp' in r: D14[r['fen']] = (r['d14_cp'], r['d14_best'])
        except Exception: pass

def difficulty(fens):
    eng = engine(); L = chess.engine.Limit; out = []
    for fen in fens:
        b = chess.Board(fen); nlegal = b.legal_moves.count(); row = {'fen': fen, 'legal': nlegal}
        if nlegal == 0 or fen not in D14:
            out.append(row); continue
        for tag, d in (('d4', D_VSHALLOW), ('d8', D_SHALLOW)):
            i = eng.analyse(b, L(depth=d), game=object())
            row[tag + '_cp'] = cp_of(i); row[tag + '_best'] = i['pv'][0].uci()
        row['d14_cp'], row['d14_best'] = D14[fen]
        k = min(K, nlegal)
        infos = eng.analyse(b, L(depth=D_MPV), multipv=k, game=object())
        row['mpv_cp'] = [cp_of(x) for x in infos]; row['mpv_moves'] = [x['pv'][0].uci() for x in infos]; row['mpv_k'] = k
        g = object(); kids = {}
        for m in list(b.legal_moves):
            b.push(m)
            if b.is_checkmate(): kids[m.uci()] = MATE
            elif b.is_stalemate() or b.is_insufficient_material(): kids[m.uci()] = 0
            else: kids[m.uci()] = -cp_of(eng.analyse(b, L(depth=D_SHALLOW), game=g))
            b.pop()
        row['kids_d8'] = kids
        out.append(row)
    return out

def done_set(path):
    s = set()
    if os.path.exists(path):
        for l in open(path):
            try: s.add(json.loads(l)['fen'])
            except Exception: pass   # a torn last line after a preemption
    return s

def main():
    mode, fin, outp = sys.argv[1], sys.argv[2], sys.argv[3]
    if mode in ('eval14', 'deep'): fn, init, initargs, nw = (eval14 if mode == 'eval14' else deep), None, (), int(sys.argv[4]) if len(sys.argv) > 4 else mp.cpu_count()
    else: fn, init, initargs, nw = difficulty, init_diff, (sys.argv[4],), int(sys.argv[5]) if len(sys.argv) > 5 else mp.cpu_count()
    fens = [l.strip() for l in open(fin) if l.strip()]
    done = done_set(outp); todo = [f for f in fens if f not in done]
    print(f'{mode}: {len(fens)} positions, {len(done)} already done, {len(todo)} to do, {nw} workers', flush=True)
    chunks = [todo[i:i + CHUNK] for i in range(0, len(todo), CHUNK)]
    t0 = time.time(); n = 0
    # repair a torn last line before appending
    if os.path.exists(outp) and os.path.getsize(outp) > 0:
        with open(outp, 'rb+') as f:
            f.seek(-1, 2)
            if f.read(1) != b'\n': f.write(b'\n')
    with mp.Pool(nw, initializer=init, initargs=initargs) as pool, open(outp, 'a') as fo:
        for res in pool.imap(fn, chunks):
            for r in res: fo.write(json.dumps(r) + '\n')
            fo.flush(); n += len(res)
            if n % 2000 < CHUNK:
                el = time.time() - t0
                print(f'{mode}: {n}/{len(todo)} in {el:.0f}s, {n/el:.1f}/s, eta {(len(todo)-n)/(n/el)/60:.0f} min', flush=True)
    print(f'{mode}: done {n} in {time.time()-t0:.0f}s', flush=True)

if __name__ == '__main__':
    main()

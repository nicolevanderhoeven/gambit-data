"""Grade every sampled move and compute the nine difficulty measures, with Stockfish 15.1 (run inside the Dockerfile image).

usage: grade.py <positions.jsonl>[,<positions.jsonl>...] <out_dir> <samples> [<samples> ...]   (env WORKERS, default 4)
       positions and samples files may be gzipped; a samples file may also be a CSV (such as the pilot's
       raw/samples_graded.csv.gz), of which only position_id and uci are read.

The within-position pilot's grade.py; the only change is that it reads several (and gzipped or CSV) input files.

Writes <out_dir>/moves_graded.jsonl (one row per position x distinct move) and <out_dir>/difficulty.jsonl (one row per
position). Resumable: rows already written are skipped.

Engine settings are those of results/lichess-human-baseline/code/grade.py and results/kaggle-replication (the OG grader's
depth and label): Threads 1, Hash 64, a fresh hash (ucinewgame) for every search except the depth-8 child sweep of the
difficulty pass, which shares one hash per position.
- eval before: depth 14 on the position, from the mover's side. eval after: minus the depth-14 eval of the position after
  the move; checkmate = +10000, stalemate, insufficient material, fivefold repetition or the 75-move rule = 0 (as the OG
  grader, internal/game/grade.go, with the source game's history so repetitions are seen).
- win-chance drop: max(0, wc(before) - wc(after)), wc(cp) = 2/(1+exp(-0.00368208*clamp(cp, +-1000)))-1; classes as OG:
  blunder >= 0.3, mistake >= 0.2, inaccuracy >= 0.1, else best (the engine's move) or good.
- difficulty: depth 4 and 8 evals, depth-12 MultiPV 10, every legal move's child at depth 8 (og-difficulty difficulty.py),
  with d14 from the eval-before search. The nine measures are built in analysis.py exactly as build_table.py does.
"""
import sys, os, json, math, time, gzip, csv, multiprocessing as mp
import chess, chess.engine

SF = os.environ.get('SF', '/usr/games/stockfish')
MATE = 10000
K, D_DEEP, D_SHALLOW, D_VSHALLOW, D_MPV = 10, 14, 8, 4, 12


def wc(cp):
    c = max(-1000, min(1000, cp)); return 2 / (1 + math.exp(-0.00368208 * c)) - 1


def cp_of(info):
    return info['score'].pov(info['score'].turn).score(mate_score=MATE)


_eng = None
def engine():
    global _eng
    if _eng is None:
        _eng = chess.engine.SimpleEngine.popen_uci(SF, timeout=300)
        _eng.configure({'Threads': 1, 'Hash': 64})
    return _eng


def board_of(pos):
    b = chess.Board()
    for u in pos['history_uci']:
        b.push(chess.Move.from_uci(u))
    return b


def grade_position(job):
    """job = (position, [uci, ...]): eval before, every move's eval after, and the difficulty pass."""
    pos, ucis, need_diff = job
    eng = engine(); L = chess.engine.Limit
    b = board_of(pos)
    i = eng.analyse(b, L(depth=D_DEEP), game=object())
    before, best = cp_of(i), i['pv'][0].uci()
    moves = []
    for u in ucis:
        m = chess.Move.from_uci(u); b.push(m)
        if b.is_checkmate():
            after = MATE
        elif b.is_stalemate() or b.is_insufficient_material() or b.is_fivefold_repetition() or b.is_seventyfive_moves():
            after = 0
        else:
            after = -cp_of(eng.analyse(b, L(depth=D_DEEP), game=object()))
        b.pop()
        drop = max(0.0, wc(before) - wc(after))
        cls = ('blunder' if drop >= 0.3 else 'mistake' if drop >= 0.2 else 'inaccuracy' if drop >= 0.1
               else 'best' if u == best else 'good')
        moves.append({'position_id': pos['position_id'], 'uci': u, 'eval_before_cp': before, 'eval_after_cp': after,
                      'cp_loss': max(0, before - after), 'win_chance_drop': round(drop, 6), 'class': cls, 'best_uci': best})
    diff = None
    if need_diff:
        row = {'position_id': pos['position_id'], 'fen': pos['fen'], 'legal': b.legal_moves.count(), 'd14_cp': before, 'd14_best': best}
        for tag, d in (('d4', D_VSHALLOW), ('d8', D_SHALLOW)):
            x = eng.analyse(b, L(depth=d), game=object()); row[tag + '_cp'] = cp_of(x); row[tag + '_best'] = x['pv'][0].uci()
        k = min(K, row['legal'])
        infos = eng.analyse(b, L(depth=D_MPV), multipv=k, game=object())
        row['mpv_cp'] = [cp_of(x) for x in infos]; row['mpv_k'] = k
        g = object(); kids = {}
        for m in list(b.legal_moves):
            b.push(m)
            if b.is_checkmate(): kids[m.uci()] = MATE
            elif b.is_stalemate() or b.is_insufficient_material(): kids[m.uci()] = 0
            else: kids[m.uci()] = -cp_of(eng.analyse(b, L(depth=D_SHALLOW), game=g))
            b.pop()
        row['kids_d8'] = kids
        diff = row
    return moves, diff


def opener(f):
    return gzip.open(f, 'rt') if f.endswith('.gz') else open(f)


def sample_rows(f):
    with opener(f) as fh:
        if '.csv' in f:
            yield from csv.DictReader(fh)
        else:
            yield from (json.loads(l) for l in fh if l.strip())


def main():
    posf, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    pos = {p['position_id']: p for f in posf.split(',') for p in map(json.loads, opener(f))}
    want = {}
    for f in sys.argv[3:]:
        for r in sample_rows(f):
            want.setdefault(r['position_id'], set()).add(r['uci'])
    mg, dg = os.path.join(out, 'moves_graded.jsonl'), os.path.join(out, 'difficulty.jsonl')
    have_m, have_d = set(), set()
    if os.path.exists(mg):
        have_m = {(r['position_id'], r['uci']) for r in map(json.loads, open(mg))}
    if os.path.exists(dg):
        have_d = {r['position_id'] for r in map(json.loads, open(dg))}
    jobs = []
    for pid in sorted(want):
        todo = sorted(u for u in want[pid] if (pid, u) not in have_m)
        if todo or pid not in have_d:
            jobs.append((pos[pid], todo, pid not in have_d))
    nw = int(os.environ.get('WORKERS', '4'))
    print(f'{len(jobs)} positions to grade ({sum(len(j[1]) for j in jobs)} moves), {nw} workers', flush=True)
    t0 = time.time(); n = 0
    with mp.Pool(nw) as pool, open(mg, 'a') as fm, open(dg, 'a') as fd:
        for moves, diff in pool.imap_unordered(grade_position, jobs):
            for r in moves: fm.write(json.dumps(r) + '\n')
            if diff: fd.write(json.dumps(diff) + '\n')
            fm.flush(); fd.flush(); n += 1
            if n % 50 == 0:
                print(f'{n}/{len(jobs)} in {time.time() - t0:.0f}s', flush=True)
    print(f'done {n} positions in {time.time() - t0:.0f}s', flush=True)


if __name__ == '__main__':
    main()

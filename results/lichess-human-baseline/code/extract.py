"""Turn a stream of Lichess rated games (PGN with %clk) into one row per human move with the time the player spent on it.

usage: zstd -dc lichess_db_standard_rated_YYYY-MM.pgn.zst | extract.py <out_dir> [rates.json] [--stats-only]
writes <out_dir>/moves.jsonl.gz, games.jsonl.gz, fens_all.txt (every position to grade at depth 14), extract_log.json

Selection (Russek et al. filters, plus what the brief asks for):
- event is exactly "Rated Blitz game" or "Rated Rapid game" (so no arena/swiss tournaments: no berserk, no tournament
  pairing pressure); no BOT title on either side; termination is not Abandoned or Rules infraction; every move has a %clk;
- both players inside one rating band (BANDS) and within MAX_DIFF of each other;
- a move is kept only when it is the mover's 2nd move or later (the clock does not run before each side's first move),
  and both clocks are above MIN_CLOCK seconds when the move is made (Russek et al.: both clocks over 60 s).
- games are sampled per cell (band x speed) at the rates in rates.json (default 1.0), by a hash of the game id, so the
  sample is reproducible from the same dump prefix.

Time per move = (own clock after the previous own move + increment) - own clock after this move. %clk has a resolution of
one second in the dump, so time is an integer number of seconds. Premoves and lag compensation show up as 0 or negative.

Privacy: no player names are written. Player ids are integers handed out in order of appearance in this run only
(the name -> id map is not saved); game ids are not written either.
"""
import sys, os, re, json, gzip, hashlib, collections
import chess

BANDS = {'low': (1000, 1399), 'mid': (1600, 1899), 'high': (2000, 9999)}
MAX_DIFF = 200
MIN_CLOCK = 60
SPEEDS = {'Rated Blitz game': 'blitz', 'Rated Rapid game': 'rapid'}
CLK = re.compile(r'\[%clk (\d+):(\d+):(\d+)(?:\.(\d+))?\]')

def band_of(w, b):
    lo, hi = min(w, b), max(w, b)
    if hi - lo > MAX_DIFF: return None
    for name, (a, z) in BANDS.items():
        if lo >= a and hi <= z: return name
    return None

def u01(game_id):
    return int(hashlib.sha1(game_id.encode()).hexdigest()[:8], 16) / 2**32

def games(stream):
    """yield (headers dict, movetext) for every game in the PGN stream"""
    h = {}
    for line in stream:
        if line.startswith('['):
            if line.startswith('[Event ') and h:   # a game without movetext: start over
                h = {}
            k, _, v = line[1:].partition(' ')
            h[k] = v.rstrip()[1:-2] if v.rstrip().endswith('"]') else v
        elif line.startswith('1.') or (h and line.strip() and not line.startswith('[')):
            if not line.endswith('\n'): return          # the stream was cut inside this game
            yield h, line
            h = {}

def parse_moves(text):
    """[(san, clock_seconds)] from the movetext; None if any move lacks a clock"""
    out = []
    for chunk in text.split('}')[:-1]:
        head, _, com = chunk.partition('{')
        toks = head.split()
        if not toks: return None
        san = toks[-1].rstrip('?!')                # computer-analysed games carry ?! annotations on the move
        m = CLK.search(com)
        if not m: return None
        out.append((san, int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))))
    return out

def process_chunk(args):
    """parse one block of whole games; returns (rows, game records, counter). Players come back as names; main() turns them into ids."""
    text, rates = args
    log = collections.Counter(); rows_out = []; games_out = []; gl = 0
    for h, mtext in games(text.splitlines(keepends=True)):
        log['games_seen'] += 1
        ev = h.get('Event')
        if ev not in SPEEDS: log['skip_event'] += 1; continue
        if h.get('WhiteTitle') == 'BOT' or h.get('BlackTitle') == 'BOT': log['skip_bot'] += 1; continue
        if h.get('Termination') in ('Abandoned', 'Rules infraction'): log['skip_termination'] += 1; continue
        try: we, be = int(h['WhiteElo']), int(h['BlackElo'])
        except Exception: log['skip_no_rating'] += 1; continue
        band = band_of(we, be)
        if band is None: log['skip_band'] += 1; continue
        speed = SPEEDS[ev]; cell = f'{band}_{speed}'
        log[f'eligible_header_{cell}'] += 1
        gid = h.get('Site', '').rsplit('/', 1)[-1]
        if u01(gid) >= rates.get(cell, 1.0): log['skip_sampled_out'] += 1; continue
        tc = h.get('TimeControl', '')
        try: base, inc = (int(x) for x in tc.split('+'))
        except Exception: log['skip_timecontrol'] += 1; continue
        mv = parse_moves(mtext)
        if not mv or len(mv) < 4: log['skip_no_clock_or_short'] += 1; continue
        analysed = '[%eval' in mtext
        board = chess.Board(); rows = []; ok = True
        names = (h.get('White', ''), h.get('Black', ''))
        for k, (san, clk) in enumerate(mv):
            color = k % 2                      # 0 white, 1 black
            try: m = board.parse_san(san)
            except Exception: ok = False; break
            fen_before = board.fen(); legal = board.legal_moves.count(); in_check = board.is_check()
            prev_own = mv[k - 2][1] if k >= 2 else None
            opp_clk = mv[k - 1][1] if k >= 1 else None
            board.push(m)
            if k >= 2 and prev_own is not None and opp_clk is not None and prev_own > MIN_CLOCK and opp_clk > MIN_CLOCK:
                term = ('checkmate' if board.is_checkmate() else 'stalemate' if board.is_stalemate() else
                        'insufficient' if board.is_insufficient_material() else 'fivefold' if board.is_fivefold_repetition() else
                        'seventyfive' if board.is_seventyfive_moves() else None)
                rows.append({'game': gl, 'cell': cell, 'band': band, 'speed': speed, 'tc': tc, 'ply': k + 1, 'move_number': k // 2 + 1,
                             'color': 'white' if color == 0 else 'black', 'player': names[color], 'elo': (we, be)[color], 'opp_elo': (we, be)[1 - color],
                             'fen_before': fen_before, 'fen_after': board.fen(), 'san': san, 'uci': m.uci(), 'legal_move_count': legal,
                             'in_check': in_check, 'terminal_after': term, 'time_s': prev_own + inc - clk, 'clk_s': prev_own, 'opp_clk_s': opp_clk,
                             'inc': inc, 'base': base, 'analysed': analysed})
        if not ok: log['skip_bad_san'] += 1; continue
        hh = h.get('UTCTime', '00:00:00')[:2]
        games_out.append({'game': gl, 'cell': cell, 'tc': tc, 'plies': len(mv), 'kept_moves': len(rows), 'termination': h.get('Termination'),
                          'result': h.get('Result'), 'analysed': analysed, 'utc_date': h.get('UTCDate'), 'utc_hour': int(hh) if hh.isdigit() else None})
        rows_out += rows
        log['games_eligible'] += 1; log[f'games_{cell}'] += 1; log['moves_kept'] += len(rows); log[f'moves_{cell}'] += len(rows); gl += 1
    return rows_out, games_out, log

def blocks(f, size=48 << 20):
    """split a byte stream into blocks of whole games (cut just before an [Event line)"""
    buf = b''
    while True:
        data = f.read(size)
        if not data: break
        buf += data
        cut = buf.rfind(b'\n[Event ')
        if cut > 0: yield buf[:cut + 1].decode('utf-8', 'replace'); buf = buf[cut + 1:]
    if buf: yield buf.decode('utf-8', 'replace')

def main():
    import multiprocessing as mp
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    rates = json.load(open(sys.argv[2])) if len(sys.argv) > 2 and not sys.argv[2].startswith('--') else {}
    stats_only = '--stats-only' in sys.argv
    nproc = int(os.environ.get('NPROC', os.cpu_count() or 1))
    log = collections.Counter(); pid = {}
    fm = None if stats_only else gzip.open(f'{out}/moves.jsonl.gz', 'wt')
    fg = None if stats_only else gzip.open(f'{out}/games.jsonl.gz', 'wt')
    fens = set(); gidx = 0
    with mp.Pool(nproc) as pool:
        for rows, gs, lg in pool.imap(process_chunk, ((b, rates) for b in blocks(sys.stdin.buffer)), chunksize=1):
            log.update(lg)
            for g in gs:
                g['game'] += gidx
                if fg: fg.write(json.dumps(g) + '\n')
            for r in rows:
                r['game'] += gidx; r['player'] = pid.setdefault(r['player'], len(pid))   # integers, in order of appearance; the map is never saved
                if fm: fm.write(json.dumps(r) + '\n')
                fens.add(r['fen_before'])
                if r['terminal_after'] is None: fens.add(r['fen_after'])
            gidx += len(gs)
            print(json.dumps(dict(log)), file=sys.stderr, flush=True)
    if fm: fm.close(); fg.close()
    if not stats_only:
        with open(f'{out}/fens_all.txt', 'w') as f: f.write('\n'.join(sorted(fens)) + '\n')
    log['unique_positions'] = len(fens); log['players_seen'] = len(pid)
    json.dump(dict(log), open(f'{out}/extract_log.json', 'w'), indent=1)
    print(json.dumps(dict(log), indent=1))

if __name__ == '__main__':
    main()

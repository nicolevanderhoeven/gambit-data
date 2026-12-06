"""Turn Kaggle Game Arena chess episodes (kaggle/chess-text-gameplay) into one row per LLM move.

usage: extract.py <episodes dir or zip> <out_dir>
writes <out_dir>/moves.jsonl.gz, games.jsonl.gz, fens_all.txt (every position to grade at depth 14), extract_log.txt

Per move: the position before and after (python-chess FENs from replaying the game, so identical positions dedupe),
SAN/UCI, and the telemetry Kaggle recorded for the move's model call(s) (call_details): latency (sum of duration_secs
over the calls of this move, retries included), time to first token (first call), prompt / generation / reasoning
tokens (summed), number of calls, transport attempts, finish_reason == 'length'. Prompts, responses and thoughts are
not kept (only the length of the thoughts text). The episode files are untrusted input: parsed as JSON only.
"""
import gzip, json, os, sys, zipfile, collections
import chess

def episodes(src):
    if os.path.isdir(src):
        for root, _, files in os.walk(src):
            for f in sorted(files):
                if f.endswith('.json'):
                    p = os.path.join(root, f)
                    with open(p, 'rb') as fh: yield f, fh.read()
    else:
        with zipfile.ZipFile(src) as z:
            for n in sorted(z.namelist()):
                if n.endswith('.json'): yield n, z.read(n)

def key3(fen):  # placement, side to move, castling: ep squares are written differently by OpenSpiel and python-chess
    return ' '.join(fen.split(' ')[:3])

def find_move(board, fen_next, san):
    if san:
        try:
            m = board.parse_san(san)
            b = board.copy(stack=False); b.push(m)
            if key3(b.fen()) == key3(fen_next): return m
        except ValueError:
            pass
    hits = []
    for m in board.legal_moves:
        board.push(m)
        if key3(board.fen()) == key3(fen_next): hits.append(m)
        board.pop()
    return hits[0] if len(hits) == 1 else None

def telemetry(a):
    cd = [c for c in (a.get('call_details') or []) if isinstance(c, dict)]
    if not cd: return {'has_calls': False}
    g = lambda c, k: c.get(k) if isinstance(c.get(k), (int, float)) else None
    s = lambda k: sum(g(c, k) or 0 for c in cd)
    return {'has_calls': True, 'n_calls': len(cd), 'latency_s': s('duration_secs'), 'ttft_s': g(cd[0], 'first_token_secs'),
            'ttft_last_s': g(cd[-1], 'first_token_secs'), 'prompt_tokens': s('prompt_tokens'), 'gen_tokens': s('generation_tokens'),
            'reasoning_tokens': s('reasoning_tokens'), 'transport_attempts': s('transport_attempts'),
            'finish_length': any(c.get('finish_reason') == 'length' for c in cd), 'call_model': cd[0].get('model')}

def main(src, out):
    os.makedirs(out, exist_ok=True)
    log = collections.Counter(); fens = set()
    fm = gzip.open(f'{out}/moves.jsonl.gz', 'wt'); fg = gzip.open(f'{out}/games.jsonl.gz', 'wt')
    for name, raw in episodes(src):
        log['files'] += 1
        try:
            d = json.loads(raw); info = d['info']; agents = [x['Name'] for x in info['Agents']]; sh = info['stateHistory']
        except Exception:
            log['bad_file'] += 1; continue
        eid = info.get('EpisodeId', name)
        acts = []   # (agent index, action dict, step info) for every applied move, in order
        forfeit = None
        for step in d['steps']:
            for p, st in enumerate(step):
                a = st.get('action')
                if not isinstance(a, dict) or a.get('actionString') is None: continue
                status = str(a.get('status', ''))
                if status == 'OK': acts.append((p, a, st.get('info') or {}))
                else: forfeit = (p, status)
        try:
            board = chess.Board(sh[0])
        except Exception:
            log['bad_start'] += 1; continue
        if board.fen().split(' ')[:4] != chess.STARTING_FEN.split(' ')[:4]: log['nonstandard_start'] += 1
        rows = []; ok = True
        for k, (p, a, si) in enumerate(acts):
            if k + 1 >= len(sh): log['moves_past_history'] += 1; ok = False; break
            m = find_move(board, sh[k + 1], a.get('actionString'))
            if m is None: log['unmatched_move'] += 1; ok = False; break
            mover_white = board.turn == chess.WHITE
            fen_before = board.fen(); san = board.san(m); legal = board.legal_moves.count(); in_check = board.is_check()
            board.push(m)
            term = ('checkmate' if board.is_checkmate() else 'stalemate' if board.is_stalemate() else
                    'insufficient' if board.is_insufficient_material() else 'fivefold' if board.is_fivefold_repetition() else
                    'seventyfive' if board.is_seventyfive_moves() else None)
            r = {'episode_id': eid, 'ply': k + 1, 'move_number': k // 2 + 1, 'agent_idx': p, 'agent': agents[p], 'opponent': agents[1 - p],
                 'color': 'white' if mover_white else 'black', 'fen_before': fen_before, 'fen_after': board.fen(), 'san': san, 'uci': m.uci(),
                 'legal_move_count': legal, 'in_check': in_check, 'terminal_after': term,
                 'time_taken_s': si.get('timeTaken'), 'thoughts_chars': len(a.get('thoughts') or '')}
            r.update(telemetry(a)); rows.append(r)
            fens.add(fen_before)
            if term is None: fens.add(board.fen())
        if not ok: log['games_truncated'] += 1
        # a draw OpenSpiel declared (threefold etc.) after the last move: the grader then scores that move's after-eval as 0
        rw = d.get('rewards') or []
        last_draw = bool(rows) and rows[-1]['terminal_after'] is None and len(rw) == 2 and rw[0] == rw[1] and ok and len(acts) == len(sh) - 1 and forfeit is None
        if last_draw: rows[-1]['terminal_after'] = 'draw_declared'
        for r in rows: fm.write(json.dumps(r) + '\n')
        log['moves'] += len(rows); log['moves_with_calls'] += sum(r['has_calls'] for r in rows)
        fg.write(json.dumps({'episode_id': eid, 'agents': agents, 'rewards': rw, 'n_moves': len(rows), 'n_actions': len(acts),
                             'forfeit': forfeit, 'complete': ok, 'models': sorted({r.get('call_model') for r in rows if r.get('call_model')})}) + '\n')
    fm.close(); fg.close()
    with open(f'{out}/fens_all.txt', 'w') as f: f.write('\n'.join(sorted(fens)) + '\n')
    log['unique_positions'] = len(fens)
    with open(f'{out}/extract_log.txt', 'w') as f: f.write(json.dumps(dict(log), indent=1) + '\n')
    print(json.dumps(dict(log)))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])

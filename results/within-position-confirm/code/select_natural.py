"""Pick the confirmation's natural-mix positions: OG contested positions in the proportions the OG games met them.

usage: select_natural.py <hf_dir> <pilot_positions.jsonl> <out.jsonl> [n_positions] [seed]

The pilot's positions (the hard mix) were drawn per risk quintile of the unique contested positions, enriched for hard
ones. This draw is the other way round: it samples OG agent moves, not unique positions.

- Frame: every OG agent move in the Hugging Face `moves` table that is contested (|eval before| <= 400 cp), has at least
  2 legal moves, and whose position's Stockfish 15.1 depth-14 eval in the `positions` difficulty table is also within
  400 cp (the filter the pilot should have had; see its Deviations). Positions in the pilot's 600 are left out, so the
  two mixes do not share a position.
- Draw: moves uniformly at random without replacement (seed), skipping a move whose position is already drawn, until
  n distinct positions. A position that the OG agents met often is therefore more likely to be drawn, as in the games.
  Each position keeps the move history of the game of the move that drew it.
- Stratum: the pilot's blunder-risk quintile, refitted here with the pilot's exact code and data (the risk of every
  pilot position is checked against the pilot's file), so the two mixes share one difficulty scale.
"""
import sys, json, glob, os
import numpy as np, pandas as pd, chess
from sklearn.linear_model import LogisticRegression

HF, PILOT, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
N = int(sys.argv[4]) if len(sys.argv) > 4 else 600
SEED = int(sys.argv[5]) if len(sys.argv) > 5 else 20261213
DIFF = ['log_n_near_50', 'log_gap', 'wc_swing_8_14', 'wc_swing_4_14', 'best_changed_8_14', 'best_changed_4_14',
        'frac_blunder_moves', 'frac_ok_wc10', 'abs_eval']


# ---- the next four functions are copied unchanged from ../../within-position-pilot/code/select_positions.py ----
def features(p):
    f = pd.DataFrame(index=p.index)
    f['log_n_near_50'] = np.log(p.n_near_50)
    f['log_gap'] = np.log1p(p.gap_top2_cp)
    for c in ['wc_swing_8_14', 'wc_swing_4_14', 'frac_blunder_moves', 'frac_ok_wc10']:
        f[c] = p[c].astype(float)
    for c in ['best_changed_8_14', 'best_changed_4_14']:
        f[c] = p[c].astype(int)
    f['abs_eval'] = p.d14_cp.abs() / 100
    return f[DIFF].values.astype(float)


def movetext(sans):
    """'1. e4 e5 2. Nf3 ...' as the OG prompt renders it (agent/prompt.go movetext)."""
    if not sans:
        return '(none, this is the first move)'
    out = []
    for i, s in enumerate(sans):
        if i % 2 == 0:
            out.append(f'{i // 2 + 1}.')
        out.append(s)
    return ' '.join(out)


def ogfen(b):
    """The FEN as the OG harness (notnil/chess) writes it: the en-passant square after every double pawn push."""
    return b.fen(en_passant='fen')


def rebuild(game_moves):
    """game_moves: agent moves of one game sorted by ply. Returns {ply: [uci history before that ply]}."""
    b = chess.Board(); hist = []; out = {}
    for _, r in game_moves.iterrows():
        if ogfen(b) != r.fen_before:
            hit = None
            for m in b.legal_moves:
                b.push(m)
                if ogfen(b) == r.fen_before:
                    hit = m
                b.pop()
                if hit:
                    break
            if hit is None:
                return out          # history broken (should not happen); later plies are skipped
            b.push(hit); hist.append(hit.uci())
        out[int(r.ply)] = list(hist)
        b.push(chess.Move.from_uci(r.uci)); hist.append(r.uci)
    return out
# ---- end of the copied functions ----


def main():
    m = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(os.path.join(HF, 'moves', '*.parquet')))], ignore_index=True)
    p = pd.read_parquet(os.path.join(HF, 'positions', 'difficulty.parquet')).set_index('fen')
    c = m[m.contested].copy()
    c = c[c.fen_before.isin(p.index)]
    # the pilot's risk index and strata, refitted exactly as select_positions.py fits them
    X = features(p.loc[c.fen_before].reset_index(drop=True)); y = (c['class'] == 'blunder').values.astype(int)
    mu, sd = X.mean(0), X.std(0); sd[sd < 1e-9] = 1
    lr = LogisticRegression(max_iter=2000).fit((X - mu) / sd, y)
    pool = p[p.legal_moves >= 2].copy()
    pool['risk'] = lr.predict_proba((features(pool) - mu) / sd)[:, 1]
    pool['stratum'] = pd.qcut(pool.risk, 5, labels=False)
    pilot = [json.loads(l) for l in open(PILOT)]
    dev = max(abs(pool.loc[r['fen'], 'risk'] - r['risk']) for r in pilot)
    assert dev < 1e-4 and all(int(pool.loc[r['fen'], 'stratum']) + 1 == r['stratum'] for r in pilot), f'risk index differs from the pilot ({dev})'
    pilot_fens = {r['fen'] for r in pilot}
    # the frame: OG agent moves
    f = c[c.fen_before.isin(pool.index[pool.d14_cp.abs() <= 400]) & ~c.fen_before.isin(pilot_fens)]
    rng = np.random.default_rng(SEED)
    order = rng.permutation(len(f))
    seen, picks = set(), []
    for i in order:
        r = f.iloc[i]
        if r.fen_before in seen:
            continue
        seen.add(r.fen_before); picks.append(r)
        if len(picks) == N:
            break
    rows, cache = [], {}
    for j, src in enumerate(picks):
        fen = src.fen_before
        key = (src.run, src.game_id)
        if key not in cache:
            g = m[(m.run == src.run) & (m.game_id == src.game_id)].sort_values('ply')
            cache[key] = rebuild(g)
        hist = cache[key].get(int(src.ply))
        if hist is None:
            raise SystemExit(f'history not rebuilt for {key} ply {src.ply}')
        b = chess.Board(); sans = []
        for u in hist:
            mv = chess.Move.from_uci(u); sans.append(b.san(mv)); b.push(mv)
        assert ogfen(b) == fen, (key, src.ply)
        q = pool.loc[fen]
        rows.append({
            'position_id': f'n{j:04d}', 'fen': fen, 'side': 'White' if b.turn else 'Black',
            'history_uci': hist, 'movetext': movetext(sans), 'move_number': b.fullmove_number,
            'legal_moves': int(q.legal_moves), 'stratum': int(q.stratum) + 1, 'risk': round(float(q.risk), 5),
            'd14_cp_hf': int(q.d14_cp), 'source_run': src.run, 'source_game_id': src.game_id, 'source_ply': int(src.ply),
            'source_class': src['class'], 'og_occurrences': int((c.fen_before == fen).sum()), 'mix': 'natural',
        })
    with open(OUT, 'w') as fo:
        for r in rows:
            fo.write(json.dumps(r) + '\n')
    s = pd.DataFrame(rows)
    print(f'frame {len(f)} OG agent moves on {f.fen_before.nunique()} positions; selected {len(s)}; seed {SEED}')
    print('per stratum:', s.groupby('stratum').size().to_dict())
    print('frame share per stratum:', (pool.loc[f.fen_before, 'stratum'] + 1).value_counts(normalize=True).sort_index().round(3).to_dict())
    print(f'OG blunder rate in the frame: {(f["class"] == "blunder").mean():.3f}; mean risk of the selection {s.risk.mean():.3f}')
    print('move number quartiles:', s.move_number.quantile([.25, .5, .75]).tolist())
    print('source runs:', s.source_run.value_counts().to_dict())


if __name__ == '__main__':
    main()

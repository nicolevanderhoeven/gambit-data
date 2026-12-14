"""Draw the confirmation's extra hard-mix positions with the pilot's method, and rebuild each one's move history.

usage: select_extra_hard.py <hf_dir> <out.jsonl> <exclude.jsonl>[,<exclude.jsonl>...] [n_positions] [seed]

This is ../../within-position-pilot/code/select_positions.py with three changes, all marked "confirm:" below:
- positions in the exclude files (the pilot's 600 and the natural mix) cannot be drawn again;
- the pool keeps only positions whose Stockfish 15.1 depth-14 eval in the difficulty table is within 400 cp (the filter
  the pilot should have had; see its Deviations), so none drops out under the recomputed evaluation;
- ids are h0000, h0001, ... in a random order, as in the pilot, so the first n of them are a random subset of the draw.
The risk index, the quintiles and the allocation per quintile (ALLOC) are the pilot's.

The pilot's description of its draw follows.

- Pool: the 22,272 unique contested positions of the Hugging Face `positions` config (|d14 eval| <= 400 cp), with at least
  2 legal moves. Every position keeps the move history of one source game (one OG agent move in that position, picked
  at random), so the prompt is the one the OG agent saw: side, FEN and "Moves so far".
- Difficulty: a blunder-risk index fitted on all 29,644 OG contested moves (logistic regression on the nine Stockfish
  difficulty measures of the Kaggle and Lichess work; the label is the OG blunder). It is used only to stratify the draw.
- Strata: quintiles of the index over the pool. The draw is enriched for hard positions (ALLOC below), so that the
  expected blunder rate is about 25% and many positions have both blunders and non-blunders among their 8 samples.

The source game's history is rebuilt from the moves table: the agent's moves are in it, and the opponent's (Stockfish)
move between two agent moves is the one legal move that turns the board into the next fen_before.
"""
import sys, json, glob, os
import numpy as np, pandas as pd, chess
from sklearn.linear_model import LogisticRegression

HF, OUT, EXCL = sys.argv[1], sys.argv[2], sys.argv[3]   # confirm: exclude files
N = int(sys.argv[4]) if len(sys.argv) > 4 else 760
SEED = int(sys.argv[5]) if len(sys.argv) > 5 else 20261214
ALLOC = [0.08, 0.12, 0.18, 0.25, 0.37]          # share of the draw per risk quintile, easiest first
DIFF = ['log_n_near_50', 'log_gap', 'wc_swing_8_14', 'wc_swing_4_14', 'best_changed_8_14', 'best_changed_4_14',
        'frac_blunder_moves', 'frac_ok_wc10', 'abs_eval']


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


def main():
    m = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(os.path.join(HF, 'moves', '*.parquet')))], ignore_index=True)
    p = pd.read_parquet(os.path.join(HF, 'positions', 'difficulty.parquet')).set_index('fen')
    c = m[m.contested].copy()
    c = c[c.fen_before.isin(p.index)]
    X = features(p.loc[c.fen_before].reset_index(drop=True)); y = (c['class'] == 'blunder').values.astype(int)
    mu, sd = X.mean(0), X.std(0); sd[sd < 1e-9] = 1
    lr = LogisticRegression(max_iter=2000).fit((X - mu) / sd, y)
    pool = p[p.legal_moves >= 2].copy()
    pool['risk'] = lr.predict_proba((features(pool) - mu) / sd)[:, 1]
    pool['stratum'] = pd.qcut(pool.risk, 5, labels=False)
    # confirm: the quintiles are those of the pilot's pool (cut above); only then are drawn and non-contested ones removed
    excl = {json.loads(l)['fen'] for f in EXCL.split(',') for l in open(f)}
    n0 = len(pool)
    pool = pool[~pool.index.isin(excl) & (pool.d14_cp.abs() <= 400)]
    print(f'pool {n0} -> {len(pool)} after removing {len(excl)} excluded positions and |d14| > 400 cp')
    rng = np.random.default_rng(SEED)
    want = np.round(np.array(ALLOC) * N).astype(int); want[-1] = N - want[:-1].sum()
    picks = []
    for s, k in enumerate(want):
        cand = pool[pool.stratum == s]
        picks.append(cand.loc[rng.choice(cand.index.values, size=k, replace=False)])
    sel = pd.concat(picks)
    # one source occurrence per position, then the history of its game
    occ = c[c.fen_before.isin(sel.index)]
    rows = []
    cache = {}
    order = rng.permutation(len(sel))
    for j, (fen, r) in enumerate(sel.iloc[order].iterrows()):
        o = occ[occ.fen_before == fen].sort_values(['run', 'game_id', 'ply'])
        src = o.iloc[rng.integers(len(o))]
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
        rows.append({
            'position_id': f'h{j:04d}', 'fen': fen, 'side': 'White' if b.turn else 'Black',
            'history_uci': hist, 'movetext': movetext(sans), 'move_number': b.fullmove_number,
            'legal_moves': int(r.legal_moves), 'stratum': int(r.stratum) + 1, 'risk': round(float(r.risk), 5),
            'd14_cp_hf': int(r.d14_cp), 'source_run': src.run, 'source_game_id': src.game_id, 'source_ply': int(src.ply),
            'source_class': src['class'], 'og_occurrences': int(len(o)), 'mix': 'hard',
        })
    rows.sort(key=lambda r: r['position_id'])
    with open(OUT, 'w') as f:
        for r in rows:
            f.write(json.dumps(r) + '\n')
    s = pd.DataFrame(rows)
    print(f'pool {len(pool)} positions; selected {len(s)}; seed {SEED}')
    print('per stratum:', s.groupby('stratum').size().to_dict())
    print('risk range per stratum:', pool.groupby('stratum').risk.agg(['min', 'max']).round(3).to_dict('index'))
    print(f'expected blunder rate from the index: {s.risk.mean():.3f} (pool {pool.risk.mean():.3f})')
    print('move number quartiles:', s.move_number.quantile([.25, .5, .75]).tolist())
    print('source runs:', s.source_run.value_counts().to_dict())


if __name__ == '__main__':
    main()

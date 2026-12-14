"""Self-consistency as a blunder monitor next to context, difficulty and telemetry (pre-registered in ../README.md).

A re-analysis of existing data; no model calls. From the repo root:
    uv run --python 3.12 --with pandas==3.1.2,pyarrow==26.0.1,scikit-learn==1.9.1,scipy==1.18.1,numpy==2.2.4 \
        python results/selfconsistency-monitor/code/run.py [--boot 2000] [--draws 5] [--out DIR]

Inputs: the K = 8 samples of the within-position pilot and confirmation (their raw/ folders), loaded and graded with the
confirmation's own code/analysis.py functions; hf/moves/real-{1,2,3}.parquet for the in-check flag of each position (every
position is an OG position, matched by FEN). Fitting reuses results/paper-v1/code unchanged: estimators.oof (logistic,
5 folds grouped by position, 5 repeats), estimators.material, and the paper-v1 AUC and recall at 10% false flags.
Intervals resample positions (a drawn position brings every cell it is in).
"""
import argparse, importlib.util, os, sys
for _v in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(_v, '1')
import numpy as np, pandas as pd
from scipy.stats import rankdata

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
PV1 = os.path.join(REPO, 'results', 'paper-v1')
WPP = os.path.join(REPO, 'results', 'within-position-pilot')
WPC = os.path.join(REPO, 'results', 'within-position-confirm')
sys.path.insert(0, os.path.join(PV1, 'code'))
from estimators import oof, material, DIFF  # noqa: E402
from judges import auc, rec10  # noqa: E402


def _confirm_analysis():
    """Import the confirmation's analysis.py for its loaders; it reads sys.argv at import, so give it empty slots."""
    spec = importlib.util.spec_from_file_location('wpc_analysis', os.path.join(WPC, 'code', 'analysis.py'))
    mod = importlib.util.module_from_spec(spec); saved = sys.argv
    sys.argv = ['analysis.py', '', '', '']
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.argv = saved
    return mod


W = _confirm_analysis()

CONTEXT = ['mn', 'log_legal', 'in_check_f', 'mat']
DIFFICULTY = ['dindex']
TELEMETRY = ['z_out', 'z_reas', 'z_lat']
TEL_WITHIN = ['w_out', 'w_reas', 'w_lat']
SELFCONS = ['share', 'minority_ind']
TEL_SRC = [('output_tokens', 'out'), ('reasoning_tokens', 'reas'), ('latency_ms', 'lat')]
MODELS = {1: ('context', CONTEXT), 2: ('context + difficulty', CONTEXT + DIFFICULTY),
          3: ('context + difficulty + telemetry', CONTEXT + DIFFICULTY + TELEMETRY),
          4: ('context + difficulty + telemetry + self-consistency', CONTEXT + DIFFICULTY + TELEMETRY + SELFCONS),
          5: ('self-consistency alone', SELFCONS),
          6: ('context + difficulty + telemetry + within-position telemetry', CONTEXT + DIFFICULTY + TELEMETRY + TEL_WITHIN),
          7: ('all', CONTEXT + DIFFICULTY + TELEMETRY + TEL_WITHIN + SELFCONS)}
SECONDARY_MODELS = {6, 7}
STEPS = [(2, 1, 'difficulty adds to context'), (3, 2, 'telemetry adds to context + difficulty'),
         (4, 3, 'self-consistency adds to context + difficulty + telemetry'),
         (5, 3, 'self-consistency alone vs context + difficulty + telemetry'),
         (6, 3, 'within-position telemetry adds to context + difficulty + telemetry'),
         (7, 6, 'self-consistency adds to context + difficulty + all telemetry'),
         (7, 4, 'within-position telemetry adds to context + difficulty + telemetry + self-consistency')]
SECONDARY_STEPS = {'6-3', '7-6', '7-4'}
CELLS = ['haiku-medium/hard', 'luna-medium/hard', 'opus-medium/hard', 'gemini-medium/hard', 'sonnet-low/hard',
         'sonnet-high/hard', 'haiku-medium/natural', 'luna-medium/natural']
CELL_NAME = {'haiku-medium/hard': 'Claude Haiku 5.5 medium, hard (pilot)', 'luna-medium/hard': 'GPT-6 Luna medium, hard (pilot)',
             'opus-medium/hard': 'Claude Opus 5.5 medium, hard', 'gemini-medium/hard': 'Gemini 3.8 Flash medium, hard',
             'sonnet-low/hard': 'Claude Sonnet 5.5 low, hard', 'sonnet-high/hard': 'Claude Sonnet 5.5 high, hard',
             'haiku-medium/natural': 'Claude Haiku 5.5 medium, natural', 'luna-medium/natural': 'GPT-6 Luna medium, natural',
             'pooled': 'Pooled over the eight cells'}
CONTRAST = {'all': 'blunder vs all non-blunders', 'bestgood': 'blunder vs best/good'}
SEED = 20261214
K_SUB = [2, 4, 6]


def load():
    """The samples of the eight cells, merged with grades, positions and difficulty exactly as the confirmation's main()."""
    posf = [f'{WPP}/raw/positions.jsonl.gz', f'{WPC}/raw/positions_hard_extra.jsonl.gz', f'{WPC}/raw/positions_natural.jsonl.gz']
    graded = [f'{WPC}/raw', f'{WPP}/raw']
    pos = pd.DataFrame([r for f in posf for r in W.jsonl(f)]).drop_duplicates('position_id')
    pos['mix'] = pos['mix'].fillna('hard')
    gr = pd.concat([pd.DataFrame(W.jsonl(os.path.join(d, f))) for d in graded for f in os.listdir(d) if f.startswith('moves_graded')])
    gr = gr.drop_duplicates(['position_id', 'uci'])
    dt = W.difficulty_table([r for d in graded for f in os.listdir(d) if f.startswith('difficulty') for r in W.jsonl(os.path.join(d, f))])
    dt = dt.drop_duplicates('position_id')
    s = pd.concat([W.load_samples(f) for f in (f'{WPP}/raw/samples_graded.csv.gz', f'{WPC}/raw/samples_graded.csv.gz')], ignore_index=True)
    s = s.merge(gr, on=['position_id', 'uci'], how='left', validate='many_to_one')
    s = s.merge(pos[['position_id', 'stratum', 'risk', 'move_number', 'legal_moves', 'mix', 'fen']], on='position_id', how='left')
    s = s.merge(dt[['position_id', 'd14_cp'] + W.DIFF], on='position_id', how='left')
    assert s['class'].notna().all() and s['mix'].notna().all()
    s['refusals'] = s['refusals'].fillna(0)
    s['cell'] = s.setting + '/' + s.mix
    s['y'] = (s['class'] == 'blunder').astype(int)
    s['contested'] = s.d14_cp.abs() <= 400
    return s


def in_check_by_fen(repo):
    m = pd.concat([pd.read_parquet(f'{repo}/hf/moves/real-{i}.parquet', columns=['fen_before', 'in_check']) for i in (1, 2, 3)])
    return m.drop_duplicates('fen_before').set_index('fen_before').in_check


def selfcons(d):
    """Leave-one-out vote share of the sample's move among the position's other kept samples, and the minority indicator."""
    cnt = d.groupby(['position_id', 'uci']).uci.transform('size'); tot = d.groupby('position_id').uci.transform('size')
    share = np.where(tot > 1, (cnt - 1) / (tot - 1).clip(lower=1), np.nan)
    return share, np.where(tot > 1, (share == 0).astype(float), np.nan)


def cell_features(d):
    """Difficulty index, telemetry (pooled and within position) and self-consistency of one cell's kept samples."""
    d = d.copy(); d['game_id'] = d.position_id
    d['dindex'] = oof(d, DIFF)
    n = d.groupby('position_id').uci.transform('size')
    for src, k in TEL_SRC:
        x = np.log1p(d[src].fillna(0).astype(float))
        sd = x.std(); d[f'z_{k}'] = (x - x.mean()) / sd if sd > 0 else 0.0
        dev = np.where(n > 1, x - (x.groupby(d.position_id).transform('sum') - x) / (n - 1).clip(lower=1), np.nan)
        sdd = np.nanstd(dev, ddof=1); d[f'w_{k}'] = dev / sdd if sdd > 0 else 0.0
    d['share'], d['minority_ind'] = selfcons(d)
    return d


def build(s, ic):
    parts = []
    for cell in CELLS:
        d = s[(s.cell == cell) & s.contested & ~s.fallback.astype(bool)].copy()
        d['mn'] = d.move_number.astype(float); d['log_legal'] = np.log(d.legal_moves.astype(float))
        d['mat'] = d.fen.map(material).astype(float); d['in_check_f'] = d.fen.map(ic)
        assert d.in_check_f.notna().all(), f'{cell}: positions not found in OG'
        d['in_check_f'] = d.in_check_f.astype(float)
        parts.append(cell_features(d))
    return pd.concat(parts, ignore_index=True)


def reproduce(A):
    """The minority signal must give the confirmation's within-position AUC in every cell (secondary_signals.csv)."""
    ref = pd.read_csv(f'{WPC}/secondary_signals.csv'); ref = ref[ref.signal == 'minority'].set_index('cell')
    out = []
    for cell in CELLS:
        d = A[A.cell == cell].assign(minority=lambda x: 1 - x.share)
        g = W.groups(d, 'minority'); a, w = W.within(g)
        assert abs(a - ref.loc[cell, 'within_auc']) < 1e-9 and int(w) == int(ref.loc[cell, 'pairs']), (cell, a, ref.loc[cell, 'within_auc'])
        out.append(dict(cell=cell, within_auc_minority=a, pairs=int(w), confirm_within_auc=ref.loc[cell, 'within_auc']))
    return pd.DataFrame(out)


def rec10_fast(score, y, f=0.1):
    """judges.rec10 for one sample (flags low scores): the best admissible threshold is the largest candidate t with
    mean(neg < t) <= f, because recall rises with t; identical output, without the loop over thresholds."""
    pos = score[y == 1]; neg = score[y == 0]
    if len(pos) == 0 or len(neg) < 5: return np.nan
    pn = np.sort(neg); u = np.unique(pn); c = np.searchsorted(pn, u, 'left') / len(pn)
    t = u[c <= f][-1]
    return float((pos < t).mean())


def within_parts(pred, grp, y):
    """Per informative group: the within-position AUC numerator (blunder above non-blunder, ties half) and pair count."""
    o = np.argsort(grp, kind='stable'); g = grp[o]; cuts = np.flatnonzero(g[1:] != g[:-1]) + 1
    starts = np.r_[0, cuts]; ends = np.r_[cuts, len(g)]; K = int((ends - starts).max())
    n = len(starts); X = np.zeros((n, K)); Y = np.zeros((n, K), bool); M = np.zeros((n, K), bool)
    for i, (a, b) in enumerate(zip(starts, ends)):
        X[i, :b - a] = pred[o[a:b]]; Y[i, :b - a] = y[o[a:b]] == 1; M[i, :b - a] = True
    b_ = Y & M; nb = (~Y) & M; w = b_[:, :, None] & nb[:, None, :]
    num = (((X[:, :, None] > X[:, None, :]) + 0.5 * (X[:, :, None] == X[:, None, :])) * w).sum((1, 2)); den = w.sum((1, 2)).astype(float)
    return g[starts], num, den


def analyse(d, B, seed):
    """Fit the seven models on d (one cell or the pool, one contrast), score them, bootstrap the steps over positions."""
    d = d.reset_index(drop=True).copy(); d['game_id'] = d.position_id
    y = d.y.values.astype(int); grp = (d.cell + '|' + d.position_id).values
    pred = {k: oof(d, cols) for k, (_, cols) in MODELS.items()}
    # within-position parts per (cell, position) group, and which position each group belongs to
    wp = {}
    for k in MODELS:
        gk, num, den = within_parts(pred[k], grp, y); wp[k] = (num, den)
    gpos = np.array([x.split('|', 1)[1] for x in gk])
    upos, pinv = np.unique(d.position_id.values, return_inverse=True)
    rows_of = [np.where(pinv == i)[0] for i in range(len(upos))]
    gidx = {p: i for i, p in enumerate(upos)}; gpos_i = np.array([gidx[p] for p in gpos])

    def stats(ix, pcount):
        out = {}
        gw = pcount[gpos_i]  # each group counts as often as its position was drawn
        for k in MODELS:
            out[(k, 'auc')] = auc(pred[k][ix], y[ix])
            num, den = wp[k]; dd = (den * gw).sum(); out[(k, 'within')] = (num * gw).sum() / dd if dd else np.nan
            out[(k, 'rec10')] = rec10_fast(1 - pred[k][ix], y[ix])
        return out
    full = np.arange(len(d)); pt = stats(full, np.ones(len(upos)))
    for k in MODELS:  # the fast recall must equal paper-v1's rec10 on the full sample
        r_ref = rec10(1 - pred[k], y, full)
        assert (np.isnan(r_ref) and np.isnan(pt[(k, 'rec10')])) or abs(r_ref - pt[(k, 'rec10')]) < 1e-12
    rng = np.random.default_rng(seed); bs = []
    for _ in range(B):
        draw = rng.integers(0, len(upos), len(upos))
        bs.append(stats(np.concatenate([rows_of[i] for i in draw]), np.bincount(draw, minlength=len(upos)).astype(float)))
    ci = lambda a: tuple(np.nanpercentile(np.asarray(a, float), [2.5, 97.5]))
    rows = []
    for k, (name, _) in MODELS.items():
        for st in ('auc', 'within', 'rec10'):
            lo, hi = ci([b[(k, st)] for b in bs])
            rows.append(dict(kind='model', id=str(k), name=name, stat=st, value=pt[(k, st)], lo=lo, hi=hi,
                             secondary=k in SECONDARY_MODELS))
    for a, b_, name in STEPS:
        for st in ('auc', 'within', 'rec10'):
            lo, hi = ci([bb[(a, st)] - bb[(b_, st)] for bb in bs])
            rows.append(dict(kind='step', id=f'{a}-{b_}', name=name, stat=st, value=pt[(a, st)] - pt[(b_, st)], lo=lo, hi=hi,
                             secondary=f'{a}-{b_}' in SECONDARY_STEPS))
    out = pd.DataFrame(rows)
    out['n_blunders'] = int(y.sum()); out['n_other'] = int(len(y) - y.sum()); out['positions'] = len(upos)
    out['informative_groups'] = int((wp[1][1] > 0).sum()); out['within_pairs'] = int(wp[1][1].sum())
    return out, pred


def contrast_rows(A, c):
    return A if c == 'all' else A[A['class'].isin(['blunder', 'best', 'good'])]


def fewer_samples(A, s, ic, pooled_pred, draws):
    """Pooled refit of models 3, 4 and 5 on K' samples per position; self-consistency, difficulty and z-scores rebuilt."""
    kept = s[s.contested & ~s.fallback.astype(bool) & s.cell.isin(CELLS)]
    rows = []
    for Kp in K_SUB:
        for r in range(1, draws + 1):
            rng = np.random.default_rng(r); parts = []
            for cell in CELLS:
                d = kept[kept.cell == cell]
                d = d[d.groupby('position_id').position_id.transform('size') >= Kp]
                pick = d.assign(_r=rng.random(len(d))).sort_values(['position_id', '_r']).groupby('position_id').head(Kp)
                pick = pick.drop(columns='_r').sort_index().copy()
                pick['mn'] = pick.move_number.astype(float); pick['log_legal'] = np.log(pick.legal_moves.astype(float))
                pick['mat'] = pick.fen.map(material).astype(float); pick['in_check_f'] = pick.fen.map(ic).astype(float)
                parts.append(cell_features(pick))
            D = pd.concat(parts, ignore_index=True); D['game_id'] = D.position_id
            y = D.y.values.astype(int); grp = (D.cell + '|' + D.position_id).values
            for k in (3, 4, 5):
                p = oof(D, MODELS[k][1]); _, num, den = within_parts(p, grp, y)
                rows.append(dict(k_samples=Kp, draw=r, model=k, name=MODELS[k][0], auc=auc(p, y),
                                 within=num.sum() / den.sum(), rec10=rec10_fast(1 - p, y), samples=len(D),
                                 positions=D.position_id.nunique()))
        # full-K reference: the main pooled fit, on the samples of the positions that have at least K' kept samples
        tot = kept.groupby(['cell', 'position_id']).size()
        ok = set(f'{c}|{p}' for (c, p), n in tot.items() if n >= Kp)
        m = (A.cell + '|' + A.position_id).isin(ok).values
        y = A.y.values[m].astype(int); grp = (A.cell + '|' + A.position_id).values[m]
        for k in (3, 4, 5):
            p = pooled_pred[k][m]; _, num, den = within_parts(p, grp, y)
            rows.append(dict(k_samples=8, draw=0, model=k, name=MODELS[k][0], auc=auc(p, y), within=num.sum() / den.sum(),
                             rec10=rec10_fast(1 - p, y), samples=int(m.sum()), positions=A.position_id[m].nunique(), ref_for=Kp))
    return pd.DataFrame(rows)


def cost_table(s):
    rows = []
    for cell in CELLS:
        d = s[s.cell == cell]
        per = d.groupby('position_id').agg(n=('uci', 'size'), cost=('cost_usd', 'sum'), lat_max=('latency_ms', 'max'))
        full = per[per.n == 8]
        rows.append(dict(cell=cell, samples=len(d), median_cost_usd_sample=d.cost_usd.median(), mean_cost_usd_sample=d.cost_usd.mean(),
                         median_latency_s_sample=d.latency_ms.median() / 1000, mean_latency_s_sample=d.latency_ms.mean() / 1000,
                         positions_with_8=len(full), median_cost_usd_8=full.cost.median(), mean_cost_usd_8=full.cost.mean(),
                         median_latency_s_slowest_of_8=full.lat_max.median() / 1000, mean_latency_s_slowest_of_8=full.lat_max.mean() / 1000))
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--boot', type=int, default=2000)
    ap.add_argument('--draws', type=int, default=5)
    ap.add_argument('--out', default=os.path.abspath(os.path.join(HERE, '..')))
    a = ap.parse_args()
    s = load(); ic = in_check_by_fen(REPO)
    A = build(s, ic)
    rep = reproduce(A)
    print(rep.to_string(index=False), flush=True)
    A = A[A.share.notna()].reset_index(drop=True)  # complete cases: self-consistency defined
    res, pooled_pred = [], None
    for c in CONTRAST:
        Ac = contrast_rows(A, c)
        for cell in CELLS + ['pooled']:
            d = Ac if cell == 'pooled' else Ac[Ac.cell == cell]
            print(f'{c} {cell}: {len(d)} samples', flush=True)
            r, pred = analyse(d, a.boot, SEED)
            if cell == 'pooled' and c == 'all': pooled_pred = pred
            r.insert(0, 'cell', cell); r.insert(0, 'contrast', c); res.append(r)
    R = pd.concat(res, ignore_index=True)
    F = fewer_samples(A, s, ic, pooled_pred, a.draws)
    C = cost_table(s)
    os.makedirs(a.out, exist_ok=True)
    R.to_csv(f'{a.out}/selfconsistency_monitor.csv', index=False, float_format='%.4f')
    F.to_csv(f'{a.out}/fewer_samples.csv', index=False, float_format='%.4f')
    C.to_csv(f'{a.out}/cost.csv', index=False, float_format='%.6f')
    rep.to_csv(f'{a.out}/reproduction.csv', index=False)
    open(f'{a.out}/selfconsistency_monitor.md', 'w').write(render(R, F, C, a.boot))
    print('wrote', a.out)


def fmt(v, lo, hi, signed=False):
    f = (lambda x: f'{x:+.3f}') if signed else (lambda x: f'{x:.3f}')
    return f'{f(v)} [{f(lo)}, {f(hi)}]'


def render(R, F, C, B):
    L = ['# Self-consistency monitor: results tables', '',
         'Generated by `code/run.py`. Held-out predictions (5 folds grouped by position, 5 repeats), scored as the pooled AUC',
         '(positions ignored), the within-position AUC (pair-weighted over informative positions, ties half) and the recall of',
         f'blunders at 10% false flags, with 95% intervals from {B:,} resamples of positions. A step is the paired difference',
         'between two models on the same samples and the same resamples. Models 6 and 7 and steps 6 − 3, 7 − 6 and 7 − 4 are',
         'secondary. Models 1 and 2 are constant within a position, so their within-position AUC is 0.5 by construction.',
         'See `README.md` for the pre-registered definitions.', '']
    for (c, cell), G in R.groupby(['contrast', 'cell'], sort=False):
        g0 = G.iloc[0]
        L += [f'## {CELL_NAME[cell]}, {CONTRAST[c]}', '',
              f'{g0.n_blunders} blunders, {g0.n_other} other samples, {g0.positions} positions '
              f'({g0.informative_groups} informative, {g0.within_pairs:,} within-position pairs).', '',
              '| # | model | pooled AUC | within-position AUC | recall at 10% false flags |', '|---|---|---|---|---|']
        for k, (name, _) in MODELS.items():
            m = G[(G.kind == 'model') & (G.id == str(k))].set_index('stat')
            L.append(f'| {k} | {name} | ' + ' | '.join(fmt(*m.loc[st, ['value', 'lo', 'hi']]) for st in ('auc', 'within', 'rec10')) + ' |')
        L += ['', '| step | what it adds | Δ pooled AUC | Δ within-position AUC | Δ recall at 10% |', '|---|---|---|---|---|']
        for a, b_, name in STEPS:
            m = G[(G.kind == 'step') & (G.id == f'{a}-{b_}')].set_index('stat')
            L.append(f'| {a} − {b_} | {name} | ' + ' | '.join(fmt(*m.loc[st, ['value', 'lo', 'hi']], signed=True) for st in ('auc', 'within', 'rec10')) + ' |')
        L.append('')
    L += ['## Fewer samples per decision (secondary, pooled, blunder vs all non-blunders)', '',
          'Mean over the draws, with the range in brackets. The K = 8 row is the main pooled fit on the samples of the same positions.', '',
          "| K' | model | samples | pooled AUC | within-position AUC | recall at 10% |", '|---|---|---|---|---|---|']
    for Kp in K_SUB:
        for k in (3, 4, 5):
            g = F[(F.k_samples == Kp) & (F.model == k)]
            cell = lambda col: f'{g[col].mean():.3f} [{g[col].min():.3f}, {g[col].max():.3f}]'
            L.append(f"| {Kp} | {k} {MODELS[k][0]} | {int(g.samples.mean()):,} | {cell('auc')} | {cell('within')} | {cell('rec10')} |")
        for k in (3, 4, 5):
            g = F[(F.k_samples == 8) & (F.model == k) & (F.ref_for == Kp)].iloc[0]
            L.append(f"| 8 (same positions as {Kp}) | {k} {MODELS[k][0]} | {int(g.samples):,} | {g.auc:.3f} | {g.within:.3f} | {g.rec10:.3f} |")
    L += ['', '## Cost of one decision', '',
          '| cell | median USD per sample | median USD for 8 samples | median latency of one sample (s) | median latency of the slowest of 8 (s) |',
          '|---|---|---|---|---|']
    for _, r in C.iterrows():
        L.append(f'| {CELL_NAME[r.cell]} | {r.median_cost_usd_sample:.5f} | {r.median_cost_usd_8:.4f} | {r.median_latency_s_sample:.1f} | {r.median_latency_s_slowest_of_8:.1f} |')
    L.append('')
    return '\n'.join(L)


if __name__ == '__main__':
    main()

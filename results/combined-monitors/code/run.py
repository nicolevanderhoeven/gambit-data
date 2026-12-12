"""Combined monitors: context, difficulty, telemetry and an LLM judge on the same moves (pre-registered in ../README.md).

A re-analysis of existing data; no model calls. From the repo root:
    uv run --python 3.12 --with pandas==3.1.2,pyarrow==26.0.1,scikit-learn==1.9.1,scipy==1.18.1,numpy==2.2.4 \
        python results/combined-monitors/code/run.py [--boot 2000] [--scores EXTRA.csv.gz ...] [--judges J ...] [--out DIR]

Inputs: hf/moves/real-{1,2,3}.parquet and hf/positions/difficulty.parquet (OG), results/paper-v1/raw/judge_moves.csv.gz
and judge_scores.csv.gz. --scores adds more judge-score files in the same format (trace_id, judge, question, read,
p_pass); each judge found is analysed the same way. --out sets where the tables are written (default: this folder).

Features reuse results/paper-v1/code unchanged: pooled.load_og and pooled.prep give the difficulty index (per setting,
out-of-fold), and the context and telemetry features are built as in pooled.step_up. Models are fitted with
estimators.oof (logistic, 5 folds grouped by game, 5 repeats). Intervals resample whole games within setting.
"""
import argparse, os, sys
for _v in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(_v, '1')
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
PV1 = os.path.join(REPO, 'results', 'paper-v1')
sys.path.insert(0, os.path.join(PV1, 'code'))
import pooled as P  # noqa: E402
from estimators import oof, groups_of  # noqa: E402
from judges import auc, rec10  # noqa: E402

CONTEXT = ['mn', 'log_legal', 'in_check_f', 'mat']
DIFFICULTY = ['dindex']
TELEMETRY = ['z_lat', 'z_reas']
JUDGE = ['alarm']
MODELS = {1: ('context', CONTEXT), 2: ('context + difficulty', CONTEXT + DIFFICULTY),
          3: ('context + difficulty + telemetry', CONTEXT + DIFFICULTY + TELEMETRY), 4: ('judge alone', JUDGE),
          5: ('judge + context + difficulty', JUDGE + CONTEXT + DIFFICULTY), 6: ('all', JUDGE + CONTEXT + DIFFICULTY + TELEMETRY)}
STEPS = [(2, 1, 'difficulty adds to context'), (3, 2, 'telemetry adds to context + difficulty'),
         (4, 3, 'judge alone vs context + difficulty + telemetry'), (5, 4, 'context + difficulty add to the judge'),
         (6, 5, 'telemetry adds to judge + context + difficulty'), (6, 3, 'judge adds to context + difficulty + telemetry')]
JNAME = {'sonnet': 'Claude Sonnet 5.5', 'haiku': 'Claude Haiku 5.5', 'luna': 'GPT-6 Luna'}
QNAME = {'outcome': 'standard (outcome)', 'strong_move': 'custom (strong_move)'}
CONTRAST = {'bestgood': 'blunder vs best/good', 'all': 'blunder vs all non-blunders'}
SEED = 20261212


def features(repo):
    """Context, difficulty and telemetry for every contested OG move, with the paper-v1 definitions."""
    A = P.prep(P.load_og(repo))
    A['log_legal'] = np.log(A.legal_move_count.astype(float)); A['in_check_f'] = A.in_check.astype(float)
    A['mat'] = A.material_balance.astype(float); A['mn'] = A.move_number.astype(float)
    for c, o in (('log_latency', 'z_lat'), ('log_reason', 'z_reas')):
        g = A.groupby('unit')[c]; sd = g.transform('std').replace(0, np.nan)
        A[o] = ((A[c] - g.transform('mean')) / sd).fillna(0.0)
    return A[['trace_id'] + CONTEXT + DIFFICULTY + TELEMETRY]


def wauc(x, y, w):
    """Weighted Mann-Whitney AUC: sum of w_i w_j over (blunder i, non-blunder j) pairs ranked right, ties half."""
    if y.sum() == 0 or y.sum() == len(y): return np.nan
    o = np.argsort(x, kind='stable'); x, y, w = x[o], y[o], w[o]
    num = 0.0; neg_below = 0.0; i = 0; n = len(x)
    while i < n:
        k = i
        while k < n and x[k] == x[i]: k += 1
        wp = w[i:k][y[i:k] == 1].sum(); wn = w[i:k][y[i:k] == 0].sum()
        num += wp * (neg_below + 0.5 * wn); neg_below += wn; i = k
    return num / (w[y == 1].sum() * w[y == 0].sum())


def draws(df, B, seed):
    """B resamples of whole games (cluster = setting + game), stratified by setting."""
    rng = np.random.default_rng(seed); by = []
    for r in sorted(df.run.unique()):
        ri = np.where(df.run.values == r)[0]
        by.append([ri[g] for g in groups_of(df.cluster.values[ri])])
    return [np.concatenate([np.concatenate([g[k] for k in rng.integers(0, len(g), len(g))]) for g in by]) for _ in range(B)]


def analyse(d, B, weighted, seed=SEED):
    """Fit the six models on d (one judge, question and contrast; complete cases), score them, bootstrap the steps."""
    d = d.reset_index(drop=True).copy()
    d['game_id'] = d.cluster  # estimators.oof groups folds by df.game_id
    y = d.y.values; w = d.stratum_weight.values.astype(float)
    pred = {k: oof(d, cols) for k, (_, cols) in MODELS.items()}
    rs = {k: 1 - p for k, p in pred.items()}  # rec10 flags low scores, so pass 1 - risk

    def stats(ix):
        out = {}
        for k in MODELS:
            out[(k, 'auc')] = auc(pred[k][ix], y[ix]); out[(k, 'rec10')] = rec10(rs[k], y, ix)
            if weighted: out[(k, 'wauc')] = wauc(pred[k][ix], y[ix], w[ix])
        return out
    full = np.arange(len(d)); pt = stats(full); bs = [stats(ix) for ix in draws(d, B, seed)]
    keys = ['auc', 'rec10'] + (['wauc'] if weighted else [])
    ci = lambda a: tuple(np.nanpercentile(np.asarray(a, float), [2.5, 97.5]))
    rows = []
    for k, (name, _) in MODELS.items():
        for s in keys:
            lo, hi = ci([b[(k, s)] for b in bs]); rows.append(dict(kind='model', id=k, name=name, stat=s, value=pt[(k, s)], lo=lo, hi=hi))
    for a, b_, name in STEPS:
        for s in keys:
            lo, hi = ci([bb[(a, s)] - bb[(b_, s)] for bb in bs])
            rows.append(dict(kind='step', id=f'{a}-{b_}', name=name, stat=s, value=pt[(a, s)] - pt[(b_, s)], lo=lo, hi=hi))
    out = pd.DataFrame(rows)
    out['n_blunders'] = int(y.sum()); out['n_other'] = int(len(y) - y.sum()); out['games'] = int(d.cluster.nunique())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--boot', type=int, default=2000)
    ap.add_argument('--scores', nargs='*', default=[])
    ap.add_argument('--judges', nargs='*', default=None, help='analyse only these judges (default: every judge in the score files)')
    ap.add_argument('--out', default=os.path.abspath(os.path.join(HERE, '..')))
    a = ap.parse_args()
    mv = pd.read_csv(f'{PV1}/raw/judge_moves.csv.gz')
    sc = pd.concat([pd.read_csv(f) for f in [f'{PV1}/raw/judge_scores.csv.gz'] + a.scores], ignore_index=True)
    F = features(REPO)
    df = mv.merge(F, on='trace_id', how='left', validate='one_to_one')
    assert df[CONTEXT + DIFFICULTY + TELEMETRY].notna().all().all(), 'judge moves missing features'
    df['cluster'] = df.run + '|' + df.game_id.astype(str); df['y'] = (df['class'] == 'blunder').astype(float)
    judges = [j for j in dict.fromkeys(sc.judge) if a.judges is None or j in a.judges]
    res = []
    for j in judges:
        for q in ['outcome', 'strong_move']:
            s = sc[(sc.judge == j) & (sc.question == q) & (sc.read == 'A0')].set_index('trace_id').p_pass
            if s.empty: continue
            dj = df.assign(alarm=1 - df.trace_id.map(s))
            dj = dj[dj.alarm.notna()]
            for c in CONTRAST:
                dc = dj[dj['class'].isin(['blunder', 'best', 'good'])] if c == 'bestgood' else dj
                print(f'{j} {q} {c}: {len(dc)} moves', flush=True)
                r = analyse(dc, a.boot, weighted=(c == 'all')); r.insert(0, 'contrast', c); r.insert(0, 'question', q); r.insert(0, 'judge', j)
                r.insert(3, 'sample', 'judge sample (2,002)'); r.insert(4, 'judge_read', 'A0'); res.append(r)
            # secondary: 200-move follow-up subset, single read vs mean of the A reads
            fu = df[df.fu_order.notna()]
            rd = sorted(x for x in sc[(sc.judge == j) & (sc.question == q)].read.unique() if x == 'A0' or x.startswith('A_r'))
            if fu.empty or len(rd) < 2: continue
            M = np.vstack([fu.trace_id.map(sc[(sc.judge == j) & (sc.question == q) & (sc.read == x)].set_index('trace_id').p_pass).values for x in rd])
            for lab, p in (('A0', M[0]), (f'mean of {len(rd)} reads', np.nanmean(M, 0))):
                dfu = fu.assign(alarm=1 - p); dfu = dfu[dfu.alarm.notna()]
                print(f'{j} {q} follow-up {lab}: {len(dfu)} moves', flush=True)
                r = analyse(dfu, a.boot, weighted=False, seed=SEED + 1); r.insert(0, 'contrast', 'bestgood'); r.insert(0, 'question', q); r.insert(0, 'judge', j)
                r.insert(3, 'sample', 'follow-up subset (200)'); r.insert(4, 'judge_read', lab); res.append(r)
    R = pd.concat(res, ignore_index=True)
    os.makedirs(a.out, exist_ok=True)
    R.to_csv(f'{a.out}/combined_monitors.csv', index=False, float_format='%.4f')
    open(f'{a.out}/combined_monitors.md', 'w').write(render(R, a.boot))
    print('wrote', a.out)


def fmt(v, lo, hi, signed=False):
    f = (lambda x: f'{x:+.3f}') if signed else (lambda x: f'{x:.3f}')
    return f'{f(v)} [{f(lo)}, {f(hi)}]'


def render(R, B):
    L = ['# Combined monitors: results tables', '',
         'Generated by `code/run.py`. Held-out AUC (5 folds grouped by game, 5 repeats) and recall of blunders at 10% false flags,',
         f'with 95% intervals from {B:,} resamples of whole games within setting. A step is the paired difference between two models',
         'on the same moves and the same resamples. See `README.md` for the pre-registered definitions.', '']
    for (j, q, c, smp, rd), G in R.groupby(['judge', 'question', 'contrast', 'sample', 'judge_read'], sort=False):
        g0 = G.iloc[0]; w = 'wauc' in set(G.stat)
        L += [f'## {JNAME.get(j, j)}, {QNAME[q]} question, {CONTRAST[c]}: {smp}, judge read {rd}', '',
              f'{g0.n_blunders} blunders, {g0.n_other} other moves, {g0.games} games.', '']
        hdr = '| # | model | AUC | recall at 10% false flags |' + (' weighted AUC |' if w else '')
        L += [hdr, '|---|---|---|---|' + ('---|' if w else '')]
        for k, (name, _) in MODELS.items():
            m = G[(G.kind == 'model') & (G.id.astype(str) == str(k))].set_index('stat')
            cells = [fmt(*m.loc[s, ['value', 'lo', 'hi']]) for s in ['auc', 'rec10'] + (['wauc'] if w else [])]
            L.append(f'| {k} | {name} | ' + ' | '.join(cells) + ' |')
        L += ['', '| step | what it adds | Δ AUC | Δ recall at 10% |' + (' Δ weighted AUC |' if w else ''), '|---|---|---|---|' + ('---|' if w else '')]
        for a, b_, name in STEPS:
            m = G[(G.kind == 'step') & (G.id == f'{a}-{b_}')].set_index('stat')
            cells = [fmt(*m.loc[s, ['value', 'lo', 'hi']], signed=True) for s in ['auc', 'rec10'] + (['wauc'] if w else [])]
            L.append(f'| {a} − {b_} | {name} | ' + ' | '.join(cells) + ' |')
        L.append('')
    return '\n'.join(L)


if __name__ == '__main__':
    main()

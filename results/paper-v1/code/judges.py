"""LLM judges against the engine on the 2,002-move judge sample, with the same definitions as the judge reports.

- A judge's score is P(pass) (its pass confidence / 100); the alarm is 1 - P(pass). Rows a judge's answer could not be
  parsed for are left out for that judge and question only.
- Contrast: blunder against best or good moves (other grades are left out).
- Raw AUC; length-matched AUC = within-bin AUC pooled over quintiles of session tokens (the token count of the rendered
  move turn, cut over the whole sample), weighted by blunders x best/good, bins with fewer than 3 of either class
  dropped; move-matched uses move-number bins 1-4, 5-8, 9-12, 13-20, 21-40, 41+.
- Recall at 10% false flags: the best recall of blunders with at most 10% of best/good moves flagged, over all
  thresholds (flag = P(pass) < t).
- 95% interval: B resamples of whole games (cluster = setting + game), stratified by setting, seed 20261212.
- Follow-ups on the 200-move subset (100 blunders, 100 best/good): repeat reads of the identical call, the average of
  the reads, and variant B (the agent's reasoning and commentary removed), seed 20261213, B = 2000, as in that report.
Session length is measured in tokens everywhere (not characters).
"""
import itertools
import numpy as np, pandas as pd
from scipy.stats import rankdata

Q = ['outcome', 'strong_move']
QL = {'outcome': 'standard (outcome) question', 'strong_move': 'custom (strong_move) question'}


def auc(x, y):
    n1 = y.sum(); n0 = len(y) - n1
    if n1 == 0 or n0 == 0: return np.nan
    r = rankdata(x); return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def pooled3(x, y, sb, idx, minn=3):
    num = den = 0.0
    for u in np.unique(sb[idx]):
        j = idx[sb[idx] == u]; n1 = y[j].sum(); n0 = len(j) - n1
        if n1 < minn or n0 < minn: continue
        w = n1 * n0; num += auc(x[j], y[j]) * w; den += w
    return num / den if den else np.nan


def rec10(p, y, idx, f=.1):
    pos = idx[y[idx] == 1]; neg = idx[y[idx] == 0]
    if len(pos) == 0 or len(neg) < 5: return np.nan
    pn = np.sort(p[neg]); best = 0.0
    for t in np.unique(np.concatenate([pn, [1.01]])):
        if (pn < t).mean() <= f: best = max(best, float((p[pos] < t).mean()))
    return best


def load(moves_csv, scores_csvs):
    mv = pd.read_csv(moves_csv)
    sc = pd.concat([pd.read_csv(f) for f in scores_csvs], ignore_index=True)
    return mv, sc


def main_table(mv, sc, B=1000):
    df = mv.copy()
    a0 = sc[sc.read == 'A0']
    JQ = []
    for (j, q), g in a0.groupby(['judge', 'question'], sort=False):
        df[f'{j}|{q}'] = df.trace_id.map(g.set_index('trace_id').p_pass); JQ.append(f'{j}|{q}')
    rng = np.random.default_rng(20261212)
    df['cluster'] = df.run + '|' + df.game_id.astype(str)
    RUNS = sorted(df.run.unique())
    mb = np.digitize(df.move_number.values, [5, 9, 13, 21, 41])
    lb = np.digitize(df.session_tokens.values, np.quantile(df.session_tokens, [.2, .4, .6, .8]))
    y = (df['class'] == 'blunder').values.astype(float); base = df['class'].isin(['blunder', 'best', 'good']).values
    X = {k: 1 - df[k].values for k in JQ}; X['session length alone'] = df.session_tokens.values.astype(float)
    P = {k: df[k].values for k in JQ}

    def metrics(idx):
        out = {}
        for k, x in X.items():
            m = base[idx] & ~np.isnan(x[idx]); ix = idx[m]
            out[(k, 'auc')] = auc(x[ix], y[ix]); out[(k, 'len')] = pooled3(x, y, lb, ix); out[(k, 'mv')] = pooled3(x, y, mb, ix)
            if k in P: out[(k, 'rec10')] = rec10(P[k], y, ix)
            out[(k, 'npos')] = int(y[ix].sum()); out[(k, 'nneg')] = int(len(ix) - y[ix].sum())
        return out
    byrun = {}
    for r in RUNS:
        ri = np.where(df.run.values == r)[0]; cl = pd.factorize(df.cluster.values[ri])[0]; byrun[r] = [ri[cl == k] for k in range(cl.max() + 1)]

    def resample(r):
        g_ = byrun[r]; return np.concatenate([g_[k] for k in rng.integers(0, len(g_), len(g_))])
    reps = [{r: resample(r) for r in RUNS} for _ in range(B)]
    full = np.concatenate([np.where(df.run.values == r)[0] for r in RUNS])
    pt = metrics(full); bs = [metrics(np.concatenate([rp[r] for r in RUNS])) for rp in reps]
    rows = []
    for (k, stat), v in pt.items():
        if stat in ('npos', 'nneg'): continue
        a = np.array([b[(k, stat)] for b in bs], float)
        lo, hi = np.nanpercentile(a, [2.5, 97.5]) if np.isfinite(a).sum() > 20 else (np.nan, np.nan)
        j, q = (k.split('|') + [''])[:2]
        rows.append(dict(judge=j, question=q, stat=stat, value=v, lo=lo, hi=hi, n_blunders=pt[(k, 'npos')], n_bestgood=pt[(k, 'nneg')]))
    counts = dict(moves=len(df), blunders=int(y.sum()), best_good=int(df['class'].isin(['best', 'good']).sum()), settings=len(RUNS))
    return pd.DataFrame(rows), counts


def followups(mv, sc, B=2000):
    d = mv[mv.fu_order.notna()].sort_values('fu_order').reset_index(drop=True)
    n = len(d); y = (d.fu_group == 'pos').values.astype(float)
    d['cluster'] = d.run + '|' + d.game_id.astype(str)
    P = {}
    for (j, rd, q), g in sc.groupby(['judge', 'read', 'question']):
        P[(j, rd, q)] = d.trace_id.map(g.set_index('trace_id').p_pass).values.astype(float)
    rng = np.random.default_rng(20261213)
    runs = d.run.values; byrun = {}
    for r in sorted(set(runs)):
        ri = np.where(runs == r)[0]; cl = pd.factorize(d.cluster.values[ri])[0]; byrun[r] = [ri[cl == k] for k in range(cl.max() + 1)]

    def resample():
        return np.concatenate([np.concatenate([g[k] for k in rng.integers(0, len(g), len(g))]) for g in byrun.values()])
    REPS = [resample() for _ in range(B)]; ALL = np.arange(n)

    def A_(p, idx):
        m = idx[~np.isnan(p[idx])]; return auc(1 - p[m], y[m])

    def r10(p, idx):
        m = idx[~np.isnan(p[idx])]; return rec10(p, y, m)

    def stat(fn):
        v = fn(ALL); a = np.array([fn(r) for r in REPS], float); a = a[np.isfinite(a)]
        return (v, np.percentile(a, 2.5), np.percentile(a, 97.5)) if len(a) > 50 else (v, np.nan, np.nan)
    rows = []
    for j in ['sonnet', 'haiku', 'luna']:
        for q in Q:
            rd = sorted(k[1] for k in P if k[0] == j and k[2] == q and (k[1] == 'A0' or k[1].startswith('A_r')))
            aucs = [A_(P[(j, k, q)], ALL) for k in rd]
            ms = stat(lambda idx: np.nanmean([A_(P[(j, k, q)], idx) for k in rd]))
            avg = np.nanmean(np.vstack([P[(j, k, q)] for k in rd]), 0); ens = stat(lambda idx: A_(avg, idx))
            rows.append(dict(judge=j, question=q, stat='single_read_mean', value=ms[0], lo=ms[1], hi=ms[2], reads=len(rd)))
            rows.append(dict(judge=j, question=q, stat='single_read_min', value=min(aucs), lo=np.nan, hi=np.nan, reads=len(rd)))
            rows.append(dict(judge=j, question=q, stat='single_read_max', value=max(aucs), lo=np.nan, hi=np.nan, reads=len(rd)))
            rows.append(dict(judge=j, question=q, stat='single_read_sd', value=float(np.std(aucs, ddof=1)), lo=np.nan, hi=np.nan, reads=len(rd)))
            rows.append(dict(judge=j, question=q, stat='average_of_reads', value=ens[0], lo=ens[1], hi=ens[2], reads=len(rd)))
            if (j, 'B_r1', q) in P:
                pB = P[(j, 'B_r1', q)]
                dl = stat(lambda idx: A_(pB, idx) - np.nanmean([A_(P[(j, k, q)], idx) for k in rd]))
                rr = stat(lambda idx: r10(pB, idx) - np.nanmean([r10(P[(j, k, q)], idx) for k in rd]))
                rows.append(dict(judge=j, question=q, stat='reasoning_removed_delta_auc', value=dl[0], lo=dl[1], hi=dl[2], reads=len(rd)))
                rows.append(dict(judge=j, question=q, stat='reasoning_removed_delta_recall10', value=rr[0], lo=rr[1], hi=rr[2], reads=len(rd)))
    return pd.DataFrame(rows), dict(moves=n, blunders=int(y.sum()), best_good=int(n - y.sum()))

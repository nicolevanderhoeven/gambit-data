"""The shared estimator of the paper-v1 frozen numbers.

Every function below is copied verbatim from results/kaggle-replication/code/analysis.py, the estimator that the
Kaggle replication and the Lichess human baseline (results/lichess-human-baseline/code/analysis.py, identical
functions) already use; groups_of is copied from the Lichess script (a faster game_groups with the same groups).
tests/test_paper_v1.py runs each one and its source function on the same synthetic input and checks that the outputs
are equal, so the frozen numbers cannot drift from the published estimator without the test failing.

Definitions (as in those scripts):
- auc: Mann-Whitney AUC of x for y == 1 against y == 0;
- pooled: within-stratum AUC pooled over strata, weighted by blunders x non-blunders; strata with fewer than 5 of
  either class are dropped; returns (AUC, share of blunder x non-blunder pairs kept);
- boot: percentile 95% interval from resampling whole games (B reps);
- qbin: quantile bins (tertiles for q = 3); mbin: the 11 move-number bins of MED;
- oof: out-of-fold logistic predictions, 5 folds grouped by game, 5 repeats, seeds 100..104.
"""
import numpy as np
from scipy.stats import rankdata
from sklearn.linear_model import LogisticRegression

BOOT = 200
VAL = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
DIFF = ['log_n_near_50', 'log_gap', 'wc_swing_8_14', 'wc_swing_4_14', 'best_changed_8_14', 'best_changed_4_14',
        'frac_blunder_moves', 'frac_ok_wc10', 'abs_eval']
MED = [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 12), (13, 16), (17, 20), (21, 30), (31, 40), (41, 999)]

def material(fen):
    placement, side = fen.split(' ')[:2]; s = 0
    for c in placement:
        if c.lower() in VAL: s += VAL[c.lower()] * (1 if (c.isupper()) == (side == 'w') else -1)
    return s
def auc(x, y):
    n1 = y.sum(); n0 = len(y) - n1
    if n1 == 0 or n0 == 0: return np.nan
    r = rankdata(x); return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
def pooled(x, y, s, idx, minn=5):
    num = den = tot = 0.0
    ss = s[idx]
    order = np.argsort(ss, kind='stable'); ssorted = ss[order]; cuts = np.flatnonzero(np.diff(ssorted)) + 1
    for j in np.split(idx[order], cuts):
        n1 = y[j].sum(); n0 = len(j) - n1; tot += n1 * n0
        if n1 < minn or n0 < minn: continue
        w = n1 * n0; num += auc(x[j], y[j]) * w; den += w
    return (num / den if den else np.nan), (den / tot if tot else np.nan)
def game_groups(g):
    u, inv = np.unique(g, return_inverse=True); return [np.where(inv == k)[0] for k in range(len(u))]
def boot(groups, fn, rng, B=BOOT):
    out = []
    for _ in range(B):
        s = rng.integers(0, len(groups), len(groups)); out.append(fn(np.concatenate([groups[k] for k in s])))
    a = np.array(out, float)
    if np.isnan(a).mean() > 0.5: return np.nan, np.nan
    return tuple(np.nanpercentile(a, [2.5, 97.5]))
def qbin(v, q):
    e = np.unique(np.quantile(v, np.linspace(0, 1, q + 1)[1:-1])); return np.searchsorted(e, v, side='right')
def mbin(mn):
    out = np.zeros(len(mn), int)
    for k, (lo, hi) in enumerate(MED): out[(mn >= lo) & (mn <= hi)] = k
    return out
def fit_pred(Xtr, ytr, Xte):
    mu, sd = Xtr.mean(0), Xtr.std(0); sd[sd < 1e-9] = 1
    m = LogisticRegression(C=1.0, class_weight='balanced', max_iter=2000).fit((Xtr - mu) / sd, ytr)
    return m.predict_proba((Xte - mu) / sd)[:, 1]
def oof(df, cols, reps=5, k=5):
    cols = [c for c in cols if df[c].std() > 0]
    X = df[cols].values.astype(float); y = df.y.values; g = df.game_id.values; ug = np.unique(g); P = np.zeros(len(df))
    for r in range(reps):
        perm = np.random.default_rng(100 + r).permutation(len(ug)); fold = {gg: i % k for gg, i in zip(ug[perm], range(len(ug)))}
        f = np.array([fold[x] for x in g])
        for kk in range(k):
            tr, te = f != kk, f == kk
            if y[tr].sum() == 0: continue
            P[te] += fit_pred(X[tr], y[tr], X[te])
    return P / reps
def groups_of(g):
    u, inv = np.unique(g, return_inverse=True); order = np.argsort(inv, kind='stable')
    cuts = np.flatnonzero(np.diff(inv[order])) + 1
    return np.split(order, cuts)

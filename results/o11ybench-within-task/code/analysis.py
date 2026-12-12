"""Pre-registered within-task test on o11y-bench (preregistration.md): does an agent's own telemetry predict a failed
attempt, compared with the other attempts by the same model setting on the same task?

usage: analysis.py trials.csv.gz outdir [boot_reps=2000] [perm_reps=10000]

Estimator: the chess matched AUC (results/kaggle-replication/code/analysis.py, auc() and pooled()): the pair-weighted
mean of within-stratum rank AUCs (ties count half), failing attempt = positive class. Strata:
  A = setting (across tasks), B = setting x task-difficulty tertile, C = setting x task (within task, primary).
Levels A and B keep the chess minimum of 5 of each class per stratum; level C (cells of <= 3 attempts) needs 1.
Intervals: 95% percentile bootstrap over whole tasks (the chess code resamples whole games), with a resampled task
landing in the same strata as its copies, exactly as concatenating resampled indices does in the chess code; this
is checked against a literal copy of the chess pooled() below. p-values: within-cell label permutation.
"""
import sys, json, zlib, itertools
import numpy as np, pandas as pd
from scipy.optimize import minimize
from scipy.stats import rankdata

TRIALS, OUT = sys.argv[1:3]
B = int(sys.argv[3]) if len(sys.argv) > 3 else 2000
NPERM = int(sys.argv[4]) if len(sys.argv) > 4 else 10000
FEATS = [('P1', 'elapsed_s', 'agent elapsed time', 'primary'), ('P2', 'out_tok', 'output tokens', 'primary'),
         ('S1', 'exec_s', 'agent execution time', 'secondary'), ('S2', 'tool_calls', 'tool calls', 'secondary'),
         ('S3', 'n_agent_steps', 'agent steps', 'secondary'), ('S4', 'max_gap_s', 'longest step gap', 'secondary'),
         ('S5', 'max_step_out', 'largest step output', 'secondary'), ('S6', 'in_tok', 'input tokens', 'secondary'),
         ('S7', 'reasoning_chars', 'reasoning text length', 'secondary'),
         ('S8', 'tool_out_chars', 'tool output size', 'secondary'), ('S9', 'cost_usd', 'cost', 'secondary'),
         ('S10', 'sec_per_step', 'time per step', 'secondary'), ('S11', 'out_per_step', 'output tokens per step', 'secondary')]
NAME = {c: n for _, c, n, _ in FEATS}; FID = {c: i for i, c, _, _ in FEATS}
PRIMARY = [c for _, c, _, r in FEATS if r == 'primary']
NO_REASONING = {'off', 'none', 'minimal'}
VERSIONS = ['1.1', '1.0']


def seed(*key): return np.random.default_rng(zlib.crc32(repr(key).encode()))


# ------------------------------------------------------------------ the chess estimator, copied (for the check)
def auc(x, y):
    n1 = y.sum(); n0 = len(y) - n1
    if n1 == 0 or n0 == 0: return np.nan
    r = rankdata(x); return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def chess_pooled(x, y, s, idx, minn=5):
    num = den = tot = 0.0
    ss = s[idx]
    order = np.argsort(ss, kind='stable'); ssorted = ss[order]; cuts = np.flatnonzero(np.diff(ssorted)) + 1
    for j in np.split(idx[order], cuts):
        n1 = y[j].sum(); n0 = len(j) - n1; tot += n1 * n0
        if n1 < minn or n0 < minn: continue
        w = n1 * n0; num += auc(x[j], y[j]) * w; den += w
    return (num / den if den else np.nan), (den / tot if tot else np.nan)


def qbin(v, q):
    e = np.unique(np.quantile(v, np.linspace(0, 1, q + 1)[1:-1])); return np.searchsorted(e, v, side='right')


# ------------------------------------------------------------------ fast pooled AUC under a cluster bootstrap
def pairs_num(x, y):
    """sum over (fail, pass) pairs of 1[x_f > x_p] + 0.5 * 1[x_f == x_p], and the number of pairs"""
    n1 = int(y.sum()); n0 = len(y) - n1
    if n1 == 0 or n0 == 0: return 0.0, 0
    r = rankdata(x); return float(r[y == 1].sum() - n1 * (n1 + 1) / 2), n1 * n0


class Within:
    """Level C: strata are cells (setting x task); each cell lies inside one cluster."""
    def __init__(self, df, x, y, cluster_codes, ncl):
        self.num_c, self.w_c, self.cl_c, self.opts = [], [], [], []
        for _, g in df.groupby('cell', sort=False):
            yy = g[y].values.astype(int); xx = g[x].values.astype(float)
            n1 = yy.sum()
            if n1 == 0 or n1 == len(yy): continue
            nm, w = pairs_num(xx, yy)
            self.num_c.append(nm); self.w_c.append(w); self.cl_c.append(cluster_codes[g.index[0]])
            opts = []  # num under every relabelling with the same number of fails (for the permutation test)
            for comb in itertools.combinations(range(len(yy)), n1):
                lab = np.zeros(len(yy), int); lab[list(comb)] = 1; opts.append(pairs_num(xx, lab)[0])
            self.opts.append(opts)
        self.num_c = np.array(self.num_c); self.w_c = np.array(self.w_c, float); self.cl_c = np.array(self.cl_c, int)
        self.num_t = np.bincount(self.cl_c, self.num_c, ncl); self.w_t = np.bincount(self.cl_c, self.w_c, ncl)
        self.cells = len(self.w_c); self.pairs = int(self.w_c.sum())
        self.est = self.num_c.sum() / self.w_c.sum() if self.cells else np.nan

    def boot(self, K):
        K2 = K.astype(float) ** 2; den = K2 @ self.w_t
        with np.errstate(invalid='ignore', divide='ignore'): return (K2 @ self.num_t) / den

    def perm_p(self, rng, n=NPERM):
        if not self.cells: return np.nan
        dev = abs(self.est - 0.5); hits = 0; W = self.w_c.sum()
        by = {}
        for i, o in enumerate(self.opts): by.setdefault(len(o), []).append(i)
        mats = {k: np.array([self.opts[i] for i in v]) for k, v in by.items()}
        for start in range(0, n, 1000):
            m = min(1000, n - start); tot = np.zeros(m)
            for k, M in mats.items():
                pick = rng.integers(0, k, (m, len(M))); tot += M[np.arange(len(M)), pick].sum(1)
            hits += int((np.abs(tot / W - 0.5) >= dev - 1e-12).sum())
        return (1 + hits) / (n + 1)


class Across:
    """Levels A and B: strata span clusters, so each stratum keeps a cluster x cluster matrix of pair counts."""
    def __init__(self, df, x, y, strata, cluster_codes, ncl, minn=5):
        self.minn = minn; self.S = []
        num = den = 0.0
        for _, g in df.groupby(strata, sort=False):
            yy = g[y].values.astype(int); xx = g[x].values.astype(float); cc = cluster_codes[g.index.values]
            f, p = yy == 1, yy == 0
            if f.sum() == 0 or p.sum() == 0: continue
            xf, xp = xx[f][:, None], xx[p][None, :]
            ind = (xf > xp) + 0.5 * (xf == xp)
            Of = np.zeros((f.sum(), ncl)); Of[np.arange(f.sum()), cc[f]] = 1
            Op = np.zeros((p.sum(), ncl)); Op[np.arange(p.sum()), cc[p]] = 1
            M = Of.T @ ind @ Op; Wm = np.outer(Of.sum(0), Op.sum(0))
            self.S.append((M, Wm, Of.sum(0), Op.sum(0)))
            if f.sum() >= minn and p.sum() >= minn: num += M.sum(); den += Wm.sum()
        self.est = num / den if den else np.nan

    def boot(self, K):
        K = K.astype(float); num = np.zeros(len(K)); den = np.zeros(len(K))
        for M, Wm, cf, cp in self.S:
            ok = ((K @ cf) >= self.minn) & ((K @ cp) >= self.minn)
            num += np.where(ok, ((K @ M) * K).sum(1), 0); den += np.where(ok, ((K @ Wm) * K).sum(1), 0)
        with np.errstate(invalid='ignore', divide='ignore'): return num / den


def draw_K(ncl, rng, b=B):
    s = rng.integers(0, ncl, (b, ncl)); K = np.zeros((b, ncl), int)
    np.add.at(K, (np.repeat(np.arange(b), ncl), s.ravel()), 1); return K


def ci(a):
    a = np.asarray(a, float)
    if np.isnan(a).mean() > 0.5: return np.nan, np.nan
    return tuple(np.nanpercentile(a, [2.5, 97.5]))


# ------------------------------------------------------------------ load and prepare
raw = pd.read_csv(TRIALS, dtype={'version': str})
raw = raw.drop_duplicates(['version', 'job', 'trial']).reset_index(drop=True)
raw['effort'] = raw.effort.fillna('default').astype(str)
raw['model'] = raw.model.fillna(raw.model_dir)
# a setting is its job folder (preregistration section 3). No model x effort has more than one job (checked here);
# two 1.0 Gemini jobs each hold one trial whose recorded model id differs in its prefix, so the job, not the id, is the key.
raw['setting'] = raw.version + '|' + raw.job
summary = {'trial_folders': len(raw)}
jobs_per_me = raw.groupby(['version', 'model', 'effort']).job.nunique()
summary['model_x_effort_with_more_than_one_job'] = int((jobs_per_me > 1).sum())
models_per_job = raw.groupby('setting').model.nunique()
summary['jobs_with_more_than_one_model_id'] = {k: int(v) for k, v in models_per_job[models_per_job > 1].items()}
# features that need derivation (preregistration section 6)
has_reason = raw.groupby('setting').reasoning_chars.transform(lambda v: (v.fillna(0) > 0).any())
raw.loc[~has_reason, 'reasoning_chars'] = np.nan
raw.loc[raw.cost_usd.fillna(0) <= 0, 'cost_usd'] = np.nan
raw['sec_per_step'] = raw.elapsed_s / raw.n_agent_steps
raw['out_per_step'] = raw.out_tok / raw.n_agent_steps
raw['fail'] = (raw.reward < 1.0).astype(float); raw['fail50'] = (raw.reward < 0.5).astype(float)
raw['exception'] = raw.exception.fillna('')
raw['cell'] = raw.setting + '|' + raw.task

# exclusions in order (section 5)
r1 = raw.reward.notna(); r2 = raw.exception == ''; r3 = raw.grader_error.fillna(0) == 0; r4 = raw.traj_ok.fillna(0) == 1
excl = {}
for v in VERSIONS:
    m = raw.version == v; e = {'trials': int(m.sum()), 'settings': int(raw[m].setting.nunique()), 'tasks': int(raw[m].task.nunique()),
                              'cells': int(raw[m].cell.nunique())}
    e['1_no_reward'] = int((m & ~r1).sum()); e['2_exception'] = int((m & r1 & ~r2).sum())
    e['2_exception_types'] = raw[m & r1 & ~r2].exception.value_counts().to_dict()
    e['3_grader_error'] = int((m & r1 & r2 & ~r3).sum()); e['4_no_trajectory'] = int((m & r1 & r2 & r3 & ~r4).sum())
    e['kept'] = int((m & r1 & r2 & r3 & r4).sum())
    k = raw[m & r1 & r2 & r3 & r4]
    e['fail_rate_kept'] = float(k.fail.mean())
    cf = k.groupby('cell').fail.agg(['sum', 'count'])
    e['cells_kept'] = len(cf); e['cells_all_pass'] = int((cf['sum'] == 0).sum()); e['cells_all_fail'] = int((cf['sum'] == cf['count']).sum())
    e['cells_mixed'] = int(((cf['sum'] > 0) & (cf['sum'] < cf['count'])).sum())
    e['attempts_per_cell'] = {int(a): int(b) for a, b in cf['count'].value_counts().sort_index().items()}
    e['efforts'] = sorted(k.effort.unique().tolist())
    excl[v] = e
summary['exclusions'] = excl
print(json.dumps(summary, indent=1), file=sys.stderr)

primary_mask = r1 & r2 & r3 & r4
sens_exc_mask = r1 & r3 & r4  # sensitivity (i): timeouts and crashes kept


def difficulty(df):
    """leave-own-setting-out task failure rate within a version"""
    out = pd.Series(np.nan, index=df.index)
    for v, g in df.groupby('version'):
        tf = g.groupby('task').fail.agg(['sum', 'count']); sf = g.groupby(['setting', 'task']).fail.agg(['sum', 'count'])
        a = tf.loc[g.task]; b = sf.loc[list(zip(g.setting, g.task))]
        out.loc[g.index] = (a['sum'].values - b['sum'].values) / np.maximum(a['count'].values - b['count'].values, 1)
    return out


base = raw[primary_mask].copy().reset_index(drop=True)
base['difficulty'] = difficulty(base)
base['dtert'] = 0
for s, g in base.groupby('setting'): base.loc[g.index, 'dtert'] = qbin(g.difficulty.values, 3)
base['sd'] = base.setting + '|' + base.dtert.astype(str)


def codes(series):
    u, inv = np.unique(series.values, return_inverse=True); return inv, len(u)


def sub(df, x, extra=None):
    m = df[x].notna()
    if extra is not None: m &= extra
    return df[m].reset_index(drop=True)


# ------------------------------------------------------------------ check: the fast estimators equal the chess code
def check(df):
    x = 'elapsed_s'; d = sub(df[df.version == '1.1'], x); cl, n = codes(d.task)
    xv, yv = d[x].values, d.fail.values.astype(int)
    for strata, minn, obj in [('setting', 5, Across(d, x, 'fail', 'setting', cl, n)), ('sd', 5, Across(d, x, 'fail', 'sd', cl, n)),
                              ('cell', 1, Within(d, x, 'fail', cl, n))]:
        s = codes(d[strata])[0]; full = np.arange(len(d))
        assert abs(chess_pooled(xv, yv, s, full, minn)[0] - obj.est) < 1e-12, strata
        rng = np.random.default_rng(7); groups = [np.where(cl == k)[0] for k in range(n)]
        for _ in range(3):
            pick = rng.integers(0, n, n); idx = np.concatenate([groups[k] for k in pick])
            K = np.bincount(pick, minlength=n)[None, :]
            assert abs(chess_pooled(xv, yv, s, idx, minn)[0] - obj.boot(K)[0]) < 1e-12, strata
    return 'fast estimators match chess pooled() on the full sample and on 3 task resamples, for levels A, B and C'


summary['estimator_check'] = check(base)
print(summary['estimator_check'], file=sys.stderr)


# ------------------------------------------------------------------ primary and secondary: within task (level C)
def within_row(df, x, y, label, cluster='task', perm=True, b=B):
    d = sub(df, x); cl, n = codes(d[cluster]); w = Within(d, x, y, cl, n)
    K = draw_K(n, seed('K', label, x, y, cluster), b); lo, hi = ci(w.boot(K))
    p = w.perm_p(seed('perm', label, x, y)) if perm else np.nan
    return dict(scope=label, feature_id=FID[x], feature=NAME[x], column=x, outcome=y, cluster=cluster, trials=len(d),
                mixed_cells=w.cells, pairs=w.pairs, auc=w.est, lo=lo, hi=hi, p_perm=p)


rows = []
for v in VERSIONS:
    for _, x, _, role in FEATS:
        r = within_row(base[base.version == v], x, 'fail', v); r['role'] = role; r['version'] = v; rows.append(r)
        print('within', v, x, round(r['auc'], 4), file=sys.stderr, flush=True)
WT = pd.DataFrame(rows)


def holm(p):
    p = np.asarray(p, float); o = np.argsort(p); m = len(p); adj = np.empty(m); run = 0
    for k, i in enumerate(o): run = max(run, (m - k) * p[i]); adj[i] = min(1, run)
    return adj


def bh(p):
    p = np.asarray(p, float); o = np.argsort(p); m = len(p); adj = np.empty(m); run = 1
    for k in range(m - 1, -1, -1): i = o[k]; run = min(run, p[i] * m / (k + 1)); adj[i] = run
    return adj


WT['p_adj'] = np.nan; WT['adj_method'] = ''
pm = WT.role == 'primary'; WT.loc[pm, 'p_adj'] = holm(WT.loc[pm, 'p_perm']); WT.loc[pm, 'adj_method'] = 'Holm (4 primary)'
sm = WT.role == 'secondary'; WT.loc[sm, 'p_adj'] = bh(WT.loc[sm, 'p_perm']); WT.loc[sm, 'adj_method'] = 'BH (22 secondary)'
WT['signal_present'] = WT.p_adj < 0.05  # section 8: Holm- (or BH-) adjusted p < 0.05, either direction
WT['direction'] = np.where(WT.auc > 0.5, 'failed attempts larger', 'failed attempts smaller')
WT['upper_below_0.55'] = WT.hi < 0.55; WT['upper_below_0.57'] = WT.hi < 0.57
WT.to_csv(f'{OUT}/within_task_auc.csv', index=False)

# ------------------------------------------------------------------ not pre-registered: interval with copies kept apart
# The chess convention pools a resampled task's copies into one stratum, so a cell drawn k times weighs k^2. When the
# strata lie inside one cluster (level C here, unlike chess), that widens the interval. The usual cluster bootstrap of a
# ratio keeps the copies apart (weight k). Reported for the README only; the pre-registered interval is the one above.
nt_rows = []
for v in VERSIONS:
    for x in PRIMARY:
        d = sub(base[base.version == v], x); cl, n = codes(d.task); w = Within(d, x, 'fail', cl, n)
        K = draw_K(n, seed('K', v, x, 'fail', 'task')).astype(float)
        a2 = w.boot(K); a1 = (K @ w.num_t) / (K @ w.w_t)
        nt_rows.append(dict(version=v, feature=NAME[x], auc=w.est, lo_prereg=ci(a2)[0], hi_prereg=ci(a2)[1], se_prereg=np.nanstd(a2),
                            lo_copies_apart=ci(a1)[0], hi_copies_apart=ci(a1)[1], se_copies_apart=np.nanstd(a1)))
NT = pd.DataFrame(nt_rows); NT.to_csv(f'{OUT}/interval_note_not_preregistered.csv', index=False)

# ------------------------------------------------------------------ across-task comparison (levels A, B, C) + contrast
lv_rows, con_rows = [], []
for v in VERSIONS:
    bv = base[base.version == v]
    for _, x, _, role in FEATS + [('D', 'difficulty', 'task difficulty', 'difficulty')]:
        d = sub(bv, x); cl, n = codes(d.task); K = draw_K(n, seed('levels', v, x))
        objs = {'A setting': Across(d, x, 'fail', 'setting', cl, n)}
        if x != 'difficulty':  # difficulty alone is reported at level A only
            objs['B setting x difficulty tertile'] = Across(d, x, 'fail', 'sd', cl, n); objs['C setting x task'] = Within(d, x, 'fail', cl, n)
        bs = {}
        for lv, o in objs.items():
            bs[lv] = o.boot(K); lo, hi = ci(bs[lv])
            lv_rows.append(dict(version=v, feature_id=FID.get(x, 'D'), feature=NAME.get(x, 'task difficulty (alone)'), role=role,
                                level=lv, trials=len(d), fails=int(d.fail.sum()), auc=o.est, lo=lo, hi=hi))
        if x != 'difficulty':
            dA = objs['A setting'].est - objs['C setting x task'].est; lo, hi = ci(bs['A setting'] - bs['C setting x task'])
            dB = objs['B setting x difficulty tertile'].est - objs['C setting x task'].est
            lob, hib = ci(bs['B setting x difficulty tertile'] - bs['C setting x task'])
            con_rows.append(dict(version=v, feature_id=FID[x], feature=NAME[x], role=role, A=objs['A setting'].est,
                                 B=objs['B setting x difficulty tertile'].est, C=objs['C setting x task'].est,
                                 A_minus_C=dA, lo=lo, hi=hi, B_minus_C=dB, B_lo=lob, B_hi=hib))
        print('levels', v, x, file=sys.stderr, flush=True)
LV = pd.DataFrame(lv_rows); LV.to_csv(f'{OUT}/matching_levels.csv', index=False)
CON = pd.DataFrame(con_rows); CON.to_csv(f'{OUT}/across_minus_within.csv', index=False)


# ------------------------------------------------------------------ 10.1 conditional logistic regression
def clogit_cells(d, x):
    z_raw = np.log1p(d[x].values.astype(float)); cells = []; ss = 0.0; dof = 0
    for _, g in d.groupby('cell', sort=False):
        yy = g.fail.values.astype(int); k = yy.sum()
        if k == 0 or k == len(yy): continue
        zc = z_raw[g.index.values] - z_raw[g.index.values].mean(); ss += (zc ** 2).sum(); dof += len(yy) - 1
        cells.append((zc, yy, g.task.values[0]))
    sd = np.sqrt(ss / dof) if dof else 1.0
    out = []
    for zc, yy, t in cells:
        z = zc / sd; k = yy.sum()
        subs = np.array([z[list(c)].sum() for c in itertools.combinations(range(len(z)), k)])
        out.append((z[yy == 1].sum(), subs, t))
    return out, sd


def clogit_fit(cells, wts):
    L = max(len(s) for _, s, _ in cells); S = np.full((len(cells), L), np.nan)
    for i, (_, s, _) in enumerate(cells): S[i, :len(s)] = s
    sF = np.array([c[0] for c in cells]); mask = ~np.isnan(S); S0 = np.where(mask, S, 0)
    beta = 0.0
    for _ in range(50):
        e = np.where(mask, np.exp(beta * S0 - np.nanmax(beta * S, 1, keepdims=True)), 0); pr = e / e.sum(1, keepdims=True)
        m1 = (pr * S0).sum(1); m2 = (pr * S0 ** 2).sum(1)
        g = (wts * (sF - m1)).sum(); h = -(wts * (m2 - m1 ** 2)).sum()
        if h == 0: break
        step = g / h; beta -= step
        if abs(step) < 1e-10: break
    return beta


cl_rows = []
for v in VERSIONS:
    for x in PRIMARY:
        d = sub(base[base.version == v], x); cells, sd = clogit_cells(d, x)
        tasks = np.array([c[2] for c in cells]); ut, tc = np.unique(tasks, return_inverse=True)
        b0 = clogit_fit(cells, np.ones(len(cells)))
        K = draw_K(len(ut), seed('clogit', v, x), 1000); bb = np.array([clogit_fit(cells, K[r][tc].astype(float)) for r in range(len(K))])
        lo, hi = ci(np.exp(bb))
        cl_rows.append(dict(version=v, feature=NAME[x], mixed_cells=len(cells), within_cell_sd_log=sd, beta=b0,
                            odds_ratio_per_sd=np.exp(b0), lo=lo, hi=hi))
CL = pd.DataFrame(cl_rows); CL.to_csv(f'{OUT}/conditional_logit.csv', index=False)


# ------------------------------------------------------------------ 10.2 held-out gain (chess fit_pred / oof, in numpy)
def fit_pred(Xtr, ytr, Xte, C=1.0):
    mu, sdv = Xtr.mean(0), Xtr.std(0); sdv[sdv < 1e-9] = 1; A = (Xtr - mu) / sdv; T = (Xte - mu) / sdv
    n1 = ytr.sum(); n0 = len(ytr) - n1; sw = np.where(ytr == 1, len(ytr) / (2 * n1), len(ytr) / (2 * n0))  # balanced
    def f(wb):
        w, b = wb[:-1], wb[-1]; z = A @ w + b; p = 1 / (1 + np.exp(-z))
        ll = sw * (np.logaddexp(0, z) - ytr * z); g = sw * (p - ytr)
        return C * ll.sum() + 0.5 * w @ w, np.append(C * (A.T @ g) + w, C * g.sum())
    r = minimize(f, np.zeros(A.shape[1] + 1), jac=True, method='L-BFGS-B', options={'maxiter': 2000})
    return 1 / (1 + np.exp(-(T @ r.x[:-1] + r.x[-1])))


def oof(X, y, g, reps=5, k=5):
    ug = np.unique(g); P = np.zeros(len(y))
    for r in range(reps):
        perm = np.random.default_rng(100 + r).permutation(len(ug)); fold = {gg: i % k for gg, i in zip(ug[perm], range(len(ug)))}
        f = np.array([fold[x] for x in g])
        for kk in range(k):
            tr, te = f != kk, f == kk
            P[te] += fit_pred(X[tr], y[tr], X[te])
    return P / reps


TR = ['elapsed_s', 'out_tok', 'tool_calls', 'n_agent_steps', 'max_gap_s']
hg_rows = []
for v in VERSIONS:
    d = base[(base.version == v)].dropna(subset=TR).reset_index(drop=True)
    dummies = pd.get_dummies(d.setting).values.astype(float)
    dl = np.log(np.clip(d.difficulty.values, 0.005, 0.995) / (1 - np.clip(d.difficulty.values, 0.005, 0.995)))
    Xb = np.column_stack([dummies, dl]); Xf = np.column_stack([Xb, np.log1p(d[TR].values.astype(float))])
    y = d.fail.values.astype(int); g = d.task.values
    Pb, Pf = oof(Xb, y, g), oof(Xf, y, g)
    ab, af = auc(Pb, y), auc(Pf, y)
    cl, n = codes(d.task); groups = [np.where(cl == k)[0] for k in range(n)]; rng = seed('heldout', v); bs = []
    for _ in range(200):
        idx = np.concatenate([groups[k] for k in rng.integers(0, n, n)]); bs.append((auc(Pb[idx], y[idx]), auc(Pf[idx], y[idx])))
    bs = np.array(bs); lo, hi = ci(bs[:, 1] - bs[:, 0])
    hg_rows.append(dict(version=v, trials=len(d), fails=int(y.sum()), oof_base=ab, oof_base_lo=ci(bs[:, 0])[0], oof_base_hi=ci(bs[:, 0])[1],
                        oof_full=af, gain=af - ab, gain_lo=lo, gain_hi=hi))
    print('heldout', v, round(ab, 4), round(af, 4), file=sys.stderr, flush=True)
HG = pd.DataFrame(hg_rows); HG.to_csv(f'{OUT}/heldout_gain.csv', index=False)

# ------------------------------------------------------------------ 10.3 to 10.6
ex_rows = []
for v in VERSIONS:
    bv = base[base.version == v]
    for x in PRIMARY:
        for grp, m in [('no reasoning (off/none/minimal)', bv.effort.isin(NO_REASONING)), ('reasoning', ~bv.effort.isin(NO_REASONING))]:
            r = within_row(bv[m], x, 'fail', f'{v} {grp}', perm=False); r.update(version=v, analysis='10.3 reasoning split', subset=grp); ex_rows.append(r)
        r = within_row(base, x, 'fail', 'both versions', perm=False) if v == VERSIONS[0] else None
        if r: r.update(version='both', analysis='10.5 pooled over versions', subset='strata within version'); ex_rows.append(r)
        # 10.6 sensitivity
        sx = raw[sens_exc_mask & (raw.version == v)].reset_index(drop=True)
        r = within_row(sx, x, 'fail', f'{v} exc', perm=False); r.update(version=v, analysis='10.6 sensitivity', subset='(i) timeouts and crashes kept'); ex_rows.append(r)
        r = within_row(bv, x, 'fail50', f'{v} f50', perm=False); r.update(version=v, analysis='10.6 sensitivity', subset='(ii) fail = reward < 0.5'); ex_rows.append(r)
        r = within_row(bv, x, 'fail', f'{v} setclus', cluster='setting', perm=False); r.update(version=v, analysis='10.6 sensitivity', subset='(iii) bootstrap over settings'); ex_rows.append(r)
        full3 = bv.groupby('cell').trial.transform('count') == 3
        r = within_row(bv[full3], x, 'fail', f'{v} k3', perm=False); r.update(version=v, analysis='10.6 sensitivity', subset='(iv) cells with all 3 attempts'); ex_rows.append(r)
EX = pd.DataFrame(ex_rows); EX.to_csv(f'{OUT}/secondary_and_sensitivity.csv', index=False)

ps_rows = []
for v in VERSIONS:
    bv = base[base.version == v]
    for s, g in bv.groupby('setting'):
        r0 = dict(version=v, setting=s.split('|', 1)[1], trials=len(g), fail_rate=g.fail.mean())
        for x in PRIMARY:
            r = within_row(g, x, 'fail', f'{s}', perm=False)
            r0.update({f'{x}_mixed_cells': r['mixed_cells'], f'{x}_auc': r['auc'], f'{x}_lo': r['lo'], f'{x}_hi': r['hi']})
        ps_rows.append(r0)
PS = pd.DataFrame(ps_rows); PS.to_csv(f'{OUT}/per_setting.csv', index=False)

# ------------------------------------------------------------------ markdown
md = []
def W(s=''): md.append(s)
def f3(a, lo, hi): return '-' if pd.isna(a) else (f'{a:.3f} [{lo:.3f}, {hi:.3f}]' if not pd.isna(lo) else f'{a:.3f}')
def pf(p): return '-' if pd.isna(p) else (f'{p:.4f}' if p >= 0.0001 else '< 0.0001')

W('# o11y-bench within-task test: tables\n')
W(f'Generated by `code/analysis.py`. Bootstrap: {B} reps over whole tasks unless stated; permutation: {NPERM} within-cell relabellings. '
  'AUC > 0.5 means failed attempts have larger values. Fail = reward < 1.\n')
W('```'); W(json.dumps(summary, indent=1)); W('```\n')
W('## Primary and secondary: within-task AUC (level C, strata = setting x task)\n')
W('| Version | Id | Feature | Role | trials | mixed cells | pairs | AUC [95% CI] | p (perm) | p adjusted | method | signal (adjusted p < 0.05) | direction | upper < 0.55 | upper < 0.57 |')
W('|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|')
for _, r in WT.iterrows():
    W(f"| {r.version} | {r.feature_id} | {r.feature} | {r.role} | {r.trials} | {r.mixed_cells} | {r.pairs} | {f3(r.auc, r.lo, r.hi)} | {pf(r.p_perm)} | {pf(r.p_adj)} | {r.adj_method} | {'yes' if r.signal_present else 'no'} | {r.direction} | {'yes' if r['upper_below_0.55'] else 'no'} | {'yes' if r['upper_below_0.57'] else 'no'} |")
W('\n## Not pre-registered: the primary intervals with a resampled task\'s copies kept as separate strata\n')
W('| Version | Feature | AUC | pre-registered interval (copies pooled, chess) | SE | copies kept apart | SE |'); W('|---|---|---|---|---|---|---|')
for _, r in NT.iterrows(): W(f'| {r.version} | {r.feature} | {r.auc:.3f} | [{r.lo_prereg:.3f}, {r.hi_prereg:.3f}] | {r.se_prereg:.3f} | [{r.lo_copies_apart:.3f}, {r.hi_copies_apart:.3f}] | {r.se_copies_apart:.3f} |')
W('\n## Matching levels: across tasks (A), difficulty thirds (B), within task (C)\n')
W('| Version | Id | Feature | Level | trials | fails | AUC [95% CI] |'); W('|---|---|---|---|---|---|---|')
for _, r in LV.iterrows(): W(f'| {r.version} | {r.feature_id} | {r.feature} | {r.level} | {r.trials} | {r.fails} | {f3(r.auc, r.lo, r.hi)} |')
W('\n## Contrast: across tasks minus within task (paired task bootstrap)\n')
W('| Version | Id | Feature | A | B | C | A - C [95% CI] | B - C [95% CI] |'); W('|---|---|---|---|---|---|---|---|')
for _, r in CON.iterrows(): W(f'| {r.version} | {r.feature_id} | {r.feature} | {r.A:.3f} | {r.B:.3f} | {r.C:.3f} | {f3(r.A_minus_C, r.lo, r.hi)} | {f3(r.B_minus_C, r.B_lo, r.B_hi)} |')
W('\n## Conditional logistic regression, cell fixed effects (odds ratio per within-cell SD of log(1 + x))\n')
W('| Version | Feature | mixed cells | within-cell SD of log | OR [95% CI] |'); W('|---|---|---|---|---|')
for _, r in CL.iterrows(): W(f'| {r.version} | {r.feature} | {r.mixed_cells} | {r.within_cell_sd_log:.3f} | {f3(r.odds_ratio_per_sd, r.lo, r.hi)} |')
W('\n## Held-out gain of the trace over setting + task difficulty (5-fold grouped by task, 5 repeats)\n')
W('| Version | trials | fails | OOF AUC base [95% CI] | OOF AUC base + trace | gain [95% CI] |'); W('|---|---|---|---|---|---|')
for _, r in HG.iterrows(): W(f'| {r.version} | {r.trials} | {r.fails} | {f3(r.oof_base, r.oof_base_lo, r.oof_base_hi)} | {r.oof_full:.3f} | {r.gain:+.3f} [{r.gain_lo:+.3f}, {r.gain_hi:+.3f}] |')
W('\n## Secondary analyses and sensitivity (within-task AUC)\n')
W('| Analysis | Version | Subset | Feature | trials | mixed cells | AUC [95% CI] |'); W('|---|---|---|---|---|---|---|')
for _, r in EX.iterrows(): W(f'| {r.analysis} | {r.version} | {r.subset} | {r.feature} | {r.trials} | {r.mixed_cells} | {f3(r.auc, r.lo, r.hi)} |')
W('\n## Per setting (descriptive only)\n')
W('| Version | Setting | trials | fail rate | mixed cells | elapsed AUC [95% CI] | output tokens AUC [95% CI] |'); W('|---|---|---|---|---|---|---|')
for _, r in PS.iterrows():
    W(f"| {r.version} | {r.setting} | {r.trials} | {r.fail_rate:.1%} | {r.elapsed_s_mixed_cells} | {f3(r.elapsed_s_auc, r.elapsed_s_lo, r.elapsed_s_hi)} | {f3(r.out_tok_auc, r.out_tok_lo, r.out_tok_hi)} |")
open(f'{OUT}/tables.md', 'w').write('\n'.join(md) + '\n')
print('done', file=sys.stderr)

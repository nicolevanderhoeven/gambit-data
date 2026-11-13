"""Blunder prediction with and without Stockfish position difficulty. Run in the og-difficulty-sf container.
usage: analysis.py difficulty_table.csv outdir [boot_reps]"""
import json, sys, math, zlib, warnings
import numpy as np, pandas as pd
from scipy.stats import rankdata, spearmanr, chi2
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
warnings.filterwarnings('ignore')
R = '/data'
MODELS = {'claude-haiku-4-5': 'og-real-runs/claude-haiku-4-5', 'gpt-5.4-mini': 'og-real-runs/gpt-5.4-mini',
          'claude-sonnet-5-5': 'og-real-runs/claude-sonnet-5-5', 'claude-haiku-5-5': 'og-real-runs/claude-haiku-5-5',
          'qwen3-14b-awq': 'og-qwen-runs/qwen3-14b-awq'}
TABLE, OUT = sys.argv[1], sys.argv[2]
BOOT = int(sys.argv[3]) if len(sys.argv) > 3 else 200
rng = np.random.default_rng(2026)
diff = pd.read_csv(TABLE).set_index('fen')

POS = ['move_number', 'log_legal', 'in_check', 'material_balance']
TRACE = ['log_latency', 'log_in_tok', 'log_out_tok', 'chat_calls', 'tool_calls', 'illegal_attempts', 'finish_length', 'fallback']
# difficulty features (position-only, from Stockfish). Primary three: n_near_50, wc_swing_8_14, frac_blunder_moves.
DIFF = ['log_n_near_50', 'log_gap', 'wc_swing_8_14', 'wc_swing_4_14', 'best_changed_8_14', 'best_changed_4_14',
        'frac_blunder_moves', 'frac_ok_wc10', 'abs_eval']
DIFF_NOEVAL = [d for d in DIFF if d != 'abs_eval']

def load(m):
    df = pd.DataFrame([json.loads(l) for l in open(f'{R}/{MODELS[m]}/data/moves.jsonl')])
    df['model_key'] = m
    df = df[df.eval_before_cp.abs() <= 400].copy()
    n0 = len(df)
    df = df.join(diff, on='fen_before', how='inner', rsuffix='_d')
    df.attrs['dropped'] = n0 - len(df)
    df['y'] = (df['class'] == 'blunder').astype(float)
    df['log_legal'] = np.log1p(df.legal_move_count)
    df['in_check'] = df.in_check.astype(float)
    df['log_latency'] = np.log1p(df.latency_ms); df['log_in_tok'] = np.log1p(df.input_tokens); df['log_out_tok'] = np.log1p(df.output_tokens)
    df['finish_length'] = df.finish_length.astype(float); df['fallback'] = df.fallback.astype(float)
    df['log_n_near_50'] = np.log(df.n_near_50); df['log_gap'] = np.log1p(df.gap_top2_cp)
    df['abs_eval'] = df.eval_before_cp.abs()/100
    return df.reset_index(drop=True)

def auc(x, y):
    n1 = y.sum(); n0 = len(y)-n1
    if n1 == 0 or n0 == 0: return np.nan
    r = rankdata(x); return (r[y == 1].sum()-n1*(n1+1)/2)/(n1*n0)

def pooled(x, y, s, idx, minn=5):
    num = den = tot = 0.0
    for v in np.unique(s[idx]):
        j = idx[s[idx] == v]; n1 = y[j].sum(); n0 = len(j)-n1
        tot += n1*n0
        if n1 < minn or n0 < minn: continue
        w = n1*n0; num += auc(x[j], y[j])*w; den += w
    return (num/den if den else np.nan), (den/tot if tot else np.nan)

def game_groups(df):
    g = df.game_id.values; u, inv = np.unique(g, return_inverse=True)
    return [np.where(inv == k)[0] for k in range(len(u))]

def boot_ci(groups, fn, B=BOOT):
    out = []
    for _ in range(B):
        s = rng.integers(0, len(groups), len(groups)); out.append(fn(np.concatenate([groups[k] for k in s])))
    out = np.array(out, float); return np.nanpercentile(out, [2.5, 97.5])

def qbin(v, q):
    e = np.unique(np.quantile(v, np.linspace(0, 1, q+1)[1:-1])); return np.searchsorted(e, v, side='right')

FINE = [(i, i) for i in range(1, 13)]+[(13, 20), (21, 40), (41, 999)]
COARSE = [(1, 4), (5, 8), (9, 12), (13, 20), (21, 40), (41, 999)]
MED = [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 12), (13, 16), (17, 20), (21, 30), (31, 40), (41, 999)]
def mbin(mn, bins):
    out = np.zeros(len(mn), int)
    for k, (lo, hi) in enumerate(bins): out[(mn >= lo) & (mn <= hi)] = k
    return out

def design(df, cols):
    return df[cols].values.astype(float)

def fit_pred(Xtr, ytr, Xte, C=1.0):
    mu, sd = Xtr.mean(0), Xtr.std(0); sd[sd < 1e-9] = 1
    m = LogisticRegression(C=C, class_weight='balanced', max_iter=2000).fit((Xtr-mu)/sd, ytr)
    return m.predict_proba((Xte-mu)/sd)[:, 1]

def oof(df, cols, reps=5, k=5, C=1.0):
    """Grouped (by game) k-fold out-of-fold predictions, averaged over `reps` random game->fold assignments."""
    X = design(df, cols); y = df.y.values; g = df.game_id.values
    ug = np.unique(g); P = np.zeros(len(df))
    for r in range(reps):
        perm = np.random.default_rng(100+r).permutation(len(ug)); fold = {gg: i % k for gg, i in zip(ug[perm], range(len(ug)))}
        f = np.array([fold[x] for x in g])
        for kk in range(k):
            tr, te = f != kk, f == kk
            P[te] += fit_pred(X[tr], y[tr], X[te], C)
    return P/reps

def lrt(df, base, extra):
    """Likelihood-ratio test of adding `extra` columns to `base` (unpenalised, in-sample)."""
    y = df.y.values
    def ll(cols):
        X = design(df, cols); mu, sd = X.mean(0), X.std(0); sd[sd < 1e-9] = 1; X = (X-mu)/sd
        m = LogisticRegression(penalty=None, max_iter=5000).fit(X, y); p = np.clip(m.predict_proba(X)[:, 1], 1e-12, 1-1e-12)
        return (y*np.log(p)+(1-y)*np.log(1-p)).sum()
    extra = [c for c in extra if df[c].std() > 0]
    d = 2*(ll(base+extra)-ll(base)); return d, len(extra), chi2.sf(d, len(extra))

def logit_or(X, y, j, it=30, l2=1e-3):
    X = np.c_[np.ones(len(X)), X]; b = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1/(1+np.exp(-np.clip(X@b, -30, 30))); W = p*(1-p)+1e-9
        b = b+np.linalg.solve(X.T@(X*W[:, None])+l2*np.eye(len(b)), X.T@(y-p)-l2*b)
    return np.exp(b[j+1])

def zs(a): return (a-a.mean(0))/np.where(a.std(0) < 1e-9, 1, a.std(0))

md = []   # markdown accumulator
def P(s=''): md.append(s); print(s, flush=True)
res = {}
for m in MODELS:
    df = load(m); res[m] = df
    P(f'<!-- {m}: {len(df)} contested moves joined to difficulty, {df.attrs["dropped"]} without a difficulty row -->')

# ---------------------------------------------------------------- 0. sanity
P('## A. Sanity checks\n')
P('| Model | contested moves | blunders | moves w/o difficulty row | corr(my d14, grader eval_before) | within 25 cp |')
P('|---|---|---|---|---|---|')
for m, df in res.items():
    c = np.corrcoef(df.d14_cp, df.eval_before_cp)[0, 1]; w = (np.abs(df.d14_cp-df.eval_before_cp) <= 25).mean()
    P(f'| {m} | {len(df)} | {int(df.y.sum())} | {df.attrs["dropped"]} | {c:.3f} | {w*100:.0f}% |')

# ---------------------------------------------------------------- 1. does difficulty relate to blunders and to trace?
P('\n## B. Is difficulty related to blunders, and to the traces?\n')
P('Blunder rate by difficulty quintile (1 = easiest). Difficulty index = within-model out-of-fold predicted blunder risk from the Stockfish difficulty features alone (cross-fitted by game).\n')
P('| Model | Q1 | Q2 | Q3 | Q4 | Q5 | AUC of index alone | AUC n_near_50 (fewer=harder, sign flipped) | AUC wc_swing_8_14 | AUC frac_blunder_moves |')
P('|---|---|---|---|---|---|---|---|---|---|')
for m, df in res.items():
    df['dindex'] = oof(df, DIFF); df['dindex_noeval'] = oof(df, DIFF_NOEVAL)
    q = qbin(df.dindex.values, 5); rates = [df.y.values[q == k].mean()*100 for k in range(5)]
    y = df.y.values
    P(f'| {m} | '+' | '.join(f'{r:.1f}%' for r in rates)+f' | {auc(df.dindex.values, y):.3f} | {auc(-df.n_near_50.values.astype(float), y):.3f} | {auc(df.wc_swing_8_14.values, y):.3f} | {auc(df.frac_blunder_moves.values, y):.3f} |')
P('\nSpearman correlation between difficulty and the traces (contested moves): does the model spend longer on harder positions?\n')
P('| Model | latency vs index | out-tokens vs index | latency vs n_near_50 | latency vs wc_swing_8_14 | latency vs frac_blunder_moves | latency vs move_number |')
P('|---|---|---|---|---|---|---|')
for m, df in res.items():
    f = lambda a, b: spearmanr(df[a], df[b])[0]
    P(f'| {m} | {f("log_latency","dindex"):+.2f} | {f("log_out_tok","dindex"):+.2f} | {f("log_latency","n_near_50"):+.2f} | {f("log_latency","wc_swing_8_14"):+.2f} | {f("log_latency","frac_blunder_moves"):+.2f} | {f("log_latency","move_number"):+.2f} |')

# ---------------------------------------------------------------- 2. stratified AUC
def strat_tables(featcols, title):
    P(f'\n### {title}\n')
    P('Pooled within-stratum AUC (weighted by blunder x non-blunder pairs per stratum), 95% CI from a bootstrap over games. `cov` = share of within-stratum pairs in strata with at least 5 blunders and 5 non-blunders.\n')
    names = ['move number only (fine, as the real-1 report)', 'move number only (11 bins)', '11 move bins x n_near_50 (1 / 2-3 / 4+)', '11 move bins x wc_swing_8_14 (tertiles)', '11 move bins x frac_blunder_moves (tertiles)', '11 move bins x difficulty index (tertiles)', '11 move bins x difficulty index w/o eval (tertiles)', '6 coarse move bins x difficulty index (quintiles)']
    P('| Strata | '+' | '.join(res)+' |'); P('|---|'+'---|'*len(res))
    store = {}
    for m, df in res.items():
        mn = df.move_number.values; y = df.y.values; cf = mbin(mn, COARSE); ff = mbin(mn, FINE); mm = mbin(mn, MED)
        nn = df.n_near_50.values; nb = np.where(nn >= 4, 2, np.where(nn >= 2, 1, 0))
        S = [ff, mm, mm*100+nb, mm*100+qbin(df.wc_swing_8_14.values, 3), mm*100+qbin(df.frac_blunder_moves.values, 3),
             mm*100+qbin(df.dindex.values, 3), mm*100+qbin(df.dindex_noeval.values, 3), cf*100+qbin(df.dindex.values, 5)]
        groups = game_groups(df); store[m] = {}
        for fc in featcols:
            x = df[fc].values
            for si, s in enumerate(S):
                a, cov = pooled(x, y, s, np.arange(len(df)))
                lo, hi = boot_ci(groups, lambda ix: pooled(x, y, s, ix)[0])
                store[m][(fc, si)] = (a, lo, hi, cov)
    for fc in featcols:
        P(f'\n**{fc}**\n'); P('| Strata | '+' | '.join(res)+' |'); P('|---|'+'---|'*len(res))
        for si, nm in enumerate(names):
            P(f'| {nm} | '+' | '.join(f'{store[m][(fc,si)][0]:.3f} [{store[m][(fc,si)][1]:.3f}, {store[m][(fc,si)][2]:.3f}] cov {store[m][(fc,si)][3]*100:.0f}%' for m in res)+' |')
    return store
P('\n## C. Stratified AUC (matched on move number and on difficulty)')
strat = strat_tables(['log_latency', 'log_out_tok'], 'Latency and output tokens')
rows = []
for m in res:
    for (fc, si), v in strat[m].items(): rows.append(dict(model=m, feature=fc, strata_variant=si, auc=v[0], ci_lo=v[1], ci_hi=v[2], coverage=v[3]))
pd.DataFrame(rows).to_csv(f'{OUT}/stratified_auc.csv', index=False)

# residualised latency: slowness beyond what position+difficulty predict
P('\n### Latency residual: slowdown beyond what the position and its difficulty explain\n')
P('log-latency regressed (OLS, per model) on move number (spline-ish: move, move^2, log move), the position features and all difficulty features; the residual\'s AUC, matched on the 11 move-number bins. 0.5 = the residual says nothing about blunders.\n')
P('| Model | residual AUC (11 move bins) | raw latency AUC (same strata) |'); P('|---|---|---|')
for m, df in res.items():
    mn = df.move_number.values.astype(float)
    Xr = np.c_[np.ones(len(df)), mn, mn**2, np.log(mn), zs(design(df, POS[1:]+DIFF))]
    for tgt in ['log_latency']:
        b = np.linalg.lstsq(Xr, df[tgt].values, rcond=None)[0]; df['res_'+tgt] = df[tgt].values-Xr@b
    y = df.y.values; cf = mbin(df.move_number.values, MED); groups = game_groups(df)
    a, _ = pooled(df.res_log_latency.values, y, cf, np.arange(len(df))); lo, hi = boot_ci(groups, lambda ix: pooled(df.res_log_latency.values, y, cf, ix)[0])
    a2, _ = pooled(df.log_latency.values, y, cf, np.arange(len(df)))
    P(f'| {m} | {a:.3f} [{lo:.3f}, {hi:.3f}] | {a2:.3f} |')

# ---------------------------------------------------------------- 3. logistic with/without difficulty
P('\n## D. Logistic models, with and without difficulty (grouped 5-fold out-of-fold AUC, 5 repeats; CI = bootstrap over games)\n')
SPEC = {'A position': POS, 'B position+difficulty': POS+DIFF, 'C position+trace': POS+TRACE, 'D position+difficulty+trace': POS+DIFF+TRACE,
        'E difficulty only': DIFF, 'F trace only': TRACE}
P('| Model | '+' | '.join(SPEC)+' |'); P('|---|'+'---|'*len(SPEC))
oofp = {}; summ = []
for m, df in res.items():
    y = df.y.values; groups = game_groups(df); oofp[m] = {}
    cols = []
    for nm, c in SPEC.items():
        cc = [x for x in c if df[x].std() > 0]; oofp[m][nm] = oof(df, cc)
        a = auc(oofp[m][nm], y); lo, hi = boot_ci(groups, lambda ix: auc(oofp[m][nm][ix], y[ix])); cols.append(f'{a:.3f} [{lo:.3f}, {hi:.3f}]')
    P(f'| {m} | '+' | '.join(cols)+' |')
P('\nTrace signal added on top of each baseline (difference in out-of-fold AUC; paired bootstrap over games):\n')
P('| Model | trace added to position (C-A) | trace added to position+difficulty (D-B) | share surviving (D-B)/(C-A) | difficulty added to position (B-A) | difficulty added to position+trace (D-C) |'); P('|---|---|---|---|---|---|')
LR = []
for m, df in res.items():
    y = df.y.values; groups = game_groups(df); o = oofp[m]
    def d(a, b): return lambda ix: auc(o[a][ix], y[ix])-auc(o[b][ix], y[ix])
    def shr(ix):
        ca = auc(o['C position+trace'][ix], y[ix])-auc(o['A position'][ix], y[ix]); db = auc(o['D position+difficulty+trace'][ix], y[ix])-auc(o['B position+difficulty'][ix], y[ix])
        return db/ca if ca > 0.005 else np.nan
    full = np.arange(len(df)); cells = []
    for a, b in [('C position+trace', 'A position'), ('D position+difficulty+trace', 'B position+difficulty')]:
        f = d(a, b); lo, hi = boot_ci(groups, f); cells.append(f'{f(full):+.3f} [{lo:+.3f}, {hi:+.3f}]')
    s = shr(full); slo, shi = boot_ci(groups, shr); cells.append(f'{s*100:.0f}% [{slo*100:.0f}, {shi*100:.0f}]' if not np.isnan(s) else 'n/a (no baseline gain)')
    for a, b in [('B position+difficulty', 'A position'), ('D position+difficulty+trace', 'C position+trace')]:
        f = d(a, b); lo, hi = boot_ci(groups, f); cells.append(f'{f(full):+.3f} [{lo:+.3f}, {hi:+.3f}]')
    P(f'| {m} | '+' | '.join(cells)+' |')
    summ.append(dict(model=m, **{k: auc(v, y) for k, v in o.items()}))
    dd, df_, p = lrt(df, POS+DIFF, TRACE); d0, df0, p0 = lrt(df, POS, TRACE)
    LR.append((m, d0, df0, p0, dd, df_, p))
pd.DataFrame(summ).to_csv(f'{OUT}/logistic_oof_auc.csv', index=False)
P('\nLikelihood-ratio test for the trace block (unpenalised, in-sample, df = non-constant trace features):\n')
P('| Model | trace added to position: LR chi2 (df), p | trace added to position+difficulty: LR chi2 (df), p |'); P('|---|---|---|')
for m, d0, df0, p0, dd, df_, p in LR: P(f'| {m} | {d0:.1f} ({df0}), p={p0:.2g} | {dd:.1f} ({df_}), p={p:.2g} |')

# repo-style fixed split (FNV-1a of the game id, TestFrac 0.3) for comparability with the real-1 report
def fnv32(s):
    h = 2166136261
    for b in s.encode(): h = ((h ^ b)*16777619) & 0xffffffff
    return h
P('\n### D2. Same models on the repo\'s own train/test split (FNV-1a game-id hash, 30% of games held out), as in `gambit analyze`\n')
P('| Model | test games | A position | B +difficulty | C +trace | D +difficulty+trace |'); P('|---|---|---|---|---|---|')
for m, df in res.items():
    test = np.array([(fnv32(g) % 1000)/1000 < 0.3 for g in df.game_id]); y = df.y.values; groups = game_groups(df.loc[test].reset_index(drop=True))
    cells = []
    for nm in ['A position', 'B position+difficulty', 'C position+trace', 'D position+difficulty+trace']:
        cc = [x for x in SPEC[nm] if df[x].std() > 0]; p = fit_pred(design(df[~test], cc), y[~test], design(df[test], cc))
        yt = y[test]; lo, hi = boot_ci(groups, lambda ix: auc(p[ix], yt[ix])); cells.append(f'{auc(p, yt):.3f} [{lo:.3f}, {hi:.3f}]')
    P(f'| {m} | {len(set(df.game_id[test]))} | '+' | '.join(cells)+' |')

# ---------------------------------------------------------------- 4. adjusted odds ratios
P('\n## E. Adjusted odds ratio of a blunder per 1 SD of log latency / log output tokens\n')
P('Controls: move number, log legal moves, check, material (as in the real-1 report), versus the same plus all difficulty features. Contested positions.\n')
P('| Model | feature | OR (real-1 controls) | OR (+ difficulty controls) |'); P('|---|---|---|---|')
for m, df in res.items():
    y = df.y.values; groups = game_groups(df)
    for fc in ['log_latency', 'log_out_tok']:
        def orr(ix, extra):
            d = df.iloc[ix]; X = np.c_[zs(d[[fc]].values), zs(design(d, POS+extra))]; return logit_or(X, d.y.values, 0)
        full = np.arange(len(df)); c = []
        for extra in ([], DIFF):
            o = orr(full, extra); lo, hi = boot_ci(groups, lambda ix: orr(ix, extra), B=min(BOOT, 100)); c.append(f'{o:.2f} [{lo:.2f}, {hi:.2f}]')
        P(f'| {m} | {fc} | {c[0]} | {c[1]} |')

# ---------------------------------------------------------------- F. where does the signal live?
P('\n## F. Does the trace signal live in the hard positions only?\n')
P('Latency / output-token AUC matched on the 11 move-number bins, computed separately within difficulty-index tertiles (1 = easiest third, 3 = hardest third). Bootstrap over games.\n')
P('| Model | feature | easy (T1) | medium (T2) | hard (T3) | blunder rate T1 / T2 / T3 |'); P('|---|---|---|---|---|---|')
for m, df in res.items():
    y = df.y.values; mm = mbin(df.move_number.values, MED); t = qbin(df.dindex.values, 3); groups = game_groups(df)
    for fc in ['log_latency', 'log_out_tok']:
        x = df[fc].values; c = []
        for k in range(3):
            sel = np.where(t == k)[0]
            f = lambda ix, sel=sel: pooled(x, y, mm, ix[np.isin(ix, sel)])[0]
            a = f(np.arange(len(df))); lo, hi = boot_ci(groups, f, B=min(BOOT, 100)); c.append(f'{a:.3f} [{lo:.3f}, {hi:.3f}]')
        P(f'| {m} | {fc} | '+' | '.join(c)+' | '+' / '.join(f'{y[t==k].mean()*100:.1f}%' for k in range(3))+' |')
open(f'{OUT}/analysis_tables.md', 'w').write('\n'.join(md)+'\n')

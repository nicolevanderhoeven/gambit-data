"""Kaggle Game Arena replication of the OG matched-AUC test: does latency (or reasoning tokens, or time to first token)
predict a blunder once move number and position difficulty are matched?

usage: analysis.py graded_moves.jsonl.gz difficulty_table.csv og_run_overall.csv outdir [boot_reps]

Same definitions as OG (og-runs-difficulty-tab/code/analysis3.py, og-difficulty/code/analysis.py):
- contested move: |eval before| <= 400 cp at depth 14; blunder: win-chance drop >= 0.3 (Lichess scale, OG grader);
- difficulty index: per model, out-of-fold logistic blunder risk from the nine Stockfish measures (5-fold grouped by
  game, 5 repeats, same seeds); also an engine-only score not fitted on labels (mean percentile rank of
  frac_blunder_moves, -n_safe_wc30, wc_swing_8_14, -frac_ok_wc10), as in the paper scout;
- matched AUC: pooled within-stratum AUC, weighted by blunder x non-blunder pairs, strata with < 5 of either class
  dropped; strata = 11 move-number bins (m11) and 11 bins x difficulty tertiles (m11xdiff / m11xeng);
- 95% CI: bootstrap over whole games (episodes), B reps;
- held-out gain: grouped 5-fold OOF AUC of position+difficulty+trace minus position+difficulty, paired bootstrap.
Only moves with Kaggle call telemetry (call_details) are used. Models with < MIN_BLUNDERS contested blunders are
reported but left out of the pooled estimate.
"""
import sys, gzip, json, warnings, zlib, multiprocessing as mp
import numpy as np, pandas as pd
from scipy.stats import rankdata, spearmanr
from sklearn.linear_model import LogisticRegression
warnings.filterwarnings('ignore')
MOVES, TABLE, OGRUNS, OUT = sys.argv[1:5]
BOOT = int(sys.argv[5]) if len(sys.argv) > 5 else 200
MIN_BLUNDERS = 30
VAL = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
POS = ['move_number', 'log_legal', 'in_check', 'material_balance']
DIFF = ['log_n_near_50', 'log_gap', 'wc_swing_8_14', 'wc_swing_4_14', 'best_changed_8_14', 'best_changed_4_14',
        'frac_blunder_moves', 'frac_ok_wc10', 'abs_eval']
TRACE = ['log_latency', 'log_ttft', 'log_out_tok', 'log_reason', 'log_in_tok', 'n_calls', 'finish_length']
SIGS = [('log_latency', 'latency'), ('log_reason', 'reasoning tokens'), ('log_out_tok', 'output tokens'), ('log_ttft', 'time to first token'), ('n_calls', 'number of calls')]
# Kaggle agent name -> OG run keys (run_overall.csv) for the comparison table
OGMAP = {'Claude Sonnet 5.5': ['r1-sonnet55', 'r3-sonnet'], 'Claude Haiku 5.5': ['r1-haiku55', 'r2-haiku55', 'r3-haiku-low', 'r3-haiku-high'],
         'Claude Opus 5.5': ['r3-opus'], 'GPT-5.4 mini': ['r1-gpt54', 'r2-gpt54'], 'GPT-6 Luna': ['r3-luna-low', 'r3-luna-med', 'r3-luna-high']}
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

# ------------------------------------------------------------------ load
diff = pd.read_csv(TABLE).drop_duplicates('fen').set_index('fen')
rows = [json.loads(l) for l in gzip.open(MOVES, 'rt')]
allm = pd.DataFrame(rows)
summary = {'moves_graded': len(allm), 'moves_with_calls': int(allm.has_calls.sum())}
df = allm[allm.has_calls & (allm.eval_before_cp.abs() <= 400)].copy()
summary['contested_with_calls'] = len(df)
n0 = len(df); df = df.join(diff, on='fen_before', how='inner', rsuffix='_d'); summary['contested_without_difficulty_row'] = n0 - len(df)
df['game_id'] = df.episode_id.astype(str)
df['y'] = (df['class'] == 'blunder').astype(float)
df['log_legal'] = np.log1p(df.legal_move_count); df['in_check'] = df.in_check.astype(float)
df['material_balance'] = df.fen_before.map(material)
df['log_latency'] = np.log1p(df.latency_s * 1000); df['log_ttft'] = np.log1p(df.ttft_s.fillna(df.latency_s) * 1000)
df['log_out_tok'] = np.log1p(df.gen_tokens); df['log_reason'] = np.log1p(df.reasoning_tokens); df['log_in_tok'] = np.log1p(df.prompt_tokens)
df['finish_length'] = df.finish_length.astype(float); df['n_calls'] = df.n_calls.astype(float)
df['log_n_near_50'] = np.log(df.n_near_50); df['log_gap'] = np.log1p(df.gap_top2_cp); df['abs_eval'] = df.eval_before_cp.abs() / 100
# engine-only difficulty, not fitted on labels (computed over all contested positions)
pr = lambda v: rankdata(v) / len(v)
df['eng'] = (pr(df.frac_blunder_moves) + pr(-df.n_safe_wc30) + pr(df.wc_swing_8_14) + pr(-df.frac_ok_wc10)) / 4
df = df.reset_index(drop=True)

# ------------------------------------------------------------------ per model
def per_model(agent):
    rng = np.random.default_rng(zlib.crc32(agent.encode()))
    d = df[df.agent == agent].reset_index(drop=True); y = d.y.values; nb = int(y.sum())
    r = dict(agent=agent, models=';'.join(sorted(set(d.call_model.dropna()))), games=d.game_id.nunique(), contested=len(d), blunders=nb, rate=y.mean(),
             med_latency_s=float(d.latency_s.median()), med_reason=float(d.reasoning_tokens.median()), share_reason=float((d.reasoning_tokens > 0).mean()))
    if nb < 10 or len(d) - nb < 10: return r, None
    d['dindex'] = oof(d, DIFF); r['dindex_auc'] = auc(d.dindex.values, y); r['eng_auc'] = auc(d.eng.values, y)
    mm = mbin(d.move_number.values); S = {'m11': mm, 'm11xdiff': mm * 100 + qbin(d.dindex.values, 3), 'm11xeng': mm * 100 + qbin(d.eng.values, 3)}
    groups = game_groups(d.game_id.values); full = np.arange(len(d))
    for fc, _ in SIGS:
        x = d[fc].values
        if np.nanstd(x) < 1e-9: continue
        srng = np.random.default_rng(zlib.crc32((agent + '|n_calls').encode())) if fc == 'n_calls' else rng
        for nm, s in S.items():
            f = lambda ix, x=x, s=s: pooled(x, y, s, ix)[0]
            a, cov = pooled(x, y, s, full); r[f'{fc}_{nm}'] = a; r[f'{fc}_{nm}_cov'] = cov
            r[f'{fc}_{nm}_lo'], r[f'{fc}_{nm}_hi'] = boot(groups, f, srng) if not np.isnan(a) else (np.nan, np.nan)
        r[f'rho_{fc}_diff'] = spearmanr(d[fc], d.dindex)[0]
    if nb >= MIN_BLUNDERS:
        pb = oof(d, POS + DIFF); pd_ = oof(d, POS + DIFF + TRACE)
        g = lambda ix: auc(pd_[ix], y[ix]) - auc(pb[ix], y[ix])
        r['oof_pos_diff'] = auc(pb, y); r['oof_pos_diff_trace'] = auc(pd_, y); r['oof_gain'] = g(full); r['oof_gain_lo'], r['oof_gain_hi'] = boot(groups, g, rng)
    print(f"{agent}: {len(d)} contested, {nb} blunders, latency m11xdiff {r.get('log_latency_m11xdiff', np.nan):.3f}", flush=True)
    return r, d[['agent', 'game_id', 'y', 'move_number', 'dindex', 'eng', 'reasoning_tokens'] + [c for c, _ in SIGS]]
agents = sorted(df.agent.unique(), key=lambda a: -(df.agent == a).sum())
with mp.get_context('fork').Pool(min(len(agents), mp.cpu_count())) as pool: res = pool.map(per_model, agents, chunksize=1)
out = [r for r, _ in res]; per = {r['agent']: d for r, d in res if d is not None}
R = pd.DataFrame(out).sort_values('blunders', ascending=False); R.to_csv(f'{OUT}/kaggle_per_model.csv', index=False)

# ------------------------------------------------------------------ pooled across models (strata within model)
keep = [a for a, d in per.items() if d.y.sum() >= MIN_BLUNDERS]
pooled_rows = []
if keep:
    A = pd.concat([per[a].assign(_m=i) for i, a in enumerate(keep)], ignore_index=True)
    y = A.y.values; mm = mbin(A.move_number.values)
    tert = np.zeros(len(A), int); terte = np.zeros(len(A), int)
    for i in range(len(keep)):
        j = A._m.values == i; tert[j] = qbin(A.dindex.values[j], 3); terte[j] = qbin(A.eng.values[j], 3)
    S = {'m11': A._m.values * 10000 + mm, 'm11xdiff': A._m.values * 10000 + mm * 100 + tert, 'm11xeng': A._m.values * 10000 + mm * 100 + terte}
    groups = game_groups(A.game_id.values); full = np.arange(len(A))
    SUBS = {'all models': np.ones(len(A), bool), 'reasoning share > 50%': A.agent.map(lambda a: (per[a].reasoning_tokens > 0).mean() > 0.5).values}
    def pooled_job(job):
        subset, fc, nm = job; sel = SUBS[subset]; s = S[nm]; x = A[fc].values; idx_sel = np.where(sel)[0]
        rng = np.random.default_rng(zlib.crc32(repr(job).encode()))
        f = lambda ix: pooled(x, y, s, ix[sel[ix]])[0]
        a = f(full); lo, hi = boot(groups, f, rng)
        return dict(subset=subset, models=int(len(set(A._m.values[idx_sel]))), contested=len(idx_sel), blunders=int(y[idx_sel].sum()),
                    signal=fc, strata=nm, auc=a, lo=lo, hi=hi)
    jobs = [(sb, fc, nm) for sb in SUBS for fc, _ in SIGS for nm in S]
    with mp.get_context('fork').Pool(min(len(jobs), mp.cpu_count())) as pool: pooled_rows = pool.map(pooled_job, jobs, chunksize=1)
P = pd.DataFrame(pooled_rows); P.to_csv(f'{OUT}/kaggle_pooled.csv', index=False)

# ------------------------------------------------------------------ comparison with OG
og = pd.read_csv(OGRUNS).set_index('run'); comp = []
for agent, keys in OGMAP.items():
    kr = R[R.agent == agent]
    k = kr.iloc[0].to_dict() if len(kr) else {}
    for key in keys:
        o = og.loc[key]
        comp.append(dict(agent=agent, og_run=key, og_label=o.label, og_contested=o.contested, og_blunders=o.blunders, og_rate=o.rate, og_dindex_auc=o.dindex_auc,
                         og_lat=o.log_latency_m11xdiff, og_lat_lo=o.log_latency_m11xdiff_lo, og_lat_hi=o.log_latency_m11xdiff_hi,
                         og_reason=o.get('log_reason_m11xdiff'), og_reason_lo=o.get('log_reason_m11xdiff_lo'), og_reason_hi=o.get('log_reason_m11xdiff_hi'),
                         kg_contested=k.get('contested'), kg_blunders=k.get('blunders'), kg_rate=k.get('rate'), kg_dindex_auc=k.get('dindex_auc'),
                         kg_lat=k.get('log_latency_m11xdiff'), kg_lat_lo=k.get('log_latency_m11xdiff_lo'), kg_lat_hi=k.get('log_latency_m11xdiff_hi'),
                         kg_reason=k.get('log_reason_m11xdiff'), kg_reason_lo=k.get('log_reason_m11xdiff_lo'), kg_reason_hi=k.get('log_reason_m11xdiff_hi'),
                         kg_ttft=k.get('log_ttft_m11xdiff'), kg_ttft_lo=k.get('log_ttft_m11xdiff_lo'), kg_ttft_hi=k.get('log_ttft_m11xdiff_hi'),
                         kg_calls=k.get('n_calls_m11xdiff'), kg_calls_lo=k.get('n_calls_m11xdiff_lo'), kg_calls_hi=k.get('n_calls_m11xdiff_hi')))
Cmp = pd.DataFrame(comp); Cmp.to_csv(f'{OUT}/og_comparison.csv', index=False)

# ------------------------------------------------------------------ markdown
md = []
def W(s=''): md.append(s)
def ci(r, c, p=3):
    v = r.get(c) if isinstance(r, dict) else r[c] if c in r else np.nan
    if v is None or pd.isna(v): return '-'
    lo = r.get(c + '_lo') if isinstance(r, dict) else r.get(c + '_lo', np.nan)
    hi = r.get(c + '_hi') if isinstance(r, dict) else r.get(c + '_hi', np.nan)
    return f'{v:.{p}f} [{lo:.{p}f}, {hi:.{p}f}]' if lo is not None and not pd.isna(lo) else f'{v:.{p}f}'
W('# Kaggle Game Arena replication: tables\n'); W('```'); W(json.dumps(summary, indent=1)); W('```\n')
W(f'Bootstrap: {BOOT} reps over whole games. Matched = 11 move-number bins x tertiles of the per-model difficulty index (m11xdiff), or of the engine-only score (m11xeng).\n')
W('## Per model (contested moves with telemetry)\n')
W('| Model | games | contested | blunders | rate | difficulty AUC | latency m11 | latency m11xdiff | latency m11xeng | reasoning m11xdiff | TTFT m11xdiff | calls m11xdiff | held-out gain (trace over pos+diff) | share with reasoning |')
W('|---|---|---|---|---|---|---|---|---|---|---|---|---|---|')
for _, r in R.iterrows():
    r = r.to_dict()
    W(f"| {r['agent']} | {r['games']} | {r['contested']} | {r['blunders']} | {r['rate']*100:.1f}% | {r.get('dindex_auc', np.nan):.3f} | {ci(r,'log_latency_m11')} | {ci(r,'log_latency_m11xdiff')} | {ci(r,'log_latency_m11xeng')} | {ci(r,'log_reason_m11xdiff')} | {ci(r,'log_ttft_m11xdiff')} | {ci(r,'n_calls_m11xdiff')} | {ci(r,'oof_gain')} | {r['share_reason']*100:.0f}% |")
W('\n## Pooled across models (strata within model)\n')
W('| Subset | models | contested | blunders | signal | strata | AUC [95% CI] |'); W('|---|---|---|---|---|---|---|')
for _, r in P.iterrows(): W(f"| {r.subset} | {r.models} | {r.contested} | {r.blunders} | {r.signal} | {r.strata} | {r.auc:.3f} [{r.lo:.3f}, {r.hi:.3f}] |")
W('\n## Shared models: OG against Kaggle (matched on move number x difficulty tertiles)\n')
W('| Model | OG run | OG contested / blunders | Kaggle contested / blunders | OG latency | Kaggle latency | OG reasoning | Kaggle reasoning | Kaggle TTFT | Kaggle calls |')
W('|---|---|---|---|---|---|---|---|---|---|')
for _, r in Cmp.iterrows():
    r = r.to_dict()
    f = lambda a: '-' if r.get(a) is None or pd.isna(r.get(a)) else f"{r[a]:.3f} [{r[a+'_lo']:.3f}, {r[a+'_hi']:.3f}]"
    kc = '-' if r.get('kg_contested') is None or pd.isna(r.get('kg_contested')) else f"{int(r['kg_contested'])} / {int(r['kg_blunders'])}"
    W(f"| {r['agent']} | {r['og_label']} | {r['og_contested']} / {r['og_blunders']} | {kc} | {f('og_lat')} | {f('kg_lat')} | {f('og_reason')} | {f('kg_reason')} | {f('kg_ttft')} | {f('kg_calls')} |")
open(f'{OUT}/tables.md', 'w').write('\n'.join(md) + '\n'); print('\n'.join(md))

"""Lichess human baseline for the OG matched-AUC test: does the time a player spent on a move predict a blunder once move number
and position difficulty are matched?  (Same test as results/kaggle-replication, with thinking time in place of latency.)

usage: analysis.py graded_moves.jsonl.gz difficulty_table.csv outdir [boot_reps]

Same definitions as OG / the Kaggle replication (results/kaggle-replication/code/analysis.py):
- contested move: |eval before| <= 400 cp at depth 14; blunder: win-chance drop >= 0.3 (Lichess scale, OG grader);
- difficulty index: per cell (rating band x speed), out-of-fold logistic blunder risk from the nine Stockfish measures
  (5-fold grouped by game, 5 repeats); an engine-only score (not fitted on labels) is kept as a cross-check;
- matched AUC: pooled within-stratum AUC, weighted by blunder x non-blunder pairs, strata with < 5 of either class dropped;
  strata = 11 move-number bins (m11) and 11 bins x difficulty tertiles (m11xdiff); strata always lie inside one cell
  (band x speed), so blitz and rapid are never compared with each other;
- 95% CI: bootstrap over whole games, B reps;
- held-out gain: grouped 5-fold OOF AUC of position+difficulty+time minus position+difficulty, paired bootstrap.

Additions for humans (all explained in the report):
- signals: log_time (seconds spent), rel_time (log time minus the player's own median in that game: within-player pace),
  log_frac (time as a share of the player's remaining clock), neg_clock (less clock left = higher; a time-pressure control);
- finer matching: m11xd5 / m11xd10 (5 and 10 difficulty bands), m11xdiffxclk (also the mover's clock tertile), m11xdiffxelo
  (also the mover's rating tertile);
- sensitivity subsets: move >= 11, no premoves (time > 0), increment games only, no-increment games only, both clocks > 180 s;
- an odds ratio per 1 SD of time from a logistic regression with difficulty, position and clock controls;
- a player-cluster bootstrap for the headline numbers (players, not games, are the resampling unit).
Player ids are integers made in the extract step; no names are kept.
"""
import sys, gzip, json, warnings, zlib, multiprocessing as mp
import numpy as np, pandas as pd
from scipy.stats import rankdata, spearmanr
from sklearn.linear_model import LogisticRegression
warnings.filterwarnings('ignore')
MOVES, TABLE, OUT = sys.argv[1:4]
BOOT = int(sys.argv[4]) if len(sys.argv) > 4 else 200
MIN_BLUNDERS = 30
VAL = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
POS = ['move_number', 'log_legal', 'in_check', 'material_balance']
DIFF = ['log_n_near_50', 'log_gap', 'wc_swing_8_14', 'wc_swing_4_14', 'best_changed_8_14', 'best_changed_4_14',
        'frac_blunder_moves', 'frac_ok_wc10', 'abs_eval']
TRACE = ['log_time']                                   # the human counterpart of OG's latency
TRACE_FULL = ['log_time', 'rel_time', 'log_frac', 'log_clk', 'log_opp_clk']
SIGS = [('log_time', 'time spent'), ('rel_time', 'time relative to own pace'), ('log_frac', 'share of remaining clock'), ('neg_clock', 'less clock left')]
MED = [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 12), (13, 16), (17, 20), (21, 30), (31, 40), (41, 999)]
BANDS = ['low', 'mid', 'high']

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
def groups_of(g):
    u, inv = np.unique(g, return_inverse=True); order = np.argsort(inv, kind='stable')
    cuts = np.flatnonzero(np.diff(inv[order])) + 1
    return np.split(order, cuts)
def boot(groups, fn, rng, B=None):
    B = B or BOOT; out = []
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
allm = pd.DataFrame([json.loads(l) for l in gzip.open(MOVES, 'rt')])
n_neg = int((allm.time_s < -2).sum()); allm = allm[allm.time_s >= -2].reset_index(drop=True)   # clock jumps (extra time given by the opponent): not a thinking time
allm['pace'] = np.log1p(allm.time_s.clip(lower=0)).groupby([allm.game, allm.player]).transform('median')   # the player's own median over all kept moves in the game
summary = {'moves_dropped_time_below_minus_2s': n_neg, 'moves_graded': len(allm), 'games': int(allm.game.nunique()), 'players': int(allm.player.nunique())}
df = allm[allm.eval_before_cp.abs() <= 400].copy()
summary['contested'] = len(df)
n0 = len(df); df = df.join(diff, on='fen_before', how='inner', rsuffix='_d'); summary['contested_without_difficulty_row'] = n0 - len(df)
df['game_id'] = df.game.astype(str)
df['y'] = (df['class'] == 'blunder').astype(float)
df['log_legal'] = np.log1p(df.legal_move_count); df['in_check'] = df.in_check.astype(float)
df['material_balance'] = df.fen_before.map(material)
df['time_c'] = df.time_s.clip(lower=0)
df['log_time'] = np.log1p(df.time_c)
df['log_clk'] = np.log(df.clk_s.clip(lower=1)); df['log_opp_clk'] = np.log(df.opp_clk_s.clip(lower=1))
df['log_frac'] = np.log((df.time_c + 0.5) / df.clk_s.clip(lower=1)); df['neg_clock'] = -df.log_clk
df['rel_time'] = df.log_time - df.pace
df['log_n_near_50'] = np.log(df.n_near_50); df['log_gap'] = np.log1p(df.gap_top2_cp); df['abs_eval'] = df.eval_before_cp.abs() / 100
pr = lambda v: rankdata(v) / len(v)
df['eng'] = (pr(df.frac_blunder_moves) + pr(-df.n_safe_wc30) + pr(df.wc_swing_8_14) + pr(-df.frac_ok_wc10)) / 4
df = df.reset_index(drop=True)
CELLS = sorted(df.cell.unique(), key=lambda c: (BANDS.index(c.split('_')[0]), c))
summary['cells'] = {c: dict(contested=int((df.cell == c).sum()), blunders=int(df.y[df.cell == c].sum())) for c in CELLS}

# ------------------------------------------------------------------ per cell: difficulty index, held-out predictions
def per_cell(cell):
    rng = np.random.default_rng(zlib.crc32(cell.encode()))
    d = df[df.cell == cell].reset_index(drop=True); y = d.y.values; nb = int(y.sum())
    r = dict(cell=cell, band=cell.split('_')[0], speed=cell.split('_')[1], games=d.game_id.nunique(), players=d.player.nunique(), contested=len(d), blunders=nb,
             rate=y.mean(), med_time_s=float(d.time_c.median()), share_t0=float((d.time_s <= 0).mean()), share_t1=float((d.time_s <= 1).mean()),
             med_elo=float(d.elo.median()), med_clk_s=float(d.clk_s.median()))
    d['dindex'] = oof(d, DIFF); r['dindex_auc'] = auc(d.dindex.values, y); r['eng_auc'] = auc(d.eng.values, y)
    for fc, _ in SIGS: r[f'rho_{fc}_diff'] = spearmanr(d[fc], d.dindex)[0]
    r['rho_time_swing'] = spearmanr(d.log_time, d.wc_swing_8_14)[0]; r['rho_time_move'] = spearmanr(d.log_time, d.move_number)[0]
    if nb >= MIN_BLUNDERS:
        d['p_pd'] = oof(d, POS + DIFF); d['p_pdt'] = oof(d, POS + DIFF + TRACE); d['p_pdf'] = oof(d, POS + DIFF + TRACE_FULL)
        r['oof_pos_diff'] = auc(d.p_pd.values, y); r['oof_pos_diff_time'] = auc(d.p_pdt.values, y); r['oof_pos_diff_full'] = auc(d.p_pdf.values, y)
    print(f'{cell}: {len(d)} contested, {nb} blunders, difficulty AUC {r["dindex_auc"]:.3f}', flush=True)
    return r, d
with mp.get_context('fork').Pool(min(len(CELLS), mp.cpu_count())) as pool: res = pool.map(per_cell, CELLS, chunksize=1)
CELLTAB = pd.DataFrame([r for r, _ in res]); df = pd.concat([d for _, d in res], ignore_index=True)
df['cell_id'] = df.cell.map({c: i for i, c in enumerate(CELLS)})
y_all = df.y.values; N = len(df)

# ------------------------------------------------------------------ strata (always inside one cell)
mm = mbin(df.move_number.values)
def within_cell(v, q):
    out = np.zeros(N, int)
    for i in range(len(CELLS)):
        j = (df.cell_id.values == i); out[j] = qbin(v[j], q)
    return out
t3 = within_cell(df.dindex.values, 3); t5 = within_cell(df.dindex.values, 5); t10 = within_cell(df.dindex.values, 10); e3 = within_cell(df.eng.values, 3)
c3 = within_cell(df.clk_s.values.astype(float), 3); r3 = within_cell(df.elo.values.astype(float), 3)
base = df.cell_id.values.astype(np.int64) * 10**8
STRATA = {'m11': base + mm * 10**4, 'm11xdiff': base + mm * 10**4 + t3 * 100, 'm11xeng': base + mm * 10**4 + e3 * 100,
          'm11xd5': base + mm * 10**4 + t5 * 100, 'm11xd10': base + mm * 10**4 + t10 * 100,
          'm11xdiffxclk': base + mm * 10**4 + t3 * 100 + c3, 'm11xdiffxelo': base + mm * 10**4 + t3 * 100 + r3 * 10}
CELLONLY = df.cell_id.values.astype(np.int64)
SUBS = {'all': np.ones(N, bool), 'move >= 11': df.move_number.values >= 11, 'no premoves (time > 0)': df.time_s.values > 0,
        'not computer-analysed games': ~df.analysed.values.astype(bool), 'increment games': df.inc.values > 0, 'no-increment games': df.inc.values == 0,
        'both clocks > 180 s': (df.clk_s.values > 180) & (df.opp_clk_s.values > 180)}
SCOPES = {'all bands': np.ones(N, bool), **{f'{b} band': (df.band.values == b) for b in BANDS}, **{c: (df.cell.values == c) for c in CELLS}}
GROUPS_GAME = groups_of(df.game_id.values); GROUPS_PLAYER = groups_of(df.player.values)
FULL = np.arange(N)

def matched_job(job):
    scope, subset, fc, nm, cl = job
    sel = SCOPES[scope] & SUBS[subset]; s = STRATA[nm]; x = df[fc].values if fc != 'dindex' else df.dindex.values
    rng = np.random.default_rng(zlib.crc32(repr(job).encode()))
    f = lambda ix: pooled(x, y_all, s, ix[sel[ix]])[0]
    a, cov = pooled(x, y_all, s, np.flatnonzero(sel)); lo, hi = boot(GROUPS_PLAYER if cl == 'player' else GROUPS_GAME, f, rng) if not np.isnan(a) else (np.nan, np.nan)
    return dict(scope=scope, subset=subset, signal=fc, strata=nm, cluster=cl, contested=int(sel.sum()), blunders=int(y_all[sel].sum()), auc=a, coverage=cov, lo=lo, hi=hi)

def gain_job(job):
    scope, col = job
    sel = SCOPES[scope]; rng = np.random.default_rng(zlib.crc32(repr(job).encode()))
    pb, pd_ = df.p_pd.values, df[col].values
    f = lambda ix: (lambda ii: pooled(pd_, y_all, CELLONLY, ii, 1)[0] - pooled(pb, y_all, CELLONLY, ii, 1)[0])(ix[sel[ix]])
    a = f(FULL); lo, hi = boot(GROUPS_GAME, f, rng)
    return dict(scope=scope, model=col, contested=int(sel.sum()), blunders=int(y_all[sel].sum()), gain=a, lo=lo, hi=hi,
                auc_pos_diff=pooled(pb, y_all, CELLONLY, np.flatnonzero(sel), 1)[0], auc_with=pooled(pd_, y_all, CELLONLY, np.flatnonzero(sel), 1)[0])

def diff_job(job):
    scope, nm = job   # difficulty index alone: unmatched (strata = cell) or matched on move number
    sel = SCOPES[scope]; s = CELLONLY if nm == 'cell' else STRATA[nm]; x = df.dindex.values; rng = np.random.default_rng(zlib.crc32(repr(job).encode()))
    f = lambda ix: pooled(x, y_all, s, ix[sel[ix]], 1 if nm == 'cell' else 5)[0]
    a = f(FULL); lo, hi = boot(GROUPS_GAME, f, rng)
    return dict(scope=scope, strata=nm, auc=a, lo=lo, hi=hi)

def logit_job(job):
    scope, fc = job
    sel = np.flatnonzero(SCOPES[scope]); rng = np.random.default_rng(zlib.crc32(repr(job).encode()))
    X = pd.concat([df[[fc, 'dindex', 'log_clk', 'log_opp_clk']].assign(logd=np.log(df.dindex / (1 - df.dindex).clip(lower=1e-6)).clip(-8, 8)),
                   df.move_number.pipe(np.log).rename('log_move'), pd.get_dummies(df.cell_id, prefix='c', drop_first=True).astype(float)], axis=1).drop(columns=['dindex'])
    cols = [c for c in X.columns]; M = X[cols].values.astype(float)
    def fit(ix):
        A = M[ix]; mu, sd = A.mean(0), A.std(0); sd[sd < 1e-9] = 1
        m = LogisticRegression(penalty=None, max_iter=500).fit((A - mu) / sd, y_all[ix]); return float(np.exp(m.coef_[0][cols.index(fc)]))
    a = fit(sel); sub_groups = [g[SCOPES[scope][g]] for g in GROUPS_GAME]; sub_groups = [g for g in sub_groups if len(g)]
    lo, hi = boot(sub_groups, fit, rng, B=min(BOOT, 100))
    return dict(scope=scope, signal=fc, odds_ratio_per_sd=a, lo=lo, hi=hi)

jobs_m = [(sc, 'all', fc, nm, 'game') for sc in ['all bands'] + [f'{b} band' for b in BANDS] for fc, _ in SIGS
          for nm in ['m11', 'm11xdiff', 'm11xeng', 'm11xd5', 'm11xd10', 'm11xdiffxclk', 'm11xdiffxelo']]
jobs_m += [(c, 'all', fc, nm, 'game') for c in CELLS for fc in ['log_time', 'rel_time'] for nm in ['m11', 'm11xdiff']]
jobs_m += [(sc, sb, 'log_time', 'm11xdiff', 'game') for sc in ['all bands'] + [f'{b} band' for b in BANDS] for sb in SUBS if sb != 'all']
jobs_m += [(sc, 'all', fc, 'm11xdiff', 'player') for sc in ['all bands'] + [f'{b} band' for b in BANDS] for fc in ['log_time', 'rel_time']]
jobs_m += [(sc, 'all', 'dindex', 'm11', 'game') for sc in ['all bands'] + [f'{b} band' for b in BANDS] + CELLS]
jobs_g = [(sc, col) for sc in ['all bands'] + [f'{b} band' for b in BANDS] + CELLS for col in ['p_pdt', 'p_pdf']]
jobs_d = [(sc, nm) for sc in ['all bands'] + [f'{b} band' for b in BANDS] + CELLS for nm in ['cell', 'm11']]
jobs_l = [(sc, fc) for sc in ['all bands'] + [f'{b} band' for b in BANDS] for fc in ['log_time', 'rel_time']]
ctx = mp.get_context('fork'); nproc = mp.cpu_count()
with ctx.Pool(nproc) as pool:
    M_ = pool.map(matched_job, jobs_m, chunksize=1); G_ = pool.map(gain_job, jobs_g, chunksize=1)
    D_ = pool.map(diff_job, jobs_d, chunksize=1); L_ = pool.map(logit_job, jobs_l, chunksize=1)
MT = pd.DataFrame(M_); GT = pd.DataFrame(G_); DT = pd.DataFrame(D_); LT = pd.DataFrame(L_)
CELLTAB.to_csv(f'{OUT}/lichess_per_cell.csv', index=False); MT.to_csv(f'{OUT}/lichess_matched_auc.csv', index=False)
GT.to_csv(f'{OUT}/lichess_heldout_gain.csv', index=False); DT.to_csv(f'{OUT}/lichess_difficulty_auc.csv', index=False); LT.to_csv(f'{OUT}/lichess_odds_ratios.csv', index=False)

# ------------------------------------------------------------------ descriptive: blunder rate by time bin x difficulty tertile
TB = [(-99, 0, '0 s'), (1, 1, '1 s'), (2, 3, '2-3 s'), (4, 7, '4-7 s'), (8, 15, '8-15 s'), (16, 9999, '16+ s')]
rows = []
for b in BANDS:
    d = df[df.band == b]
    for lo, hi, lab in TB:
        sel = (d.time_s >= lo) & (d.time_s <= hi)
        for t, nm in ((0, 'easiest third'), (1, 'middle third'), (2, 'hardest third')):
            s2 = sel & (t3[d.index] == t)
            rows.append(dict(band=b, time=lab, difficulty=nm, moves=int(s2.sum()), blunder_rate=float(d.y[s2].mean()) if s2.sum() else np.nan))
        rows.append(dict(band=b, time=lab, difficulty='all', moves=int(sel.sum()), blunder_rate=float(d.y[sel].mean()) if sel.sum() else np.nan))
BR = pd.DataFrame(rows); BR.to_csv(f'{OUT}/lichess_blunder_by_time.csv', index=False)

# ------------------------------------------------------------------ markdown
md = []
def W(s=''): md.append(s)
def ci(a, lo, hi, p=3): return '-' if a is None or pd.isna(a) else (f'{a:.{p}f} [{lo:.{p}f}, {hi:.{p}f}]' if not pd.isna(lo) else f'{a:.{p}f}')
W('# Lichess human baseline: tables\n'); W('```'); W(json.dumps(summary, indent=1)); W('```\n')
W(f'Bootstrap: {BOOT} reps over whole games (players for the rows marked "player"). Matched = 11 move-number bins x tertiles of the per-cell difficulty index (m11xdiff). Strata lie inside one cell (band x speed).\n')
W('## Cells\n'); W('| Cell | games | players | contested | blunders | rate | median time (s) | time 0 s | time <= 1 s | median rating | median clock (s) | difficulty AUC (unmatched) | engine-only AUC | rho(time, difficulty) | rho(time, swing 8-14) | rho(time, move no.) |')
W('|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|')
for _, r in CELLTAB.iterrows():
    W(f"| {r.cell} | {r.games} | {r.players} | {r.contested} | {r.blunders} | {r.rate*100:.1f}% | {r.med_time_s:.0f} | {r.share_t0*100:.0f}% | {r.share_t1*100:.0f}% | {r.med_elo:.0f} | {r.med_clk_s:.0f} | {r.dindex_auc:.3f} | {r.eng_auc:.3f} | {r.rho_log_time_diff:.2f} | {r.rho_time_swing:.2f} | {r.rho_time_move:.2f} |")
W('\n## Matched AUC, subset "all", game clusters\n'); W('| Scope | signal | strata | contested | blunders | coverage | AUC [95% CI] |'); W('|---|---|---|---|---|---|---|')
for _, r in MT[(MT.subset == 'all') & (MT.cluster == 'game') & (MT.signal != 'dindex')].iterrows():
    W(f'| {r.scope} | {r.signal} | {r.strata} | {r.contested} | {r.blunders} | {r.coverage*100:.0f}% | {ci(r.auc, r.lo, r.hi)} |')
W('\n## Sensitivity subsets (time, m11xdiff)\n'); W('| Scope | subset | contested | blunders | AUC [95% CI] |'); W('|---|---|---|---|---|')
for _, r in MT[(MT.signal == 'log_time') & (MT.strata == 'm11xdiff') & (MT.cluster == 'game') & MT.scope.isin(['all bands'] + [f'{b} band' for b in BANDS])].iterrows():
    W(f'| {r.scope} | {r.subset} | {r.contested} | {r.blunders} | {ci(r.auc, r.lo, r.hi)} |')
W('\n## Player-cluster bootstrap (m11xdiff)\n'); W('| Scope | signal | AUC [95% CI, players resampled] |'); W('|---|---|---|')
for _, r in MT[MT.cluster == 'player'].iterrows(): W(f'| {r.scope} | {r.signal} | {ci(r.auc, r.lo, r.hi)} |')
W('\n## Difficulty index alone\n'); W('| Scope | strata | AUC [95% CI] |'); W('|---|---|---|')
for _, r in DT.iterrows(): W(f'| {r.scope} | {"unmatched (within cell)" if r.strata == "cell" else "matched on move number"} | {ci(r.auc, r.lo, r.hi)} |')
W('\n## Held-out gain of time over position + difficulty (grouped 5-fold OOF AUC)\n'); W('| Scope | trace | AUC position+difficulty | AUC with trace | gain [95% CI] |'); W('|---|---|---|---|---|')
for _, r in GT.iterrows(): W(f'| {r.scope} | {"time" if r.model == "p_pdt" else "time + relative time + clock share + both clocks"} | {r.auc_pos_diff:.3f} | {r.auc_with:.3f} | {ci(r.gain, r.lo, r.hi)} |')
W('\n## Odds ratio of a blunder per 1 SD of the signal (logistic regression with difficulty logit, log move number, both clocks, cell)\n'); W('| Scope | signal | odds ratio [95% CI] |'); W('|---|---|---|')
for _, r in LT.iterrows(): W(f'| {r.scope} | {r.signal} | {ci(r.odds_ratio_per_sd, r.lo, r.hi, 2)} |')
W('\n## Blunder rate by time spent and difficulty third (within band)\n'); W('| Band | time | all | easiest third | middle third | hardest third | moves |'); W('|---|---|---|---|---|---|---|')
for b in BANDS:
    for lo, hi, lab in TB:
        q = BR[(BR.band == b) & (BR.time == lab)].set_index('difficulty')
        W(f"| {b} | {lab} | {q.blunder_rate['all']*100:.1f}% | {q.blunder_rate['easiest third']*100:.1f}% | {q.blunder_rate['middle third']*100:.1f}% | {q.blunder_rate['hardest third']*100:.1f}% | {int(q.moves['all'])} |")
open(f'{OUT}/tables.md', 'w').write('\n'.join(md) + '\n'); print('\n'.join(md))

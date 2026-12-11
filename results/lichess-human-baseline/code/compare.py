"""Side-by-side table: Lichess humans (this run) against the Kaggle replication (43 models) and OG (14 settings).

usage: compare.py <lichess results dir> <kaggle results dir> out.md
"""
import sys, pandas as pd, numpy as np
L, K, OUT = sys.argv[1:4]
M = pd.read_csv(f'{L}/lichess_matched_auc.csv'); G = pd.read_csv(f'{L}/lichess_heldout_gain.csv'); D = pd.read_csv(f'{L}/lichess_difficulty_auc.csv')
C = pd.read_csv(f'{L}/lichess_per_cell.csv'); LO = pd.read_csv(f'{L}/lichess_odds_ratios.csv')
KP = pd.read_csv(f'{K}/kaggle_pooled.csv'); KM = pd.read_csv(f'{K}/kaggle_per_model.csv'); OG = pd.read_csv(f'{K}/og_run_overall.csv')
f = lambda a, lo, hi: f'{a:.3f} [{lo:.3f}, {hi:.3f}]'
scopes = ['low band', 'mid band', 'high band', 'all bands']
def m(scope, sig, strata, subset='all', cl='game'):
    r = M[(M.scope == scope) & (M.signal == sig) & (M.strata == strata) & (M.subset == subset) & (M.cluster == cl)].iloc[0]; return f(r.auc, r.lo, r.hi)
def dd(scope, nm):
    r = D[(D.scope == scope) & (D.strata == nm)].iloc[0]; return f(r.auc, r.lo, r.hi)
def gg(scope, col='p_pdt'):
    r = G[(G.scope == scope) & (G.model == col)].iloc[0]; return f'{r.gain:+.3f} [{r.lo:+.3f}, {r.hi:+.3f}]'
kp = lambda sig, st: KP[(KP.subset == 'all models') & (KP.signal == sig) & (KP.strata == st)].iloc[0]
kl, kd = kp('log_latency', 'm11xdiff'), kp('log_latency', 'm11')
og = OG[OG.has_reasoning == True]; ogn = OG[OG.has_reasoning == False]
rows = []
hdr = '| Measure | Humans, low band | Humans, mid band | Humans, high band | Humans, all | Kaggle, 43 models | OG, 14 settings |'
out = [hdr, '|---|---|---|---|---|---|---|']
out.append('| Contested moves / blunders | ' + ' | '.join(f"{int(M[(M.scope == s) & (M.signal == 'log_time') & (M.strata == 'm11xdiff') & (M.subset == 'all') & (M.cluster == 'game')].iloc[0].contested):,} / {int(M[(M.scope == s) & (M.signal == 'log_time') & (M.strata == 'm11xdiff') & (M.subset == 'all') & (M.cluster == 'game')].iloc[0].blunders):,}" for s in scopes) + f' | {int(kl.contested):,} / {int(kl.blunders):,} | {int(OG.contested.sum()):,} / {int(OG.blunders.sum()):,} |')
out.append('| Time (latency) matched AUC, move number x difficulty thirds | ' + ' | '.join(m(s, 'log_time', 'm11xdiff') for s in scopes) + f' | {f(kl.auc, kl.lo, kl.hi)} | {OG.log_latency_m11xdiff.min():.2f} to {OG.log_latency_m11xdiff.max():.2f} across settings (Opus 0.666; the lowest are runs without reasoning and Luna high) |')
out.append('| Time (latency) matched AUC, move number only | ' + ' | '.join(m(s, 'log_time', 'm11') for s in scopes) + f' | {f(kd.auc, kd.lo, kd.hi)} | {OG.log_latency_m11.min():.2f} to {OG.log_latency_m11.max():.2f} |')
out.append('| Own-pace time (time relative to the player\'s median), matched AUC | ' + ' | '.join(m(s, 'rel_time', 'm11xdiff') for s in scopes) + ' | n/a | n/a |')
out.append('| Difficulty alone, unmatched AUC | ' + ' | '.join(dd(s, 'cell') for s in scopes) + f' | {KM.dindex_auc.min():.2f} to {KM.dindex_auc.max():.2f} per model | {OG.dindex_auc.min():.2f} to {OG.dindex_auc.max():.2f} |')
out.append('| Held-out gain of time over position + difficulty | ' + ' | '.join(gg(s) for s in scopes) + f' | {KM.oof_gain.min():+.3f} to {KM.oof_gain.max():+.3f} per model | +0.02 to +0.03 |')
open(OUT, 'w').write('\n'.join(out) + '\n'); print('\n'.join(out))

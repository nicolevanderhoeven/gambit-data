"""Pre-registered analysis of the within-position pilot (see ../preregistration.md; this file implements it).

usage: analysis.py <positions.jsonl> <graded_dir> <out_dir> <samples.jsonl> [<samples.jsonl> ...]
       env BOOT (default 2000), PERM (default 5000), SEED (default 20261212)

Primary test, per setting: within-position AUC of output tokens (summed over the decision's calls, reasoning included)
for blunder (win-chance drop >= 0.3) against non-blunder, pooled over the positions that have at least one of each
among the kept samples, each position weighted by its number of blunder x non-blunder pairs (so it is the AUC over all
within-position pairs). 95% CI: bootstrap over positions. p: two-sided permutation test that shuffles the signal within
positions. Holm correction over the two settings.
"""
import sys, os, json, math, warnings
import numpy as np, pandas as pd
from scipy.stats import rankdata, spearmanr, chi2
warnings.filterwarnings('ignore')

POSF, GRADED, OUT = sys.argv[1:4]
SAMPLES = sys.argv[4:]
BOOT = int(os.environ.get('BOOT', 2000)); PERM = int(os.environ.get('PERM', 5000)); SEED = int(os.environ.get('SEED', 20261212))
PRIMARY = 'output_tokens'
SECONDARY = ['reasoning_tokens', 'latency_ms', 'ttft_answer_ms', 'ttfe_ms', 'input_tokens', 'chat_calls', 'tool_calls']
DIFF = ['log_n_near_50', 'log_gap', 'wc_swing_8_14', 'wc_swing_4_14', 'best_changed_8_14', 'best_changed_4_14',
        'frac_blunder_moves', 'frac_ok_wc10', 'abs_eval']


def wc(cp):
    c = max(-1000, min(1000, cp)); return 2 / (1 + np.exp(-0.00368208 * c)) - 1


def difficulty_table(path):
    """The nine measures, built exactly as results/lichess-human-baseline/code/build_table.py builds them."""
    rows = []
    for r in map(json.loads, open(path)):
        mc, k, best = r['mpv_cp'], r['mpv_k'], r['mpv_cp'][0]
        o = {'position_id': r['position_id'], 'legal_moves': r['legal'], 'd14_cp': r['d14_cp']}
        o['n_near_50'] = sum(1 for c in mc if c >= best - 50)
        o['gap_top2_cp'] = min(500, mc[0] - mc[1]) if k >= 2 else 500
        o['wc_swing_8_14'] = abs(wc(r['d14_cp']) - wc(r['d8_cp'])); o['wc_swing_4_14'] = abs(wc(r['d14_cp']) - wc(r['d4_cp']))
        o['best_changed_8_14'] = int(r['d8_best'] != r['d14_best']); o['best_changed_4_14'] = int(r['d4_best'] != r['d14_best'])
        kd = list(r['kids_d8'].values()); bk = max(kd); drops = [wc(bk) - wc(c) for c in kd]
        o['frac_ok_wc10'] = sum(1 for d in drops if d < 0.1) / len(kd)
        o['frac_blunder_moves'] = sum(1 for d in drops if d >= 0.3) / len(kd)
        rows.append(o)
    t = pd.DataFrame(rows)
    t['log_n_near_50'] = np.log(t.n_near_50); t['log_gap'] = np.log1p(t.gap_top2_cp); t['abs_eval'] = t.d14_cp.abs() / 100
    return t


def auc(x, y):
    n1 = y.sum(); n0 = len(y) - n1
    if n1 == 0 or n0 == 0: return np.nan
    r = rankdata(x); return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def groups(df, sig):
    """Per informative position: (signal array, label array). Rows with a missing signal are dropped first."""
    d = df[df[sig].notna()]
    out = []
    for _, g in d.groupby('position_id', sort=True):
        y = g.y.values
        if 0 < y.sum() < len(y):
            out.append((g[sig].values.astype(float), y))
    return out


def within(gs):
    num = den = 0.0
    for x, y in gs:
        n1 = y.sum(); w = n1 * (len(y) - n1); num += auc(x, y) * w; den += w
    return num / den if den else np.nan, den


def boot_ci(gs, rng, B=BOOT):
    if not gs: return (np.nan, np.nan)
    a = []
    for _ in range(B):
        idx = rng.integers(0, len(gs), len(gs)); a.append(within([gs[i] for i in idx])[0])
    return tuple(np.nanpercentile(a, [2.5, 97.5]))


def perm_p(gs, rng, P=PERM):
    if not gs: return np.nan
    obs = within(gs)[0] - 0.5; hits = 0
    for _ in range(P):
        if abs(within([(rng.permutation(x), y) for x, y in gs])[0] - 0.5) >= abs(obs) - 1e-12: hits += 1
    return (hits + 1) / (P + 1)


def clogit(df, cols):
    """Conditional logit with position strata (fixed effects); returns params, se, llf, n_groups."""
    from statsmodels.discrete.conditional_models import ConditionalLogit
    d = df.dropna(subset=cols)
    d = d[d.groupby('position_id').y.transform(lambda s: 0 < s.sum() < len(s))]
    if d.empty: return None
    try:
        m = ConditionalLogit(d.y.values, d[cols].values.astype(float), groups=d.position_id.values).fit(disp=0)
    except (ValueError, np.linalg.LinAlgError) as e:   # e.g. a constant column in a tiny test set
        print('clogit failed:', cols, e); return None
    return {'params': dict(zip(cols, m.params)), 'se': dict(zip(cols, m.bse)), 'llf': m.llf, 'n_groups': d.position_id.nunique(), 'n': len(d)}


def holm(ps):
    order = np.argsort(ps); m = len(ps); adj = np.empty(m); run = 0.0
    for r, i in enumerate(order):
        run = max(run, (m - r) * ps[i]); adj[i] = min(1.0, run)
    return adj


def pooled_auc(df, sig, rng, strata=None):
    """AUC ignoring position (strata=None) or pooled within strata; CI by bootstrap over positions."""
    d = df[df[sig].notna()]
    def est(dd):
        if strata is None: return auc(dd[sig].values, dd.y.values)
        num = den = 0.0
        for _, g in dd.groupby(strata):
            n1 = g.y.sum(); n0 = len(g) - n1
            if n1 and n0: num += auc(g[sig].values, g.y.values) * n1 * n0; den += n1 * n0
        return num / den if den else np.nan
    pids = d.position_id.unique(); by = {p: g for p, g in d.groupby('position_id')}
    bs = [est(pd.concat([by[p] for p in rng.choice(pids, len(pids))])) for _ in range(min(BOOT, 500))]
    return est(d), tuple(np.nanpercentile(bs, [2.5, 97.5]))


def main():
    os.makedirs(OUT, exist_ok=True)
    rng = np.random.default_rng(SEED)
    pos = pd.DataFrame([json.loads(l) for l in open(POSF)])
    gr = pd.DataFrame([json.loads(l) for l in open(os.path.join(GRADED, 'moves_graded.jsonl'))]).drop_duplicates(['position_id', 'uci'])
    dt = difficulty_table(os.path.join(GRADED, 'difficulty.jsonl'))
    s = pd.concat([pd.DataFrame([json.loads(l) for l in open(f)]) for f in SAMPLES], ignore_index=True)
    s = s.merge(gr, on=['position_id', 'uci'], how='left', validate='many_to_one')
    s = s.merge(pos[['position_id', 'stratum', 'risk', 'move_number', 'legal_moves']], on='position_id', how='left')
    s = s.merge(dt[['position_id', 'd14_cp'] + DIFF], on='position_id', how='left')
    assert s['class'].notna().all(), 'ungraded samples'
    s['y'] = (s['class'] == 'blunder').astype(int)
    s['y_mistake'] = s['class'].isin(['blunder', 'mistake']).astype(int)
    s['contested'] = s.d14_cp.abs() <= 400
    log = []; P = lambda *a: (log.append(' '.join(str(x) for x in a)), print(*a))
    P(f'samples {len(s)}; positions {s.position_id.nunique()}; contested positions {s[s.contested].position_id.nunique()}')

    desc, prim, sec, strat, sens, extra = [], [], [], [], [], []
    for setting, d0 in s.groupby('setting', sort=True):
        d0 = d0[d0.contested]
        kept = d0[~d0.fallback].copy()
        # leave-one-out vote share: the share of the other kept samples of the position that played the same move
        cnt = kept.groupby(['position_id', 'uci']).uci.transform('size'); tot = kept.groupby('position_id').uci.transform('size')
        kept['vote_loo'] = np.where(tot > 1, (cnt - 1) / (tot - 1).clip(lower=1), np.nan)
        kept['minority'] = 1 - kept.vote_loo
        kept['log_out'] = np.log(kept.output_tokens.clip(lower=1))
        kept['z_log_out'] = (kept.log_out - kept.groupby('position_id').log_out.transform('mean')) / \
            (kept.log_out - kept.groupby('position_id').log_out.transform('mean')).std()
        pbr = kept.groupby('position_id').y.mean()
        gs = groups(kept, PRIMARY)
        desc.append({
            'setting': setting, 'samples': len(d0), 'kept': len(kept), 'fallback': int(d0.fallback.sum()),
            'illegal_attempt_samples': int((d0.illegal_attempts > 0).sum()), 'finish_length': int(d0.finish_length.sum()),
            'llm_error_samples': int((d0.llm_errors > 0).sum()), 'positions': d0.position_id.nunique(),
            'blunder_rate': round(kept.y.mean(), 4), 'mistake_or_worse_rate': round(kept.y_mistake.mean(), 4),
            'informative_positions': len(gs), 'within_pairs': int(within(gs)[1]),
            'positions_all_blunder': int((pbr == 1).sum()), 'positions_no_blunder': int((pbr == 0).sum()),
            'distinct_moves_per_position_mean': round(kept.groupby('position_id').uci.nunique().mean(), 2),
            'median_output_tokens': kept.output_tokens.median(), 'median_reasoning_tokens': kept.reasoning_tokens.median(),
            'median_latency_s': round(kept.latency_ms.median() / 1000, 2), 'median_ttft_answer_s': round(kept.ttft_answer_ms.median() / 1000, 2),
            'cost_usd': round(d0.cost_usd.sum(), 4),
            'within_position_sd_log_out': round((kept.log_out - kept.groupby('position_id').log_out.transform('mean')).std(), 3),
            'between_position_sd_log_out': round(kept.groupby('position_id').log_out.mean().std(), 3),
        })
        a, _ = within(gs); lo, hi = boot_ci(gs, rng); p = perm_p(gs, rng)
        cl = clogit(kept, ['z_log_out'])
        pa, pci = pooled_auc(kept, PRIMARY, rng)
        ma, mci = pooled_auc(kept, PRIMARY, rng, strata='stratum')
        prim.append({'setting': setting, 'signal': PRIMARY, 'within_auc': a, 'ci_lo': lo, 'ci_hi': hi, 'p_perm': p,
                     'informative_positions': len(gs), 'pairs': int(within(gs)[1]),
                     'clogit_or_per_sd': np.exp(cl['params']['z_log_out']) if cl else np.nan,
                     'clogit_or_lo': np.exp(cl['params']['z_log_out'] - 1.96 * cl['se']['z_log_out']) if cl else np.nan,
                     'clogit_or_hi': np.exp(cl['params']['z_log_out'] + 1.96 * cl['se']['z_log_out']) if cl else np.nan,
                     'pooled_auc': pa, 'pooled_lo': pci[0], 'pooled_hi': pci[1],
                     'stratum_matched_auc': ma, 'stratum_matched_lo': mci[0], 'stratum_matched_hi': mci[1]})
        for sig in SECONDARY + ['minority']:
            g2 = groups(kept, sig); a2, w2 = within(g2); l2, h2 = boot_ci(g2, rng, B=min(BOOT, 1000))
            sec.append({'setting': setting, 'signal': sig, 'within_auc': a2, 'ci_lo': l2, 'ci_hi': h2, 'informative_positions': len(g2), 'pairs': int(w2)})
        for st, ds in kept.groupby('stratum'):
            g3 = groups(ds, PRIMARY); a3, w3 = within(g3); l3, h3 = boot_ci(g3, rng, B=min(BOOT, 1000))
            strat.append({'setting': setting, 'stratum': int(st), 'positions': ds.position_id.nunique(), 'blunder_rate': round(ds.y.mean(), 4),
                          'within_auc': a3, 'ci_lo': l3, 'ci_hi': h3, 'informative_positions': len(g3), 'pairs': int(w3)})
        # sensitivity analyses (primary signal)
        variants = {
            'no illegal-attempt samples': kept[kept.illegal_attempts == 0],
            'no capped samples': kept[~kept.finish_length],
            'no llm-error samples': kept[kept.llm_errors == 0],
            'fallbacks included': d0.assign(y=(d0['class'] == 'blunder').astype(int)),
            'positions with all 8 kept': kept[kept.groupby('position_id').uci.transform('size') == 8],
            'label: mistake or worse (drop >= 0.2)': kept.assign(y=kept.y_mistake),
            'single chat call only': kept[kept.chat_calls == 1],
        }
        for name, dv in variants.items():
            g4 = groups(dv, PRIMARY); a4, w4 = within(g4); l4, h4 = boot_ci(g4, rng, B=min(BOOT, 1000))
            sens.append({'setting': setting, 'variant': name, 'samples': len(dv), 'within_auc': a4, 'ci_lo': l4, 'ci_hi': h4,
                         'informative_positions': len(g4), 'pairs': int(w4)})
        # Hassid-style gap: blunder of the longest minus the shortest sample (ties averaged)
        gaps = []
        for x, y in gs:
            gaps.append(y[x == x.max()].mean() - y[x == x.min()].mean())
        gaps = np.array(gaps)
        gb = [gaps[rng.integers(0, len(gaps), len(gaps))].mean() for _ in range(BOOT)] if len(gaps) else [np.nan]
        # does length add to self-consistency? conditional logit LR test
        kk = kept.dropna(subset=['vote_loo']).copy()
        kk['z_minority'] = (kk.minority - kk.minority.mean()) / kk.minority.std()
        c1 = clogit(kk, ['z_minority']); c2 = clogit(kk, ['z_minority', 'z_log_out'])
        lr = 2 * (c2['llf'] - c1['llf']) if c1 and c2 else np.nan
        # between positions: position mean log tokens against blunder rate and difficulty
        pm = kept.groupby('position_id').agg(mean_log_out=('log_out', 'mean'), br=('y', 'mean'), risk=('risk', 'first'))
        rho_br = spearmanr(pm.mean_log_out, pm.br); rho_risk = spearmanr(pm.mean_log_out, pm.risk)
        extra.append({'setting': setting,
                      'hassid_gap_longest_minus_shortest': gaps.mean() if len(gaps) else np.nan,
                      'hassid_lo': np.nanpercentile(gb, 2.5), 'hassid_hi': np.nanpercentile(gb, 97.5), 'hassid_positions': len(gaps),
                      'clogit_minority_or': np.exp(c1['params']['z_minority']) if c1 else np.nan,
                      'clogit_both_minority_or': np.exp(c2['params']['z_minority']) if c2 else np.nan,
                      'clogit_both_tokens_or': np.exp(c2['params']['z_log_out']) if c2 else np.nan,
                      'lr_tokens_over_minority': lr, 'lr_p': chi2.sf(lr, 1) if lr == lr else np.nan,
                      'spearman_posmean_tokens_vs_blunder_rate': rho_br.statistic, 'spearman_p1': rho_br.pvalue,
                      'spearman_posmean_tokens_vs_risk_index': rho_risk.statistic, 'spearman_p2': rho_risk.pvalue,
                      'positions': len(pm)})
    prim = pd.DataFrame(prim); prim['p_holm'] = holm(prim.p_perm.values)
    tabs = {'descriptives': pd.DataFrame(desc), 'primary': prim, 'secondary_signals': pd.DataFrame(sec),
            'by_stratum': pd.DataFrame(strat), 'sensitivity': pd.DataFrame(sens), 'extra': pd.DataFrame(extra)}
    with open(os.path.join(OUT, 'tables.md'), 'w') as f:
        f.write(f'# Within-position pilot: analysis tables\n\nBootstrap {BOOT} reps over positions, permutation {PERM} reps, seed {SEED}. '
                f'Generated by code/analysis.py.\n')
        for name, t in tabs.items():
            t.to_csv(os.path.join(OUT, f'{name}.csv'), index=False)
            f.write(f'\n## {name}\n\n' + t.to_markdown(index=False, floatfmt='.4g') + '\n')
            P(f'\n== {name}\n' + t.to_string(index=False))
    s.drop(columns=['risk']).to_csv(os.path.join(OUT, 'samples_graded.csv.gz'), index=False, compression='gzip')
    open(os.path.join(OUT, 'analysis_log.txt'), 'w').write('\n'.join(log) + '\n')


if __name__ == '__main__':
    main()

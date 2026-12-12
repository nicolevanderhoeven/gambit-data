"""Pre-registered analysis of the within-position confirmation (see ../preregistration.md; this file implements it).

usage: analysis.py <positions>[,<positions>...] <graded_dir>[,<graded_dir>...] <out_dir> <samples> [<samples> ...]
       positions, graded files and samples may be gzipped; a samples file may be the pilot's raw/samples_graded.csv.gz
       env BOOT (default 2000), PERM (default 5000), SEED (default 20261213)

Every statistic is the within-position pilot's (../../within-position-pilot/code/analysis.py), computed per cell, where a
cell is a setting on a position mix (`opus-medium/hard`, `haiku-medium/natural`, ...):
- primary: within-position AUC of output tokens for blunder against non-blunder over all within-position pairs, 95%
  bootstrap CI over positions, two-sided permutation test within positions; Holm over the six confirmation cells (the
  pilot's two cells are reported again but are not in the family: they were tested in the pilot);
- pooled: the same pair-weighted AUC over the informative (cell, position) groups of several cells; the bootstrap
  resamples positions with all of their cells, the permutation shuffles within each group;
- contrasts: Sonnet 5.5 high minus low (same positions: paired bootstrap), and natural minus hard for Haiku 5.5 medium and
  GPT-6 Luna medium (different positions: independent bootstrap).
The within-position AUC is computed with a vectorised form of the pilot's `within` (groups padded to K); on the pilot's
data it gives the pilot's numbers.
"""
import sys, os, json, gzip, warnings
import numpy as np, pandas as pd
from scipy.stats import rankdata, spearmanr, chi2
warnings.filterwarnings('ignore')

POSF, GRADED, OUT = sys.argv[1:4]
SAMPLES = sys.argv[4:]
BOOT = int(os.environ.get('BOOT', 2000)); PERM = int(os.environ.get('PERM', 5000)); SEED = int(os.environ.get('SEED', 20261213))
PRIMARY = 'output_tokens'
SECONDARY = ['reasoning_tokens', 'latency_ms', 'ttft_answer_ms', 'ttfe_ms', 'input_tokens', 'chat_calls', 'tool_calls']
DIFF = ['log_n_near_50', 'log_gap', 'wc_swing_8_14', 'wc_swing_4_14', 'best_changed_8_14', 'best_changed_4_14',
        'frac_blunder_moves', 'frac_ok_wc10', 'abs_eval']
PILOT_CELLS = ['haiku-medium/hard', 'luna-medium/hard']
CONFIRM_CELLS = ['opus-medium/hard', 'gemini-medium/hard', 'sonnet-low/hard', 'sonnet-high/hard',
                 'haiku-medium/natural', 'luna-medium/natural']
POOLS = {'four new settings, hard mix (primary pooled test)': CONFIRM_CELLS[:4],
         'all six settings, hard mix (with the pilot)': CONFIRM_CELLS[:4] + PILOT_CELLS,
         'Haiku and Luna, natural mix': CONFIRM_CELLS[4:]}
# the runner's columns: a CSV from the pilot also carries grades and difficulty, which are rebuilt here instead
RUNNER_COLS = ['setting', 'model', 'effort', 'max_tokens', 'tag', 'position_id', 'sample', 'started_at', 'uci', 'san', 'fallback',
               'illegal_attempts', 'timed_out', 'llm_errors', 'chat_calls', 'tool_calls', 'latency_ms', 'ttfe_ms', 'ttft_answer_ms',
               'first_call_latency_ms', 'input_tokens', 'output_tokens', 'reasoning_tokens', 'finish_length', 'finish_reason',
               'answer_chars', 'refusals', 'cost_usd']


def opener(f):
    return gzip.open(f, 'rt') if f.endswith('.gz') else open(f)


def jsonl(f):
    with opener(f) as fh:
        return [json.loads(l) for l in fh if l.strip()]


def wc(cp):
    c = max(-1000, min(1000, cp)); return 2 / (1 + np.exp(-0.00368208 * c)) - 1


def difficulty_table(rows):
    """The nine measures, built exactly as the pilot's analysis.py (and the Lichess baseline's build_table.py) builds them."""
    out = []
    for r in rows:
        mc, k, best = r['mpv_cp'], r['mpv_k'], r['mpv_cp'][0]
        o = {'position_id': r['position_id'], 'legal_moves': r['legal'], 'd14_cp': r['d14_cp']}
        o['n_near_50'] = sum(1 for c in mc if c >= best - 50)
        o['gap_top2_cp'] = min(500, mc[0] - mc[1]) if k >= 2 else 500
        o['wc_swing_8_14'] = abs(wc(r['d14_cp']) - wc(r['d8_cp'])); o['wc_swing_4_14'] = abs(wc(r['d14_cp']) - wc(r['d4_cp']))
        o['best_changed_8_14'] = int(r['d8_best'] != r['d14_best']); o['best_changed_4_14'] = int(r['d4_best'] != r['d14_best'])
        kd = list(r['kids_d8'].values()); bk = max(kd); drops = [wc(bk) - wc(c) for c in kd]
        o['frac_ok_wc10'] = sum(1 for d in drops if d < 0.1) / len(kd)
        o['frac_blunder_moves'] = sum(1 for d in drops if d >= 0.3) / len(kd)
        out.append(o)
    t = pd.DataFrame(out)
    t['log_n_near_50'] = np.log(t.n_near_50); t['log_gap'] = np.log1p(t.gap_top2_cp); t['abs_eval'] = t.d14_cp.abs() / 100
    return t


def auc(x, y):
    n1 = y.sum(); n0 = len(y) - n1
    if n1 == 0 or n0 == 0: return np.nan
    r = rankdata(x); return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


# ---- grouped data, padded: X, Y, M arrays of shape (groups, K); M marks real samples ----
class G:
    def __init__(self, gs, pos=None):
        self.n = len(gs); K = max((len(x) for x, _ in gs), default=1)
        self.X = np.zeros((self.n, K)); self.Y = np.zeros((self.n, K), dtype=bool); self.M = np.zeros((self.n, K), dtype=bool)
        for i, (x, y) in enumerate(gs):
            self.X[i, :len(x)] = x; self.Y[i, :len(y)] = y.astype(bool); self.M[i, :len(x)] = True
        self.pos = np.array(pos if pos is not None else range(self.n))

    def sub(self, idx):
        g = G.__new__(G); g.n = len(idx); g.X, g.Y, g.M, g.pos = self.X[idx], self.Y[idx], self.M[idx], self.pos[idx]; return g


def within_arr(X, Y, M):
    """Pair-weighted within-position AUC: sum over groups of (#blunder>non-blunder + ties/2) / total pairs."""
    b = Y & M; nb = (~Y) & M
    gt = (X[:, :, None] > X[:, None, :]); eq = (X[:, :, None] == X[:, None, :])
    w = b[:, :, None] & nb[:, None, :]
    num = ((gt + 0.5 * eq) * w).sum(); den = w.sum()
    return (num / den if den else np.nan), den


def within(g):
    return within_arr(g.X, g.Y, g.M)


def boot_ci(g, rng, B=BOOT):
    """Bootstrap over positions: a drawn position brings every group (cell) it has."""
    if g.n == 0: return (np.nan, np.nan)
    upos, inv = np.unique(g.pos, return_inverse=True)
    members = [np.where(inv == i)[0] for i in range(len(upos))]
    a = []
    for _ in range(B):
        draw = rng.integers(0, len(upos), len(upos))
        idx = np.concatenate([members[i] for i in draw])
        a.append(within_arr(g.X[idx], g.Y[idx], g.M[idx])[0])
    return tuple(np.nanpercentile(a, [2.5, 97.5]))


def shuffle_within(g, rng):
    keys = rng.random(g.X.shape); keys[~g.M] = np.inf
    order = np.argsort(keys, axis=1)
    return np.take_along_axis(g.X, order, axis=1)


def perm_p(g, rng, P=PERM):
    if g.n == 0: return np.nan
    obs = within(g)[0] - 0.5; hits = 0
    for _ in range(P):
        if abs(within_arr(shuffle_within(g, rng), g.Y, g.M)[0] - 0.5) >= abs(obs) - 1e-12: hits += 1
    return (hits + 1) / (P + 1)


def groups(df, sig, key='position_id'):
    """Informative groups (at least one blunder and one non-blunder) of the rows with the signal."""
    d = df[df[sig].notna()]
    gs, pos = [], []
    for k, g in d.groupby(key, sort=True):
        y = g.y.values
        if 0 < y.sum() < len(y):
            gs.append((g[sig].values.astype(float), y)); pos.append(g.position_id.iloc[0])
    return G(gs, pos)


def clogit(df, cols):
    """Conditional logit with position strata (fixed effects); returns params, se, llf, n_groups."""
    from statsmodels.discrete.conditional_models import ConditionalLogit
    d = df.dropna(subset=cols)
    d = d[d.groupby('position_id').y.transform(lambda s: 0 < s.sum() < len(s))]
    if d.empty: return None
    try:
        m = ConditionalLogit(d.y.values, d[cols].values.astype(float), groups=d.position_id.values).fit(disp=0)
    except (ValueError, np.linalg.LinAlgError) as e:
        print('clogit failed:', cols, e); return None
    return {'params': dict(zip(cols, m.params)), 'se': dict(zip(cols, m.bse)), 'llf': m.llf, 'n_groups': d.position_id.nunique(), 'n': len(d)}


def holm(ps):
    order = np.argsort(ps); m = len(ps); adj = np.empty(m); run = 0.0
    for r, i in enumerate(order):
        run = max(run, (m - r) * ps[i]); adj[i] = min(1.0, run)
    return adj


def pooled_auc(df, sig, rng, strata=None):
    """AUC ignoring position (strata=None) or pooled within strata; CI by bootstrap over positions (the pilot's)."""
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


def load_samples(f):
    if '.csv' in f:
        d = pd.read_csv(f)
        return d[[c for c in RUNNER_COLS if c in d.columns]]
    return pd.DataFrame(jsonl(f))


def main():
    os.makedirs(OUT, exist_ok=True)
    rng = np.random.default_rng(SEED)
    pos = pd.DataFrame([r for f in POSF.split(',') for r in jsonl(f)]).drop_duplicates('position_id')
    pos['mix'] = pos['mix'].fillna('hard') if 'mix' in pos else 'hard'   # the pilot's positions are the hard mix
    gr = pd.concat([pd.DataFrame(jsonl(os.path.join(d, f))) for d in GRADED.split(',') for f in os.listdir(d) if f.startswith('moves_graded')])
    gr = gr.drop_duplicates(['position_id', 'uci'])
    dt = difficulty_table([r for d in GRADED.split(',') for f in os.listdir(d) if f.startswith('difficulty') for r in jsonl(os.path.join(d, f))])
    dt = dt.drop_duplicates('position_id')
    s = pd.concat([load_samples(f) for f in SAMPLES], ignore_index=True)
    s = s.merge(gr, on=['position_id', 'uci'], how='left', validate='many_to_one')
    s = s.merge(pos[['position_id', 'stratum', 'risk', 'move_number', 'legal_moves', 'mix']], on='position_id', how='left')
    s = s.merge(dt[['position_id', 'd14_cp'] + DIFF], on='position_id', how='left')
    assert s['class'].notna().all(), 'ungraded samples'
    assert s['mix'].notna().all(), 'samples of unknown positions'
    s['refusals'] = s['refusals'].fillna(0) if 'refusals' in s else 0
    s['cell'] = s.setting + '/' + s.mix
    s['y'] = (s['class'] == 'blunder').astype(int)
    s['y_mistake'] = s['class'].isin(['blunder', 'mistake']).astype(int)
    s['contested'] = s.d14_cp.abs() <= 400
    log = []; P = lambda *a: (log.append(' '.join(str(x) for x in a)), print(*a))
    P(f'samples {len(s)}; positions {s.position_id.nunique()}; contested positions {s[s.contested].position_id.nunique()}; cells {sorted(s.cell.unique())}')

    desc, prim, sec, strat, sens, extra = [], [], [], [], [], []
    kept_by = {}
    cells = [c for c in PILOT_CELLS + CONFIRM_CELLS if c in set(s.cell)]
    for cell in cells:
        d0 = s[(s.cell == cell) & s.contested]
        kept = d0[~d0.fallback.astype(bool)].copy()
        cnt = kept.groupby(['position_id', 'uci']).uci.transform('size'); tot = kept.groupby('position_id').uci.transform('size')
        kept['vote_loo'] = np.where(tot > 1, (cnt - 1) / (tot - 1).clip(lower=1), np.nan)
        kept['minority'] = 1 - kept.vote_loo
        kept['log_out'] = np.log(kept.output_tokens.clip(lower=1))
        dev = kept.log_out - kept.groupby('position_id').log_out.transform('mean')
        kept['z_log_out'] = dev / dev.std()
        kept_by[cell] = kept
        pbr = kept.groupby('position_id').y.mean()
        g = groups(kept, PRIMARY)
        desc.append({
            'cell': cell, 'role': 'pilot' if cell in PILOT_CELLS else 'confirm', 'model': ','.join(sorted(d0.model.unique())),
            'samples': len(d0), 'kept': len(kept), 'fallback': int(d0.fallback.astype(bool).sum()),
            'refusal_samples': int((d0.refusals > 0).sum()),
            'illegal_attempt_samples': int((d0.illegal_attempts > 0).sum()), 'finish_length': int(d0.finish_length.astype(bool).sum()),
            'llm_error_samples': int((d0.llm_errors > 0).sum()), 'positions': d0.position_id.nunique(),
            'blunder_rate': round(kept.y.mean(), 4), 'mistake_or_worse_rate': round(kept.y_mistake.mean(), 4),
            'informative_positions': g.n, 'within_pairs': int(within(g)[1]),
            'positions_all_blunder': int((pbr == 1).sum()), 'positions_no_blunder': int((pbr == 0).sum()),
            'distinct_moves_per_position_mean': round(kept.groupby('position_id').uci.nunique().mean(), 2),
            'median_output_tokens': kept.output_tokens.median(), 'median_reasoning_tokens': kept.reasoning_tokens.median(),
            'median_latency_s': round(kept.latency_ms.median() / 1000, 2), 'median_ttft_answer_s': round(kept.ttft_answer_ms.median() / 1000, 2),
            'cost_usd': round(d0.cost_usd.sum(), 4),
            'within_position_sd_log_out': round(dev.std(), 3),
            'between_position_sd_log_out': round(kept.groupby('position_id').log_out.mean().std(), 3),
        })
        a, w = within(g); lo, hi = boot_ci(g, rng); p = perm_p(g, rng)
        cl = clogit(kept, ['z_log_out'])
        pa, pci = pooled_auc(kept, PRIMARY, rng)
        ma, mci = pooled_auc(kept, PRIMARY, rng, strata='stratum')
        prim.append({'cell': cell, 'role': 'pilot' if cell in PILOT_CELLS else 'confirm', 'signal': PRIMARY,
                     'within_auc': a, 'ci_lo': lo, 'ci_hi': hi, 'p_perm': p, 'informative_positions': g.n, 'pairs': int(w),
                     'clogit_or_per_sd': np.exp(cl['params']['z_log_out']) if cl else np.nan,
                     'clogit_or_lo': np.exp(cl['params']['z_log_out'] - 1.96 * cl['se']['z_log_out']) if cl else np.nan,
                     'clogit_or_hi': np.exp(cl['params']['z_log_out'] + 1.96 * cl['se']['z_log_out']) if cl else np.nan,
                     'pooled_auc': pa, 'pooled_lo': pci[0], 'pooled_hi': pci[1],
                     'stratum_matched_auc': ma, 'stratum_matched_lo': mci[0], 'stratum_matched_hi': mci[1]})
        for sig in SECONDARY + ['minority']:
            g2 = groups(kept, sig); a2, w2 = within(g2); l2, h2 = boot_ci(g2, rng, B=min(BOOT, 1000))
            sec.append({'cell': cell, 'signal': sig, 'within_auc': a2, 'ci_lo': l2, 'ci_hi': h2, 'informative_positions': g2.n, 'pairs': int(w2)})
        for st, ds in kept.groupby('stratum'):
            g3 = groups(ds, PRIMARY); a3, w3 = within(g3); l3, h3 = boot_ci(g3, rng, B=min(BOOT, 1000))
            strat.append({'cell': cell, 'stratum': int(st), 'positions': ds.position_id.nunique(), 'blunder_rate': round(ds.y.mean(), 4),
                          'within_auc': a3, 'ci_lo': l3, 'ci_hi': h3, 'informative_positions': g3.n, 'pairs': int(w3)})
        variants = {
            'no illegal-attempt samples': kept[kept.illegal_attempts == 0],
            'no capped samples': kept[~kept.finish_length.astype(bool)],
            'no llm-error samples': kept[kept.llm_errors == 0],
            'no refusal samples': kept[kept.refusals == 0],
            'fallbacks included': d0.assign(y=(d0['class'] == 'blunder').astype(int)),
            'positions with all 8 kept': kept[kept.groupby('position_id').uci.transform('size') == 8],
            'label: mistake or worse (drop >= 0.2)': kept.assign(y=kept.y_mistake),
            'single chat call only': kept[kept.chat_calls == 1],
        }
        if cell.endswith('/hard') and cell not in PILOT_CELLS:
            variants['pilot positions only (p...)'] = kept[kept.position_id.str.startswith('p')]
            variants['extra positions only (h...)'] = kept[kept.position_id.str.startswith('h')]
        for name, dv in variants.items():
            g4 = groups(dv, PRIMARY); a4, w4 = within(g4); l4, h4 = boot_ci(g4, rng, B=min(BOOT, 1000))
            sens.append({'cell': cell, 'variant': name, 'samples': len(dv), 'within_auc': a4, 'ci_lo': l4, 'ci_hi': h4,
                         'informative_positions': g4.n, 'pairs': int(w4)})
        gaps = []
        for i in range(g.n):
            x, y = g.X[i, g.M[i]], g.Y[i, g.M[i]].astype(int)
            gaps.append(y[x == x.max()].mean() - y[x == x.min()].mean())
        gaps = np.array(gaps)
        gb = [gaps[rng.integers(0, len(gaps), len(gaps))].mean() for _ in range(BOOT)] if len(gaps) else [np.nan]
        kk = kept.dropna(subset=['vote_loo']).copy()
        kk['z_minority'] = (kk.minority - kk.minority.mean()) / kk.minority.std()
        c1 = clogit(kk, ['z_minority']); c2 = clogit(kk, ['z_minority', 'z_log_out'])
        lr = 2 * (c2['llf'] - c1['llf']) if c1 and c2 else np.nan
        pm = kept.groupby('position_id').agg(mean_log_out=('log_out', 'mean'), br=('y', 'mean'), risk=('risk', 'first'))
        rho_br = spearmanr(pm.mean_log_out, pm.br); rho_risk = spearmanr(pm.mean_log_out, pm.risk)
        extra.append({'cell': cell,
                      'hassid_gap_longest_minus_shortest': gaps.mean() if len(gaps) else np.nan,
                      'hassid_lo': np.nanpercentile(gb, 2.5), 'hassid_hi': np.nanpercentile(gb, 97.5), 'hassid_positions': len(gaps),
                      'clogit_minority_or': np.exp(c1['params']['z_minority']) if c1 else np.nan,
                      'clogit_both_minority_or': np.exp(c2['params']['z_minority']) if c2 else np.nan,
                      'clogit_both_tokens_or': np.exp(c2['params']['z_log_out']) if c2 else np.nan,
                      'lr_tokens_over_minority': lr, 'lr_p': chi2.sf(lr, 1) if lr == lr else np.nan,
                      'spearman_posmean_tokens_vs_blunder_rate': rho_br.statistic, 'spearman_p1': rho_br.pvalue,
                      'spearman_posmean_tokens_vs_risk_index': rho_risk.statistic, 'spearman_p2': rho_risk.pvalue,
                      'positions': len(pm)})
    prim = pd.DataFrame(prim)
    fam = prim.role == 'confirm'
    prim['p_holm'] = np.nan
    if fam.any():
        prim.loc[fam, 'p_holm'] = holm(prim.loc[fam, 'p_perm'].values)

    # pooled tests over several cells: groups are (cell, position)
    pooled = []
    for name, cs in POOLS.items():
        cs = [c for c in cs if c in kept_by]
        if not cs: continue
        dd = pd.concat([kept_by[c] for c in cs]); dd['grp'] = dd.cell + '|' + dd.position_id
        g = groups(dd, PRIMARY, key='grp'); a, w = within(g); lo, hi = boot_ci(g, rng); p = perm_p(g, rng)
        pooled.append({'pool': name, 'cells': ' + '.join(cs), 'within_auc': a, 'ci_lo': lo, 'ci_hi': hi, 'p_perm': p,
                       'informative_groups': g.n, 'positions': len(set(g.pos)), 'pairs': int(w)})

    # contrasts
    contrasts = []
    def cell_g(c): return groups(kept_by[c], PRIMARY)
    if {'sonnet-high/hard', 'sonnet-low/hard'} <= set(kept_by):
        gh, gl = cell_g('sonnet-high/hard'), cell_g('sonnet-low/hard')
        allpos = np.union1d(gh.pos, gl.pos)
        ih = {p: np.where(gh.pos == p)[0] for p in allpos}; il = {p: np.where(gl.pos == p)[0] for p in allpos}
        bs = []
        for _ in range(BOOT):
            draw = allpos[rng.integers(0, len(allpos), len(allpos))]
            a1 = gh.sub(np.concatenate([ih[p] for p in draw]).astype(int)); a0 = gl.sub(np.concatenate([il[p] for p in draw]).astype(int))
            bs.append(within(a1)[0] - within(a0)[0])
        contrasts.append({'contrast': 'Sonnet 5.5 high minus low, hard mix (paired over positions)',
                          'difference': within(gh)[0] - within(gl)[0], 'ci_lo': np.nanpercentile(bs, 2.5), 'ci_hi': np.nanpercentile(bs, 97.5)})
    for st in ('haiku-medium', 'luna-medium'):
        if {f'{st}/natural', f'{st}/hard'} <= set(kept_by):
            gn, gh = cell_g(f'{st}/natural'), cell_g(f'{st}/hard')
            bs = []
            for _ in range(BOOT):
                bs.append(within(gn.sub(rng.integers(0, gn.n, gn.n)))[0] - within(gh.sub(rng.integers(0, gh.n, gh.n)))[0])
            contrasts.append({'contrast': f'{st}: natural minus hard mix (independent positions)',
                              'difference': within(gn)[0] - within(gh)[0], 'ci_lo': np.nanpercentile(bs, 2.5), 'ci_hi': np.nanpercentile(bs, 97.5)})

    tabs = {'descriptives': pd.DataFrame(desc), 'primary': prim, 'pooled': pd.DataFrame(pooled), 'contrasts': pd.DataFrame(contrasts),
            'secondary_signals': pd.DataFrame(sec), 'by_stratum': pd.DataFrame(strat), 'sensitivity': pd.DataFrame(sens),
            'extra': pd.DataFrame(extra)}
    with open(os.path.join(OUT, 'tables.md'), 'w') as f:
        f.write(f'# Within-position confirmation: analysis tables\n\nBootstrap {BOOT} reps over positions, permutation {PERM} reps, seed {SEED}. '
                f'Generated by code/analysis.py.\n')
        for name, t in tabs.items():
            t.to_csv(os.path.join(OUT, f'{name}.csv'), index=False)
            f.write(f'\n## {name}\n\n' + t.to_markdown(index=False, floatfmt='.4g') + '\n')
            P(f'\n== {name}\n' + t.to_string(index=False))
    s.drop(columns=['risk']).to_csv(os.path.join(OUT, 'samples_graded.csv.gz'), index=False, compression='gzip')
    open(os.path.join(OUT, 'analysis_log.txt'), 'w').write('\n'.join(log) + '\n')


if __name__ == '__main__':
    main()

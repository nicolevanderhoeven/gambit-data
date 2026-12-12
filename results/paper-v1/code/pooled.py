"""Pooled matched AUC across settings or models: overall, by difficulty band, with finer bands, by game stage, and the
nine-setting step-up. These are the analyses behind the earlier pooled-AUC, difficulty-breakdown and step-up tables,
gathered here unchanged in method:

- units: an OG setting (release tag) or a Kaggle model; units with fewer than 30 contested blunders are left out;
- difficulty index: per unit, out-of-fold logistic blunder risk from the nine Stockfish measures (estimators.oof);
- strata nest inside a unit: unit x 11 move-number bins x difficulty tertile ("m11xdiff"); finer bands use quintiles or
  deciles of the same index; a difficulty band (easy / medium / hard = tertile 0 / 1 / 2) keeps the move-number bins;
  a game stage (opening 1-15, middlegame 16-40, endgame 41+, full-move number) adds the stage to the stratum key, which
  splits the 13-16 bin at 15|16;
- the difficulty index itself is scored within unit x move bin ("m11") or within unit only ("unit": unmatched);
- OG reasoning tokens pool only the settings that recorded them (the nine real-2 and real-3 settings);
- 95% interval: B resamples of whole games, seeded by the job's name (crc32), as before.
"""
import zlib, warnings, multiprocessing as mp
import numpy as np, pandas as pd
from estimators import auc, pooled, groups_of, qbin, mbin, oof, DIFF
warnings.filterwarnings('ignore')

STAGES = {'opening': (1, 15), 'middlegame': (16, 40), 'endgame': (41, 999)}
BANDS = ['easy', 'medium', 'hard']


def add_diff(df):
    df['log_n_near_50'] = np.log(df.n_near_50); df['log_gap'] = np.log1p(df.gap_top2_cp); df['abs_eval'] = df.eval_before_cp.abs() / 100
    return df


def load_og(repo):
    pos = pd.read_parquet(f'{repo}/hf/positions/difficulty.parquet').drop_duplicates('fen').set_index('fen')
    m = pd.concat([pd.read_parquet(f'{repo}/hf/moves/real-{i}.parquet') for i in (1, 2, 3)], ignore_index=True)
    m = m[m.contested].copy()
    m = m.join(pos, on='fen_before', how='inner', rsuffix='_d')
    m['game_id'] = m.run + '|' + m.game_id; m['y'] = (m['class'] == 'blunder').astype(float)
    m['log_latency'] = np.log1p(m.latency_ms); m['log_out_tok'] = np.log1p(m.output_tokens); m['log_reason'] = np.log1p(m.reasoning_tokens)
    m['n_calls'] = m.chat_calls.astype(float); m['tool_calls'] = m.tool_calls.astype(float); m['illegal_attempts'] = m.illegal_attempts.astype(float)
    m['unit'] = m.run
    return add_diff(m).reset_index(drop=True)


def load_kg(repo):
    raw = f'{repo}/results/kaggle-replication/raw'
    pos = pd.read_csv(f'{raw}/kaggle_positions.csv.gz').drop_duplicates('pos_id').set_index('pos_id')
    m = pd.read_csv(f'{raw}/kaggle_moves.csv.gz', low_memory=False)
    m = m[m.has_calls.astype(bool) & (m.eval_before_cp.abs() <= 400)].copy()
    m = m.join(pos, on='pos_before', how='inner', rsuffix='_d')
    m['game_id'] = m.episode_id.astype(str); m['y'] = (m['class'] == 'blunder').astype(float)
    m['log_latency'] = np.log1p(m.latency_s * 1000); m['log_ttft'] = np.log1p(m.ttft_s.fillna(m.latency_s) * 1000)
    m['log_out_tok'] = np.log1p(m.gen_tokens); m['log_reason'] = np.log1p(m.reasoning_tokens); m['n_calls'] = m.n_calls.astype(float)
    m['unit'] = m.agent
    return add_diff(m).reset_index(drop=True)


def prep(df, min_blunders=30):
    parts = []
    for u, d in df.groupby('unit', sort=True):
        d = d.copy()
        if d.y.sum() < min_blunders: continue
        d['dindex'] = oof(d, DIFF); d['tert'] = qbin(d.dindex.values, 3)
        d['q5'] = qbin(d.dindex.values, 5); d['q10'] = qbin(d.dindex.values, 10); parts.append(d)
    A = pd.concat(parts, ignore_index=True)
    A['has_reason'] = (A.groupby('unit').reasoning_tokens.transform('max') > 0).values
    A['mb'] = mbin(A.move_number.values); A['u'] = pd.factorize(A.unit)[0]
    A['stage'] = np.select([A.move_number <= 15, A.move_number <= 40], [0, 1], 2)
    A['s_main'] = A.u * 100000 + A.mb * 100 + A.tert
    A['s_stage'] = A.u * 100000 + A.mb * 1000 + A.stage * 100 + A.tert
    A['s_q5'] = A.u * 100000 + A.mb * 100 + A.q5
    A['s_q10'] = A.u * 100000 + A.mb * 100 + A.q10
    A['s_m11'] = A.u * 100000 + A.mb * 100
    A['s_unit'] = A.u * 100000
    return A


def selection(A, sel):
    if sel == 'all': return np.ones(len(A), bool)
    if sel in STAGES: lo, hi = STAGES[sel]; return ((A.move_number >= lo) & (A.move_number <= hi)).values
    if sel in BANDS: return (A.tert == BANDS.index(sel)).values
    raise KeyError(sel)


def strata(A, sel, strat):
    staged = sel in STAGES
    if strat == 'm11xdiff': return (A.s_stage if staged else A.s_main).values
    if strat == 'm11xq5': return A.s_q5.values
    if strat == 'm11xq10': return A.s_q10.values
    if strat == 'm11': return (A.s_m11.values * 10 + A.stage.values) if staged else A.s_m11.values
    if strat == 'unit': return (A.s_unit.values * 10 + A.stage.values) if staged else A.s_unit.values
    raise KeyError(strat)


_CTX = {}


def _job(j):
    name, fc, sel, strat = j
    A, boot_n = _CTX['A'], _CTX['B']
    y = A.y.values; groups = _CTX['groups']; full = np.arange(len(A))
    m = selection(A, sel)
    if fc == 'log_reason': m = m & A.has_reason.values
    s = strata(A, sel, strat); x = A[fc].values
    a, cov = pooled(x, y, s, full[m])
    rng = np.random.default_rng(zlib.crc32(f'{name}|{fc}|{sel}|{strat}'.encode()))
    out = []
    for _ in range(boot_n):
        r = rng.integers(0, len(groups), len(groups)); ix = np.concatenate([groups[k] for k in r]); out.append(pooled(x, y, s, ix[m[ix]])[0])
    lo, hi = np.nanpercentile(np.array(out, float), [2.5, 97.5])
    return dict(study=name, signal=fc, selection=sel, strata=strat, auc=a, lo=lo, hi=hi, pair_coverage=cov,
                units=int(A.u[m].nunique()), contested=int(m.sum()), blunders=int(y[m].sum()), games=int(A.game_id[m].nunique()))


def run_jobs(A, name, jobs, boot_n, nproc):
    _CTX.update(A=A, B=boot_n, groups=groups_of(A.game_id.values))
    with mp.get_context('fork').Pool(nproc) as pool:
        rows = pool.map(_job, [(name,) + j for j in jobs], chunksize=1)
    return pd.DataFrame(rows)


def band_counts(A, name):
    y = A.y.values; rows = []
    for b, lab in enumerate(BANDS):
        m = (A.tert == b).values
        rows.append(dict(study=name, band=lab, contested=int(m.sum()), blunders=int(y[m].sum()), share_of_blunders=y[m].sum() / y.sum()))
    return pd.DataFrame(rows)


def step_up(A, boot_n=1000):
    """Nine-setting step-up of the explorer Page: out-of-fold logistic AUC of position, + difficulty index, + latency,
    + reasoning tokens (latency and reasoning z-scored within setting), predictions pooled across the nine settings that
    recorded reasoning tokens; 95% interval from resampling games (seed 7)."""
    D = A[A.has_reason].reset_index(drop=True).copy()
    D['log_legal'] = np.log(D.legal_move_count.astype(float)); D['in_check_f'] = D.in_check.astype(float)
    D['mat'] = D.material_balance.astype(float); D['mn'] = D.move_number.astype(float)
    for c, o in (('log_latency', 'z_lat'), ('log_reason', 'z_reas')):
        g = D.groupby('unit')[c]; sd = g.transform('std').replace(0, np.nan)
        D[o] = ((D[c] - g.transform('mean')) / sd).fillna(0.0)
    BOARD = ['mn', 'log_legal', 'in_check_f', 'mat']
    M = {'position': BOARD, 'position + difficulty': BOARD + ['dindex'], 'position + difficulty + latency': BOARD + ['dindex', 'z_lat'],
         'position + difficulty + latency + reasoning tokens': BOARD + ['dindex', 'z_lat', 'z_reas']}
    y = D.y.values; groups = groups_of(D.game_id.values)
    P = {k: oof(D, c) for k, c in M.items()}
    rng = np.random.default_rng(7); draws = []
    for _ in range(boot_n):
        r = rng.integers(0, len(groups), len(groups)); draws.append(np.concatenate([groups[k] for k in r]))
    rows = []
    for k in M:
        bs = np.array([auc(P[k][ix], y[ix]) for ix in draws]); lo, hi = np.percentile(bs, [2.5, 97.5])
        rows.append(dict(model=k, auc=auc(P[k], y), lo=lo, hi=hi, contested=len(D), blunders=int(y.sum()), games=int(D.game_id.nunique()), settings=int(D.unit.nunique())))
    return pd.DataFrame(rows)

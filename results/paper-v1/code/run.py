"""Frozen numbers for the Observability Gambit paper (arXiv v1): one entry point, public inputs only.

usage (from the repo root):
    uv run --python 3.12 --with pandas==3.1.2,pyarrow==26.0.1,scikit-learn==1.9.1,scipy==1.18.1,numpy==2.2.4 python results/paper-v1/code/run.py [--boot 200] [--work DIR] [--nproc 4]

Inputs, all in this repo (the source of the two Hugging Face datasets) or committed alongside this script:
    hf/moves/real-{1,2,3}.parquet, hf/games/real-{1,2,3}.parquet, hf/positions/difficulty.parquet   (OG, 14 settings)
    results/kaggle-replication/raw/kaggle_{moves,positions}.csv.gz                                    (Kaggle, 43 models)
    results/lichess-human-baseline/raw/lichess_{moves,positions}.csv.gz                               (Lichess humans)
    results/paper-v1/raw/judge_{moves,scores}.csv.gz                                                   (judge scores)

Steps (each writes into --work, default results/paper-v1/work/, which git ignores):
    1. og, kaggle, lichess: rebuild each study's analysis input from the public files (prepare.py), then run the
       existing per-unit scripts unchanged: results/kaggle-replication/code/analysis.py for OG (one "model" per
       setting) and for Kaggle, results/lichess-human-baseline/code/analysis.py for Lichess;
    2. pooled: pooled matched AUC across OG's 14 and 9 settings and Kaggle's 43 models, by difficulty band, finer bands,
       game stage, and the nine-setting step-up (pooled.py);
    3. judges: the judge sample and its follow-ups (judges.py);
    4. table: paper_numbers.csv and paper_numbers.md, one row per number the paper quotes.
--steps runs a subset; finished step outputs in --work are reused unless --fresh.
"""
import argparse, json, os, subprocess, sys, time
# One BLAS / OpenMP thread per process: the analyses fork worker pools, and forking after a threaded BLAS has started
# deadlocks on macOS. Set before numpy loads; the child scripts inherit it.
for _v in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(_v, '1')
import numpy as np, pandas as pd
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUTDIR = os.path.abspath(os.path.join(HERE, '..'))
import prepare, pooled as P, judges as J  # noqa: E402

LABEL = {'real-1-claude-haiku-4-5': 'Haiku 4.5 (real-1, no thinking)', 'real-1-gpt-5.4-mini': 'gpt-5.4-mini (real-1, reasoning off)',
         'real-1-claude-sonnet-5-5': 'Sonnet 5.5 (real-1)', 'real-1-claude-haiku-5-5': 'Haiku 5.5 (real-1)', 'real-1-qwen3-14b-awq': 'Qwen3-14B (real-1, thinking off)',
         'real-2-claude-haiku-5-5': 'Haiku 5.5 medium (real-2)', 'real-2-gpt-5.4-mini': 'gpt-5.4-mini low (real-2)',
         'real-3-claude-haiku-5-5-low': 'Haiku 5.5 low (real-3)', 'real-3-claude-haiku-5-5-high': 'Haiku 5.5 high (real-3)',
         'real-3-claude-sonnet-5-5-medium': 'Sonnet 5.5 medium (real-3)', 'real-3-claude-opus-5-5-medium': 'Opus 5.5 medium (real-3)',
         'real-3-gpt-6-luna-low': 'GPT-6 Luna low (real-3)', 'real-3-gpt-6-luna-medium': 'GPT-6 Luna medium (real-3)', 'real-3-gpt-6-luna-high': 'GPT-6 Luna high (real-3)'}
SIGNAL = {'log_latency': 'latency', 'log_out_tok': 'output tokens', 'log_reason': 'reasoning tokens', 'log_ttft': 'time to first token',
          'n_calls': 'number of LLM calls', 'tool_calls': 'tool calls', 'illegal_attempts': 'illegal-move retries', 'dindex': 'difficulty index alone'}
STRATA = {'m11xdiff': 'move bin x difficulty tertile', 'm11': 'move bin only', 'unit': 'unmatched (within setting or model)',
          'm11xq5': 'move bin x difficulty quintile', 'm11xq10': 'move bin x difficulty decile', 'm11xeng': 'move bin x engine-only difficulty tertile',
          'm11xd5': 'move bin x difficulty quintile', 'm11xd10': 'move bin x difficulty decile', 'cell': 'unmatched (within rating band x speed)'}
OG14 = 'OG, 14 settings'; OG9 = 'OG, 9 settings with reasoning recorded (real-2, real-3)'; KG = 'Kaggle, 43 models'; LI = 'Lichess humans'


def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)


def step_done(path): return os.path.exists(path)


def run_script(script, args, out):
    os.makedirs(out, exist_ok=True)
    with open(f'{out}/analysis_log.txt', 'w') as f:
        subprocess.run([sys.executable, '-I', script] + args, check=True, stdout=f, stderr=subprocess.STDOUT, cwd=out)


def step_study(name, work, boot):
    w = f'{work}/{name}'; os.makedirs(w, exist_ok=True)
    if not step_done(f'{w}/inputs.json'):
        log(name, 'preparing inputs'); info = getattr(prepare, name)(REPO, w)
        json.dump(info, open(f'{w}/inputs.json', 'w'), indent=1)
    if name == 'lichess':
        if not step_done(f'{w}/out/lichess_matched_auc.csv'):
            log(name, 'running results/lichess-human-baseline/code/analysis.py')
            run_script(f'{REPO}/results/lichess-human-baseline/code/analysis.py', [f'{w}/graded_moves.jsonl.gz', f'{w}/difficulty_table.csv', f'{w}/out', str(boot)], f'{w}/out')
    else:
        if not step_done(f'{w}/out/kaggle_pooled.csv'):
            log(name, 'running results/kaggle-replication/code/analysis.py')
            run_script(f'{REPO}/results/kaggle-replication/code/analysis.py',
                       [f'{w}/graded_moves.jsonl.gz', f'{w}/difficulty_table.csv', f'{REPO}/results/kaggle-replication/og_run_overall.csv', f'{w}/out', str(boot)], f'{w}/out')
    log(name, 'done')


POOLED_OG = ([(s, 'all', 'm11xdiff') for s in ['log_latency', 'log_out_tok', 'log_reason', 'n_calls', 'tool_calls', 'illegal_attempts']]
             + [('log_latency', 'all', 'm11xq5'), ('log_latency', 'all', 'm11xq10')]
             + [(s, b, 'm11xdiff') for s in ['log_latency', 'log_out_tok', 'log_reason'] for b in P.BANDS]
             + [('log_latency', st, 'm11xdiff') for st in P.STAGES]
             + [('dindex', 'all', 'm11'), ('dindex', 'all', 'unit')])
POOLED_OG9 = ([(s, 'all', 'm11xdiff') for s in ['log_latency', 'log_out_tok', 'log_reason']]
              + [('log_latency', b, 'm11xdiff') for b in P.BANDS] + [('dindex', 'all', 'm11'), ('dindex', 'all', 'unit')])
POOLED_KG = ([('log_latency', 'all', 'm11xdiff'), ('log_latency', 'all', 'm11xq5'), ('log_latency', 'all', 'm11xq10')]
             + [(s, b, 'm11xdiff') for s in ['log_latency', 'log_out_tok', 'log_reason', 'log_ttft'] for b in P.BANDS]
             + [('log_latency', st, 'm11xdiff') for st in P.STAGES]
             + [('dindex', 'all', 'm11'), ('dindex', 'all', 'unit')])


def step_pooled(work, boot, nproc):
    w = f'{work}/pooled'; os.makedirs(w, exist_ok=True)
    if not step_done(f'{w}/og.csv'):
        log('pooled: OG'); A = P.prep(P.load_og(REPO))
        P.run_jobs(A, OG14, POOLED_OG, boot, nproc).to_csv(f'{w}/og.csv', index=False)
        P.band_counts(A, OG14).to_csv(f'{w}/og_bands.csv', index=False)
        A9 = A[A.has_reason].reset_index(drop=True)
        P.run_jobs(A9, OG9, POOLED_OG9, boot, nproc).to_csv(f'{w}/og9.csv', index=False)
        log('pooled: OG step-up'); P.step_up(A).to_csv(f'{w}/og9_stepup.csv', index=False)
        m = A[A.unit == 'real-3-claude-sonnet-5-5-medium']; t = m.reasoning_tokens > 0
        pd.DataFrame([dict(contested=len(m), thought=int(t.sum()), rate_thought=m.y[t].mean(), rate_not=m.y[~t].mean())]).to_csv(f'{w}/og_adaptive.csv', index=False)
    if not step_done(f'{w}/kg.csv'):
        log('pooled: Kaggle'); A = P.prep(P.load_kg(REPO))
        P.run_jobs(A, KG, POOLED_KG, boot, nproc).to_csv(f'{w}/kg.csv', index=False)
        P.band_counts(A, KG).to_csv(f'{w}/kg_bands.csv', index=False)
    log('pooled done')


def step_judges(work):
    w = f'{work}/judges'; os.makedirs(w, exist_ok=True)
    if step_done(f'{w}/main.csv'): return
    mv, sc = J.load(f'{OUTDIR}/raw/judge_moves.csv.gz', [f'{OUTDIR}/raw/judge_scores.csv.gz'])
    log('judges: main table'); T, c = J.main_table(mv, sc); T.to_csv(f'{w}/main.csv', index=False); json.dump(c, open(f'{w}/main_counts.json', 'w'))
    log('judges: follow-ups'); F, c = J.followups(mv, sc); F.to_csv(f'{w}/followups.csv', index=False); json.dump(c, open(f'{w}/followups_counts.json', 'w'))


# ------------------------------------------------------------------ the table
ROWS = []


def row(id_, section, quantity, value, lo=None, hi=None, n_moves=None, n_blunders=None, units=None, pool='', strata='', length='', kind='AUC', note=''):
    f = lambda v: None if v is None or (isinstance(v, float) and np.isnan(v)) else v
    ROWS.append(dict(id=id_, section=section, quantity=quantity, value=f(value), lo=f(lo), hi=f(hi), kind=kind, n_moves=f(n_moves), n_blunders=f(n_blunders),
                     units=f(units), pool=pool, strata=strata, length_measure=length, note=note))


def build_table(work):
    og_info = json.load(open(f'{work}/og/inputs.json')); kg_info = json.load(open(f'{work}/kaggle/inputs.json')); li_info = json.load(open(f'{work}/lichess/inputs.json'))
    ogm = pd.read_csv(f'{work}/og/out/kaggle_per_model.csv'); ogp = pd.read_csv(f'{work}/og/out/kaggle_pooled.csv')
    kgm = pd.read_csv(f'{work}/kaggle/out/kaggle_per_model.csv'); kgp = pd.read_csv(f'{work}/kaggle/out/kaggle_pooled.csv')
    po = pd.read_csv(f'{work}/pooled/og.csv'); po9 = pd.read_csv(f'{work}/pooled/og9.csv'); pk = pd.read_csv(f'{work}/pooled/kg.csv')
    ob = pd.read_csv(f'{work}/pooled/og_bands.csv'); kb = pd.read_csv(f'{work}/pooled/kg_bands.csv')
    st = pd.read_csv(f'{work}/pooled/og9_stepup.csv'); ad = pd.read_csv(f'{work}/pooled/og_adaptive.csv').iloc[0]
    lm = pd.read_csv(f'{work}/lichess/out/lichess_matched_auc.csv'); lg = pd.read_csv(f'{work}/lichess/out/lichess_heldout_gain.csv')
    ld = pd.read_csv(f'{work}/lichess/out/lichess_difficulty_auc.csv'); lc = pd.read_csv(f'{work}/lichess/out/lichess_per_cell.csv')
    lo_ = pd.read_csv(f'{work}/lichess/out/lichess_odds_ratios.csv')
    jm = pd.read_csv(f'{work}/judges/main.csv'); jf = pd.read_csv(f'{work}/judges/followups.csv')
    jc = json.load(open(f'{work}/judges/main_counts.json')); fc = json.load(open(f'{work}/judges/followups_counts.json'))

    # ---- datasets
    S = '1 Datasets'
    row('og.games', S, 'OG games against Stockfish (UCI_Elo 1400)', og_info['games'], kind='count', pool=OG14)
    row('og.moves', S, 'OG agent moves', og_info['moves'], kind='count', pool=OG14)
    row('og.contested', S, 'OG moves in contested positions (|eval| <= 400 cp)', og_info['contested'], kind='count', pool=OG14)
    row('og.blunders', S, 'OG contested blunders (win-chance drop >= 0.3)', og_info['blunders_contested'], kind='count', pool=OG14)
    row('og.positions', S, 'OG contested positions with difficulty measures', og_info['contested_positions'], kind='count', pool=OG14)
    row('og.models', S, 'OG models / settings', f"{og_info['models']} / {og_info['settings']}", kind='count', pool=OG14)
    n9 = po9[(po9.signal == 'log_latency') & (po9.selection == 'all')].iloc[0]
    row('og9.contested', S, 'OG nine thinking settings: contested moves / blunders / games', f"{n9.contested:,} / {n9.blunders:,} / {n9.games:,}", kind='count', pool=OG9)
    row('kg.episodes', S, 'Kaggle Game Arena episodes replayed', kg_info['episodes'], kind='count', pool=KG)
    row('kg.moves', S, 'Kaggle LLM moves graded (Stockfish 15.1, depth 14)', kg_info['moves'], kind='count', pool=KG)
    row('kg.moves_calls', S, 'Kaggle moves with call telemetry', kg_info['moves_with_calls'], kind='count', pool=KG)
    row('kg.positions', S, 'Kaggle unique positions graded', kg_info['positions'], kind='count', pool=KG)
    kall = kgp[(kgp.subset == 'all models') & (kgp.signal == 'log_latency') & (kgp.strata == 'm11xdiff')].iloc[0]
    row('kg.contested', S, 'Kaggle contested moves with telemetry / blunders', f"{kall.contested:,} / {kall.blunders:,}", kind='count', pool=KG, units=int(kall.models))
    row('kg.contested_positions', S, 'Kaggle contested positions with difficulty measures', kg_info['difficulty_rows'], kind='count', pool=KG)
    row('li.games', S, 'Lichess games (rated blitz and rapid, three rating bands)', li_info['games'], kind='count', pool=LI)
    lsum = json.loads(open(f'{work}/lichess/out/tables.md').read().split('```')[1])
    row('li.moves', S, 'Lichess human moves kept (both clocks over 60 s; clock jumps below -2 s dropped)', lsum['moves_graded'], kind='count', pool=LI,
        note=f"{li_info['moves']:,} graded, {lsum['moves_dropped_time_below_minus_2s']} dropped")
    row('li.players', S, 'Lichess players', lsum['players'], kind='count', pool=LI)
    la = lm[(lm.scope == 'all bands') & (lm.subset == 'all') & (lm.signal == 'log_time') & (lm.strata == 'm11xdiff') & (lm.cluster == 'game')].iloc[0]
    row('li.contested', S, 'Lichess contested moves / blunders', f"{la.contested:,} / {la.blunders:,}", kind='count', pool=LI)
    row('judge.sample', S, 'Judge sample: contested moves / blunders / best or good (143 per setting, at most 2 per game)', f"{jc['moves']:,} / {jc['blunders']:,} / {jc['best_good']:,}", kind='count', pool='judge sample, 14 settings')
    row('judge.subset', S, 'Judge follow-up subset: moves / blunders / best or good', f"{fc['moves']} / {fc['blunders']} / {fc['best_good']}", kind='count', pool='judge follow-up subset')

    # ---- OG per setting
    S = '2 OG per setting'
    for _, r in ogm.iterrows():
        a = r.agent; L = LABEL[a]; n = dict(n_moves=r.contested, n_blunders=r.blunders, units=1, pool=f'OG setting {a}')
        row(f'og.{a}.rate', S, f'{L}: contested blunder rate', r.rate, kind='share', **n)
        row(f'og.{a}.dindex', S, f'{L}: difficulty index alone, AUC', r.dindex_auc, strata=STRATA['unit'], **n)
        row(f'og.{a}.lat_m11', S, f'{L}: latency, matched on move number only', r.log_latency_m11, r.log_latency_m11_lo, r.log_latency_m11_hi, strata=STRATA['m11'], **n)
        row(f'og.{a}.lat', S, f'{L}: latency, matched on move number and difficulty', r.log_latency_m11xdiff, r.log_latency_m11xdiff_lo, r.log_latency_m11xdiff_hi, strata=STRATA['m11xdiff'], **n)
        row(f'og.{a}.out', S, f'{L}: output tokens, matched', r.log_out_tok_m11xdiff, r.log_out_tok_m11xdiff_lo, r.log_out_tok_m11xdiff_hi, strata=STRATA['m11xdiff'], **n)
        if not pd.isna(r.get('log_reason_m11xdiff', np.nan)):
            row(f'og.{a}.reason', S, f'{L}: reasoning tokens, matched', r.log_reason_m11xdiff, r.log_reason_m11xdiff_lo, r.log_reason_m11xdiff_hi, strata=STRATA['m11xdiff'], **n)
        row(f'og.{a}.gain', S, f'{L}: held-out AUC gain of telemetry over position + difficulty', r.oof_gain, r.oof_gain_lo, r.oof_gain_hi, kind='AUC difference',
            note='grouped 5-fold OOF logistic; telemetry = log latency, output, reasoning and input tokens, calls, length cap', **n)
    lat = ogm.set_index('agent').log_latency_m11xdiff
    think = [a for a in ogm.agent if a not in ('real-1-claude-haiku-4-5', 'real-1-gpt-5.4-mini', 'real-1-qwen3-14b-awq', 'real-3-gpt-6-luna-high')]
    row('og.lat.range_thinking', S, 'Latency matched AUC, range over thinking settings (excl. Luna high)', f"{lat[think].min():.3f} to {lat[think].max():.3f}", kind='range', units=len(think), pool=OG14, strata=STRATA['m11xdiff'])
    row('og.lat.range_all', S, 'Latency matched AUC, range over all 14 settings', f"{lat.min():.3f} to {lat.max():.3f}", kind='range', units=14, pool=OG14, strata=STRATA['m11xdiff'])
    lm11 = ogm.set_index('agent').log_latency_m11
    row('og.lat_m11.range_thinking', S, 'Latency AUC matched on move number only, range over thinking settings (excl. Luna high): the explorer Page measure', f"{lm11[think].min():.3f} to {lm11[think].max():.3f}", kind='range', units=len(think), pool=OG14, strata=STRATA['m11'])
    gn = ogm.set_index('agent').oof_gain
    row('og.gain.range_thinking', S, 'Held-out gain of telemetry, range over thinking settings (excl. Luna high)', f"{gn[think].min():+.3f} to {gn[think].max():+.3f}", kind='range', units=len(think), pool=OG14,
        note='settings whose interval lies above 0: ' + ', '.join(LABEL[a] for a in ogm.agent if ogm.set_index('agent').oof_gain_lo[a] > 0))
    row('og.dindex.range', S, 'Difficulty index alone, range over 14 settings', f"{ogm.dindex_auc.min():.3f} to {ogm.dindex_auc.max():.3f}", kind='range', units=14, pool=OG14, strata=STRATA['unit'])
    row('og.adaptive', S, 'Sonnet 5.5 medium (real-3): contested moves it thought on (reasoning tokens > 0)', f"{int(ad.thought):,} of {int(ad.contested):,}", kind='count', pool='OG setting real-3-claude-sonnet-5-5-medium')
    row('og.adaptive.rates', S, 'Sonnet 5.5 medium: blunder rate when it thought / when it did not', f"{ad.rate_thought:.3f} / {ad.rate_not:.3f}", kind='share', pool='OG setting real-3-claude-sonnet-5-5-medium')

    # ---- OG pooled
    S = '3 OG pooled'
    def prow(df, id_, sig, sel, strat, pool, label):
        r = df[(df.signal == sig) & (df.selection == sel) & (df.strata == strat)].iloc[0]
        row(id_, S if pool != KG else '4 Kaggle', label, r.auc, r.lo, r.hi, n_moves=r.contested, n_blunders=r.blunders, units=r.units, pool=pool, strata=STRATA[strat],
            note=f'pair coverage {r.pair_coverage:.2f}')
    for df, tag, pool in ((po, 'og14', OG14), (po9, 'og9', OG9)):
        for sig in ['log_latency', 'log_out_tok', 'log_reason', 'n_calls', 'tool_calls', 'illegal_attempts']:
            if ((df.signal == sig) & (df.selection == 'all')).any():
                prow(df, f'{tag}.{sig}', sig, 'all', 'm11xdiff', pool, f'Pooled {SIGNAL[sig]}, matched' + (' (nine settings that recorded it)' if sig == 'log_reason' and tag == 'og14' else ''))
        prow(df, f'{tag}.dindex_m11', 'dindex', 'all', 'm11', pool, 'Pooled difficulty index alone, matched on move number only')
        prow(df, f'{tag}.dindex', 'dindex', 'all', 'unit', pool, 'Pooled difficulty index alone, unmatched')
        for b in P.BANDS:
            prow(df, f'{tag}.lat.{b}', 'log_latency', b, 'm11xdiff', pool, f'Pooled latency, {b} difficulty band')
    prow(po, 'og14.lat.q5', 'log_latency', 'all', 'm11xq5', OG14, 'Pooled latency, 5 difficulty bands')
    prow(po, 'og14.lat.q10', 'log_latency', 'all', 'm11xq10', OG14, 'Pooled latency, 10 difficulty bands')
    for s in P.STAGES: prow(po, f'og14.lat.{s}', 'log_latency', s, 'm11xdiff', OG14, f'Pooled latency, {s}')
    for s in ['log_out_tok', 'log_reason']:
        for b in P.BANDS: prow(po, f'og14.{s}.{b}', s, b, 'm11xdiff', OG14, f'Pooled {SIGNAL[s]}, {b} difficulty band')
    hb = ob[ob.band == 'hard'].iloc[0]
    row('og14.hard_share', S, 'Share of OG contested blunders in the hard difficulty band', hb.share_of_blunders, kind='share', n_blunders=hb.blunders, pool=OG14)
    for _, r in st.iterrows():
        row(f"og9.stepup.{r.model.replace(' + ', '+').replace(' ', '_')}", S, f'Step-up (explorer Page): {r.model}', r.auc, r.lo, r.hi, n_moves=r.contested, n_blunders=r.blunders, units=r.settings, pool=OG9,
            strata='none (held-out logistic, folds grouped by game)', note='predictions pooled across settings; 1,000 game resamples')

    # ---- Kaggle
    S = '4 Kaggle'
    lk = kgm.log_latency_m11xdiff
    row('kg.lat.range', S, 'Latency matched AUC, range over 43 models', f"{lk.min():.3f} to {lk.max():.3f}", kind='range', units=len(kgm), pool=KG, strata=STRATA['m11xdiff'])
    row('kg.lat.min_lower', S, 'Lowest lower 95% bound of latency matched AUC over 43 models', kgm.log_latency_m11xdiff_lo.min(), kind='AUC', units=len(kgm), pool=KG, strata=STRATA['m11xdiff'])
    row('kg.lat.models_above', S, 'Models whose latency matched-AUC interval lies above 0.5', f"{int((kgm.log_latency_m11xdiff_lo > 0.5).sum())} of {len(kgm)}", kind='count', pool=KG, strata=STRATA['m11xdiff'])
    for sig in ['log_latency', 'log_reason', 'log_out_tok', 'log_ttft', 'n_calls']:
        for strat in (['m11xdiff', 'm11', 'm11xeng'] if sig == 'log_latency' else ['m11xdiff']):
            r = kgp[(kgp.subset == 'all models') & (kgp.signal == sig) & (kgp.strata == strat)].iloc[0]
            row(f'kg.{sig}.{strat}', S, f'Pooled {SIGNAL[sig]}' + {'m11xdiff': ', matched', 'm11': ', matched on move number only', 'm11xeng': ', matched on engine-only difficulty'}[strat],
                r.auc, r.lo, r.hi, n_moves=r.contested, n_blunders=r.blunders, units=r.models, pool=KG, strata=STRATA[strat])
    row('kg.calls.range', S, 'Number of calls matched AUC, range over models', f"{kgm.n_calls_m11xdiff.min():.3f} to {kgm.n_calls_m11xdiff.max():.3f}", kind='range', units=len(kgm), pool=KG, strata=STRATA['m11xdiff'])
    row('kg.dindex.range', S, 'Difficulty index alone, range over 43 models (unmatched)', f"{kgm.dindex_auc.min():.3f} to {kgm.dindex_auc.max():.3f}", kind='range', units=len(kgm), pool=KG, strata=STRATA['unit'])
    prow(pk, 'kg.dindex', 'dindex', 'all', 'unit', KG, 'Pooled difficulty index alone, unmatched')
    prow(pk, 'kg.dindex_m11', 'dindex', 'all', 'm11', KG, 'Pooled difficulty index alone, matched on move number only')
    prow(pk, 'kg.lat.q5', 'log_latency', 'all', 'm11xq5', KG, 'Pooled latency, 5 difficulty bands')
    prow(pk, 'kg.lat.q10', 'log_latency', 'all', 'm11xq10', KG, 'Pooled latency, 10 difficulty bands')
    for b in P.BANDS:
        for s in ['log_latency', 'log_out_tok', 'log_reason', 'log_ttft']: prow(pk, f'kg.{s}.{b}', s, b, 'm11xdiff', KG, f'Pooled {SIGNAL[s]}, {b} difficulty band')
    for s in P.STAGES: prow(pk, f'kg.lat.{s}', 'log_latency', s, 'm11xdiff', KG, f'Pooled latency, {s}')
    hb = kb[kb.band == 'hard'].iloc[0]
    row('kg.hard_share', S, 'Share of Kaggle contested blunders in the hard difficulty band', hb.share_of_blunders, kind='share', n_blunders=hb.blunders, pool=KG)
    g = kgm.oof_gain
    row('kg.gain.range', S, 'Held-out AUC gain of telemetry over position + difficulty, range over models', f"{g.min():+.3f} to {g.max():+.3f}", kind='range', units=int(g.notna().sum()), pool=KG,
        note=f"models whose interval lies above 0: {int((kgm.oof_gain_lo > 0).sum())} of {int(g.notna().sum())}")
    rs = spearmanr(kgm.med_reason, kgm.log_latency_m11xdiff); rr = spearmanr(kgm.rate, kgm.log_latency_m11xdiff)
    row('kg.rho_reason_auc', S, 'Across models: Spearman of median reasoning tokens with latency matched AUC', rs.statistic, kind='Spearman', units=len(kgm), pool=KG, note=f'p = {rs.pvalue:.3f}')
    row('kg.rho_rate_auc', S, 'Across models: Spearman of contested blunder rate with latency matched AUC', rr.statistic, kind='Spearman', units=len(kgm), pool=KG, note=f'p = {rr.pvalue:.2g}')
    row('kg.rho_lat_diff', S, 'Spearman of latency with the difficulty index within model: median (range)',
        f"{kgm.rho_log_latency_diff.median():.2f} ({kgm.rho_log_latency_diff.min():.2f} to {kgm.rho_log_latency_diff.max():.2f})", kind='Spearman', units=len(kgm), pool=KG)
    for a in ['Claude Opus 5.5', 'Claude Sonnet 5.5', 'Claude Haiku 5.5', 'GPT-6 Luna', 'GPT-5.4 mini']:
        r = kgm[kgm.agent == a].iloc[0]
        row(f"kg.{a.lower().replace(' ', '-')}.lat", S, f'{a} (Kaggle, default effort): latency matched', r.log_latency_m11xdiff, r.log_latency_m11xdiff_lo, r.log_latency_m11xdiff_hi,
            n_moves=r.contested, n_blunders=r.blunders, units=1, pool=f'Kaggle model {a}', strata=STRATA['m11xdiff'])

    # ---- Lichess
    S = '5 Lichess humans'
    def lrow(id_, scope, subset, sig, strat, label, cluster='game'):
        r = lm[(lm.scope == scope) & (lm.subset == subset) & (lm.signal == sig) & (lm.strata == strat) & (lm.cluster == cluster)].iloc[0]
        row(id_, S, label, r.auc, r.lo, r.hi, n_moves=r.contested, n_blunders=r.blunders, pool=f'{LI}, {scope}', strata=STRATA.get(strat, strat))
    lrow('li.time', 'all bands', 'all', 'log_time', 'm11xdiff', 'Time spent, matched')
    lrow('li.time_m11', 'all bands', 'all', 'log_time', 'm11', 'Time spent, matched on move number only')
    lrow('li.time_q5', 'all bands', 'all', 'log_time', 'm11xd5', 'Time spent, 5 difficulty bands')
    lrow('li.time_q10', 'all bands', 'all', 'log_time', 'm11xd10', 'Time spent, 10 difficulty bands')
    lrow('li.time_eng', 'all bands', 'all', 'log_time', 'm11xeng', 'Time spent, matched on engine-only difficulty')
    lrow('li.rel_time', 'all bands', 'all', 'rel_time', 'm11xdiff', 'Time relative to the player\'s own pace in the game, matched')
    for b in ['low', 'mid', 'high']: lrow(f'li.time.{b}', f'{b} band', 'all', 'log_time', 'm11xdiff', f'Time spent, matched, {b} rating band')
    r = lg[(lg.scope == 'all bands') & (lg.model == 'p_pdt')].iloc[0]
    row('li.gain', S, 'Held-out AUC gain of time over position + difficulty', r.gain, r.lo, r.hi, kind='AUC difference', n_moves=r.contested, n_blunders=r.blunders, pool=f'{LI}, all bands')
    r = ld[(ld.scope == 'all bands') & (ld.strata == 'cell')].iloc[0]
    row('li.dindex', S, 'Difficulty index alone, unmatched', r.auc, r.lo, r.hi, pool=f'{LI}, all bands', strata=STRATA['cell'])
    r = ld[(ld.scope == 'all bands') & (ld.strata == 'm11')].iloc[0]
    row('li.dindex_m11', S, 'Difficulty index alone, matched on move number only', r.auc, r.lo, r.hi, pool=f'{LI}, all bands', strata=STRATA['m11'])
    row('li.rho_time_diff', S, 'Spearman of time with the difficulty index, range over the six cells', f"{lc.rho_log_time_diff.min():.2f} to {lc.rho_log_time_diff.max():.2f}", kind='range', units=len(lc), pool=LI)
    row('li.rate', S, 'Contested blunder rate', la.blunders / la.contested, kind='share', n_moves=la.contested, n_blunders=la.blunders, pool=f'{LI}, all bands')
    r = lo_[(lo_.scope == 'all bands') & (lo_.signal == 'log_time')].iloc[0]
    row('li.odds', S, 'Odds ratio of a blunder per SD of log time (difficulty, position and clock controls)', r.odds_ratio_per_sd, r.lo, r.hi, kind='odds ratio', pool=f'{LI}, all bands')

    # ---- judges
    S = '6 LLM judges'
    JN = {'sonnet': 'Claude Sonnet 5.5', 'haiku': 'Claude Haiku 5.5', 'luna': 'GPT-6 Luna (one read)', 'session length alone': 'Session length alone (no judge)'}
    STL = {'auc': ('raw AUC', 'none'), 'len': ('length-matched AUC', 'session-token quintile'), 'mv': ('move-matched AUC', 'move-number bin'), 'rec10': ('recall of blunders at 10% false flags', 'none')}
    for _, r in jm.iterrows():
        jq = r.judge if pd.isna(r.question) else f'{r.judge}|{r.question}'
        jname = JN[r.judge]; qn = '' if pd.isna(r.question) else f', {J.QL[r.question]}'
        lab, strat = STL[r.stat]
        row(f"judge.{r.judge.replace(' ', '_')}{'' if pd.isna(r.question) else '.' + r.question}.{r.stat}", S, f'{jname}{qn}: {lab}', r.value, r.lo, r.hi,
            kind='share' if r.stat == 'rec10' else 'AUC', n_moves=r.n_blunders + r.n_bestgood, n_blunders=r.n_blunders, pool='judge sample, blunder vs best/good', strata=strat,
            length='session tokens' if r.stat == 'len' else '', note='alarm = 1 - P(pass)' if r.judge != 'session length alone' else 'alarm = session tokens')
    FL = {'single_read_mean': 'mean AUC of single reads', 'single_read_min': 'lowest single-read AUC', 'single_read_max': 'highest single-read AUC', 'single_read_sd': 'SD of single-read AUCs',
          'average_of_reads': 'AUC of the average P(pass) over the reads', 'reasoning_removed_delta_auc': 'change in AUC with the agent\'s reasoning removed (variant B minus the reads)',
          'reasoning_removed_delta_recall10': 'change in recall at 10% false flags with the agent\'s reasoning removed'}
    for _, r in jf.iterrows():
        row(f'judgefu.{r.judge}.{r.question}.{r.stat}', S, f"{JN[r.judge].replace(' (one read)', '')}, {J.QL[r.question]}: {FL[r.stat]} ({int(r.reads)} reads)", r.value, r.lo, r.hi,
            kind='AUC difference' if 'delta' in r.stat else ('SD' if r.stat.endswith('sd') else 'AUC'), n_moves=fc['moves'], n_blunders=fc['blunders'], pool='judge follow-up subset, blunder vs best/good')

    T = pd.DataFrame(ROWS)
    T.to_csv(f'{OUTDIR}/paper_numbers.csv', index=False)
    write_md(T, f'{OUTDIR}/paper_numbers.md')
    log('table:', len(T), 'rows')
    return T


def fmt(v, kind):
    if v is None or (isinstance(v, float) and np.isnan(v)): return ''
    if isinstance(v, str): return v
    if kind == 'count': return f'{int(v):,}'
    if kind == 'AUC difference': return f'{v:+.3f}'
    if kind == 'share': return f'{v:.3f}'
    return f'{v:.3f}'


def write_md(T, path):
    L = ['# Paper v1: frozen numbers', '',
         'Generated by `results/paper-v1/code/run.py` from public inputs only. Do not edit by hand: change the code and re-run.',
         'Every value is a point estimate with a 95% interval from resampling whole games where one is given. See `README.md` for the definitions and `changes.md` for earlier numbers this table replaces.', '']
    for sec, g in T.groupby('section', sort=True):
        L += [f'## {sec[2:]}', '', '| id | quantity | value | 95% interval | n moves | n blunders | pool | matching | note |', '|---|---|---|---|---|---|---|---|---|']
        for _, r in g.iterrows():
            ci = f'[{fmt(r.lo, r.kind)}, {fmt(r.hi, r.kind)}]' if r.lo is not None and not pd.isna(r.lo) else ''
            n = lambda v: '' if v is None or pd.isna(v) else f'{int(v):,}'
            q = r.quantity.replace('|', '\\|')
            L.append(f"| `{r.id}` | {q} | {fmt(r.value, r.kind)} | {ci} | {n(r.n_moves)} | {n(r.n_blunders)} | {r.pool} | {r.strata if isinstance(r.strata, str) else ''} | {r.note if isinstance(r.note, str) else ''} |")
        L.append('')
    open(path, 'w').write('\n'.join(L))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--boot', type=int, default=200, help='bootstrap reps for the telemetry analyses (judges use their reports\' 1,000 and 2,000)')
    ap.add_argument('--work', default=f'{OUTDIR}/work'); ap.add_argument('--nproc', type=int, default=4)
    ap.add_argument('--steps', default='og,kaggle,lichess,pooled,judges,table'); ap.add_argument('--fresh', action='store_true')
    a = ap.parse_args(); steps = a.steps.split(',')
    if a.fresh and os.path.exists(a.work): subprocess.run(['rm', '-rf', a.work], check=True)
    os.makedirs(a.work, exist_ok=True)
    for s in ('lichess', 'og', 'kaggle'):
        if s in steps: step_study(s, a.work, a.boot)
    if 'pooled' in steps: step_pooled(a.work, a.boot, a.nproc)
    if 'judges' in steps: step_judges(a.work)
    if 'table' in steps: build_table(a.work)


if __name__ == '__main__':
    main()

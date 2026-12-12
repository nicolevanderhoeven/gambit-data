"""Extract one row of telemetry features per o11y-bench trial from the Hugging Face dataset
grafanalabs/o11y-bench-leaderboard (Apache-2.0), read through a blobless git clone pinned at one commit.

usage: extract.py <blobless clone dir> <out.csv.gz> [worker nworkers]

The clone is made with
    git clone --filter=blob:none --depth 1 --no-checkout https://huggingface.co/datasets/grafanalabs/o11y-bench-leaderboard
and must be at the pinned commit (checked below). No working tree is written: for each batch of trials the three
files the analysis needs (result.json, agent/trajectory.json, verifier/grading_details.json) are fetched as blobs,
read with `git cat-file --batch`, reduced to numbers, and the fetched packs are deleted again, so disk use stays small.
The Hugging Face git server answers at most 16 wanted objects per fetch (17 or more returns no packfile), so blobs
are fetched 5 trials (15 blobs) at a time, with retries. To run in parallel, give each worker its own copy of the
clone and a worker index: trial i goes to worker i % nworkers. Concatenate the parts afterwards. A worker that
is restarted skips the trials already in its output file.

Kept per trial: ids (version, model folder, job, trial name, task name), reward, exception type, grader-error flag,
reasoning effort, model id, start time, and the features of preregistration.md section 6. Not kept: prompts, rubric
criteria, truth, answers, reasoning text, tool output, local paths (trial_uri, trials_dir) or anything from lock.json.
"""
import csv, gzip, json, os, subprocess, sys, time
from datetime import datetime

PIN = '1bb342a1258d74e447253d005bcc08538c9f3741'
CLONE, OUT = sys.argv[1], sys.argv[2]
WORKER, NWORKERS = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (0, 1)
PER_FETCH = 5  # trials per fetch: 15 blobs, under the server's limit of 16 wants
NOLAZY = {**os.environ, 'GIT_NO_LAZY_FETCH': '1'}  # a missing blob reads as missing, never as a one-off fetch
WANT = ('result.json', 'agent/trajectory.json', 'verifier/grading_details.json')
COLS = ['version', 'model_dir', 'job', 'trial', 'task', 'model', 'effort', 'started_at', 'reward', 'exception',
        'grader_error', 'grading_error_text', 'grading_status', 'n_criteria', 'traj_ok', 'n_agent_steps',
        'elapsed_s', 'elapsed_src', 'out_tok', 'out_tok_src', 'exec_s', 'tool_calls', 'max_gap_s', 'max_step_out',
        'in_tok', 'cache_tok', 'reasoning_chars', 'tool_out_chars', 'cost_usd', 'steps_with_ts']


def git(*args, inp=None):
    return subprocess.run(['git', '-C', CLONE, *args], input=inp, capture_output=True, check=True, env=NOLAZY).stdout


PACE = float(os.environ.get('O11Y_PACE_S', '0'))  # minimum seconds between fetches per worker (rate limit)
_last = [0.0]


def fetch(oids, tries=40):
    """Hugging Face rate-limits anonymous git requests (HTTP 429 after about 900 requests in a few minutes; each
    fetch is 2 requests). Pace with O11Y_PACE_S and back off for minutes on a failure."""
    for k in range(tries):
        wait = _last[0] + PACE - time.time()
        if wait > 0: time.sleep(wait)
        _last[0] = time.time()
        r = subprocess.run(['git', '-C', CLONE, '-c', 'fetch.negotiationAlgorithm=noop', 'fetch', '-q', 'origin',
                            '--no-tags', '--no-write-fetch-head', '--filter=blob:none', *oids], capture_output=True)
        if r.returncode == 0: return
        print(f'fetch failed ({r.stderr.decode().strip()[:120]}); retry {k + 1}', file=sys.stderr, flush=True)
        time.sleep(min(300, 30 * (k + 1)))
    raise RuntimeError(f'fetch failed {tries} times: {r.stderr.decode()[:300]}')


def ts(s):
    try:
        return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
    except Exception:
        return None


def dur(block):
    if not isinstance(block, dict): return None
    a, b = ts(block.get('started_at') or ''), ts(block.get('finished_at') or '')
    return b - a if a is not None and b is not None else None


def content_len(c):
    if c is None: return 0
    return len(c) if isinstance(c, str) else len(json.dumps(c, ensure_ascii=False))


def features(res, traj, grad):
    row = {}
    ar = res.get('agent_result') or {}
    md = ar.get('metadata') or {}
    kw = (((res.get('config') or {}).get('agent') or {}).get('kwargs') or {})
    row['task'] = res.get('task_name')
    row['model'] = md.get('model') or (((res.get('config') or {}).get('agent') or {}).get('model_name'))
    row['effort'] = md.get('reasoning_effort') or kw.get('reasoning_effort')
    row['started_at'] = res.get('started_at')
    rw = ((res.get('verifier_result') or {}).get('rewards') or {}).get('reward')
    row['reward'] = rw
    ex = res.get('exception_info')
    row['exception'] = (ex.get('exception_type') or 'unknown') if isinstance(ex, dict) else ('unknown' if ex else '')
    row['exec_s'] = dur(res.get('agent_execution'))
    row['in_tok'] = ar.get('n_input_tokens'); row['cache_tok'] = ar.get('n_cache_tokens')
    row['out_tok'] = ar.get('n_output_tokens'); row['out_tok_src'] = 'result' if row['out_tok'] is not None else ''
    c = ar.get('cost_usd'); row['cost_usd'] = c if c else None
    # grading. 1.1 records an outcome per criterion ("outcome:<criterion>": pass, wrong, ..., error/*); 1.0 records only a
    # score and an explanation per criterion. grader_error: any criterion outcome starting with "error" (1.1).
    # grading_error_text: any key or string value that starts with "error" (either version), recorded for the README.
    if isinstance(grad, dict):
        outs = [v for k, v in grad.items() if k.startswith('outcome:')]
        meta = {'score', 'status', 'grading_model', 'checks_passed', 'rubric_passed'}
        crit = [k for k, v in grad.items() if k not in meta and ':' not in k and isinstance(v, (int, float))]
        row['n_criteria'] = len(outs) if outs else len(crit)
        row['grader_error'] = int(any(isinstance(v, str) and v.startswith('error') for v in outs))
        row['grading_error_text'] = int(any(k.lower().startswith('error') or (isinstance(v, str) and v.lower().startswith('error'))
                                            for k, v in grad.items()))
        row['grading_status'] = grad.get('status')
    else:
        row['n_criteria'] = None; row['grader_error'] = None; row['grading_error_text'] = None; row['grading_status'] = None
    # trajectory
    steps = traj.get('steps') if isinstance(traj, dict) else None
    agent = [s for s in steps or [] if s.get('source') == 'agent']
    row['traj_ok'] = int(bool(agent))
    if not agent:
        return row
    fm = traj.get('final_metrics') or {}; extra = fm.get('extra') or {}
    row['n_agent_steps'] = len(agent)
    t = [ts(s.get('timestamp') or '') for s in steps]
    row['steps_with_ts'] = sum(x is not None for x in t)
    el = extra.get('elapsed_seconds')
    if el is not None:
        row['elapsed_s'], row['elapsed_src'] = el, 'final_metrics'
    else:
        tt = [x for x in t if x is not None]
        if len(tt) >= 2: row['elapsed_s'], row['elapsed_src'] = max(tt) - min(tt), 'timestamps'
    if row['out_tok'] is None and fm.get('total_completion_tokens') is not None:
        row['out_tok'], row['out_tok_src'] = fm['total_completion_tokens'], 'trajectory'
    tc = extra.get('total_tool_calls')
    row['tool_calls'] = tc if tc is not None else sum(len(s.get('tool_calls') or []) for s in agent)
    # longest gap: consecutive timestamps from the first user step on
    first_user = next((i for i, s in enumerate(steps) if s.get('source') == 'user'), 0)
    seq = [x for x in t[first_user:] if x is not None]
    gaps = [b - a for a, b in zip(seq, seq[1:])]
    row['max_gap_s'] = max(gaps) if gaps else None
    outs = [((s.get('metrics') or {}).get('completion_tokens')) for s in agent]
    outs = [o for o in outs if o is not None]
    row['max_step_out'] = max(outs) if outs else None
    row['reasoning_chars'] = sum(len(s.get('reasoning_content') or '') for s in agent)
    row['tool_out_chars'] = sum(content_len(r.get('content')) for s in agent
                                for r in ((s.get('observation') or {}).get('results') or []))
    return row


def trials_from_tree():
    """Map trial dir -> {file: blob oid}. A trial dir is any dir that holds result.json and agent/ or verifier/;
    job-level result.json files have neither and are skipped. The job is the trial dir's parent folder."""
    files = {}
    for line in git('ls-tree', '-r', 'HEAD').decode().splitlines():
        meta, path = line.split('\t', 1)
        for w in WANT:
            if path.endswith('/' + w):
                files.setdefault(path[:-len(w) - 1], {})[w] = meta.split()[2]
    return {d: f for d, f in files.items() if 'agent/trajectory.json' in f or 'verifier/grading_details.json' in f}


def ids(d):
    parts = d.split('/')  # submissions/o11y-bench/<version>/<model_dir>/[...]/<job>/<trial>
    return dict(version=parts[2], model_dir=parts[3], job=parts[-2], trial=parts[-1])


def read_blobs(oids):
    out = git('cat-file', '--batch', inp=('\n'.join(oids) + '\n').encode())
    res, i = {}, 0
    for oid in oids:
        nl = out.index(b'\n', i); hdr = out[i:nl].split(); i = nl + 1
        if hdr[1] == b'missing': res[oid] = None; continue
        n = int(hdr[2]); res[oid] = out[i:i + n]; i += n + 1
    return res


def main():
    head = git('rev-parse', 'HEAD').decode().strip()
    if head != PIN: sys.exit(f'clone is at {head}, expected the pinned commit {PIN}')
    pack_dir = f'{CLONE}/.git/objects/pack'; base_packs = set(os.listdir(pack_dir))
    trials = trials_from_tree(); dirs = sorted(trials)
    print(f'{len(dirs)} trial folders; worker {WORKER} of {NWORKERS}', file=sys.stderr)
    dirs = dirs[WORKER::NWORKERS]
    done = set()
    if os.path.exists(OUT):
        with gzip.open(OUT, 'rt') as f: done = {(r['version'], r['job'], r['trial']) for r in csv.DictReader(f)}
    todo = [d for d in dirs if (ids(d)['version'], ids(d)['job'], ids(d)['trial']) not in done]
    with gzip.open(OUT, 'at' if done else 'wt', newline='') as f:
        w = csv.DictWriter(f, COLS)
        if not done: w.writeheader()
        for b in range(0, len(todo), PER_FETCH):
            batch = todo[b:b + PER_FETCH]
            oids = [o for d in batch for o in trials[d].values()]
            fetch(oids)
            blobs = read_blobs(oids)
            for d in batch:
                def load(name):
                    o = trials[d].get(name); raw = blobs.get(o) if o else None
                    try: return json.loads(raw) if raw else None
                    except Exception: return None
                row = {**ids(d), **features(load('result.json') or {}, load('agent/trajectory.json'),
                                            load('verifier/grading_details.json'))}
                w.writerow({k: row.get(k) for k in COLS})
            if (b // PER_FETCH) % 40 == 39 or b + PER_FETCH >= len(todo):
                f.flush()
                for p in set(os.listdir(pack_dir)) - base_packs: os.remove(f'{pack_dir}/{p}')  # drop fetched blobs
                print(f'{min(b + PER_FETCH, len(todo))}/{len(todo)}', file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()

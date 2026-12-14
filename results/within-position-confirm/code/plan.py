"""Position lists for the confirmation's main run, by the pre-registered rule (../preregistration.md, "Sizing").

usage: plan.py phase1 <pilot positions.jsonl.gz> <pilot difficulty.jsonl.gz> <out.jsonl>
           the pilot's positions that are contested under its own Stockfish 15.1 evaluation (593 of 600)
       plan.py phase2 <phase1.jsonl> <extra positions.jsonl.gz> <run_dir> <budget_usd> <out.jsonl>
           phase 1 plus the first n extra hard positions (in id order, which is a random order), where n is what the
           setting's remaining budget buys at its phase-1 cost per sample with a 5% margin:
           n = min(all, floor((budget - spent) / (8 * cost_per_sample * 1.05)))

Phase 2 reads only the cost of phase 1 (samples.jsonl and errors.jsonl), never a move, a grade or a token count, so the
number of extra positions does not depend on any outcome.
"""
import sys, json, gzip, math


def jsonl(f):
    with (gzip.open(f, 'rt') if f.endswith('.gz') else open(f)) as fh:
        return [json.loads(l) for l in fh if l.strip()]


def main():
    if sys.argv[1] == 'phase1':
        pos, diff, out = jsonl(sys.argv[2]), jsonl(sys.argv[3]), sys.argv[4]
        cont = {d['position_id'] for d in diff if abs(d['d14_cp']) <= 400}
        keep = [dict(p, mix='hard') for p in pos if p['position_id'] in cont]
        with open(out, 'w') as f:
            f.writelines(json.dumps(p) + '\n' for p in keep)
        print(f'phase 1: {len(keep)} of {len(pos)} pilot positions')
    elif sys.argv[1] == 'phase2':
        ph1, extra, run, budget, out = jsonl(sys.argv[2]), jsonl(sys.argv[3]), sys.argv[4], float(sys.argv[5]), sys.argv[6]
        ids = {p['position_id'] for p in ph1}
        smp = [r for r in jsonl(f'{run}/samples.jsonl') if r['position_id'] in ids]
        lost = sum(r.get('cost_usd', 0.0) for r in jsonl(f'{run}/errors.jsonl'))
        spent = sum(r['cost_usd'] for r in smp) + lost
        c = spent / len(smp)
        n = max(0, min(len(extra), math.floor((budget - spent) / (8 * c * 1.05))))
        extra = sorted(extra, key=lambda p: p['position_id'])[:n]
        with open(out, 'w') as f:
            f.writelines(json.dumps(p) + '\n' for p in ph1 + extra)
        print(f'phase 2: {len(smp)} phase-1 samples cost ${spent:.4f} (${c:.5f} each); budget ${budget}; '
              f'{n} extra positions -> {len(ph1) + n} in all')
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main()

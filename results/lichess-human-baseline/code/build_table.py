"""Turn difficulty.jsonl into the per-position difficulty table (CSV). Unchanged from og-difficulty build_table.py."""
import json, math, sys, csv
def wc(cp):
    c = max(-1000, min(1000, cp)); return 2/(1+math.exp(-0.00368208*c)) - 1
rows = []
seen = set()
for l in open(sys.argv[1]):
    r = json.loads(l)
    if r['fen'] in seen or 'd14_cp' not in r: continue
    seen.add(r['fen'])
    mc = r['mpv_cp']; k = r['mpv_k']; best = mc[0]
    o = {'fen': r['fen'], 'legal_moves': r['legal']}
    for m in (25, 50, 100):
        n = sum(1 for c in mc if c >= best - m)
        o[f'n_near_{m}'] = n
        o[f'n_near_{m}_saturated'] = int(n == k and k < r['legal'])   # all K lines within margin: true count unknown (>= K)
    o['gap_top2_cp'] = min(500, mc[0]-mc[1]) if k >= 2 else 500        # 500 = only move / capped
    o['d4_cp'], o['d8_cp'], o['d14_cp'] = r['d4_cp'], r['d8_cp'], r['d14_cp']
    o['swing_8_14_cp'] = abs(r['d14_cp']-r['d8_cp'])
    o['swing_4_14_cp'] = abs(r['d14_cp']-r['d4_cp'])
    o['wc_swing_8_14'] = abs(wc(r['d14_cp'])-wc(r['d8_cp']))
    o['wc_swing_4_14'] = abs(wc(r['d14_cp'])-wc(r['d4_cp']))
    o['best_changed_8_14'] = int(r['d8_best'] != r['d14_best'])
    o['best_changed_4_14'] = int(r['d4_best'] != r['d14_best'])
    kd = list(r['kids_d8'].values()); bk = max(kd)
    drops = [wc(bk)-wc(c) for c in kd]
    o['n_ok_wc10'] = sum(1 for d in drops if d < 0.1)       # legal moves that are not even an inaccuracy (d8 child eval)
    o['frac_ok_wc10'] = o['n_ok_wc10']/len(kd)
    o['n_safe_wc30'] = sum(1 for d in drops if d < 0.3)     # legal moves that are not a blunder
    o['frac_blunder_moves'] = sum(1 for d in drops if d >= 0.3)/len(kd)
    rows.append(o)
rows.sort(key=lambda o: o['fen'])
with open(sys.argv[2], 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(len(rows), 'positions')

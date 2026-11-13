import json,sys
R='/Users/nic/git/firstmate/data'
P={'claude-haiku-4-5':f'{R}/og-real-runs/claude-haiku-4-5','gpt-5.4-mini':f'{R}/og-real-runs/gpt-5.4-mini','claude-sonnet-5-5':f'{R}/og-real-runs/claude-sonnet-5-5','claude-haiku-5-5':f'{R}/og-real-runs/claude-haiku-5-5','qwen3-14b-awq':f'{R}/og-qwen-runs/qwen3-14b-awq'}
s=set(); n=0
for m,p in P.items():
    for l in open(p+'/data/moves.jsonl'):
        d=json.loads(l); s.add(d['fen_before']); n+=1
print(n,len(s))
open('out/fens.txt','w').write('\n'.join(sorted(s))+'\n')

import json,re,os
W=os.path.dirname(os.path.abspath(__file__))
rows=json.load(open(f'{W}/all.json'))
out=[]
for r in rows:
    if re.search(r'this land enters tapped\.|enters the battlefield tapped\.',r['_oracle'],re.I) and re.search(r'ungetappt|untapped',r['_txt'],re.I):
        out.append(f"{r['deck']} | {r['name']} | H={r['H']}\n O:{r['_oracle'][:300]}\n T:{r['_txt']}\n")
open(f'{W}/dump6.txt','w').write("\n".join(out)); print(len(out))
# prior findings + extremes counts
print(open('workspace/projects/').read())

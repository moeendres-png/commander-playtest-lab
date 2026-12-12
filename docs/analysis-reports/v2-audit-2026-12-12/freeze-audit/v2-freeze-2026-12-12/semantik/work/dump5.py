import json,re,os
W=os.path.dirname(os.path.abspath(__file__))
rows=json.load(open(f'{W}/all.json'))
out=[]
def show(r): out.append(f"{r['deck']} | {r['name']} | H={r['H']}\n O:{r['_oracle'][:500]}\n T:{r['_txt']}\n")
out.append("=== PREPARE all")
for r in rows:
    if re.search(r'prepared|prepare',r['_oracle'],re.I): show(r)
out.append("=== MANA anycolor mismatches (from dump4 tail)")
for r in rows:
    if re.search(r'beliebige[rn]? farbe|wahlfarbe|jede farbe|any color',r['_txt'],re.I) and not re.search(r'any color|any type|any one color',r['_oracle'],re.I): show(r)
out.append("=== ACTIVATION K2 bare")
for r in rows:
    if re.search(r'^\{\d+\}:',r['_oracle']) and r.get('notes') and re.fullmatch(r'\{\d+\}',str(r['notes'].get('K2','')).strip()): show(r)
open(f'{W}/dump5.txt','w').write("\n".join(out)); print(len("\n".join(out)))

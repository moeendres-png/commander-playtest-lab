import json,re,os
W=os.path.dirname(os.path.abspath(__file__))
rows=json.load(open(f'{W}/all.json'))
out=[]
def show(r): out.append(f"{r['deck']} | {r['name']} | H={r['H']}\n O:{r['_oracle'][:420]}\n T:{r['_txt']}\n")
out.append("=== COPY oracle + kopie claim")
n=0
for r in rows:
    if re.search(r'\bcopy\b|copies',r['_oracle'],re.I) and re.search(r'kopiert|kopie|klon|clone',r['_txt'],re.I):
        n+=1; show(r)
out.append(f"count {n}")
out.append("=== MANA any color claim vs oracle restricted")
for r in rows:
    if re.search(r'beliebige[rn]? farbe|wahlfarbe|jede farbe|any color',r['_txt'],re.I) and not re.search(r'any color|any type|any one color',r['_oracle'],re.I): show(r)
out.append("=== ROCKET/MASK-like activation cost omitted screen: oracle {n}: ability, K2 only mana cost")
for r in rows:
    if re.search(r'^\{\d+\}:',r['_oracle']) and r.get('notes') and re.fullmatch(r'\{\d+\}',str(r['notes'].get('K2','')).strip()): show(r)
open(f'{W}/dump4.txt','w').write("\n".join(out)); print(len("\n".join(out)))

import json,re,os
W=os.path.dirname(os.path.abspath(__file__))
rows=json.load(open(f'{W}/all.json'))
out=[]
def show(r): out.append(f"{r['deck']} | {r['name']} | H={r['H']}\n O:{r['_oracle'][:420]}\n T:{r['_txt']}\n")
out.append("=== KOPIE claim kopiert/kopie but oracle no copy")
for r in rows:
    if re.search(r'kopiert|kopie',r['_txt'],re.I) and not re.search(r'\bcopy\b|copies|same name',r['_oracle'],re.I): show(r)
out.append("=== SCHUTZ overgeneral patterns")
for r in rows:
    if re.search(r'(alle|alles|gesamte[sn]?|team)[^.]{0,40}(hexproof|unzerstörbar|indestructible|schutz|geschützt|phasen|phase)',r['_txt'],re.I) or re.search(r'(hexproof|unzerstörbar|indestructible)[^.]{0,30}(alle|alles|team)',r['_txt'],re.I): show(r)
out.append("=== EMPOWER/AIR/EARTH all")
for r in rows:
    if re.search(r'empower|airbend|earthbend',r['_oracle'],re.I): show(r)
open(f'{W}/dump3.txt','w').write("\n".join(out))
print(len("\n".join(out)))

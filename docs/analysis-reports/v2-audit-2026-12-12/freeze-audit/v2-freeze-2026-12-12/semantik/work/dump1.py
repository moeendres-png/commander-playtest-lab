import json,re,os
W=os.path.dirname(os.path.abspath(__file__))
rows=json.load(open(f'{W}/all.json'))
sel=json.load(open(f'{W}/fam_suchland_fetch_battlefield.json'))
by={(r['deck'],r['oracle_id']):r for r in rows}
sel=[by[(r['deck'],r['oracle_id'])] for r in sel]
def show(r): print(f"{r['deck']} | {r['name']} | H={r['H']}\n O:{r['_oracle'][:350]}\n T:{r['_txt']}\n")
print("=== UNTAPPED CLAIM 39")
for r in sel:
    if re.search(r'ungetappt|untapped',r['_txt'],re.I): show(r)
print("=== ORACLE TAPPED, TEXT NO TAPPED MENTION")
n=0
for r in sel:
    if re.search(r'onto the battlefield tapped|enters tapped',r['_oracle'],re.I) and not re.search(r'getappt|tapped',r['_txt'],re.I):
        n+=1; show(r)
print('count',n)

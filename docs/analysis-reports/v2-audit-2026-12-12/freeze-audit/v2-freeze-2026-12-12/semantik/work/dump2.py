import json,re,os,collections
W=os.path.dirname(os.path.abspath(__file__))
rows=json.load(open(f'{W}/all.json'))
def show(r): print(f"{r['deck']} | {r['name']} | H={r['H']}\n O:{r['_oracle'][:380]}\n T:{r['_txt']}\n")
print("=== VERDOPPL claim")
for r in rows:
    if re.search(r'verdoppl',r['_txt'],re.I): show(r)
print("=== ZUSATZKOSTEN explicit 59: text mentions cost element?")
for r in rows:
    if re.search(r'as an additional cost',r['_oracle'],re.I): show(r)

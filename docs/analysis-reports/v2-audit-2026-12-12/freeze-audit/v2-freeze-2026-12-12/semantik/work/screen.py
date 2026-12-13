import json,re,collections,os
W=os.path.dirname(os.path.abspath(__file__))
rows=json.load(open(f'{W}/all.json'))
def txt(r):
    notes=r.get('notes') or {}
    return (r.get('reason') or '')+' | '+' | '.join(str(v) for v in notes.values() if v)+' | '+' | '.join(c.get('claim','') for c in r.get('rule_claims') or [])
for r in rows: r['_txt']=txt(r)
for pat in [r'ungetappt',r'\buntapped\b',r'verdoppl',r'doppel',r'kopiert|kopie',r'hexproof|unzerstörbar|indestructible|schutz|schützt',r'opfer|opfert|sacrifice',r'zusatzkosten']:
    sel=[r for r in rows if re.search(pat,r['_txt'],re.I)]
    print('CLAIM',pat,len(sel),collections.Counter(r['deck'] for r in sel))
json.dump(rows,open(f'{W}/all.json','w'),ensure_ascii=False)
# suchland dump
sel=json.load(open(f'{W}/fam_suchland_fetch_battlefield.json'))
for r in sel: r['_txt']=txt(r)
with open(f'{W}/suchland.txt','w') as f:
    for r in sel:
        f.write(f"{r['deck']} | {r['name']} | H={r['H']} {r['status']}\n O: {r['_oracle'][:400]}\n T: {r['_txt']}\n")
print('suchland untapped-claim',sum(1 for r in sel if re.search(r'ungetappt|untapped',r['_txt'],re.I)))
print('suchland oracle tapped',sum(1 for r in sel if 'tapped' in r['_oracle'].lower()))
print('both',[(r['deck'],r['name']) for r in sel if 'tapped' in r['_oracle'].lower() and re.search(r'ungetappt|untapped',r['_txt'],re.I)])

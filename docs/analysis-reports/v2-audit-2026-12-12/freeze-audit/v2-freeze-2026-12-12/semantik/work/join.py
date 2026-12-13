import json,glob,re,collections,os
base="/home/hatch/workspace/projects"
out=os.path.dirname(os.path.abspath(__file__))
cards={}
for f in glob.glob(f"{base}/bewertung-v2-run-2026-12-12/compact/*.json"):
    d=json.load(open(f))
    for c in d['cards']: cards[(d['deck'],c['oracle_id'])]=c
rows=[]
for deck in ['tam','chulane']:
    for l in open(f"{base}/bewertung-v2-run-2026-12-12/reports/{deck}-provisional-v2.jsonl"):
        r=json.loads(l); c=cards.get((deck,r['oracle_id']))
        assert c, r['name']
        r['_oracle']=" \n ".join(fc.get('oracle_text') or '' for fc in c['faces'])
        r['_type']=c['type_line']; r['_layout']=c['layout']; r['_kw']=c.get('keywords',[])
        r['_mana_cost']=c.get('mana_cost')
        rows.append(r)
json.dump(rows,open(f'{out}/all.json','w'),ensure_ascii=False)
print(len(rows), collections.Counter(r['status'] for r in rows))
for name in ["Nature's Lore","Kinnan, Bonder Prodigy","Rocket Launcher","Mask of the Mimic","Three Visits","Skyshroud Claim","Polluted Delta"]:
    for r in rows:
        if r['name']==name: print("\n",r['deck'],name,r['H'],r['wave'],"\n ORACLE:",r['_oracle'],"\n REASON:",r['reason'],"\n NOTES:",r['notes'],"\n CLAIMS:",r['rule_claims'],"comp",r.get('components'))
print(collections.Counter(re.findall(r'[Ee]mpower \w+', " ".join(r['_oracle'] for r in rows))))
print(collections.Counter(re.findall(r'[Aa]irbend\w*|[Ee]arthbend\w*', " ".join(r['_oracle'] for r in rows))))

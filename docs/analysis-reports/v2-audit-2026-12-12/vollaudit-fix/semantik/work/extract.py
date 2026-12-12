import json
dec=[json.loads(l) for l in open('workspace/projects/')]
allr=json.load(open('workspace/projects/'))
idx={(r['deck'],r['oracle_id']):r for r in allr}
def show(i):
    d=dec[i-1]; r=idx.get((d['deck'],d['oracle_id']))
    print(f"\n=== L{i:03d} {d['deck']} {d['name']} H={d['H']} status={d['status']} verdict={d['verdict']} {d['class_code']} wave={d['wave']}")
    print("NOTE:",d['note'])
    if r:
        print("TYPE:",r['_type'],"COST:",r['_mana_cost'],"KW:",r['_kw'])
        print("ORACLE:",r['_oracle'])
        print("REASON:",r['reason']); print("NOTES:",r['notes']); print("CLAIMS:",r['rule_claims']); print("COMP:",r['components'],"conf",r['confidence'],"unc",r['uncertainty'])
    else: print("NO JOIN")
import sys
for a in sys.argv[1:]: show(int(a))

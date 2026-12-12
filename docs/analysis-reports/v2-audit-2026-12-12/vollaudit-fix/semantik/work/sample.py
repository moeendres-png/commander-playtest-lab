import json, random, collections
dec=[json.loads(l) for l in open('workspace/projects/')]
allr=json.load(open('workspace/projects/'))
idx={(r['deck'],r['oracle_id']):r for r in allr}
targeted_pass={5,122,175,191,200,205,207}
pop_pass=[i for i,d in enumerate(dec,1) if d['verdict']=='PASS' and d['status']=='RATED' and i not in targeted_pass]
pop_b=[i for i,d in enumerate(dec,1) if d['verdict']=='B_MINOR']
print(len(pop_pass),len(pop_b))
rng=random.Random(20261212)
# stratified: shuffle each sorted list with same rng sequence, take 30 PASS, 10 B
p=pop_pass[:]; rng.shuffle(p); samp_p=sorted(p[:30])
b=pop_b[:]; rng.shuffle(b); samp_b=sorted(b[:10])
print("PASS sample",samp_p); print("B sample",samp_b)
json.dump({"seed":20261212,"pass":samp_p,"b":samp_b,"targeted_pass":sorted(targeted_pass)},open('workspace/projects/','w'),indent=1)
def dump(lines,fn):
 with open(fn,'w') as f:
  for i in lines:
   d=dec[i-1]; r=idx[(d['deck'],d['oracle_id'])]
   f.write(f"\n=== L{i:03d} {d['deck']} {d['name']} H={d['H']} {d['status']} {d['verdict']} {d['class_code']} fam={d['families']}\nNOTE:{d['note']}\nTYPE:{r['_type']} COST:{r['_mana_cost']}\nORACLE:{r['_oracle']}\nREASON:{r['reason']}\nNOTES:{r['notes']}\nCLAIMS:{r['rule_claims']}\nCOMP:{r['components']}\n")
A=[i for i,d in enumerate(dec,1) if d['verdict']=='A_MATERIAL']
H=[i for i,d in enumerate(dec,1) if d['status']=='HOLD_RULES']
dump(A,'workspace/projects/')
dump(H,'workspace/projects/')
dump(samp_p+samp_b,'workspace/projects/')
dump(sorted(targeted_pass),'workspace/projects/')
print("A",A); print("HOLDstatus",H)

import json
dec=[json.loads(l) for l in open('workspace/projects/')]
samp=json.load(open('workspace/projects/'))
examined={}
for i,d in enumerate(dec,1):
 if d['verdict']=='A_MATERIAL': examined[i]='A_census'
 if d['status']=='HOLD_RULES': examined[i]='HOLD_census'
for i in samp['targeted_pass']: examined[i]='targeted_named'
for i in samp['pass']+samp['b']: examined[i]='random_sample'
for i in [125,141,147,187,198]: examined[i]='pattern_screen_212'
flips={5:('B_MINOR','S3_SCOPE'),14:('A_MATERIAL','S1_ENTRY_CONDITION+S3_SCOPE'),33:('B_MINOR','S5_CONDITION_DROPPED+S2_QUANTIFICATION'),61:('A_MATERIAL','S1_ENTRY_CONDITION+S3_SCOPE'),63:('B_MINOR','S4_COST_OMISSION'),115:('B_MINOR','S4_COST_OMISSION'),122:('B_MINOR','S5_CONDITION_DROPPED'),125:('B_MINOR','S4_COST_OMISSION'),134:('A_MATERIAL','S1_ENTRY_CONDITION+S3_SCOPE'),138:('B_MINOR','S5_CONDITION_DROPPED'),141:('B_MINOR','S5_CONDITION_DROPPED'),143:('PASS_MECHANIC_SCORE_QUESTION','S10_SCORE_CLASS'),147:('B_MINOR','S5_CONDITION_DROPPED'),171:('PASS_MECHANIC_SCORE_QUESTION','S10_SCORE_CLASS'),175:('B_MINOR','S6_TARGET_ZONE+S5_CONDITION_DROPPED'),187:('B_MINOR','S5_CONDITION_DROPPED'),191:('B_MINOR','S4_COST_OMISSION+S5_CONDITION_DROPPED'),198:('B_MINOR','S5_CONDITION_DROPPED'),200:('B_MINOR','S5_CONDITION_DROPPED'),205:('B_MINOR','S5_CONDITION_DROPPED'),207:('B_MINOR','S5_CONDITION_DROPPED')}
out=[]
for i in sorted(examined):
 d=dec[i-1]
 new,code=flips.get(i,(d['verdict'],d['class_code']))
 if d['status']=='HOLD_RULES' and d['verdict']=='PASS': new,code='HOLD_DECISION_VALID','S9_HOLD_INCONSISTENCY'
 if d['status']=='HOLD_RULES' and d['verdict']=='HOLD': new,code='HOLD_DECISION_VALID_RULES_NOW_AVAILABLE','S9_HOLD_INCONSISTENCY'
 out.append({"line":i,"deck":d['deck'],"name":d['name'],"oracle_id":d['oracle_id'],"H":d['H'],"status":d['status'],"old_verdict":d['verdict'],"old_code":d['class_code'],"new_mechanic_rationale_verdict":new,"new_code":code,"examined_via":examined[i],"score_plausibility":"QUESTION_UNPROVEN" if i in (143,171) else "NOT_ASSESSED_NO_SCORE_CORRECTION"})
with open('workspace/projects/','w') as f:
 for r in out: f.write(json.dumps(r,ensure_ascii=False)+"\n")
import collections; print(len(out),collections.Counter(r['examined_via'] for r in out)); print(collections.Counter(r['new_mechanic_rationale_verdict'] for r in out))

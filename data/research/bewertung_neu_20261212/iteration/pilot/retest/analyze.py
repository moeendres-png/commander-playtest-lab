#!/usr/bin/env python3
"""Unseal AFTER freeze: intra-family intra-family retest vs neu H. Descriptive only;
independent-family gates NOT evaluated as passed (same family as neu rating)."""
import json, math, random, statistics as st
from pathlib import Path
from collections import defaultdict, Counter
BASE=Path(__file__).resolve().parent.parent
sealed=json.loads((BASE/"sealed"/"draw-receipt.json").read_text())
def band(v): return "S" if v>=90 else "A" if v>=75 else "B" if v>=60 else "C" if v>=45 else "D" if v>=25 else "F"
BANDS=["F","D","C","B","A","S"]
def ranks(xs):
    order=sorted(range(len(xs)),key=lambda i:xs[i]); r=[0]*len(xs); i=0
    while i<len(xs):
        j=i
        while j+1<len(xs) and xs[order[j+1]]==xs[order[i]]: j+=1
        for k in range(i,j+1): r[order[k]]=(i+j)/2+1
        i=j+1
    return r
def pearson(a,b):
    ma,mb=st.mean(a),st.mean(b)
    num=sum((x-ma)*(y-mb) for x,y in zip(a,b)); den=math.sqrt(sum((x-ma)**2 for x in a)*sum((y-mb)**2 for y in b))
    return num/den if den else None
def boot(vals,fn,n=10000,seed=20261212):
    rng=random.Random(seed); out=[]
    for _ in range(n):
        s=[vals[rng.randrange(len(vals))] for _ in vals]; out.append(fn(s))
    out.sort(); return [round(out[int(.025*n)],3),round(out[int(.975*n)-1],3)]
result={"kind":"claude_intra_family_retest","independent_family_gates":"NOT_EVALUATED_SAME_FAMILY","production":"BLOCKED","decks":{}}
for deck in ("tam","chulane"):
    mine={}
    for w in range(1,7):
        for l in (BASE/"retest"/"raw"/f"{deck}-pilot-wave-{w:02d}.jsonl").read_text().splitlines():
            r=json.loads(l); mine[r["oracle_id"]]=r
    pilot=sealed["decks"][deck]["pilot"]
    rows=[]; hold=0
    for p in pilot:
        m=mine[p["oracle_id"]]
        if m["status"]=="HOLD_RULES": hold+=1; continue
        rows.append({"name":p.get("name"),"old_H":p["holistic"] if "holistic" in p else p.get("H"),"new_H":m["holistic"],
                     "old_role":p.get("primary_role"),"new_role":m["primary_role"],"old_band":p.get("band")})
    # sealed field names guard
    assert all(r["old_H"] is not None for r in rows), pilot[0].keys()
    diffs=[r["new_H"]-r["old_H"] for r in rows]; absd=[abs(d) for d in diffs]
    old=[r["old_H"] for r in rows]; new=[r["new_H"] for r in rows]
    bexact=sum(1 for r in rows if band(r["new_H"])==band(r["old_H"]))/len(rows)
    b1=sum(1 for r in rows if abs(BANDS.index(band(r["new_H"]))-BANDS.index(band(r["old_H"])))<=1)/len(rows)
    role_agree=sum(1 for r in rows if r["new_role"]==r["old_role"])/len(rows)
    # pairs
    my_pairs={}
    for w in range(1,4):
        for l in (BASE/"retest"/"raw"/f"{deck}-pairs-{w:02d}.jsonl").read_text().splitlines():
            r=json.loads(l); my_pairs[r["pair_id"]]=r["winner"]
    conc=defaultdict(list)
    for p in sealed["decks"][deck]["pairs"]:
        higher=p.get("higher") or p.get("higher_side")
        w=my_pairs[p["pair_id"]]
        score=0.5 if w=="tie" else (1.0 if w==higher else 0.0)
        conc["all"].append(score); conc[str(p.get("distance") or p.get("delta_h") or p.get("abs_distance"))].append(score)
        conc["role:"+str(p.get("primary_role") or p.get("role"))].append(score)
    by=lambda key: {k:{"n":len(v),"mae":round(st.mean(abs(x["new_H"]-x["old_H"]) for x in v),2),
                        "bias":round(st.mean(x["new_H"]-x["old_H"] for x in v),2)}
                    for k,v in sorted(_group(rows,key).items())}
    def _group(rs,key):
        g=defaultdict(list)
        for r in rs: g[r[key] if key!="band" else band(r["old_H"])].append(r)
        return g
    result["decks"][deck]={
      "n_rated":len(rows),"n_hold":hold,
      "mae":round(st.mean(absd),3),"mae_ci95_boot":boot(absd,st.mean),
      "bias":round(st.mean(diffs),3),"bias_ci95_boot":boot(diffs,st.mean),
      "median_abs":st.median(absd),"sd_diff":round(st.stdev(diffs),3),
      "within5_pct":round(100*sum(d<=5 for d in absd)/len(rows),1),
      "within10_pct":round(100*sum(d<=10 for d in absd)/len(rows),1),
      "within15_pct":round(100*sum(d<=15 for d in absd)/len(rows),1),
      "exact_pct":round(100*sum(d==0 for d in absd)/len(rows),1),
      "spearman":round(pearson(ranks(old),ranks(new)),4),"pearson":round(pearson(old,new),4),
      "old_mean":round(st.mean(old),2),"new_mean":round(st.mean(new),2),
      "band_exact_pct":round(100*bexact,1),"band_pm1_pct":round(100*b1,1),
      "role_agree_pct":round(100*role_agree,1),
      "pair_concordance":{k:{"n":len(v),"pct":round(100*st.mean(v),1)} for k,v in sorted(conc.items())},
      "pair_conc_ci95_boot":boot(conc["all"],lambda s:round(100*st.mean(s),2)),
      "by_old_band":by("band"),"by_old_role":by("old_role"),
      "largest_deviations":sorted(rows,key=lambda r:-abs(r["new_H"]-r["old_H"]))[:15],
      "diff_histogram":dict(sorted(Counter(diffs).items())),
    }
out=BASE/"retest"/"stats.json"
out.write_text(json.dumps(result,ensure_ascii=False,indent=1)+"\n")
print(json.dumps({d:{k:v for k,v in s.items() if k not in ("largest_deviations","by_old_band","by_old_role","diff_histogram")} for d,s in result["decks"].items()},ensure_ascii=False,indent=1))

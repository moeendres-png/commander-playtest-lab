import json,glob,sys,statistics as st,itertools,math,re
B='/home/user/commander-playtest-lab/data/research/chulane_rubric_v4_20261204/final/'
man=json.load(open(B+'pilot/pilot_a_inputs/manifest_pilot_a.json'))
anch={a['oracle_id']:a for a in json.load(open(B+'anchors_v4_final.json'))['anchors']}
cards=man['karten']
k0=next(iter(cards.items())); print('card meta sample',k0)
inp={}
for f in glob.glob(B+'pilot/pilot_a_inputs/input_pilot_a_R*_*.jsonl'):
    for l in open(f):
        r=json.loads(l); inp[r['oracle_id']]=r
print(list(inp[next(iter(inp))].keys()))
import numpy as np
def gref(s,art,mv):
    if art=='land': core=.30*s['K1']+.30*s['K2']+.15*s['K4']+.25*s['K5']
    else: core=.30*s['K1']+.25*s['K2']+.20*s['K4']+.25*s['K5']
    k3=s['K3']; d=.45*k3 if k3>=0 else .80*k3
    g=min(100,max(0,core+d-.18*s['N_risk']))
    if k3<=-30 or s['K1']==0: g=min(g,15)
    elif art=='kreatur' and s['K1']<=20 and k3<=0: g=min(g,25 if mv<=2 else 30)
    return g
R={}  # rater -> oid -> scores
for f in sorted(glob.glob(B+'pilot/pilot_a_run/raterdir/output_pilot_a_R*_*.jsonl')):
    r=re.search(r'_(R\d)_(\d+)',f).group(1)
    for l in open(f):
        o=json.loads(l); R.setdefault(r,{})[o['oracle_id']]=o
print({r:len(v) for r,v in R.items()})
ids=list(cards); assert all(i in R[r] for r in R for i in ids)
G={r:{i:gref(R[r][i]['scores'],cards[i]['art'],cards[i]['mana_value']) for i in ids} for r in R}
non=[i for i in ids if not cards[i]['anker']]; an=[i for i in ids if cards[i]['anker']]
print(len(non),len(an))
# panel median per criterion
med={i:{k:float(np.median([R[r][i]['scores'][k] for r in R])) for k in ['K1','K2','K3','K4','K5','N_risk']} for i in ids}
GP={i:gref(med[i],cards[i]['art'],cards[i]['mana_value']) for i in ids}
v=np.array([GP[i] for i in non]); print('G1 SD',v.std(ddof=1),'max',v.max(),'min',v.min())
# also SD with population and with all 100
print('SD all100',np.std([GP[i] for i in ids],ddof=1))
# ICC(2,1) 
X=np.array([[G[r][i] for r in ['R1','R2','R3']] for i in non]); n,k=X.shape
gm=X.mean(); msr=k*((X.mean(1)-gm)**2).sum()/(n-1); msc=n*((X.mean(0)-gm)**2).sum()/(k-1)
sse=((X-X.mean(1,keepdims=True)-X.mean(0,keepdims=True)+gm)**2).sum(); mse=sse/((n-1)*(k-1))
icc=(msr-mse)/(msr+(k-1)*mse+k*(msc-mse)/n); print('ICC21',icc, 'rater means',X.mean(0))

def _rank(x):
    o=np.argsort(x,kind='mergesort'); r=np.empty(len(x)); i=0; xs=np.asarray(x)
    srt=xs[o]
    while i<len(x):
        j=i
        while j+1<len(x) and srt[j+1]==srt[i]: j+=1
        r[o[i:j+1]]=(i+j)/2; i=j+1
    return r
def spearmanr(a,b): return (np.corrcoef(_rank(a),_rank(b))[0,1],)

for a,b in [(0,1),(0,2),(1,2)]:
    d=np.abs(X[:,a]-X[:,b]); print('pair',a,b,'rho',spearmanr(X[:,a],X[:,b])[0],'jump>=15',(d>=15).mean(),'>=.75SD',(d>=.75*v.std(ddof=1)).mean(),'MAD',d.mean())
# anchors
err=[]
for i in an:
    t=anch[i]['target_G_ref']; err.append((abs(GP[i]-t),anch[i]['card'],GP[i],t))
print('G6 MAE',np.mean([e[0] for e in err]),'max',max(err))
for e in sorted(err,reverse=True)[:6]: print(e)
# per-rater anchor MAE
for r in R: print(r,'anchor MAE',np.mean([abs(G[r][i]-anch[i]['target_G_ref']) for i in an]))
# raw-vs-target criteria
for k in ['K1','K2','K3','K4','K5','N_risk']:
    print(k,'anchor crit MAE',np.mean([abs(med[i][k]-anch[i]['target_scores'][k]) for i in an]),'exact-match share',np.mean([med[i][k]==anch[i]['target_scores'][k] for i in an]))
# G8 kind fairness
for art in ['kreatur','nicht_kreatur','land']:
    xs=[GP[i] for i in non if cards[i]['art']==art]; print(art,len(xs),np.mean(xs))
# quote rate
tot=ok=0
for r in R:
    for i in ids:
        txt=inp[i]['card_block']
        for c in R[r][i].get('rule_claims',[]):
            tot+=1; ok+= (c['quote'] in txt) or (c['quote'].replace('’',"'") in txt.replace('’',"'"))
print('quotes',ok,tot,ok/tot)
import collections
print('schichten',collections.Counter(cards[i]['schicht'] for i in non))
json.dump({'GP':GP,'G':G},open('/tmp/xc/pa.json','w'))
def nrm(s):
    s=s.replace('—','-').replace('–','-').replace('’',"'").replace('‘',"'").replace('“','"').replace('”','"')
    return re.sub(r'\s+',' ',s).strip().casefold()
guide=nrm(open(B+'GUIDE_v4_final.md').read())
tot=ok=0; bad=[]
for r in R:
    for i in ids:
        t=nrm(inp[i]['card_block'])
        for c in R[r][i].get('rule_claims',[]):
            q=nrm(c['quote']); tot+=1
            if q in t or q in guide or q.strip('. ') in t: ok+=1
            else: bad.append((r,cards[i]['card'],c['quote'][:100],c.get('basis')))
print('norm quotes',ok,tot,ok/tot); 
for b in bad[:12]: print(b)
import collections; print(collections.Counter(c.get('basis') for r in R for i in ids for c in R[r][i].get('rule_claims',[])))

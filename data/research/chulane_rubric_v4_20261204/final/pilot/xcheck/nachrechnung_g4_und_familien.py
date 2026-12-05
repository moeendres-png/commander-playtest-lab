import json,glob,re,numpy as np
exec(open('recalc.py').read().split("R={}")[0].split("import numpy as np")[0].replace("print(","(lambda *a:None)("))
import numpy as np
B='/home/user/commander-playtest-lab/data/research/chulane_rubric_v4_20261204/final/'
mb=json.load(open(B+'pilot/pilot_b_inputs/manifest_pilot_b.json'))['karten']
ma=json.load(open(B+'pilot/pilot_a_inputs/manifest_pilot_a.json'))['karten']
def gref(s,art,mv):
    if art=='land': core=.30*s['K1']+.30*s['K2']+.15*s['K4']+.25*s['K5']
    else: core=.30*s['K1']+.25*s['K2']+.20*s['K4']+.25*s['K5']
    k3=s['K3']; d=.45*k3 if k3>=0 else .80*k3
    g=min(100,max(0,core+d-.18*s['N_risk']))
    if k3<=-30 or s['K1']==0: g=min(g,15)
    elif art=='kreatur' and s['K1']<=20 and k3<=0: g=min(g,25 if mv<=2 else 30)
    return g
def load(ph):
    R={}
    for f in glob.glob(B+f'pilot/pilot_{ph}_run/raterdir/output_pilot_{ph}_R*_*.jsonl'):
        r=re.search(r'_(R\d)_',f).group(1)
        for l in open(f):
            o=json.loads(l); R.setdefault(r,{})[o['oracle_id']]=o['scores']
    return R
RA,RB=load('a'),load('b')
ids=[i for i in mb if i in ma and not ma[i]['anker']]
print('n shared non-anchor',len(ids),{r:len(v) for r,v in RB.items()})
def panel(R,rs,i,man):
    m={k:float(np.median([R[r][i][k] for r in rs])) for k in ['K1','K2','K3','K4','K5','N_risk']}
    return gref(m,man[i]['art'],man[i]['mana_value'])
def icc(X):
    X=np.array(X);n,k=X.shape;gm=X.mean()
    msr=k*((X.mean(1)-gm)**2).sum()/(n-1);msc=n*((X.mean(0)-gm)**2).sum()/(k-1)
    mse=((X-X.mean(1,keepdims=True)-X.mean(0,keepdims=True)+gm)**2).sum()/((n-1)*(k-1))
    return (msr-mse)/(msr+(k-1)*mse+k*(msc-mse)/n)
for name,rs in [('R1-R3',['R1','R2','R3']),('ohne R3',['R1','R2'])]:
    a=[panel(RA,rs,i,ma) for i in ids]; b=[panel(RB,rs,i,mb) for i in ids]
    d=np.array(b)-np.array(a)
    print(name,'ICC',round(icc(list(zip(a,b))),4),'jump15',(abs(d)>=15).mean(),'shift',round(d.mean(),3),'MAD',round(abs(d).mean(),3))
# cross-family agreement on P-B: R3 (Claude) vs mean R1,R2 (Gemini), per-rater G
G={r:[gref(RB[r][i],mb[i]['art'],mb[i]['mana_value']) for i in ids] for r in RB}
print('P-B per-rater means',{r:round(np.mean(v),2) for r,v in G.items()})
print('ICC3 raters P-B',round(icc(list(zip(G['R1'],G['R2'],G['R3']))),4))
for a,b in [('R1','R2'),('R1','R3'),('R2','R3')]:
    d=np.array(G[a])-np.array(G[b]); print(a,b,'MAD',round(abs(d).mean(),2),'jump15',(abs(d)>=15).mean(),'bias',round(d.mean(),2),'corr',round(np.corrcoef(G[a],G[b])[0,1],4))

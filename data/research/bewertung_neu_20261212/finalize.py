"""Validate new blind ratings, then apply Deck Fit delta with NEW roles/H."""
import csv, json, math, statistics, sys, hashlib
from collections import defaultdict, Counter
from pathlib import Path
BASE=Path(__file__).parent; ROOT=BASE.parent
sys.path.insert(0,str(ROOT/'bewertung-modell-a-2026-12-12/src'))
from external_evidence import Signal, combine
KEYS={"model_id","oracle_id","oracle_digest","status","primary_role","secondary_role","reason","notes","rule_claims","confidence","uncertainty","components","holistic","risk","table_sensitivity"}
def round5(x): return math.floor(x/5+0.5)*5
def H(deck,c):
    v=(.50*c['K1']+.25*c['K2']+.25*c['K4']+.25*c['K3']) if deck=='tam' else (.45*c['K1']+.25*c['K2']+.30*c['K4']+.375*c['K3'])
    return float(round5(max(0,min(100,v))))
def main():
    errors=[]; rows={'tam':[],'chulane':[]}; names={}
    for f in sorted((BASE/'input').glob('*.json')):
        d=json.loads(f.read_text()); deck=d['deck']; raw=BASE/'raw'/(f.stem+'.jsonl')
        if not raw.exists(): errors.append(f'missing {raw.name}'); continue
        lines=[json.loads(l) for l in raw.read_text().splitlines() if l.strip()]
        if len(lines)!=len(d['cards']): errors.append(f'{f.stem} count {len(lines)}!={len(d["cards"])}')
        for card,r in zip(d['cards'],lines):
            names[(deck,card['oracle_id'])]=card['name']
            if set(r)!=KEYS: errors.append(f"{f.stem} {card['name']} keys {set(r)^KEYS}")
            if r.get('oracle_id')!=card['oracle_id'] or r.get('oracle_digest')!=card['oracle_digest']:
                errors.append(f"{f.stem} {card['name']} id/digest"); continue
            if r['status']=='RATED':
                c=r['components']
                if any(c[k]%5 or not(0<=c[k]<=100) for k in ('K1','K2','K4')) or c['K3']%5 or not(-40<=c['K3']<=40):
                    errors.append(f"{card['name']} raster {c}")
                elif float(r['holistic'])!=H(deck,c): errors.append(f"{card['name']} H {r['holistic']}!={H(deck,c)} {c}")
            elif r['status']=='HOLD_RULES':
                if r['components'] is not None or r['holistic'] is not None: errors.append(f"{card['name']} HOLD not null")
            else: errors.append(f"{card['name']} status {r['status']}")
            r=dict(r); r['name']=card['name']; r['deck']=deck; rows[deck].append(r)
    report={'errors':errors[:200],'error_count':len(errors),
            'counts':{d:len(v) for d,v in rows.items()},
            'status':{d:dict(Counter(r['status'] for r in v)) for d,v in rows.items()}}
    for d,v in rows.items():
        hs=[r['holistic'] for r in v if r['status']=='RATED']
        if hs: report[d]={'mean_H':round(statistics.mean(hs),2),'median_H':statistics.median(hs),
                          'bands':dict(Counter('S' if h>=90 else 'A' if h>=75 else 'B' if h>=60 else 'C' if h>=45 else 'D' if h>=25 else 'F' for h in hs))}
    (BASE/'reports/validation.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print(json.dumps(report,indent=2,ensure_ascii=False))
    if errors: return 1
    # Deck Fit with new H/roles, external data only.
    # Bracket weighting (owner 2026-12-12): B2 w=0 (not loaded), B3 basis
    # w=1.0, B4 most important w=2.0, B5 important w=1.5; cohorts separate,
    # never pooled, min-n per bracket (see external_evidence.BRACKET_WEIGHTS).
    DATA=ROOT/'chatgpt-externe-daten-kuratiert-2026-12-12'; usage={}; BRACKETS=(3,4,5)
    tam=json.loads((DATA/'05-guides-bracket/tam-bracket-signals.json').read_text())
    for r in tam['rows']:
        if r['bracket'] in BRACKETS: usage[('tam',r['card'],r['bracket'])]=(r['num_decks'],r['potential_decks'],f"edhrec-b{r['bracket']}-capped-list")
    with open(DATA/'06-chulane-signale/chulane_decklist_inclusion_20261112.csv') as fh:
        for r in csv.DictReader(fh):
            if r['source']=='edhrec' and int(r['bracket']) in (3,4): usage[('chulane',r['card_name'],int(r['bracket']))]=(int(r['decks_with_card']),int(r['universe_decks']),f"edhrec-b{r['bracket']}-inclusion")
    with open(DATA/'06-chulane-signale/edhrec_bracket_signale_chulane.csv') as fh:
        for r in csv.DictReader(fh):
            if r['bracket']=='5': usage[('chulane',r['card_name'],5)]=(int(r['num_decks']),int(r['potential_decks']),'edhrec-b5-capped-list')
    pg={}
    with open(DATA/'07-playgroup/playgroup_card_atlas_signals.csv') as fh:
        for r in csv.DictReader(fh):
            if r['ci_95_lower_pp'] and r['winrate_when_cast_n']:
                pg[r['card_name']]=(float(r['ci_95_lower_pp']),float(r['ci_95_upper_pp']),int(float(r['winrate_when_cast_n'])),int(float(r['winrate_when_in_library_n'] or 0)))
    g=json.loads((DATA/'05-guides-bracket/guide-evidence-validiert.json').read_text()); votes=defaultdict(dict)
    src_bracket={x['id']:x.get('bracket_reported') for x in g['sources']}
    for r in g['recommendations']:
        # Guide votes split by reported bracket; bracket weighting in
        # combine() (B2=0, B3=1, B4=2, B5=1.5). Unknown bracket -> B3
        # basis cohort at context 0.25 (previous behaviour).
        b=src_bracket.get(r['source'])
        b=b if isinstance(b,int) and b in (2,3,4,5) else 3
        key=r.get('oracle_id') or r.get('canonical')
        if not key: continue
        if r['kind']=='recommended': votes[(key,b)][r['source']]=1
        elif r['kind']=='recommended_cut': votes[(key,b)][r['source']]=-1
    summary={}
    for deck in ('tam','chulane'):
        rated=[r for r in rows[deck] if r['status']=='RATED']
        def lookup(name,b):
            return usage.get((deck,name,b)) or usage.get((deck,name.split(' // ')[0],b))
        by_role=defaultdict(list)
        for r in rated:
            for b in BRACKETS:
                u=lookup(r['name'],b)
                if u and u[1]>=100: by_role[(b,r['primary_role'])].append(u[0]/u[1])
        bracket_med={b:(statistics.median([x for (bb,_),v in by_role.items() if bb==b for x in v])
                        if any(bb==b for bb,_ in by_role) else 0.0) for b in BRACKETS}
        role_ref={k:(statistics.median(v) if len(v)>=20 else bracket_med[k[0]]) for k,v in by_role.items()}
        out=[]; stats=Counter()
        for r in rows[deck]:
            if r['status']!='RATED':
                stats['HOLD_RULES']+=1
                out.append(dict(deck=deck,name=r['name'],oracle_id=r['oracle_id'],primary_role=r['primary_role'],
                    components=None,H=None,delta=None,G=None,status='HOLD_RULES',evidence={},
                    qualifying_families=[],missing_families=['U','P','Q'],calibration='NOT_ESTABLISHED',
                    production='BLOCKED',model='DECK-FIT-SCORE-RESEARCH-V3',blind_model=r['model_id'],
                    note='HOLD_RULES: materielle Regel im Input nicht ausreichend erklaert; kein Wert, kein Alt­wert')); continue
            sigs=[]
            for b in BRACKETS:
                u=lookup(r['name'],b)
                if u: sigs.append(Signal('U',u[2],'usage-edhrec','edhrec-decklists',payload=dict(n_with=u[0],n_decks=u[1],p_role=role_ref.get((b,r['primary_role']),bracket_med[b])),context_factor=0.5,cohort=f'B{b}',evidence_kind='inclusion'))
            p=pg.get(r['name'])
            if p: sigs.append(Signal('P','playgroup-atlas','playgroup-results','playgroup-games',payload=dict(ci_low_pp=p[0],ci_high_pp=p[1],n_cast=p[2],n_library=p[3]),context_factor=0.25,evidence_kind='cast_vs_library'))
            if deck=='tam':
                for b in (2,3,4,5):
                    v=votes.get((r['oracle_id'],b)) or votes.get((r['name'],b))
                    if v: sigs.append(Signal('Q',f'tam-guides-b{b}','guide-votes','guide-authors',payload=dict(votes=dict(v),table_fit=1.0),context_factor=0.25,cohort=f'B{b}',evidence_kind='guide'))
            res=combine(float(r['holistic']),sigs); stats[res['status']]+=1
            out.append(dict(deck=deck,name=r['name'],oracle_id=r['oracle_id'],primary_role=r['primary_role'],
                components=r['components'],H=res['H'],delta=res['delta'],G=res['G'],status=res['status'],
                evidence=res['components'],bracket_weights=res['bracket_weights'],family_aggregates=res['family_aggregates'],qualifying_families=res['qualifying_families'],missing_families=res['missing_families'],
                calibration='NOT_ESTABLISHED',production='BLOCKED',model='DECK-FIT-SCORE-RESEARCH-V3',
                blind_model=r['model_id'],note='H neu blind (B3-Basis); delta=1.5U+2P+0.5Q Kappe ±4, Bracket-Gewichte B2=0/B3=1/B4=2/B5=1.5, Kontext U0.5/Q0.25, U positive-only, P cast-vs-library DESCRIPTIVE_ONLY (0 Punkte) => delta>=0, effektiv max ~0.9; provisorisch, Gates NOT PASSED (eine Modellfamilie, kein Pilot/Retest/Human-Holdout)'))
        raw_out=BASE/f'reports/{deck}-raw-neu.jsonl'
        raw_out.write_text(''.join((BASE/'raw'/f.name.replace('.json','.jsonl')).read_text()
            for f in sorted((BASE/'input').glob(f'{deck}-wave-*.json'))))
        p=BASE/f'reports/{deck}-neu-deckfit.jsonl'
        p.write_text('\n'.join(json.dumps(x,ensure_ascii=False) for x in out)+'\n')
        ds=[x['delta'] for x in out if x['delta'] is not None]
        summary[deck]=dict(rows=len(out),stats=dict(stats),delta_nonzero=sum(d!=0 for d in ds),
            delta_min=min(ds) if ds else None,delta_max=max(ds) if ds else None,
            delta_mean=round(statistics.mean(ds),4) if ds else None,
            sha256=hashlib.sha256(p.read_bytes()).hexdigest())
    (BASE/'reports/summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2)); return 0
if __name__=='__main__': sys.exit(main())

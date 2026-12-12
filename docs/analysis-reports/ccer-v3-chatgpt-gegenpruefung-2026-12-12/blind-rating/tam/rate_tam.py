#!/usr/bin/env python3
"""Blind single-rater TAM rating, CPL-CCER-V3-HYBRID freeze v3 + scope amendment.
Inputs: oracle facts only (name/cost/type/text/P/T/loyalty/CI). No usage, price,
V2/Lead values. One rater -> freeze H (median of 3) stays null; H_r reported.
Delta: no channel CONTRIBUTING (see report) -> delta/G null, BLIND_ONLY.
"""
import json, re, math, csv, collections, hashlib, statistics, os
from pathlib import Path

# Push-Paket-Anpassung (nur Pfade, keine Logik): Original lief mit
# BASE=.../blind-rating-2026-12-12/tam und Pool aus data/main/
# (nur oracle_id+name gelesen). Paketlokal: oracle_facts.json neben
# diesem Skript, Identitaet aus ../tam-universe.jsonl (nur
# oracle_id+name). Env-Overrides TAM_BASE/TAM_FACTS/TAM_POOL.
BASE=os.environ.get("TAM_BASE", str(Path(__file__).resolve().parent))
_facts_path=os.environ.get("TAM_FACTS") or next(
    str(Path(BASE)/rel) for rel in ("oracle_facts.json", "work/oracle_facts.json")
    if (Path(BASE)/rel).is_file())
facts=json.load(open(_facts_path))['cards']
_pool_path=os.environ.get("TAM_POOL", str(Path(BASE).parent/"tam-universe.jsonl"))
pool=[json.loads(l) for l in open(_pool_path)]
# identity only from pool file
pool=[{'oracle_id':r['oracle_id'],'name':r['name']} for r in pool]
assert len(pool)==1649 and len(facts)==1649

def text_of(c):
    t=c.get('oracle_text') or ''
    if c.get('card_faces'):
        t='\n'.join((f.get('oracle_text') or '') for f in c['card_faces'])
    return t
def has(t,*pats): return any(re.search(p,t,re.I) for p in pats)
def num(s):
    try: return float(s)
    except: return None

WORDS={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'x':3}

def features(c):
    t=text_of(c); tl=c['type_line']; low=t.lower()
    f={}
    f['cmc']=c.get('cmc') or 0
    f['is_land']='Land' in tl.split('//')[0]
    f['is_pw']='Planeswalker' in tl
    f['is_creature']='Creature' in tl.split('//')[0]
    f['is_artifact']='Artifact' in tl.split('//')[0]
    f['is_enchant']='Enchantment' in tl.split('//')[0]
    f['instant']='Instant' in tl.split('//')[0]
    f['sorcery']='Sorcery' in tl.split('//')[0]
    f['legendary']='Legendary' in tl
    f['ci']=len(c.get('color_identity') or [])
    f['power']=num(c.get('power')); f['tough']=num(c.get('toughness'))
    f['loyalty']=num(c.get('loyalty'))
    if f['loyalty'] is None and c.get('card_faces'):
        for face in c['card_faces']:
            if face.get('loyalty'): f['loyalty']=num(face['loyalty'])
    f['etb_tapped']=has(t,r'enters( the battlefield)? tapped')
    f['produced']=c.get('produced_mana') or []
    # effect flags
    f['proliferate']=has(t,r'proliferate')
    f['loyalty_ability_ref']=has(t,r'loyalty abilit|activate.*loyalty|additional time.*loyalty')
    f['pw_ref']=has(t,r'planeswalker')
    f['counters_ref']=has(t,r'counter on|counters on|\+1/\+1 counter|charge counter')
    f['draw']=has(t,r'draw (a|two|three|four|five|six|seven|x|\d+) cards?|draw cards')
    f['tutor']=has(t,r'search your library for (a|an|up to|two|three)')
    f['wipe']=has(t,r'destroy all|exile all|all creatures get [-−]|each creature gets [-−]|damage to each creature|return all .* to their owners|sacrifice all|destroy each')
    f['removal']=has(t,r'destroy target|exile target|deals? \d+ damage to (target|any target)|return target .* to (its|their) owner|target .* gets [-−]\d|fight target|target creature.*sacrifice|sacrifice target')
    f['counter_spell']=has(t,r'counter target (spell|activated|triggered)')
    f['ramp_mana']=has(t,r'add \{|add (one|two|three|x) mana|add mana')
    f['land_ramp']=has(t,r'search your library for (a|an|up to two|up to three).*land.*(battlefield|hand)|put .* land .* onto the battlefield')
    f['extra_land']=has(t,r'play (an|two|three) additional lands?|play lands? from')
    f['untap']=has(t,r'untap (target|all|each|up to)')
    f['protection']=has(t,r'hexproof|indestructible|protection from|can.t be countered|phase out|shroud')
    f['recursion']=has(t,r'return target .* from your graveyard|return .* from (your|a) graveyard to (your hand|the battlefield)|cast .* from your graveyard|play .* from your graveyard')
    f['token']=has(t,r'create .* token')
    f['emblem']=has(t,r'emblem')
    f['extra_turn']=has(t,r'extra turn|additional turn')
    f['stax']=has(t,r'can.t cast|spells .* cost \{?\d\}? more|players can.t|opponents can.t|don.t untap|skip .* untap|maximum hand size')
    f['free_cast']=has(t,r'without paying (its|their) mana cost|cast .* for \{0\}|alternative cost')
    f['cost_reduction']=has(t,r'spells you cast cost .* less|spells .* cost \{?\d\}? less')
    f['each_opponent']=has(t,r'each opponent|each player|all opponents')
    f['win']=has(t,r'you win the game|target player loses|each opponent loses')
    f['evasion']=has(t,r'\bflying\b|menace|trample|unblockable|can.t be blocked|shadow|fear|intimidate')
    f['haste']=has(t,r'\bhaste\b')
    f['flash']=has(t,r'\bflash\b')
    f['etb']=has(t,r'when .* enters|whenever .* enters')
    f['dies']=has(t,r'when .* dies|whenever .* dies')
    f['activated']=bool(re.search(r'\{[^}]+\}(,\s*\{[^}]+\})*:',t))
    f['counter_double']=has(t,r'twice that many .*counters|double the number of|that many plus')
    f['alt_cost']=has(t,r'rather than pay|instead of paying|you may exile .* from your hand')
    f['overload']=has(t,r'overload')
    f['opp_trigger']=has(t,r'whenever an opponent|whenever a player|whenever .* opponent casts|whenever .* draws a card')
    f['x_spell']='{X}' in (c.get('mana_cost') or '')
    # planeswalker ability parsing
    f['pw_plus']=len(re.findall(r'(?m)^\+[0-9X]+:',t))
    f['pw_minus']=len(re.findall(r'(?m)^[−-][0-9X]+:',t))
    f['pw_zero']=len(re.findall(r'(?m)^0:',t))
    f['pw_static']=f['is_pw'] and not re.match(r'\s*[+−\-0-9X]+:',t)
    # draw magnitude
    m=re.search(r'draw (a|two|three|four|five|six|seven|x|\d+) cards?',low)
    f['draw_n']=WORDS.get(m.group(1),1) if m else (2 if f['draw'] else 0)
    if m and m.group(1).isdigit(): f['draw_n']=int(m.group(1))
    # mana production magnitude (rough: count {X} after Add)
    f['mana_out']=0
    for m in re.finditer(r'add ((?:\{[^}]+\})+)',t):
        f['mana_out']=max(f['mana_out'],m.group(1).count('{'))
    if has(t,r'add (one|two|three) mana'): f['mana_out']=max(f['mana_out'],1)
    if has(t,r'add .* mana of any (one )?color'): f['mana_out']=max(f['mana_out'],1)
    f['text_len']=len(t)
    f['repeatable']=f['activated'] or has(t,r'at the beginning of|whenever you|whenever a|whenever an')
    return f

def role(c,f):
    if f['is_land']: return 'land'
    if f['is_pw']: return 'planeswalker'
    if f['wipe']: return 'wipe'
    if f['counter_spell']: return 'counterspell'
    if f['tutor'] and not f['land_ramp']: return 'tutor'
    if (f['ramp_mana'] or f['land_ramp'] or f['extra_land']) and f['cmc']<=4 and not f['draw']: return 'ramp'
    if f['removal']: return 'removal'
    if f['proliferate'] or f['loyalty_ability_ref']: return 'proliferate_synergy'
    if f['draw']: return 'draw_engine' if f['repeatable'] else 'draw'
    if f['stax']: return 'stax'
    if f['protection'] and f['cmc']<=3: return 'protection'
    if f['recursion']: return 'recursion'
    if f['win'] or f['extra_turn']: return 'finisher'
    if f['is_creature']: return 'creature'
    return 'utility'

def base_scores(c,f):
    """BR3/6P reference K1,K2,K4,K3,holistic-ish power. Anchors 0/25/50/75/100."""
    cmc=f['cmc']; t=text_of(c)
    # --- raw effect power 0..100 (role-internal strength before efficiency) ---
    p=30.0
    if f['is_land']:
        colors=len([x for x in f['produced'] if x in 'WUBRG'])
        p=34+7*colors
        if has(t,r'sacrifice .*: search your library.*land'): p=78 if not f['etb_tapped'] else 58
        if has(t,r'add .* mana of any color|add one mana of any'): p=max(p,72)
        if f['etb_tapped']: p-=16
        if has(t,r'pay 1 life|deals 1 damage to you'): p-=4
        if f['proliferate'] or f['pw_ref']: p+=10
        if f['draw'] or f['recursion'] or f['removal']: p+=8
        if colors==0 and not f['produced']: p=30
        if c['name'] in ('Command Tower',): p=80
        k1=min(p,74); k2=72 if not f['etb_tapped'] else 42; k4=74 if not f['etb_tapped'] else 52
        if has(t,r'sacrifice .*: search') and not f['etb_tapped']: k2=72;k4=72
        k3= 8 if colors>=3 else (4 if colors==2 else 0)  # WUBRG activation fixing
        if f['proliferate']: k3+=12
        return k1,k2,k4,k3
    if f['is_pw']:
        loy=f['loyalty'] or 3
        p=28+4*loy
        p+=7*f['pw_plus']+4*f['pw_minus']+6*f['pw_zero']
        if f['draw']: p+=9
        if f['removal'] or f['wipe']: p+=11
        if f['token']: p+=7
        if f['emblem']: p+=8
        if f['proliferate']: p+=10
        if f['tutor']: p+=10
        if f['extra_turn']: p+=14
        if f['pw_static']: p+=6
        if f['protection']: p+=5
        if f['recursion']: p+=6
        if f['stax']: p+=7
        if f['free_cast']: p+=8
        p-=max(0,cmc-4)*5
        k1=min(97,p)
        k2=max(8,96-11*cmc+(6 if f['pw_plus'] else 0))
        k4=max(10,38+6*loy+(10 if f['pw_plus'] else 0)+(8 if f['token'] else 0)-3*max(0,cmc-4))
        k3=10  # distinct PW type feeds Tam proliferate X; cost -1 from Tam
        if f['proliferate']: k3+=8
        if f['loyalty_ability_ref']: k3+=8
        return k1,k2,min(95,k4),k3
    # nonland non-pw
    p=19
    if f['wipe']: p+=34
    if f['removal']: p+=22
    if f['counter_spell']: p+=30
    if f['tutor']: p+=30
    if f['draw']: p+=8+5*min(f['draw_n'],5)
    if f['ramp_mana']: p+=10+8*f['mana_out']
    if f['land_ramp']: p+=16
    if f['extra_land']: p+=14
    if f['proliferate']: p+=16
    if f['counter_double']: p+=22
    if f['overload']: p+=18
    if f['opp_trigger']: p+=12
    if f['loyalty_ability_ref']: p+=20
    if f['pw_ref'] and not f['is_pw']: p+=10
    if f['protection']: p+=10
    if f['recursion']: p+=14
    if f['token']: p+=9
    if f['extra_turn']: p+=26
    if f['win']: p+=24
    if f['stax']: p+=15
    if f['cost_reduction']: p+=14
    if f['free_cast']: p+=12
    if f['untap']: p+=8
    if f['each_opponent']: p+=7
    if f['is_creature'] and f['power'] is not None:
        p+=min(18,2.2*f['power']+1.2*(f['tough'] or 0))
        if f['evasion']: p+=5
        if f['haste']: p+=4
    if f['repeatable'] and (f['draw'] or f['proliferate'] or f['token'] or f['ramp_mana']): p+=9
    if f['etb']: p+=5
    # narrowness penalties
    if has(t,r'target (artifact|enchantment) (or|$)') and not f['draw']: p-=8
    if has(t,r'you gain \d+ life') and p<45: p-=4
    k1=max(5,min(97,p-max(0,cmc-5)*2))
    if f['win'] or f['extra_turn']: k1=max(k1,68)
    if f['alt_cost'] and (f['counter_spell'] or f['removal']): k1=max(k1,72)
    if f['recursion'] and has(t,r'all creature cards|each creature card'): k1=max(k1,66)
    if f['wipe'] and cmc<=7: k1=max(k1,62)
    # K2 efficiency: effect per mana; free/cheap interaction premium
    k2=90-9*cmc+ (10 if f['instant'] or f['flash'] else 0)
    if f['ramp_mana'] and cmc<=2: k2+=14
    if f['x_spell']: k2+=6
    if f['alt_cost'] or has(t,r'without paying|evoke'): k2+=18
    if f['ramp_mana']: k2+=4*f['mana_out']
    k2=max(5,min(98,k2))
    # K4 floor
    k4=52
    if f['instant'] or f['flash']: k4+=12
    if f['etb']: k4+=8
    if f['draw']: k4+=8
    if f['is_creature']: k4-=6
    if f['protection']: k4+=8
    if cmc>=6: k4-=14
    if cmc<=2: k4+=10
    if f['wipe'] or f['removal']: k4+=6
    if has(t,r'only if|unless|if you control a planeswalker|if you control .* legendary'): k4-=8
    k4=max(5,min(95,k4))
    # K3 Tam-specific extra (not in K1/K2/K4)
    k3=0
    if f['counter_double']: k3+=18
    if f['proliferate']: k3+=14
    if f['loyalty_ability_ref']: k3+=16
    if f['pw_ref'] and not f['is_pw']: k3+=10
    if f['counters_ref'] and not f['proliferate']: k3+=4
    if f['legendary'] and f['is_creature']: k3+=2
    if f['ci']>=3 and (f['ramp_mana'] or f['land_ramp']): k3+=5  # WUBRG activation
    if f['is_creature'] and not (f['proliferate'] or f['pw_ref'] or f['draw'] or f['ramp_mana'] or f['removal']): k3-=6  # creature slot vs PW plan
    return k1,k2,k4,max(-40,min(40,k3))

def context_adjust(c,f,k1,k2,k4,k3,bracket,pod):
    cmc=f['cmc']
    if bracket==4:
        k1+= (4 if cmc<=2 else 0) - (6 if cmc>=6 else 0) - (10 if cmc>=8 else 0)
        if f['tutor'] or f['counter_spell'] or f['stax']: k1+=5
        if f['is_pw'] and cmc>=6: k1-=6
        if f['is_land'] and f['etb_tapped']: k1-=12;k2-=18;k4-=10
        k2+= (5 if cmc<=2 else -4 if cmc>=5 else 0)
        k4-= (6 if cmc>=6 else 0)
    if bracket==5:
        # cEDH: speed/combo/free interaction only; slow value crushed
        fast = cmc<=2 or f['free_cast'] or f['alt_cost'] or has(text_of(c),r'without paying|exile .* from your hand')
        if f['is_land']:
            if f['etb_tapped']: k1-=38;k2-=45;k4-=30
            elif len([x for x in f['produced'] if x in 'WUBRG'])>=2: k1+=8
        elif f['is_pw']:
            k1-= 26 if cmc>=4 else 10
            if f['stax'] or f['counter_spell']: k1+=14
            k4-=14
        else:
            if fast and (f['ramp_mana'] or f['tutor'] or f['counter_spell'] or f['removal'] or f['draw'] or f['stax']): k1+=10
            if cmc>=4: k1-=14
            if cmc>=6: k1-=16
            if f['wipe'] and cmc>=5: k1-=12
            if f['tutor']: k1+=8
            if f['win'] or f['extra_turn']: k1+=6
        k2+= (8 if cmc<=1 else 4 if cmc==2 else -10 if cmc>=5 else 0)
        k4-= (10 if cmc>=5 else 0)
        k3=round(k3*0.6)  # Tam synergy matters less vs raw cEDH power
    if pod==6:
        if f['each_opponent']: k1+=5
        if f['wipe']: k1+=4
        if f['removal'] and not f['wipe']: k1-=3
        if f['is_pw']: k4-=5  # more attackers
        if has(text_of(c),r'goad|each player|voting|will of the council'): k1+=4
    else: # 5P
        if f['removal'] and not f['wipe']: k1+=2
        if f['is_pw']: k4+=3
    clip=lambda x:max(0,min(100,x))
    return clip(k1),clip(k2),clip(k4),max(-40,min(40,k3))

def round5(x): return 5*math.floor(x/5+0.5)

rows=[]
for item in pool:
    c=facts[item['oracle_id']]; f=features(c); r=role(c,f)
    bk=base_scores(c,f)
    for bracket in (3,4,5):
        for pod in (5,6):
            k1,k2,k4,k3=context_adjust(c,f,*bk,bracket,pod)
            k1,k2,k4,k3=[round(x) for x in (k1,k2,k4,k3)]
            hr_raw=0.45*k1+0.25*k2+0.30*k4+0.30*k3
            hr=max(0,min(100,hr_raw))
            holistic=int(round(max(0,min(100,0.55*k1+0.20*k2+0.25*k4+0.22*k3))))
            rows.append({
              'oracle_id':item['oracle_id'],'name':c['name'],
              'context_id':f"TAM|BR{bracket}|{pod}P|superfriends-proliferate@v1-blind",
              'commander':'Tam, the Possibility','bracket':bracket,'pod_size':pod,
              'strategy':'superfriends-proliferate@v1-blind (assumed, not frozen in v4)',
              'role_primary_blind':r,'mana_value':f['cmc'],'type_line':c['type_line'],
              'color_identity':''.join(c.get('color_identity') or []),
              'rater_id':'blind-rater-1-rule-rubric','rater_count':1,
              'K1':k1,'K2':k2,'K4':k4,'K3':k3,'holistic':holistic,
              'H_r':round(hr,2),'H_single_rater_raster5':int(round5(hr)),
              'H_freeze_median3':None,'H_status':'SINGLE_RATER_ONLY_FREEZE_H_NULL',
              'U':None,'P':None,'Q':None,'delta':None,'G':None,'G_status':'BLIND_ONLY',
              'delta_reason':'NO_CONTRIBUTING_CHANNEL: U no effective_n/p_role/pod_size-exact join; P <300/arm undocumented; Q <2 independent context-exact sources documented',
              'contract':'CPL-CCER-V3-HYBRID','contract_version':'3.0.0+scope-amendment-BR345-5P6P',
            })
print(len(rows))
with open(f"{BASE}/tam-blind-rating.jsonl","w") as fh:
    for r in rows: fh.write(json.dumps(r,ensure_ascii=False)+"\n")
with open(f"{BASE}/tam-blind-rating.csv","w",newline="") as fh:
    w=csv.DictWriter(fh,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
# summary stats
summ={}
for bracket in (3,4,5):
    for pod in (5,6):
        sel=[r for r in rows if r['bracket']==bracket and r['pod_size']==pod]
        hs=sorted(r['H_single_rater_raster5'] for r in sel)
        summ[f'BR{bracket}_{pod}P']={'n':len(sel),'mean_Hr':round(statistics.mean(r['H_r'] for r in sel),2),
          'median_raster':statistics.median(hs),'p10':hs[len(hs)//10],'p90':hs[9*len(hs)//10],
          'ge75':sum(1 for h in hs if h>=75),'ge60':sum(1 for h in hs if h>=60),
          'le25':sum(1 for h in hs if h<=25),
          'top15':[(r['name'],r['H_single_rater_raster5']) for r in sorted(sel,key=lambda x:-x['H_r'])[:15]],
          'bottom10':[(r['name'],r['H_single_rater_raster5']) for r in sorted(sel,key=lambda x:x['H_r'])[:10]]}
summ['roles']=dict(collections.Counter(r['role_primary_blind'] for r in rows if r['bracket']==3 and r['pod_size']==6))
Path(BASE,"work").mkdir(exist_ok=True)
json.dump(summ,open(f"{BASE}/work/summary.json","w"),indent=1,ensure_ascii=False)
print(json.dumps(summ,indent=1,ensure_ascii=False)[:6000])

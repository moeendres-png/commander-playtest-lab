import json,re,collections,os
W=os.path.dirname(os.path.abspath(__file__))
rows=json.load(open(f'{W}/all.json'))
def has(r,pat): return bool(re.search(pat,r['_oracle'],re.I))
fams={
 'suchland_fetch_battlefield': lambda r: has(r,r'search your library') and has(r,r'put (it|that card|them|those cards|up to)[^.]*onto the battlefield') and has(r,r'\b(land|forest|plains|island|swamp|mountain|basic)\b'),
 'fetchland_self_sac': lambda r: 'Land' in r['_type'] and has(r,r'sacrifice this land: search'),
 'mana_add': lambda r: has(r,r'\badd \{|add one mana|add an amount|adds? .* mana|tap .* for mana|whenever you tap .* for mana'),
 'zusatzkosten_explicit': lambda r: has(r,r'as an additional cost'),
 'zusatzkosten_broad': lambda r: has(r,r'as an additional cost|kicker|spree|gift a|buyback|flashback|escape|overload|entwine|escalate|replicate|multikicker|splice|awaken|surge|madness|spectacle|dash|blitz|prototype|bestow|morph|megamorph|disguise|cloak|plot|foretell|adventure|prepare|mutate|cycling|channel|transmute|transfigure|offering|evoke|ninjutsu|emerge|improvise|delve|convoke|affinity|undying|persist'),
 'kopie': lambda r: has(r,r'\bcopy\b|copies|enter(s)? as a copy|becomes a copy|create a token that.s a copy'),
 'schutz': lambda r: has(r,r'\bprotection from\b|\bhexproof\b|\bindestructible\b|\bward\b|\bshroud\b|phase(s|d)? out|prevent (all|the next|\d+) damage|can.t be countered|can.t be the target'),
 'empower': lambda r: has(r,r'empower'),
 'airbend': lambda r: has(r,r'airbend'),
 'earthbend': lambda r: has(r,r'earthbend'),
 'eintritt_getappt_oracle': lambda r: has(r,r'enters tapped|enters the battlefield tapped|put .* onto the battlefield tapped|as .* enters, you may pay'),
}
for k,f in fams.items():
    sel=[r for r in rows if f(r)]
    print(k,len(sel),collections.Counter(r['deck'] for r in sel),collections.Counter(r['status'] for r in sel))
    json.dump(sel,open(f'{W}/fam_{k}.json','w'),ensure_ascii=False)
# unconditional untapped claims in reason/notes/claims
def txt(r): return (r.get('reason') or '')+' | '+' | '.join((r.get('notes') or {}).values())+' | '+' | '.join(c.get('claim','') for c in r.get('rule_claims') or [])
for pat in [r'ungetappt',r'\buntapped\b',r'verdoppl',r'doppel.*mana|mana.*doppel',r'alle[rnms]? (eigenen )?(token|kreaturen|permanent)',r'unzerstörbar|indestructible',r'schützt (alle|alles|deine|eigene)',r'hexproof',r'kopiert']:
    sel=[r for r in rows if re.search(pat,txt(r),re.I)]
    print('CLAIM',pat,len(sel))

import json,re,os,collections,hashlib
W=os.path.dirname(os.path.abspath(__file__)); OUT=os.path.dirname(W)
rows=json.load(open(f'{W}/all.json'))
by={(r['deck'],r['name']):r for r in rows}
decisions={}  # (deck,name,family) -> dict ; a card can appear in multiple families, final per card merged worst
def add(deck,name,family,verdict,code,note):
    r=by.get((deck,name))
    if not r: print('MISSING',deck,name); return
    key=(deck,name)
    rank={'PASS':0,'C_PROCESS':1,'B_MINOR':2,'A_MATERIAL':3,'HOLD':4}
    if key in decisions and rank[decisions[key]['verdict']]>=rank[verdict] and decisions[key]['verdict']!='PASS':
        decisions[key]['families'].append(family); decisions[key]['also'].append(f"{family}:{verdict}:{code}:{note}"); return
    if key in decisions:
        fam=decisions[key]['families']+[family]; also=decisions[key]['also']
    else: fam=[family]; also=[]
    decisions[key]={'deck':deck,'name':name,'oracle_id':r['oracle_id'],'wave':r['wave'],'H':r['H'],'status':r['status'],
      'families':fam,'verdict':verdict,'class_code':code,'note':note,'also':also,
      'score_effect':'NOT_ASSESSED_NO_SCORE_CORRECTION','mechanic_vs_score':'mechanic verdict only; H unchanged, re-rating decision separate'}

# --- Suchland/Fetch untapped claims (39) classify by target restriction
sel=[r for r in rows if re.search(r'search your library',r['_oracle'],re.I) and re.search(r'put (it|that card|them|those cards)[^.]*onto the battlefield',r['_oracle'],re.I) and re.search(r'ungetappt|untapped',r['_txt'],re.I)]
for r in sel:
    o=r['_oracle'].lower()
    if 'basic land' in o or 'basic forest or island' in o:
        add(r['deck'],r['name'],'suchland_fetch','PASS','S0','Basic-Ziel: kein eigener Eintritts-Ersatzeffekt des Ziels; ungetappt-Aussage tragfähig (Fremdeffekte ausserhalb der Karte nicht Teil der Aussage).')
    elif r['name'] in ('Fabled Passage','Elven Passage','Horizon Explorer',"Urza's Cave",'Flagstones of Trokair','Demolition Field'):
        add(r['deck'],r['name'],'suchland_fetch','PASS','S0','Ungetappt-Aussage bedingt formuliert bzw. bezieht sich auf die Karte selbst, nicht unconditional auf das Suchziel.')
    else:
        add(r['deck'],r['name'],'suchland_fetch','A_MATERIAL','S1_ENTRY_CONDITION','Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor.')
# tapped-oracle omission (no tapped mention) -> B only where ramp immediacy implied; list from dump1
for deck,name in [('tam','Disorienting Choice'),('tam','Binding the Old Gods'),('tam','Archdruid\'s Charm'),('tam','Sword of the Animist'),('tam','Primeval Herald'),('chulane','Disorienting Choice')]:
    add(deck,name,'suchland_fetch','B_MINOR','S1_ENTRY_CONDITION','Oracle: Ziel kommt getappt; Begründung/Notes erwähnen getappten Eintritt nicht (keine falsche Ungetappt-Behauptung, daher B statt A).')

# --- Mana Verdopplung (+1 statt x2)
mana_double=[('tam','Groundchuck & Dirtbag'),('tam',"Mirari's Wake"),('tam','Vorinclex, Voice of Hunger'),
 ('chulane','Extraplanar Lens'),('chulane','Zendikar Resurgent'),('chulane','Keeper of Progenitus'),
 ('chulane','Heartbeat of Spring'),('chulane','Dictate of Karametra'),('chulane','Regal Behemoth')]
for deck,name in mana_double:
    add(deck,name,'mana','B_MINOR','S2_QUANTIFICATION','Oracle gibt +1 Mana je Tap (bzw. +{G}), keine Verdopplung; nur bei Quelle mit genau 1 Mana äquivalent, bei Mehr-Mana-Ländern falsch. Reason/Claim nennt teils korrekt Zusatzmana, K1-Notiz überzeichnet.')
add('chulane','Kinnan, Bonder Prodigy','mana','A_MATERIAL','S2_QUANTIFICATION','K1 "Mana-Verdopplung" falsch: +1 Mana eines produzierten Typs je Nichtland-Tap; Sol Ring ergibt 3 statt 4. Reason selbst korrekt ("ein Mana extra"), Fehler sitzt in K1-Notiz/Komponente. Scorewirkung nicht hier korrigiert.')
add('chulane','Mana Reflection','mana','PASS','S0','Oracle verdoppelt tatsächlich ("twice as much"); Verdopplungs-Aussage korrekt.')
add('chulane','Doubling Cube','mana','PASS','S0','Oracle verdoppelt ungenutztes Mana; korrekt.')
add('tam','Utopia Sprawl','mana','B_MINOR','S5_CONDITION_DROPPED','Zusatzmana ist Farbe der beim Eintritt gewählten Farbe, nicht je Tap beliebige Farbe; Claim nennt Wahl korrekt, Reason überzeichnet.')

# --- Zusatzkosten explicit (59): PASS except Mask
for r in rows:
    if re.search(r'as an additional cost',r['_oracle'],re.I):
        add(r['deck'],r['name'],'zusatzkosten','PASS','S0','Zusatzkosten-Element in Reason/Notes/Claim benannt (Opfer/Abwurf/Leben/Behold/Squad/Waterbend o.ä.); keine Kostenunterschlagung gefunden.')
add('chulane','Mask of the Mimic','zusatzkosten','A_MATERIAL','S4_COST_OMISSION','Pflicht-Zusatzkosten "sacrifice a creature" fehlen in Reason, K2 ({U}) und Claim vollständig. Ziel darf gegnerische Nichttoken-Kreatur sein, Suche bleibt eigene Bibliothek; Singleton macht Treffer selten, nicht logisch leer (gleicher Name via Token-Kopie/Clone des Gegners bzw. eigener Kopie möglich, Grossrunde erhöht Zielpool). H=20 bleibt, keine Scorekorrektur.')

# --- Prepare/Kopie-Kosten
for r in rows:
    if re.search(r'prepared|prepare',r['_oracle'],re.I):
        add(r['deck'],r['name'],'kopie_prepare','PASS','S0','Prepare/Kopie behandelt, Kopiekosten bzw. Bedingung benannt oder HOLD korrekt gesetzt; keine materielle Kopie-Aussage falsch.')
for deck,name,note in [
 ('tam','Emeritus of Truce // Swords to Plowshares','K2 nennt nur 3 Mana Kreatur; Kopiekosten {W} der Swords-Kopie fehlen.'),
 ('chulane','Harmonized Trio // Brainstorm','K2 "1 Mana plus Brainstorm" lässt Kopiekosten {U} implizit; Gesamt 1+1 plus Tap-Kosten zum Vorbereiten.'),
 ('chulane','Emergency Phytomedic // Seed Suture','K2 "1 Mana" ohne Kopiekosten {G/W}; Gesamt 1+1.'),
 ('chulane','Yavimaya Bloomsage // Channel','Notes nennen nur Kreaturenkosten; Channel-Kopiekosten fehlen in der Kostenbilanz.')]:
    add(deck,name,'kopie_prepare','B_MINOR','S4_COST_OMISSION',note)
add('chulane','Glasspool Mimic // Glasspool Shore','kopie','B_MINOR','S3_SCOPE','K3 "kopiert ETB/Landfall" vage/falsch gerichtet: Klon kopiert eigene Kreatur (ETB-Trigger der Kopie), Landseite ist Alternative, kein Landfall-Kopieren. Chulane-Zeile aus Stichprobe; TAM-Zeile korrekt formuliert (PASS dort).')

# --- Empower/Airbend/Earthbend
for r in rows:
    if re.search(r'empower|airbend|earthbend',r['_oracle'],re.I):
        add(r['deck'],r['name'],'empower_air_earth','PASS','S0','Mechanik-Aussage gegen Regelfakt (Empower Jace/Airbend/Earthbend) tragfähig; Erinnerungstext vorhanden oder Aussage generisch korrekt.')
empower_b=[('tam','Sanctum Lurker','"Jace wird gestärkt": Empower verstärkt nur Jace-Token, erzeugt ihn sonst; Nicht-Token-Jace wird nicht verstärkt. Kein Erinnerungstext auf Karte.'),
 ('tam','Rewrite Regrets','"stärkt Jace" ohne Token-Einschränkung/Erzeugung.'),
 ('tam','Way of the Mentor','Token-Erzeugung unconditional behauptet; bei vorhandenem Jace-Token nur +5 Loyalty, kein neuer Walker.'),
 ('tam','Hexhaven Battalion','Jace-Token unconditional; bei vorhandenem Token nur +2.'),
 ('tam','Way of the Warlord','Token-Erzeugung unconditional; bei vorhandenem Token nur +5.'),
 ('tam','Way of the Healer','Token-Erzeugung unconditional; bei vorhandenem Token nur +5.'),
 ('tam',"Theorist's Proxy",'Token-Erzeugung unconditional; bei vorhandenem Token nur +3.'),
 ('tam','Arcane Amphisbaena','Token-Erzeugung unconditional; bei vorhandenem Token nur +2.'),
 ('tam','Mindseeker Oculus','Token-Erzeugung unconditional; bei vorhandenem Token nur +4.'),
 ('tam','No Admittance','Jace-Token mit Surveil/Draw als gegeben; bei vorhandenem Token nur +1 Loyalty.'),
 ('tam','Way of the Pyromancer','"Macht Jace-Token" unconditional; bei vorhandenem Token nur +2.'),
 ('chulane','Avatar of Burgeoning Echoes','Reason setzt Jace-Token mit Surveil/Draw voraus; bei vorhandenem Token nur +2 Loyalty.')]
for deck,name,note in empower_b: add(deck,name,'empower','B_MINOR','S5_CONDITION_DROPPED',note)
for deck,name in [('chulane','Appa, Loyal Sky Bison'),('chulane','Appa, Steadfast Guardian')]:
    add(deck,name,'airbend','B_MINOR','S5_CONDITION_DROPPED','Recast triggert Chulane nur bei Kreatur; Airbend-Ziel ist beliebiges eigenes Nonland-Permanent, Recast für {2} mit normalem Timing.')
add('tam','Fatehold Charm','empower','HOLD','S9_HOLD_INCONSISTENCY','Empower ohne Erinnerungstext im Paket; mit neuem Regelfakt RF-EMPOWER-JACE jetzt bewertbar, HOLD als Paket-Entscheidung korrekt, Neubewertung nötig, kein Ersatzscore.')
add('chulane','Airbender Ascension','airbend','HOLD','S9_HOLD_INCONSISTENCY','Airbend ohne Erinnerungstext im Paket; mit RF-AIRBEND jetzt bewertbar (Exil, Owner-Recast {2}, normales Timing), Neubewertung nötig.')
add('chulane','Earthbender Ascension','earthbend','HOLD','S9_HOLD_INCONSISTENCY','Earthbend ohne Erinnerungstext im Paket; mit RF-EARTHBEND jetzt bewertbar (0/0 Haste Landkreatur +2 Counter, Rückkehr getappt bei Tod/Exil), Neubewertung nötig.')

# --- Schutz overgeneral screen findings
add('tam','Heroic Intervention','schutz','B_MINOR','S3_SCOPE','"vor Removal und Wipes" überbreit: Hexproof+Indestructible hilft nicht gegen Exil, -X/-X, Opfer oder Bounce-Wipes.')
add('tam','Elspeth, Knight-Errant','schutz','B_MINOR','S3_SCOPE','Emblem macht "alles" unzerstörbar; Oracle nur Artefakte/Kreaturen/Verzauberungen/Länder, keine Planeswalker.')
add('chulane','Elspeth, Knight-Errant','schutz','B_MINOR','S3_SCOPE','Ultimative "macht alles unzerstörbar"; Planeswalker sind nicht umfasst.')
add('chulane','Everybody Lives!','schutz','B_MINOR','S3_SCOPE','"Team-Hexproof/Indestructible" unterschlägt Symmetrie: alle Kreaturen aller Spieler erhalten Hexproof+Indestructible.')
add('chulane','Paladin Danse, Steel Maverick','schutz','B_MINOR','S3_SCOPE','"Team-Unzerstörbar" nur Artefakt- und Mensch-Kreaturen, nicht gesamtes Team (Reason nennt Einschränkung, K1-Notiz überzeichnet).')
add('chulane','Divine Visitation','schutz_token','B_MINOR','S3_SCOPE','"Alle eigenen Token" statt nur Kreaturen-Token (aus Stichprobe, hier Schutz/Token-Scope).')
add('chulane','Fog Patch','schutz','B_MINOR','S3_SCOPE','"Verhindert Kampfschaden" übertrieben: Angreifer werden geblockt, Trample-Überschuss bleibt möglich.')

# --- Prior sample A/B reclassified + Rocket
add('chulane','Dewdrop Cure','zusatzkosten_gift','A_MATERIAL','S4_COST_OMISSION','Gift-Modus unterschlagen: mit Gift bis zu drei statt zwei Kreaturen MV<=2 zurück; Reason stellt Gift nur als Gegner-Karte dar.')
add('chulane','Final Showdown','zusatzkosten_spree','A_MATERIAL','S4_COST_OMISSION','K2 "1 bis 7 Mana" falsch: Basis {W} plus Spree-Modi, Minimum 2, alle Modi 8.')
add('chulane','Rocket Launcher','zusatzkosten_aktivierung','B_MINOR','S4_COST_OMISSION','Reason nennt 4+2 Mana korrekt, K2 nur {4}; Einsatzverzögerung (kontrolliert seit Zugbeginn) und Mehrfach-Aktivierung vor Zerstörung im nächsten End Step unterschlagen ("danach zerstört es sich" verkürzt). Kein belegter Scorefehler, H=20 bleibt.')
add('chulane','The Legend of Yangchen // Avatar Yangchen','airbend_saga','B_MINOR','S5_CONDITION_DROPPED','Kapitel II bedingt (Gegner darf 3 ziehen, nur dann selbst 3); Reason "zieht drei" unconditional.')

# --- Extremes score/class separated
add('tam','Bayou','extrem_score','A_MATERIAL','S10_SCORE_CLASS','Kein Mechanikfehler: H=95 überzeichnet Zwei-Farben-Dual-Klasse gegenüber Any-Color/anderen Duals (Komponenten/Rundung). Regelmechanik vs Score getrennt; keine Scorekorrektur hier.')
add('tam','Multiversal Passage','extrem_score','A_MATERIAL','S10_SCORE_CLASS','Ein-Farben-Land (gewählter Basislandtyp, plus 2 Leben oder getappt, kein fetchbarer Typ) in K1/K3 wie Dual/WUBRG-Hilfe dargestellt; Mechanik-Einschränkung verschwiegen, Verdikt betrifft Score-Klasse, keine Korrektur hier.')

out=sorted(decisions.values(),key=lambda d:(d['deck'],d['name']))
with open(f'{OUT}/entscheidungen.jsonl','w') as f:
    for d in out: f.write(json.dumps(d,ensure_ascii=False)+"\n")
print(len(out),collections.Counter(d['verdict'] for d in out))
print(collections.Counter(d['class_code'] for d in out))
for d in out:
    if d['verdict'] in ('A_MATERIAL','HOLD'): print(d['deck'],d['name'],d['H'],d['class_code'])
json.dump(out,open(f'{W}/decisions.json','w'),ensure_ascii=False)

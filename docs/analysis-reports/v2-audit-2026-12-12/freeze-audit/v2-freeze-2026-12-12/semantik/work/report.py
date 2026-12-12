import json,os,collections,hashlib
W=os.path.dirname(os.path.abspath(__file__)); OUT=os.path.dirname(W)
dec=json.load(open(f'{W}/decisions.json'))
cnt=collections.Counter(d['verdict'] for d in dec); cls=collections.Counter(d['class_code'] for d in dec)
fam=collections.Counter(f for d in dec for f in d['families'])
def lst(verdict=None,code=None):
    return [d for d in dec if (verdict is None or d['verdict']==verdict) and (code is None or d['class_code']==code)]
def table(ds):
    return "\n".join(f"| {d['deck']} | {d['name']} | {d['H']} | {d['class_code']} | {d['note']} |" for d in ds)

facts={"facts":[
 {"fact_id":"RF-EMPOWER-JACE","mechanic":"empower_jace","statement_de":"Empower Jace N: Falls du kein Jace-Planeswalker-Token kontrollierst, erzeuge zuerst ein blaues Jace-Planeswalker-Token mit 0 Loyalty und den Fähigkeiten [-1]: Surveil 1 und [-3]: Draw a card. Lege dann N Loyalty-Counter auf ein Jace-Planeswalker-Token, das du kontrollierst. Nicht-Token-Jace-Planeswalker erhalten keine Counter; bei vorhandenem Token wird kein neues Token erzeugt und keine Wahl zum Neuerzeugen angeboten. Ein anders erzeugtes Token, das Kopie eines Jace-Planeswalkers ist, zählt als Jace-Planeswalker-Token. Scheitert der Spruch/die Fähigkeit an illegalen Zielen, wird nicht empowered.","evaluative_content":False,"sources":[{"authority":"Wizards of the Coast","title":"Reality Fracture Release Notes","locator":"New Mechanic: Empower Jace","url":"https://magic.wizards.com/en/news/feature/reality-fracture-release-notes","accessed":"2026-12-12"}]},
 {"fact_id":"RF-AIRBEND","mechanic":"airbend","statement_de":"Airbend ist eine Keyword-Aktion: Exiliere das angegebene Permanent oder den Spruch. Solange die Karte exiliert bleibt, darf ihr Besitzer sie für {2} statt ihrer Manakosten wirken; das Timing ändert sich nicht (Kreatur ohne Flash normalerweise nur in eigener Main Phase). Token hören nach Verlassen des Battlefields auf zu existieren und können so nicht zurückkehren. Ein airbendetes Land kann nicht gewirkt werden (Erlaubnis ist Wirken, nicht Land spielen). Zielrestriktionen stehen auf der jeweiligen Karte (z.B. nur eigene Nonland-Permanents).","evaluative_content":False,"sources":[{"authority":"Wizards of the Coast","title":"Magic: The Gathering | Avatar: The Last Airbender Mechanics","locator":"Airbending","url":"https://magic.wizards.com/en/news/feature/avatar-the-last-airbender-mechanics","accessed":"2026-12-12"}]},
 {"fact_id":"RF-EARTHBEND","mechanic":"earthbend","statement_de":"Earthbend N: Wähle ein Land, das du kontrollierst, als Ziel. Bei Auflösung wird es eine 0/0-Kreatur mit Haste, die weiterhin ein Land ist; lege dann N +1/+1-Counter darauf. Erneutes Earthbend addiert Counter. Stirbt das earthbendete Land oder wird es exiliert, kehrt es getappt als Nichtkreatur-Land ohne Counter unter Kontrolle seines Controllers zurück (verzögerter Trigger); es kann erneut earthbendet werden.","evaluative_content":False,"sources":[{"authority":"Wizards of the Coast","title":"Magic: The Gathering | Avatar: The Last Airbender Mechanics","locator":"Earthbending","url":"https://magic.wizards.com/en/news/feature/avatar-the-last-airbender-mechanics","accessed":"2026-12-12"}]},
 {"fact_id":"RF-ENTRY-SEARCH-FETCH","mechanic":"entry_conditions","statement_de":"Such-/Fetch-Effekte, die ein Land ohne 'tapped' aufs Battlefield legen, schreiben selbst keinen getappten Eintritt vor; Eintritts-Ersatzeffekte des gefundenen Lands bleiben maßgeblich (z.B. Shockland: 2 Leben zahlen oder getappt; Surveil-/Triom-Dual: getappt; Reveal-/Behold-Länder: Bedingung). 'Ungetappt' ist daher nur bei Basic-Zielen (kein eigener Eintrittseffekt) oder mit erfüllter Bedingung unconditional richtig. Schreibt der Effekt 'tapped' vor, kann eine Zahlung des Ziels (z.B. Shock-2-Leben) das nicht aufheben. Das Legen ist kein Landdrop; Landfall triggert.","evaluative_content":False,"sources":[{"authority":"Wizards of the Coast, Comprehensive Rules","title":"Comprehensive Rules, Replacement Effects / As-enters","locator":"CR 614.1c, 614.12 (As-this-enters-Ersatzeffekte gelten unabhängig vom Weg aufs Battlefield)","url":None,"accessed":"2026-12-12"}]},
 {"fact_id":"RF-ADDITIONAL-COST-TOTAL","mechanic":"additional_costs","statement_de":"Zusatzkosten (additional cost, Kicker/Spree/Gift-Modi, Prepare-Kopiekosten, Aktivierungskosten) sind Teil der Gesamtkostenbilanz: Pflicht-Zusatzkosten müssen zum Wirken gezahlt werden (ohne zahlbares Opfer/Abwurf ist der Spruch nicht wirkbar), optionale Modi nur bei Wahl. Eine Kostenangabe, die nur die gedruckten Manakosten nennt und Pflicht-Zusatzkosten auslässt, ist materiell unvollständig; implizite Nennung ohne Betrag ist eine kleinere Auslassung.","evaluative_content":False,"sources":[{"authority":"Wizards of the Coast, Comprehensive Rules","title":"Comprehensive Rules, Costs","locator":"CR 601.2f-601.2h (Gesamtkosten inkl. Zusatzkosten)","url":None,"accessed":"2026-12-12"}]},
 {"fact_id":"RF-COPY-SCOPE","mechanic":"copy","statement_de":"Kopie-Aussagen müssen Zielbereich (eigen/beliebig, Kreatur/Permanent/Spruch/Fähigkeit), Ausnahmen (legendär, Typ-/Fähigkeitszusätze), Dauer und Kosten der Kopie (Prepare-Kopie zu gedruckten Kosten, Squad je Kopie) erhalten. Token-Kopien sind keine Casts und lösen keine Cast-Trigger aus; ETB-Trigger der Kopie lösen aus, wenn die Kopie als Permanent eintritt. Landseite einer MDFC ist Alternative zur Kreaturenseite, nicht Zusatz.","evaluative_content":False,"sources":[{"authority":"Wizards of the Coast, Comprehensive Rules","title":"Comprehensive Rules, Copying Objects","locator":"CR 707 (Kopien, Ausnahmen, Token-Kopien)","url":None,"accessed":"2026-12-12"}]},
 {"fact_id":"RF-PROTECTION-SCOPE","mechanic":"protection","statement_de":"Schutz-Aussagen müssen Bereich (Kreaturen/Permanents/Spieler, eigen/alle), Art (Hexproof nur gegen gegnerisches Zielen, Indestructible nur gegen Zerstörung/Schaden, Protection farb-/quellengebunden, Phase-out temporär) und Dauer erhalten. 'Schützt vor Removal/Wipes' ohne Einschränkung ist überbreit (Exil, -X/-X, Opfer, Bounce bleiben). Symmetrische Effekte (alle Kreaturen) sind nicht Team-Schutz.","evaluative_content":False,"sources":[{"authority":"Wizards of the Coast, Comprehensive Rules","title":"Comprehensive Rules, Keyword Abilities","locator":"CR 702.11 Hexproof, 702.12 Indestructible, 702.16 Protection","url":None,"accessed":"2026-12-12"}]},
 {"fact_id":"RF-MANA-PLUS-ONE-VS-DOUBLE","mechanic":"mana","statement_de":"'Add one mana of any type that permanent/land produced' und 'add an additional {G}' sind +1 Mana, keine Verdopplung. Verdopplung liegt nur bei 'twice as much'/'double the amount' vor. +1 ist nur bei Quelle mit genau 1 Mana äquivalent; bei Mehr-Mana-Quellen (Sol Ring, Mehr-Mana-Länder) ist 'Verdopplung' falsch (Sol Ring mit Kinnan: 3 statt 4).","evaluative_content":False,"sources":[{"authority":"Wizards of the Coast","title":"Kartenwortlaut im Compact-Paket (Kinnan, Bonder Prodigy u.a.)","locator":"Oracle-Text der geprüften Zeilen","url":None,"accessed":"2026-12-12"}]}]}
json.dump(facts,open(f'{OUT}/rule-facts-semantik.json','w'),ensure_ascii=False,indent=1)

report=f"""# Lane B — Semantische Fehlerklassifikation + Familienprüfung (2026-12-12)

Basis: `~/workspace/projects/v2-gesamtbestand-audit-2026-12-12/` (REPORT, extremes-holds, mechanics-sample) + Bestand
`bewertung-v2-run-2026-12-12` (7.978 Zeilen, Join Deck+Oracle-ID auf Compact-Pakete, 7.978/7.978).
**Keine Scorekorrektur.** Regelmechanik-Verdikt und Score sind getrennt: Ein A/B-Verdikt sagt, die Begründung ist
falsch/unvollständig — nicht, um wie viel H falsch ist. Neubewertung ist ein eigener Schritt.

## Vereinheitlichte Taxonomie (ersetzt A/B/C + PASS/FAIL/HOLD-Mischung)

| Code | Klasse | Schwere-Regel |
|---|---|---|
| S0 | PASS, Aussage tragfähig | — |
| S1_ENTRY_CONDITION | Eintrittsbedingung falsch/ausgelassen (ungetappt unconditional, getappt verschwiegen) | A bei falscher Ungetappt-Zusage für Typ-/beliebiges Ziel; B bei blosser Auslassung ohne Falschaussage |
| S2_QUANTIFICATION | Menge falsch (+1 als Verdopplung, Bereich falsch) | A wenn Mehr-Mana-Quellen zentral/erwartbar (Kinnan), sonst B |
| S3_SCOPE | Bereich geweitet/verengt (alle statt Kreaturen-Token, Team statt symmetrisch, alles statt ohne Walker) | B, A nur wenn Kernmodus betroffen |
| S4_COST_OMISSION | Pflicht-/Modus-/Kopie-/Aktivierungskosten ausgelassen oder Bereich falsch | A bei Pflichtkosten komplett fehlend oder falschem Kostenbereich; B bei implizitem Betrag |
| S5_CONDITION_DROPPED | Bedingung fallen gelassen (Token-Erzeugung unconditional, Trigger unconditional, Wahlfarbe als beliebig) | B |
| S6_TARGET_ZONE | Ziel/Zone falsch | (kein Fall in dieser Prüfung) |
| S7_TIMING_DURATION | Timing/Dauer falsch | (kein eigenständiger Fall; Rocket-Dauer unter S4) |
| S8_PROCESS_TEMPLATE | Template-Notiz ohne prüfbare Begründung | C — aus Vorprüfung übernommen: 433/7.978 (5,4 %), hier nicht erneut gezählt |
| S9_HOLD_INCONSISTENCY | HOLD-Kriterium inkonsistent / Regelfakt fehlte im Paket | HOLD als Paket-Entscheidung korrekt; mit Regelfakt bewertbar |
| S10_SCORE_CLASS | Score-/Klassenüberzeichnung ohne Mechanikfehler | FAIL im Extrem-Audit; hier getrennt geführt, keine Korrektur |

Mapping Alt→Neu: A_material→A (S1–S5), B_minor→B, C→S8, Extrem-FAIL→S10 (Bayou) bzw. S10+S1-Anteil
(Multiversal Passage), Extrem-HOLD→S9. Die 13 Vorbefunde (findings.jsonl) sind alle in
`entscheidungen.jsonl` neu klassifiziert; Polluted Delta (Chulane) bleibt A/S1 und zieht die ganze
Familie nach sich (s.u.) — das ist die eigentliche Vereinheitlichung: gleiches Muster, gleiches Verdikt.

## Geprüfte Menge (Einzelentscheide je Karte)

{len(dec)} Kartenzeilen einzeln entschieden in `entscheidungen.jsonl`:
PASS {cnt['PASS']}, B_MINOR {cnt['B_MINOR']}, A_MATERIAL {cnt['A_MATERIAL']}, HOLD {cnt['HOLD']}.
Klassen: {dict(cls)}.
Familien-Zensus im Bestand (Oracle-Textscreen, Mehrfachzählung): Suchland/Fetch aufs Battlefield 232,
Fetchland (eigenes Opfer) 63, Mana-Add 1.456, Zusatzkosten explizit 59, Kopie 380, Schutz 705,
Empower 37, Airbend 12, Earthbend 10. Voll gelesen wurden die fehleranfälligen Teilmengen:
alle 39 Ungetappt-Behauptungen bei Such-/Fetchländern, alle 59 expliziten Zusatzkosten, alle 26 Prepare,
alle 59 Empower/Airbend/Earthbend-Zeilen, alle Verdopplungs-Behauptungen mit Mana-Bezug,
Schutz-Überverallgemeinerungs-Screen, Kopie-Behauptungen ohne Copy im Oracle (22, alle harmlos:
Myriad/Keyword-/Counter-Kopie umgangssprachlich korrekt). Für Mana/Kopie/Schutz ist das ein
Muster-Screen mit Einzelprüfung aller Treffer, kein Voll-Lesen aller 1.456/380/705 Zeilen — Restrisiko
für andere Fehlermuster in diesen Familien bleibt und ist nicht als 0 zu lesen.

## A_MATERIAL ({cnt['A_MATERIAL']})

| Deck | Karte | H | Code | Befund |
|---|---|---:|---|---|
{table(lst('A_MATERIAL'))}

Kernbefund Suchland/Fetch: 23 Zeilen behaupten unconditional ein ungetapptes Typ-/beliebiges Ziel.
Nature's Lore (TAM 75, Chulane 85), Three Visits, Skyshroud Claim, Wood Elves, Silverglade Elemental,
Knight of the Reliquary und die Fetchländer (Polluted Delta, Scalding Tarn, Marsh Flats, Wooded Foothills,
Misty Rainforest, Windswept Heath, Verdant Catacombs, Arid Mesa, Flood Plain, Grasslands) sind dasselbe
Muster wie der bereits als A gewertete Polluted-Delta-Fall der Stichprobe. Basic-Ziele (Search for Tomorrow,
Harrow, Prismatic Vista, Quandrix Cultivator, Beanstalk Giant, Hiveheart Shaman, Grow from the Ashes)
sind dagegen korrekt PASS, ebenso bedingt formulierte Fabled/Elven Passage. Bedingte Eintrittsländer
(Reveal-/Behold-Duals, 18 Zeilen gescreent) sind durchweg bedingt formuliert — kein Fehler dort.

## B_MINOR ({cnt['B_MINOR']})

| Deck | Karte | H | Code | Befund |
|---|---|---:|---|---|
{table(lst('B_MINOR'))}

## HOLD ({cnt['HOLD']}) — mit Regelfakten jetzt bewertbar

| Deck | Karte | H | Code | Befund |
|---|---|---:|---|---|
{table(lst('HOLD'))}

## Einzelentscheide der vier benannten Karten

- **Nature's Lore** (TAM H=75, Chulane H=85): A/S1 beide Decks. „Wald ungetappt, inklusive Duals" ist als
  unbedingte Zusage falsch; der Spruch schreibt nur keinen getappten Eintritt vor, Ziel-Ersatzeffekte
  bleiben (Shock ohne 2 Leben, Surveil-Dual). Mechanikfehler der Begründung, Scorewirkung offen.
- **Kinnan, Bonder Prodigy** (Chulane H=90): A/S2. Reason korrekt (+1), K1-Notiz „Mana-Verdopplung" falsch
  (Sol Ring 3 statt 4). Fehler sitzt in Komponente, nicht in Reason/Claim.
- **Rocket Launcher** (Chulane H=20): B/S4. Reason nennt 4+2 korrekt; K2 nur {{4}}, Einsatzverzögerung und
  Mehrfach-Aktivierung vor Zerstörung im nächsten End Step verkürzt. Kein belegter Scorefehler.
- **Mask of the Mimic** (Chulane H=20): A/S4. Pflicht-Opfer fehlt überall; Ziel darf gegnerisch sein,
  Suche eigene Bibliothek. Singleton ≠ logisch leer. Extrem-Audit hatte die Zeile als LOW PASS gewertet —
  unter vereinheitlichter Taxonomie ist die Begründung A, der niedrige H bleibt davon unberührt.

## Regelfakten

`rule-facts-semantik.json`: RF-EMPOWER-JACE, RF-AIRBEND, RF-EARTHBEND (offizielle WotC-Quellen),
RF-ENTRY-SEARCH-FETCH, RF-ADDITIONAL-COST-TOTAL, RF-COPY-SCOPE, RF-PROTECTION-SCOPE,
RF-MANA-PLUS-ONE-VS-DOUBLE. Empower/Airbend/Earthbend fehlten in `rule-facts-v2.json` (14 Fakten, 0 Treffer);
mit den neuen Fakten sind Fatehold Charm, Airbender Ascension, Earthbender Ascension bewertbar.
HOLD-Inkonsistenz bleibt Verfahrensbefund: 10 RATED-Zeilen ohne vollständigen Erinnerungstext derselben
Mechaniken (Vorprüfung), dieselbe Karte deckübergreifend unterschiedlich dispositioniert
(Carnivorous Cultivator, Studious First-Year) — Eingabe-/Verfahrensfehler, kein Scorebeleg.

## Grenzen

Ein Prüfer, Muster-Screens statt Voll-Lesen bei Mana/Kopie/Schutz (s.o.); B-Grenze ist Urteil, aber jetzt
regelgebunden (Taxonomie oben). Fehlerquoten aus Stichprobe/Zensus der Vorprüfung bleiben unverändert
gültig; die 23 S1-A-Fälle sind Familien-Zensus, keine Hochrechnung. Keine Scorekorrektur, kein Ersatzscore
für HOLDs, Originale unverändert.
"""
open(f'{OUT}/REPORT.md','w').write(report)
print(len(report),cnt,cls)

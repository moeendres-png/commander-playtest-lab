# Lane B — Semantische Fehlerklassifikation + Familienprüfung (2026-12-12)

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

212 Kartenzeilen einzeln entschieden in `entscheidungen.jsonl`:
PASS 136, B_MINOR 44, A_MATERIAL 29, HOLD 3.
Klassen: {'S0': 136, 'S9_HOLD_INCONSISTENCY': 3, 'S5_CONDITION_DROPPED': 16, 'S1_ENTRY_CONDITION': 29, 'S4_COST_OMISSION': 8, 'S2_QUANTIFICATION': 10, 'S3_SCOPE': 8, 'S10_SCORE_CLASS': 2}.
Familien-Zensus im Bestand (Oracle-Textscreen, Mehrfachzählung): Suchland/Fetch aufs Battlefield 232,
Fetchland (eigenes Opfer) 63, Mana-Add 1.456, Zusatzkosten explizit 59, Kopie 380, Schutz 705,
Empower 37, Airbend 12, Earthbend 10. Voll gelesen wurden die fehleranfälligen Teilmengen:
alle 39 Ungetappt-Behauptungen bei Such-/Fetchländern, alle 59 expliziten Zusatzkosten, alle 26 Prepare,
alle 59 Empower/Airbend/Earthbend-Zeilen, alle Verdopplungs-Behauptungen mit Mana-Bezug,
Schutz-Überverallgemeinerungs-Screen, Kopie-Behauptungen ohne Copy im Oracle (22, alle harmlos:
Myriad/Keyword-/Counter-Kopie umgangssprachlich korrekt). Für Mana/Kopie/Schutz ist das ein
Muster-Screen mit Einzelprüfung aller Treffer, kein Voll-Lesen aller 1.456/380/705 Zeilen — Restrisiko
für andere Fehlermuster in diesen Familien bleibt und ist nicht als 0 zu lesen.

## A_MATERIAL (29)

| Deck | Karte | H | Code | Befund |
|---|---|---:|---|---|
| chulane | Arid Mesa | 55 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Dewdrop Cure | 55 | S4_COST_OMISSION | Gift-Modus unterschlagen: mit Gift bis zu drei statt zwei Kreaturen MV<=2 zurück; Reason stellt Gift nur als Gegner-Karte dar. |
| chulane | Final Showdown | 80 | S4_COST_OMISSION | K2 "1 bis 7 Mana" falsch: Basis {W} plus Spree-Modi, Minimum 2, alle Modi 8. |
| chulane | Flood Plain | 50 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Grasslands | 65 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Kinnan, Bonder Prodigy | 90 | S2_QUANTIFICATION | K1 "Mana-Verdopplung" falsch: +1 Mana eines produzierten Typs je Nichtland-Tap; Sol Ring ergibt 3 statt 4. Reason selbst korrekt ("ein Mana extra"), Fehler sitzt in K1-Notiz/Komponente. Scorewirkung nicht hier korrigiert. |
| chulane | Knight of the Reliquary | 75 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Mask of the Mimic | 20 | S4_COST_OMISSION | Pflicht-Zusatzkosten "sacrifice a creature" fehlen in Reason, K2 ({U}) und Claim vollständig. Ziel darf gegnerische Nichttoken-Kreatur sein, Suche bleibt eigene Bibliothek; Singleton macht Treffer selten, nicht logisch leer (gleicher Name via Token-Kopie/Clone des Gegners bzw. eigener Kopie möglich, Grossrunde erhöht Zielpool). H=20 bleibt, keine Scorekorrektur. |
| chulane | Misty Rainforest | 85 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Nature's Lore | 85 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Polluted Delta | 80 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Scalding Tarn | 75 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Silverglade Elemental | 60 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Skyshroud Claim | 75 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Three Visits | 75 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Verdant Catacombs | 80 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Windswept Heath | 90 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Wood Elves | 70 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| chulane | Wooded Foothills | 85 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| tam | Bayou | 95 | S10_SCORE_CLASS | Kein Mechanikfehler: H=95 überzeichnet Zwei-Farben-Dual-Klasse gegenüber Any-Color/anderen Duals (Komponenten/Rundung). Regelmechanik vs Score getrennt; keine Scorekorrektur hier. |
| tam | Marsh Flats | 80 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| tam | Multiversal Passage | 90 | S10_SCORE_CLASS | Ein-Farben-Land (gewählter Basislandtyp, plus 2 Leben oder getappt, kein fetchbarer Typ) in K1/K3 wie Dual/WUBRG-Hilfe dargestellt; Mechanik-Einschränkung verschwiegen, Verdikt betrifft Score-Klasse, keine Korrektur hier. |
| tam | Nature's Lore | 75 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| tam | Polluted Delta | 90 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| tam | Scalding Tarn | 75 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| tam | Skyshroud Claim | 70 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| tam | Three Visits | 65 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| tam | Wood Elves | 60 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |
| tam | Wooded Foothills | 75 | S1_ENTRY_CONDITION | Typ-/beliebiges Landziel unconditional als ungetappt behauptet; Eintritts-Ersatzeffekte des Ziels (Shock ohne Zahlung, Surveil-/Triom-Dual u.a.) bleiben massgeblich. Effekt schreibt nur keinen getappten Eintritt vor. |

Kernbefund Suchland/Fetch: 23 Zeilen behaupten unconditional ein ungetapptes Typ-/beliebiges Ziel.
Nature's Lore (TAM 75, Chulane 85), Three Visits, Skyshroud Claim, Wood Elves, Silverglade Elemental,
Knight of the Reliquary und die Fetchländer (Polluted Delta, Scalding Tarn, Marsh Flats, Wooded Foothills,
Misty Rainforest, Windswept Heath, Verdant Catacombs, Arid Mesa, Flood Plain, Grasslands) sind dasselbe
Muster wie der bereits als A gewertete Polluted-Delta-Fall der Stichprobe. Basic-Ziele (Search for Tomorrow,
Harrow, Prismatic Vista, Quandrix Cultivator, Beanstalk Giant, Hiveheart Shaman, Grow from the Ashes)
sind dagegen korrekt PASS, ebenso bedingt formulierte Fabled/Elven Passage. Bedingte Eintrittsländer
(Reveal-/Behold-Duals, 18 Zeilen gescreent) sind durchweg bedingt formuliert — kein Fehler dort.

## B_MINOR (44)

| Deck | Karte | H | Code | Befund |
|---|---|---:|---|---|
| chulane | Appa, Loyal Sky Bison | 65 | S5_CONDITION_DROPPED | Recast triggert Chulane nur bei Kreatur; Airbend-Ziel ist beliebiges eigenes Nonland-Permanent, Recast für {2} mit normalem Timing. |
| chulane | Appa, Steadfast Guardian | 80 | S5_CONDITION_DROPPED | Recast triggert Chulane nur bei Kreatur; Airbend-Ziel ist beliebiges eigenes Nonland-Permanent, Recast für {2} mit normalem Timing. |
| chulane | Avatar of Burgeoning Echoes | 70 | S5_CONDITION_DROPPED | Reason setzt Jace-Token mit Surveil/Draw voraus; bei vorhandenem Token nur +2 Loyalty. |
| chulane | Dictate of Karametra | 65 | S2_QUANTIFICATION | Oracle gibt +1 Mana je Tap (bzw. +{G}), keine Verdopplung; nur bei Quelle mit genau 1 Mana äquivalent, bei Mehr-Mana-Ländern falsch. Reason/Claim nennt teils korrekt Zusatzmana, K1-Notiz überzeichnet. |
| chulane | Disorienting Choice | 60 | S1_ENTRY_CONDITION | Oracle: Ziel kommt getappt; Begründung/Notes erwähnen getappten Eintritt nicht (keine falsche Ungetappt-Behauptung, daher B statt A). |
| chulane | Divine Visitation | 60 | S3_SCOPE | "Alle eigenen Token" statt nur Kreaturen-Token (aus Stichprobe, hier Schutz/Token-Scope). |
| chulane | Elspeth, Knight-Errant | 65 | S3_SCOPE | Ultimative "macht alles unzerstörbar"; Planeswalker sind nicht umfasst. |
| chulane | Emergency Phytomedic // Seed Suture | 50 | S4_COST_OMISSION | K2 "1 Mana" ohne Kopiekosten {G/W}; Gesamt 1+1. |
| chulane | Everybody Lives! | 75 | S3_SCOPE | "Team-Hexproof/Indestructible" unterschlägt Symmetrie: alle Kreaturen aller Spieler erhalten Hexproof+Indestructible. |
| chulane | Extraplanar Lens | 50 | S2_QUANTIFICATION | Oracle gibt +1 Mana je Tap (bzw. +{G}), keine Verdopplung; nur bei Quelle mit genau 1 Mana äquivalent, bei Mehr-Mana-Ländern falsch. Reason/Claim nennt teils korrekt Zusatzmana, K1-Notiz überzeichnet. |
| chulane | Fog Patch | 45 | S3_SCOPE | "Verhindert Kampfschaden" übertrieben: Angreifer werden geblockt, Trample-Überschuss bleibt möglich. |
| chulane | Glasspool Mimic // Glasspool Shore | 65 | S3_SCOPE | K3 "kopiert ETB/Landfall" vage/falsch gerichtet: Klon kopiert eigene Kreatur (ETB-Trigger der Kopie), Landseite ist Alternative, kein Landfall-Kopieren. Chulane-Zeile aus Stichprobe; TAM-Zeile korrekt formuliert (PASS dort). |
| chulane | Harmonized Trio // Brainstorm | 75 | S4_COST_OMISSION | K2 "1 Mana plus Brainstorm" lässt Kopiekosten {U} implizit; Gesamt 1+1 plus Tap-Kosten zum Vorbereiten. |
| chulane | Heartbeat of Spring | 65 | S2_QUANTIFICATION | Oracle gibt +1 Mana je Tap (bzw. +{G}), keine Verdopplung; nur bei Quelle mit genau 1 Mana äquivalent, bei Mehr-Mana-Ländern falsch. Reason/Claim nennt teils korrekt Zusatzmana, K1-Notiz überzeichnet. |
| chulane | Keeper of Progenitus | 60 | S2_QUANTIFICATION | Oracle gibt +1 Mana je Tap (bzw. +{G}), keine Verdopplung; nur bei Quelle mit genau 1 Mana äquivalent, bei Mehr-Mana-Ländern falsch. Reason/Claim nennt teils korrekt Zusatzmana, K1-Notiz überzeichnet. |
| chulane | Paladin Danse, Steel Maverick | 60 | S3_SCOPE | "Team-Unzerstörbar" nur Artefakt- und Mensch-Kreaturen, nicht gesamtes Team (Reason nennt Einschränkung, K1-Notiz überzeichnet). |
| chulane | Regal Behemoth | 70 | S2_QUANTIFICATION | Oracle gibt +1 Mana je Tap (bzw. +{G}), keine Verdopplung; nur bei Quelle mit genau 1 Mana äquivalent, bei Mehr-Mana-Ländern falsch. Reason/Claim nennt teils korrekt Zusatzmana, K1-Notiz überzeichnet. |
| chulane | Rocket Launcher | 20 | S4_COST_OMISSION | Reason nennt 4+2 Mana korrekt, K2 nur {4}; Einsatzverzögerung (kontrolliert seit Zugbeginn) und Mehrfach-Aktivierung vor Zerstörung im nächsten End Step unterschlagen ("danach zerstört es sich" verkürzt). Kein belegter Scorefehler, H=20 bleibt. |
| chulane | The Legend of Yangchen // Avatar Yangchen | 60 | S5_CONDITION_DROPPED | Kapitel II bedingt (Gegner darf 3 ziehen, nur dann selbst 3); Reason "zieht drei" unconditional. |
| chulane | Yavimaya Bloomsage // Channel | 55 | S4_COST_OMISSION | Notes nennen nur Kreaturenkosten; Channel-Kopiekosten fehlen in der Kostenbilanz. |
| chulane | Zendikar Resurgent | 80 | S2_QUANTIFICATION | Oracle gibt +1 Mana je Tap (bzw. +{G}), keine Verdopplung; nur bei Quelle mit genau 1 Mana äquivalent, bei Mehr-Mana-Ländern falsch. Reason/Claim nennt teils korrekt Zusatzmana, K1-Notiz überzeichnet. |
| tam | Arcane Amphisbaena | 70 | S5_CONDITION_DROPPED | Token-Erzeugung unconditional; bei vorhandenem Token nur +2. |
| tam | Archdruid's Charm | 65 | S1_ENTRY_CONDITION | Oracle: Ziel kommt getappt; Begründung/Notes erwähnen getappten Eintritt nicht (keine falsche Ungetappt-Behauptung, daher B statt A). |
| tam | Binding the Old Gods | 70 | S1_ENTRY_CONDITION | Oracle: Ziel kommt getappt; Begründung/Notes erwähnen getappten Eintritt nicht (keine falsche Ungetappt-Behauptung, daher B statt A). |
| tam | Disorienting Choice | 65 | S1_ENTRY_CONDITION | Oracle: Ziel kommt getappt; Begründung/Notes erwähnen getappten Eintritt nicht (keine falsche Ungetappt-Behauptung, daher B statt A). |
| tam | Elspeth, Knight-Errant | 65 | S3_SCOPE | Emblem macht "alles" unzerstörbar; Oracle nur Artefakte/Kreaturen/Verzauberungen/Länder, keine Planeswalker. |
| tam | Emeritus of Truce // Swords to Plowshares | 60 | S4_COST_OMISSION | K2 nennt nur 3 Mana Kreatur; Kopiekosten {W} der Swords-Kopie fehlen. |
| tam | Groundchuck & Dirtbag | 60 | S2_QUANTIFICATION | Oracle gibt +1 Mana je Tap (bzw. +{G}), keine Verdopplung; nur bei Quelle mit genau 1 Mana äquivalent, bei Mehr-Mana-Ländern falsch. Reason/Claim nennt teils korrekt Zusatzmana, K1-Notiz überzeichnet. |
| tam | Heroic Intervention | 80 | S3_SCOPE | "vor Removal und Wipes" überbreit: Hexproof+Indestructible hilft nicht gegen Exil, -X/-X, Opfer oder Bounce-Wipes. |
| tam | Hexhaven Battalion | 55 | S5_CONDITION_DROPPED | Jace-Token unconditional; bei vorhandenem Token nur +2. |
| tam | Mindseeker Oculus | 70 | S5_CONDITION_DROPPED | Token-Erzeugung unconditional; bei vorhandenem Token nur +4. |
| tam | Mirari's Wake | 70 | S2_QUANTIFICATION | Oracle gibt +1 Mana je Tap (bzw. +{G}), keine Verdopplung; nur bei Quelle mit genau 1 Mana äquivalent, bei Mehr-Mana-Ländern falsch. Reason/Claim nennt teils korrekt Zusatzmana, K1-Notiz überzeichnet. |
| tam | No Admittance | 65 | S5_CONDITION_DROPPED | Jace-Token mit Surveil/Draw als gegeben; bei vorhandenem Token nur +1 Loyalty. |
| tam | Primeval Herald | 65 | S1_ENTRY_CONDITION | Oracle: Ziel kommt getappt; Begründung/Notes erwähnen getappten Eintritt nicht (keine falsche Ungetappt-Behauptung, daher B statt A). |
| tam | Rewrite Regrets | 75 | S5_CONDITION_DROPPED | "stärkt Jace" ohne Token-Einschränkung/Erzeugung. |
| tam | Sanctum Lurker | 70 | S5_CONDITION_DROPPED | "Jace wird gestärkt": Empower verstärkt nur Jace-Token, erzeugt ihn sonst; Nicht-Token-Jace wird nicht verstärkt. Kein Erinnerungstext auf Karte. |
| tam | Sword of the Animist | 55 | S1_ENTRY_CONDITION | Oracle: Ziel kommt getappt; Begründung/Notes erwähnen getappten Eintritt nicht (keine falsche Ungetappt-Behauptung, daher B statt A). |
| tam | Theorist's Proxy | 70 | S5_CONDITION_DROPPED | Token-Erzeugung unconditional; bei vorhandenem Token nur +3. |
| tam | Utopia Sprawl | 75 | S5_CONDITION_DROPPED | Zusatzmana ist Farbe der beim Eintritt gewählten Farbe, nicht je Tap beliebige Farbe; Claim nennt Wahl korrekt, Reason überzeichnet. |
| tam | Vorinclex, Voice of Hunger | 70 | S2_QUANTIFICATION | Oracle gibt +1 Mana je Tap (bzw. +{G}), keine Verdopplung; nur bei Quelle mit genau 1 Mana äquivalent, bei Mehr-Mana-Ländern falsch. Reason/Claim nennt teils korrekt Zusatzmana, K1-Notiz überzeichnet. |
| tam | Way of the Healer | 65 | S5_CONDITION_DROPPED | Token-Erzeugung unconditional; bei vorhandenem Token nur +5. |
| tam | Way of the Mentor | 65 | S5_CONDITION_DROPPED | Token-Erzeugung unconditional behauptet; bei vorhandenem Jace-Token nur +5 Loyalty, kein neuer Walker. |
| tam | Way of the Pyromancer | 75 | S5_CONDITION_DROPPED | "Macht Jace-Token" unconditional; bei vorhandenem Token nur +2. |
| tam | Way of the Warlord | 65 | S5_CONDITION_DROPPED | Token-Erzeugung unconditional; bei vorhandenem Token nur +5. |

## HOLD (3) — mit Regelfakten jetzt bewertbar

| Deck | Karte | H | Code | Befund |
|---|---|---:|---|---|
| chulane | Airbender Ascension | None | S9_HOLD_INCONSISTENCY | Airbend ohne Erinnerungstext im Paket; mit RF-AIRBEND jetzt bewertbar (Exil, Owner-Recast {2}, normales Timing), Neubewertung nötig. |
| chulane | Earthbender Ascension | None | S9_HOLD_INCONSISTENCY | Earthbend ohne Erinnerungstext im Paket; mit RF-EARTHBEND jetzt bewertbar (0/0 Haste Landkreatur +2 Counter, Rückkehr getappt bei Tod/Exil), Neubewertung nötig. |
| tam | Fatehold Charm | None | S9_HOLD_INCONSISTENCY | Empower ohne Erinnerungstext im Paket; mit neuem Regelfakt RF-EMPOWER-JACE jetzt bewertbar, HOLD als Paket-Entscheidung korrekt, Neubewertung nötig, kein Ersatzscore. |

## Einzelentscheide der vier benannten Karten

- **Nature's Lore** (TAM H=75, Chulane H=85): A/S1 beide Decks. „Wald ungetappt, inklusive Duals" ist als
  unbedingte Zusage falsch; der Spruch schreibt nur keinen getappten Eintritt vor, Ziel-Ersatzeffekte
  bleiben (Shock ohne 2 Leben, Surveil-Dual). Mechanikfehler der Begründung, Scorewirkung offen.
- **Kinnan, Bonder Prodigy** (Chulane H=90): A/S2. Reason korrekt (+1), K1-Notiz „Mana-Verdopplung" falsch
  (Sol Ring 3 statt 4). Fehler sitzt in Komponente, nicht in Reason/Claim.
- **Rocket Launcher** (Chulane H=20): B/S4. Reason nennt 4+2 korrekt; K2 nur {4}, Einsatzverzögerung und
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

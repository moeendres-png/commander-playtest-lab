# Lane C — Semantik-Zweitprüfung (2026-12-12)

Basis: Vollaudit-Zip `Muse-V2-Freeze-Draw-Vollaudit.zip`, dort Abschnitt **5**
(S-A01–S-A09; ein Abschnitt 8 existiert in diesem Bericht nicht) +
`v2-freeze-2026-12-12/semantik/` (REPORT, `entscheidungen.jsonl` 212 Zeilen,
SHA-256 `1b87ad6c…18cb`; Join auf `work/all.json` 7.978 Zeilen,
SHA-256 `748db5b8…cb8cb`, Deck+Oracle-ID). Jede geprüfte Zeile wurde gegen
Oracle-Text + Reason/Notes/Claims gelesen. **Keine Scorekorrektur, kein
Ersatzscore.** Drei getrennte Status je Fall: Regelrichtigkeit der Aussage,
Tragfähigkeit der Begründung (Verdikt), Score-Plausibilität (grundsätzlich
`NOT_ASSESSED`, Ausnahmen unten). Originale unverändert; Arbeit nur in
`v2-vollaudit-fix-2026-12-12/semantik/`.

## Ergebnis in Zahlen

Alt: PASS 136, B_MINOR 44, A_MATERIAL 29, HOLD 3 (davon 4 weitere
HOLD_RULES als PASS etikettiert).
Nach dieser Zweitprüfung (nur belegte Umklassifikationen, keine Hochrechnung):

| Verdikt (Mechanik/Begründung) | alt | neu |
|---|---:|---:|
| PASS | 136 | 119 |
| B_MINOR | 44 | 60 |
| A_MATERIAL | 29 | 26 |
| HOLD-Entscheidung valide (kein numerisches Urteil) | 3 | 7 |
| Summe | 212 | 212 |

Die 2 S10-Fälle (Bayou, Multiversal Passage) zählen neu als PASS der
Mechanik/Begründung mit separater offener Score-Frage, nicht als A.
29 A waren also nicht 29 gleichartige Regel-/Begründungsfehler: 23× S1,
je 1× S2 (Kinnan), S4 Final Showdown, S4 Mask of the Mimic = 26 A;
Dewdrop Cure A→B (falsches Etikett), 2× S10 heraus.

## Beanstandete Karten — Einzelentscheide

Status-Legende: R = Regelrichtigkeit, Bg = Begründung, S = Score-Plausibilität.

| Zeile | Karte (Deck, H) | R | Bg (alt→neu) | S | Befund |
|---|---|---|---|---|---|
| 005 | Abhorrent Oculus (chulane, 70) | falsch (Objektart) | PASS→**B/S3** | nicht geprüft | Manifest dread legt eine echte Karte verdeckt als 2/2 aufs Battlefield, kein Token (Oracle-Erinnerungstext; WotC Duskmourn Release Notes, „Manifest Dread"). „Token triggern Chulane nicht"/K3 „Token ohne Cast-Trigger" ist in der Schlussfolgerung (kein Creature-Cast) richtig, in der Objektart falsch; verdeckte Karte kann später aufgedeckt werden, Token nicht. B statt A, weil der bewertete Effekt (kein Cast-Trigger) stimmt. |
| 014 | Arid Mesa (chulane, 55) | falsch ×2 | A/S1→**A/S1+S3** | nicht geprüft | S1 bestätigt („Ungetapptes Ziel" unconditional). Zusätzlich S3: „in Bant nur Plains relevant, kein Grün/Blau" falsch — Suchtyp ≠ produziertes Mana; Plains-Duals mit Forest- (Temple Garden) bzw. Island-Typ (Hallowed Fountain) sind zulässige Ziele. Keine Aussage über den privaten Deckinhalt. |
| 061 | Flood Plain (chulane, 50) | falsch ×2 | A/S1→**A/S1+S3** | nicht geprüft | S1 bestätigt. Zusätzlich S3: „Fixing ohne Grün", K4 „Kein Grünzugang" falsch — Plains/Island-Suche kann z. B. Temple Garden (Plains Forest) finden. |
| 200 | Vraska's Final Mercy (tam, 70) | bedingt statt sicher | PASS→**B/S5** | nicht geprüft | „macht großen Jace-Token": bei vorhandenem Jace-Token nur +6 Loyalty, kein neuer Token (Erinnerungstext auf der Karte). Gleiche Formulierung ist anderswo B (s. Widersprüche). |
| 205 | Way of the Mind Sculptor (tam, 70) | bedingt statt sicher | PASS→**B/S5** | nicht geprüft | „Erzeugt Jace-Token", K3 „neuer Walker-Typ": nur falls kein Jace-Token kontrolliert wird, sonst +5. |
| 207 | Way of the Paradox (tam, 70) | bedingt statt sicher | PASS→**B/S5** | nicht geprüft | „schafft Walker-Token": sonst nur +5 auf vorhandenen Token. |
| 122 | Theorist's Proxy (chulane, 60) | bedingt statt sicher | PASS→**B/S5** | nicht geprüft | „erzeugt Jace-Token mit Surveil/Draw" unconditional; TAM-Zeile 192 derselben Karte mit gleicher Formulierung ist B — direkter Klassifikationswiderspruch, jetzt gleichgezogen. |
| 175 | Plan for All Outcomes (tam, 70) | falsch (Zone) + bedingt | PASS→**B/S6+S5** | nicht geprüft | „Bounce bei ETB" falsch: Besitzer legt das Permanent auf Ober- **oder** Unterseite seiner Bibliothek (Wahl des Besitzers), nicht auf die Hand; „up to one other" und „first noncreature spell each turn" (Claim korrekt, Reason „durch Nichtkreatur-Sprüche" ohne „erster") fallen weg; Jace-Token-Erzeugung zudem unconditional formuliert. |
| 191 | Tam, Observant Sequencer // Deep Sight (tam, 50) | falsch (Kosten) | PASS→**B/S4+S5** | nicht geprüft | „jeder Draw kostet zwei Mana und ein Land" suggeriert Landzahlung; Landfall bereitet nur vor, kein Land wird verbraucht. K1 „Draw per Landfall" ohne erneuten Cast/Kosten ({G}{U} je Kopie, danach unprepared; erneutes Vorbereiten stapelt nicht). |
| 143 | Bayou (tam, 95) | richtig | A/S10→**PASS (Mechanik/Begründung)** | **offen/unbewiesen** | „Ungetapptes Dual mit Basislandtypen, Top-Fixing", Claim korrekt. Kein Mechanik-/Begründungsfehler. Ob H=95 gegenüber Any-Color-/anderen Duals überzeichnet ist, ist eine Score-Klassenfrage ohne hier vorgelegten Vergleichszensus — als `QUESTION_UNPROVEN` getrennt führen, nicht als A_MATERIAL. Keine Korrektur. |
| 171 | Multiversal Passage (tam, 90) | richtig | A/S10→**PASS (Mechanik/Begründung)** | **offen/unbewiesen** | Reason/Claim korrekt: genau ein gewählter Basislandtyp, 2 Leben oder getappt. K3 „hilft WUBRG" ist keine falsche Regelmechanik (ein Typ pro Spiel, aber beliebige Wahl); K1 „starkes Fixing" ist Wertung. Score-Frage wie Bayou getrennt, unbewiesen, keine Korrektur. |

### Die 4 HOLD-PASS (plus 3 HOLD) — Zustände getrennt

Alle 7 HOLD_RULES-Zeilen erhalten neu den Zustand
`HOLD_DECISION_VALID` (die 3 bisherigen HOLD zusätzlich
`RULES_NOW_AVAILABLE`); keiner ist ein semantischer PASS eines numerischen
Urteils, keiner erhält einen Score.

| Zeile | Karte | alt | neu | Begründung |
|---|---|---|---|---|
| 022 | Carnivorous Cultivator // Enroot (chulane) | PASS | HOLD_DECISION_VALID | Prepared ohne Erinnerungstext im Paket; HOLD zulässig. (TAM-Zeile 148 derselben Karte wurde RATED — Verfahrensinkonsistenz, kein Scorebeleg.) |
| 050 | Emeritus of Abundance // Regrowth (chulane) | PASS | HOLD_DECISION_VALID | wie oben |
| 051 | Emeritus of Ideation // Ancestral Recall (chulane) | PASS | HOLD_DECISION_VALID | wie oben |
| 188 | Studious First-Year // Rampant Growth (tam) | PASS | HOLD_DECISION_VALID | Erinnerungstext vorhanden, aber Kopiekosten daraus nicht ableitbar; HOLD als Paket-Entscheidung zulässig |
| 007 | Airbender Ascension (chulane) | HOLD | HOLD_DECISION_VALID + RULES_NOW_AVAILABLE | mit RF-AIRBEND bewertbar, Neubewertung nötig |
| 042 | Earthbender Ascension (chulane) | HOLD | HOLD_DECISION_VALID + RULES_NOW_AVAILABLE | mit präzisiertem RF-EARTHBEND (s. u.) bewertbar |
| 156 | Fatehold Charm (tam) | HOLD | HOLD_DECISION_VALID + RULES_NOW_AVAILABLE | mit RF-EMPOWER-JACE bewertbar |

## Stichprobe der 212 — Methode und Ergebnis

Geprüft wurden 88/212 Zeilen einzeln (Liste `zweitpruefung.jsonl`):
**alle** 29 A_MATERIAL, **alle** 7 HOLD_RULES, die 7 beanstandeten
PASS-Zeilen (005, 122, 175, 191, 200, 205, 207) sowie eine Zufallsstichprobe
aus den übrigen PASS/B: Population 125 PASS (132 RATED-PASS minus 7
beanstandete) + 44 B; geschichtet 30 PASS + 10 B (≈ proportional),
`random.Random(20261212)`, Shuffle der sortierten Zeilennummern je Schicht,
ohne Zurücklegen. PASS-Stichprobe: 3, 4, 9, 10, 15, 27, 32, 39, 52, 60, 63,
70, 79, 82, 85, 91, 98, 103, 104, 109, 115, 116, 138, 148, 150, 151, 167,
193, 202, 206. B-Stichprobe: 13, 136, 139, 153, 159, 169, 189, 203, 204, 209.
Zusätzlich Muster-Screens über alle 212 (Empower, Squad, Verdopplung,
Ungetappt, Bounce, Manifest, Farbzugang) mit Einzelprüfung aller Treffer;
daraus 5 weitere Zeilen (125, 141, 147, 187, 198).

Ergebnis Stichprobe: **B 10/10 bestätigt** (kein Flip, keine
A-Hochstufung). **PASS 27/30 bestätigt, 3 Flips PASS→B**: L138 Academic
Ascent (K3 „erzeugt Walker-Typ Jace" unconditional, S5), L063 Galadhrim
Brigade und L115 Space Marine Devastator (Squad-Kopiekosten-Betrag fehlt in
Reason/Notes, S4 — gleiche Regel wie Prepare-B-Fälle). Das ist eine
Fehlerquote **innerhalb der bereits selektierten 212**, keine Aussage über
die 7.978; keine Hochrechnung vorgenommen.
A-Zensus: 23× S1 einzeln bestätigt (jede Zeile behauptet unconditional
„ungetappt/untapped" für Typ-/beliebiges Ziel); Kinnan A/S2, Final Showdown
A/S4 (Basis {W} + Modi, min. 2, max. 8), Mask of the Mimic A/S4
(Pflichtopfer fehlt überall) bestätigt; Dewdrop Cure **A→B/S5+S2**
(Gift benannt, aber Nutzen — bis zu drei statt zwei Kreaturen — fehlt; keine
falsche Aussage, S4-Etikett falsch); Bayou/Multiversal s. o.

## Klassifikationswidersprüche (alle 212, Muster-Screens)

1. **Empower-Erzeugung**: Unbedingte Erzeugung („erzeugt/macht/schafft
   Jace-Token", K3 „erzeugt/neuer Walker-Typ") ohne Bedingung in Reason/Claim
   war teils B (139, 160, 169, 173, 192, 203, 204, 208, 209), teils PASS
   (122, 138, 141, 147, 175, 187, 198, 200, 205, 207). Alle 10 PASS-Fälle →
   B/S5. Korrekt bedingt und PASS bleiben u. a. 149, 167, 174, 178, 180
   („erzeugt ihn notfalls"), 202 („Erzeugt oder verstärkt") — Bedingung in
   der Reason rettet auch ein unbedingtes K3; ohne sie ist K3 allein
   B-auslösend (141, 198). Regelvorschlag exakt so festschreiben.
2. **Squad-Kopiekosten**: Betrag genannt = PASS (64, 106, 126, 137);
   Betrag fehlt/implizit („Squad extra") war PASS (63, 115, 125) → B/S4,
   konsistent zu Prepare-B (Kopiekosten implizit = B).
3. **+1 als Verdopplung**: Kinnan A (nur K1-Notiz falsch, Reason korrekt),
   Land-„Verdoppler" B, obwohl dort teils die Reason selbst „Verdoppelt"
   sagt (71, 77, 99, 136, 170, 199). Nur mit explizitem Szenario-Kriterium
   konsistent (Mehr-Mana-Nichtland-Quellen zentral vs. Länder meist genau
   1 Mana); als reine Namensregel inkonsistent. Verdikte hier nicht geändert,
   Kriterium muss in die Taxonomie.
4. **Fetch-Farbzugang**: Zusätzlich zu 014/061 auch L134 Wooded Foothills
   (chulane) „nur kein Plains/Island direkt" falsch (Forest/Plains- und
   Forest/Island-Duals sind Ziele) → S3 als Zweitcode, A bleibt.
5. **HOLD-Disposition**: gleiche Karte deckübergreifend HOLD vs. RATED
   (Carnivorous Cultivator 022/148); 4 HOLD als PASS etikettiert (s. o.).
6. **S1-Grenze bestätigt**: Basic-Ziele und bedingte Formulierungen
   (Fabled/Elven Passage — L048: getappt rein, danach per Behold enttappen,
   korrekt beschrieben) bleiben PASS; „getappt rein, danach enttappen" ist
   von „ungetappt rein" zu trennen. RF-ENTRY-SEARCH-FETCH braucht den Zusatz
   „ohne andere Eintrittsmodifikatoren" (Basic allein ist unter Fremdeffekten
   nicht garantiert ungetappt).

## Regelfakten-Präzisierungen (Vorschläge, rein mechanisch)

**RF-EARTHBEND (ersetzt bisherige Fassung):** „Earthbend N: Ziel ist ein Land,
das du kontrollierst. Bei Auflösung wird es eine 0/0-Landkreatur mit Haste
zusätzlich zu seinen anderen Typen/Subtypen/Supertypen (inkl. daraus
folgender Mana-Fähigkeiten; keine Farbe wird verliehen); lege dann N
+1/+1-Counter darauf. Ein bereits animiertes Land kann erneut earthbendet
werden (Basis-P/T erneut 0/0, Counter addieren sich — P/T-Angaben sind daher
keine allgemeine Garantie). Stirbt das Land oder wird es exiliert, kehrt es
getappt als Nichtkreatur-Land unter Kontrolle des **Controllers des
Earthbend-Effekts** zurück (verzögerter Trigger; bei mehrfachem Earthbend ist
das erste maßgeblich), auch nach späterem Kontrollwechsel. Andere Zonen als
Friedhof/Exil lösen keine Rückkehr aus. Illegales Ziel bei Auflösung:
Earthbend tut nichts." Quelle: WotC, Avatar Release Notes, „New Keyword
Action: Earthbend" (abgerufen 2026-12-12).

**RF-GIFT (neu, aus RF-ADDITIONAL-COST-TOTAL herauslösen):** „Gift ist eine
optionale Zusatzkosten-Entscheidung beim Wirken: Du versprichst einem Gegner
das Geschenk und wählst ihn dabei; gegeben wird es erst später — bei
Permanents per ETB-Trigger, bei Instant/Sorcery bei Verrechnung vor den
übrigen Effekten. Wird der Spruch gecountert/entfernt, gibt es kein
Geschenk. Gift-Kosten nur einmal zahlbar. Der Gift-Modus kann Ziel-/Anzahl-
Anforderungen ändern (z. B. Dewdrop Cure: bis zu drei statt zwei Ziele)."
Quelle: WotC, Bloomburrow Release Notes, „New Mechanic: Gift" (abgerufen
2026-12-12). Zugleich RF-ADDITIONAL-COST-TOTAL von Bewertungsinhalt befreien:
letzter Satz („materiell unvollständig … kleinere Auslassung") ist
Audit-Klassifikation, gehört nicht in einen Blindinput-Regelfakt; Prepare-
Kopiekosten sind reguläre Wirkkosten der Kopie, Aktivierungskosten von
Wirkkosten trennen.

## Grenzen

Ein Prüfer; 88/212 Zeilen einzeln, Rest über Muster-Screens (kein
Voll-Lesen aller 212, schon gar nicht der 7.978). B-Grenze bleibt Urteil,
jetzt mit den oben festgeschriebenen Regeln reproduzierbar. Score-
Plausibilität außer Bayou/Multiversal (offen) nicht geprüft; kein H geändert.

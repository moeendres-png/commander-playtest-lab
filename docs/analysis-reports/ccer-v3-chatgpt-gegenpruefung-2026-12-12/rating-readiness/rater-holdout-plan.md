# CPL-CCER-V3-HYBRID — Rater-/Holdout-Logistikplan (BR3/BR4/BR5)

**Status: Planungsdokument, Pilot NOT_RUN, Produktion BLOCKED.**
Keine Ziehung, keine Bewertung, kein Gesamtscore. Start erst nach
gemergtem Freeze (inkl. Scope-Amendment in neuer Hauptversion) +
grüner CI auf dem exakten Freeze-Head + ausdrücklichem Hans-Go
für genau die zu startenden Zellen (§9). Dieses Dokument ist
keine Freigabe und kein Amendment.

**Scope (Hans):** Brackets **BR3/BR4/BR5** × Tischgrößen **5P/6P**
× Commander TAM + Chulane = **12 Zellen** (Kontexte).
**BR2 ist raus** (`OUT_OF_PILOT_SCOPE`, keine Zelle, keine Zahlen,
keine Verwendung seiner Evidenz für BR3/BR4/BR5). 4P/7P/8P bleiben
UNKNOWN/unvalidiert. Keine Poolung über Bracket, Tischgröße,
Commander, Strategie oder Snapshot; jede Zelle gated getrennt.
UNKNOWN ≠ PASS, NOT_RUN ≠ PASS, fehlend = `null`, nie `0`.
Keine Gate-Senkung, keine Scorekorrekturen.

**Quellen:** `phase-b-b1-methodenfreeze-v3.md` (Vertrag 3.0.0,
Rater/Holdout/Gates §4/§7/§8 — maßgeblich),
`phase-b-pilot-vorbereitung-b345.md` (Design-Konflikt, B4/B5-Lücken),
`phase-b-pilot-final.md` (Design B, in Umfängen durch v3 §10.2
superseded), `phase-b-b5-scope-amendment.md` (12-Zellen-Matrix,
Arithmetik §6). Zahlen unten sind Quellenzahlen, als solche
gekennzeichnete Arithmetik daraus oder **UNKNOWN**.

> Namensfalle: „Freeze B3/B4" (Arbeitspakete Ziehung/Blindheit
> bzw. Auswertung) ≠ Bracket BR3/BR4. Unten immer „BR3/BR4/BR5"
> für Brackets.

---

## 1. Zellen und Stufen je Zelle

Zelle = `(commander, bracket ∈ {BR3,BR4,BR5}, pod_size ∈ {5,6},
strategy@version, snapshot)`. Strategie und Snapshot werden je
Zelle eingefroren; ob dieselbe Strategie über Brackets gilt, ist
UNKNOWN, bis sie je Zelle benannt ist.

Stufen je Zelle (Design A / v3 §7.1, unverändert je Zelle):

| Stufe | Items je Zelle | Zweck |
|---|---:|---|
| Regel | 24 | materielle Regel-Falschaussagen (G6) |
| Methode | 48 | Formular-/Rubrik-Feasibility, Vollständigkeit (G7); danach verbrannt |
| Kalibrierung | 120 | G1–G3 primär, G6, Retest-Quelle |
| Holdout (versiegelt) | 120 | MAE-Primärvergleich, Paare, Human-Referenz |
| Paare | 60 | Partition der 120 Holdout-Karten (keine neuen Items), sekundär |
| Retest | exakt 12 | Teilmenge der Kalibrierung (keine neuen Items) |

Summe: **312 verschiedene Items je Zelle**. Holdout-Δ-Quoten je
Zelle exakt: `DELTA_UNKNOWN` 30 / `DELTA_ZERO` 42 / `DELTA_POS` 24 /
`DELTA_NEG` 24 (bestimmbar 90/120, Δ≠0 48/120). Unerfüllbare Quote
= HOLD/UNKNOWN, keine Auffüllung aus anderer Klasse, keine
Quotenlockerung. Der Sampler sieht nur die Δ-Klasse, nie den Wert.

## 2. Modell-Rater: exakt 3, Blindurteil

- **Exakt 3 unabhängige Modell-Rater aus ≥ 2 Modellfamilien**
  (3 Familien angestrebt; bei 2 Familien Verteilung 2+1 offenlegen
  + Leave-one-family-out-Sensitivität). „Mindestens 3" gibt es
  nicht: ein 4. Rater änderte Median/ICC-Nenner/Gate-Arithmetik
  und wäre eine neue Vertragsversion (v3 §4.2).
- Je Item urteilen alle 3 Rater. Aggregation: `H_r` je Rater aus
  dessen K1/K2/K4 (0–100) und K3 (−40…+40),
  `H = round5_half_up(Median(H_1,H_2,H_3))`. **H verlangt 3/3
  vollständige `H_r`**; fehlt eines, ist H `null` (kein Median
  aus zwei, keine Imputation). Holistisches Urteil (ganzzahlig
  0–100) getrennt, in separater Sitzung **vor** den Komponenten,
  geht nicht in H ein; es ist die Gate-Variable G1–G5.
- Exakte Modellversionen, Generierungsparameter, Prompt-/
  Instruktions-Hash und Sitzungsstruktur werden im Freeze
  eingefroren. Wechsel/Ausfall nach Bewertungsbeginn = HOLD,
  kein Ersatz; Ersatz nur vor der ersten Bewertung (neues Roster,
  Protokoll). Ein Item pro Sitzung/Kontext, kein Verlauf, keine
  Rückmeldung, kein Retrieval/keine Werkzeuge/kein Browsing;
  ist das technisch nicht umsetzbar, wird die tatsächliche
  Struktur vor Freeze protokolliert und als Limitation berichtet.
- Rater sind an Stichprobenauswahl und Δ-Gewichten nicht
  beteiligt. Provenienz je Bewertung Pflicht (Rater-Pseudonym,
  Familie/Version, Prompt-Hash, Paket-ID/Hash, Oracle-ID, Kontext,
  Zeitstempel, Rohantwort-Hash); ohne vollständige Provenienz
  zählt die Bewertung in keinem Gate (wie fehlend + HOLD-Prüfung).
- Modell-Rater geben **keine** Paarurteile ab (Design-B-Paaraufgaben
  superseded, v3 §7.2).

## 3. Human-Holdout: 2 Experten + Adjudikation

- **Exakt 2 unabhängige menschliche Experten + 1 unabhängiger
  Adjudicator** je Zelle (v3 §7.4), blind unter denselben
  Bedingungen wie die Modell-Rater, vor der Entblindung, ohne
  Kenntnis von H/Δ/G, V2/V2c oder fremden Urteilen.
- Umfang je Zelle: beide Experten urteilen alle **120 Holdout-
  Karten** (holistisch zuerst in separater Sitzung, danach
  K1–K4 + Begründung, deskriptiv) und alle **60 Paare**
  (A stärker / B stärker / Gleichstand, A/B-Position je Paar und
  Experte randomisiert, nach Abgabe/Versiegelung der Kartenurteile).
- **Adjudikation nur bei Konflikt:** Kartenkonflikt =
  `|h1 − h2| > 10` oder materielle Regeluneinigkeit; Paarkonflikt
  = unterschiedliche Richtung bzw. Tie gegen Richtung. Der
  Adjudicator urteilt blind (sieht weder Experten-Identitäten
  noch h1/h2/H/Δ/G).
- Referenz je Karte: ohne Konflikt `R_i = (h1+h2)/2`, mit Konflikt
  `R_i = Median(h1,h2,h3)`. Paar-Referenz: übereinstimmendes
  Urteil, bei Widerspruch Mehrheit der drei. `R_i` ist nur
  MAE-Referenz, kein neues H, kein Produktionswert, kein 5er-Raster.
- Fehlendes Experten-Urteil oder fehlendes `h3` bei Konflikt ⇒
  `R_i = null`, Human-Holdout unvollständig, Zelle **UNKNOWN**,
  keine Übernahmeempfehlung, kein Ersatz durch Modell-Rater,
  keine Imputation. Inter-Human-Übereinstimmung (ICC,
  Median-Differenz, Anteil ≥ 15, Konfliktquote) wird berichtet,
  ist aber kein nachträglich erfundenes Gate.
- Konfliktzahl (und damit Adjudikator-Last) ist **UNKNOWN**,
  Obergrenze je Zelle 120 Karten- + 60 Paar-Konflikte = 180,
  volle Matrix höchstens 2.160 Adjudikator-Urteile (§6).

## 4. Blindheit und Disjunktheit

**Blindheit (Modell-Rater und Human-Experten gleich):** Sichtbar
nur Commander, eingefrorener Kontext (Bracket, Tischgröße,
Strategie), Karten-Regelfakten aus der eingefrorenen Faktenquelle
(Name, Manakosten, Typ, Oracle-Text, Stärke/Widerstand o. Ä.),
Rubrik mit Ankern, Formular. **Niemals** sichtbar: Usage-Daten,
Preise, Besitz/Sammlungsstatus, Altwerte (H, Bänder, frühere
Ratings, V2/V2c), Δ-Werte/-Status/-Klasse, Guides,
Simulationsergebnisse, fremde Bewertungen, Stufen-/Schicht-/
Gate-Details, Paarungs-/Ersatzstatus. Erzwingung über
Paket-Allowlist + Deny-Scan, pseudonyme `item_id`s,
Begründungspflicht je Item; Verweis auf verbotene Information in
einer Begründung = Blindheitsvorfall (HOLD, §8). Ehrliche
Restleckage: Kartenname ist sichtbar, Trainingswissen kann
Popularität erinnern — wird berichtet, nicht wegdefiniert.

**Disjunktheit:** Oracle-IDs paarweise disjunkt über alle Stufen
(Regel/Methode/Kalibrierung/Holdout) **und per Default global
über Zellen und Commander** inkl. Cross-Commander-Intersektionen
(v3 §3.2/§7.1, Amendment §5.2). Paare und Retest erzeugen keine
neuen Items. Ziehungsreihenfolge Holdout → Kalibrierung → Methode
→ Regel (Holdout zuerst versiegelt), TAM zuerst (kleinerer
Rahmen); deterministische Hash-Rang-Ziehung (HMAC-SHA256,
Custodian-Geheimnis ≥ 16 Byte, nur Commitments im Protokoll),
stratifiziert nach Primärrolle + Flags schwach/neu/selten,
Ersatzlisten je Schicht/Zelle, Ersatz nur vor erster Bewertung
derselben Stufe/Zelle mit Grundcode, Reproduktionsprüfung
(bitidentischer Ergebnis-Hash), kein Seed-Shopping (Seedwechsel =
Amendment, erhobene Bewertungen für neue Stichprobe wertlos).
Verbrannte Items werden nie wieder gezogen.

**Versiegelung/Rollentrennung:** Verwahrung (Sampler/Seed/Listen)
≠ Paketbau ≠ Rater-Betrieb ≠ Analyse. Holdout-Liste nur als Hash
veröffentlicht, Access-Log hash-verkettet, Δ-Werte des Holdouts
bis zur Entblindung versiegelt (vor Ziehung nur Δ-Klassen- und
Rahmen-Aggregate für Power zulässig). **Entblindung genau einmal**,
erst wenn H, Δ, `R_i`, Paar-Referenzen und synthetisch geprüfte
Auswerteskripte eingefroren/gehasht sind. Kein Rückfluss aus dem
Holdout in Gewichte, Prompts oder Auswahl.

**Rahmen-Konflikt (Blocker, nicht wegplanbar):** Volle Matrix
braucht 1.872 disjunkte Items je Commander; TAM-Bezugsmenge ist
1.649 (113,5 %) — mit aktuellem Rahmen und Disjunktheit
arithmetisch unerfüllbar. Dazu Δ≠0-Quote 48/Zelle × 6 Zellen =
288 je Commander gegenüber bekannter TAM-BR3-Δ≠0-Population 115;
BR4-/BR5-Δ-Populationen UNKNOWN, TAM BR5 evidenzleer
(EDHREC N = 10, Archidekt N = 3), 5P-Δ ohne sitzexakte Evidenz
UNKNOWN. Gestaffelte Ausführung (§7) löst das nicht: wer zuerst
nur BR3×6P zieht, verbrennt Karten für die übrigen Zellen.
Machbarkeit aller 12 Kontexte wird daher in Welle 0 gemeinsam
geprüft, bevor irgendein Urteil erhoben wird; Rahmen-Neubau je
Bracket vs. Karten-Wiederverwendung mit Kontaminationsdesign vs.
kleinerer Zellen-Umfang mit Power-Verlust ist ein offener
Hans-Entscheid (§10), keine stille Abkürzung.

## 5. Retest (≥ 24 h)

- **Exakt 12 Items je Zelle**, stratifizierte Teilmenge der
  Kalibrierung (≥ 1 je benannter Rolle, soweit Zellen es
  hergeben), **dieselben 12 Items für alle 3 Rater**, Liste bis
  zur Retest-Welle versiegelt, neue `item_id`s, neue
  randomisierte Reihenfolge, keine Retest-Kennzeichnung, keine
  Erstbewertung sichtbar.
- **Abstand ≥ 24 h** zwischen Erst- und Retest-Bewertung desselben
  Items durch denselben Rater, Zeitstempel protokolliert; kürzer
  macht die Retest-Bewertung ungültig. Das ist die einzige harte
  Zeitbedingung des Piloten.
- Primärvariable ist das holistische Urteil; Komponenten werden
  danach erneut erhoben, `H_r`-Retest-Differenzen nur deskriptiv.
- Gates je Rater und Zelle: G4 Median der absoluten
  Retest-Differenzen **≤ 5**, G5 **≥ 10/12** mit Differenz ≤ 10.
  Fehlend/ungültig ≥ 1 ⇒ G4/G5 **UNKNOWN** (Nenner bleibt 12,
  kein PASS auf Teilmenge). Ehrlich: bei wahrer In-±10-Quote 0,85
  besteht ein Rater G5 mit ≈ 74 % — Grobfilter, kein
  Präzisionsbeweis, Schwelle wird nicht gesenkt.

## 6. Gates je Zelle (keine Senkung, kein Pooling)

Alle Schwellen gelten **je Zelle** (Commander × BR3/BR4/BR5 ×
5P/6P). Gepoolte Werte nur deskriptiv etikettiert; sie heilen
kein FAIL/UNKNOWN. Berichtet wird immer die volle 12-Zellen-
Tabelle (PASS / FAIL / NOT_RUN / UNKNOWN je Gate mit
Zähler/Nenner bzw. Schätzer + KI).

| Gate | Definition (Population) | Schwelle |
|---|---|---|
| G1 | ICC(2,1), absolute Übereinstimmung, Einzelmessung, holistische Urteile, Kalibrierung 120 × 3, 95 %-Bootstrap-KI berichtet | **≥ 0,80** |
| G2 | Median aller absoluten paarweisen Rater-Differenzen, holistisch, Kalibrierung (Nenner 360 bei Vollständigkeit) | **≤ 10** |
| G3 | Anteil paarweiser absoluter Differenzen ≥ 15, holistisch, Kalibrierung | **≤ 20 %** (≤ 72/360) |
| G4 | Median absoluter Retest-Differenzen, holistisch, je Rater (12 Items) | **≤ 5** |
| G5 | Retests mit Differenz ≤ 10, je Rater | **≥ 10/12** |
| G6 | Materielle Regel-Falschaussagen nach Adjudikation, alle Stufen, inkl. ungelöster Dispute | **0** (offen ⇒ G6 UNKNOWN, blockiert PASS) |
| G7 | Rater-Triaden-**Vollständigkeit**, Methode: Items mit allen 3 Ratern vollständig (holistisch + K1–K4 + Begründung + Provenienz) | **≥ 44/48** |
| MAE | Je Zelle genau einmal auf versiegeltem Holdout: `M = MAE_H − MAE_G ≥ 1,0` Punkt **und** untere 95 %-Bootstrap-Grenze `> 0`; Floor `n_c ≥ 72` und Δ≠0 in `P_c` ≥ 36 und `mean|Δeff| ≥ 1,0`, sonst UNKNOWN | beide Teile |
| Human | Holdout vollständig + blind (§3); fehlend ⇒ Zelle UNKNOWN | vollständig |

Warnungen gegen Design-Vermischung:

- **44/48 ist G7-Vollständigkeit (Design A/v3), kein
  Triaden-Platzierungs-Gate.** Die gleichlautende Zahl als
  „korrekte Platzierungen" aus Design B (`phase-b-pilot-final.md`
  §4.2, dort ICC auf n = 24, G2/G3-Nenner 72, Paar-Gates
  ≥ 29/36 und ≥ 15/18) ist superseded und darf nicht mit G7
  verwechselt oder zitiert werden.
- Paar-Konkordanz (H- vs. `G_roh`-Ordnung gegen Human-Paar-
  Referenz, 60 Paare/Zelle) ist sekundär deskriptiv mit
  Bootstrap-KI, **kein Übernahme-Gate**; Gleichstand ist Tie, nie
  halber Treffer; 60/60 Paar-Referenzen Pflicht für die
  Sekundäraussage, sonst UNKNOWN (Primärvergleich unberührt).
- Missing-Regeln je Zelle (v3 §8.2): > 5 % fehlende holistische
  Urteile in der Kalibrierung je Zelle oder Rater (> 6/120 je
  Rater) = HOLD; H fehlend > 6/120 im Holdout ⇒ MAE UNKNOWN;
  keine Imputation nirgends. Ein verfehltes Gate ist FAIL und
  wird nicht durch Schwellen-, Stichproben- oder
  Ausschlussänderungen geheilt.
- Claim-Ebenen: Zellen-Claim nur bei bestandener Zelle;
  Bracket-Claim (z. B. „BR5 validiert") nur wenn alle Zellen des
  Brackets (beide Commander × 5P/6P) bestehen; Tischgrößen-Claim
  analog; Pilot-Scope-Claim nur bei allen 12 Zellen. Auch dann
  bleibt Produktion BLOCKED bis zur gesonderten Hans-Freigabe.
- Power ehrlich: Bei wahrem Mehrwert μ = 1,0 ist die MAE-Power
  ≈ 50 % bei jedem n. Plan-Szenario μ = 1,25/σ = 3, n_eff = 90:
  Zellen-Power ≈ 0,79; gemeinsamer Claim über 2/6/12 Kontexte
  ≈ 0,62 / 0,24 / 0,06 (Produkt). Bindende Freeze-Power-Simulation
  je Zelle ist NOT_RUN/UNKNOWN und vor der Ziehung Pflicht.

## 7. Urteils-Zahlen: volle Matrix vs. gestaffelt

### 7.1 Je Zelle (Design A, ohne Adjudikation)

| Posten | Rechnung | Urteile |
|---|---|---:|
| Modell-Einzel (alle Stufen) | 312 × 3 Rater | 936 |
| Modell-Retest | 12 × 3 | 36 |
| Human-Karten | 120 × 2 Experten | 240 |
| Human-Paare | 60 × 2 | 120 |
| **Zelle gesamt** | | **1.332** (davon Human 360) |

Dazu Adjudikator-Konflikte UNKNOWN (Obergrenze 180/Zelle),
G6-Adjudikation, Rahmen-/Ziehungs-/Paketbau, Skriptbau,
synthetische Tests, Berichte je Stufe/Zelle — ohne Mengenangabe.

### 7.2 Volle Matrix und Staffelung (Arithmetik)

Staffelung ändert nur die Ausführungsreihenfolge, nicht die
Gesamtmenge und nicht den Claim (volle 12-Zellen-Tabelle wird
immer berichtet; nicht gelaufene Zellen bleiben NOT_RUN/UNKNOWN).
Gemeinsamer Ziehungsplan und Welle-0-Feasibility aller 12 Zellen
stehen **vor** dem ersten Urteil (§4).

| Umfang (beide Commander) | Zellen | Items/Commander | Urteile gesamt | davon Human | davon Modell (inkl. Retest) |
|---|---:|---:|---:|---:|---:|
| Stufe 1: BR3 × 6P (Referenz) | 2 | 312 | **2.664** | 720 | 1.944 |
| Stufe 2 kumulativ: BR3/BR4/BR5 × 6P | 6 | 936 | **7.992** | 2.160 | 5.832 |
| **Volle Matrix: BR3/BR4/BR5 × 5P/6P** | **12** | **1.872** | **15.984** | **4.320** | **11.664** |
| Vergleich, nicht Scope: BR3/BR4/BR5 × 4P–8P | 30 | 4.680 | 39.960 | 10.800 | 29.160 |

Last je Person/Rolle bei gleichbleibendem Roster über die volle
Matrix: je Modell-Rater 324 Urteile/Zelle × 12 = **3.888**
(312 Einzel + 12 Retest je Zelle); je Human-Experte 180/Zelle ×
12 = **2.160** (1.440 Karten + 720 Paare); Adjudikator UNKNOWN,
Obergrenze 2.160. Ob dasselbe Expertenpaar alle Zellen trägt oder
je Zelle/Bracket rotiert wird, ist ein Roster-Entscheid vor Freeze
(§10) — Rotation ändert die Gesamtzahl nicht, aber
Unabhängigkeits-/Gedächtnis-Annahmen und muss protokolliert sein.

### 7.3 Zeit und Kosten: UNKNOWN

**Zeit und Kosten sind UNKNOWN** — keine Scheinzahl in Stunden
oder Euro. Es liegen keine gemessenen Zeiten je Urteil vor
(Modell-Laufzeit, Human-Urteilszeit, Adjudikationszeit,
Paketbau-/Analysezeit) und kein festgelegtes Roster mit
Preisen/Konditionen. Ableiten lassen sie sich erst aus:
(1) eingefrorenem Roster (Modellversionen/Parameter, Experten-
Konditionen), (2) protokollierten Zeiten aus Methodenstufe/
Preflight-ähnlicher Probe an verbrannten Items, (3) gemessener
Konfliktquote. Einzige harte Zeitbedingungen: Retest-Abstand
≥ 24 h (§5) und Stufenreihenfolge Regel/Methode → Kalibrierung →
Retest + Human-Holdout → einmalige Entblindung. Ein Kalender
wird hier nicht versprochen.

## 8. HOLD und Abbruch

HOLD = pausieren, Ursache klären, Weiterarbeit nur nach
protokollierter Entscheidung. Abbruch = Pilot in dieser Form
beendet, als abgebrochen berichtet. Kein stiller Neustart unter
demselben Vertrag; ein HOLD/FAIL in einer Zelle wird berichtet
und nicht weggepoolt, invalidiert aber einen ehrlich bestandenen
Zellen-Claim einer anderen Zelle nicht (verbietet nur breitere
Claims).

HOLD u. a. bei: Blindheitsbruch oder -verdacht (inkl. Begründung
mit Verweis auf Verbotenes), Holdout vorzeitig berührt oder
Access-Log-Lücke, Hash-Abweichung gegen Freeze-Protokoll
(Rahmen/Seed/Skript/Tabellen), Ziehung nicht reproduzierbar,
Provenienz unvollständig, Modellwechsel/Rater-Ausfall nach
Bewertungsbeginn, Kontext-Mismatch zwischen H/Δ/Rating-Paket
(insbesondere Bracket/Tischgröße), Retest-Abstand < 24 h, fehlende
holistische Urteile > 5 %, Schicht/Δ-Quote nicht besetzbar und
Ersatzliste erschöpft, offene G6-/Adjudikationsfälle.
Abbruch u. a. bei unwiederbringlich kontaminierter Stichprobe,
systematischen Regelfehlern ohne Verfahrensänderung, fehlerhafter
Rahmen-/Kontextzuordnung, Human-Holdout nicht erhebbar (dann
Verfahrensstudie ohne Übernahmeentscheidung, Zelle UNKNOWN).
Blindpilot-/Kalibrierungs-FAIL: Holdout versiegelt lassen für
Neuanlauf vs. diagnostisch entblinden und verbrauchen — Wahl vor
Freeze festlegen (Empfehlung der Vorbereitung: versiegelt lassen).

## 9. Start-Gates (alle vor der ersten Bewertung, je Zelle)

- [ ] **Freeze gemergt:** B0–B4 vollständig geschlossen,
      Scope-Amendment (BR3/BR4/BR5 × 5P/6P, BR2 raus) in neuer
      Hauptversion (v4.0.0) eingearbeitet, Eingaben versioniert +
      Hash, Widersprüche (Design A/B §10, Paare-Partition,
      Median-Differenz-Definition) entschieden, Fresh-Eye-Review
      ohne offene P1.
- [ ] **CI grün** auf dem exakten Freeze-Head (quality + security
      + infrastructure, soweit für den PR-Typ anwendbar);
      Tooling (Sampler/Validator/Harness) auf 12 Kontexte und
      BR2-Ausschluss angepasst und synthetisch getestet
      (Known-Positive je neuer Zelle; synthetisch grün ist kein
      Beleg für echte Daten).
- [ ] **Hans-Go:** ausdrückliche Freigabe für genau diese
      Zelle(n) und dieses Design; ohne Go kein Start, auch bei
      grüner CI. Produktions-Go ist getrennt und bleibt BLOCKED
      bis Gates je Zelle + vollständigem Human-Holdout je Zelle +
      gesonderter Hans-Freigabe.
- [ ] Welle 0 je Zelle: Rahmen gebaut/gezählt/gehasht,
      Δ-Klassen-Aggregate + `effective_n`-Machbarkeit,
      Strategie/Snapshot benannt, 5P-/BR4-/BR5-Rubrikwortlaut
      eingefroren, bindende Power-Simulation mit zelleneigener
      Δ-Verteilung protokolliert (oder Zelle ausdrücklich als
      nicht entscheidungsfähig/UNKNOWN berichtet).
- [ ] Gemeinsamer Ziehungsplan aller 12 Zellen (Disjunktheit,
      Ersatzlisten, Seed-Commitments, Reproduktionsprüfung),
      Holdout-Versiegelung, Custodian ≠ Analyse, Access-Log aktiv.
- [ ] Roster eingefroren (§10-Vorlage ausgefüllt, nur Pseudonyme
      im Protokoll): exakt 3 Modell-Rater, 2 Experten +
      Adjudicator, Versionen/Parameter/Prompt-Hash,
      Paket-Allowlist, Sitzungsstruktur, Konfliktdefinition.
- [ ] Regel-/Methoden-Items und Antwortschlüssel versiegelt;
      Auswerteskripte versioniert + Hash, an synthetischen Daten
      inkl. Grenzfälle geprüft; HOLD-/Abbruch-Kriterien bestätigt;
      Zeit/Kosten weiterhin UNKNOWN oder mit belegten Faktoren
      ersetzt.

Erst wenn alle Start-Gates für eine Zelle erfüllt sind, darf für
diese Zelle gezogen/bewertet werden. Bis dahin je Zelle:
**NOT_RUN / UNKNOWN, Produktion BLOCKED, keine Poolung.**

## 10. Roster-Vorlage (ohne Personendaten)

Im Freeze-Protokoll stehen nur Pseudonyme und Verfahrensfakten —
keine Namen, keine Kontakt-/Personendaten. Zuordnung
Pseudonym → Person/Modellzugang liegt getrennt bei der Verwahrung,
nicht in Analyse-Artefakten.

### 10.1 Modell-Rater (exakt 3)

| Feld | Rater-1 | Rater-2 | Rater-3 |
|---|---|---|---|
| Pseudonym | `rater-___` | `rater-___` | `rater-___` |
| Modellfamilie | ___ | ___ | ___ |
| Exakte Modellversion | ___ | ___ | ___ |
| Generierungsparameter | ___ | ___ | ___ |
| Prompt-/Instruktions-Hash | ___ | ___ | ___ |
| Sitzungsstruktur (1 Item/Sitzung? Retrieval aus?) | ___ | ___ | ___ |
| Beteiligt an Auswahl/Δ-Gewichten? (muss: nein) | ___ | ___ | ___ |
| Zellen, die dieser Rater trägt | ___ | ___ | ___ |
| Ersatzregel vor Start / HOLD bei Ausfall bestätigt | ___ | ___ | ___ |

Familien-Check: ≥ 2 Familien (3 angestrebt); bei 2+1 Verteilung
und Leave-one-family-out-Sensitivität protokollieren: ___

### 10.2 Human-Experten und Adjudicator (2 + 1)

| Feld | Experte-1 | Experte-2 | Adjudicator |
|---|---|---|---|
| Pseudonym | `expert-___` | `expert-___` | `adjudicator-___` |
| Qualifikationskriterium erfüllt (Kriterium benennen, keine Personendaten) | ___ | ___ | ___ |
| Unabhängigkeitserklärung (keine Beteiligung an Auswahl/Δ-Gewichten/Guides der Zellen) | ___ | ___ | ___ |
| Blindheits-/Nichtweitergabe-Verpflichtung unterschrieben (Datum) | ___ | ___ | ___ |
| Zellen, die diese Person trägt (Rotation ja/nein) | ___ | ___ | ___ |
| Verfügbarkeitsfenster (nur Zeitraum, keine Kontaktdaten) | ___ | ___ | ___ |
| Konfliktdefinition (§3) zur Kenntnis genommen | ___ | ___ | ___ |
| Zeit-/Konditionen-Festlegung (oder UNKNOWN) | ___ | ___ | ___ |

### 10.3 Verwahrung und Betrieb

| Rolle | Pseudonym | Trennung bestätigt |
|---|---|---|
| Custodian (Seed/Listen, ≠ Analyse) | `custodian-___` | ___ |
| Paketbau | `packaging-___` | ___ |
| Rater-Betrieb | `operations-___` | ___ |
| Analyse (Holdout erst nach Entblindung) | `analysis-___` | ___ |

## 11. Offene Entscheide (vor Freeze, Hans)

1. **Design A vs. B.** Empfehlung: **A** (24/48/120/120/60 Paare/
   Retest 12 je Zelle, Gates G1–G7 §6) — so steht es im
   Methodenfreeze v3 und im Scope-Amendment; Design B
   (Preflight + 48 Blindpilot + 12 Anker + ≥ 48 Holdout, 1.506
   Entscheidungseinheiten für 2 Kontexte) ist in v3 §10.2 in den
   Umfängen superseded. Formal ist der Konflikt laut Vorbereitung
   ein Blocker vor jeder Ziehung: Mischen ist verboten (z. B.
   120er-Holdout mit 48er-Gates). Gilt am Ende B, ist das ein
   Amendment mit Sampler-Codeänderung + neuer Power-Rechnung, und
   die Zahlen in §7 gelten nicht (B ist nur für 2 Kontexte belegt;
   eine 12-Zellen-Skalierung von B ist UNKNOWN, u. a. weil seine
   Paarstruktur kontextübergreifend definiert ist).
2. **1 vs. 2 Human-Prüfer.** Empfehlung: **2 Experten +
   Adjudicator** (v3 §7.4, §3 oben; volle Matrix 4.320
   Human-Urteile + Konflikte UNKNOWN). Die 1-Prüfer-Variante
   (Vorbereitung: 240 statt 480 Urteile für 2 Commander;
   Arithmetik volle Matrix: 2.160 Human-, 13.824 Gesamt-Urteile)
   halbiert die Human-Last, hat aber keine Konflikt-Erkennung,
   `R_i` hinge an einer Person, Inter-Human-Übereinstimmung wäre
   nicht messbar — und sie widerspricht v3, wäre also eine neue
   Hauptversion mit offen gelegtem Reliabilitätsverlust, keine
   stille Einsparung.
3. **Matrix-Lesart und Staffelung/Budget:** volle Matrix
   BR3/BR4/BR5 × 5P/6P (12 Zellen, 15.984 Urteile) bestätigen
   gegenüber engerer Lesart; Reihenfolge der Staffelung (§7.2
   ist Vorschlag: BR3×6P → +BR4/BR5×6P → +5P) und Budget
   festlegen. Staffelung senkt die Gesamtmenge nicht.
4. **Rahmen-Weg:** Rahmen-Neubau je Bracket (besonders TAM BR5)
   als Default gegenüber Karten-Wiederverwendung mit
   Kontaminationsdesign oder kleinerem Zellen-Umfang mit
   Power-Verlust (§4). Ohne Entscheid ist die volle Matrix mit
   TAM-Rahmen 1.649 < 1.872 Items nicht ziehbar.
5. **Roster-Besetzung:** dieselben 3 Modell-Rater / dasselbe
   Expertenpaar für alle 12 Zellen oder Rotation (§7.2/§10);
   Personen, Modellversionen und Konditionen sind heute UNKNOWN.
6. **Blindpilot-FAIL-Option** für den Holdout (versiegelt lassen
   vs. diagnostisch entblinden/verbrauchen, §8) vor Freeze
   festlegen.

---

*Ende des Logistikplans. Nächster Schritt: Entscheide §11 +
Freeze-Merge + Hans-Go — nicht die erste Bewertung. Bis dahin:
NOT_RUN, Produktion BLOCKED, BR2 außerhalb des Pilot-Scopes.*

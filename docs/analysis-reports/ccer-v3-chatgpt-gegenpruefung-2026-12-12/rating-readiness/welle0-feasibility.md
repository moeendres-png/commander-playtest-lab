# Welle-0-Feasibility — Rahmen BR3/BR4/BR5 × 5P/6P (CPL-CCER-V3-HYBRID)

| | |
|---|---|
| Stand | 2026-12-12 |
| Scope (Hans) | **BR5 wichtig, BR2 nicht wichtig/raus, Fokus BR3/BR4/BR5 × 5P/6P, keine Poolung, UNKNOWN ehrlich** (`phase-b-b5-scope-amendment.md` §1) |
| Status | **Pilot NOT_RUN, Produktion BLOCKED, Kalibrierung NOT_ESTABLISHED, alle Gates NOT_RUN.** Dieses Dokument erhebt kein Urteil, startet keine Ziehung und senkt keine Schwelle. |
| Quellen | `phase-b-b5-scope-amendment.md` (bes. §2, §3, §5.4, §6), `datenabdeckung-tam.md`, `datenabdeckung-chulane.md`, `phase-a-bericht.md`; `data/main/` lokal gezählt: TAM 1.649 Zeilen, Chulane 1.564+1.626+1.588+1.551 = 6.329 Zeilen |
| Zahlenregel | Jede Zahl ist belegt (Quelle genannt) oder als **abgeleitete Arithmetik** gekennzeichnet. Was nicht belegt ist, steht als **UNKNOWN** — nicht als 0, nicht als Schätzung. Zeit/Kosten in Stunden/Euro: **UNKNOWN** (kein Roster, keine gemessenen Urteilszeiten; Amendment §6). |

> **Notation:** BR3/BR4/BR5 = Bracket, 5P/6P = Tischgröße. Zwei
> getrennte Achsen, keine Poolung über Bracket, Tischgröße, Commander,
> Strategie oder Snapshot. BR2 = `OUT_OF_PILOT_SCOPE`/UNKNOWN, BR1,
> 4P, 7P, 8P bleiben UNKNOWN (Amendment §1.2/§1.3).

---

## 1. Kernbefund in einem Absatz

Die volle Matrix (2 Commander × BR3/BR4/BR5 × 5P/6P = **12 Zellen**)
braucht bei unverändertem Zellendesign **1.872 disjunkte Items je
Commander** (6 × 312; Amendment §6). Für TAM sind das **113,5 % der
gesamten vorliegenden Bezugsmenge (1.649)** — mit aktuellem Rahmen und
Disjunktheit **arithmetisch nicht ziehbar**, noch vor jeder
Δ-Quote. Für Chulane sind es 29,6 % von 6.329 — rahmenarithmetisch
möglich, aber die Δ-/Tischgrößen-Evidenz trägt heute **keine einzige
Zelle** kontextexakt: Keine U-Kohorte hat einen Tischgrößen-Bezug
(`pod_size = null` ⇒ nicht `JOINED`, Amendment §2.3), TAM BR5 ist
evidenzleer (EDHREC N = 10, Archidekt N = 3), und die bekannten
Δ≠0-Populationen (TAM 115, Chulane 1.028; Phase-A-Bericht §5) sind
nicht nach Bracket × Tischgröße × Vorzeichen aufgeschlüsselt
(UNKNOWN). **Welle 0 (Rahmen-/Δ-/Power-Prüfung ohne Urteile) ist
daher keine Formalie, sondern die Bedingung dafür, überhaupt zu
wissen, welche Zellen ziehbar sind.**

---

## 2. Zellendesign (unverändert, je Zelle)

Je Commander und Zelle (Amendment §3/§6, v3 §7.5):

| Element | Umfang je Zelle |
|---|---:|
| Items gesamt (Regel 24 + Methode 48 + Kalibrierung 120 + Holdout 120) | **312 verschiedene Items** |
| Urteile gesamt (Modell 936 + Retest 36 + Human Karten 240 + Human Paare 120) | **1.332** |
| davon Human-Urteile | **360** |
| Holdout-Δ-Quoten (Summe 120) | `DELTA_UNKNOWN` 30, `DELTA_ZERO` 42, `DELTA_POS` 24, `DELTA_NEG` 24 |
| Δ≠0-Holdout-Karten je Zelle (abgeleitet: 24+24) | **48** |
| Gates | G1 ICC ≥ 0,80; G2 Median ≤ 10; G3 ≥15-Anteil ≤ 20 %; G4/G5 Retest; G6 Regel-Falschaussagen 0; G7 ≥ 44/48; MAE `M ≥ 1,0` + untere 95-%-Bootstrap-Grenze > 0, Floor `n_c ≥ 72`, Δ≠0 in `P_c` ≥ 36 |
| Human-Holdout | 2 Experten + 1 Adjudicator, blind, vollständig — sonst Zelle UNKNOWN |

Adjudikations-/Konfliktaufwand: **UNKNOWN** (Amendment §6).
Oracle-IDs per Default **global disjunkt** über Stufen, Zellen und
Commander (Amendment §5.2) — Karten-Wiederverwendung wäre ein
Kontaminationsdesign und eine Methodenänderung (v4), keine
Abkürzung.

---

## 3. Rahmen und Evidenz je Commander × BR3/BR4/BR5 × 5P/6P

### 3.1 Was „Rahmen" heute heißt — und was er nicht ist

- **TAM: 1.649 Kandidaten**, BR3-zentrierter Funktionspool
  (B3-Kontext), lokal gezählt (`data/main/tam-provisional-v2.jsonl`,
  1.649 Zeilen; `datenabdeckung-tam.md` Kopf). Identitätsgleichheit
  V2C = V2 ist Annahme mit Stütze, **nicht bewiesen (UNKNOWN)**.
  Der Pool ist **kein BR4-/BR5-Universum**: 45 in EDHREC BR5
  beobachtete Karten liegen außerhalb des Pools
  (`datenabdeckung-tam.md` §1.1).
- **Chulane: 6.329 V2C-Karten**, BR3-Modell
  (`CHULANE-LANDVALUE-B3-6TO8P-V2`), lokal gezählt (s. Kopf).
  Ebenfalls **kein BR4-/BR5-Universum** (Amendment §4.6).
- **Eigene Rahmen je Zelle existieren heute nicht.** Rahmengröße je
  BR4-/BR5-Zelle: **UNKNOWN**, bis Welle 0 sie baut und zählt.
  Die unten genannten „beobachtet ∩ Kandidaten"-Zahlen sind
  Evidenz-Schnitte, **keine Rahmengrößen**.
- **Strategie (id+version) und Snapshot je Zelle: UNKNOWN** — ob
  dieselbe Strategie über Brackets gilt, wird nicht unterstellt
  (Amendment §1.1). Rubrik/Anker sind auf 6P kalibriert; 5P-/
  BR4-/BR5-Wortlaut ist vor Ziehung zu frieren (Amendment §2.3).

### 3.2 TAM — Evidenz je Bracket (gilt für 5P und 6P gleichermaßen: kein Tischbezug)

| Bracket | EDHREC N (2026-11-17) | Archidekt N (2026-12-11) | EDHREC beobachtet ∩ 1.649 | EDHREC UNKNOWN | Schwellenlage (belegt) |
|---|---:|---:|---:|---:|---|
| BR3 | 769 | 61 | 269 (16,3 %) | 1.380 | EDHREC roh > 100; Archidekt 61 > 30, < 100. Archidekt BR3: 914 beobachtet, 1.649 bestimmbar (735 echtes n = 0) |
| BR4 | 209 | 24 | 265 (16,1 %) | 1.384 | EDHREC roh > 100; Archidekt 24 < 30 und < 100. `effective_n ≥ 100` nach Dedup: **UNKNOWN** |
| BR5 | **10** | **3** | 285 (17,3 %), + 45 außerhalb des Pools | 1.364 | **Unter jeder Schwelle** (≥ 30 wie ≥ 100); keine verifizierte BR5-Liste |

Quelle: `datenabdeckung-tam.md` §1.1/§1.2/§2.1; Amendment §2.1.
Roh-N ist nicht `effective_n` (Dedup/Cluster-Kollaps steht aus).
EDHREC-Bracket = Variantenklassifikation, Archidekt = Autordeklaration,
keine Owner-Verifikation. EDHREC-Abwesenheit ist wegen
Kategorie-Kappung (max. 50/Kategorie) und ~5-%-Inclusion-Floor
**UNKNOWN, nie 0**.

Weitere Kanäle TAM (nicht bracket-/tischgenau): Guides 7 Quellen /
301 Zeilen, 106 `recommended`-Karten, E-Obergrenze 45 Karten
(≥ 2 Quellen), BR3-bezogen 7 — strenge E-Scorefähigkeit **UNKNOWN**
(Unabhängigkeit/Begründung nicht kodiert). Playgroup P: **0 Karten**
scorefähig. Beides: `datenabdeckung-tam.md` §1.4/§1.5.

### 3.3 Chulane — Evidenz je Bracket (gilt für 5P und 6P gleichermaßen: kein Tischbezug)

| Bracket | EDHREC N (Modal-Nenner, 2026-11-15, nachgezählt) | Archidekt-Korpus N (README-belegt) | EDHREC-Signalkarten in V2C (von 6.329) | Schwellenlage (belegt) |
|---|---:|---:|---:|---|
| BR3 | 763 | 269 | 229 (3,62 %) | Beide roh > 100 |
| BR4 | 697 | 263 | 247 (3,90 %) | Beide roh > 100 |
| BR5 | 232 | 46 | 221 (3,49 %) | EDHREC roh > 100; Archidekt 46 > 30, < 100 |

Quelle: `datenabdeckung-chulane.md` §1.1/§1.2/§3; Amendment §2.2.
**Kein CONTRIBUTING-Beweis:** `effective_n` nach Dedup, exakter Join
(Oracle-ID statt Namens-Matching; `source_card_id` ist keine
oracle_id, 0/380 Treffer), Strategie- und `pod_size`-Provenienz sind
offen. Kartenabdeckung ist der Engpass: nur **376/6.329 (5,94 %)**
V2C-Karten haben überhaupt ein Bracket-Signal (Union BR2–BR5); für
94,06 % ist EDHREC-Usage UNKNOWN. Ob der Listen-Korpus (10.551
Listen, README-belegt) die Abdeckung hebt: **UNKNOWN** (dateiweise
Zählung steht aus). Playgroup P: kein kartenbezogener Datensatz im
Repo — nicht scorefähig. Nenner-Differenzen Deck-Fit-Angabe
(755/695, 213/199) vs. Audit (763/697, 269/263): **UNKNOWN**,
Provenienz offen (`datenabdeckung-chulane.md` §2).

### 3.4 Die 12 Zellen — belegt vs. UNKNOWN

Für **alle 12 Zellen** gilt belegt: keine U-Kohorte trägt eine
Tischgröße; P ist kartenbezogen nicht scorefähig dokumentiert; Q
verlangt exakt passende Tischgröße. Nach Datenvertrag ist ein Signal
nur bei exakter Übereinstimmung von Commander, Bracket, Strategie
**und** `pod_size` `JOINED`; `pod_size = null` ⇒ Beitrag `null`,
kein Transfer, kein Diskont im Primärmodell (Amendment §2.3).
Sitz-unbekannte Evidenz wird daher **nicht** als 5P- oder 6P-Evidenz
gezählt. Wie der bestehende 6P-Entwurf mit sitz-unbekanntem U umgeht,
ist eine vor Ziehung in v4 zu schließende Protokollfrage.

| Zelle | Rahmen heute | U-Roh-N (EDHREC/Archidekt) | Δ heute | Ziehbar heute? |
|---|---|---|---|---|
| TAM BR3 5P | kein eigener Rahmen; Pool 1.649 (BR3-zentriert) | 769 / 61, Tischbezug fehlt | **UNKNOWN** (5P: keine Evidenz trägt `pod_size = 5`) | Nein — Welle 0 + Protokollfrage sitz-unbekanntes U |
| TAM BR3 6P | wie oben (Referenzzelle bisheriger Scope) | 769 / 61, Tischbezug fehlt | **UNKNOWN** bis Protokollfrage geschlossen | Nein — dito |
| TAM BR4 5P | **UNKNOWN** (kein BR4-Rahmen) | 209 / 24, Tischbezug fehlt | **UNKNOWN** | Nein |
| TAM BR4 6P | **UNKNOWN** | 209 / 24, Tischbezug fehlt | **UNKNOWN** | Nein |
| TAM BR5 5P | **UNKNOWN** (Pool deckt BR5 sichtbar nicht ab, 45 Karten außerhalb) | **10 / 3** — unter jeder Schwelle | **UNKNOWN** (`Δ = null`/`BLIND_ONLY`, nicht Δ = 0) | Nein — Rahmen-Neubau + Δ-Population nötig |
| TAM BR5 6P | **UNKNOWN** | **10 / 3** | **UNKNOWN** | Nein — dito |
| Chulane BR3 5P | kein eigener Rahmen; Bezugsmenge 6.329 (BR3-Modell) | 763 / 269, Tischbezug fehlt | **UNKNOWN** (5P) | Nein — Welle 0 + Protokollfrage |
| Chulane BR3 6P | wie oben | 763 / 269, Tischbezug fehlt | **UNKNOWN** bis Protokollfrage geschlossen | Nein — dito |
| Chulane BR4 5P | **UNKNOWN** (kein BR4-Rahmen) | 697 / 263, Tischbezug fehlt | **UNKNOWN** | Nein |
| Chulane BR4 6P | **UNKNOWN** | 697 / 263, Tischbezug fehlt | **UNKNOWN** | Nein |
| Chulane BR5 5P | **UNKNOWN** | 232 / 46, Tischbezug fehlt | **UNKNOWN** (Roh-N ≠ `effective_n`/Join/`pod_size`) | Nein |
| Chulane BR5 6P | **UNKNOWN** | 232 / 46, Tischbezug fehlt | **UNKNOWN** | Nein |

Ein H-Urteil ist je Zelle getrennt erhebbar (Blindurteil braucht
keine U-Kohorte), begründet aber allein keinen Δ-Mehrwert-Claim;
ohne bestimmbare Δ-Population (Floor `n_c ≥ 72`, Δ≠0 ≥ 36) ist der
MAE-Vergleich der Zelle UNKNOWN (Amendment §4.1).

**Δ-Populationen (belegt, aber nicht zellengenau):** Deck-Fit-Δ ≠ 0
bei TAM **115** / Chulane **1.028** Karten, Δmax 0,84/0,75, **Δ nie
negativ** (Phase-A-Bericht §5, README des PR-#2325-Heads). Aufteilung
nach BR3/BR4/BR5, 5P/6P und Vorzeichen: **UNKNOWN**. Konsequenz,
ehrlich benannt: Unter dieser Δ-Definition (positive-only) ist die
Holdout-Quote `DELTA_NEG` 24 je Zelle **nicht füllbar**; ob die in v4
gefrorene Δ-Definition eine NEG-Population erzeugt (symmetrisches U
mit Nichtauswahl-Nachweis), ist vor Welle 0 zu entscheiden und dann
zu zählen — nicht zu unterstellen. Unerfüllbare Quote = HOLD/UNKNOWN,
keine Auffüllung aus anderer Klasse (Amendment §3).

---

## 4. Ziehbarkeit — das 1.872-Item-Problem

Abgeleitete Arithmetik aus §2 (312 Items/Zelle) und den belegten
Bezugsmengen 1.649 (TAM) / 6.329 (Chulane):

| Umfang je Commander | Zellen | Items/Commander | % TAM-Rahmen (1.649) | % Chulane-Bezugsmenge (6.329) | Δ≠0-Holdout-Karten/Commander (48/Zelle) |
|---|---:|---:|---:|---:|---:|
| 1 Zelle (z. B. BR3 × 6P) | 1 | 312 | 18,9 % | 4,9 % | 48 |
| BR3/BR4/BR5 × 6P | 3 | 936 | 56,8 % | 14,8 % | 144 |
| **Volle Matrix BR3/BR4/BR5 × 5P/6P** | **6** | **1.872** | **113,5 %** | **29,6 %** | **288** |

- **TAM volle Matrix: 1.872 − 1.649 = 223 Items mehr, als der
  gesamte Rahmen enthält** — mit aktuellem Rahmen und Disjunktheit
  unerfüllbar (Amendment §6), **bevor** Δ-Quoten (288 Δ≠0-Karten
  nötig vs. 115 bekannte Δ≠0-Karten insgesamt, zellen-/vorzeichen-
  Aufteilung UNKNOWN), Eignungs-/Ausschlussregeln und Reserven
  überhaupt geprüft sind. Selbst BR3/BR4/BR5 × 6P (936 Items,
  56,8 %) braucht 144 Δ≠0-Holdout-Karten — mehr als die 115
  bekannten. Schon **eine** Zelle braucht 48 Δ≠0-Karten mit
  POS/NEG-Split 24/24; ob die 115 das für eine konkrete Zelle
  hergeben: **UNKNOWN**.
- **Chulane volle Matrix:** 1.872/6.329 = 29,6 % — rahmenarithmetisch
  möglich. Aber: 288 Δ≠0-Karten nötig vs. 1.028 bekannte (nicht
  zellen-/vorzeichen-aufgeschlüsselt, Δ nie negativ, s. §3.4), nur
  376 Karten mit Bracket-Signal, kein Tischbezug. Ob die Quoten je
  Zelle füllbar sind: **UNKNOWN** bis Welle 0.
- **Global disjunkt** über Commander (Amendment §5.2) heißt
  abgeleitet: volle Matrix = **3.744 verschiedene Oracle-IDs**
  (12 × 312). Ob die beiden Bezugsmengen das hergeben (Überschneidung
  TAM ∩ Chulane), ist hier nicht nachgezählt: **UNKNOWN**.
- **Reihenfolge-Falle:** Wer zuerst nur BR3 × 6P zieht, verbrennt
  Karten für die übrigen Zellen. Machbarkeit aller 12 Kontexte wird
  **vor** dem ersten Urteil gemeinsam geprüft, auch bei gestaffelter
  Ausführung (Amendment §5.2).
- **Power (Plan-Szenario, Amendment §6):** Zellen-Power ≈ 0,79 bei
  μ = 1,25/σ = 3, n_eff = 90; bei wahrem μ = 1,0 ≈ 50 % bei jedem n.
  Claim über alle Zellen multipliziert näherungsweise: 2 Kontexte
  ≈ 0,62, 6 Kontexte ≈ 0,24, **alle 12 Kontexte ≈ 0,06**. Das ist
  der Preis breiter Claims, kein Grund zur Schwellen-Senkung.
  Power-Simulation mit zelleneigener Δ-Verteilung: **NOT_RUN**.

---

## 5. Optionen mit Zahlen und Kostenfolgen

Kosten werden nur als Urteils-/Human-Mengen angegeben (abgeleitete
Arithmetik: 1.332 Urteile, davon 360 Human, je Zelle).
Stunden/Euro/Adjudikation: **UNKNOWN**.

### Option A — Volle Matrix als Ziel, Welle 0 zuerst, Ausführung gestaffelt

12 Zellen (BR3/BR4/BR5 × 5P/6P, beide Commander) bleiben Zielscope.
Vor dem ersten Urteil: Welle 0 für alle 12 (Rahmen bauen/zählen,
Δ-Klassen-Aggregate, `effective_n`-Machbarkeit, Strategie/Snapshot,
Rubrikwortlaut, Power-Simulation), gemeinsamer Ziehungsplan mit
Reservierung, TAM-BR4-/BR5-Rahmen-Neubau. Ausführung danach in
Wellen nur für Zellen, die Welle 0 als ziehbar ausweist; berichtet
wird immer die volle 12-Kontexte-Tabelle, Claims nur auf Zellenebene,
bis alle Zellen eines Brackets/einer Tischgröße bestanden haben
(Amendment §3).

- Gesamtumfang bei vollständiger Ausführung: **3.744 Items,
  15.984 Urteile, davon 4.320 Human** (sechsfache Urteils- und
  Human-Menge gegenüber bisherigem Scope BR3 × 6P: 2.664/720).
- TAM braucht dafür einen Rahmen von **mindestens 1.872 geeigneten
  disjunkten Items** (≥ 223 mehr als heute, real mehr wegen Quoten/
  Ausschlüssen — exakte Zielgröße **UNKNOWN** bis Welle 0) plus
  Δ-Populationen je Zelle, die heute nicht belegt sind (BR5:
  evidenzleer). Ob Rahmen-Neubau das schließt: **UNKNOWN**.
- Power für den 12-Kontexte-Claim ≈ 0,06 (Plan-Szenario); Zellen-
  Claims bleiben davon unberührt, müssen aber mit voller Tabelle
  berichtet werden (Multiplizitäts-Ehrlichkeit).
- Risiko: längster Weg; TAM BR5/5P können trotz Neubau UNKNOWN
  bleiben — dann bleibt der breite Claim verboten, ehrliche
  Zellen-Claims anderer Zellen bleiben möglich.

### Option B — Staffelung mit engerem Start, Rest bleibt erklärtes Ziel

Welle 0 für alle 12 wie in A (gemeinsamer Ziehungsplan, keine
Karten-Verbrennung), aber Ausführung zunächst nur für eine
Startwelle; Folgewellen erst nach Gate-Ergebnis der Startwelle und
erneutem Hans-Go. Zwei sinnvolle Startwellen (Zahlen abgeleitet):

| Startwelle | Zellen | Items gesamt | Urteile | davon Human | Δ≠0 nötig/Commander |
|---|---:|---:|---:|---:|---:|
| B1: BR3 × 6P (Referenz, beide Commander) | 2 | 624 | 2.664 | 720 | 48 |
| B2: BR3 × 6P + BR5 × 6P (Referenz + BR5-Priorität, beide Commander) | 4 | 1.248 | 5.328 | 1.440 | 96 |

- B2 trägt Hans' BR5-Priorität in die erste Welle, ohne 5P zu
  behaupten; TAM BR5 bleibt dabei voraussichtlich UNKNOWN/HOLD
  (Evidenzlage §3.2), Chulane BR5 ist der prüfbare BR5-Fall.
- Staffelung senkt **nicht** den Gesamtumfang, wenn das Ziel die
  volle Matrix bleibt (weiter 15.984/4.320); sie senkt nur den
  Anfangsaufwand und schafft einen Abbruch-/Umsteuerpunkt nach
  echten Gate-Ergebnissen. Claim bis dahin: nur bestandene Zellen,
  volle Tabelle, alles andere UNKNOWN/NOT_RUN.
- Power Startwellen-Claim (alle Zellen der Welle): B1 ≈ 0,62,
  B2 abgeleitet ≈ 0,79⁴ ≈ 0,39 (Plan-Szenario, Näherung wie
  Amendment §6).

### Option C — Kleinerer Umfang (Scope-Verengung, engerer Claim)

| Umfang | Zellen gesamt | Items/Commander | Urteile gesamt | davon Human | Was UNKNOWN bleibt |
|---|---:|---:|---:|---:|---|
| C1: BR3/BR4/BR5 × 6P | 6 | 936 (TAM 56,8 %, Chulane 14,8 %) | 7.992 | 2.160 | **5P komplett** — widerspricht Hans' 5P-Scope, nur per neuem Amendment |
| C2: BR3 × 6P + BR5 × 5P | 4 | 624 (TAM 37,8 %, Chulane 9,9 %) | 5.328 | 1.440 | BR4 komplett; BR3/BR4 bei 5P, BR4/BR5 bei 6P; kein Bracket-/Tischgrößen-Claim möglich |
| C3: nur BR5 × 5P zusätzlich zu BR3 × 6P ist C2; nur 1 Zelle/Commander | 2 | 312 (TAM 18,9 %, Chulane 4,9 %) | 2.664 | 720 | Alles außer der einen Zelle |

- Auch C1 braucht je Commander 144 Δ≠0-Holdout-Karten — für TAM
  mehr als die 115 bekannten; Verengung heilt die Δ-Lage nicht,
  sie verkleinert nur das Rahmenproblem (936 < 1.649 arithmetisch,
  Eignung/Quoten weiter UNKNOWN).
- Jede Verengung ist eine Scope-Entscheidung mit engerem Claim
  (Amendment §6), keine Poolung und keine Gate-Senkung. BR2 bleibt
  in allen Optionen raus (spart gegenüber BR2–BR5 ein Viertel der
  Zellen, ändert die Größenordnung nicht).

### Option D — Karten-Wiederverwendung oder kleineres Zellendesign

Wiederverwendung derselben Oracle-IDs über Zellen (mit
Kontaminationsdesign) oder reduzierte Stufen-/Holdout-Umfänge
würden das 1.872-Problem rechnerisch entschärfen, sind aber
**Methodenänderungen für v4** mit offenzulegendem Power-Verlust
(Amendment §5.4b). Power-/Kontaminationsfolgen: **UNKNOWN**, bis
simuliert/gemessen. Keine stille Abkürzung; nicht empfohlen als
erster Schritt, solange Rahmen-Neubau (A/B) nicht geprüft ist.

---

## 6. Empfehlung

**Empfehlung: Option B auf Basis von A** — volle Matrix
BR3/BR4/BR5 × 5P/6P bleibt erklärtes Ziel (Hans-Scope, BR5 wichtig,
BR2 raus), aber **kein Urteil vor Welle 0 für alle 12 Zellen** und
kein gemeinsamer Ziehungsplan ohne Reservierung. Ausführung
gestaffelt, Startwelle **B2 (BR3 × 6P + BR5 × 6P, beide Commander;
1.248 Items, 5.328 Urteile, 1.440 Human)** — sie prüft die Referenz
und Hans' BR5-Priorität zuerst, macht TAM BR5 ehrlich als
UNKNOWN/HOLD sichtbar statt es zu überspringen, und behauptet kein
5P, bevor die `pod_size`-Protokollfrage und 5P-Rubrik in v4
geschlossen sind. 5P-Zellen folgen als eigene Welle, sobald Welle 0
sie als ziehbar ausweist; nicht ziehbare Zellen bleiben UNKNOWN in
der vollen 12er-Tabelle und blockieren ehrliche Zellen-Claims nicht.
Option C nur, wenn Hans den Claim bewusst verengen will; Option D
nur als ausdrückliche v4-Methodenänderung mit simuliertem
Power-Verlust.

Begründung in Zahlen: Volle Matrix sofort (A ohne Staffelung)
verlangt 15.984 Urteile/4.320 Human bei TAM-Rahmen 113,5 %
(unziehbar) und 12er-Claim-Power ≈ 0,06. B2 verlangt ein Drittel
davon (5.328/1.440) für die zwei entscheidenden Fragen — trägt die
Referenzzelle, und ist BR5 überhaupt Δ-fähig —, ohne Karten für
BR4/5P zu verbrennen.

---

## 7. Hans-Entscheide (exakt formuliert, Optionen + Empfehlung)

> Jeder Entscheid ist vor Welle 0 zu treffen (Amendment §5.4).
> Bis dahin: **NOT_RUN**. Keine Option senkt Gates, poolt Zellen
> oder nimmt BR2 wieder auf.

**Entscheid 1 — Matrix-Lesart (Amendment §5.4a).**
A: Volle Matrix BR3/BR4/BR5 × 5P/6P (12 Zellen) als Zielscope.
B: Nur Zelle BR5 × 5P zusätzlich zu BR3 × 6P (4 Zellen, Option C2).
C: BR3/BR4/BR5 × 6P (6 Zellen, 5P raus, Option C1).
**Empfehlung: A als Ziel, Ausführung gestaffelt (Entscheid 3)** —
B/C verengen den Claim und lassen BR4 bzw. 5P dauerhaft UNKNOWN,
obwohl Hans BR5 und 5P ausdrücklich in Scope genommen hat.

**Entscheid 2 — Rahmen-Weg (Amendment §5.4b).**
A: Rahmen-Neubau je Bracket (besonders TAM BR5; Ziel ≥ 1.872
geeignete disjunkte TAM-Items, exakte Größe nach Welle 0) bei
globaler Disjunktheit.
B: Karten-Wiederverwendung mit Kontaminationsdesign (v4-
Methodenänderung, Folgen UNKNOWN bis simuliert).
C: Kleinerer Zellen-Umfang mit offengelegtem Power-Verlust
(v4-Methodenänderung, Power UNKNOWN bis simuliert).
**Empfehlung: A** — B/C tauschen ein lösbares Rahmenproblem gegen
unquantifizierte Kontamination/Power-Verlust; erst wenn Welle 0
zeigt, dass A die Δ-Quoten nicht schließt, B/C erneut vorlegen.

**Entscheid 3 — Reihenfolge/Budget der Staffelung (Amendment §5.4c).**
A: Startwelle B2 (BR3 × 6P + BR5 × 6P, beide Commander; 5.328
Urteile, 1.440 Human), Folgewellen nach Gate-Ergebnis + Hans-Go.
B: Startwelle B1 (nur BR3 × 6P; 2.664 Urteile, 720 Human).
C: Alle ziehbaren Zellen in einem Durchgang (bis 15.984 Urteile,
4.320 Human).
**Empfehlung: A** — B verschiebt Hans' BR5-Frage, C bindet den
vollen Aufwand vor dem ersten Gate-Ergebnis. Budget in Stunden/Euro
bleibt UNKNOWN, bis Roster und gemessene Urteilszeiten vorliegen;
entschieden wird hier nur die Urteilsmenge je Welle.

**Entscheid 4 — Sitz-unbekanntes U (Protokollfrage, Amendment §2.3).**
A: Strikt: `pod_size = null` ⇒ nicht `JOINED`, Beitrag `null` —
Δ je Zelle nur aus kontextexakter Evidenz (heute: keine Zelle
Δ-fähig belegt; Welle 0 muss kontextexakte Evidenz beschaffen oder
Zellen bleiben `BLIND_ONLY`/UNKNOWN).
B: Deklarierte Ausnahme für sitz-unbekanntes U in v4 (Methoden-
änderung; Transferannahme ungemessen, nur als `-TRANSFER-SENS`-
Sensitivität oder mit offengelegter Primärmodell-Änderung).
**Empfehlung: A fürs Primärmodell** — B würde 5P-/6P-Claims auf
Evidenz stützen, die keine Tischgröße trägt; Sensitivität darf B
zeigen, heilt aber kein Gate.

**Entscheid 5 — Δ-Definition und `DELTA_NEG`-Quote (§3.4).**
A: Symmetrisches Δ (negativ nur mit Nichtauswahl-Nachweis) —
NEG-Population in Welle 0 zählen; Quote 24/Zelle bleibt.
B: Positive-only Δ (wie Deck-Fit-Δ, nie negativ) — dann ist
`DELTA_NEG` 24/Zelle konstruktiv unerfüllbar und das Holdout-Design
muss in v4 offen geändert werden (Methodenänderung, keine stille
Quotenlockerung).
**Empfehlung: A** — sie erhält das eingefrorene Design; ob die
NEG-Population je Zelle reicht, ist UNKNOWN und genau eine
Welle-0-Zählung. B nur als bewusste Designänderung mit neuem
Power-Nachweis.

**Entscheid 6 — Strategie/Snapshot/Rubrik je Zelle (Amendment §1.1/§2.3).**
A: Je Zelle Strategie id+version, Snapshot und 5P-/BR4-/BR5-
Rubrikwortlaut in v4 frieren, bevor Welle 0 Δ-Klassen zählt.
B: Eine Strategie für alle Brackets unterstellen.
**Empfehlung: A** — B ist genau die Unterstellung, die das
Amendment verbietet (UNKNOWN, bis je Zelle benannt).

---

## 8. Welle-0-Arbeitspaket (nach Hans-Entscheiden, vor jedem Urteil)

1. Rahmen je Zelle bauen/zählen (Herkunft, Datum, Eignung);
   TAM BR4/BR5 neu, Chulane BR4/BR5 aus Bezugsmenge/Korpus
   abgrenzen — Ergebnis je Zelle: Rahmengröße belegt oder UNKNOWN.
2. Δ-Klassen-Aggregate je Zelle zählen (bestimmbar / Δ≠0 / POS /
   NEG / ZERO / UNKNOWN) gegen die Quoten 30/42/24/24 und den
   MAE-Floor (`n_c ≥ 72`, Δ≠0 ≥ 36) — ohne Poolung.
3. `effective_n`-Machbarkeit je U-Kohorte (Dedup/Cluster) gegen
   `effective_n ≥ 100`; exakter Oracle-ID-Join statt Namens-Matching.
4. Strategie/Snapshot/Rubrikwortlaut je Zelle frieren (Entscheid 6);
   sitz-unbekanntes U protokollarisch schließen (Entscheid 4).
5. Power-Simulation je Zelle mit zelleneigener Δ-Verteilung
   (bisher NOT_RUN).
6. Gemeinsamer Ziehungsplan mit Reservierung aller ziehbaren
   Zellen; Ergebnis je Zelle: **ziehbar / HOLD / UNKNOWN mit Grund**
   in der vollen 12-Kontexte-Tabelle.

Erst danach: v4.0.0-Vollversion, Tooling auf 12 Kontexte +
BR2-Ausschluss, Fresh-Eye-Review, grüne Pflicht-Gates am exakten
Head (Amendment §7). Produktion bleibt auch dann BLOCKED bis zur
gesonderten Hans-Freigabe.

**Kurzfassung:** BR5/5P sind Scope, BR2 ist raus, keine Poolung.
Volle Matrix = 1.872 Items/Commander = 113,5 % des TAM-Rahmens
(unziehbar heute), 15.984 Urteile/4.320 Human gesamt, 12er-Claim-
Power ≈ 0,06. TAM BR5 evidenzleer (10/3), alle 5P-Δ UNKNOWN, keine
Zelle heute kontextexakt Δ-fähig belegt. Empfehlung: Welle 0 für
alle 12, dann Startwelle BR3 × 6P + BR5 × 6P, Claims nur je Zelle
mit voller Tabelle. Pilot NOT_RUN, Produktion BLOCKED.

# CCER Phase B — Scope-Amendment Bracket 5 / 5P, Bracket 2 depriorisiert

| | |
|---|---|
| Vertrag | `CPL-CCER-V3-HYBRID`, Methodenfreeze v3 (3.0.0) |
| Anlass | **Scope-Entscheid Hans 2026-12-12 21:27/21:28** (über Parent-Lane übermittelt): Bracket 5 / 5P-Kontext ausdrücklich mit abdecken, nicht nur 6P/Bracket 3; Bracket 2 beim Karten-Rating nicht wichtig, depriorisieren/aus Pilot-Scope nehmen; Fokus Brackets 3/4/5 |
| Status | **Verbindliche Scope-Änderung, nicht aktiviert. Pilot NOT_RUN, Produktion BLOCKED, Kalibrierung NOT_ESTABLISHED, alle Gates NOT_RUN** |
| Geltung | Ersetzt die Scope-Festlegungen in `phase-b-b1-methodenfreeze-v3.md` §3/§7/§8 und `phase-b-pilot-final.md` §1.2/§2.1, soweit sie Pilot nur auf Bracket 3 × 6P begrenzen. Alle Formeln, Schwellen, Missing-Regeln und Verbote bleiben unverändert. Aktivierung nur eingearbeitet in eine neue Hauptversion (v4.0.0, v3 §2: Kontext-/Parameteränderung = neue Hauptversion) nach Fresh-Eye-Review + Hans-Go. Dieses Amendment allein startet keinen Piloten, erhebt kein Urteil und hebt BLOCKED nicht auf |
| Quellen | `phase-b-b1-methodenfreeze-v3.md`, `phase-b-pilot-final.md`, `datenabdeckung-tam.md`, `datenabdeckung-chulane.md`, `phase-b-datenvertrag-final.md` (Stand je 2026-12-12) |

> **Notation (bindend in diesem Amendment):** `BR2`–`BR5` = Bracket 2–5.
> `4P`–`8P` = Tischgröße (Spielerzahl). Die Arbeitspakete „Freeze
> B2/B3/B4" sind **keine** Brackets und von diesem Entscheid
> unberührt. Bracket und Tischgröße sind zwei getrennte Achsen:
> „BR5" ist nicht „5P", und eine Zelle ist erst durch beide Angaben
> (plus Commander, Strategie, Snapshot) definiert.
>
> **Grundsatz unverändert:** UNKNOWN ist nicht PASS, NOT_RUN ist
> nicht PASS, fehlend ist `null`, niemals `0`. **Keine Poolung über
> Brackets, Tischgrößen, Commander, Strategien oder Snapshots. Keine
> Scorekorrekturen, keine Gate-Senkung.** Produktion bleibt BLOCKED
> bis zu bestandenen Gates je Zelle, vollständigem Human-Holdout je
> Zelle und gesonderter ausdrücklicher Hans-Freigabe (v3 §1.2).

---

## 1. Verbindlicher Pilot-Scope (neu)

### 1.1 In Scope: BR3/BR4/BR5 × 5P/6P

Der Pilot-Scope umfasst ab diesem Amendment die Brackets **BR3, BR4
und BR5** und die Tischgrößen **5P und 6P** — also je Commander
(TAM, Chulane) sechs Zellen, insgesamt **12 Kontexte**:

| Zelle je Commander | BR3 | BR4 | BR5 |
|---|---|---|---|
| **5P** | neu in Scope | neu in Scope | neu in Scope |
| **6P** | Referenz (bisheriger Scope) | neu in Scope | neu in Scope |

- **BR5 ist wichtig und ausdrücklich Pilot-Scope** — nicht nur
  BR3, nicht nur 6P. Ebenso ist **5P ausdrücklich Pilot-Scope**,
  nicht nur 6P. Beide Achsen werden unabhängig abgedeckt (BR5 auch
  bei 6P, 5P auch bei BR3/BR4), weil Bracket und Tischgröße
  getrennte Kontexte sind und kein Ergebnis der einen Achse eine
  Aussage über die andere lizenziert.
- „In Scope" heißt: Zielkontext des Piloten mit eigener Ziehung,
  eigenen Gates und eigenem Claim (§3) — **nicht** „validiert".
  Jede Zelle startet als NOT_RUN/UNKNOWN und wird nur durch ihr
  eigenes bestandenes Design claimbar (§4, §5).
- Kontext-ID je Zelle: `<commander>|BR<3|4|5>|<5|6>P|<strategy>@<version>`
  (Strategie id+version und Snapshot je Zelle eingefroren; ob
  dieselbe Strategie über Brackets hinweg gilt, ist UNKNOWN, bis
  sie je Zelle benannt ist — sie wird nicht unterstellt).

### 1.2 Aus Scope: BR2 (und BR1)

- **BR2 ist beim Karten-Rating nicht wichtig und wird aus dem
  Pilot-Scope genommen/depriorisiert.** Es gibt keine BR2-Zellen,
  keine BR2-Ziehung, kein BR2-Rating-Budget, keine BR2-Gates und
  keinen BR2-Claim in diesem Piloten.
- BR2-Status ist `OUT_OF_PILOT_SCOPE` / UNKNOWN (nicht validiert),
  nicht `0`, nicht FAIL und nicht PASS. Vorliegende BR2-Evidenz
  (z. B. TAM EDHREC N = 267, Chulane EDHREC N = 556,
  `datenabdeckung-*.md`) bleibt archiviert und deskriptiv lesbar;
  sie wird **nicht** für Δ, Gates, Power oder Stichproben der
  BR3/BR4/BR5-Zellen verwendet und nie in sie hineingepoolt.
- BR1 war nie Pilot-Scope und bleibt es nicht.
- Wiedereintritt von BR2 nur per neuem Amendment + neuer
  Hauptversion mit eigenem Design; kein stilles Wiederanlaufen.

### 1.3 Weiterhin UNKNOWN: 4P, 7P, 8P

4P, 7P und 8P werden durch diesen Entscheid **nicht** in den
Pilot-Scope aufgenommen. Ihr Status bleibt UNKNOWN, Umfang 0 im
Piloten (v3 §3.2 für diese Sitze unverändert). Kein Ergebnis aus
5P/6P lizenziert eine Aussage über 4P/7P/8P. Aufnahme nur per
weiterem Amendment mit eigener Arithmetik (§6 zeigt, warum das
keine Kleinigkeit ist).

### 1.4 Was sich nicht ändert

H-/Δ-/G-Formeln und Gewichte, Kanal-Schwellen (u. a. U nur mit
`effective_n ≥ 100`, P ≥ 300 Spiele je Arm, Q ≥ 2 unabhängige
quellenexakte Quellen; v3 §5/§6), `CENSORED_ZERO`-Semantik,
Blindheit, Holdout-Versiegelung, Missing-Regeln, MAE-Kriterium
und alle Gate-Schwellen (§3). Dieses Amendment ändert **nur**,
welche Kontexte der Pilot abdecken soll — es senkt keine
Anforderung an irgendeine Zelle, auch nicht für BR5 oder 5P.

---

## 2. Evidenzlage je Bracket (belegt, nicht geschönt)

Roh-N ist **nicht** `effective_n` (Dedup/Cluster-Kollaps steht
aus) und kein Scorefähigkeits-Beweis. EDHREC-Bracket =
Variantenklassifikation, Archidekt-Bracket = Autordeklaration;
keine Owner-Verifikation (`datenabdeckung-tam.md` §2.3).

### 2.1 TAM (Kandidatenmenge 1.649, BR3-zentrierter Pool)

| Kohorte | BR2 (raus) | BR3 | BR4 | BR5 |
|---|---:|---:|---:|---:|
| EDHREC N (Decks, Snapshot 2026-11-17) | 267 | 769 | 209 | **10** |
| Archidekt N (Listen, Capture 2026-12-11) | 18 | 61 | 24 | **3** |
| EDHREC beobachtet ∩ Kandidaten | 262 (15,9 %) | 269 (16,3 %) | 265 (16,1 %) | 285 (17,3 %) |
| EDHREC UNKNOWN (von 1.649) | 1.387 | 1.380 | 1.384 | 1.364 |

- **TAM BR5 ist evidenzleer im scorefähigen Sinn:** EDHREC
  N = 10 und Archidekt N = 3 liegen unter jeder Schwelle
  (CCER ≥ 30 wie U-`effective_n ≥ 100`); keine verifizierte
  BR5-Liste (`datenabdeckung-tam.md` §2.1/§2.3). 45 in EDHREC
  BR5 beobachtete Karten liegen **außerhalb** des Kandidatenpools:
  der Pool ist BR3-zentriert und deckt das BR5-Universum sichtbar
  nicht ab (§1.1). Ein BR5-Rahmen muss neu gebaut werden; der
  BR3-Pool ist kein BR5-Universum.
- TAM BR4: EDHREC N = 209 liegt roh über 100, Archidekt N = 24
  unter 30 und 100. Ob EDHREC BR4 nach Dedup `effective_n ≥ 100`
  hält und die übrigen U-Bedingungen erfüllt, ist UNKNOWN.
- Abwesenheit in EDHREC-Signalen ist wegen Kategorie-Kappung
  (max. 50/Kategorie) und ~5-%-Inclusion-Floor UNKNOWN, nie 0
  und nie Negativbefund.

### 2.2 Chulane (Bezugsmenge 6.329 V2C-Karten, BR3-Modell)

| Kohorte | BR2 (raus) | BR3 | BR4 | BR5 |
|---|---:|---:|---:|---:|
| EDHREC N (Modal-Nenner, Snapshot 2026-11-15, nachgezählt) | 556 | 763 | 697 | 232 |
| Archidekt-Korpus N (README-belegt) | 117 | 269 | 263 | 46 |
| EDHREC-Signalkarten in V2C | 205 | 229 | 247 | 221 |

- Anders als TAM liegt Chulane BR5 roh über beiden Schwellen
  (EDHREC 232; Archidekt 46 nur über 30, unter 100;
  `datenabdeckung-chulane.md` §3). Das ist **kein**
  CONTRIBUTING-Beweis: `effective_n`, exakter Join (Oracle-ID
  statt Namens-Matching), Strategie- und Tischgrößen-Provenienz
  sind offen.
- Kartenabdeckung bleibt der Engpass: nur 376/6.329 V2C-Karten
  (5,94 %) haben überhaupt ein Bracket-Signal; für 94,06 % ist
  EDHREC-Usage UNKNOWN, nicht 0.

### 2.3 Tischgröße: keine Evidenz trägt 5P (oder 6P)

- **Keine U-Kohorte hat einen Tischgrößen-Bezug** — weder TAM
  (`datenabdeckung-tam.md` §2.3) noch Chulane
  (`datenabdeckung-chulane.md` §4: kein Kanal trägt eine
  Tischgröße). P ist für beide Commander kartenbezogen nicht
  scorefähig dokumentiert; Q verlangt exakt passende Tischgröße
  (v3 §5.4).
- Nach Datenvertrag ist ein Signal nur bei exakter Übereinstimmung
  von Commander, Bracket, Strategie **und** `pod_size` `JOINED`;
  `pod_size = null` oder Abweichung ⇒ nicht `JOINED`, Beitrag
  `null`, kein Transfer, kein Diskont im Primärmodell
  (`phase-b-datenvertrag-final.md` §3). Sitz-unbekannte Evidenz
  wird daher **nicht** still als 5P- oder 6P-Evidenz gezählt —
  für die neuen 5P-Zellen genauso wenig wie für 6P. Wie der
  bestehende 6P-Entwurf mit sitz-unbekanntem U umgeht, ist eine
  vor der Ziehung in v4 zu schließende Protokollfrage; dieses
  Amendment weicht sie nicht auf und vervielfacht sie ehrlich auf
  alle 12 Kontexte.
- Rubrik/Anker sind auf 6P kalibriert (`phase-b-pilot-final.md`
  §1.2). 5P- (und BR4-/BR5-) Kontextwortlaut ist eine
  Methodenänderung für v4 und vor der Ziehung zu frieren; die
  Gate-Schwellen bleiben dabei unverändert (§3).

---

## 3. Getrennte Gates je Bracket × Tischgröße (bindend)

Jede der 12 Zellen (Commander × BR3/BR4/BR5 × 5P/6P) ist ein
eigener Kontext mit eigenem Design nach v3 §7/§8. Es gibt kein
gemeinsames Gate über Zellen hinweg.

| Element | Regel je Zelle (unveränderte Schwellen) |
|---|---|
| Stufen | Regel 24, Methode 48, Kalibrierung 120, Holdout 120 (versiegelt), Paare 60 (Partition des Holdouts), Retest exakt 12 — je Commander und Zelle |
| Holdout-Δ-Quoten | `DELTA_UNKNOWN` 30, `DELTA_ZERO` 42, `DELTA_POS` 24, `DELTA_NEG` 24 (Summe 120) je Zelle; unerfüllbare Quote = HOLD/UNKNOWN, keine Auffüllung aus anderer Klasse, keine Quotenlockerung |
| G1 | ICC(2,1) holistisch, Kalibrierung, **≥ 0,80** |
| G2 | Median paarweiser absoluter Differenzen **≤ 10** |
| G3 | Anteil Differenzen ≥ 15 **≤ 20 %** |
| G4/G5 | Retest-Median **≤ 5**; Retests ≤ 10 **≥ 10/12** je Rater |
| G6 | Materielle Regel-Falschaussagen **0** (alle Stufen; offen = UNKNOWN, blockiert PASS) |
| G7 | Rater-Triaden-Vollständigkeit Methode **≥ 44/48** |
| MAE-Primärvergleich | Je Zelle genau einmal auf versiegeltem Holdout: `M ≥ 1,0` **und** untere 95-%-Bootstrap-Grenze `> 0`; Entscheidungsfähigkeits-Floor `n_c ≥ 72` und Δ≠0 in `P_c` ≥ 36, sonst UNKNOWN (weder PASS noch FAIL) |
| Human-Holdout | 2 Experten + 1 Adjudicator je Zelle, blind, vollständig; fehlend ⇒ Zelle UNKNOWN, keine Imputation, kein Modell-Ersatz |
| Missing/Blindheit | v3 §8.2/§8.5 je Zelle; Blindheitsbruch/HOLD betrifft die Zelle und wird berichtet, nicht weggepoolt |
| Bootstrap | Resampling-Einheit Item innerhalb der Zelle; Seed aus `contract_hash ‖ context_id ‖ analysis_id ‖ B` — jede Zelle eigener Strom, kein Seed-Shopping |

**Claim-Ebenen (kein Cherry-Picking):**

1. **Zellen-Claim** (z. B. „TAM BR5 5P"): nur wenn genau diese
   Zelle G1–G7 + MAE + Human-Holdout vollständig bestanden hat.
2. **Bracket-Claim** (z. B. „BR5 validiert"): nur wenn alle
   In-Scope-Zellen dieses Brackets (beide Commander × 5P/6P)
   bestanden haben. Ein BR5-PASS bei Chulane/6P validiert weder
   TAM BR5 noch irgendeine 5P-Zelle.
3. **Tischgrößen-Claim** (z. B. „5P validiert"): nur wenn alle
   BR3/BR4/BR5-Zellen bei 5P (beide Commander) bestanden haben.
4. **Pilot-Scope-Claim**: nur wenn alle 12 Kontexte bestanden
   haben. Auch dann bleibt Produktion BLOCKED bis zur gesonderten
   Hans-Freigabe.
5. Alle 12 Kontexte werden in **einer** Statustabelle berichtet
   (PASS / FAIL / UNKNOWN / NOT_RUN je Gate mit Zähler/Nenner).
   Gepoolte Werte sind nur deskriptiv, als solche etikettiert, und
   heilen kein FAIL/UNKNOWN. Ein FAIL/UNKNOWN in einer Zelle
   invalidiert einen ehrlich bestandenen Zellen-Claim einer
   anderen Zelle nicht — er verbietet nur jeden breiteren Claim.

---

## 4. UNKNOWN-Regeln für BR5 und 5P (ehrlich, ohne Heilung)

1. **TAM BR5 Δ ist heute UNKNOWN.** Mit EDHREC N = 10 /
   Archidekt N = 3 gibt es keine U-Kohorte über irgendeiner
   Schwelle; P/Q sind nicht kontextexakt dokumentiert. Ergebnis
   ist `Δ = null` / `BLIND_ONLY` mit Grundcode, nicht Δ = 0 und
   nicht G = H. Ein H-Urteil im BR5-Kontext ist davon getrennt
   erhebbar, begründet aber allein keinen Δ-Mehrwert-Claim; ohne
   bestimmbare Δ-Population (Floor §3) ist der MAE-Vergleich der
   Zelle UNKNOWN.
2. **Chulane BR5 ist nicht automatisch scorefähig.** Roh-N 232
   ersetzt weder `effective_n ≥ 100` nach Dedup noch exakten
   Join, Strategie- und `pod_size`-Provenienz. Bis dahin:
   UNKNOWN, kein CONTRIBUTING aus Roh-N allein.
3. **5P Δ ist heute UNKNOWN.** Keine vorliegende Evidenz trägt
   `pod_size = 5`. 6P- oder sitz-unbekannte Evidenz wird nicht
   auf 5P übertragen, auch nicht diskontiert (Diskont nur in
   deklarierter `-TRANSFER-SENS`-Sensitivität, nie Primärmodell,
   heilt kein Gate).
4. **Fehlend ≠ 0, überall.** EDHREC-Abwesenheit (Kappung/Floor),
   fehlende Guide-Zeile, fehlende Partie-Evidenz und Karten
   außerhalb des BR3-Pools sind UNKNOWN. `CENSORED_ZERO` erzeugt
   allein kein Δ/G (v3 §5.5).
5. **Keine Heilung durch Nachbarzellen.** BR4-Evidenz füllt kein
   BR5-Δ, 6P-Urteile füllen kein 5P-Gate, Chulane-Ergebnisse
   füllen keine TAM-Zelle, BR2-Evidenz füllt gar nichts (§1.2).
6. **Rahmen-Ehrlichkeit:** TAM 1.649 und Chulane 6.329 sind
   BR3-Bezugsmengen, keine BR4-/BR5-Universen. Vor jeder Ziehung
   braucht jede Zelle einen eigenen, datierten Rahmen mit
   Herkunft; Karten außerhalb des alten Pools (TAM BR5: 45
   beobachtete) sind weder bewertet noch abgedeckt, bis der
   BR5-Rahmen sie enthält.

---

## 5. Ablauf: Feasibility vor Ziehung, keine stille Reihenfolge-Falle

1. **Welle 0 (keine Urteile):** Je Zelle Rahmen bauen/zählen,
   Δ-Klassen-Aggregate (bestimmbar/Δ≠0/POS/NEG) und
   `effective_n`-Machbarkeit prüfen, Strategie/Snapshot benennen,
   5P-/BR4-/BR5-Rubrikwortlaut frieren, Power-Simulation mit der
   zelleneigenen Δ-Verteilung rechnen (v3 §8.3, bisher NOT_RUN).
   Ergebnis je Zelle: ziehbar / HOLD / UNKNOWN mit Grund.
2. **Gemeinsamer Ziehungsplan vor dem ersten Urteil:** Oracle-IDs
   bleiben per Default global disjunkt über Stufen, Zellen und
   Commander (v3 §3.2/§7.1; Karten-Wiederverwendung über Zellen
   erzeugt Rater-Gedächtnis/Kontamination und wurde in v3 §3.1
   verworfen). Wer zuerst nur BR3×6P zieht, verbrennt Karten für
   die übrigen Zellen — die Machbarkeit aller 12 Kontexte wird
   daher **vor** der ersten Bewertung gemeinsam geprüft, auch
   wenn die Ausführung danach gestaffelt läuft.
3. **Ausführung gestaffelt möglich, Claim nicht:** Zellen dürfen
   nacheinander laufen; berichtet wird immer die volle
   12-Kontexte-Tabelle (§3). Eine nicht ziehbare Zelle (z. B.
   TAM BR5 ohne Δ-Population) bleibt UNKNOWN und blockiert weder
   ehrliche Zellen-Claims anderer Zellen noch wird sie durch sie
   geheilt.
4. **Offene Ausführungsentscheide (Hans, vor Welle 0 zu
   bestätigen):** (a) Bestätigung der vollen Matrix
   BR3/BR4/BR5 × 5P/6P (§1.1) gegenüber einer engeren Lesart
   (nur Zelle BR5×5P zusätzlich); (b) Rahmen-Neubau je Bracket
   (besonders TAM BR5) als Default gegenüber Karten-Wieder-
   verwendung mit Kontaminationsdesign oder kleinerem
   Zellen-Umfang mit offengelegtem Power-Verlust — beides wären
   Methodenänderungen für v4, keine stillen Abkürzungen;
   (c) Reihenfolge/Budget der Staffelung. Bis dahin: NOT_RUN.

---

## 6. Stichprobe, Power und Kosten — ehrliche Arithmetik

Basis ist das unveränderte Zellen-Design (v3 §7.5): je Commander
und Zelle 312 verschiedene Items (24+48+120+120) und 1.332
Urteile (Modell 936 + Retest 36; Human Karten 240 + Paare 120),
ohne Adjudikation/Konflikte (UNKNOWN). Zeit/Kosten je Urteil sind
UNKNOWN, bis Roster und gemessene Zeiten vorliegen — keine
Scheinzahl in Euro oder Stunden.

| Umfang (beide Commander) | Zellen/Commander | Items/Commander | Urteile gesamt | davon Human |
|---|---:|---:|---:|---:|
| Bisher: BR3 × 6P | 1 | 312 | 2.664 | 720 |
| BR3/BR4/BR5 × 6P | 3 | 936 | 7.992 | 2.160 |
| **Neu: BR3/BR4/BR5 × 5P/6P** | **6** | **1.872** | **15.984** | **4.320** |
| Zum Vergleich: BR3/BR4/BR5 × 4P–8P (nicht Scope) | 15 | 4.680 | 39.960 | 10.800 |

- **Rahmen-Konflikt TAM:** 1.872 disjunkte Items je Commander
  sind 113,5 % der gesamten TAM-Bezugsmenge (1.649) — mit
  aktuellem Rahmen und Disjunktheit arithmetisch unerfüllbar.
  Schon BR3/BR4/BR5 × 6P braucht 936 Items (56,8 % des Rahmens).
  Chulane: 1.872/6.329 = 29,6 %. Dazu kommt die Δ≠0-Quote:
  48 Δ≠0-Holdout-Karten je Zelle × 6 Zellen = 288 je Commander;
  die bekannte TAM-BR3-Δ≠0-Population beträgt 115 Karten
  (v3 §3.1), die BR4-/BR5-Δ-Populationen sind UNKNOWN. Ob
  Rahmen-Neubau (§5.4) das schließt, ist vor Welle 0 UNKNOWN —
  die Quoten werden nicht gesenkt, um es passend zu machen.
- **Power je Zelle unverändert, gemeinsam ehrlich:** Das
  MAE-Kriterium (`M ≥ 1,0`, untere KI-Grenze > 0) hat bei wahrem
  μ = 1,0 ≈ 50 % Power bei jedem n; im Plan-Szenario
  μ = 1,25/σ = 3, n_eff = 90 liegt die Zellen-Power bei ≈ 0,79
  (v3 §8.3). Für einen Claim, der **alle** Zellen verlangt,
  multipliziert sich die Power näherungsweise: 2 Kontexte
  ≈ 0,62, 6 Kontexte (BR3/BR4/BR5 × 6P, beide Commander)
  ≈ 0,24, alle 12 Kontexte ≈ 0,06. Das ist der Preis breiter
  Claims, kein Grund zur Schwellen-Senkung; Zellen-Claims (§3)
  bleiben davon unberührt, müssen aber mit der vollen Tabelle
  berichtet werden (Auswahl-/Multiplizitäts-Ehrlichkeit).
- **Kostenfolge:** Sechsfache Urteilsmenge gegenüber dem
  bisherigen Scope (15.984 statt 2.664), sechsfache
  Human-Expertenlast (4.320 statt 720 Urteile, plus unbekannte
  Adjudikation), Rahmen-Neubau und Power-Simulation je Zelle.
  BR2-Verzicht spart gegenüber einer BR2–BR5-Matrix ein Viertel
  der Zellen, ändert aber nichts an der Größenordnung. Wer den
  Umfang senken will, trifft eine Scope-/Staffelungsentscheidung
  mit engerem Claim (§5.4) — keine Poolung, keine Gate-Senkung.

---

## 7. Einarbeitung und Blocker

- [ ] v4.0.0-Vollversion mit diesem Scope (Kontext-IDs, Rahmen je
      Zelle, Rubrikwortlaut 5P/BR4/BR5, Strategie/Snapshot je
      Zelle, sitz-unbekanntes U protokollarisch entschieden)
- [ ] Hans-Bestätigung §5.4 (Matrix-Lesart, Rahmen-Weg,
      Staffelung/Budget)
- [ ] Welle-0-Feasibility je Zelle inkl. Δ-Klassen-Aggregaten und
      Power-Simulation (NOT_RUN); TAM-BR5-Rahmen und
      Δ-Population ausdrücklich UNKNOWN oder belegt geschlossen
- [ ] Tooling (Sampler/Validator/Harness) auf 12 Kontexte und
      BR2-Ausschluss angepasst und synthetisch getestet
- [ ] Fresh-Eye-Review ohne offene P1 + grüne Pflicht-Gates am
      exakten Head vor Merge; Produktion bleibt auch danach
      BLOCKED bis zur gesonderten Hans-Freigabe

**Kurzfassung:** BR5 und 5P sind jetzt ausdrücklich Pilot-Scope
(BR3/BR4/BR5 × 5P/6P, 12 Kontexte), BR2 ist raus/depriorisiert,
4P/7P/8P bleiben UNKNOWN. Jede Zelle gated getrennt mit
unveränderten Schwellen; TAM BR5 und alle 5P-Δ sind heute
UNKNOWN. Die volle Matrix ist mit aktuellem TAM-Rahmen und
Disjunktheit nicht ziehbar (1.872 > 1.649 Items) — Welle 0 und
Hans-Entscheide §5.4 stehen vor jeder Bewertung. Pilot NOT_RUN,
Produktion BLOCKED, keine Scorekorrekturen, keine Gate-Senkung.

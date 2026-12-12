# CPL-CCER-V3-HYBRID Phase B — Pilot-Vorbereitung B3/B4/B5 (Lane D)

**Status: Pilot NOT_RUN, Produktion BLOCKED.** Keine Ziehung, keine
Bewertung, kein Gesamtscore. Pilot startet erst nach gemergtem
Freeze + grüner CI auf dem Freeze-Head + ausdrücklichem Hans-Go
(§7). Diese Datei ist Vorbereitung/Checkliste, keine Freigabe und
kein Amendment.

**Hans-Scope (neu, bindend für diese Vorbereitung):** Fokus
Brackets **B3/B4/B5**; **B5 ausdrücklich abdecken** (als eigene
Zelle mit Evidenzlücken, §5 — nicht durch Übertragung aus B3);
**B2 aus Pilot-Scope / depriorisiert** (keine Pilot-Zelle, keine
Zahlen, keine Aussage); **keine Poolung** über Bracket,
Tischgröße, Commander, Strategie oder Snapshot; **UNKNOWN ehrlich**
(UNKNOWN ≠ PASS, NOT_RUN ≠ PASS); Produktion BLOCKED bis Gates +
Hans-Go.

**Quellen (nur diese, Stand 2026-12-12):**
`phase-b-pilot-final.md` (Design B), `phase-b-b3-zeichnung-blindheit-v2.md`
+ `phase-b-b3-powerplanung-v2.md` + `b3-tooling/` (Design A),
`phase-b-b4-statistik.md` + `b4-harness/` (Auswertung zu Design B).
Zahlen unten sind wörtlich aus diesen Quellen, als solche
gekennzeichnete Arithmetik daraus, oder **UNKNOWN**. Keine
erfundenen Zahlen; eine Setzung ist kein Messwert.

> Namensfalle: „Freeze B3/B4" (Stichprobe/Blindheit bzw.
> Auswertung) ≠ Bracket B3/B4. Unten heißt es immer
> „Bracket B3/B4/B5" vs. „Freeze-B3/Freeze-B4".

---

## 1. Ehrlicher Ausgangsbefund (vor jeder Checkliste)

1. **Belegt ist genau eine Zelle: Bracket B3 × 6P.**
   `b3-tooling/README.md`: „24/48/120/120/60 Paare Holdout/12
   Retest, nur 6P/B3"; `b3-tooling/sampler.py` erzwingt hart
   `bracket != "B3"` → HOLD und `pod_size != 6` → HOLD
   (B1 v3). Ein Test setzt `bracket="B4"` als Fehlerfall.
   Für **Bracket B4 und B5 existiert in den Quellen kein Rahmen,
   keine Δ-Verteilung, keine Stichprobenzahl, kein Rater-/
   Holdout-Umfang** → alles UNKNOWN (§4/§5), bis Freeze sie
   je Zelle festlegt. B3-Zahlen auf B4/B5 zu kopieren wäre eine
   neue Setzung per Amendment + eigene Power-Rechnung, keine
   Ableitung.
2. **Tischgrößen 4P/5P/7P/8P sind unvalidiert/UNKNOWN**
   (Pilot-Final §1.2, Zeichnung §1: 6P Referenz, übrige Sitze
   eigener Pilot oder ausdrücklich unvalidiert). Keine
   Interpolation, kein Transfer eines Gate-Ergebnisses.
   Arithmetik-Warnung (Zeichnung §1): Design A je Sitz × 5 Sitze
   = 1.560 Items/Commander; TAM 1.560/1.649 = 94,6 % des
   Rahmens (Chulane 1.560/6.329 = 24,6 %; global disjunkt
   3.120 Oracle-IDs) — für TAM keine Stichprobe mehr.
   Optionen A (nur 6P, Rest UNKNOWN) / B (reduziertes Design je
   Sitz per Amendment) / C (Vollerhebung = Produktion, BLOCKED)
   sind **vor Freeze zu wählen**, Empfehlung der Quelle: A.
3. **Design-Konflikt A vs. B ist ein BLOCKER** (Zeichnung §0),
   vor jeder echten Ziehung zu entscheiden; Mischen verboten
   (z. B. 120er-Holdout mit 48er-Gates):

   | Design | Umfänge je Commander | Quelle |
   |---|---|---|
   | A | 24 Regel / 48 Methode / 120 Kalibrierung / 120 Holdout / 60 Paare / Retest ≥12 (Sampler: exakt 12) | Zeichnung/Power v2, `b3-tooling/` (erzwingt A hart) |
   | B | Preflight + 48 Blindpilot + 12 Anker + ≥48 Holdout, nur 6P | Pilot-Final, B4-Statistik, `b4-harness/` |

   Gilt am Ende B, ist das ein Amendment mit Code-Änderung am
   Sampler + neuer Power-Rechnung. Zweiter offener Punkt:
   Human-Holdout 1 Prüfer × 120 (240 Urteile) vs. 2 Prüfer +
   Adjudikator (480 Urteile + Konfliktfälle UNKNOWN) — Freeze
   muss eine Variante festlegen (Pilot-Final §6: 2 + 3. bei
   Konflikt).
4. **Commander:** belegt nur TAM + Chulane (je 6P, Bracket/
   Strategie/Snapshot aus B0–B2). Ob B4/B5 dieselben Commander/
   Strategien/Snapshots nutzen: **UNKNOWN** (Freeze-Eingabe).
   Rahmen Phase A (vor Freeze neu zu zählen): TAM 1.649,
   Chulane 6.329, Überschneidung 815, Union 7.163 — gilt für
   den B3-Rahmen der Quellen, **nicht** für B4/B5 (dort UNKNOWN).
5. **Tooling-Stand (synthetisch, keine echten Items):**
   `b3-tooling/` 60 Tests (README; Zeichnung-Text „40 Tests"
   ist überholt), `b4-harness/` 83 Tests, synthetischer Lauf
   byte-identisch reproduzierbar. Harness-Lücken offen:
   Paar-Gates, Preflight (außer Triaden-Nenner), E7-±20 %,
   Paar-Konkordanz nicht gebaut; BH-Familie offen;
   Median-Differenz-Definition widerspricht B1 G2 (vor Freeze
   klären, nicht still entscheiden).

---

## 2. Matrix Bracket × Tischgröße (getrennt, keine Poolung)

Jede Zelle = eigener Kontext `(commander, bracket, pod_size,
strategy_id@version, snapshot_id)`, eigene Ziehung, eigene
Gates, eigenes PASS/FAIL/UNKNOWN. Ein PASS in einer Zelle
lizenziert **keine** Aussage über eine andere.

| Bracket \ Tisch | 4P | 5P | 6P | 7P | 8P |
|---|---|---|---|---|---|
| **B3** | UNKNOWN, unvalidiert | UNKNOWN, unvalidiert | **einzige belegte Zelle** (§3), Pilot NOT_RUN | UNKNOWN, unvalidiert | UNKNOWN, unvalidiert |
| **B4** | UNKNOWN (kein Rahmen/Design) | UNKNOWN | UNKNOWN — Sampler: HOLD; braucht Amendment + Rahmen + Δ-Verteilung + Power | UNKNOWN | UNKNOWN |
| **B5** | UNKNOWN (s. §5) | UNKNOWN | UNKNOWN — wie B4, zusätzlich §5-Lücken | UNKNOWN | UNKNOWN |
| B2 | — aus Pilot-Scope (Hans), depriorisiert; keine Zelle, keine Zahlen — |||||

Für jede UNKNOWN-Zelle gilt dieselbe Checkliste wie §3, aber
**alle Zahlen UNKNOWN**, bis Freeze sie je Zelle setzt:
Rahmen+Hash, Schicht-/Flag-Definitionen, Δ-Klassen-Zählung,
Stichproben-/Rater-/Holdout-Umfänge, Power-Simulation,
Sampler-/Harness-Anpassung (Bracket/Sitz sind heute hart
verdrahtet), synthetische Tests. Erst dann ist die Zelle
pilotierbar; vorher ist jede Zahl dafür erfunden.

Produktionsmaßstab nur zur Einordnung (Pilot-Final §10.2,
ein Bracket, 2 Commander, 1 Snapshot): 7.978 Karten × 5
Tischgrößen = 39.890 Karten-Kontexte × 3 Rater = 119.670
vollständige Urteile. Für B3+B4+B5 × 4–8P ist der Umfang
**UNKNOWN** (B4/B5-Rahmen fehlen) und Produktion ohnehin
BLOCKED; keine Hochrechnung durch Verdreifachung als
„Planungszahl" ohne B4/B5-Rahmen.

---

## 3. Belegte Zelle Bracket B3 × 6P — Zahlen je Design

### 3.1 Design A (Zeichnung/Power v2, Sampler) — je Commander

- Stufen disjunkt inkl. Cross-Commander (815 Overlap höchstens
  einmal): Regel 24 + Methode 48 + Kalibrierung 120 + Holdout
  120 = **312 Items/Commander, 624 Oracle-IDs gesamt**;
  Paare 60 (Sampler-Stand: Partition des Holdouts; Zeichnung
  §4.4 sagt Partition der Kalibrierung — **Widerspruch vor
  Freeze klären**), Retest exakt 12 (Teilmenge Kalibrierung,
  ≥24 h Abstand). Ziehungsreihenfolge Holdout → Kalibrierung
  → Methode → Regel, Vorschlag TAM zuerst.
- Schichtung: Primärrolle (Länder/Ramp/Schutz/Removal/Engines/
  Finisher/Übrige), Flag-Mindestquoten schwach/neu/selten:
  Regel ≥4/≥3/≥3, Methode ≥8/≥6/≥6, Kalibrierung + Holdout
  je ≥20/≥15/≥15 (Setzungsvorschlag). Flag-Definitionen
  UNKNOWN (Freeze-Eingabe).
- Holdout-Δ-Substratifizierung (Setzungsvorschlag, Summe 120):
  DELTA_UNKNOWN 30 / DELTA_ZERO 42 / DELTA_POS 24 /
  DELTA_NEG 24 → bestimmbar **90/120**, Δ≠0 **48/120**.
  Machbarkeit UNKNOWN bis Δ-Klassen-Zählung am eingefrorenen
  Rahmen (TAM Δ≠0 nur 115/1.649 = 7,0 %, Chulane
  1.028/6.329 = 16,2 %; Zufalls-Holdout ≈8 bzw. ≈19 Δ≠0).
- Rater: ≥3 Modell-Rater, ≥2 Familien (3 angestrebt),
  Versionen/Prompt-Hash eingefroren. Human: offen 1 vs.
  2+Adjudikator (240 vs. 480 Urteile + Konflikte UNKNOWN).
- Mengen (Power §7): Modell-Einzel 1.872 + Paare 360 +
  Retest 72 + Human 240/480 = **2.544 / 2.784 Urteile**
  (2 Commander), ohne Adjudikation/Konflikte (UNKNOWN).
  Zeit/Kosten UNKNOWN.

### 3.2 Design B (Pilot-Final/B4-Statistik/Harness) — je Kontext

- Preflight je Rater: 12 Karten (Triaden, Gate ≥11/12),
  6 Mechanikfragen (Gate 18/18 gesamt), 8 Paare, 6 holistisch.
- Blindpilot je Kontext: 48 Testkarten + 12 Anker; Triaden
  Gate ≥44/48 je Rater+Kontext; holistisch/Komponenten
  24 Karten × 3 Rater; ICC(2,1) ≥0,80, Median-Differenz ≤10,
  ≥15-Anteil ≤14/72; Paare gesamt je Rater 36 gerichtet
  (Gate ≥29/36, 0 harte Inversionen) + 18 Tie (Gate ≥15/18).
- Retest: 12 Karten/Kontext, ≥24 h, Gate ≥10/12 mit
  |Diff| ≤10 und Median ≤5, je Rater+Kontext.
- Human-Holdout je Kontext: ≥48 Karten + ≥48 Paare, 2 Prüfer
  + 3. bei Konflikt (Differenz >10 / Regeluneinigkeit /
  Paar-Richtung); Referenz Mittel bzw. Median der drei.
  Prüfer-Zeit UNKNOWN.
- Mengen (Pilot-Final §10.1): **1.506 Entscheidungseinheiten**
  (2 Kontexte) ohne 3.-Prüfer-Konflikte (UNKNOWN, Obergrenze
  192). Zeit/Kosten UNKNOWN.
- E6 (MAE-Mehrwert G vs. H, je Kontext): Mehrwert ≥1,0 Punkt
  **und** untere 95-%-Bootstrap-Grenze >0 (B=10.000,
  Cluster-Einheit Karte). E1–E7 alle nötig, sonst keine
  Übernahme; „nicht schlechter" ist kein Mehrwert.

### 3.3 Power ehrlich (beide Designs, Planungsarithmetik)

- **Strukturell:** Bei wahrem μ=1,0 ist Power ≈50 % bei jedem
  n — „genau 1 Punkt besser" ist mit E6 nicht nachweisbar.
  Entscheidungsfähig nur bei wahrem Mehrwert deutlich >1,0.
  Keine Schwellen-Senkung, kein Holdout-Aufstocken nach
  Entblindung.
- Design A (n_eff=90 bestimmbar, 48 Δ≠0): Power μ=1,25:
  0,88/0,79/0,72 (σ=2/3/4); μ=1,5: 0,99/0,94/0,88.
  Benötigtes n_eff für 80 %: μ=1,25 → 46/102/182/284
  (σ=2/3/4/5); μ=1,5 → 14/32/56/88. Verdünnung: μ≈0,53·m
  (m = Verbesserung je Δ≠0-Karte); Machbarkeits-Schranke
  mean|Δ_eff| ≥1,0 sonst μ≥1,0 arithmetisch unmöglich —
  mean|Δ_eff|, α, p_nz, MAE_H: **UNKNOWN** bis B0–B2-
  Δ-Verteilung. Gemeinsame Power beider Commander ≈ Produkt
  (Plan-Szenario 0,79²≈0,62).
- Design B (n=48 effektiv): Power μ=1,25: 0,81/0,72/0,58/0,41
  (σ=2/3/4/5); μ=1,5: 0,96/0,88/0,74/0,55. Effektives n_c
  sinkt mit Δ-Abdeckung (70 % → n_c≈34). ICC n=24: KI breit
  (ρ=0,80 → ≈[0,68;0,92] Bonett; Gate entscheidet 0,78–0,83
  per Münzwurf); Design A n=120: ρ=0,80 → [0,75;0,85].
- Paar-Gates (Design B) scharf: wahre Quote 0,85 → beide
  Gates je Rater ≈60 %, alle 3 Rater ≈22 % (unabhängig
  gerechnet). Retest 12 stumpf: p=0,85 → ≥10/12 mit 0,74 je
  Rater; 24 Retests (Gate ≥20/24) als Freeze-Option prüfen
  (+36 Urteile/Commander, Design A).
- Regelkontrollen 24 (Design A): Entdeckung q=1 % → 0,52
  (72 Urteile), q=5 % → 0,98; Grobfilter, kein Ausschluss
  seltener Fehler. Fehlübernahme E6 klein (μ=0: ≈0,1–0,9 %
  bei n_eff=90; μ=0,5: ≈6–12 %).
- **Bindende Freeze-Power-Simulation: NOT_RUN/UNKNOWN**
  (Power §6 / B4-Statistik §5.3: S=2.000 Holdouts/Szenario,
  MAE_H∈{5,8,12}, α∈{0;0,1;0,2;0,3;0,4}, Δ-Rauschen
  sd∈{0,5;1;2}, Human-Rauschen sd∈{0,3,5}; Ziel-Empfehlung
  80 % im plausiblen Hauptszenario + Mindest-n_eff).
  Ohne sie keine Ziehung; zeigt sie Nicht-Entscheidbarkeit:
  vor Ziehung eskalieren (Umfang per Amendment oder Pilot als
  nicht entscheidungsfähig berichten).

---

## 4. Bracket B4 — Vorbereitung (alles UNKNOWN bis Freeze)

- [ ] Rahmen je Commander/Strategie/Snapshot definieren +
      zählen + Hash (TAM/Chulane-Zahlen aus B3 gelten nicht).
- [ ] Δ-Spezifikation/Kappe/Verteilung für B4 einfrieren
      (Abdeckung, p_nz, mean|Δ|, mean|Δ_eff|, POS/NEG-Split);
      Δ≠0-Population groß genug für Substratifizierung?
      UNKNOWN.
- [ ] Design A oder B für B4 wählen (nach §1.3-Entscheid);
      Umfänge/Rater/Holdout je Tischgröße setzen — keine
      B3-Kopie ohne Amendment + eigene Power-Simulation.
- [ ] Sampler: `bracket="B4"` heute HOLD → Code-Amendment +
      Tests; Harness: Kontext-Trennung prüfen, Paar-/E7-
      Lücken schließen oder als UNKNOWN berichten.
- [ ] Rubrik/Anker für B4 kalibrieren (6P-Anker aus B3 sind
      nicht übertragbar); Preflight-/Regel-Items frisch.
- [ ] Tischgrößen: nur pilotierte Sitze aussagefähig, Rest
      UNKNOWN; Sitz-Option A/B/C (§1.2) je Bracket wählen.
- [ ] Kosten/Zeit: UNKNOWN bis Rater + Preflight-Zeiten.

## 5. Bracket B5 — ausdrücklich abgedeckt: Evidenzlücken

B5 ist im Hans-Scope, aber in **keiner** der Quellen mit Daten
belegt. Ehrlich als Lückenliste, nicht als verkappte B3-Kopie:

- [ ] **Rahmen:** Commander-Menge, Strategien, Snapshot,
      Kartenzahl, Overlap — UNKNOWN (keine Zahl in Quellen).
- [ ] **Δ:** Spezifikation/Kappe/Abdeckung/p_nz/mean|Δ_eff|
      für B5 — UNKNOWN; ob E6 (≥1,0 + KI>0) in B5 überhaupt
      entscheidbar ist, ist ohne Δ-Verteilung + Simulation
      UNKNOWN. B3-Δ-Anteile (7,0 %/16,2 %) gelten nicht für B5.
- [ ] **Rubrik/Anker/Regelkontrollen** für B5 — nicht
      vorhanden; B3-Anker/Preflight-Items nicht übertragbar
      (verbrannt bzw. kontextspezifisch).
- [ ] **Tooling:** Sampler lehnt B5 hart ab (HOLD); Harness
      kennt nur TAM-6P/Chulane-6P-Kontexte. Amendment +
      synthetische Known-Positive-Tests je neuer Zelle nötig.
- [ ] **Stichprobe/Rater/Holdout/Power:** keine belegten
      Zahlen → UNKNOWN; Setzung erst per Freeze (Designwahl,
      Substratifizierung gegen echte B5-Δ-Zählung, Power-
      Simulation §3.3, Mindest-n_eff).
- [ ] **Tischgrößen B5×4–8P:** alle UNKNOWN/unvalidiert;
      jede Zelle eigener Pilot oder ausdrücklich unvalidiert.
- [ ] **Reihenfolge:** B5 erst pilotierbar, wenn B3-Design-
      Konflikt (§1.3) + Freeze + B5-Rahmen/Δ vorliegen;
      B5-Ergebnis heilt/verschlechtert kein B3/B4-Ergebnis
      (keine Poolung). Bis dahin: B5 = UNKNOWN, nicht „später
      schon PASS".

## 6. Ablauf (Freeze-B3 Ziehung/Blindheit → Freeze-B4 Auswertung)

Gilt je Zelle getrennt; Reihenfolge ist Gate-Logik, kein
Kalender (einzige harte Zeitbedingung: Retest ≥24 h).

1. **Freeze B0–B4 schließen** (§7-Checkliste), Design A/B +
   Human-Variante + Sitz-Option entschieden, Power-Simulation
   protokolliert. Vorher: NOT_RUN.
2. **Ziehung (Freeze-B3):** deterministische Hash-Rang-Ziehung
   (HMAC-SHA256, Custodian-Geheimnis ≥16 Byte, nur
   Commitments im Protokoll), stratifiziert Rolle/Flags/Δ-
   Klasse, global disjunkt inkl. Cross-Commander, Ersatz-
   listen je Zelle (Ersatz nur vor erster Bewertung, gleiche
   Zelle, Grundcode), Reproduktionsprüfung (bitidentischer
   Ergebnis-Hash), kein Seed-Shopping.
3. **Blindheit:** Rater sehen nur Commander, Kontext
   (Bracket/Sitz/Strategie), Regelfakten, Rubrik+Anker,
   Formular (K1/K2/K4 0–100, K3 −40…+40, holistisch 0–100,
   Begründung, `null`+Grundcode). Niemals Usage/Preise/Besitz/
   Altwerte/Δ-Wert oder -Klasse/Guides/Simulation/fremde
   Urteile/Schicht-/Stufen-/Gate-Details. Erzwingung:
   Paket-Allowlist + Deny-Scan, pseudonyme `item_id`s,
   Begründungsprüfung (Verweis auf Verbotenes =
   Blindheitsvorfall/HOLD), ein Item/Sitzung, kein Retrieval.
   Restleckage Kartenname/Trainingswissen ehrlich berichten.
   Verwahrung ≠ Analyse; Holdout versiegelt, Access-Log
   hash-verkettet, Zustandsautomat bis einmaliger
   Entblindung aus `BLIND_EVAL_FIXED`.
4. **Wellen:** Regel/Preflight (Stopp-Gate, FAIL → frische
   Items, verbrannte nie wieder) → Methode/Blindpilot →
   Retest (≥24 h, neue IDs/Reihenfolge) + Paare (getrennte
   Sitzung, A/B randomisiert, Tie nie halber Treffer) →
   Human-Holdout blind/unberührt. >5 % fehlende holistische
   Urteile = HOLD, keine Imputation.
5. **Auswertung (Freeze-B4):** Skripte versioniert+Hash, vor
   erster Bewertung synthetisch geprüft (inkl. Grenzfälle);
   Stufenfolge Preflight → Blindpilot-Gates → Retest →
   Holdout → E6 je Kontext → Robustheit E7 (±20 % Gewichte,
   Leave-one-rater/family-out u. a. vorregistrierte
   Sensitivitäten, deskriptiv im Holdout). Bootstrap
   B=10.000, Cluster Karte, Perzentil-KI 95 %; BH q=0,05 nur
   sekundäre Familie, nie Gates/E6. Status je Gate
   PASS/FAIL/NOT_RUN/UNKNOWN/HOLD mit Zähler/Nenner bzw.
   Schätzer+KI; Negativ-/Null-Ergebnisse mit denselben Zahlen.
6. **HOLD/Abbruch:** Blindheitsbruch, Holdout berührt,
   Hash-Abweichung, Ziehung nicht reproduzierbar, Provenienz
   lückenhaft, Modellwechsel ohne Amendment, Kontext-Mismatch
   (v. a. Tischgröße/Bracket), offene Regel-Adjudikation →
   HOLD (pausieren, protokollierte Entscheidung) bzw. Abbruch
   bei kontaminierter Stichprobe. Kein stiller Neustart.
   Blindpilot-FAIL: Holdout versiegelt lassen vs. diagnostisch
   entblinden+verbrauchen — Wahl vor Freeze (Empfehlung:
   versiegelt lassen).

## 7. Start-Gates (alle vor erster Bewertung, je Zelle)

- [ ] **Freeze gemergt:** Freeze B0–B4 vollständig, Eingaben
      versioniert+Hash, Design A/B + Human-Variante + Sitz-
      Option + B4/B5-Zellen (oder ausdrücklich UNKNOWN)
      protokolliert; Widersprüche (Paare-Partition §3.1,
      Median-Differenz §1.5) geklärt.
- [ ] **CI grün** auf dem exakten Freeze-Head (quality +
      security + infrastructure, soweit für den PR-Typ
      anwendbar); Tooling-Tests grün am eingefrorenen
      Skript-Hash (`b3-tooling/` 60, `b4-harness/` 83,
      synthetisch — kein Beleg für echte Daten).
- [ ] **Hans-Go:** ausdrückliche Freigabe für genau diese
      Zelle(n)/Design; ohne Go kein Start, auch bei grüner CI.
      Produktions-Go ist davon getrennt und bleibt BLOCKED
      bis Pilot-Gates E1–E7 je Kontext + Hans-Go.
- [ ] Rahmen/Schichten/Flags/Δ-Quoten eingefroren,
      Zellbesetzungen als Aggregat protokolliert, Overlap am
      echten Rahmen nachgezählt (815 verifizieren).
- [ ] Bindende Power-Simulation durchgeführt (§3.3) oder
      Pilot ausdrücklich als nicht entscheidungsfähig
      berichtet; Mindest-n_eff + Eskalationsweg festgelegt.
- [ ] Rater-Set (3, ≥2 Familien), Versionen/Parameter,
      Prompt-/Rubrik-Hash, Paket-Allowlist, Sitzungsstruktur,
      Human-Prüfer-Pseudonyme, Custodian (≠ Analyse),
      Seed-Commitments, Access-Log/Zustandsautomat aktiv.
- [ ] Preflight-/Regel-Items + Antwortschlüssel versiegelt;
      HOLD-/Abbruch-Kriterien bestätigt; Zeit/Kosten UNKNOWN
      oder mit belegten Faktoren ersetzt.

Erst wenn alle Start-Gates für eine Zelle erfüllt sind, darf
für diese Zelle gezogen/bewertet werden. Bis dahin je Zelle:
**NOT_RUN / UNKNOWN, Produktion BLOCKED, keine Poolung,
B2 außerhalb des Pilot-Scopes.**

---

*Ende Lane-D-Vorbereitung. Nächster Schritt: Design-A/B- +
Sitz-Entscheid und Freeze B0–B4 (inkl. B4/B5-Rahmen/Δ oder
ausdrücklichem UNKNOWN) — nicht die Ziehung.*

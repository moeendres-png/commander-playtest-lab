# Welle-0-/Pilot-Start-Checkliste — CPL-CCER-V3-HYBRID (2026-12-12)

**Status: Pilot NOT_RUN, Produktion BLOCKED, Kalibrierung
NOT_ESTABLISHED, alle echten Gates NOT_RUN.** Keine Ziehung, kein
Urteil, keine Scorekorrektur, keine Gate-Senkung. Produktion erst
nach bestandenen Gates je Zelle + vollständigem Human-Holdout je
Zelle + gesondertem ausdrücklichem Hans-Go.

**Scope (Hans):** BR5 wichtig (eigene Zelle), BR2 nicht
wichtig/raus (`OUT_OF_PILOT_SCOPE`, UNKNOWN, keine Zelle/kein
Budget/kein Claim), Fokus **BR3/BR4/BR5 × 5P/6P × TAM + Chulane
= 12 Zellen**. BR1/4P/7P/8P UNKNOWN. **Keine Poolung** über
Bracket, Tischgröße, Commander, Strategie oder Snapshot.
UNKNOWN ≠ PASS, NOT_RUN ≠ PASS, fehlend = `null`, nie `0`.

Quellen (nur diese): `rating-readiness-2026-12-12/README.md`,
`rating-readiness-2026-12-12/welle0-feasibility.md`,
`rating-readiness-2026-12-12/rater-holdout-plan.md`,
`phase-b-pilot-vorbereitung-b345.md`. Alle Zahlen unten sind
Quellenzahlen oder als abgeleitete Arithmetik gekennzeichnet;
Zeit/Kosten in Stunden/Euro: **UNKNOWN** (kein Roster, keine
gemessenen Urteilszeiten).

> **Freeze-Merge #2336:** Die Nummer stammt aus dem Auftrag; in
> den vier Quellen kommt #2336 nicht vor. Inhalt, Head und
> CI-Stand dieses Merges sind hier **nicht verifiziert** — §4
> beginnt deshalb mit der Prüfung, was der Merge tatsächlich
> enthält. Nichts unten unterstellt, dass er die offenen Punkte
> in §3 bereits schließt.

---

## 1. Was steht

- [x] **Zellendesign (Design A, je Zelle):** Regel 24 + Methode
  48 + Kalibrierung 120 + Holdout 120 = **312 verschiedene
  Items**; Paare 60 = Partition des Holdouts, Retest exakt 12 =
  Teilmenge der Kalibrierung (≥ 24 h Abstand, neue IDs/
  Reihenfolge). Holdout-Δ-Quoten exakt `DELTA_UNKNOWN` 30 /
  `DELTA_ZERO` 42 / `DELTA_POS` 24 / `DELTA_NEG` 24 (bestimmbar
  90/120, Δ≠0 48/120); unerfüllbare Quote = HOLD/UNKNOWN, keine
  Auffüllung aus anderer Klasse.
- [x] **Rater-Design:** exakt 3 Modell-Rater aus ≥ 2 Familien
  (3 angestrebt; 2+1 offenlegen + Leave-one-family-out), alle 3
  je Item, H nur bei 3/3 (sonst `null`, keine Imputation),
  holistisch getrennt vor Komponenten; Human-Holdout je Zelle
  2 Experten + 1 Adjudicator, blind, vollständig (120 Karten +
  60 Paare), Adjudikation nur bei Konflikt (`|h1−h2| > 10` /
  Regeluneinigkeit / Paar-Richtungsstreit), fehlend ⇒ Zelle
  UNKNOWN. Modell-Rater geben keine Paarurteile ab.
- [x] **Blindheit/Disjunktheit definiert:** sichtbar nur
  Commander, Kontext, Regelfakten, Rubrik+Anker, Formular
  (K1/K2/K4 0–100, K3 −40…+40, holistisch 0–100, Begründung,
  `null`+Grundcode); nie Usage/Preise/Besitz/Altwerte/Δ/Guides/
  Simulation/fremde Urteile. Oracle-IDs per Default global
  disjunkt über Stufen, Zellen, Commander; Ziehung
  Holdout→Kalibrierung→Methode→Regel, HMAC-SHA256,
  Custodian-Geheimnis ≥ 16 Byte, Ersatz nur vor erster
  Bewertung (gleiche Zelle, Grundcode; Kalibrierungs-Ersatz
  verboten), Holdout versiegelt, Entblindung genau einmal.
- [x] **Gates je Zelle definiert (unverändert):** G1 ICC(2,1)
  holistisch ≥ 0,80; G2 Median paarweiser absoluter Differenzen
  ≤ 10; G3 Anteil Differenzen ≥ 15 ≤ 20 % (≤ 72/360);
  G4 Retest-Median ≤ 5; G5 ≥ 10/12 Retests ≤ 10 je Rater;
  G6 materielle Regel-Falschaussagen 0 (offen = UNKNOWN,
  blockiert PASS); G7 Triaden-Vollständigkeit Methode ≥ 44/48;
  MAE einmalig auf versiegeltem Holdout: `M ≥ 1,0` **und**
  untere 95-%-Bootstrap-Grenze > 0, Floor `n_c ≥ 72`,
  Δ≠0 ≥ 36, `mean|Δeff| ≥ 1,0`, sonst UNKNOWN. Bootstrap
  B = 10.000 primär, Resampling-Einheit Item in der Zelle.
  > 5 % fehlende holistische Urteile = HOLD.
- [x] **Tooling synthetisch grün (2026-12-12 frisch
  ausgeführt):** `b2-validator` 53/53, `b3-tooling` 60/60,
  `b4-harness` 83/83, Trockenlauf-Tests 7/7. Trockenlauf
  (SYNTHETIC): 1.600 Records → 2 Kontexte BR3×6P à
  24/48/120/120 + 60 Paare + 12 Retest, 624 distinkte
  Oracle-IDs, Ergebnis-Hash `52d71ff5…`, MAE ehrlich UNKNOWN
  (`mean|Δ_eff| = 0,1333 < 1,0`, Floor nicht gesenkt),
  zwei Läufe byte-identisch. Belegt nur die Verkettung, nie
  echte Daten.
- [x] **Bezugsgrößen gezählt:** TAM 1.649 (BR3-zentrierter
  Pool, kein BR4-/BR5-Universum; 45 EDHREC-BR5-Karten
  außerhalb), Chulane 6.329 (BR3-Modell); Überschneidung 815,
  Union 7.163 (Phase-A-Stand, vor Freeze neu zu zählen).
  Δ≠0-Populationen (nicht zellengenau): TAM 115, Chulane
  1.028, Δmax 0,84/0,75, **Δ nie negativ**.
- [x] **Power ehrlich benannt (Plan-Szenario μ = 1,25/σ = 3,
  n_eff = 90):** Zelle ≈ 0,79; 2 Kontexte ≈ 0,62; 6 ≈ 0,24;
  alle 12 ≈ 0,06; bei wahrem μ = 1,0 ≈ 50 % bei jedem n.
  Bindende Power-Simulation je Zelle: **NOT_RUN**.

## 2. Zahlen exakt (Design A, ohne Adjudikation)

Je Zelle: Modell-Einzel 312 × 3 = 936 + Modell-Retest 12 × 3
= 36 + Human-Karten 120 × 2 = 240 + Human-Paare 60 × 2 = 120
= **1.332 Urteile, davon 360 Human**. Adjudikation UNKNOWN
(Obergrenze 180/Zelle: 120 Karten- + 60 Paar-Konflikte).

| Umfang (beide Commander) | Zellen | Items/Commander | Urteile | davon Human | davon Modell |
|---|---:|---:|---:|---:|---:|
| Start B1: BR3 × 6P | 2 | 312 | 2.664 | 720 | 1.944 |
| Start B2 (empfohlen): BR3 × 6P + BR5 × 6P | 4 | 624 | 5.328 | 1.440 | 3.888* |
| BR3/BR4/BR5 × 6P kumulativ | 6 | 936 | 7.992 | 2.160 | 5.832 |
| **Volle Matrix BR3/BR4/BR5 × 5P/6P** | **12** | **1.872** | **15.984** | **4.320** | **11.664** |

\* abgeleitet: 972 Modell-Urteile/Zelle × 4. Volle Matrix
gesamt 3.744 verschiedene Oracle-IDs (12 × 312, abgeleitet);
je Modell-Rater 3.888 Urteile (324 × 12), je Human-Experte
2.160 (1.440 Karten + 720 Paare), Adjudikator UNKNOWN,
Obergrenze 2.160. Staffelung senkt nur den Anfangsaufwand,
nicht die Gesamtmenge und nicht den Claim (immer volle
12-Zellen-Tabelle; nicht gelaufene Zellen NOT_RUN/UNKNOWN).

Nicht vermischen: Die ältere Pilot-Vorbereitung rechnet für
BR3×6P/2 Commander 2.544/2.784 Urteile (inkl. Modell-Paare
360, Human 240/480 je nach 1-vs.-2-Prüfer) und Design B
1.506 Entscheidungseinheiten (2 Kontexte). Das sind andere
Designs/Abrechnungen — keine Addition zu den Zahlen oben.

**Rahmen-Arithmetik (der Blocker):** Volle Matrix braucht
1.872 disjunkte Items/Commander = **113,5 % der
TAM-Bezugsmenge 1.649** (223 Items mehr als der gesamte
Rahmen; Chulane 29,6 % von 6.329, rahmenarithmetisch
möglich). Δ≠0-Holdout-Bedarf 288/Commander (48 × 6) vs.
bekannte TAM-Δ≠0-Population 115 — schon BR3/BR4/BR5 × 6P
braucht 144 > 115. Unter der bisherigen Δ-Definition
(positive-only) ist `DELTA_NEG` 24/Zelle konstruktiv nicht
füllbar. Quoten werden nicht gesenkt, um es passend zu machen.

**Evidenzlage (Roh-N, kein `effective_n`, kein Tischbezug):**
TAM EDHREC/Archidekt BR3 769/61, BR4 209/24, **BR5 10/3
(evidenzleer, unter jeder Schwelle)**; Chulane BR3 763/269,
BR4 697/263, BR5 232/46 (`effective_n`/Join/Provenienz
offen; nur 376/6.329 = 5,94 % mit Bracket-Signal). **Keine
U-Kohorte trägt eine Tischgröße** (`pod_size = null` ⇒ nicht
`JOINED`) → 5P-Δ und sitz-unbekanntes 6P-Δ heute UNKNOWN,
kein Transfer, kein Diskont im Primärmodell. **Heute ist
keine der 12 Zellen ziehbar** (kein eigener BR4-/BR5-Rahmen,
Strategie/Snapshot/Rubrikwortlaut je Zelle UNKNOWN).

## 3. Was fehlt

### 3.1 Hans-Entscheide (vor Welle 0 / vor Freeze, mit Empfehlung der Quellen)

- [ ] **Matrix-Lesart:** A volle Matrix 12 Zellen als Ziel
  (Empfehlung) vs. B nur BR5×5P zusätzlich zu BR3×6P
  (4 Zellen) vs. C BR3/BR4/BR5×6P (6 Zellen, 5P raus).
- [ ] **Rahmen-Weg:** A Rahmen-Neubau je Bracket, bes. TAM BR5
  (Empfehlung; Ziel ≥ 1.872 geeignete disjunkte TAM-Items,
  exakte Größe UNKNOWN bis Welle 0) vs. B
  Karten-Wiederverwendung mit Kontaminationsdesign (v4-
  Methodenänderung, Folgen UNKNOWN) vs. C kleinerer
  Zellen-Umfang mit Power-Verlust (UNKNOWN bis simuliert).
- [ ] **Reihenfolge/Budget:** A Start B2 BR3×6P + BR5×6P
  (5.328/1.440, Empfehlung) vs. B Start B1 nur BR3×6P
  (2.664/720) vs. C alle ziehbaren Zellen in einem Durchgang
  (bis 15.984/4.320). Budget in Stunden/Euro bleibt UNKNOWN.
- [ ] **Sitz-unbekanntes U:** A strikt `pod_size = null` ⇒
  nicht `JOINED`, Beitrag `null` (Empfehlung Primärmodell)
  vs. B deklarierte Ausnahme in v4 (Transferannahme
  ungemessen, nur `-TRANSFER-SENS` oder offengelegte
  Primärmodell-Änderung).
- [ ] **Δ-Definition/`DELTA_NEG`:** A symmetrisches Δ (negativ
  nur mit Nichtauswahl-Nachweis, NEG-Population in Welle 0
  zählen, Quote 24/Zelle bleibt; Empfehlung) vs. B
  positive-only Δ (dann Holdout-Design in v4 offen ändern,
  neuer Power-Nachweis).
- [ ] **Strategie/Snapshot/Rubrik je Zelle:** A je Zelle
  Strategie id+version, Snapshot, 5P-/BR4-/BR5-Rubrikwortlaut
  in v4 frieren (Empfehlung) vs. B eine Strategie für alle
  Brackets unterstellen (vom Amendment verboten).
- [ ] **Design A vs. B:** Empfehlung A (24/48/120/120, Paare
  60, Retest 12, Gates G1–G7). Design B (Preflight + 48
  Blindpilot + 12 Anker + ≥ 48 Holdout) ist in den Umfängen
  superseded, formal aber Blocker: Mischen verboten; gilt B,
  ist das ein Amendment mit Sampler-Codeänderung + neuer
  Power-Rechnung, Zahlen in §2 gelten dann nicht
  (12-Zellen-Skalierung von B UNKNOWN).
- [ ] **Human 2 + Adjudicator vs. 1 Prüfer:** Empfehlung
  2 + Adjudicator (volle Matrix 4.320 Human + Konflikte
  UNKNOWN). 1-Prüfer-Variante (abgeleitet 2.160 Human-,
  13.824 Gesamt-Urteile volle Matrix) widerspricht v3, keine
  Konflikt-Erkennung — nur als neue Hauptversion mit
  offengelegtem Reliabilitätsverlust.
- [ ] **Blindpilot-FAIL-Option:** Holdout versiegelt lassen
  (Empfehlung) vs. diagnostisch entblinden + verbrauchen —
  Wahl vor Freeze.
- [ ] **Roster-Besetzung:** dieselben 3 Modell-Rater / dasselbe
  Expertenpaar für alle 12 Zellen oder Rotation; Personen,
  Modellversionen, Konditionen heute UNKNOWN.

### 3.2 Rater / Holdout (fehlt komplett)

- [ ] Roster eingefroren (nur Pseudonyme im Protokoll):
  exakt 3 Modell-Rater (Familie, exakte Version, Parameter,
  Prompt-/Instruktions-Hash, Sitzungsstruktur 1 Item/Sitzung,
  kein Retrieval, nicht an Auswahl/Δ-Gewichten beteiligt),
  2 Experten + Adjudicator (Qualifikationskriterium,
  Unabhängigkeit, Blindheits-Verpflichtung, Zellen/Rotation,
  Verfügbarkeit, Konfliktdefinition, Konditionen oder
  UNKNOWN), Custodian ≠ Paketbau ≠ Rater-Betrieb ≠ Analyse.
- [ ] Regel-/Methoden-Items + Antwortschlüssel versiegelt;
  Paket-Allowlist + Deny-Scan, Access-Log hash-verkettet,
  Seed-Commitments aktiv. Wechsel/Ausfall nach
  Bewertungsbeginn = HOLD, kein Ersatz.

### 3.3 Rahmen / Tooling (fehlt)

- [ ] Eigene Rahmen je Zelle (Herkunft, Datum, Hash, Eignung):
  TAM BR4/BR5 neu, Chulane BR4/BR5 abgrenzen; Rahmengröße je
  BR4-/BR5-Zelle heute UNKNOWN. TAM 1.649 / Chulane 6.329
  sind BR3-Bezugsmengen, keine BR4-/BR5-Universen.
- [ ] **Sampler-Lücke:** erzwingt hart BR3 × 6P — BR4, BR5, 5P,
  BR2 enden in `HoldError`. Anpassung auf 12 Kontexte +
  BR2-Ausschluss + synthetische Known-Positive-Tests je neuer
  Zelle ist Voraussetzung, kein Pooling-Workaround.
- [ ] **Harness-Lücken:** Paar-Gates und G6 nicht gebaut
  (NOT_BUILT/UNKNOWN), E7-±20-%-Gewichtssensitivität,
  Paar-Konkordanz, BH-Familie offen; Median-Differenz-
  Definition (B1 G2 vs. Pilot-Final) vor Freeze klären;
  Paare-Partition-Widerspruch (Holdout vs. Kalibrierung)
  klären.
- [ ] **Validator-Lücken:** Config-Form flach vs.
  verschachteltes Freeze-JSON (Hash nicht vergleichbar),
  Transfer-Sensitivität nicht implementiert (solche Läufe
  nicht als `-TRANSFER-SENS` berichten), B1↔B2-Reconciliation
  offen.
- [ ] Scope-Amendment ist **nicht aktiviert**: Aktivierung nur
  eingearbeitet in neue Hauptversion **v4.0.0** (12 Kontext-IDs
  `<commander>|BR<3|4|5>|<5|6>P|<strategy>@<version>`) nach
  Fresh-Eye-Review ohne offene P1 + Hans-Go. Vorher: keine
  Ziehung, kein Urteil.

## 4. Konkrete nächste Schritte nach Freeze-Merge #2336

Reihenfolge ist Gate-Logik, kein Kalender (einzige harte
Zeitbedingung: Retest ≥ 24 h). Jeder Schritt je Zelle
getrennt; ein PASS lizenziert keine Aussage über andere Zellen.

1. [ ] **Merge verifizieren, nicht unterstellen:** Was enthält
   #2336 tatsächlich — v4.0.0 mit Scope-Amendment (12 Kontexte,
   BR2 raus), Entscheide aus §3.1 eingearbeitet, Widersprüche
   (Design A/B, Paare-Partition, Median-Differenz) entschieden?
   CI grün auf dem exakten Freeze-Head (quality + security +
   infrastructure, soweit für den PR-Typ anwendbar)?
   Fresh-Eye-Review ohne offene P1? Eingaben versioniert +
   Hash? Fehlt etwas: zurück in §3, kein Start.
2. [ ] **Tooling auf 12 Kontexte ziehen:** Sampler/Validator/
   Harness anpassen (BR4/BR5/5P, BR2-Ausschluss), Lücken aus
   §3.3 schließen oder ausdrücklich als UNKNOWN berichten,
   synthetische Known-Positive-Tests je neuer Zelle,
   Auswerteskripte versioniert + Hash, an synthetischen Daten
   inkl. Grenzfälle geprüft. Synthetisch grün ≠ Beleg für
   echte Daten.
3. [ ] **Welle 0 für alle 12 Zellen (keine Urteile):** Rahmen
   je Zelle bauen/zählen + Hash; Δ-Klassen-Aggregate
   (bestimmbar/Δ≠0/POS/NEG/ZERO/UNKNOWN) gegen Quoten
   30/42/24/24 und MAE-Floor (`n_c ≥ 72`, Δ≠0 ≥ 36);
   `effective_n`-Machbarkeit je U-Kohorte (U nur
   `effective_n ≥ 100`; P ≥ 300 Spiele/Arm; Q ≥ 2 unabhängige
   quellenexakte Quellen), exakter Oracle-ID-Join statt
   Namens-Matching; Strategie/Snapshot/Rubrikwortlaut je
   Zelle benannt; Power-Simulation mit zelleneigener
   Δ-Verteilung (bisher NOT_RUN) — oder Zelle ausdrücklich
   als nicht entscheidungsfähig/UNKNOWN berichten.
   Ergebnis je Zelle: **ziehbar / HOLD / UNKNOWN mit Grund**
   in der vollen 12-Kontexte-Tabelle.
4. [ ] **Gemeinsamer Ziehungsplan aller 12 Kontexte vor dem
   ersten Urteil** (Disjunktheit, Reservierung, Ersatzlisten,
   Seed-Commitments, Reproduktionsprüfung mit bitidentischem
   Ergebnis-Hash, Holdout-Versiegelung, Custodian ≠ Analyse).
   Wer zuerst nur BR3×6P zieht, verbrennt Karten für die
   übrigen Zellen — Ausführung danach gestaffelt möglich,
   Claim nicht.
5. [ ] **Roster einfrieren** (§3.2) + HOLD-/Abbruch-Kriterien
   bestätigen (Blindheitsbruch, Holdout berührt,
   Hash-Abweichung, nicht reproduzierbare Ziehung, lückenhafte
   Provenienz, Modellwechsel ohne Amendment, Kontext-Mismatch,
   offene Regel-Adjudikation; kein stiller Neustart).
   Zeit/Kosten weiter UNKNOWN oder mit belegten Faktoren
   ersetzt.
6. [ ] **Hans-Go für genau die zu startenden Zellen** und
   dieses Design einholen. Ohne Go kein Start, auch bei
   grüner CI. Empfehlung der Quellen: Startwelle B2
   (BR3×6P + BR5×6P, beide Commander; 1.248 Items gesamt,
   5.328 Urteile, 1.440 Human) — TAM BR5 dabei voraussichtlich
   UNKNOWN/HOLD, ehrlich sichtbar statt übersprungen; kein
   5P-Claim, bevor `pod_size`-Protokollfrage und 5P-Rubrik
   geschlossen sind.
7. [ ] **Erst dann ziehen + bewerten, je Zelle getrennt:**
   Regel 24 (Stopp-Gate G6: 0 materielle
   Regel-Falschaussagen; FAIL → frische Items, verbrannte nie
   wieder) → Methode 48 → Kalibrierung 120 → Retest exakt 12
   (≥ 24 h) + Paare 60 + Human-Holdout blind/versiegelt →
   einmalige Entblindung → Gates G1–G7 + MAE je Zelle,
   volle 12-Zellen-Tabelle (PASS/FAIL/UNKNOWN/NOT_RUN je Gate
   mit Zähler/Nenner), gepoolte Werte nur deskriptiv
   etikettiert.
8. [ ] **Claims diszipliniert:** Zellen-Claim nur bei eigenem
   vollständigem PASS; Bracket-/Tischgrößen-Claim nur, wenn
   alle zugehörigen Zellen bestanden haben; Pilot-Scope-Claim
   nur bei allen 12. Auch bei 12/12 PASS bleibt **Produktion
   BLOCKED** bis zur gesonderten ausdrücklichen Hans-Freigabe;
   Applied Run nur reproduzierbar mit Generator, Eingaben,
   Hashes, Freeze-/Config-Version; H/Δ/G getrennt,
   `BLIND_ONLY` ehrlich statt G = H.

**Kurzfassung:** Steht: Design A, Gates, Blindheit, synthetisch
grünes Tooling für BR3×6P. Fehlt: Hans-Entscheide (§3.1),
Roster (§3.2), Rahmen je Zelle + Tooling für 11 von 12 Zellen
(§3.3), Welle 0. Volle Matrix = 15.984 Urteile / 4.320 Human,
TAM-Rahmen 113,5 % (heute unziehbar), TAM BR5 evidenzleer
(10/3), alle 5P-Δ UNKNOWN. Nächster Schritt nach #2336:
Merge-Inhalt/CI verifizieren → Tooling → Welle 0 alle 12 →
gemeinsamer Ziehungsplan → Roster → Hans-Go je Zelle.
Pilot NOT_RUN, Produktion BLOCKED.

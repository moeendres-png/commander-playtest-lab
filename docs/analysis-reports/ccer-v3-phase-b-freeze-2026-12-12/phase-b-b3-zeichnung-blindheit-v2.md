# CCER Phase B — B3 v2: Stichproben-/Blindheits-Tooling (24/48/120/120/60/≥12)

**Status:** Spezifikation + implementiertes Tooling, synthetisch
getestet (`b3-tooling/`, 40 Tests, s. `phase-b-b3-testlauf-v2.md`).
**Keine echte Ziehung, keine Piloturteile, keine Produktion —
Produktion BLOCKED, Gate NOT_RUN.** Echte Ziehung erst nach
geschlossenem Freeze B0–B4 und Klärung des Konflikts in §0.

**Auftragsumfänge je Commander:** 24 Regelkontrollen, 48
Methodenpilot, 120 Kalibrierung, 120 versiegeltes Holdout,
60 Paare, ≥ 12 Retest. Disjunkte Splits **inkl. Cross-Commander**
(die 815 Oracle-Überschneidungen werden höchstens einmal gezogen).

**Herkunftsdisziplin:** Vertragswerte (Auftrag/Claim-Check
2026-12-12 20:46 CET), nachgerechnete Arithmetik,
**Setzungsvorschläge** (vor Freeze zu entscheiden) oder **UNKNOWN**.
NOT_RUN ≠ PASS, UNKNOWN ≠ PASS. Fail-closed: jede Verletzung ist
HOLD, nie stiller Fallback, nie Seed-Wechsel, nie Quoten-Auffüllung
aus einer anderen Zelle.

---

## 0. Freeze-Konflikt — vor jeder echten Ziehung zu entscheiden (BLOCKER)

Im Verzeichnis stehen zwei unvereinbare Umfangsdesigns:

| Design | Umfänge je Commander | Quelle |
|---|---|---|
| **A (diese Lane)** | 24 / 48 / **120 Kalibrierung / 120 Holdout** / 60 Paare / ≥ 12 Retest | Auftrag, `phase-b-claim-check-2039.md` §3 (B3 frei), `phase-b-pilot-vorregistrierung.md` §1 |
| B | Preflight + 48 Blindpilot + 12 Anker + ≥ 48 Holdout, nur 6P | `phase-b-pilot-final.md` („frühere Umfangslogik … ersetzt, darf nicht vermischt werden"), `phase-b-b3-tooling.md`, `phase-b-b4-statistik.md` |

Diese Lane implementiert **A** (Auftragszahlen). Das Tooling
erzwingt A hart: abweichende `stage_sizes`/`pairs_n` in der Config
sind ein HOLD, kein Parameter (Test
`test_stage_size_change_rejected`). Gilt am Ende B, ist das ein
Amendment mit Code-Änderung und neuer Power-Rechnung — **kein
Mischen** (z. B. 120er-Holdout mit 48er-Gates). Bis zur
Freeze-Entscheidung ist jede echte Ziehung blockiert; die
synthetischen Tests sind von der Entscheidung unberührt, weil sie
keine echten Items berühren.

Zweiter offener Punkt derselben Art: Human-Holdout-Umfang.
Vorregistrierung: 1 Human (H1) × 120 je Commander;
Claim-Check: 2 Human-Experts + Adjudicator. Das Tooling ist
davon unberührt (Pakete/Reihenfolgen je Prüfer-Pseudonym), aber
Freeze muss eine Variante festlegen (Power-/Kostenfolge:
240 vs. 480 Human-Urteile + Konfliktfälle UNKNOWN).

## 1. Kontexte und die 5 Sitze

Kontextschlüssel jedes Artefakts:
`(commander, bracket, pod_size, strategy_id@version, snapshot_id)`.
`pod_size ∈ {4,5,6,7,8}`, sonst HOLD. Keine Poolung, keine
Interpolation, kein Transfer zwischen Sitzen/Brackets/Strategien.

Die Umfänge gelten **je Commander in einem eingefrorenen
Referenzkontext** (Setzungsvorschlag: 6P, B1-Methodenfreeze §4).
Die anderen vier Sitze sind damit **nicht validiert (UNKNOWN)** —
das Tooling listet exakt die gezogenen Kontexte und etikettiert
nichts darüber hinaus als abgedeckt.

Warum „24/48/120/120 je Commander **und je Sitz**" mit globaler
Disjunktheit nicht geht (Arithmetik, Rahmengrößen Phase A:
TAM 1.649, Chulane 6.329, Überschneidung 815, Union 7.163):

```text
5 Sitze × 312 Items = 1.560 je Commander
TAM:     1.560 / 1.649 = 94,6 % des gesamten Rahmens
Chulane: 1.560 / 6.329 = 24,6 %
beide, global disjunkt: 3.120 verschiedene Oracle-IDs
```

Für TAM blieben 89 Karten Reserve für Ersatzlisten, verbrannte
Items und Schicht-/Δ-Quoten; die Δ≠0-Population (115 Karten,
§4.3) müsste fünf Holdouts speisen. Das ist keine Stichprobe
mehr, sondern eine Fast-Vollerhebung ohne Ersatzbasis.
Optionen, vor Freeze zu wählen (Empfehlung: A):

- **A:** Referenzsitz-Pilot (6P) je Commander; 4P/5P/7P/8P
  ausdrücklich UNKNOWN, je eigener Pilot oder unvalidiert.
- **B:** Reduziertes Design je Sitz per Amendment (kleinere
  Stufen, eigene Power-Rechnung, Disjunktheit je Sitz neu
  definieren — Karten-Wiederverwendung über Sitze hinweg wäre
  eine andere, offen zu legende Kontaminationsentscheidung).
- **C:** Vollerhebung je Sitz als Produktionsentscheidung —
  nicht Pilot, nicht diese Lane, Produktion BLOCKED.

## 2. Eingaben und Rollentrennung

Sampler-Eingabe ist eine **Allowlist** je Karte, mehr sieht das
Tooling nie (Test `test_sampler_never_sees_delta_value`):

```text
oracle_id, card_digest, primary_role, flags{weak,new,rare_mechanic},
delta_class ∈ {DELTA_UNKNOWN, DELTA_ZERO, DELTA_POS, DELTA_NEG}
```

Kein Δ-Wert, kein H, keine Usage, keine Preise, kein Besitz.
`delta_class` fehlt/ungültig = HOLD (`DELTA_UNKNOWN` ist ein Wert,
fehlende Klassifikation ein Fehler). Doppelte `oracle_id` in einem
Kontext = HOLD; dieselbe ID in beiden Kontexten ist der
815er-Overlap-Pool und erlaubt — gezogen wird sie höchstens einmal.

| Rolle | Sieht | Sieht nie |
|---|---|---|
| Sampler/Verwahrung | Rahmen (Allowlist), Seed-Geheimnis, Listen | Bewertungen, Δ-Werte, H |
| Paketbau | gezogene IDs, Regelfakten, Rubrik | Schicht/Δ-Klasse, Stufenzugehörigkeit |
| Rater-Betrieb | Pakete, Rohantworten | Listen, Δ/H, fremde Urteile |
| Analyse | Kalibrierung offen; Holdout erst nach Entblindung | Holdout vorher |

Verwahrung ≠ Analyse ist nicht verhandelbar. Jede Übergabe ist
eine gehashte Datei; Hash-Abweichung gegen das Freeze-Protokoll
= HOLD, auch bei „nur Formatierung".

## 3. Disjunktheit inkl. der 815 Überschneidungen

- Je Commander: Regel (24) + Methode (48) + Kalibrierung (120) +
  Holdout (120) = **312 verschiedene Items**; Paare (60) sind eine
  Partition der Kalibrierung, Retest (≥ 12) eine Teilmenge der
  Kalibrierung — keine neuen Items.
- **Global:** über beide Commander 624 verschiedene Oracle-IDs.
  Eine der 815 Überschneidungs-Karten kann in höchstens einer
  Stufe eines Commanders vorkommen. Das ist strenger als die
  Vorregistrierung (dort unabhängige Ziehung je Commander
  erlaubt) und folgt dem Claim-Check („disjunkte Oracle-IDs
  inkl. Cross-Commander"). Vorteil: kein Rater-Gedächtnis über
  Commander hinweg, keine doppelte Verwendung desselben Items
  als Kalibrierung hier und Holdout dort. Preis: §3.1.
- Verbrannte Items (Regel-FAIL-Items, Methodenpilot, entblindetes
  Holdout, Blindheitsvorfall) stehen im Exklusions-Satz
  (`burned_oracle_ids`) und werden nie wieder gezogen
  (Test `test_burned_ids_never_drawn`).
- Ziehungsreihenfolge: **Holdout → Kalibrierung → Methode →
  Regel** (Holdout wird zuerst versiegelt und kann von späteren
  Stufen nicht ausgehöhlt werden); Commander-Reihenfolge aus der
  Config, Setzungsvorschlag **TAM zuerst** (kleinerer Rahmen,
  knappe Δ≠0-Population zuerst sichern).

### 3.1 Ehrlicher Preis der globalen Disjunktheit

Sequenzielles Ziehen verzerrt die Zusammensetzung des zweiten
Commanders weg vom Overlap-Pool. Erwartungswerte (Arithmetik):
TAM zieht im Mittel 312·815/1.649 ≈ 154 Overlap-Karten; für
Chulane bleiben ≈ 661 Overlap-Karten in einem Rahmen von
≈ 6.177, erwartete Overlap-Karten in seiner Stichprobe
≈ 33 statt ≈ 40 bei unabhängiger Ziehung. Die Stichprobe ist
damit nicht mehr rahmenrepräsentativ für Chulane (und umgekehrt
bei anderer Reihenfolge). Konsequenzen, vorregistriert:

1. Einschlusswahrscheinlichkeiten je Zelle
   (`quota / verfügbare Zellbesetzung zum Ziehungszeitpunkt`)
   werden in den versiegelten Ziehungsdaten gespeichert.
2. Populationsgewichtung nach Primärschicht und
   Ausschluss-Sensitivität der Overlap-Items sind Pflicht-
   Sensitivitäten (Vorregistrierung §7.5), keine Auswahl des
   günstigeren Werts.
3. Der Primär-Estimand bleibt der ungewichtete Mittelwert über
   die gezogene Holdout-Stichprobe je Commander; wer den
   Rahmen-Mittelwert will, braucht ein Amendment vor der Ziehung.

Alternative (nicht implementiert, Freeze-Option): Overlap-Pool
vorab quotiert aufteilen (z. B. rahmenanteilig ≈ 154/40). Das
macht die Verzerrung explizit statt sequenziell, ändert aber
ebenfalls Einschlusswahrscheinlichkeiten und braucht dieselbe
Gewichtungs-Sensitivität. Sequenziell TAM-zuerst ist einfacher
und schützt die knappe TAM-Seite; die Verzerrung ist oben
quantifiziert statt versteckt.

## 4. Schichtung und Quoten

### 4.1 Primärrolle (Partition, genau eine je Karte)

Länder, Ramp, Schutz, Removal, Engines, Finisher, Übrige
(Restschicht, damit der Rahmen vollständig ist). Zuordnungsregel
+ Version + Hash sind Freeze-Eingabe; das Tooling erfindet keine
Zuordnung. Allokation je Stufe (außer Holdout, §4.3):
Mindestbesetzung je benannter Rolle zuerst (Vorschlag Regel ≥ 2,
Methode ≥ 4, Kalibrierung ≥ 8), Rest proportional zur
Rahmenbesetzung, Largest-Remainder, Tie-Break Zell-ID
aufsteigend, Kappung an der Zellbesetzung mit Umverteilung.
Summe exakt n oder HOLD (Tests `TestAllocation`).

### 4.2 Querschnitts-Flags (schwache / neue Karten, seltene Mechaniken)

Definitionen (Prädikat + Version + Hash je Flag) sind
Freeze-Eingabe und hier **UNKNOWN** — das Tooling erhält nur
Booleans. „Schwach" darf nicht aus H/Usage abgeleitet werden,
die der Sampler nicht sehen darf; falls doch H-basiert, ist das
eine Selektion auf H und offen zu legen (Vorregistrierung §2.1).
Mindestquoten (Setzungsvorschlag = Vorregistrierung §2.2):

| Stufe | schwach | neu | selten |
|---|---:|---:|---:|
| Regel (24) | ≥ 4 | ≥ 3 | ≥ 3 |
| Methode (48) | ≥ 8 | ≥ 6 | ≥ 6 |
| Kalibrierung (120) | ≥ 20 | ≥ 15 | ≥ 15 |
| Holdout (120) | ≥ 20 | ≥ 15 | ≥ 15 |

Reparatur deterministisch und nur **innerhalb derselben Zelle**:
rangniedrigste gezogene Nicht-Flag-Karte gegen ranghöchste
nicht gezogene Flag-Karte derselben Zelle, Flag-Reihenfolge
eingefroren (weak → new → rare), bereits erfüllte Quoten bleiben
erhalten, jeder Tausch protokolliert (`flag_repairs`). Kein
Tausch möglich = HOLD mit Ist/Soll, keine Quotenlockerung
(Test `test_infeasible_flag_quota_holds`).

### 4.3 Holdout: Δ-Klassen-Substratifizierung

Zellen = Primärrolle × Δ-Klasse; **Δ-Klassen-Gesamtzahlen exakt**
aus der Config, Rollenverteilung innerhalb jeder Δ-Klasse
proportional, Rollen-Mindestbesetzung (Vorschlag ≥ 8 je
benannter Rolle) als HOLD-Prüfung. Kein Epsilon:
`DELTA_ZERO` heißt Δ exakt 0 (gemessene Null), `DELTA_UNKNOWN`
heißt kein beitragender Kanal — nie zusammenlegen, nie
UNKNOWN als 0 lesen. Klassifikation auf dem vollpräzisen
Δ-Wert stromaufwärts; Sampler sieht nur die Klasse.

Warum quotieren: Der MAE-Mehrwert kann nur auf Δ≠0-Karten von
0 verschieden sein. Rahmenanteile (Phase A, nachgerechnet):
TAM Δ≠0 115/1.649 = 7,0 %, Chulane 1.028/6.329 = 16,2 %.
Zufalls-Holdout 120 enthielte erwartungsgemäß ≈ 8 (TAM) bzw.
≈ 19 (Chulane) Δ≠0-Karten — für das Mehrwert-Kriterium
absehbar zu wenig (`phase-b-b3-powerplanung-v2.md`).

Setzungsvorschlag Δ-Gesamtzahlen je Commander (Summe 120,
identisch für beide Commander für vergleichbare Zusammensetzung):

| Klasse | Vorschlag | Begründung |
|---|---:|---|
| DELTA_UNKNOWN | 30 | Abdeckung ehrlich sichtbar, verdünnte Sensitivität rechenbar |
| DELTA_ZERO | 42 | gemessene Nullen in der Primärpopulation |
| DELTA_POS | 24 | Vorzeichen-Balance |
| DELTA_NEG | 24 | Vorzeichen-Balance |
| **bestimmbar** | **90/120** | effektives n der Primärpopulation |
| **Δ≠0** | **48/120** | 53 % der bestimmbaren Karten informativ |

Machbarkeit ist **UNKNOWN**, bis die Δ-Klassen-Zählung am
eingefrorenen Rahmen vorliegt (v. a. POS/NEG-Split der 115
TAM-Karten). Freeze-Prozedur: Zellbesetzungen (Rolle × Δ-Klasse)
als Aggregat veröffentlichen — das sind keine Urteile und kein
Outcome-Peeking —, Quoten gegen Besetzung prüfen (Vorschlag:
jede Δ-Klasse ≤ 50 % ihres TAM-Pools, damit Ersatzlisten und
übrige Stufen nicht leerlaufen; 24 POS braucht ≥ 48 POS im
Rahmen), sonst Quote per Amendment senken oder Pilot als nicht
entscheidungsfähig berichten. Das Tooling füllt eine Δ-Quote
nie mit einer anderen Klasse auf (Test
`test_infeasible_delta_quota_holds_no_filling`).

Ehrliche Kehrseite: Δ-Anreicherung verschiebt die
Holdout-Zusammensetzung gegenüber Rahmen und Kalibrierung.
Der Primär-Estimand ist der Mehrwert auf dieser angereicherten,
Δ-bestimmbaren Population — so zu berichten, ergänzt um
populationsgewichtete und verdünnte (UNKNOWN als 0,
gekennzeichnet) Sensitivitäten. Kalibrierung wird **nicht**
Δ-quotiert (ihre Gates prüfen Rater-Verlässlichkeit, nicht Δ);
ihre Δ-Zusammensetzung wird versiegelt mitprotokolliert, und
ICC-Vergleiche Kalibrierung vs. Holdout sind wegen der
unterschiedlichen Zusammensetzung nur deskriptiv.

### 4.4 Paare und Retest

- **60 Paare** = Partition der 120 Kalibrierungs-Items,
  Paarung innerhalb derselben Primärrolle nach Hash-Rang,
  Restpaarung schichtübergreifend deterministisch, protokolliert.
  A/B-Position je Paar und Rater per Hash randomisiert.
  Gleichstand ist Tie, nie halber Treffer. Paare berühren das
  Holdout nicht.
- **Retest:** exakte Zahl in der Config, ≥ 12 (Vorschlag 12),
  stratifizierte Teilmenge der Kalibrierung (≥ 1 je benannter
  Rolle), Liste bis zur Retest-Welle versiegelt, neue
  `item_id`s, neue Reihenfolge, Abstand ≥ 24 h (Zeitstempel-
  Prüfung in der Erhebung; kürzer = ungültig, kein „knapp genug").

## 5. Seed, Hash-Rang, Ersatzlisten, Hashes

```text
stage_seed = HMAC-SHA256(custodian_secret,
               "ccer-b3/v2" | frame_hash | contract_hash | context_key | stage)
rank_key   = HMAC-SHA256(stage_seed,
               "ccer-b3/v2" | context_key | stage | cell_id | oracle_id)
             aufsteigend, Tie-Break oracle_id aufsteigend
```

- **Versiegelungs-Konflikt gelöst wie in `phase-b-b3-tooling.md`
  §3.2 Variante A:** Rein öffentlich ableitbarer Seed
  (Rahmen+Vertrag) machte die Holdout-Liste für jeden mit
  Rahmenzugriff reproduzierbar. Deshalb Custodian-Geheimnis
  (≥ 16 Byte, sonst HOLD) als HMAC-Schlüssel; im
  Freeze-Protokoll stehen nur Commitments `SHA256(stage_seed)`
  je Kontext/Stufe. Bei Entblindung wird der Holdout-Seed
  offengelegt und die Ziehung öffentlich reproduziert.
- Domain-Separation je Stufe/Kontext/Zelle: dieselbe Karte hat
  in zwei Stufen unabhängige Ränge. Reihenfolgen je Rater über
  `order`-Seed mit Rater-Pseudonym; Paar-Position, Retest- und
  Paarungs-Ränge eigene Domains.
- **Ersatzlisten:** je Zelle die verbleibenden Karten in
  eingefrorener Rangfolge, nach Abschluss aller Ziehungen gegen
  alles Gezogene/Verbrannte beider Commander bereinigt (ein
  Ersatz darf nie ein anderswo verwendetes Item wiederbeleben;
  Test `test_replacement_lists_disjoint_from_everything_drawn`).
  Vollständig, keine Längenwahl.
- **Ersatz nur vor der ersten Bewertung der Stufe**, nur aus
  derselben Zelle, nur mit Grundcode, protokolliert, Listen-Hash
  neu committet. Nach Bewertungsbeginn: fehlender Wert, keine
  Imputation (> 5 % fehlend = HOLD). Ersatzliste erschöpft =
  HOLD. (Tests `TestReplacement`.)
- **Hashes:** SHA-256 über kanonisches JSON (Schlüssel sortiert,
  `separators=(",",":")`, UTF-8). Rahmen-Hash über sortierte
  Zeilen `(context, oracle_id, card_digest, role, flags,
  delta_class)` — unabhängig von Eingabe-Reihenfolge und
  Zeitstempeln. Listen-Hash je Stufe/Kontext inkl. Zellen und
  Ersatzlisten; Ergebnis-Hash über das Gesamtergebnis.
  Reproduktionsprüfung: zweiter Lauf, gleiche Eingaben ⇒
  bitidentischer Ergebnis-Hash (Test + CLI-Doppellauf im
  Testlauf-Bericht). Seed-/Rahmenänderung ⇒ andere Liste
  (Tests). **Kein Seed-Shopping:** committeter Seed wird nie
  ersetzt; Seedwechsel = Amendment und macht erhobene
  Bewertungen für die neue Stichprobe wertlos.
- Determinismus: kein Einfluss von Dict-Reihenfolge, Locale,
  Zeitzone, `PYTHONHASHSEED`, Wanduhr (Zeitstempel nur in
  Protokollen, nie in Rangschlüsseln).

## 6. Blindheit: Pakete, Sitzungen, Prüfung

Rater sehen ausschließlich: pseudonyme `item_id`, Commander,
eingefrorenen Kontext (Bracket, Sitz, Strategie),
Karten-Regelfakten (Name, Manakosten, Typ, Oracle-Text,
Stärke/Widerstand), Rubrik mit Ankern, Formular (K1/K2/K4
0–100, K3 −40…+40, holistisch 0–100 ganzzahlig, Begründung,
`null` + Grundcode). Niemals: Usage, Preise, Besitz, Altwerte
(H/Bänder/Ratings), Δ-Wert **oder** Δ-Klasse, Guides,
Simulationen, fremde Urteile, Stufen-/Schicht-/Zellzugehörigkeit,
Gate-Schwellen im Detail, Paarungs-/Ersatz-/Retest-Status,
`oracle_id`, Rang-/Seed-Information.

Erzwingung im Tooling (fail-closed, Tests `TestBlinding`):

1. **Schema-Allowlist** `validate_package`: unbekannte/zusätzliche
   Felder brechen den Bau ab; Pflichtfelder fehlen = HOLD.
2. **Deny-Scan** der strukturellen Felder gegen eingefrorene
   Musterliste (usage/price/delta/holdout/calibration/retest/
   replacement/oracle_id/seed/…); Treffer = Bauabbruch + HOLD,
   auch bei vermutetem Fehlalarm. Kartenname/Oracle-Text sind
   erlaubte Regelfakten und werden nicht gescannt — die
   Restleckage über Trainingswissen ist ehrlich zu berichten,
   nicht wegzubehaupten; Gegenmittel Begründungsprüfung (3).
3. **Pseudonyme IDs:**
   `item_id = HMAC-SHA256(secret, domain|context|"item"|stage|oracle_id)[:16]`.
   Keine laufenden Nummern, keine Stufen-Präfixe; Retest-Items
   erhalten neue IDs. Zuordnung versiegelt bei der Verwahrung.
4. **Begründungsprüfung:** maschinelle Vorprüfung auf Verweise
   auf verbotene Informationen (Prüf-, nicht Fail-Kriterium),
   Treffer → menschliche Adjudikation; bestätigter Verweis =
   Blindheitsvorfall, HOLD-Prüfung. Materielle
   Regel-Falschaussagen adjudiziert zählen (Ziel 0; offen =
   UNKNOWN, nicht 0).

Sitzungen: ein Item pro Sitzung/Kontext, kein Verlauf, keine
Rückmeldung, kein Retrieval/Werkzeug/Browsing;
Sitzungskonfiguration (Prompt-Hash, Modellversion,
Generierungsparameter, Werkzeug-Flags = aus) eingefroren und je
Bewertung protokolliert; ist Isolation technisch nicht
umsetzbar, wird die tatsächliche Struktur vor Freeze
protokolliert. Kalibrierung + Holdout werden für die
Modell-Rater **vermischt** in einer Welle bewertet
(Stufenzugehörigkeit unsichtbar), Holdout-Rohdaten sofort
versiegelt; Regelkontrollen und Methodenpilot laufen davor als
eigene Wellen (Stopp-Gates). Format-Retry: höchstens einmal bei
reinem Schema-Fehler, bitidentisches Paket, keine
Inhalts-Rückmeldung; zweiter Fehler = fehlender Wert.
Provenienz je Bewertung vollständig oder sie zählt in keinem
Gate: Rater-Pseudonym, Familie/Version, Prompt-Hash,
Paket-ID/Hash, `item_id`, Kontext, Zeitstempel,
Rohantwort-Hash, Sitzungskonfiguration, Werkzeugzugriffe
(erwartet: keine). Rater-Set: ≥ 3 Modell-Rater, ≥ 2 Familien
(3 angestrebt), exakte Versionen eingefroren; Wechsel mitten im
Pilot = Amendment. Human-Prüfer: dieselben Pakete über eigenen
Kanal, ohne H/Δ/G und ohne Identität des jeweils anderen;
Adjudikator sieht nur das Konflikt-Item.

## 7. Versiegelung, Access-Log, Zustandsautomat

Versiegelt: Holdout-Listen/-Rohdaten, Δ-Werte (Klassen nur beim
Sampler), Seed-Geheimnis, `item_id`-Zuordnung, Schicht-/
Zellzugehörigkeit, Ersatzlisten, Regel-Checkpoints/
Antwortschlüssel. Öffentlich im Freeze-Protokoll nur
Hash-Commitments.

Access-Log append-only und hash-verkettet
(`log_hash_i = SHA256(log_hash_{i-1} | Eintrag)`), jeder Zugriff
mit Rolle/Zeitpunkt/Artefakt-Hash/Zweck; Kettenbruch = HOLD
(Test mit Manipulation). Zustandsautomat im Tooling erzwungen:

```text
FREEZE_OPEN → FREEZE_CLOSED → RULE → METHOD → MAIN_WAVE
  → RETEST_PAIRS → HUMAN_HOLDOUT → BLIND_EVAL_FIXED
  → UNBLINDED (einmalig) → HOLDOUT_EVAL
jeder Zustand → HOLD → nur per protokollierter Entscheidung zurück
             → ABORT
```

Entblindung nur aus `BLIND_EVAL_FIXED` (Kalibrierungs-Auswertung
fixiert, Skripte synthetisch geprüft, Hashes verifiziert),
einmalig, protokolliert; danach ist das Holdout für jede
weitere Erhebung verbrannt, kein Rückfluss in Gewichte/Prompts/
Auswahl. Kalibrierungs-FAIL-Option (Holdout versiegelt lassen
vs. diagnostisch entblinden und verbrauchen) vor Freeze wählen,
Empfehlung: versiegelt lassen (Vorregistrierung §4.5).

## 8. HOLD-Auslöser (fail-closed, alle im Tooling scharf)

Hash-Abweichung gegen Freeze-Protokoll · Ziehung nicht
reproduzierbar · Seed-Zugriff außerhalb der Verwahrung ·
Quote/Zelle nicht besetzbar, Ersatzliste erschöpft,
Flag-Reparatur unmöglich (je mit Ist/Soll) ·
Disjunktheitsverletzung inkl. Cross-Commander, doppelte
`oracle_id`, verbranntes Item gezogen · Kontext-Mismatch,
`pod_size ∉ 4–8`, nicht gelisteter Sitz als „abgedeckt"
behauptet · Sampler-Eingabe außerhalb der Allowlist
(Δ-Wert/H/Usage im Rahmen) · Δ-Klasse fehlt ·
Paket-Allowlist-/Deny-Scan-Treffer, uncommittetes Paket ·
Provenienz unvollständig, Modellversion ohne Amendment
gewechselt, Werkzeugzugriff · Retest-Abstand < 24 h, fehlende
holistische Urteile > 5 % je Stufe/Commander oder Rater ·
Access-Log-Lücke, Holdout-Zugriff vor Entblindung,
Blindheitsverdacht aus Begründungsprüfung · Umfänge abweichend
von 24/48/120/120/60/≥12 ohne Amendment.

## 9. Freeze-Checkliste B3 (alles vor der ersten Bewertung)

- [ ] **Design A vs. B entschieden** (§0) und protokolliert;
      Human-Holdout-Variante (1 vs. 2 Prüfer + Adjudikator).
- [ ] Referenzkontext je Commander benannt (Bracket × Sitz ×
      Strategie × Snapshot); übrige Sitze als UNKNOWN erklärt
      oder Option B/C per Amendment.
- [ ] Rahmen eingefroren: Quelle/Stand/Kriterien, Oracle-IDs,
      `card_digest`, Primärrollen-Regel, Flag-Definitionen,
      Δ-Klassen aus eingefrorener Δ-Tabelle; Rahmen-Hash +
      Zellbesetzungen (Rolle, Rolle × Δ-Klasse, Flags) als
      Aggregat protokolliert; Overlap-Zählung am echten Rahmen
      nachgezählt (815 ist arithmetisch exakt, empirisch am
      eingefrorenen Rahmen zu verifizieren).
- [ ] Quoten eingefroren: Rollen-Minima, Flag-Quoten,
      Δ-Gesamtzahlen inkl. Machbarkeitsprüfung §4.3,
      Retest-Zahl exakt (≥ 12), Commander-Ziehungsreihenfolge.
- [ ] Seed-Verfahren §5, Custodian benannt (≠ Analyse),
      Commitments im Protokoll, Reproduktionsprüfung bestanden,
      Ersatzregeln + Grundcodes eingefroren.
- [ ] Rater-Set, Prompt-/Rubrik-Hash, Paket-Feldliste, Formular/
      Grundcodes, Sitzungsstruktur, Retry-Regel eingefroren;
      Paket-Hashes committet.
- [ ] Regel-Checkpoints versiegelt, Materialitäts-Definition,
      Adjudikationsverfahren; Human-Prüfer-Pseudonyme.
- [ ] Versiegelung/Access-Log/Zustandsautomat aktiv,
      Kalibrierungs-FAIL-Option gewählt, Entblindungsregel.
- [ ] Power-Planung (`phase-b-b3-powerplanung-v2.md`) zur
      Kenntnis genommen; bindende Freeze-Power-Simulation mit
      B0–B2-Δ-Verteilung durchgeführt oder Pilot ausdrücklich
      als nicht entscheidungsfähig berichtet.
- [ ] Tooling-Tests grün am eingefrorenen Skript-Hash
      (`b3-tooling/`, Testlauf-Bericht), HOLD-Auslöser §8 scharf.

Erst dann darf gezogen und bewertet werden. Bis dahin:
**NOT_RUN, keine echten Piloturteile, Produktion BLOCKED,
kein Gesamtscore, keine Aussage für nicht pilotierte Sitze.**

---

*Ende B3 v2. Nächster Schritt: Freeze-Entscheidung §0 +
Rahmen-Zellzählung — nicht die Ziehung.*

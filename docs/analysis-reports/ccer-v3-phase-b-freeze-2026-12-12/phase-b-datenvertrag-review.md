# CCER/Deck-Fit Phase B — Datenvertrag + Prototyp-Review PR #2325 (Lane 5)

Stand: 2026-12-12. Basis: `datenvertrag-entwurf.md` (Schema `ccer-v3`,
`1.0.0-draft.1`), Hybrid-Vertrag laut Auftrag (Δ = 1,5U + 2,0P + 0,5Q,
Kappe ±4, Mindest-n 100/200, Lineage, Null-Semantik, keine
Gewichts-Umverteilung, Half-up, Kontextfaktoren max. 1,0/0,5/0,25).
Geprüft: PR #2325 `moeendres-png/commander-playtest-lab`, Head
`6f4030ab60c5982338c9137771fe2a9683eb64d0`, Base `7e24e108`, 6 Dateien
(+1.274/−0), offen, nicht gemergt. Kein Merge, keine Codeänderung.

Methode: alle 6 Dateien am Head gelesen; 52 Tests lokal selbst laufen
lassen (52 passed, venv-pytest); eigene Adversarial-Probes gegen
`external_evidence.py`/`deck_fit_sensitivity.py` ausgeführt (Ergebnisse
unten als „Probe“ markiert). CI am Head: **UNKNOWN** (check-runs per
Token 403, PR-Kommentar bestätigt `mergeable_state=blocked`) — kein
CI-Grün behauptbar.

## Urteil

Als **Forschungsprototyp** ist #2325 ehrlich gekennzeichnet
(`NOT_ESTABLISHED`/`BLOCKED`, keine Re-Ratings) und die Kernformel ist
korrekt verdrahtet. Als **Phase-B-Implementierung des Datenvertrags**
ist er es nicht: Kontext-/Snapshot-Bindung, Statusmodell und
Reproduzierbarkeit fehlen, und mehrere Invarianten sind nur
Caller-Behauptungen. **Nicht als Vertrags-Implementierung mergen**;
als Prototyp nur mit den P1-Auflagen als Phase-B-Eingang.

## Konformität Hybrid-Vertrag (verifiziert)

| Punkt | Befund |
|---|---|
| Δ = 1,5U+2,0P+0,5Q, Kappe ±4 | ✅ `WEIGHTS`/`CAP`, `_clip` in `_combine`; Probe Max-Δ 3,9999 |
| Keine Umverteilung | ✅ Probe: nur U stark → Δ = 1,5; nur P stark → 2,0; Test `test_no_renormalization_single_family` |
| Mindest-n 100/200 | ✅ im `combine`-Pfad (`MIN_N_USAGE=100`, `MIN_N_PLAYGROUP_GROUP=200`, P über `min(n_cast,n_library)`); darunter `raw=null` |
| Lineage-Felder | ✅ `source_id`/`evidence_family_id`/`lineage_id` Pflicht, nicht leer, ein Signal je Familie/Familien-ID/Lineage |
| Null statt 0 (Komponente) | ✅ fehlend/blockiert ⇒ `raw=null`, `contribution_points=null`; gemessen-neutral Q ⇒ `raw=0.0` (T08) |
| Kontextfaktoren | ✅ syntaktisch nur {0; 0,25; 0,5; 1,0}, sonst `ValueError`; 0 ⇒ blockiert |
| Half-up | ⚠️ Funktion `round5_half_up` korrekt (62,5→65), aber nirgends in `combine` verdrahtet (P2-1) |
| Cast-vs-Library | ✅ `DESCRIPTIVE_ONLY`, 0 Punkte; P nur `matched_winrate`, Pilotkonzentration ≤ 15 % und muss bekannt sein |
| Guides ≥ 2 Quellen | ✅ sonst `raw=null`; Case/Space-Varianten als eine Quelle erkannt |
| Nicht-Score-Felder | ✅ kein Eingabefeld für Simulation/Preis/Besitz/Salt/Views; Evidence-Kind-Whitelist |

## P1 — Blocker für Phase-B-Implementierung

**P1-1 Keine Kontext- und Herkunftsbindung.** `Signal` kennt weder
Commander-/Karten-Oracle-ID, Bracket (nur String `cohort="B3"`,
hartcodiert), Tischgröße, Strategie, Rubrik-/Schema-Version,
Snapshot-ID/-Sequenz, `retrieved_at` noch Fingerprints.
`context_factor`, `reliability_factor` und `quality` sind
**Caller-Behauptungen**: Probe — Q-Signal mit `context_factor=1.0`
wird akzeptiert, ohne dass Commander/Bracket/Tisch-Fit prüfbar wäre.
Das verletzt Datenvertrag §1.2/§3.1/§3.3/§7.1/§9.1 (fail closed,
Snapshot-CAS, Dubletten-Fingerprints). Verschärfend: README-UI-Konzept
zeigt „4–8P reference“ — Aggregat-Kontext, den §1.3 ausdrücklich
verbietet (Tischgrößen 4–8 getrennt). Auch „Bracket fehlt ⇒ Faktor
0,25“ widerspricht §4.1 (Bracket unbekannt ⇒ kein Datensatz).

**P1-2 Null-Semantik bricht auf Aggregatebene.** Probe:
`combine(55, [])` ⇒ `delta=0.0, G=55` (Status `BLIND_ONLY` rettet die
Unterscheidbarkeit nur über ein zweites Feld). Fehlend ist damit
numerisch 0, nicht `null` (§1.1). Ebenso: U mit `n_with=0, N=1000`
⇒ `raw=0.0`, Familie zählt als „qualifying“, obwohl nur „keine
positive Abweichung über L95“ gemessen wurde — im Applied Run sind
4.160 von 5.188 Chulane-U-„OK“ Δ=0-Fälle (Summary vs. Δ≠0=1.028).
Statusvokabular ist nicht auf §6.1 abgebildet: kein
`NEUTRAL/NEGATIVE/POSITIVE/CONTRADICTORY/INADMISSIBLE`;
`CONTEXT_MISMATCH` vermischt unzulässig + falscher Kontext;
`PARTIAL` bedeutet hier „partielle Deckliste“, im Vertrag
G-Teillage. Phase B braucht Δ=`null` ohne qualifizierende Familie
(oder expliziten Vertragsentscheid dagegen) + Status-Mapping.

**P1-3 Applied Run nicht reproduzierbar.** Im PR fehlen Generator-
Skript, Eingabe-Snapshots und deren Hashes; `summary.json`/
`sensitivity.json` (7.978 Karten, TAM 115/Chulane 1.028 Δ≠0) sind aus
dem PR allein nicht nachrechenbar. T01/T02/T04 prüfen synthetisch
konstruierte Zählungen (1.649+6.329), nicht echte Eingaben.
Verletzt §3.3/§9.1-Provenienz und den Evidenz-Standard
(CODE_DERIVED ≠ RUNTIME_VERIFIED für die Aggregatzahlen).

**P1-4 Dedup-Auswahl fehlerhaft und unauditierbar.** Probes:
(a) U-Signal mit n=50 (`INSUFFICIENT_N`, quality 1,0) **verdrängt**
U-Signal mit n=769 (quality 0,5) — Auswahl kennt Eligibility, aber
nicht Suffizienz; Evidenz geht still verloren. (b) Zwei
widersprüchliche Q-Signale (+10 vs. −10 Votes, verschiedene Lineage):
höhere `quality` gewinnt still (Δ=0,4167), kein `CONTRADICTORY`
(§4.4/§6.1), Verlierer nur als nackte `source_id` in
`dropped_duplicate_sources` — ohne Familie/Lineage/Grund/Status.
(c) ID-Normalisierung fehlt: `lineage_id="LIN-U"` umgeht die
Lineage-Sperre gegenüber `"lin-U"` (Probe Δ=1,9808 statt Dedup;
bei Guide-Votes wurde genau das gefixt, bei Signal-IDs nicht).
(d) Namensraum-Kollision: `evidence_family_id="P"` auf einem
U-Signal blockiert das echte P-Signal (Probe). `quality` selbst ist
undefiniert und ohne Provenienz, entscheidet aber über Gewinner.

**P1-5 Sensitivität ist eine zweite, divergierende Implementierung.**
`deck_fit_sensitivity._delta` rechnet selbst statt `combine` zu
nutzen: ungültiger Kontextfaktor wird **still übersprungen** statt
fail-closed (Probe), negatives U-raw wird akzeptiert (Probe
Δ=−1,5; U ist positive-only), Dedup nur je Familie (Lineage/
Familien-ID ignoriert), keine Eligibility-/Statusprüfung. Damit
messen die Sensitivitätszahlen nicht nachweislich dieselbe Funktion
wie der Prototyp. Für Phase B: eine reine Funktion, Sensitivität =
Parametervariation dieser Funktion, sonst wertlos.

## P2 — vor Pilot zu schließen

- **P2-1 Rundung nicht verdrahtet.** `combine` validiert H nicht aufs
  5er-Raster (Probe H=62,5 akzeptiert, G=64,0), Δ/G werden mit
  Python-`round()` (banker's, 4 dp) gerundet; `round5_half_up` ist
  toter Code im Rechenpfad (nur T03). Negativ-Tie: −62,5→−60
  („up“ = Richtung +∞) undokumentiert. Rundungsvertrag (Stufe,
  Stellen, Tie) einfrieren und in der Funktion erzwingen.
- **P2-2 Kappe strukturell nie bindend, Δ asymmetrisch.** Gewichte
  summieren auf 4, Q-raw < 1 strikt, Faktoren ≤ 1 ⇒ Δ < 4 immer;
  unten Δ > −2,5 (U ≥ 0). Die ±4-Kappe ist nur Sicherheitsnetz;
  Kappen-Sensitivität 2/4/4,5 ist im Applied Run identisch
  (Δmax 0,84) und kann die Kappenwahl nicht stützen. U-positive-only
  = Bonus statt Korrektur (README ehrlich) — Phase-B-Entscheid:
  symmetrisches U mit Nichtauswahl-Nachweis oder Bonus explizit
  als Vertrag.
- **P2-3 „Eingefrorene Parameter“ umgehbar.** Öffentliche
  `usage_raw(min_n=…, shrinkage=…)`/`playgroup_raw(min_n=…)`-Kwargs
  (Probe: `min_n=1` ⇒ `OK`), `_combine(cap=, weights=)` importierbar,
  `WEIGHTS`-Dict mutierbar. Phase B: unveränderliches, versioniertes
  Config-Objekt; Overrides nur als deklarierte Sensitivität.
- **P2-4 Mindest-n ist nicht „effektiv“.** U prüft rohes `n_decks`,
  kein N_eff (Duplikat-Decks, Pilot-/Deck-Konzentration bei U
  ungeprüft); `p_role` (Rollenreferenz) ohne Provenienz/Definition
  Caller-Eingabe; SE-Normalapproximation (1,96) ohne Begründung am
  Rand. P: 200/Arm ohne Pilot-/Deck-Mindestzahlen — Hybrid-Option
  „300/Arm + Konzentration bekannt“ (Variantenvergleich §3.1.7)
  ist noch zu entscheiden, Auftragswert hier 200.
- **P2-5 Guide-Unabhängigkeit nur String-Identität.** Keine
  Herkunft/Kontext je Guide-Quelle, `loop_only` ist Caller-Flag;
  zwei Pseudonyme derselben Quelle zählen als unabhängig, sobald
  sie nicht Case/Space-Varianten sind. Registry-IDs nötig (§13.7).
- **P2-6 Untypisiertes Payload.** `payload: dict`, fehlende Keys ⇒
  `KeyError`, falsche Typen ⇒ `TypeError` statt Validierungsfehler;
  Zusatzfelder (Preis/Besitz/Sim) werden still ignoriert statt
  abgelehnt (`additionalProperties: false`, §5) — T28–T30 beweisen
  Invarianz durch Ignorieren, nicht durch Ausschluss.
  `reliability_factor=True` und `pilot_concentration=False` werden
  als 1,0/0,0 akzeptiert (Bool nicht ausgeschlossen, anders als bei
  `quality`/`context_factor`).
- **P2-7 Testqualität.** T09/T10 (Kappe) können strukturell nicht
  fehlschlagen (P2-2); T01/T02/T04 synthetisch; kein einziger Test
  für `deck_fit_sensitivity.py`; keine Property-Tests
  (Monotonie, Permutation mit Dedup-Konflikten, Δ-Schranken).

## P3

- PR-Body nennt 45 Tests, README/Head 52 — Body veraltet (Head ist
  maßgeblich). Sensitivität: `-0.0`-Werte, `pair_reversals` nur
  erste 400 Zeilen in Dateireihenfolge (Auswahlkriterium
  undokumentiert), Top-100 ohne Tie-Regel, `delta_mean` über alle
  Zeilen inkl. Blind-only (Nenner im README nicht benannt).
  `atomic_replace`/`verify_sha256` sind generische Helfer, kein
  Snapshot-CAS (§9.1). `usage_min_n or 100` in der Sensitivität:
  `0` würde still zu 100 (latent).

## Was für Phase-B-Implementierung fehlt

1. **Reine Berechnungsfunktion als einzige Wahrheit:**
   `delta(record, config) -> result` ohne I/O, deterministisch,
   typisierte Eingaben (Kontextschlüssel §3.1, Snapshot-ID/-Seq,
   Lineage-Tripel normalisiert + Registry-validiert, Status §6.1),
   unveränderliche versionierte Config (Gewichte, Kappe, Mindest-n,
   Priors, Skalen, Kontextfaktor-Tabelle als Ableitung aus
   Fit-Feldern statt Caller-Wert). Ausgabe: Δ (`null` ohne
   qualifizierende Familie), G, alle Signale inkl. verworfener mit
   Grund/Status, Config-/Formelversion. H-Raster + Rundungsstufe
   in der Funktion erzwungen. Sensitivität und Applied Run rufen
   dieselbe Funktion; Generator + Eingabe-Hashes kommen mit in den PR.
2. **Negativtests (mindestens, aus den Probes):** Δ=`null` bei
   blind/blockiert; U-raw=0 ≠ qualifying-neutral; insuffizientes
   Signal verdrängt kein suffizientes; Widerspruch ⇒
   `CONTRADICTORY` statt Quality-Sieg; Lineage-Case/Space-Varianten
   dedupliziert; `evidence_family_id="P"`-Kollision; Kontextfaktor
   aus Fit-Feldern abgeleitet (4P-Guide in 8P-Kontext kann nicht
   1,0 behaupten); Bracket/Tischgröße fehlend ⇒ Ablehnung;
   Snapshot-Seq älter/gleich-mit-anderem-Inhalt ⇒ Verwerfung;
   Payload-Zusatzfelder abgelehnt; Bool/NaN/Inf in jedem
   Zahlenfeld; H außerhalb Raster/Bereich; Parameter-Override
   ohne Config-Version unmöglich; Sensitivität fail-closed bei
   ungültiger Zeile.
3. **Sensitivität vollständig und ehrlich:** Kappe 0/2/4/4,5
   (mit Vermerk: strukturell nicht bindend, P2-2 — Aussagekraft
   nur gegen Gewichts-/Kontext-Skalierung), Prior 25/50/100 für U
   **und** P-Shrinkage-Variation (fehlt; P ohne Daten als
   synthetisches Gitter kennzeichnen), **LOSO**
   (leave-one-source-out je `source_id`/`lineage_id`, inkl.
   Guide-Quellen und Quellenwahl-Tausch bei Dedup) zusätzlich zum
   vorhandenen Leave-one-family-out; Mindest-n-Gitter nur, wo es
   nicht degeneriert ist (U-Kohorten-n ist je Deck konstant ⇒
   100/200/400 wirkungslos, so ausweisen statt als Robustheit);
   Status-/Coverage-Flips und Rang-Reversals über alle Zeilen
   oder geseedete Stichprobe mit Tie-Regel; Quantile statt nur
   Mean/Max.
4. **Vertragsanschluss:** Feld-Mapping Signal → Datenvertrag
   (U/P/Q ↔ `evidence.u/p/e`, Q-Faktor-Semantik §13.1 offen),
   Partner-Commander (§13.3), Panel-Modell (§13.4),
   `correction_reason_code` (§13.6) — Prototyp ersetzt keine
   dieser Entscheidungen.

## Fazit

Formel, Gewichte, Mindest-n, Lineage-Ansatz und
Nicht-Umverteilung sind als Hybrid-Bausteine tragfähig und getestet
(52/52 lokal). Blockierend sind Provenienz-/Kontextbindung (P1-1),
Aggregate-Null-Semantik (P1-2), Reproduzierbarkeit (P1-3),
Dedup-/Widerspruchsbehandlung (P1-4) und die doppelte
Sensitivitäts-Implementierung (P1-5). Phase B = reine Funktion +
Negativtests + LOSO-Sensitivität wie oben, erst dann Pilot.

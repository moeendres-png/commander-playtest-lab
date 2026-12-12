# CCER V3 Phase A — Nachrechnung (Lane 2, nur Lesen + lokal rechnen)

Stand: 2026-12-12. Repo `moeendres-png/commander-playtest-lab`,
Verzeichnis `data/card_understanding/v2_provisional_2026-12-12/`.

- V2: Main (PR #2317 gemergt), MCP-Listing-Ref `7e24e108254569dded323a5cbea520610f893d23`.
- V2C: PR-#2324-Head `fb12a087168c3c37a8299f6e5dc11fa87675aa27` (Draft, nur gelesen).
- Lokaler Clone `~/workspace/github/commander-playtest-lab` war veraltet (HEAD `f3eca41b2`,
  kein `data/card_understanding/`), daher MCP `get_file_contents`. Dateien > 1 MB verweigert
  das MCP („too large to display“) und liefert eine Download-URL; diese wurde per curl
  abgerufen (URL nicht geloggt). **Jede heruntergeladene Datei ist gegen ihre Git-Blob-SHA
  aus dem Verzeichnis-Listing verifiziert** (SHA-1 über `blob <len>\0<inhalt>`), zusätzlich
  SHA-256 gegen `manifest.json` (V2, 8/8 ok) und `manifest-v2c.json` (V2C, 11/11 ok).
  Ein HTTP 429 trat auf; Pause + Retry, danach erfolgreich.
- Skript: `~/workspace/cpl-ccer-v3/nachrechnung.py`, Roh-Ergebnis:
  `~/workspace/cpl-ccer-v3/nachrechnung-ergebnis.json`, Daten lokal unter
  `~/workspace/cpl-ccer-v3/data/{main,pr2324}/`.

## (1) Zeilen gesamt / TAM / Chulane — Erwartung vs. Ist

| | Erwartung | Ist V2 (Main) | Ist V2C (PR #2324) |
|---|---|---|---|
| TAM Zeilen | 1.649 | 1.649 (1.647 RATED + 2 HOLD_RULES) | 1.649 (1.649 RATED, 0 HOLD) |
| Chulane Zeilen | 6.329 | 6.329 (6.324 RATED + 5 HOLD_RULES) | 6.329 (6.329 RATED, 0 HOLD) |
| Gesamt | 7.978 = 1.649 + 6.329 | 7.978 | 7.978 |
| Numerisches H | V2: 7.971 + 7 HOLD | 7.971 numerisch, 7 HOLD ohne H | 7.978 numerisch, 0 HOLD |

Alle Erwartungen exakt getroffen. V2-HOLD-Zeilen: TAM Fatehold Charm
(`tam-provisional-v2.jsonl:796`), Studious First-Year // Rampant Growth (`:858`);
Chulane Carnivorous Cultivator // Enroot, Airbender Ascension, Earthbender Ascension
(part01), Emeritus of Abundance // Regrowth, Emeritus of Ideation // Ancestral Recall (part03).

## (2) Holistisches Urteil vs. H (V2)

| Deck | n (RATED) | holistic == H | Abweichungen | mittlere abs. Abweichung (alle) | nur Abweichende |
|---|---|---|---|---|---|
| TAM | 1.647 | **1.647 / 1.647 (100 %)** | 0 | 0,0 | — |
| Chulane | 6.324 | 5.175 | **1.149 / 6.324** (Erwartung 1.149 ✓) | **0,963** (Erwartung 0,96 ✓) | 5,30 |

Chulane-Differenzverteilung (holistic − H): −15: 2, −10: 62, −5: 998, 0: 5.175, +5: 84, +10: 3.
Zusatz-Check Formel: H == round5(clamp(Formel aus K1/K2/K3/K4)) bei 1.647/1.647 (TAM)
und 6.324/6.324 (Chulane); holistic == Formel bei 1.647/1.647 (TAM) bzw. 5.175/6.324
(Chulane). D. h. bei TAM ist das „holistische“ Urteil in jeder Zeile identisch zum
Formelwert, bei Chulane weicht es in 18,2 % der Zeilen ab (überwiegend −5).

## (3) Fatehold Charm: 70 vs. 65

- **V2C-JSONL final: H = 65** (`tam-provisional-v2c-4to8p.part00.jsonl:796`,
  Band B; `H_base = 70`, `delta_semantic = 0`, `delta_table_context = −5`).
- **Bericht: 70** (`REPORT-v2c-4to8p.md:27`, „Former HOLD now rated: Fatehold Charm 70“).
- Auflösung: 70 ist der HOLD_RATED-Basiswert vor dem Tischkontext-Delta
  (`corrections-v2c.jsonl:105` HOLD_RATED H=70, Komponenten K1 65/K2 70/K3 20/K4 55;
  `:106` TABLE_CONTEXT_DELTA −5). Der Bericht nennt den Basiswert, die JSONL den
  finalen Zentralwert 65. Bei den anderen 6 ehemaligen HOLD-Zeilen ist das
  Tisch-Delta 0, daher fällt die Inkonsistenz nur bei Fatehold Charm auf.
  Dass Summary/Bänder/Mittelwert mit 65 rechnen, ist belegt: nachgerechneter
  TAM-V2C-Mittelwert 62,0346 → 62,03 wie in `summary-v2c.json`/Bericht;
  mit 70 statt 65 wäre er 62,0376 → 62,04.

Ehemalige HOLD-Zeilen V2C (H_base → final): Fatehold Charm 70 → **65**,
Studious First-Year 60 → 60, Carnivorous Cultivator 55 → 55,
Airbender Ascension 70 → 70, Earthbender Ascension 70 → 70,
Emeritus of Abundance 65 → 65, Emeritus of Ideation 70 → 70.

## (4) Bänder S/A/B/C/D/F, Mittelwert/Median je Deck (nachgerechnet aus H)

Bandgrenzen lt. README: S 90–100, A 75–85, B 60–70, C 45–55, D 25–40, F 0–20.
Nachgerechnete Bänder == `band`-Feld in allen Zeilen (0 Mismatches, beide Versionen).

| Deck/Version | S | A | B | C | D | F | Mittelwert H | Median | Range |
|---|---|---|---|---|---|---|---|---|---|
| TAM V2 (n=1.647) | 17 | 192 | 928 | 463 | 47 | 0 | 62,046 → 62,05 | 60 | 25–95 |
| TAM V2C (n=1.649) | 20 | 202 | 899 | 477 | 51 | 0 | 62,035 → 62,03 | 60 | 25–95 |
| Chulane V2 (n=6.324) | 9 | 303 | 2.727 | 2.744 | 534 | 7 | 56,558 → 56,56 | 55 | 0–95 |
| Chulane V2C (n=6.329) | 7 | 297 | 2.707 | 2.766 | 545 | 7 | 56,426 → 56,43 | 55 | 0–95 |

Alle Werte stimmen mit README/`summary.json` (V2) bzw. `REPORT-v2c-4to8p.md`/
`summary-v2c.json` (V2C) überein.

## (5) Doppelte Oracle-IDs, 5-Punkte-Raster, Delta-Arithmetik

- Doppelte Oracle-IDs: **0** in allen vier Datensätzen (TAM 1.649/1.649 eindeutig,
  Chulane 6.329/6.329 eindeutig, V2 und V2C).
- Raster-Verstöße (Wert % 5 ≠ 0): **0** für H, holistic/holistic_base, H_base und
  K1/K2/K3/K4 in V2 und V2C; Komponenten-Bereiche (K1/K2/K4 0–100, K3 −40..40)
  und H 0–100: 0 Verstöße.
- Delta-Arithmetik V2 → V2C, Fehlerzahl **0** in beiden Decks, geprüft je Zeile:
  `H == H_base + delta_semantic + delta_table_context`;
  `H_base == V2-H` (bei ehemaligen HOLD: == HOLD_RATED-Wert == Formelwert);
  Komponenten und `holistic_base` unverändert gegenüber V2;
  `delta_table_context`/`delta_semantic` == Summe der entsprechenden
  `corrections-v2c.jsonl`-Einträge (deck-spezifisch zugeordnet).
  (Erster Skriptlauf meldete 33+73 Scheinfehler, weil gleiche Oracle-IDs in beiden
  Decks ohne Deck-Filter summiert wurden; nach Fix 0 — Skriptfehler, kein Datenfehler.)
- Korrektur-Log: 503 Einträge = 342 TABLE_CONTEXT_DELTA (TAM 168: 82× +5, 86× −5;
  Chulane 174: 174× −5) + 151 SEMANTIC_TEXT_FIX + 3 SEMANTIC_SCORE_DELTA
  (je −5: Plan for All Outcomes/TAM, Final Showdown + Kinnan/Chulane) + 7 HOLD_RATED.
  H geändert gegenüber Basis: TAM 169 Zeilen, Chulane 176 Zeilen.

## (6) ICC TAM 0,751267 — Pilot-Rohdaten: NOT_RUN (nicht im Repo)

Die ICC konnte **nicht nachgerechnet** werden: Die Pilot-Rohantworten
(48 Karten × 3 Rater je Deck) liegen nicht im Repo. Gesucht wurde:

- `search_code "0.751267"`: 4 Treffer, nur README, `manifest.json`,
  `pilot-metrics.json` (jeweils nur das Aggregat) und
  `docs/analysis-reports/rating_v2_archive_verification_20261212.md`.
- `search_code "0.903739"`: dieselben 4 Dateien.
- `search_code "complete_triads"`: `pilot-metrics.json`,
  `scripts/analysis/rating_pilot_evidence.py`, `tests/unit/test_rating_pilot_evidence.py`
  — das Skript ist ein Auswertungstool, das eine externe `responses.json`
  („private responses“) als Eingabe erwartet, keine Rohdaten.
- `search_code "icc21"`: 33 Treffer, ausschließlich ältere Rubric-/Eval-Skripte und
  die beiden Aggregat-Dateien oben; keine Pilot-Rohdaten zum V2-Lauf.
- Verzeichnis `data/card_understanding/` auf Main: nur `card_understanding_v2_1.jsonl`,
  `card_understanding_v4.jsonl`, Meta/SHA-Dateien und `v2_provisional_2026-12-12/`
  (darin nur `pilot-metrics.json` als Aggregat).
- Die Verifikations-Doku sagt es explizit (Zeile 17): „Raw responses for that
  diagnostic … are unavailable in this archive.“

Ergebnis: **ICC(2,1) TAM 0,751267 / Chulane 0,903739 sind im Repo nur als Aggregate
belegt, nicht reproduzierbar — NOT_RUN, nicht PASS.**

## (7) V2C ist eine Korrekturschicht über V2 — Beleg

- **Base unverändert:** Alle 10 V2-Dateien auf PR-#2324-Head haben identische
  Git-Blob-SHAs wie auf Main (README, SHA256SUMS, manifest.json, summary.json,
  pilot-metrics.json, tam-provisional-v2.jsonl, 4× chulane-provisional-v2.part0N.jsonl);
  0 geändert, 0 fehlend. V2C fügt ausschließlich 12 neue Dateien hinzu
  (REPORT-v2c-4to8p.md, build_corrected_v2c.py, validate_corrected_v2c.py,
  corrections-v2c.jsonl, manifest-v2c.json, summary-v2c.json,
  2× tam-provisional-v2c-4to8p.part0N.jsonl, 4× chulane-provisional-v2c-4to8p.part0N.jsonl).
- **Zeilenstruktur:** Jede V2C-Zeile trägt Provenienzfelder `base_model_id`,
  `base_context` („B3 4P“ bzw. „B3 6-8P ref7“), `holistic_base`, `H_base`,
  `delta_semantic`, `delta_table_context` neben dem neuen `model_id`
  (`…-4TO8P-V2C`) und Kontext „B3 4-8P, Zentralwert ref~6P“; Komponenten und
  holistic_base sind zeilenweise identisch zu V2 (siehe (5), 0 Abweichungen),
  geändert wird nur über die beiden Delta-Felder plus Text-Fixes.
- **Build-Skript:** `build_corrected_v2c.py` liest die Basiszeilen, übernimmt
  `comp, H_base = r["components"], r["H"]` (Zeile 231), bewertet die 7 HOLD-Zeilen
  aus der hartcodierten `HOLD_RATINGS`-Tabelle (Zeile 46 ff.) und berechnet
  `H = clamp(H_base + delta_sem + delta_table)` (Zeile 260). Der Bericht selbst
  deklariert: „not a fresh blind rating of 7,978 cards“ (REPORT Zeile 5–10).
- Einzige neu bewertete Zeilen sind die 7 ehemaligen HOLD_RULES; alle anderen
  7.971 Zeilen sind Basis + dokumentierte Deltas (345 score-wirksame Delta-Einträge,
  151 reine Text-Fixes).

## Fazit

Alle Erwartungswerte der Aufgabe sind exakt reproduziert (7.978 = 1.649 + 6.329;
V2 7.971 numerisch + 7 HOLD; Chulane holistic-Abweichungen 1.149/6.324, MAD 0,963;
TAM holistic == H bei 1.647/1.647). Keine doppelten Oracle-IDs, keine
Raster-Verstöße, Delta-Arithmetik fehlerfrei. Einzige inhaltliche Auffälligkeit:
Bericht nennt für Fatehold Charm den Basiswert 70 statt des finalen JSONL-Werts 65
(siehe (3)). ICC ist mangels Rohdaten im Repo NOT_RUN.

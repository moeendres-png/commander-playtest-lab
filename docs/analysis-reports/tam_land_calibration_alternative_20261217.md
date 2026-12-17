# #2108 · Pre-specified TAM Land Calibration Alternative & Phased Option L3 Contract (2026-12-17)

## 1. Anlass und Ausgangslage

- **Historische Exposition (`9,111` Identitäten + `48` C1–C4-Quarantäne):** Im vollständigen Scryfall-Oracle-Katalog verbleiben unter den eingefrorenen Direktmana-Landprädikaten genau **`0`** unvorbelastete `straightforward`- und **`0`** unvorbelastete `timing`-Länder (jeweils `8` benötigt für zwei frische 12er-Real-Landpanels). Die historischen C3/C4-Panels sind dauerhaft vorbelastet (`c3_c4_counted_as_fresh = False`).
- **Kein Aufweichen von Gates:** Bestehende Grenzwerte (`UNKNOWN != PASS`, `NOT_RUN != PASS`, C3/C4-Quarantäne, blinde Isolation über zwei unabhängige Modellfamilien und externen Custodian) bleiben unverändert verbindlich.
- **Ersetztes Bewertungsmodell:** Keine Bracket-Bewertung oder Bracket-Tierlists (`B3`/`B4`/`B5` nur als Referenzdeck-Metadaten); ein integriertes Modell pro Commander (`chulane`, `tam`) am `6P`-Anker (`deltas["6"] == 0`) mit integrierter `4–8P`-Spielerskalierung (Fokus `6–8P`).

## 2. Zweigleisiges Qualifikations-Protokoll (`qualification_kit_2108.py`)

### Track 1: Option L3 — Nonland First-Read + Option-A-Follow-up (`48` reale Nichtländer)

- **Umfang:** `2 x 12 = 24` unvorbelastete Chulane-Nichtländer und `2 x 12 = 24` unvorbelastete TAM-Nichtländer (`48` Karten gesamt), je Panel geschichtet nach `simple`, `secondary`, `resource` (`4` je Klasse).
- **Expositionsdisjunktheit:** Hart geprüft auf **`0` Überschneidung** gegen alle `9,111` vorbelasteten Oracle-IDs (`collect_exposed_oracle_ids`) sowie die `48` C1–C4-Kalibrations-IDs.
- **Verblindung & Unabhängigkeit:** Separate gemischte `128-Bit`-Hex-Aliasse (`rater_a_nonland_packet.jsonl`, `rater_b_nonland_packet.jsonl`), kein Arbeitsurteil, kein Preis, kein Besitz, kein Bracket-Feld.
- **Schwellenwerte (`first_read_2108` + `player_scaling`):**
  - Jeder Rater liefert `h_base` (`0..100` in 5er-Schritten oder explizit begründetes `HOLD`), `player_scaling` mit `deltas["6"] == 0`, `role`, `reason`, `limit`.
  - Bestehen erfordert: vollständige SHA-256-Siegel (`MANIFEST.sha256` & `custodian_sealed_manifest.json`), ungleiche Modellfamilien (`family_a_id != family_b_id`), alle `6` Custodian-/Isolations-Attestierungen (`checks == True`), Panel-Kriterien ohne `HOLD` sowie Abweichungs-/Eskalationsauflösung ohne systematische Verzerrung.
- **Ergebnis bei alleinigem Bestehen von Track 1:** Emittiert `cpl.rating_release_receipt.v1` mit `qualification_scope = "nonland_only_l3"`, `owner_l3_decision_ref` und `land_lane_hold = True`. Damit werden ausschließlich `nonland`-Batches freigeschaltet; die gesamte `land_lane` bleibt Fail-Closed gesperrt.

### Track 2: Vorab spezifizierte TAM-Landkalibrations-Alternative (ohne Schwellensenkung)

Weil unvorbelastete reale Direktmana-Standardländer erschöpft sind, wird die Land-Lane über drei strikt definierte, sich ergänzende Prüfkomponenten qualifiziert:

1. **L2 — Fiktives Ressourcen-Ledger-QA (`12` Szenarien, Pflicht-Gate: `12/12`):**
   - `12` deterministische synthetische Ressourcen-Ledger-Szenarien ohne historische Kartennamen (Prüfung auf ungetapptes 5c/Bicolor-Fixing, bedingtes Enttappen, verzögertes Bounce-/Tapped-Timing, Mehrspieler-Skalierung über 4–8 Plätze und reine Nutzland-Abgrenzung).
   - Verblindet mit getrennten `128-Bit`-Aliassen für Rater A und Externer Rater B.
   - **Bestehensgrenze:** Strikte **`12 / 12`** fachliche Korrektheit und Übereinstimmung innerhalb der Toleranz bei beiden unabhängigen Modellfamilien (`0` Ausfälle zulässig; keinerlei Absenkung gegenüber `rating_scope_2108.md`).
2. **L4 — Zwei synthetische Commander-legale Land-Panels (`2 x 12 = 24` synthetische Länder, Pflicht-Gate: `>= 10/12` je Panel):**
   - Spiegelung der ursprünglichen Panelgröße (`2 x 12` Karten) mittels vollständig spezifizierter, regelkonformer synthetischer Commander-Länder über alle drei Klassen (`simple`, `time_dependent`, `conditional`, jeweils `4` pro Klasse pro Panel) inklusive integrierter `4–8P`-Skalierung.
   - Verhindert Memory-/Leakage-Artefakte aus veröffentlichten MTG-Karten vollständig und prüft Kalibrationsstabilität über beide Modellfamilien.
   - **Bestehensgrenze:** Mindestens **`10 / 12`** konsistente gemeinsame Urteile in **jedem** der beiden 12er-Panels (`<= 2` Abweichungsfälle je Panel), `0` Regel-/Mechanikfehler, kein Panel-`HOLD`.
3. **Unvorbelastetes reales TAM-Nichtstandardland-Holdout (`15` reale TAM-Länder, Pflicht-Gate: `>= 13/15` ohne Regelbruch):**
   - Verwendet die **vollständige noch unvorbelastete Restmenge** (`15` eindeutige Commander-legale Nichtstandardländer im gefilterten TAM-Pool mit **`0` Überschneidung** zu allen `9,111` Expositions-IDs):
     `Balduvian Trading Post`, `Caldera Lake`, `Ebon Stronghold`, `Forbidding Watchtower`, `Keldon Necropolis`, `Maze of Shadows`, `Mogg Hollows`, `Oasis`, `Pine Barrens`, `Rainbow Vale`, `Rootwater Depths`, `Ruins of Trokair`, `Salt Flats`, `Stalking Stones`, `Svyelunite Temple`.
   - Sichert die reale Generalisierung auf gedruckte Oracle-Regeltexte (Self-Bounce/Sacrifice, Pain-Tapped, Next-Untap-Skip, Control-Donate bei 4–8 Plätzen).
   - **Bestehensgrenze:** Vollständige Abgabe ohne unbegründetes Panel-`HOLD`, `0` Mechanikfehler, `deltas["6"] == 0`, mindestens `13 / 15` konsistente Übereinstimmungen (`<= 2` eskalationswürdige Abweichungen mit manueller Auflösung).

## 3. Fail-Closed Freigabe (`adjudicate`) und Governance

- **`adjudicate` prüft automatisch:**
  - SHA-256-Integrität aller Eingabepakete und des `custodian_sealed_manifest.json` (`MANIFEST.sha256`),
  - Strikte Trennung beider Modellfamilien (`family_a_id != family_b_id`) und vollständige Custodian-/Isolations-Attestierungen (`first_read_2108.CHECKS`),
  - Vollständige Verbotssicherung gegen Bracket-Felder, `NaN`/`Infinity`, fehlende `player_scaling`-Struktur oder `deltas["6"] != 0`,
  - Bestehen von Track 1 (`nonland_only_l3`) und optional Track 2 (`full`).
- **Kein Eigenrating in dieser Sitzung:** Blinde Qualifikationspakete werden ausschließlich paketiert, versiegelt und geprüft — niemals innerhalb derselben Sitzung oder mit derselben Modellfamilie selbst bewertet.
- **`Carpet of Flowers` (Chulane):** Verbleibt dauerhaft auf `HOLD` (`h_base = None`), außer es wird ein ausdrücklicher Szenario-Beleg (`scenario_evidence_verified = True`) beigebracht.
- **S–F-Tierlist-Trennung:** Allein `H(players)` bestimmt bei späterer Freigabe die S–F-Einstufung; Deck-Fit, Nutzung, Besitz, Preis und Simulation bleiben getrennt.

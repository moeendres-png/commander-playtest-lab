# Verbindliche Festlegung & Übergabe-Plan: Kartenbewertung v4.1 (4-Schichten-Verfahren, Chulane)

- **Stand:** 2026-12-07 | `Refs #2108`
- **Aktiver Arbeitsbranch:** `methodenpruefung/rating-v4-synthese-20261207` (abgezweigt von `origin/rating-v4/final-pilot-run` @ `bb557c6b`; fremder Branch & eingefrorene Daten bleiben unberührt!)
- **Grundlage:** [`rating_v4_methodenpruefung_synthese_20261207.md`](rating_v4_methodenpruefung_synthese_20261207.md) (`46049057`) und `#2108` Kommentar `7489072005`.
- **Owner-Go (wörtlich, 2026-12-07, Session-Chat):**
  > „mach weiter mit deinen Empfehlungen und halte diese bitte auch so im Repo passend fest, damit andere Agents auch daran weiter arbeiten können, sobald dein kontingent aufgebraucht ist, arbeite aber sonst schon mal selbstständig weiter und pushe immer wieder ergebnisse sobald du welche hast“
- **Zweck dieser Datei:** Lebendes **Status- & Übergabe-Ledger** für alle Agenten. Jeder abgeschlossene Meilenstein wird hier mit Commit-SHA, Prüfergebnis, SHA-256-Hashes und exaktem nächstem Schritt aktualisiert und sofort gepusht (`AGENTS.md` §14).

---

## 1. Verbindlich festgelegte Bewertungsarchitektur (MTG Commander, dauerhaft)

Kein weiterer 922-Karten-Vollauf („v5“). Der eingefrorene 922-Karten-Datensatz von Rating v4 Final (`7d34a780` / `ee8ded3c`) wird **erhalten** und in ein **4-Schichten-Verfahren** eingebettet:

1. **Schicht 0 — Objektive Fakten (`EXAKT` / `GEZÄHLT`, strikt getrennt von `URTEIL`):**
   - Oracle-Text, Rulings, hypergeometrische On-Time-Castability, Rollen-Tags, Game-Changer-Status (Bracket 3: max. 3), Commander-Spellbook-Combos, Nutzungsanteile (`n/N`), Co-Occurrence-Duell (`src/commander_lab/studio/card_duel.py`).
   - Niemals als Eingabe in Rating-Prompts; niemals mit `URTEIL` zu einem Gesamtindex vermischt.
2. **Schicht 1 — Grobtriage & Textverständnis (`URTEIL`, alle 922 Karten = vorhandenes v4 Final):**
   - **Keine** Änderung an eingefrorenen Rohdaten (`fullrun_inputs/`, `fullrun_retest_inputs/`, `fullrun_run/`, `arbitration_inputs/`, `v2.1`, `pooled.jsonl`).
   - **Primäre Hauptzahl im Studio (explorative Kalibrationsentscheidung per Owner-Go 2026-12-07, offen als solche gekennzeichnet):**
     - **Band (`S/A/B/C/D/F`)** + **`G_hol`-Median (5er-Schritt `0, 5, 10, ..., 100`)**, vergeben *nach* der strukturierten `K1–K5 + N_risk`-Analyse.
     - Bandgrenzen: `S: 90–100`, `A: 75–89`, `B: 60–74`, `C: 45–59`, `D: 25–44`, `F: 0–24`.
     - Begründung (Details in `rating_v4_methodenpruefung_synthese_20261207.md` §4.1 & §5.1): beseitigt die Doppelbestrafung (`0,80·K3_neg + 0,18·N_risk`; `51/51` Ausreißer `G_hol > G_ref + 12` haben `K3 < 0`), reduziert Boden-Clipping von `60` auf `2` Karten (`Rocky Tar Pit`, `Full Moon's Rise`), verhindert `Fumigate = 1,95 < Storm Crow = 9,55` und `Farewell = 51,80 < Preordain = 67,35`, vermeidet trügerische 1-Punkt-Scheinpräzision (`Llanowar = Mystic = Pilgrim = 85`).
   - **Separates Risiko-Feld:** `N_risk` (Median `0–100`) als eigenes sichtbares Risiko-Badge/Feld (`niedrig 0–20`, `mittel 25–45`, `hoch 50–65`, `sehr hoch 70–100`), statt Doppelabzug in der Hauptzahl.
   - **Transparente Detail-/Audit-Werte (alle im Datensatz & Detailfenster behalten):**
     - `G_ref` / `H_ref = round(G_ref)` (präregistrierte v4-Formel, post- und pre-Adjudikation),
     - `G_nodbl = clip(G_core + 0,35·K3_sym, 0, 100)` (entdoppelte deterministische Referenzformel ohne `N_risk`-Abzug),
     - alle 6 Einzelkriterien-Mediane (`K1, K2, K3, K4, K5, N_risk`), Einzelrater-Werte (`R1, R2, R3`), `konsistenz_delta = G_hol_median − G_ref`, `reason`, `notes`, wörtliche `rule_claims`, `confidence`, `uncertainty`, `adjudiziert`, `claim_audit_flag`.
   - **Kartenklassen & Rauschgate:**
     - Länder (`art == land`) und Board Wipes (`board_wipe`) getrennt kennzeichnen / nicht blind als direkte Slot-Konkurrenten zu Ramp/Spot-Removal mischen.
     - **`SPREAD_FLOOR = 8`**, **`NOISE_GATE = 10`** (Unterschiede `< 10` Punkte = kein belastbarer Rangunterschied; begründet durch reale Fremdfamilien-MAD `6,1–6,8` aus Pilot `P-B R3`). `intervall` bleibt `null`.
     - Pro-Karte-Schärfemarke: `scharf` (`span < 10`), `mittel` (`10 ≤ span < 15`), `unscharf` (`span ≥ 15`).
   - **Ehrliche Panel-Kennzeichnung (`AGENTS.md` §7):**
     - `R1:1–58`, `R2:1–58`, `R3:1–23`: Familie A (hohe Stufe, 3 unabhängige Chargenzusammensetzungen).
     - `R3:24–58` & Retest `n = 93`: als Familienwechsel deklariert, aber anhand des Abgleichs gegen Pilot `P-B R3` (`MAD 3,01` vs. `6,35`) bleibt tatsächliche Familien-Unabhängigkeit **`UNKNOWN`** — niemals als bewiesen „mehrfamilig ±3“ ausweisen!
   - **Sub-Paket- / Build-Around-Markierung:**
     - Karten, die auf ein spezielles Sub-Paket angewiesen sind (insb. Clue-/Token-Paket aus `data/decks/chulane_current.txt`), erhalten ein deterministisches Tag (`subpackage_tags`, `context_mode = "paket_abhaengig"`), damit das Standalone-Basisurteil nie mit unspielbarem Füllmaterial verwechselt wird.
   - **Unveränderte Studio-Verträge (`E15 Q1`, `number_contract.py`):**
     - Klasse `URTEIL`, **nur** für Chulane (Bracket 3 / `upgraded`), **nicht** sortierbar in der Tierliste, **kein** Indexgewicht, **kein** Preis-/Nutzungs-/Simulations-Input; `v2.1` (`card_understanding_v2_1.jsonl`) und `pooled.jsonl` bleiben archiviert und unverändert.
3. **Schicht 2 — Gezielte Kontext- & Slot-Verfeinerung (`URTEIL`, nur Entscheidungsband):**
   - **Shortlist:** `G_ref ≥ 55 ∪ G_hol ≥ 55 ∪ aktives Deck` (`n = 178` Karten; erweiterte Reserve `≥ 45`: `n = 256`), partitioniert nach Funktionsrollen (`card_advantage`, `land_ramp`, `removal`, `mana_dork`, `protection`, `mana_rock`, `counterspell`, `token_production`, `bounce`, `lands`, `board_wipe`).
   - **Methode:** Rollen-interne **`PRePair` Best-Worst-Scaling (4er-Tupel) / Paarvergleiche** mit Beigabe der v4-Pointwise-Notizen, balancierter Positionierung (Reihenfolge-Swap) und Bradley-Terry-MLE-Schätzung (inkl. Unsicherheit / Bootstrap-KI).
   - **Zweitfamilie:** Als **Dissens-Detektor** (`|Δ| ≥ 15` markieren), nicht blind 50/50 mitteln.
   - **Sub-Paket-Kontext-Add-on:** Gezielte Zusatzbewertung für ~20–35 Clue-/Token-/Build-Around-Karten *mit* dem konkreten Sub-Paket aus `chulane_current.txt` als Kontext (separates Zusatzfeld, überschreibt Standalone-Urteil nie!).
   - *(Hinweis zur älteren Co-Lead-Auslegung vom 2026-11-22 in `OWNER_DECISIONS_STUDIO_20261118.md:825–832`: durch das direkte Owner-Go vom 2026-12-07 ausdrücklich für diese gezielten rollen-internen Slot-Vergleiche freigegeben.)*
4. **Schicht 3 — Externe Erdung (`MENSCH` + `SIMULIERT` R0–R3):**
   - **Owner-Mini-Kalibrationsbogen:** 36 stratifizierte Karten + 24 rollen-interne Slot-Paare (~15–20 Min.) zur Erdung des Bracket-3-Zielgeschmacks.
   - **XMage-Simulation (`SIMULATE`, R0–R3):** Für echte Deck-Revisionen und Paket-Täusche (z. B. Clue-Paket drin vs. raus, Ramp-Mix, Board-Wipe-Paket).
5. **Regel für neue Karten & künftige Commander:**
   - **Neue Chulane-Karten (Set-Releases):** Inkrementell mit `GUIDE_v4_final.md` + 3–4 verdeckten Ankern je Charge nachbewerten.
   - **Künftige andere Commander (falls je beauftragt):** Kompaktes **3-Achsen-Schema + Risikoflag** (`Kernstärke im Slot & 4P`, `Commander-Synergie [-40..+40]`, `Boden ohne Commander`, separates `Risiko-Flag`, `Paket-Tag`, `G_hol` in 5er-Schritten) — abgeleitet aus der PCA (`94,9 %` Varianz in 3 Komponenten).

---

## 2. Meilenstein-Ledger (Status & Übergabe)

| ID | Meilenstein | Status | Artefakte / Dateien | Commit-SHA | Hinweise für Nachfolge-Agenten |
|---|---|---|---|---|---|
| **M0** | Unabhängige Methoden-Prüfung (Phase 1 blind + Phase 2 Synthese + `#2108` Kommentar `7489072005`) | `DONE` | `rating_v4_synthese_notizen_20261207.md`, `rating_v4_methodenpruefung_synthese_20261207.md` | `14d1c264`, `46049057` | Abgeschlossen; eingefrorene Daten unberührt. |
| **M1** | Verbindliche Festlegung & Übergabe-Ledger + `#2108` Claim / Owner-Go-Protokoll | `DONE` | `rating_v4_1_festlegung_und_handover_20261207.md` (diese Datei) | `1e12b370` | Auf `#2108` verlinkt (`7489512405`). |
| **M2** | Blinder 13-Karten-Schiedslauf (`G1`: 7 Karten, `G2`: 6 Karten) gemäß Vorab-Protokoll `7481725746` (`0fd9dcff`) + Validierung + Lead-Bestätigung + Post-Adjudication-Auswertung | `DONE` | `fullrun_arbitration/arbitration_run/`, `SHA256SUMS_arbitration_freeze`, `run_log_arbitration.json`, `lead_confirmations.json`, `arbitration_decisions_draft.json`, `adjudications_fullrun.json`, `result_fullrun_post_arbitration.json` | `78e4d9b2` | `13/13` validiert (`0` Schemafehler, `0` nicht-wörtliche Zitate). `12` `keep` + `1` `Spirit Mantle` `keep_manual_flagged` (`2/3` CR 702.16b, Regel 4). `0` Streichungen; `#2108` Kommentar `7489944350`. |
| **M3** | Deterministischer Bau von `data/card_understanding/card_understanding_v4.jsonl` (922 Karten) + `.meta.json` + `SHA256SUMS_v4` + Builder-Skript + Unit-Tests | `DONE` | `scripts/analysis/build_card_understanding_v4.py`, `data/card_understanding/card_understanding_v4.jsonl`, `data/card_understanding/card_understanding_v4.meta.json`, `data/card_understanding/SHA256SUMS_v4`, `tests/unit/test_card_understanding_v4_build.py` | `6405c7e3` | `922` Karten byte-deterministisch (`cfc54f73…`); `context_mode`: `818` standalone, `65` land, `31` `paket_abhaengig`, `8` `board_wipe`; `79` im aktiven Deck; `13` Schieds-Reviews eingebettet. `v2.1` & `pooled.jsonl` unberührt; `RUF046` im M5-Commit bereinigt. |
| **M4** | Studio-Integration Teil 1 (additiv: `card_understanding_v4.py`, `understanding_field_v4.py`, `web.py`-Routen, `kartenverstaendnis.js` `boxV4`/`fillV4`, `tierliste.js`/`app.js` Modals & Tests) | `DONE` | `src/commander_lab/studio/card_understanding_v4.py`, `src/commander_lab/studio/understanding_field_v4.py`, `src/commander_lab/studio/web.py`, `src/commander_lab/studio/static/{kartenverstaendnis,tierliste,app}.js`, `tests/unit/test_studio_understanding_v4.py` | `3ebfa988` | Additiv über `GET /api/understanding/v4` & `GET /api/cards/{id}/understanding/v4` + Modal-Box. Archiviertes `v2.1` unberührt; `1844/1844` `URTEIL`-Zahlenverträge grün. |
| **M5** | Schicht-2- & Schicht-3-Vorbereitung: Owner-Mini-Kalibrationsbogen (`36` Karten + `24` Paare) + Schicht-2-BWS/Bradley-Terry-Tooling + Frozen Shortlist (`n = 178`) + Subpaket-Kontext-Liste (`n = 23`) | `DONE` | `docs/analysis-reports/chulane_owner_kalibration_20261207.md`, `stage3_owner_kalibration_key_20261207.json`, `scripts/analysis/rating_v4_stage2_bws.py`, `stage2_slot_bws/` (`24` Dateien / `354` Tupel), `stage2_context_addon/` (`23` Karten, `16` im Deck), `tests/unit/test_rating_v4_stage2_bws.py` | `351beafc` | `0` Score-Leaks in allen `24` BWS-Dateien, Kontext-Eingabe & Owner-Bogen (`DIRECTLY_VERIFIED`); `ruff` grün; `14 passed`. |
| **M6** | Schicht-2-Ausführung: Subpaket-Kontext-Add-on (`23` Karten × 3 Pässe) + rollen-interne `PRePair`-BWS-Läufe auf `n = 178` Shortlist (`12/12` Buckets, `24/24` Pässe, `354` Tupel, `1.762` implizite Paare) | `DONE` | `stage2_context_addon/context_addon_summary.json` + `SHA256SUMS_context_runs`, `stage2_slot_bws/{runs/,bws_fit_results.json,bws_fits_summary.json,SHA256SUMS_bws_runs}`, `docs/analysis-reports/chulane_rating_v4_1_stage2_auswertung_20261207.md` | `6190d837`..`6f7da038` (`#2108` `7490592802`, `7497501940`) | `0` Validierungsfehler, `0` Leaks. Mittlere Split-Half-Spearman **`ρ = 0,9278`** (`0,8286`–`1,0000`, `n = 11` Buckets mit `≥ 3` Karten; Bootstrap `500` Ziehungen). Isolations-Ehrlichkeit: `3/3` Kontext- & `16/24` BWS-Pässe meldeten `run_command=0`; bei den letzten `8/24` BWS-Pässen vor Kontingent-Pause Tool-Zähler ehrlich `UNKNOWN` (Ausgaben valide & stichprobengeprüft). |
| **M7** | Vollständige Tierlist-Überarbeitung (`tierliste_v4.js`, `tierliste.html`, `tierliste.js`, `tierliste.css`, `kartenverstaendnis.js`, `card_understanding_v4.py`, `understanding_field_v4.py`, `web.py`, Tests) — v4.1-Spalte, Filter, Risiko-/Paket-/BWS-Badges, dedizierter Tab `Slot-Vergleich (BWS)` & aufgeräumtes `v2.1`-Archiv | `DONE` | `src/commander_lab/studio/{card_understanding_v4,understanding_field_v4,web}.py`, `src/commander_lab/studio/static/{tierliste_v4.js,tierliste.html,tierliste.js,tierliste.css,kartenverstaendnis.js}`, `tests/unit/test_studio_tierliste_v4.py` | `c4061055` (`#2108` `7497910761`) | Owner-Auftrag 2026-12-07 („kümmer dich vollständig um die überarbeitung der tierlist“). Additiver Endpunkt `GET /api/understanding/v4/stage2`. Streng nach `E15 Q1`: **keine** zweite Buchstaben-Tier-Skala, **nicht** sortierbar (`SORTS` frei), **kein** Indexgewicht, `URTEIL`-Klasse, `SPREAD_FLOOR=8`, `NOISE_GATE=10`, `v2.1` archiviert & unverändert. Lokal `DIRECTLY_VERIFIED`: `56 passed` + `91/91` lauffähige Guards in `test_studio_static_guards.py` + `ruff` + `node --check`. |
| **M8** | Schicht-3-Vorbereitung (`score-owner-sheet` Auswerter + XMage-`SIMULATE`-Tauschplan E1/E2/E3) + normaler Merge `origin/main` (`#2131`) + PR #2132 (volle CI `quality`/`security`/`infrastructure` + `windows-runtime` + Fresh-Context-MATERIAL-Review `PASS`) | `DONE` | `scripts/analysis/rating_v4_stage2_bws.py` (`score-owner-sheet`), `tests/unit/test_rating_v4_stage2_bws.py`, `docs/analysis-reports/chulane_rating_v4_1_simulate_plan_20261207.md` | `29226dda`..`2bef397e`, Merge `38daa3c3` (PR #2132) | Alle Pflichtchecks (`quality`, `security`, `infrastructure`) + `windows-runtime` + `human-seat-real-engine` grün; Fresh-Context-Review `PASS_WITH_NONBLOCKING_NOTES` auf `2bef397e` dokumentiert und nach `main` gemergt. |
| **M9** | Schicht-3-Auswertung (`MENSCH`): Objektive Schicht-0-Inklusion (`n/N`) & Lift im Owner-Bogen ergänzt + vollständig ausgefüllten Bogen (`36/36` Karten, `24/24` Paare) deterministisch ausgewertet & dokumentiert | `DONE` | `docs/analysis-reports/chulane_owner_kalibration_20261207.md`, `data/research/chulane_rubric_v4_20261204/stage3_owner_kalibration_result_20261207.json`, `docs/analysis-reports/chulane_owner_kalibration_auswertung_20261207.md` | *(PR #2133)* | `H_hol`: im ausgewählten Stratum `10/10` innerhalb eines Bands; `H_eff`: explorative 6-Karten-Substitution, keine separate Kontextvalidierung (`0/36` Dual-Band-Antworten). Hohe deskriptive Übereinstimmung mit sichtbarer Nutzung (`ρ = 0,8560`, Lift 1–5 `19/19`); kausaler Einfluss `UNKNOWN`. Tagger-Hinweis: `Imprisoned in the Moon` gehört in `removal`. |

### 2.1 Ausführungsstand SIMULATE und offene Validierung (2026-12-10)

- **Ausgeführt: E1, E2 und E3.** Der [Ergebnisbericht vom 9. Dezember](chulane_simulate_e1_e3_results_20261209.md) ist seit PR #2204 (Main-Commit `358078d3`) im Repo. Er dokumentiert je 1.000 vollständige Paare (2.000 Partien), jeweils gegen das unveränderte Original, ohne gemeldete Spielfehler. E1 lief mit neun statt der im [ursprünglichen Plan](chulane_rating_v4_1_simulate_plan_20261207.md) vorgesehenen zehn Tausche. Die beobachteten Differenzen betrugen −0,4 / +0,7 / +3,3 Prozentpunkte; alle drei Serien blieben nach der vorab festgelegten sequenziellen Regel ohne Entscheidung.
- **Nicht nachgewiesen:** Der Bericht belegt weder einen separaten C-3-Readiness-Audit noch einen Lauf der alternativen Variante E1-Owner. Der ausführliche Pilot-Audit war ausgeschaltet. Kartenkompetenz und Pilotentscheidungen sind dadurch nicht validiert; #2205 bearbeitet einen getrennten Pilot-Evidenzpfad. Die Serien bleiben `SIMULATED_RESULT`, höchstens R1 und ohne Gewicht in der Tierliste.
- **Optionale Vertiefung:** Ein blinder Nachcheck von 12 Karten ohne Nutzungs-Spalten (`cold_start`, `cut_zone`) kann die [Owner-Kalibration](chulane_owner_kalibration_auswertung_20261207.md) ergänzen, identifiziert aber allein keinen kausalen Ankereffekt. Ein separater, nachweislich familienunabhängiger Cutline-Stichprobencheck kann Dissens (`|Δ| ≥ 15`) sichtbar machen; die Familien-Unabhängigkeit von `R3:24–58` und Retest bleibt bis zu neuer Evidenz `UNKNOWN`. Weder Reifegrad noch Rating-Freeze ändern sich dadurch automatisch.

---

## 3. Harte Regeln & Wiederaufnahme-Anleitung für Nachfolge-Agenten

### Unveränderliche Regeln
- Immer `Refs #2108` — **niemals** `Closes #2108`.
- **Keine** KI-Modell-, Hersteller- oder Personennamen in Repo-Dateien oder Commits (`AGENTS.md` §12).
- **Niemals** eingefrorene Daten ändern:
  - `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_inputs/`
  - `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_retest_inputs/`
  - `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/` (inkl. `result_fullrun.json`, SHA-256 `10f9d2fc…`)
  - `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_arbitration/arbitration_inputs/` (`0fd9dcff`)
  - `data/card_understanding/card_understanding_v2_1.jsonl` & `data/research/chulane_rubric_v2_20261118/second_run_full_20261122/pooled.jsonl`
- **Niemals** direkt auf `main` oder `rating-v4/final-pilot-run` pushen — auf `methodenpruefung/rating-v4-synthese-20261207` weiterarbeiten (oder nach Handover per PR integrieren).
- **Nach jedem validierten Meilenstein** diese Datei aktualisieren, committen und pushen!
- **MATERIAL-Review vor PR-Merge (`AGENTS.md` §10):** Vor einem Merge nach `main` sind grüne Pflichtchecks (`quality`, `security`, `infrastructure`) und ein frisches unabhängiges Fresh-Context-Review auf dem exakten Head-SHA erforderlich.

### Lokale Test-Umgebung (Hinweis)
- In der Remote-VM liegt `pytest` unter `/opt/pipx/bin/pytest`, während Projektabhängigkeiten wie `pydantic` unter `/opt/pyenv/versions/3.12.16/lib/python3.12/site-packages` liegen.
- Stdlib-Tests laufen sofort mit:
  ```bash
  PYTHONPATH=src /opt/pipx/bin/pytest --noconftest -q <testdatei>
  ```
- Vollständige Studio-Tests laufen mit:
  ```bash
  PYTHONPATH=src:/opt/pyenv/versions/3.12.16/lib/python3.12/site-packages /opt/pipx/bin/pytest -q <testdatei>
  ```

### M2-Staging-Pins (vor Start der beiden blinden Schieds-Instanzen fixiert, 2026-12-07)
*(Vorgänger-Sitzung `7481725746` beendete ohne geschriebene Schieds-Ausgaben im Repo (`0/2` Dateien); byte-identische eingefrorene Eingaben @ `0fd9dcff` frisch in isolierte `/tmp`-Ordner gestaged.)*

| Instanz | Karten | Isolierter Ordner | Input-SHA-256 (identisch `0fd9dcff`) | Prompt-SHA-256 |
|---|---:|---|---|---|
| `G1` | `7` | `/tmp/v4_final_arbitration/29be461a1858971e` | `d8d1eed1806df3a670fc9ff7bd38f66a6885616ae3bd96bad6c78410a3e97273` | `317d35a999920c6050775973baa042b5c63abda531aa97ea32616b1ec93906c5` |
| `G2` | `6` | `/tmp/v4_final_arbitration/27f0694280384908` | `1c5f3b0c9ef421b75c23dc0ab03ea9f5a618b9b71ac078878a5ba149c9b5db43` | `7fe142ca9278c6b0ed85a370af5906f3625aba98ce14d4d2a5e87a0cef5f5441` |

#### M2-Ergebnis (`DIRECTLY_VERIFIED`, 2026-12-07)
- `arbitration_output_G1.jsonl` SHA-256: `b830fcd44c8edc8129c76cf96610819fbcc488fdb253c7145bfd6c39a0f949d8` (7 Karten / 21 Ratings, 2 markiert auf 1 Karte).
- `arbitration_output_G2.jsonl` SHA-256: `3fccbbe98926b92c7552cb47389488fd6169850207378c184d8108d017e9f4ff` (6 Karten / 18 Ratings, 0 materiell markiert).
- `rating_v4_arbitration.py validate`: `cards=13 schema_errors=0 flagged_ratings=2 non_verbatim_quotes=[]`.
- `rating_v4_arbitration.py decide`: `proposals={'keep': 12, 'manual': 1} pending_lead=0` → `adjudications_fullrun.json = {}` (`0` Streichungen).
- `rating_v4_final_eval.py --require-pin`: alle 192 Hashes & Gates `G1–G11: erfuellt`, `result_fullrun_post_arbitration.json` byte-gleich `result_fullrun.json` (`10f9d2fcdc2eff6b92f84fb26c21167d788f4cab988869e056e208a31daf1d35`; Original unberührt).
- **Trefferquote gegen blindes 80-Claim-Audit (`2/2` erkannt):**
  - `Spirit Mantle` (`CLAIM-59`, `G1`): Blinde Instanz erkannte **CR 702.16b** (Schutz vor Kreaturen blockiert Chulanes `{3},{T}`-Ziel-Fähigkeit, CR 115.1c) eigenständig bei **`R3` (Slot 3)** **und zusätzlich bei `R2` (Slot 1)** (nur `R1`/Slot 2 korrekt). Gemäß vorab fixierter Regel 4 (`≥ 2` markierte Ratings ⇒ keine automatische Streichung, da sonst `n = 1`) Entscheid **`keep_manual_flagged`**: `G_ref = 13,05` (identisch zu sauberem `R1` allein!), `G_hol`-Median `30` vs. sauberem `R1 = 25` (`Δ = 5 < NOISE_GATE = 10`), transparent in `v4.1` markiert.
  - `Refute` (`CLAIM-28`, `G2`): Blinde Instanz erkannte eigenständig die ungenaue Aussage in `rule_claims` von **`R3` (Slot 1)** (CR 101.2 / 608.2b: unkonterbarer Spruch bleibt legales Ziel, Loot löst trotzdem auf) und stufte sie korrekt als **nicht materiell** ein (`R3` gibt höchsten Score `G_ref = 52,85` / `G_hol = 55` ohne Bezug auf Unkonterbarkeit in Notizen/Begründung) ⇒ Entscheid **`keep`** (mit Claim-Hinweis in `v4.1`).
  - Alle `11/11` Karten mit `spannweite_pre ≥ 15` (`Culling Dais` [mit immateriellem Wortfehler „destroying“ statt „sacrifice“ in `R2`-`rule_claims`], `Duelist's Heritage`, `Farewell`, `Innocuous Researcher`, `Killer Service`, `Micromancer`, `Open the Armory`, `Spider-Man, Web-Slinger`, `Splendid Reclamation`, `Staggering Insight`, `Treasure Hunt`) wurden als reine **Gewichtungs-/Geschmacksstreuung** ohne materiellen Regelfehler bestätigt (`keep`, `unscharf` bleibt erhalten).

### Namens-Hygiene-Schnellcheck (vor jedem Commit)
Vor jedem Commit prüfen, dass neue Dateien und Commit-Nachrichten **keine** KI-Modellnamen, Anbieternamen, Personennamen oder `Closes #`-Verweise enthalten (`AGENTS.md` §10 & §12).

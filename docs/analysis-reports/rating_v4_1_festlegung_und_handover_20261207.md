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
| **M1** | Verbindliche Festlegung & Übergabe-Ledger + `#2108` Claim / Owner-Go-Protokoll | `IN_PROGRESS` | `rating_v4_1_festlegung_und_handover_20261207.md` (diese Datei) | *(dieser Commit)* | Nach Commit sofort auf `#2108` verlinken. |
| **M2** | Blinder 13-Karten-Schiedslauf (`G1`: 7 Karten, `G2`: 6 Karten) gemäß Vorab-Protokoll `7481725746` (`0fd9dcff`) + Validierung + Lead-Bestätigung + Post-Adjudication-Auswertung | `IN_PROGRESS` | `fullrun_arbitration/arbitration_run/`, `SHA256SUMS_arbitration_freeze`, `run_log_arbitration.json`, `lead_confirmations.json`, `adjudications_fullrun.json`, `auswertung/result_fullrun_post_arbitration.json` | *(offen)* | G1/G2 gestaged; siehe §3. Frozen `result_fullrun.json` **nie** überschreiben! |
| **M3** | Deterministischer Bau von `data/card_understanding/card_understanding_v4.jsonl` (922 Karten) + `.meta.json` + `SHA256SUMS` + Builder-Skript + Unit-Tests | `OPEN` | `scripts/analysis/build_card_understanding_v4.py`, `data/card_understanding/card_understanding_v4.jsonl`, `data/card_understanding/card_understanding_v4.meta.json`, `tests/unit/test_card_understanding_v4_build.py` | *(offen)* | Muss byte-deterministisch aus eingefrorenen v4-Daten + M2-Adjudikation + `chulane_current.txt` bauen. `v2.1` & `pooled.jsonl` bleiben unberührt! |
| **M4** | Studio-Integration (`card_understanding.py`, `understanding_field.py`, Frontend-Anzeige & Tests) | `OPEN` | `src/commander_lab/studio/card_understanding.py`, `src/commander_lab/studio/understanding_field.py`, Frontend-Dateien, Studio-Unit-Tests | *(offen)* | Alle bestehenden Verträge (`URTEIL`, nicht sortierbar, kein Indexgewicht, `SPREAD_FLOOR=8`, `NOISE_GATE=10`, Chulane Bracket 3) wahren. |
| **M5** | Schicht-2- & Schicht-3-Vorbereitung: Owner-Mini-Kalibrationsbogen (`36` Karten + `24` Paare) + Schicht-2-BWS/Bradley-Terry-Tooling + Frozen Shortlist (`n = 178`) + Subpaket-Kontext-Liste | `OPEN` | `docs/analysis-reports/chulane_owner_kalibration_20261207.md`, `scripts/analysis/rating_v4_stage2_bws.py`, `data/research/chulane_rubric_v4_20261204/stage2_slot_bws/`, `tests/unit/test_rating_v4_stage2_bws.py` | *(offen)* | Rein deterministisch (Standardbibliothek), 4er-BWS mit Positions-Balance & Bradley-Terry-MLE. |
| **M6** | Schicht-2-Ausführung: Subpaket-Kontext-Add-on (~20–35 Karten) + rollen-interne `PRePair`-BWS-Läufe auf `n = 178` Shortlist (in Wellen committen & pushen) | `OPEN` | `data/research/chulane_rubric_v4_20261204/stage2_slot_bws/runs/` | *(offen)* | Jede Welle separat validieren, einfrieren, committen & pushen! Danach Abschluss-Audit & PR vorbereiten. |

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

*(Falls M2 in einer späteren Sitzung ohne `/tmp` neu gestartet werden muss: `python3 scripts/analysis/rating_v4_arbitration.py stage --group 1` und `--group 2` ausführen, neue Prompt-Hashes auf `#2108` vorab melden und `validate` + `decide` laufen lassen.)*

### Namens-Hygiene-Schnellcheck (vor jedem Commit)
Vor jedem Commit prüfen, dass neue Dateien und Commit-Nachrichten **keine** KI-Modellnamen, Anbieternamen, Personennamen oder `Closes #`-Verweise enthalten (`AGENTS.md` §10 & §12).

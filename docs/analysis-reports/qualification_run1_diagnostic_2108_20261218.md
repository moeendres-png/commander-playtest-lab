# #2108 · Qualifikationslauf 1: Fail-Closed-Diagnosebericht & Kalibrations-Nachbesserung (2026-12-18)

**Gesamtergebnis Lauf 1:** **`STOP` (`FAIL` über alle 4 Tracks)** — Keine nachträgliche Score-Verschiebung, keine Gate-Aufweichung, keine S–F-Freigabe. Alle `63` realen Oracle-IDs aus Lauf 1 (`48` Track-1-Nichtländer + `15` Track-2-Holdout-Länder) werden dauerhaft als vorbelastet aus Lauf 2 ausgeschlossen (`run1_exposed_oracle_ids.json`, lokal außerhalb von Git versiegelt).

---

## 1. Beobachtete Aggregat-Kennzahlen (Lauf 1, zwei unabhängige Modellfamilien A und B)

Beide unabhängigen Rater-Antwortpakete waren vollständig und schema-konform (`48/48` Nonland, `12/12` L2, `24/24` L4, `15/15` Holdout ohne fehlende Aliase oder Bracket-Verstöße). Während die Rangkorrelation zwischen Modellfamilie A und Modellfamilie B hoch lag, scheiterten sämtliche Roh-Abstandsschwellen (`|A - B| <= 10`) an einer ausgeprägten einseitigen Skalenverschiebung (`B > A` auf `77/85` realen bzw. synthetischen Nicht-HOLD-Karten, `0/85` Fälle `A > B`, `8/85` Gleichstände) sowie an zwei Regeltext-Defekten bei synthetischen L4-Karten:

| Track / Panel | N | Konform (`|A-B|<=10`) | gate_bar | Schwer (`>=20`) | `B > A` / `A == B` / `A > B` | Mittel A / Mittel B | Pearson `r` / Spearman `ρ` | Status |
| --- | ---: | ---: | --- | ---: | --- | ---: | ---: | --- |
| **Track 1 Gesamt (Nonland)** | 48 | 27 / 48 | 4× (`>=10/12`, `<=2` schwer) | 15 / 48 | 42 / 6 / 0 | 24.3 / 36.1 | 0.8895 / 0.8971 | **FAIL** |
| — `chulane_p1` | 12 | 5 / 12 | `>=10/12` | 5 / 12 | 11 / 1 / 0 | 18.3 / 33.3 | 0.8804 / 0.8804 | **FAIL** |
| — `chulane_p2` | 12 | 6 / 12 | `>=10/12` | 4 / 12 | 12 / 0 / 0 | 27.1 / 40.0 | 0.9067 / 0.9326 | **FAIL** |
| — `tam_p1` | 12 | 9 / 12 | `>=10/12` | 2 / 12 | 9 / 3 / 0 | 30.4 / 38.8 | 0.9392 / 0.9146 | **FAIL** |
| — `tam_p2` | 12 | 7 / 12 | `>=10/12` | 4 / 12 | 10 / 2 / 0 | 21.3 / 32.5 | 0.9123 / 0.9044 | **FAIL** |
| **Track 2 L2 (Szenarien)** | 12 | 9 / 12 (`12/12` Dir + Range) | `12 / 12` | 1 / 12 | 8 / 2 / 2 | 52.1 / 58.3 | 0.9769 / 0.9842 | **FAIL** |
| **Track 2 L4 (Synthetisch)** | 24 | 13 / 22 (`2` HOLDs) | `>=10/12` je Panel, `0` HOLD | 6 / 22 | 20 / 2 / 0 | 52.0 / 63.9 | 0.9324 / 0.9332 | **FAIL** |
| — L4 Panel 1 | 12 | 7 / 12 (`1` HOLD) | `>=10/12`, `0` HOLD | 4 / 11 | 10 / 1 / 0 | 53.2 / 65.0 | 0.8981 / 0.8760 | **FAIL** |
| — L4 Panel 2 | 12 | 6 / 12 (`1` HOLD) | `>=10/12`, `0` HOLD | 2 / 11 | 10 / 1 / 0 | 50.9 / 62.7 | 0.9571 / 0.9446 | **FAIL** |
| **Track 2 Holdout (Real TAM)** | 15 | 2 / 15 | `>=13 / 15` | 8 / 15 | 15 / 0 / 0 | 19.3 / 40.0 | 0.7877 / 0.5272 | **FAIL** |

- **L2-Einordnungsbefund:** Alle `12/12` L2-Szenarien trafen bei **beiden** Ratern den vorgegebenen `[min_h, max_h]`-Zielbereich und `12/12` die registrierte `expected_direction` (inklusive `neutral`); lediglich bei drei Niedrig-bis-Mittelbereichs-Szenarien (`L2-03`, `L2-09`, `L2-10`) überschritt der Paar-Abstand `10` Punkte (`15–20`).

---

## 2. Identifizierte Ursachen

1. **Fehlende 7-Band-Rubrikanker im Kit-Prompt (`_render_rater_prompt_markdown`):** Die generierten Turnkey-Prompts enthielten lediglich das JSONL-Schema ohne die verbindlichen 7 Ankerbänder (`0–10` *fails* bis `90–100` *exceptional*) aus [`first_read_2108.md`](first_read_2108.md) bzw. [`rating_v4_phase1_bewertungsmodell_20261204.md`](rating_v4_phase1_bewertungsmodell_20261204.md) §9 sowie ohne operative Grenzregel für `player_scaling`-Schwellwerte (`>= 5` Punkte Delta über 4–8 Plätze). Dadurch legten Familie A und Familie B die 0–100-Skala systematisch um `~12–21` Punkte versetzt an.
2. **Echte Regeltext-Mängel in zwei synthetischen L4-Ländern + L2-10-Titel:**
   - `SYN-L4-08` (*Amber Silt Terraces*): *"enters tapped unless it is turn three or later"* ließ unbestimmt zwischen globaler Spielzugzahl (CR 500.1) und dem eigenen dritten Zug → berechtigtes `HOLD` (`semantics_ok: false`) durch Familie A.
   - `SYN-L4-22` (*Tablewatch Citadel*): *"Whenever two or more opponents control an attacking creature during combat"* ist im regulären Free-for-All-Commander (CR 506.2–506.4) mechanisch unmöglich → berechtigtes `HOLD` (`semantics_ok: false`) durch Familie A.
   - `L2-10`: Titel nannte ein *Storage-Counter Dual*, während der Regeltext ein getapptes Mono-Weiß-Opferland definierte.
3. **Alphabetische Nonland-Auswahlverzerrung (`pool[:4]`):** `_select_commander_nonlands` sortierte Kandidaten alphabetisch nach Kartenname, wodurch Lauf 1 überwiegend Karten mit Anfangsbuchstaben `"A"` / Ziffern auswählte statt einer deterministischen Seeded-Stichprobe über den Pool.
4. **Fehlender Anti-Bias-Schutz in `adjudicate()`:** [`first_read_2108.py`](../../scripts/analysis/first_read_2108.py) erzwingt `max(higher_a, higher_b) <= 8` je 12er-Panel; diese Prüfung fehlte noch in [`qualification_kit_2108.py`](../../scripts/analysis/qualification_kit_2108.py).

---

## 3. Mathematische Kapazitätsprüfung für reale Nichtstandardländer nach Lauf 1

Nach Abzug der `9,111` historisch vorbelasteten Identitäten sowie der `63` in Lauf 1 verbrauchten realen Oracle-IDs (`9,174` ausgeschlossen) verbleiben innerhalb der **budget-gefilterten relevanten Kartenpools** (`relevante_karten_chulane.jsonl`, `relevante_karten_tam.jsonl`) **genau `0`** unvorbelastete reale Nichtstandardländer. Selbst ohne Budgetgrenze liegen in der überbudgetären TAM-Restmenge lediglich **`16`** unvorbelastete Papier-Nichtstandardländer (> 5 €, außerhalb des aktiven Zukauf-Budgets), während unter den eingefrorenen Direktmana-Landprädikaten (`0` / `0` / `0`) und L1-Klassen weiterhin keine ausreichenden Panel-Kapazitäten (`>= 8` pro Klasse) mehr bestehen.

Demgegenüber stehen nach Ausschluss aller `9,174` vorbelasteten Identitäten weiterhin exakt **`10,827` Chulane-** und **`22,195` TAM-unvorbelastete Nichtländer** (`22,195` in der Vereinigung) zur Verfügung. Gemäß dem bereits freigegebenen phasenweisen **Option-L3-Pfad (`nonland_only_l3`)** wird Lauf 2 deshalb mit vollständig neu gezogenen, doppelt verblindeten Nonland-Panels (`48` frische Karten) durchgeführt, während die Land-Lane auf `HOLD` bleibt (bzw. eine rein synthetische `L2 + L4`-Qualifikation ohne reales Land-Holdout nur mit ausdrücklicher Owner-Entscheidung aktiviert würde).

---

## 4. Umgesetzte Nachbesserungen (Kit v2, `qualification_kit_2108.py`)

1. Einbettung der vollständigen 7-Band-`0–100`-Ankerrubrik (`0–10` bis `90–100`), Anti-Stauchungs-Hinweis sowie konkreter `player_scaling`-Schwellwert- & Schema-Regeln in beide blinden Turnkey-Prompts (`PROMPTS_RATER_A.md` & `PROMPTS_EXTERN_RATER_B.md`).
2. Korrektur von `L2-10`-Titel, `SYN-L4-08` (*"enters tapped during your first and second turns of the game"*) und `SYN-L4-22` (*"Whenever an opponent attacks one or more of your opponents with two or more creatures, untap this land"*).
3. Umstellung der Nonland-Auswahl auf deterministische SHA-256-Seed-Sortierung (`seed:select:commander:oracle_id`) und Ergänzung von `extra_exclude_ids` / `--extra-exclude-file`, um Vorlauf-Expositionen sicher auszuschließen.
4. Durchsetzung des `first_read_2108`-Anti-Verzerrungs-Gates (`TRACK1_ONE_SIDED_MAX = 8`) in `adjudicate()`, damit einseitige `9+`-von-`12`-Abweichungen auch innerhalb `<= 10` Fail-Closed abgewiesen werden (`STOP`).

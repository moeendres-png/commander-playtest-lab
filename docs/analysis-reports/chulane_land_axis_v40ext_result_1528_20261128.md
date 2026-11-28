# `#1528`: Verlängerung Arm `V40` vs. `B36` (+240 Paare, Seeds `12060..12119`, 2026-11-28)

Refs #1528, #1524, #1167.

Alle Zahlen sind lokale Echt-Engine-Messungen am Owner-PC (`SIMULATED_RESULT`, kein Qualifikations- oder CI-Beleg, Zustand `BRIDGE_AHEAD_OF_QUALIFICATION`). Nichts davon fließt je in die Tierliste.

## 1. Auftrag und Bindung

- **Owner-Entscheid 2026-11-28 (Wortlaut, #1528 Kommentar 7237333442):** „D2: 1 nur 40“. Nur `V40` wird verlängert, +240 rotierte Paare in einem disjunkten Seed-Block gegen `B36`; `V38` nicht.
- **Vorab-Schwelle (aus dem Plan `chulane_land_axis_plan_1528_20261124.md`):** Empfehlung für `V40` nur, wenn die Kontrollen bestanden sind (Plan-Bedingung 1.2: `N36`, `P27` und die hypergeometrische Gegenprobe, für die erste Serie `PASS` laut Ergebnisbericht §1) und das `95-%`-CI der Differenz ganz über `0` liegt und die Differenz mindestens `+3 pp` beträgt.
- **Herkunft der Verlängerung:** Der Plan enthält keine Klausel zu Verlängerung oder Poolen (§4: `budget_pairs = 240`, `purpose = confirmation`). Die Verlängerung war im Ergebnisbericht §5 als offene Option genannt und ist allein durch den Owner-Entscheid D2 gedeckt. Der neue Block ist deshalb ein eigener Bestätigungsblock mit frischen Seeds; die gepoolte Spalte ist **nicht vorregistriert und nur beschreibend** (zweiter Blick nach einem Zwischenergebnis, ohne Korrektur dafür).
- **Erste Serie:** `chulane_land_axis_results_1528_20261127.md` (`V40` `+5,000 pp`, CI `[−2,014; +12,014]`, Holm `0,318074`).

## 2. Umgebung und Provenienz

- **Code-Stand:** sauberer Klon, detached auf `origin/main` `d021ebb492e8cd95f6488eeef783d8939130fdd9` (erste Serie: `f13666f2`). `commander_lab.__file__` aus diesem Klon.
- **Engine-Pin:** `f4d12f6e8066203fba7aa38bd35ea3358117393d` · **Bridge-JAR SHA-256:** `b184148260a46865092bb105bf1fd566af1cc9e349c173ebe19c39394dc38d5f` (identisch zur ersten Serie) · **Pilot-Fingerabdruck:** `51818f6859adb2aef8d79f879934f1e7efe6564a0be8fad1d2c896f0242b4a9f` (identisch).
- **Decks:** Hashes von `B36`, `V40` und den drei Precons identisch zur ersten Serie (gegen die Spiel-Header geprüft); `data/decks/precons` seit `f13666f2` unverändert.
- **Befehl:** `compare-decks --base-deck chulane_b36.json --variant-deck chulane_v40.json --opponent precons/2026_lorehold_spirit.json --opponent precons/2024_animated_army.json --opponent precons/2022_token_triumph.json --pairs 240 --look-every 240 --base-seed 12060 --rotate-seats --series-id chulane-1528-v40ext --workers 6 --games-per-jvm 20 --record-pilot-audit` mit `COMMANDER_LAB_STUDIO_SERIES_POOL=0`. Ohne `--reuse-baseline`, weil es für `12060..12119` keine `B36`-Basispartien gab.
- **Datenordner (außerhalb des Repos):** `$HOME/studio-messung-1528-v40ext/` · `v40ext_summary.json` SHA-256 `ec71658c9243726ab4a7fe06090429c168ad4989da86535ee4083bb3aed00ffb` · Auswertung `private/v40ext_analysis.json` (SHA-256 nicht übermittelt: `UNKNOWN`, wird mit den Gültigkeitsprüfungen nachgereicht).
- **Lauf:** `240/240` Paare, `480/480` Partien, `0` fehlgeschlagen, `0` zensiert; Wandzeit `3005 s` (09:39:35Z bis 10:29:40Z).

## 3. Ergebnis

| Kennzahl | Neuer Block `12060..12119` | Gepoolt mit der ersten Serie (`12000..12119`) |
|---|---|---|
| `B36` Siege | `30/240 = 12,50 %` | `63/480 = 13,13 %` |
| `V40` Siege | `26/240 = 10,83 %` | `71/480 = 14,79 %` |
| Differenz (`V40 − B36`) | **`−1,667 pp`** | **`+1,667 pp`** |
| `95-%`-Cluster-t-CI | `[−7,596; +4,263] pp` (`df = 59`) | `[−2,899; +6,232] pp` (`df = 119`) |
| `p` (zweiseitig) / Holm (Familie mit `V38`, `p = 0,391`) | `0,576` / `0,782` | `0,471` / `0,782` |
| Diskordante Paare | `50/240` (`23 V : 27 B`) | `112/480` (`60 V : 52 B`) |
| Status | `NOT_DECIDED` | beschreibend, keine Entscheidung |

- Das Auswerteskript reproduziert die Zahlen der ersten Serie exakt (`+5,000 pp`, `[−2,014; +12,014]`, Holm `0,318074`).
- **Sitzkurve des neuen Blocks** (je `480` Partien): Sitz 1–4 = `28,5 % / 23,1 % / 27,5 % / 20,4 %` (Zähler nicht übermittelt: `UNKNOWN`; die Anteile summieren sich auf `99,5 %`).
- **Vom Plan verlangte Gültigkeitsprüfungen für den neuen Block:** hypergeometrische Gegenprobe der ersten Hand für `B36` und `V40` (Plan §3) `NOT_RUN`; `pilot_omissions` (Plan §4.3) `NOT_RUN`; Nachweisgrenze `y_pp` (Plan §1, §4.3) `NOT_RUN`. Sie werden aus den vorhandenen Partien nachgereicht; bis dahin gilt der neue Block als nicht vollständig validiert.

## 4. Bewertung gegen die Vorab-Schwelle

**Nicht erfüllt**, weder im neuen Block noch gepoolt: Das CI schließt in beiden Fällen `0` ein, und der gepoolte Schätzwert `+1,667 pp` liegt unter `+3 pp`. Das `+5-pp`-Signal der ersten Serie hat sich nicht bestätigt. Für Chulane gibt es aus dieser Achse **keine Empfehlung**, die Landzahl von `36` zu ändern. Die gepoolte Zahl ist nur beschreibend (nicht vorregistriert, siehe §1). Die fehlenden Gültigkeitsprüfungen (§3) können die Schlussfolgerung nicht umkehren: auch ein bestandenes Prüfpaket ließe die Schwelle unerfüllt.

## 5. Pilot-Audit `#1524` (Stichprobe): `NOT_RUN`

- Der Plan wurde vor dem ersten Spiel geschrieben: `pilot_audit_sample plan --seed 20261128 --tested-deck-id custom/chulane-v40` (09:39:21Z), `plan.json` SHA-256 `2abf0a9f63e037c80c2638c936c18cf773bc121334947b6fc2ad6eb7e9f76141`.
- `pilot_audit_sample sample` brach mit Exit 3 ab: „tested deck_id 'custom/chulane-v40' must match exactly one seat per game“. Der Audit-Ordner enthält auch die `240` `B36`-Basispartien, in denen `V40` nicht sitzt. Deshalb gibt es noch keine `sample_key.json` und keine Annotationsbögen (`UNKNOWN`).
- **Nächster Schritt:** das Werkzeug überspringt Partien ohne das getestete Deck und meldet ihre Zahl (eigener PR mit Test), danach `sample` mit demselben Plan, Seed und Ordner neu ausführen. Plan und Daten bleiben unverändert.

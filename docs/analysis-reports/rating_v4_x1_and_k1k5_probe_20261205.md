# Rating v4: Gate-Prüfung Runde 1, Fremdfamilien-Lauf X1 und blinde K1–K5-Gegenprobe (2026-12-05)

- **Stand:** Refs `#2108`. Erstellt nach Übernahme der alleinigen Projektleitung auf `main` @ `222c3aba`.
- **Namenskonvention (`AGENTS.md` §12):** Keine Modell-, Hersteller- oder Personennamen in Repo-Dateien. Exakte Modell-IDs, Hashes vor Start und Laufprotokolle stehen ausschließlich in den datierten Kommentaren auf `#2108` (`7441668522`, `7441692049`, `7441913733`, `7441980286`, `7442635736`).
- **Eingefrorene Rohdaten dieser Prüfung:**
  - Runde-1-Fremdfamilie `X1` (v4-Schema): `data/research/chulane_rubric_v4_20261204/pilot/r1/pilot_a_run_with_x/`
  - Blinde K1–K5-Gegenprobe `X_k1k5` (dieselben 100 Runde-1-Karten): `data/research/chulane_rubric_v4_20261204/pilot/r1/k1k5_probe/`

---

## 1. Unabhängige Gate-Prüfung Anpassungsrunde 1 — Verdikt: `BLOCKER`

Alle Kennzahlen wurden direkt aus `data/research/chulane_rubric_v4_20261204/pilot/r1/pilot_a_run/raterdir/v4_output_*.jsonl` nachgerechnet (`36/36` Freeze-Prüfsummen und `3/3` Auswertungs-Prüfsummen exakt verifiziert; `DIRECTLY_VERIFIED`).

- **Reproduzierte Gates (`n = 89` gemeinsame Nicht-Anker):** `S1 = 0,9116` (`[0,875; 0,939]`), `S2a = 4,87 %` (`A–B 0,0 %`, `A–C 5,6 %`, `B–C 9,0 %`), `S2b = 0,911 / 0,883`, `S3 = VERFEHLT` (`A–B −3,65`, `−0,229 SD`, `z = 2,86`), `S5 = 4,565` (23 Terme), `S6/S8/S9/K1/FM` formal erfüllt, formale Sperre **`A8`** (`kein Schluss`) durch nachgetragenen Welle-B-Neustart.
- **S5 ohne geleakten `Sol Ring T = 25`-Term (Regel P4, 22 Terme):** Panel-Median **`4,773`** (A `3,409`, B `5,455`, **C `8,409`** — C einzeln klar über 6,0).
- **FM2-Lücke:** `n = 0` in Runde 1 (ungeprüft).
- **Rater-C-Klumpung:** `49,4 %` aller Kriterienwerte von C liegen trotz Regel 10 auf `{25, 50, 75}` (vs. A `25,3 %`, B `22,3 %`); alle `13/13` großen Sprünge `≥ 15` liegen ausschließlich in C-Paaren.
- **Skalenkompression (`Dissens 1`):** Panel-Median (`n = 89` Nicht-Anker) `SD(H_v4) = 15,85` vs. `SD(H_frei) = 19,31` (`−17,9 %`; alle 99 Karten: `16,83` vs. `21,31`, `−21,0 %`); Maximum über alle 99 Karten **`69,5`** (`0` Karten `≥ 70`; `Sol Ring = 69,5` vs. `H_frei = 95,0`, `Command Tower = 63,5` vs. `H_frei = 95,0`, nur 1 Punkt über `Simic Growth Chamber = 62,5`); SD-skaliertes `S2a = 6,4 % > 5,0 %`.
- **Gate-Verdikt:** **`BLOCKER`** gegen jeden Übergang in Stufe P-B oder Vollauf unter `H_v4`.

## 2. Prüfung der P2-Hypothese zu S3 (A–B) — Ehrliche Selbstkorrektur

Die Kriterienzerlegung von `A − B` (Kontrast Kreaturen `n = 49` minus Nicht-Kreatur-Spells `n = 30`) zeigt:
- `E` (`× 0,3`): Kreaturen `−2,551` vs. Nicht-Kreaturen `+3,000` → Kontrast `−5,551` (gewichteter Beitrag **`−1,665`**).
- `R` (`× 0,2`): Kreaturen `−0,510` vs. Nicht-Kreaturen `+7,667` → Kontrast `−8,177` (gewichteter Beitrag **`−1,635`**).
- Übrige Kriterien: `F −0,426`, `T −0,347`, `K +0,224`, `N −0,097`.

Gezielter Test auf den 49 Kreaturen: `FM1`-Körper (`n = 8`) haben nur `dE = −0,62`, `dH_v4 = −0,38`; Kreaturen mit `P2`/Body-Line-Bezug (`n = 16`) `dE = −1,56`, `dH_v4 = −0,44`; **übrige Nicht-FM1-Kreaturen (`n = 41`) tragen `dE = −2,93`**. Die P2-Körperlinie ist damit **nicht** der Alleintreiber von S3; die Schere teilt sich 50/50 auf (1) breite `E`-Abweichung regulärer Kreaturen vs. reaktiver Nicht-Kreaturen und (2) `R`-Abweichung ziel-/bedingungsgebundener Nicht-Kreaturen.

## 3. Protokollkonformer Fremdfamilien-Lauf `Rater X` (`X1`, v4-Schema, Runde 1)

Sechs frische, isolierte Instanzen der anderen Modellfamilie (`X:1` bis `X:6`, `19/19` gültige Karten je Charge = `114/114`, `0` Verweis-Treffer, `0` Neustarts; ausgewertet über den unveränderten Runden-Wrapper `rating_v4_round_eval.py --round r1 pilot`, Wrapper-SHA-256 `60827958…`, mit dem unveränderten Evaluator `rating_v4_eval.py`, Skript-SHA-256 `5e102c53…`).

- **Offizielle `X1`-Kennzahlen (`n = 90` gegen Panel-Median `A/B/C`):**
  - `ICC(2,1) = 0,931` (`[0,90; 0,95]`, Vollauf-Schwelle `≥ 0,85 / ≥ 0,78`)
  - `Spearman = 0,949` (Schwelle `≥ 0,85`)
  - Mittlere Verschiebung `X − Panel = −1,406` (Schwelle `≤ 6,0`)
  - Große Sprünge `|Δ| ≥ 15 = 2,2 %` (`2/90`, Schwelle `≤ 12 %`)
  - Anker-MAE von `X` allein: **`3,478`** (ohne `Sol Ring T`: **`3,636`**); Klumpung `{25, 50, 75}`: **`17,0 %`** (niedrigster Wert aller 4 Rater).

| Panel / Paar (`n = 89` Nicht-Anker) | `ICC(2,1)` | `S2a` (`\|Δ\| ≥ 15`) | `S2b` Spearman (Mittel / Min) | `S5` Anker-MAE (alle / ohne `Sol Ring T`) | `S3`-Kontrast (`z`) |
|---|---:|---:|---|---|---|
| Panel `A + B + C` (Alt) | `0,9116` | `4,87 %` | `0,9111` / `0,8833` | `4,565` / `4,773` | A–B `−3,65` (`2,86`, FAIL) |
| **Panel `A + B + X` (Gegenentwurf)** | **`0,9354`** | **`2,62 %`** | **`0,9456` / `0,9227`** | **`2,826` / `2,955`** | **A–X `−0,17` (`0,11`)**, B–X `+3,47` (`1,86`) |

**Schlüsselbefund:** Die beiden großen Stufen über **zwei verschiedene Modellfamilien** (`A` und `X`) zeigen **`ICC = 0,9412`**, **`ρ = 0,9515`**, `2/89` (`2,25 %`) Sprünge ≥ 15 und **`S3 = −0,17` Punkte (`z = 0,11`) — null Kartenart-Versatz!** Zugleich belegt `X` die mathematische Kompression von `H_v4`: trotz perfekter Kriterienwerte für `Command Tower` (`E=100, F=50, T=0, R=100, K=0, N=0`, `H_frei = 95,0`) zwingt `H_v4` die Karte auf **`65,0`** (`Sol Ring = 69,5`, `max = 72,0`).

## 4. Getrennte blinde K1–K5 + `N_risk`-Gegenprobe (`X_k1k5`, dieselben 100 Runde-1-Karten)

Sieben frische, isolierte Instanzen (`14–15` Karten je Charge, `100/100` gültige Karten, `0` Schemafehler, `0` Verweis-/Popularitätstreffer, **0 Pool-Kartennamen im Guide**).

- **Anti-Kompression (`G1`):** `SD(G_ref) = 24,04` (90 Nicht-Anker) / `27,37` (alle 100), **`max = 100,0`**, **`min = 0,0`** — Skalenkompression vollständig beseitigt!
- **Spitzenkarten & Länder:** `Command Tower = 100,0`, `Sol Ring = 98,1`, `Swords to Plowshares = 95,7`, `Sakura-Tribe Elder = 86,5`, `Faerie Mastermind = 84,3`, `Arcane Signet = 83,3`, `Tireless Tracker = 82,4`, `Felidar Retreat = 82,2`, `Simic Growth Chamber = 77,4` (klar 22,6 Punkte unter `Command Tower`), alle 12 Länder ohne eine einzige Inversion geordnet (`100,0 → 3,9`).
- **Formel-Kohärenz ohne Gewichts-Kenntnis (`G_hol − G_ref`):** Mittel `+0,85`, `MAD = 4,62`, nur `2/100` Karten mit `|Δ| > 12`.
- **Klumpung `{25, 50, 75}`:** **`38/500 = 7,6 %`** über die fünf `0..100`-Kriterien `K1, K2, K4, K5, N_risk` (inkl. `K3`: `42/600 = 7,0 %`).
- **Fehlermodi & Textzwillinge:** Alle `8/8` FM1-Körper liegen bei `0,0–6,0` (0 Verstöße); Textzwillinge in getrennten Chargen: `Sylvan Ranger (54,0)` vs. `Environmental Scientist (54,3)` (`|Δ| = 0,3`), `Whoosh! (60,2)` vs. `Into the Roil (58,0)` (`|Δ| = 2,2`).
- **Fremdfamilien-Konkordanz gegen unkomprimiertes `H_frei` von Familie 1 (`A`):** `Spearman = 0,8934`, `ICC(2,1) = 0,8895`, Versatz `−0,48` Punkte (`n = 99`).

## 5. Ehrliche Umgebungsgrenzen (`S8`)

Die genutzte Remote-Umgebung materialisiert keine Subagent-Transkripte auf Platte (`UNKNOWN`), und die `atime`-Zugriffsprobe meldete bereits beim Scharfstellen `lesezugriff_sichtbar: None` (Canary auf anderem Gerät) sowie eine synchrone 1-Sekunden-Aktualisierung aller 460 Dateien durch einen VM-Hintergrund-Scan (`16:56:22–23Z`, `guard-check` auf dem VM-FS damit `UNKNOWN`). `S8` bleibt damit — wie im bisherigen v4-Verfahren — **Indiz, nicht Beweis** (gestützt auf `0` Verweis-/Popularitätstreffer, isolierte Einweg-Ordner, deaktivierte MCP-/Subagent-Werkzeuge und `0` Guide-Anker-Lecks).

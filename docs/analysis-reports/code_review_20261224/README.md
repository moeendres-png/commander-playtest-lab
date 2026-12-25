# Vollständiges Code-Review vom 2026-12-24

Geprüfter Stand: Lab `19b4f191c`, Engine-Pin `d73c1016a0` (v20). Plan, Status je Befund und Berichtigungen: Issue #2564. Die Berichte sind Befundlisten zu diesem einen Stand, keine Qualifikation.

- **Lesart:** `<Paket>-NN`, Schwere P1 bis P3, `VERIFIED` heißt nachgestellt, `TRACED` heißt nur am Code verfolgt. Vor jeder Korrektur den Befund am aktuellen `main` erneut prüfen.
- **Reihenfolge:**
  1. P1 in PLAY und SIMULATE: R4-01, R4-02, R2-01 bis R2-03, dazu R5-03 und R1-01 (mit R6-07).
  2. P1 der Bridge: erst R7-05, dann R7-01, R7-02, R7-03. Bridge-Tor `BEHAVIOUR`, danach PB-03.
  3. Qualifikation: R8-01 bis R8-03 und R8b-01 bis R8b-04 in einem PR, danach PB-03 und neues Siegel. Mit 2 zusammenlegen spart einen Lauf.
  4. Spielfehler der Piloten: R6-01 bis R6-06, R6-09, je mit Test und Duell.
  5. Übrige P2, R10-01, dann P3 und Ballast (R9: 66 Skripte ohne Nutzer).
- **Fork (R11):** Push und Pin-Wechsel nur mit Go des Owners.
- **Belege:** Verweise auf `find/tmp-…` meinen Prüfskripte der Sitzung, die nicht im Repository liegen; den Befund mit einem eigenen Test nachstellen. R7 und R11 sind durchgehend nur `TRACED`, dort lief nichts (`NOT_RUN`).
- **Nicht gelesen:** steht in jedem Bericht unter `NOT_READ`. Die Tests (Python, Oberfläche, Java, rund 365.000 Zeilen) sind als eigenes Paket noch nicht geprüft.

| Paket | Fläche | P1 | P2 | P3 |
|---|---|---|---|---|
| [R1](R1-studio-core.md) | Studio-Kern | 1 | 5 | 13 |
| [R2](R2-simulate.md) | SIMULATE | 3 | 13 | 11 |
| [R3a](R3a-build.md) | BUILD, Python | 0 | 9 | 19 |
| [R3b](R3b-tam.md) | BUILD, Tam | 0 | 2 | 14 |
| [R4](R4-play.md) | PLAY | 2 | 6 | 13 |
| [R5](R5-build-ui.md) | BUILD, Oberfläche | 1 | 8 | 22 |
| [R6](R6-engine-pilots.md) | Engine-Anbindung, Piloten | 0 | 10 | 9 |
| [R7](R7-bridge.md) | Java-Bridge | 3 | 3 | 10 |
| [R8](R8-qualification.md) | Qualifikation, 1. Durchgang | 0 | 3 | 22 |
| [R8b](R8b-qualification.md) | Qualifikation, 2. Durchgang | 0 | 4 | 10 |
| [R9](R9-scripts-rest.md) | Skripte, übrige Pakete | 0 | 3 | 15 |
| [R10](R10-ci-docs.md) | CI, Doku | 1 | 2 | 21 |
| [R11](R11-fork.md) | Fork | 0 | 6 | 6 |
| **Summe** | | **11** | **74** | **185** |

## Übergabe

| Paket | Issue |
|---|---|
| PLAY (R4) | #2566 |
| SIMULATE (R2) | #2567 |
| BUILD und Studio-Kern (R1, R3a, R5) | #2568 |
| Java-Bridge und Qualifikation (R7, R8, R8b) | #2569 |
| Ballast, CI, Doku (R9, R10) | #2570 |
| Fork (R11), Push nur mit Go des Owners | #2571 |
| Tests und nicht gelesene Dateien | #2572 |
| Tam (R3b), halb fertig | #2573 |
| Piloten (R6) | #2487 |

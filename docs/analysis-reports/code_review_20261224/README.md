# Vollständiges Code-Review vom 2026-12-24

Geprüfter Stand: Lab `19b4f191c`, Engine-Pin `d73c1016a0` (v20). Plan, Status je Befund und Berichtigungen: Issue #2564. Die Berichte sind Befundlisten zu diesem einen Stand, keine Qualifikation.

- **Lesart:** `<Paket>-NN`, Schwere P1 bis P3, `VERIFIED` heißt nachgestellt, `TRACED` heißt nur am Code verfolgt. Vor jeder Korrektur den Befund am aktuellen `main` erneut prüfen.
- **Reihenfolge:** zuerst die drei P1 der Bridge (R7-01 bis R7-03, vorher R7-05), dann die drei P2 der Qualifikation (R8-01 bis R8-03, in einem PR gebündelt, danach PB-03), dann die übrigen P2, zuletzt Ballast.
- **Fork (R11):** Push und Pin-Wechsel nur mit Go des Owners.
- **Nicht gelesen:** steht am Ende jedes Berichts unter `NOT_READ`. Die Tests (Python, Oberfläche, Java, rund 365.000 Zeilen) sind als eigenes Paket noch nicht geprüft.

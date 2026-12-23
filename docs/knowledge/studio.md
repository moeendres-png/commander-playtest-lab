# Studio

## Seiten

- Startseite ist `/tisch.html`, dazu `/spielen.html` und `/simulieren.html` (PRs #2480 und #2496,
  2026-12-22). Wer welche Datei hält: `docs/STUDIO_AGENT_ONBOARDING.md` §3.
- Der Spieltisch (`partie.html`) bleibt nur Englisch, ohne Umschalter. Nicht übersetzen (Owner,
  2026-12-22).

## Testen

- Die Browser-Tests (`tests/js/browser`, `tests/unit/test_studio_table_browser.py`,
  `tests/unit/test_studio_round_pages.py`) brauchen Playwright und werden ohne übersprungen.
  Übersprungen ist `NOT_RUN`: lokal mit Browser laufen lassen.
- Kartenbild-Server sind aus dem Cloud-Container oft gesperrt (403). Das ist kein Fehler der Seite.

## Owner-PC (Windows)

- Eingerichtet am 2026-12-21: Java 17, Engine zum damaligen Pin, ein KI-Testspiel mit vier Sitzen
  beendet. Seit dem Pin `a1440b80` (2026-12-22) ist dort ein neuer Engine-Bau nötig.
- `NOT_RUN`: Start der neuen Seiten über „Studio starten.cmd“ auf diesem PC.
- Die Schnellstart-Datei (`.jsa`) war dort einmal schreibgeschützt; behoben mit PR #2474.

## Abnahme

- Issues, die älter als 7 Tage sind und nur auf die Abnahme des Owners warten, dürfen zum aktuellen
  Stand als abgenommen geschlossen werden. Eine fehlende Messung bleibt dabei `NOT_RUN` (Owner,
  2026-12-21).

# Studio

## Seiten

- Startseite ist `/tisch.html`, dazu `/spielen.html` und `/simulieren.html` (PRs #2480 und #2496,
  2026-12-22). Wer welche Datei hält: `docs/STUDIO_AGENT_ONBOARDING.md` §3.
- Der Spieltisch (`partie.html`) bleibt nur Englisch, ohne Umschalter. Nicht übersetzen (Owner im
  Projekt-Thread, 2026-12-22).

## Deckimport (#2558, #2561, 2026-12-24)

- Sideboard, Maybeboard, Companion, Cuts und Considering bleiben draußen und werden gezählt, auch als
  `//Sideboard`, `[Sideboard]`, `Sideboard (1)` oder `Sideboard:`.
- Bei Kategorien (Archidekt, CSV) zählen nur Sideboard, Maybeboard und `{noDeck}` als draußen.
  „Tokens“ oder „Cuts“ sind dort Rollen von Karten im Hauptdeck.
- Eine Zeile wie `Ramp (9)`, deren Name keine bekannte Karte ist, gilt als Gruppe im Hauptdeck. Passt
  die Zahl weder zu den Zeilen noch zu den Karten darunter, steht sie unter „nicht erkannt“. Passt
  sie zufällig, bleibt ein Tippfehler unbemerkt.

## Primer

- Ungespeicherter Text bleibt je Deck beim Tab- und Deckwechsel erhalten, aber nur in der offenen
  Seite. Vor Neuladen oder Schließen fragt der Browser nach. (#2558, #2561, 2026-12-24)

## Testen

- Die Browser-Tests (`tests/js/browser`, `tests/unit/test_studio_table_browser.py`,
  `tests/unit/test_studio_round_pages.py`) brauchen Playwright und werden ohne übersprungen.
  Übersprungen ist `NOT_RUN`: lokal mit Browser laufen lassen.
- Kartenbild-Server sind aus dem Cloud-Container oft gesperrt (403). Das ist kein Fehler der Seite.

## Owner-PC (Windows)

- Eingerichtet am 2026-12-21: Java 17, Engine zum damaligen Pin, ein KI-Testspiel mit vier Sitzen
  beendet. Seit dem Pin `d73c1016` (2026-12-24) ist dort ein neuer Engine-Bau nötig.
- `NOT_RUN`: Start der neuen Seiten über „Studio starten.cmd“ auf diesem PC.
- Die Schnellstart-Datei (`.jsa`) war dort einmal schreibgeschützt; behoben mit PR #2474.

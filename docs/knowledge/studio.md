# Studio

## Seiten

- Startseite ist `/tisch.html`, dazu `/spielen.html` und `/simulieren.html` (PRs #2480 und #2496,
  2026-12-22). Wer welche Datei hält: `docs/STUDIO_AGENT_ONBOARDING.md` §3.
- Der Spieltisch (`partie.html`) bleibt nur Englisch, ohne Umschalter. Nicht übersetzen (Owner im
  Projekt-Thread, 2026-12-22).

## Mit Freunden im WLAN (2026-12-30)

- Der Gastgeber öffnet `/freunde.html` in seinem Studio. Solange der Tisch offen ist, hört ein eigener kleiner
  Server (`friends_web.py`, Port 8766 bis 8775) im Heimnetz; das Studio selbst bleibt auf `127.0.0.1`.
  Freunde öffnen den Link oder scannen den QR-Code und geben den Tisch-Code ein. Es ist einfaches HTTP:
  nur im eigenen WLAN benutzen, nicht ins Internet freigeben.
- Jede Person hat eine eigene Sicht (`_SeatView` in `play.py`). Wer wartet, bekommt den Tisch ohne Frage und
  Optionen (`table_view_of`) und die zuletzt gezeigte eigene Hand (`remembered_hand`). Eine neue Angabe im
  Spielstand gehört zuerst in diese Trennung, dann auf die Seite.
- Ein mitgebrachtes Deck gehört dem Gerät (Cookie `table_device`). Der Kartenbestand für Spieldecks sind alle
  Karten, die die gepinnte Engine kann, nicht nur die Sammlung.
- Fehlt in einer Antwort die verlangte Zahl, beendet XMage die Partie. `submit_decision` weist das vorher ab.
- Wer aufgibt, dessen offene Frage beantwortet die KI. Sonst warten alle auf jemanden, der weg ist.
- Auf dem Feld zeigt eine Kachel nur Bild, Name und Stärke (`partie_karten.css`); die ganze Karte erscheint groß
  in der Mitte, per Maus oder mit gehaltenem Finger.

- Decks aus `owner-build-studio` und `deckbuild-studio` kommen nach E30/E32 als exportierte Textliste
  an den Tisch und werden dort eingefügt (`freunde.html` / Spieldecks); eine programmatische Anbindung
  zwischen den Studios gibt es nicht.
- `serve --play-only` (Starter: `--nur-play`, Port 8770) startet bei Bedarf nur den Tisch: eigener
  Datenordner (`…-play`, ein Ordner mit einer Sammlung wird abgelehnt) mit Kartendaten, Engine und
  Spieldecks, ohne Sammlung, Deckbau und Simulation.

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

## Web-Fassung (2026-12-27)

- BUILD läuft auch ohne PC: dasselbe Studio als Python im Browser, statische Dateien bei Cloudflare hinter
  einer Anmeldung. Aufbau, Bau und Veröffentlichung: `docs/STUDIO_WEB_BUILD.md`.
- Sie hat ihren eigenen Datenstand: Nach einer Änderung an Seiten, Studio-Code oder den Repository-Daten, die
  BUILD liest, sieht der Owner sie erst nach einem neuen Bau und Upload.
- Eine neue Seite, neue Kopfzeile oder neue Datenquelle des Studios gehört auch in `PAGES` und `DATA` von
  `scripts/build_studio_web.py`.

## Testen

- Die Browser-Tests (`tests/js/browser`, `tests/unit/test_studio_table_browser.py`,
  `tests/unit/test_studio_round_pages.py`) brauchen Playwright und werden ohne übersprungen.
  Übersprungen ist `NOT_RUN`: lokal mit Browser laufen lassen.
- Kartenbild-Server sind aus dem Cloud-Container oft gesperrt (403). Das ist kein Fehler der Seite.

## Owner-PC (Windows)

- Eingerichtet am 2026-12-21: Java 17, Engine zum damaligen Pin, ein KI-Testspiel mit vier Sitzen
  beendet. Seit dem Pin `31e52911` (2026-12-30) ist dort ein neuer Engine-Bau nötig.
- `NOT_RUN`: Start der neuen Seiten über „Studio starten.cmd“ auf diesem PC.
- Die Schnellstart-Datei (`.jsa`) war dort einmal schreibgeschützt; behoben mit PR #2474.

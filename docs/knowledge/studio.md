# Studio

## Seiten

- Startseite ist `/spielen.html`, dazu `/simulieren.html`, `/vergleich.html`, `/freunde.html` und
  `/spieldeck.html` (#2674, 2027-01-01). Alle Seiten und Befehle: `docs/STUDIO_PAGES.md`. Wer welche Datei hält: `docs/STUDIO_AGENT_ONBOARDING.md` §3.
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
  Spieldecks, ohne Simulation.

## Deckimport (#2558, #2561, 2026-12-24)

- Sideboard, Maybeboard, Companion, Cuts und Considering bleiben draußen und werden gezählt, auch als
  `//Sideboard`, `[Sideboard]`, `Sideboard (1)` oder `Sideboard:`.
- Bei Kategorien (Archidekt, CSV) zählen nur Sideboard, Maybeboard und `{noDeck}` als draußen.
  „Tokens“ oder „Cuts“ sind dort Rollen von Karten im Hauptdeck.
- Eine Zeile wie `Ramp (9)`, deren Name keine bekannte Karte ist, gilt als Gruppe im Hauptdeck. Passt
  die Zahl weder zu den Zeilen noch zu den Karten darunter, steht sie unter „nicht erkannt“. Passt
  sie zufällig, bleibt ein Tippfehler unbemerkt.

## Testen

- Die Browser-Tests (`tests/js/browser`, `tests/unit/test_studio_round_pages.py`) brauchen Playwright und werden ohne übersprungen.
  Übersprungen ist `NOT_RUN`: lokal mit Browser laufen lassen.
- Kartenbild-Server sind aus dem Cloud-Container oft gesperrt (403). Das ist kein Fehler der Seite.

## Owner-PC (Windows)

- Eingerichtet am 2026-12-21: Java 17, Engine zum damaligen Pin, ein KI-Testspiel mit vier Sitzen
  beendet. Seit dem Pin `31e52911` (2026-12-30) ist dort ein neuer Engine-Bau nötig.
- 2027-01-01: „Studio starten.cmd“ lief dort aus einem frischen Klon von `main` mit eigenem Datenordner bis „Alles
  bereit.“ (Engine-Paket über `gh`, 9 von 9 Prüfungen grün). Der erste Einladungslink war die echte WLAN-Adresse, ein
  Gast trat über sie bei, die Partie startete. `NOT_RUN`: zweites Gerät (Handy), ganze Partie auf diesem PC.
- Fremde Dateien im Programmordner hielten das Aktualisieren an, der PC blieb unbemerkt 1.041 Commits zurück. Seitdem
  zählen nur geänderte Programmdateien.
- Das WLAN steht dort in Windows auf „Öffentlich“, und die Python-Freigabe gilt nur für diese Art: nicht umstellen,
  ohne die Freigabe mitzuziehen.
- Die Schnellstart-Datei (`.jsa`) war dort einmal schreibgeschützt; behoben mit PR #2474.

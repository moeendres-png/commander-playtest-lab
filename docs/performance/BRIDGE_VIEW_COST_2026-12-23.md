# Bridge: Ansichten einer Entscheidung ohne doppelte Arbeit (2026-12-23)

Refs #2485. Art der Änderung: `NEUTRAL` (keine Partie ändert sich). Alle Zahlen sind
`LOCAL_OBSERVED` und `SIMULATED_RESULT`, keine Qualifikation.

## Befund

JFR-Profil über sechs Partien des echten Vierer-Tisches (Seeds 1 bis 6, eine JVM, Stack-Tiefe 512).
Anteil an den Java-Proben vorher:

| Stelle | Anteil |
|---|---|
| `bindViews` (Spieleransicht, öffentliche Ansicht, zwei Hashes) | 27 % |
| `getPlayable` im Regelkern | 29 % |
| JSON-Text über den Gson-Schreiber (Teil von `bindViews` und Antwort) | 12 % |
| `String.format` in den Sortierschlüsseln | 4 % |
| Kopien der offenen Anfrage, nur um zu prüfen, ob es eine gibt | 5 % |

## Änderung

- Beide Ansichten einer Entscheidung lesen Regeltexte, Manafarben und Exil-Reihenfolge einmal.
  Was ein Spieler sehen darf, entscheidet weiterhin jede Ansicht selbst.
- Sortierschlüssel entstehen einmal je Objekt statt bei jedem Vergleich, ohne `String.format`.
- Hashes und Antworten entstehen über `XmageJsonText`, Zeichen für Zeichen gleich zu Gson.
- Ob eine Entscheidung offen ist, wird ohne Kopie der Anfrage beantwortet.

## Messung

Vorher: `main` `a2b9b345`. Pin `a1440b80` (1.4.62). Beide Seiten liefen gleichzeitig auf demselben
Rechner (4 Kerne), je eine JVM und ein Arbeiter. Im zweiten Lauf waren die Seiten getauscht.

| Lauf | Seeds | Wanduhr | CPU der JVM | Java-Proben |
|---|---|---|---|---|
| 1 | 1 bis 6 | 176,9 s auf 161,0 s (-9,0 %) | 184,4 s auf 169,5 s (-8,1 %) | 5145 auf 4258 (-17,2 %) |
| 2, Seiten getauscht | 7 bis 12 | 163,7 s auf 151,4 s (-7,5 %) | 171,7 s auf 160,6 s (-6,5 %) | 4794 auf 3934 (-17,9 %) |
| 36er-Satz, je zwei Arbeiter | 1 bis 36 | 640,8 s auf 599,2 s (-6,5 %) | nicht getrennt messbar | nicht erhoben |

Die Läufe 1 und 2 liefen mit eingeschalteter JFR-Aufzeichnung auf beiden Seiten. Ohne Aufzeichnung lief
nur der 36er-Satz, sein Wert (-6,5 %) ist der belastbarste. Der eigene JSON-Schreiber trägt davon nur
einen kleinen Teil: Seine Proben sanken von 613 auf 502, das sind rund 2 % aller Java-Proben.

Die Wanduhr enthält die Rechenzeit der Python-Piloten und des Mess-Beobachters. Deshalb ist der
Gewinn an der Partie kleiner als der Gewinn in Java. Ein Zwischenstand ohne den neuen
JSON-Schreiber zeigte im 36er-Satz keinen Gewinn (604,6 s auf 607,5 s). Während dieses Laufs liefen
Testläufe mit. Im ungestörten Paarlauf brachte er -6,0 %.

## Prüfung nach dem Studio-Bridge-Gate

- Referenzsatz, Seeds 1 bis 36, Tisch `real`: 36 von 36 Partien beendet, `identical 36/36`,
  `frames identical 36/36`, 0 Fehler, `compare --expect-games 36 --require-different-jars` Exit 0.
- Ohne Bündelung (`--games-per-jvm 1`), Seeds 1 bis 6: 6 von 6 Hashes und Ansichten gleich.
- JAR vorher SHA-256 `b5ce1c805e6d301154e8f62676d6aadb64ff5ec0f70d43a20b5df06750ed2be0`,
  nachher SHA-256 `41005e6c866947e57a6fec97b6a9511330098c9d24d46fe0ba30cd2f666944c0`.
- Einschränkung: Das lokale Karten-JAR beider Seiten enthält zwölf zusätzliche Karten aus #2488.
  Keine davon liegt in den Decks des Referenzsatzes.
- Bridge-Tests (alle, lokal): 1281 gelaufen, 0 Fehler, 1 übersprungen. Neu sind 6 Tests: gleiche Ansichten mit und
  ohne gemeinsame Fakten, keine verdeckte Karte in fremder Ansicht, JSON-Text gleich Gson. Der Test für verdeckt ins Exil
  gelegte Karten (`XmageMultiplayerOwnFaceDownExileTest`) prüft jetzt auch die gemeinsamen Fakten. Er
  schlägt fehl, wenn die Exil-Liste mit der Sichtberechtigung des ersten Betrachters gespeichert wird.

`UNKNOWN`, weil der Referenzsatz es nicht erreicht: Zeitgewinn und Gleichheit ganzer Partien bei
menschlichem Sitz, Aufgabe einer Partie, Zeitlimit und zwei, drei oder fünf bis acht Sitzen. Diese Wege
prüfen nur die Bridge-Tests, nicht ein Vorher-Nachher-Vergleich ganzer Partien. Eigene Tests für
`hasPendingDecision`, `isPending` und `abilityOrder` gibt es nicht; sie laufen in den vorhandenen Tests
und im Referenzsatz mit.

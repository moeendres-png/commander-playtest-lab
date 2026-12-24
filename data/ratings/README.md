# Kartenbewertungen für Chulane und Tam

Die einzigen Bewertungen, die Studio und Tierliste lesen. Lader: `src/commander_lab/studio/ratings.py`.
Ein geänderter Datensatz ohne passenden Eintrag in `manifest.json` wird abgewiesen.

## Herkunft

Auftrag des Owners vom 22. und 23.12.2026 (Issue #2532). Jede Zahl ist eine Modell-Lesung nach
einem festen Leitfaden (`leitfaden/chulane.md`, `leitfaden/tam.md`, Auftrag an die Leser:
`leitfaden/leseauftrag.md`). Die Leser sahen nur Kartentext und Leitfaden, keine alten Werte, keinen
Preis, keinen Besitz und keine Nutzungszahl.

**Kein Maß für Spielstärke:** keine Siegrate, keine Messung, keine unabhängige Qualifikation
(diese bleibt `NOT_RUN`). Besitz, Nutzung und Simulationen ändern keinen Wert.

## Skala

Frage je Karte: Belegt sie einen Platz im abgestimmten Deck dieses Commanders, wie gut ist der Platz
genutzt? Werte von 0 bis 100 in Fünferschritten, gültig am Tisch mit sechs Spielern.

| Stufe | Werte | Bedeutung |
|---|---|---|
| S | 90 bis 100 | Kern des Plans, gehört in fast jede Liste |
| A | 75 bis 85 | fester Platz, klar über den Alternativen |
| B | 60 bis 70 | guter Platz, aber ersetzbar |
| C | 45 bis 55 | Grenzfall um die letzten Plätze |
| D | 25 bis 40 | schwach, eng oder klar übertroffen |
| F | 0 bis 20 | praktisch unspielbar oder gegen den Plan |

`d4` und `d8` (-15 bis +15) verschieben den Wert bei vier und acht Spielern; fünf und sieben liegen
mit der halben Verschiebung dazwischen. Der Wert bleibt in 0 bis 100.

## Stand (aus den Dateien gezählt, 24.12.2026)

| | Chulane | Tam |
|---|---|---|
| Karten mit Wert | 5.314 | 11.667 |
| davon mit zweitem Lesen im Block `zweitlesung*` | 726 von 5.314 | 925 von 11.667 |
| Zeilen in den Blöcken (mit ersetzten Lesungen) | 6.040 | 13.370 |
| aussortiert, ohne Wert | 13.367 | 20.909 |
| S / A / B | 5 / 73 / 307 | 7 / 61 / 298 |
| C / D / F | 715 / 2.469 / 1.745 | 871 / 3.243 / 7.187 |

- Alle Karten ab 50 Punkten wurden zweimal gelesen (Chulane 626 von 626, Tam 725 von 725).
- Die Blindprobe liest Karten ein weiteres Mal. Mittlerer Abstand zum heutigen Wert: Chulane 5,5
  Punkte (273 Karten, 9 davon ab 20 Punkten), Tam 5,0 Punkte (280 Karten, 8 ab 20 Punkten).
- Die Blindprobe entstand vor den Blöcken vom 24.12. und deckt sie nicht ab. Diese stützen sich auf die
  Kontrollkarten (Versatz je Auftrag in `manifest.json`, höchstens 4,6) und die Zweitlesung.

## Abstand zur Referenzlesung

Heutiger Wert minus Referenz (`kontrolle/`), für alle Referenzkarten mit Wert, Stand 24.12.2026:

| | Chulane | Tam |
|---|---|---|
| Karten | 211 | 312 |
| Versatz im Mittel | -4,6 | -1,1 |
| mittlerer Abstand | 7,7 | 7,1 |
| ab 20 Punkten Abstand | 23 | 25 |

- Die Referenzkarten sind keine Zufallsstichprobe aus dem Kartenpool: je alter Quelle wurden 50 Karten
  gleichmäßig über deren Rangfolge gezogen (#2532). Die Zahlen gelten nur für diese Karten.
- Die −4,6 bei Chulane liegen außerhalb der 2 Punkte je Commander, die #2532 als Grenze für das
  Umrechnen alter Werte gesetzt hatte. Umgerechnet wurde nichts; die Grenze zeigt aber, dass Chulane
  eher zu niedrig steht.
- `controls()` in `scripts/card_ratings.py` nimmt als verdeckte Kontrollkarten nur solche, bei denen
  heutiger Wert und Referenz schon auf 5 Punkte übereinstimmen (127 von 548 bei Chulane, 205 von 549
  bei Tam). Die so gemessenen Versätze je Auftrag sehen deshalb besser aus als eine unabhängige
  Prüfung.

## Dateien und Spalten

| Datei | Spalten | Inhalt |
|---|---|---|
| `chulane/`, `tam/`: `JJJJMMTT-name.jsonl` | `oracle_id`, `name`, `h`, `d4`, `d8`, `role`, `confidence`, `reason` | Lesungen; `h` ist der Wert bei sechs Spielern |
| `chulane/`, `tam/`: `aussortiert.jsonl` | `oracle_id`, `name` | nicht neu gelesen, kein Wert und keine Null |
| `kontrolle/<deck>.jsonl` | `oracle_id`, `name`, `h`, `reason` | Referenzlesung (548 Chulane, 549 Tam) für die verdeckten Kontrollkarten |
| `blindprobe/…jsonl` | `oracle_id`, `name`, `h`, `h_datensatz` | erneute Lesung und der damalige Wert im Datensatz |
| `manifest.json` | je Datei `lines`, `sha256`, teils `control_offset`, `readings`, `note` | Prüfsummen |

- `role` ist eine der Aufgaben in `ratings.ROLES`, `confidence` ist `s` (sicher), `m` (mittel) oder
  `u` (unsicher).
- Eine Karte, mehrere Lesungen: Es gilt der Block, dessen Dateiname zuletzt sortiert. Ältere Zeilen
  bleiben als Vorversion stehen.
- Zweitlesung: gespeichert wird das Mittel beider Lesungen in Fünferschritten (liegt es genau
  dazwischen, zählt die zweite); ab 20 Punkten Abstand steht `confidence` auf `u`.
- Aussortiert sind Karten, deren älteres Arbeitsurteil höchstens 55 Punkte betrug. Die alten Urteile
  lagen in der Blindstichprobe im Mittel 22 (Chulane) und 28 Punkte (Tam) über der Referenz (#2532). Ein
  Teil der Karten mit so niedrigem Altwert wurde trotzdem gelesen, unter anderem Länder, Planeswalker
  und Grenzfälle. Von diesen kamen bei Chulane 4 von 719 und bei Tam 15 von 3.576 auf 60 oder mehr.
  Unter den aussortierten können also einzelne gute Karten stecken; wie viele, ist unbekannt.
- Von den aussortierten Karten stehen 337 (Chulane) und 237 (Tam) in der Referenzlesung. Dort haben
  10 von 337 und 0 von 237 einen Wert ab 45, keine einen Wert ab 60.
- `tam/20261224-kontrolle-b031-b035` ersetzt zwei Blöcke, deren Kontrollversatz über 5 Punkten lag. Auch
  dabei wurde ein Auftrag abgewiesen (Versatz 5,4) und neu gelesen (4,6). Zu den ersetzten Werten beträgt
  der mittlere Abstand rund 5 Punkte.
- 49 Karten aus b031 und b035 stehen nicht im Ersatzblock. Ihr Wert stammt aus der Zweitlesung vom
  23.12. und ist damit das Mittel aus dieser und der abgewiesenen Lesung. Sie
  liegen im Schnitt 3,1 Punkte unter den abgewiesenen Werten und sind wohl noch etwas zu hoch
  (1 A, 12 B, 32 C, 4 D). Ein neues Lesen dieser 49 am 24.12. wurde zweimal abgewiesen (Versatz 7,9 und
  7,5) und nicht übernommen.

## Neue Karten bewerten

`--cards` ist die öffentliche Scryfall-Sammeldatei „oracle-cards“, `--deck` ist `chulane` oder `tam`.

```bash
python scripts/card_ratings.py open    --deck tam --cards oracle-cards.json.gz > offen.txt
python scripts/card_ratings.py packets --deck tam --cards oracle-cards.json.gz --names neu.txt --out /tmp/pakete
# je /tmp/pakete/auftrag_NNN.md einen Leser beauftragen; er schreibt die Antwortdateien NNN_P.txt
python scripts/card_ratings.py collect --out /tmp/pakete --name 20270115-neue-karten
python scripts/card_ratings.py check
```

- Ohne `--names` kommen alle offenen Karten ins Paket. `--out` muss ein neuer Ordner sein.
- Textgleiche Karten werden einmal gelesen. Jeder Auftrag enthält 12 verdeckte Kontrollkarten;
  liegt ihr Mittel um mehr als 5 Punkte daneben, weist `collect` ab und der Auftrag wird neu gelesen.
- Ein zweites Lesen vorhandener Karten: `collect --second`.
- `collect` legt einen neuen Block an und schreibt `manifest.json`. Vorhandene Blöcke werden nie
  überschrieben. Der neue Name hat die Form `JJJJMMTT-name` (Kleinbuchstaben, Ziffern, Bindestrich)
  und muss nach allen Blöcken des Commanders sortieren, sonst wird nichts geschrieben.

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

## Stand (aus den Dateien gezählt, 27.12.2026)

| | Chulane | Tam |
|---|---|---|
| Karten mit Wert | 6.892 | 13.224 |
| davon zweimal gelesen und gemittelt (`readings` 2) | 2.266 von 6.892 | 2.334 von 13.224 |
| Zeilen in den Blöcken (mit ersetzten Lesungen) | 9.752 | 16.434 |
| aussortiert, ohne Wert | 11.789 | 19.352 |
| S / A / B | 5 / 81 / 407 | 7 / 60 / 291 |
| C / D / F | 973 / 2.659 / 2.767 | 887 / 3.375 / 8.604 |

- Alle Karten ab 50 Punkten wurden zweimal gelesen (Chulane 1.019 von 1.019, Tam 727 von 727).
- Die Blindprobe vom 23.12. deckt die Blöcke vom 24. und 27.12. nicht ab. Die Blöcke vom 27.12. sind über
  zurückgehaltene Referenzkarten geprüft (`held_back` in `manifest.json`). Das ist keine unabhängige
  Prüfung: dieselben Leser, dieselbe Modell-Referenz, und 12 Kontrollkarten je Auftrag der großen Läufe
  stammten noch aus der alten Vorauswahl.

## Abstand zur Referenzlesung

Heutiger Wert minus Referenz (`kontrolle/`), für alle Referenzkarten mit Wert:

| | Chulane 24.12. | Chulane 27.12., dieselben Karten | Chulane 27.12., alle | Tam 27.12., alle |
|---|---|---|---|---|
| Karten | 211 | 211 | 265 | 369 |
| Versatz im Mittel | -4,6 | -2,9 | -2,5 | -1,0 |
| mittlerer Abstand | 7,7 | 6,6 | 6,6 | 6,6 |
| ab 20 Punkten Abstand | 23 | 15 | 17 | 26 |

- Die Referenzkarten sind keine Zufallsstichprobe aus dem Kartenpool: je alter Quelle wurden 50 Karten
  gleichmäßig über deren Rangfolge gezogen (#2532). Die Zahlen gelten nur für diese Karten.
- Die Werte vom 27.12. sind an denselben Referenzkarten angeglichen. Die Spalten vom 27.12. sind deshalb
  keine Prüfung; zurückgehaltene Karten stehen je Block in `held_back`.
- Wo der restliche Versatz bei Chulane sitzt, ist nicht bestimmt. Nach dem heutigen Wert gruppiert liegt
  er unter 35 Punkten (−3,5 an 169 Karten; 35 bis 45: −0,4 an 39; ab 50: −0,9 an 57), nach der Referenz
  gruppiert darüber (−0,1 an 147; −5,3 an 52; −5,5 an 66). Beides enthält Rückkehr zur Mitte. Bei Tam
  sind es nach der Referenz ab 50 Punkten −9,7 (67 Karten).
- Warum Chulane zu niedrig stand, wahrscheinlich mit: Eine zweite Lesung bekam nur, wer beim ersten Lesen
  mindestens 50 erreichte. Zu hohe Erstwerte wurden so gemittelt, zu niedrige blieben stehen. Dazu kamen
  zwei zu strenge Blöcke.
- In den vier großen Läufen vom 27.12. lagen die Leser im Mittel 6 Punkte über der Referenz (Tam +6,5 an
  166 Karten, Chulane +5,8 an 189), auch mit Eichkarten; je Auftrag über alle Läufe −0,1 bis +11,0.
- **Abweichung vom Plan:** Der erste Tam-Lauf wurde an der vorher festgelegten Grenze (12 Kontrollkarten,
  höchstens 5 Punkte) in allen drei Aufträgen abgewiesen. Danach entstand die Angleichung, deren Form an
  diesen Lesungen gewählt wurde; mit ihr wurde derselbe Lauf doch angenommen und mit der zweiten Lesung
  gemittelt. An der alten Grenze wären mit Eichkarten auch 1 von 3 Tam- und 1 von 4 Chulane-Aufträgen
  gescheitert. Die neuen Grenzen stammen aus #2532.
- Einzelne Aufträge verfehlen für sich eine der Grenzen, die für den ganzen Lauf gelten: Rangkorrelation
  0,68 (Tam, erster Lauf) und 0,69 (Chulane, aussortierte), 21 % ab 20 Punkten (Chulane, b002-b009). Je
  Auftrag gelten weitere Grenzen, nach diesen Lesungen gesetzt. Die Zahlen stehen in `held_back_jobs`.
- `chulane/20261227-zz2-seltener` (14 Karten) wurde einmal abgewiesen und beim zweiten Lesen angenommen.

## Dateien und Spalten

| Datei | Spalten | Inhalt |
|---|---|---|
| `chulane/`, `tam/`: `JJJJMMTT-name.jsonl` | `oracle_id`, `name`, `h`, `d4`, `d8`, `role`, `confidence`, `reason` | Lesungen; `h` ist der Wert bei sechs Spielern |
| `chulane/`, `tam/`: `aussortiert.jsonl` | `oracle_id`, `name` | nicht neu gelesen, kein Wert und keine Null |
| `kontrolle/<deck>.jsonl` | `oracle_id`, `name`, `h`, `reason` | Referenzlesung (548 Chulane, 549 Tam): verdeckte Kontrollkarten, Eichkarten, Maßstab der Angleichung |
| `blindprobe/…jsonl` | `oracle_id`, `name`, `h`, `h_datensatz` | erneute Lesung und der damalige Wert im Datensatz |
| `rohlesung/…jsonl` | `deck`, `run`, `job`, `control`, `oracle_id`, `name`, `h_roh` | Werte der Leser vom 27.12. vor der Angleichung, in Paketreihenfolge, samt der zwei Prüflesungen und der abgewiesenen Lesung; nur zum Nachrechnen |
| `manifest.json` | je Datei `lines`, `sha256`, teils `control_offset`, `shift`, `held_back`, `held_back_jobs`, `readings`, `note` | Prüfsummen, Versatz und Prüfung je Block |

- `role` ist eine der Aufgaben in `ratings.ROLES`, `confidence` ist `s` (sicher), `m` (mittel) oder
  `u` (unsicher).
- Eine Karte, mehrere Lesungen: Es gilt der Block, dessen Dateiname zuletzt sortiert. Ältere Zeilen
  bleiben als Vorversion stehen.
- Zweitlesung: gespeichert wird das Mittel beider Lesungen in Fünferschritten (liegt es genau
  dazwischen, zählt die zweite); ab 20 Punkten Abstand steht `confidence` auf `u`.
- Aussortiert sind Karten, deren älteres Arbeitsurteil höchstens 55 Punkte betrug und die seitdem nicht
  gelesen wurden. Nachgelesen wurde am 27.12. (#2603), was in Decks vorkommt: EDHREC-Rang bis 5.000
  (Scryfall-Stand 18.12.2026), für Chulane dazu alles in mindestens 25 von 10.551 gespeicherten Decks,
  für Tam alles in mindestens einer von 167 Listen. Nutzung und Besitz bestimmen nur die Auswahl.
- Von diesen nachgelesenen kamen bei Chulane 20 von 1.578 und bei Tam 1 von 1.557 auf 60 oder mehr. Alle
  eigenen Karten im Pool haben einen Wert.
- Unter dem Rest können noch einzelne gute Karten stecken. Von den aussortierten stehen 283 (Chulane) und
  180 (Tam) in der Referenzlesung: 6 und 0 davon ab 45, keine ab 60.
- `tam/20261224-kontrolle-b031-b035` ersetzt zwei Blöcke, deren Kontrollversatz über 5 Punkten lag. Auch
  dabei wurde ein Auftrag abgewiesen (Versatz 5,4) und neu gelesen (4,6). Zu den ersetzten Werten beträgt
  der mittlere Abstand rund 5 Punkte.
- 49 Karten aus b031 und b035 fehlten im Ersatzblock und standen wohl zu hoch. Sie wurden am 27.12.
  zweimal neu gelesen und liegen jetzt im Mittel 6,6 Punkte tiefer (4 B, 34 C, 9 D, 2 F).
- `chulane/20261227-b002-b009` ersetzt zwei Blöcke, die gegen alle Referenzkarten 7,5 (12 Karten) und
  15,5 Punkte (11 Karten) zu niedrig lagen. `chulane/20261227-grenzfaelle` ist die zweite Lesung aller
  übrigen bis dahin einmal gelesenen Karten mit 35 bis 45 Punkten.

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
- Textgleiche Karten werden einmal gelesen. Jeder Leser sieht zuerst rund 40 Eichkarten mit Wert und
  Begründung. In jedem Auftrag stecken 30 verdeckte Referenzkarten.
- `collect` gleicht jeden Auftrag an die Referenz an: Aus allen Referenzkarten des Auftrags (mindestens
  15) entsteht ein Versatz. Er wirkt von 30 bis 80 Punkten ganz und läuft zu 0 und 100 hin aus. Die
  Reihenfolge der Karten bleibt.
- Geprüft wird das an zurückgehaltenen Karten: Je ein Fünftel wird nur mit dem Versatz der übrigen vier
  Fünftel angeglichen. Grenzen je Lauf (aus #2532): mittlerer Versatz höchstens 2, mittlerer Abstand
  höchstens 10, höchstens 15 % ab 20 Punkten, Rangkorrelation mindestens 0,70. Je einzelnem
  Auftrag: mittlerer Abstand höchstens 10, höchstens 25 % ab 20 Punkten, Rangkorrelation mindestens 0,50. Sonst weist `collect` ab
  und der Auftrag wird neu gelesen.
- Ein zweites Lesen vorhandener Karten: `collect --second`.
- `collect` legt einen neuen Block an und schreibt `manifest.json`. Vorhandene Blöcke werden nie
  überschrieben. Der neue Name hat die Form `JJJJMMTT-name` (Kleinbuchstaben, Ziffern, Bindestrich)
  und muss nach allen Blöcken des Commanders sortieren, sonst wird nichts geschrieben.

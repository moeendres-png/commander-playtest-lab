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
| Karten mit Wert | 2.074 | 11.667 |
| davon mit zweitem Lesen im Block `zweitlesung*` | 448 von 2.074 | 919 von 11.667 |
| Zeilen in den Blöcken (mit ersetzten Lesungen) | 2.522 | 12.626 |
| aussortiert, ohne Wert | 0 | 20.909 |
| S / A / B | 5 / 57 / 200 | 7 / 61 / 298 |
| C / D / F | 336 / 709 / 767 | 885 / 3.245 / 7.171 |

- **Chulane ist nicht vollständig gelesen.** Von 18.680 Karten mit älterem Arbeitsurteil haben
  16.607 noch keine neue Lesung, davon 3.240 mit einem Altwert ab 60. Sie heißen „noch nicht
  bewertet“. Das sagt nichts darüber, wie gut sie sind.
- Alle Karten ab 50 Punkten wurden zweimal gelesen (Chulane 402 von 402, Tam 725 von 725).
- Die Blindprobe liest Karten ein weiteres Mal. Mittlerer Abstand zum heutigen Wert: Chulane 5,5
  Punkte (273 Karten, 9 davon ab 20 Punkten), Tam 4,9 Punkte (280 Karten, 6 ab 20 Punkten).

## Dateien und Spalten

| Datei | Spalten | Inhalt |
|---|---|---|
| `chulane/`, `tam/`: `JJJJMMTT-name.jsonl` | `oracle_id`, `name`, `h`, `d4`, `d8`, `role`, `confidence`, `reason` | Lesungen; `h` ist der Wert bei sechs Spielern |
| `tam/aussortiert.jsonl` | `oracle_id`, `name` | nicht neu gelesen, kein Wert und keine Null |
| `kontrolle/<deck>.jsonl` | `oracle_id`, `name`, `h`, `reason` | Referenzlesung (548 Chulane, 549 Tam) für die verdeckten Kontrollkarten |
| `blindprobe/…jsonl` | `oracle_id`, `name`, `h`, `h_datensatz` | erneute Lesung und der damalige Wert im Datensatz |
| `manifest.json` | je Datei `lines`, `sha256`, teils `control_offset`, `readings`, `note` | Prüfsummen |

- `role` ist eine der Aufgaben in `ratings.ROLES`, `confidence` ist `s` (sicher), `m` (mittel) oder
  `u` (unsicher).
- Eine Karte, mehrere Lesungen: Es gilt der Block, dessen Dateiname zuletzt sortiert. Ältere Zeilen
  bleiben als Vorversion stehen.
- Zweitlesung: gespeichert wird das Mittel beider Lesungen in Fünferschritten (liegt es genau
  dazwischen, zählt die zweite); ab 20 Punkten Abstand steht `confidence` auf `u`.
- Aussortiert sind nur Tam-Karten, deren älteres Arbeitsurteil höchstens 55 Punkte betrug. Die alten
  Urteile lagen in der Blindstichprobe im Mittel 28 Punkte über der Referenz (#2532). Ein Teil der
  Karten mit so niedrigem Altwert wurde trotzdem gelesen, unter anderem Länder, Planeswalker und
  Grenzfälle.
- Die Blöcke `tam/20261223-b031` und `-b035` wurden trotz eines Kontrollversatzes über 5 Punkten
  angenommen. Laut Vermerk in `manifest.json` sind sie das Mittel zweier Lesungen, und der Versatz
  kommt von Kontrollkarten, deren Bezugswert selbst danebenlag. Nachprüfbar ist das im Repository nicht.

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
  überschrieben. Der neue Name muss nach allen Blöcken sortieren, die er ersetzt.

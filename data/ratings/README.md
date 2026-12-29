# Kartenbewertungen für Chulane und Tam

Die einzigen Bewertungen, die Studio und Tierliste lesen. Lader: `src/commander_lab/studio/ratings.py`.
Ein geänderter Datensatz ohne passenden Eintrag in `manifest.json` wird abgewiesen.

## Herkunft

Auftrag des Owners vom 22. und 23.12.2026 (Issue #2532). Jede Zahl ist eine Modell-Lesung nach
einem festen Leitfaden (`leitfaden/chulane.md`, `leitfaden/tam.md`, Auftrag an die Leser:
`leitfaden/leseauftrag.md`). Die Leser sahen nur Kartentext und Leitfaden, keine alten Werte, keinen
Preis, keinen Besitz und keine Nutzungszahl.

**Kein Maß für Spielstärke:** keine Siegrate, keine Messung, keine unabhängige Qualifikation
(diese bleibt `NOT_RUN`). Es gibt keinen Wertbonus für Besitz, Nutzung oder Simulationen, und die
Leser sahen keines davon; **indirekt** beeinflusste Besitz bei Tam jedoch den Umfang der zweiten
Lesung (alle eigenen Karten unter 35 in `f_zweit` sowie 70 Besitzkarten mit altem Wert 25/30 in
`tam/20261228-aufgaben-nachlese.jsonl`), wodurch deren gemittelter Wert gegenüber einfach gelesenen
Karten abweichen kann.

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

## Stand (aus den Dateien gezählt: Chulane 27.12.2026, Tam 28.12.2026)

| | Chulane (27.12.) | Tam (28.12., nach Aufgaben) |
|---|---|---|
| Karten mit Wert | 6.892 | 5.791 |
| davon mindestens zweimal gelesen (`readings` ≥ 2) | 2.266 von 6.892 | 4.014 von 5.791 (`3.891` × 2, `123` × 3, `1.777` × 1) |
| Zeilen in den Blöcken (mit ersetzten Lesungen) | 9.752 | 5.791 |
| aussortiert, ohne Wert | 11.789 | 26.785 |
| Pool gesamt (gelesen + aussortiert) | 18.681 | 32.576 |
| S / A / B | 5 / 81 / 407 | 3 / 41 / 273 |
| C / D / F | 973 / 2.659 / 2.767 | 882 / 2.494 / 2.098 |

- Chulane (unverändert auf Stand 27.12.): Alle Karten ab 50 Punkten wurden zweimal gelesen (1.019 von 1.019).
  Die Blindprobe vom 23.12. deckt die Blöcke vom 24. und 27.12. nicht ab. Die Blöcke vom 27.12. sind über
  zurückgehaltene Referenzkarten geprüft (`held_back` in `manifest.json`). Das ist keine unabhängige
  Prüfung: dieselben Leser, dieselbe Modell-Referenz, und 12 Kontrollkarten je Auftrag der großen Läufe
  stammten noch aus der alten Vorauswahl.
- Tam (28.12., Issue #2608): Vollständige Umstellung auf Aufgaben-Bewertung nach
  `leitfaden/tam-aufgaben.md` (19 Aufgaben in `ratings.ROLES`, 5 Teilnoten `0..4` in `parts`, optional
  `second_role`, Gesamtwert `h` für 6 Spieler, `d4`/`d8`). Die 34 älteren Tam-Blöcke (23.–27.12.) wurden
  entfernt; `blindprobe/20261223-tam.jsonl` und `rohlesung/20261227.jsonl` bleiben als historische
  Belegdaten erhalten.
- Tam-Abdeckung: `20261228-aufgaben-kern.jsonl` (`3.397`, alle `readings` ≥ 2 inkl. `123` Tie-Break),
  `20261228-aufgaben-funde.jsonl` (`2.320`, `543` doppelt gelesen über `f_zweit`, `1.777` einfach unter 35
  und nicht im Besitz), `20261228-aufgaben-nachlese.jsonl` (`74`, alle doppelt gelesen: 2 fehlende
  `x49`-Karten, 2 hoch eingestufte Aussortierte, 70 Besitzkarten mit altem Wert 25/30). Alle `2.177`
  Tam-Karten ab 35 Punkten und alle `802` ab 50 Punkten haben mindestens 2 Lesungen (0 Ausnahmen).
  Alle `319` Planeswalker sind im Datensatz; S-Tier (`3`): Command Tower (100), Sol Ring (90),
  The Theorist, Jace Beleren (90). Von 1.653 Besitzkarten im Tam-Pool sind 550 bewertet (S=2, A=4,
  B=22, C=94, D=214, F=214; alle Besitz-Planeswalker und alle Besitzkarten mit früherem Wert ≥ 25)
  und 1.103 weiterhin aussortiert (alle früher 0–20 und in der Sichtung nicht ausgewählt; 0 mit
  früherem Wert ≥ 25).

## Tam-Adjudikation und Kontrollgrenzen (28.12.2026, #2608)

Die Schwellenwerte in `scripts/card_ratings.py` wurden **nicht** verändert (`MAX_OFFSET=2`,
`MAX_DISTANCE=10`, `MAX_FAR_SHARE=0.15`, `MIN_RANK_CORRELATION=0.70`, je Auftrag `MAX_JOB_FAR_SHARE=0.25`,
`MIN_JOB_RANK_CORRELATION=0.50`). Die alte Referenz `kontrolle/tam.jsonl` stammt vom früheren Leitfaden;
deshalb wurden drei Werte nach Owner-Option 1 (28.12.2026, #2608) einzeln über die verdeckten
Kontrollkarten (`control=True`, `CTL-only`) adjudiziert:

| Lauf / Auftrag | Alle Referenzkarten (`ALL`) | Nur verdeckte Kontrollkarten (`CTL-only`) | Übrige Alt-Referenz (`NON-CTL REF`) |
|---|---|---|---|
| `g1` (`3.397`) | `n=480`, off `−0,42`, dist `7,29`, far `0,081`, rho `0,87` (PASS) | — | — |
| `g2` gesamt (`3.397`) | `n=480`, off `−0,29`, dist `8,88`, far `0,156`, rho `0,83` | `n=300`, off `+0,53`, dist `7,63`, far `0,123`, rho `0,78` (PASS) | `n=180`, off `−1,67`, dist `10,94`, far `0,211`, rho `0,72` |
| `g2` Auftrag `004` (Versuch 1) | `n=50`, off `−0,20`, dist `10,20`, far `0,180`, rho `0,80` | `n=30`, dist `9,00`, far `0,100`, rho `0,70` (PASS) | — |
| `g3_tiebreak` (`123`, \|g1−g2\|≥25) | `n=36`, off `−0,56`, dist `8,89`, far `0,139`, rho `0,74` (PASS) | `n=30`, off `−0,83`, dist `7,83`, far `0,100`, rho `0,71` (PASS) | — |
| `f1` gesamt (`2.244`) | `n=211`, off `−0,47`, dist `7,77`, far `0,137`, rho `0,83` (PASS) | `n=180`, off `−0,78`, dist `7,44`, far `0,122`, rho `0,84` (PASS) | — |
| `f1` Auftrag `000` (Versuch 1, übernommen) | `n=38`, off `−0,13`, dist `9,87`, far `0,263`, rho `0,73` | `n=30`, off `0,00`, dist `9,33`, far `0,233`, rho `0,73` (PASS) | — |
| `f1` Auftrag `000` (Versuch 2, abgewiesen) | `n=38`, off `−0,39`, dist `11,18`, far `0,263`, rho `0,64` (FAIL) | `n=32`*, off `−0,62`, dist `12,19`, far `0,281`, rho `0,55` (FAIL) | — |
| `g2` Auftrag `004` (Versuch 2, abgewiesen) | `n=50`, off `+0,60`, dist `10,60`, far `0,140`, rho `0,78` (FAIL) | `n=37`*, off `−0,27`, dist `11,35`, far `0,216`, rho `0,64` (FAIL) | — |
| `f2` (`76`) | `n=32`, off `+0,62`, dist `4,69`, far `0,000`, rho `0,81` (PASS) | — | — |
| `f_zweit` (`543`) | `n=70`, off `0,00`, dist `8,43`, far `0,143`, rho `0,79` (PASS) | `n=60`, off `+0,25`, dist `6,92`, far `0,100`, rho `0,81` (PASS) | — |
| `f3_1` Versuch 1 (abgewiesen) | `n=32`, off `−0,62`, dist `9,69`, far `0,250`, rho `0,65` (FAIL: rho `0,65` < `0,70`, abgewiesen) | `n=30`, off `+0,67`, dist `9,67`, far `0,200`, rho `0,66` | — |
| `f3_1` + `f3_2` (`74`, angenommen) | `n=64`, off `+0,39`, dist `6,80`, far `0,109`, rho `0,83` (PASS) | — | — |

\* Die mit `*` markierten `CTL`-Teilmengen sind aus dem laufweiten `controls`-Wörterbuch der
Schlüsseldateien (`key_f1.json`, `key_g2.json`) per `card_ratings.held_back` berechnet und enthalten
einzelne Karten, die in einem anderen Auftrag desselben Laufs als Kontrollkarte dienten.
Die `held_back`-Kennzahlen hängen durch den 5-Fold-Schnitt (`i % 5`) von der ursprünglichen
Paketreihenfolge (`schluessel.json`) ab; `rohlesung/20261228.jsonl` ist deterministisch nach
`(run, job, oracle_id)` sortiert. `f1/000` wertet `38` textgleiche Kartengruppen aus (`39`
`oracle_id`-Zeilen in `rohlesung/20261228.jsonl` treffen `kontrolle/tam.jsonl`). Unabhängig von der
Sortierung verfehlen sowohl `f1/000` Versuch 2 als auch `g2/004` Versuch 2 `distance > 10`.

- **Keine unabhängige Prüfung:** Alle Kontrollkarten (`kontrolle/tam.jsonl`) stammen aus derselben
  früheren Modell-Referenz wie die Angleichung selbst; sie sind kein unabhängiger Beleg.
- **Rohdaten (28.12.):** Alle unbereinigten Rohwerte (`h_roh`) inkl. der abgewiesenen Versuche
  (`f1_r2_abgewiesen`, `g2_r2_abgewiesen`, `f3_1_r1_abgewiesen`) liegen jetzt in
  `rohlesung/20261228.jsonl` (`11.805` Zeilen).
- **`UNKNOWN / NOT_RUN`:** Die rohen Sichtungs-Antwortdateien (`sicht/*.txt`) lagen im Archiv nicht vor;
  die 85-%-Kontrollgrenze der Sichtung ist daher `UNKNOWN / NOT_RUN` und nicht als `PASS` gewertet.
- Der Tie-Break (`g3_tiebreak`) entschied bei `123` Karten mit `|g1−g2| ≥ 25`: `94` nahe `g2`,
  `23` nahe `g1`, `6` mittig.
- Blinder Direktvergleich (`158` Spitzenkarten in `15` Aufgaben, ohne Werte): Top-5-Überlappung 4/5 oder
  5/5 in 12 von 15 Aufgaben (Details in #2608).
- 15 Owner-Paare (`B+-A-BAAAAABBAA`): 12 Richtungspaare `7 MATCH, 3 TIE, 2 CONFLICT`; 3 Gleichpaare
  `1 EQUAL_OK (+5)`, `2 EQUAL_SPREAD (±15)`. Keine Einzelkarten-Sonderregeln.

## Abstand zur Referenzlesung (Chulane-Verlauf, unverändert 27.12.2026)

Heutiger Wert minus Referenz (`kontrolle/`), für alle Referenzkarten mit Wert (Tam-Spalte 27.12.
historisch, ersetzt durch die Tam-Adjudikation oben):

| | Chulane 24.12. | Chulane 27.12., dieselben Karten | Chulane 27.12., alle | Tam 27.12. (historisch) |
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
  gruppiert darüber (−0,1 an 147; −5,3 an 52; −5,5 an 66). Beides enthält Rückkehr zur Mitte. Chulane
  wurde im Auftrag #2608 ausdrücklich nicht neu bewertet.
- Warum Chulane zu niedrig stand, wahrscheinlich mit: Eine zweite Lesung bekam nur, wer beim ersten Lesen
  mindestens 50 erreichte. Zu hohe Erstwerte wurden so gemittelt, zu niedrige blieben stehen. Dazu kamen
  zwei zu strenge Blöcke.
- In den vier großen Läufen vom 27.12. lagen die Leser im Mittel 6 Punkte über der Referenz (Tam +6,5 an
  166 Karten, Chulane +5,8 an 189), auch mit Eichkarten; je Auftrag über alle Läufe −0,1 bis +11,0.
- **Abweichung vom Plan (27.12.):** Der erste Tam-Lauf wurde an der vorher festgelegten Grenze (12 Kontrollkarten,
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
| `chulane/`: `JJJJMMTT-name.jsonl` | `oracle_id`, `name`, `h`, `d4`, `d8`, `role`, `confidence`, `reason` | Lesungen; `h` ist der Wert bei sechs Spielern |
| `tam/`: `JJJJMMTT-name.jsonl` | zusätzlich `second_role`, `parts` (5 Teilnoten `0..4`) | Aufgaben-Lesungen (28.12.2026); `h` ist der Wert bei sechs Spielern |
| `chulane/`, `tam/`: `aussortiert.jsonl` | `oracle_id`, `name` | nicht neu gelesen bzw. in der Sichtung nicht ausgewählt, kein Wert und keine Null |
| `kontrolle/<deck>.jsonl` | `oracle_id`, `name`, `h`, `reason` | Referenzlesung (548 Chulane, 549 Tam, alter Leitfaden): verdeckte Kontrollkarten, Eichkarten, Maßstab der Angleichung |
| `blindprobe/…jsonl` | `oracle_id`, `name`, `h`, `h_datensatz` | erneute Lesung und der damalige Wert im Datensatz (historischer Beleg) |
| `rohlesung/…jsonl` | `deck`, `run`, `job`, `control`, `oracle_id`, `name`, `h_roh` | Werte der Leser vom 27.12. (`20261227.jsonl`) und 28.12. (`20261228.jsonl`, inkl. abgewiesener Versuche) vor der Angleichung (historischer Beleg) |
| `manifest.json` | je Datei `lines`, `sha256`, teils `control_offset`, `shift`, `held_back`, `held_back_jobs`, `ctl_only_*`, `owner_adjudication`, `screening_control_threshold`, `readings`, `note` | Prüfsummen, Versatz, Adjudikation und Prüfung je Block |

- `role` ist eine der Aufgaben in `ratings.ROLES`, `second_role` optional eine zweite Aufgabe (nur Tam),
  `parts` fünf Teilnoten `0..4` passend zur Hauptaufgabe (`rating_board.PART_LABELS`), `confidence` ist
  `s` (sicher), `m` (mittel) oder `u` (unsicher).
- Eine Karte, mehrere Lesungen: Es gilt der Block, dessen Dateiname zuletzt sortiert. Ältere Zeilen
  bleiben als Vorversion stehen.
- Zweitlesung: gespeichert wird das Mittel beider Lesungen in Fünferschritten (liegt es genau
  dazwischen, zählt die zweite); ab 20 Punkten Abstand steht `confidence` auf `u`.
- Chulane (27.12.): Aussortiert sind Karten, deren älteres Arbeitsurteil höchstens 55 Punkte betrug und
  die seitdem nicht gelesen wurden; nachgelesen wurden EDHREC-Rang bis 5.000 (Scryfall 18.12.2026) und
  mindestens 25 von 10.551 gespeicherten Decks (20 von 1.578 auf 60+). Alle eigenen Karten im Pool haben
  einen Wert. Unter dem Rest stehen 283 in der Referenzlesung (6 ab 45, keine ab 60).
- Tam (28.12.): Aussortiert sind `26.785` Karten, die in der Sichtung nach Aufgaben (`leitfaden/sichtung-aufgaben.md`)
  nicht ausgewählt wurden; `74` ergänzende Karten (u. a. `70` Besitzkarten mit altem Wert 25/30) stehen
  in `20261228-aufgaben-nachlese.jsonl`. Die rohe 85-%-Sichtungs-Kontrollgrenze bleibt mangels
  `sicht/*.txt` im Archiv `UNKNOWN / NOT_RUN`.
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

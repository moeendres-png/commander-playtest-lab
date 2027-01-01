# Vorausschau für Entfernen und Kontern (#2686, Blueprint-Phase 2, zweiter Teil)

**Ergebnis:** Der Pilot, der Entfernungszauber und Konter vorher auf einer Kopie der Partie ausprobiert, holt gegen
denselben Piloten ohne diese Proben **52,2 % [49,8; 54,5]** der Paarpunkte (299 von 300 Paaren, p = 0,085). Das vorab
festgelegte Kriterium verlangt eine Untergrenze über 50 % und p < 0,05. Es ist knapp verfehlt, die Vorausschau für
Zauber ist **nicht übernommen**. Ein kleiner Vorteil von etwa zwei Punkten ist möglich, aber nicht belegt.

**Geblieben** sind fünf Fehlerbehebungen, die dabei gefunden wurden (unten).

Einordnung: `SIMULATED_RESULT`, Precon-Tische mit vier Plätzen, Pin `dd51327e3c`, beide Seiten mit Kampf-Vorausschau
und `skipForcedDecisions` wie im Studio. Keine Aussage über ein Deck oder gegen Menschen.

## Was ausprobiert wurde

- **Bridge:** Die Probe nahm auch eine offene Prioritätsfrage an. Die Engine spielte das Fenster auf der Kopie aus, bis
  der Stapel leer war (im Kampf bis zum Kampfende). Danach passten alle. Verdeckte Karten blieben wie beim Kampf leer.
- **Pilot:** Für Spontanzauber und Hexereien mit der Rolle Entfernen, Kontern oder Massenentfernung verglich er Passen,
  die übliche Wahl und andere Ziele mit derselben Stellungsbewertung wie im Kampf, höchstens 12 Proben je Fenster.
  Schwellen: 0,03 Gewinnchance zum Wirken gegen die Regel, 0,02 für ein anderes Ziel oder zum Halten.
- **Code:** Commit `d4bf2a0e2` auf dem Branch von Pull Request zu #2686, danach entfernt.

## Messung

| Lauf | Seeds | Paare | Ergebnis |
|---|---|---|---|
| Entwicklung, vier Fassungen (kein Beleg) | `hash:spell-dev-1:4`, `spell-dev-2:10`, `spell-dev-3a:13`, `spell-dev-4a:12`, `spell-dev-4b:11` | 50 | 62 %, 35 %, 46 %, 54 %, 50 % |
| **Bestätigung** | `hash:spell-confirm-1:50` bis `hash:spell-confirm-6:50` | 299/300 | **52,2 % [49,8; 54,5], p = 0,085** |

Paarpunkte: 31-mal 2, 250-mal 1, 18-mal 0. Kriterium und Zwischenblick vor dem ersten Lauf:
[#2686](https://github.com/moeendres-png/commander-playtest-lab/issues/2686). Zwischenstand nach 149 Paaren: 51,0 %, also
weitergespielt. Ein Rechnerlimit unterbrach die Läufe zwischen den Blöcken; es wurden nur fehlende Seeds nachgespielt,
keiner zweimal gewertet. Neu `6eb903c7b`, alt derselbe Code ohne den Aufruf der Vorausschau, Bridge-JAR `9265aa3ee767…`.
Partien: `pilot_spell_look_ahead_2686_20270101.games.json`.

**Warum so wenig?** In den Entwicklungspartien wählte die Probe nur etwa einmal je Partie anders als die Regel (kleine Stichprobe
aus den Protokollen, nicht in der JSON-Datei). Dazu passt, dass 250 von 299 Paaren gleich ausgehen. Außerdem sieht die Stellungsbewertung den Wert eines Artefakts oder einer
Verzauberung kaum. Wer es noch einmal versucht, sollte zuerst die Bewertung verbessern und mit rund 600 neuen Paaren rechnen.

## Behobene Fehler

Die Proben zeigten Zauber, die den Piloten umbrachten oder gar nicht zustande kamen:

1. **X Leben bezahlen ohne Grenze:** Fire Covenant wurde mit dem ganzen eigenen Leben bezahlt (in den Proben gesehen;
   Toxic Deluge nimmt denselben Weg). Jetzt bleiben 10 Leben übrig; bei Schaden und -X/-X ist X auch nicht größer als nötig.
   Ist kein Leben übrig, wird der Zauber gehalten.
2. **Zusatzkosten nicht erkannt:** Entwine, Buyback, Replicate, Squad und Escalate nahm der Pilot an, ohne sie bezahlen zu
   können. Der ganze Zauber scheiterte und blieb auf der Hand (gesehen bei Grab the Reins und Collective Effort).
3. **Gescheitert mit Zusatzkosten:** Der Zauber wird noch im selben Zug ohne sie versucht.
4. **Partieabbruch in der Bridge:** Tekuthal, Inquiry Dominus: 2 Leben für ein phyrexianisches Symbol versprochen, dann nahm ein Schmerzland
   das Leben. Die Engine nimmt die Aktivierung zurück; die Bridge erkannte das nur bei Zaubern und brach ab. Die
   abgebrochene Partie (Seed 1199445302) läuft jetzt durch.

5. **Endlosschleife:** Zwei Enduring Scalelords („darfst eine Marke legen“) lösen sich gegenseitig aus, und der Pilot sagte endlos
   Ja; der Schaden von Shalai and Hallar lag darunter auf dem Stapel (Seed 97962477, auch auf `main`). Jetzt hört ein Platz
   nach 50-mal Ja je Auslöser und Zug auf. Die Partie endet, und der Platz mit der Kombination gewinnt sie.

Duelle gegen `main` (`1a8a63210`), Kriterium vorab auf #2686: kein Abbruch wegen des Piloten, Intervall nicht ganz unter 50 %.

| Fassung | Seeds | Paare | Ergebnis |
|---|---|---|---|
| Punkte 1 bis 3, erste Fassung (`9908234cc`) | `hash:cost-fix-1:50`, `hash:cost-fix-2:50` | 99/100 | 49,2 % [45,5; 53,0] |
| Nach dem Review (`2f601b131`) | `hash:cost-fix-3:50` | 49/50 | 49,0 % [45,9; 52,0] |

Die erste Fassung hielt bei höchstens 10 Leben auch Karten zurück, die nur in einer Fähigkeit nach X Leben fragen (Tymna), und
wirkte Killing Wave für X = 0. Das Kriterium ist erfüllt, ein Stärkegewinn ist **nicht** gezeigt. Wie oft die Fehler in echten
Partien vorkommen, wurde nicht gezählt. Die zwei fehlenden Paare wurden nach über 20 Minuten abgebrochen: Seed 97962477 ist die
Endlosschleife aus Punkt 5, Seed 740766297 ein Tisch mit Scute Swarm und 471 bleibenden Karten auf einer Seite; ob diese
Partie endet, ist `UNKNOWN`. Punkt 5 kam nach den Duellen dazu: Die ersten 12 Paare der dritten Serie
laufen damit (`fa8be86bb`) in allen 24 Partien unverändert ab, und die hängende Partie endet. Ein eigenes Duell dafür gab es nicht.

## Bekannt, nicht geändert

- Escalate: Modi ohne Ziel zählen bei der Kostenprüfung wie gewählte Modi. Der Pilot lehnt dann einen bezahlbaren
  Zusatzmodus ab; der Zauber selbst kommt zustande.
- Die Schleifenbremse zählt je Auslöser und Text. Eine Schleife, die jede Runde einen neuen Spielstein mit eigenem Auslöser
  erzeugt, bremst sie nicht; eine erlaubte Schleife endet nach 50 Runden, auch wenn mehr nötig wären.
- Vicious Rivalry und Fix What's Broken: X ist nur durch die Lebensreserve begrenzt, nicht durch den Manawert der Karten.
- Sehr volle Tische machen die Kampf-Vorausschau langsam: Ein Paar brauchte rund 20 Minuten, der Median einer Partie liegt bei gut
  einer Minute (Laufzeiten aus den lokalen Protokollen, nicht in der JSON-Datei).

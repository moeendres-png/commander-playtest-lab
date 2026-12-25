# Kartenbewertungen (Chulane und Tam)

## Stand (2026-12-24, #2532)

- Alle gültigen Bewertungen liegen in `data/ratings/`. Skala, Spalten, Zählungen und das Vorgehen für
  neue Karten stehen in `data/ratings/README.md`.
- Die Tierliste (`bewertungen.html`, `/api/ratings`) und der Deckbau lesen direkt von dort. Ein
  frisches Studio zeigt alle Werte ohne Import; Bilder, Typen und Besitz brauchen weiter den Store.
- `tierliste.html` zeigt nur noch die Nutzungsdaten.
- Nicht jede Karte wurde gelesen. Chulane: 5.314 von 18.681 gelesen, 13.367 aussortiert. Tam: 11.667
  von 32.576 gelesen, 20.909 aussortiert. Aussortierte Karten hatten ein altes Arbeitsurteil bis 55,
  wurden nicht gelesen und haben keinen Wert; einzelne gute Karten können darunter sein.
- Auch `Assembly-Worker` und „Name Sticker“ Goblin haben für Tam keinen Wert: Zwei Lesungen lagen an
  den Kontrollkarten 11,7 und 10,4 Punkte zu hoch (erlaubt 5) und wurden abgewiesen (#2561,
  2026-12-24).
- Abstand der heutigen Werte zur Referenzlesung und die Grenzen der Kontrollkarten:
  `data/ratings/README.md`.
- Release-Gate, vorläufige Spur mit Importer, Finder-Board und Qualifikationsskripte sind entfernt
  (Git-Verlauf).
- Die älteren Urteile unter `data/research/` (`tam-chulane-judgments-20261213`,
  `cpl_2108_ratings_20261220` und `_20261223`) sind Verlauf. Die Tierliste liest sie nicht.

## Neue Karten

- Werkzeug: `scripts/card_ratings.py` (`open`, `packets`, `collect`, `check`).
- Eine Korrektur ist ein neuer Block mit späterem Namen. Vorhandene Blöcke werden nicht geändert.

## Unabhängige Qualifikation: `NOT_RUN`

Die Werte sind Modell-Lesungen. Der letzte Anlauf (#2467) ist gesperrt. Ein neuer braucht:

1. zwei benannte Bewerterfamilien, die keinen der Fälle kennen, und einen Verwahrer mit eigenem Konto,
2. getrennte Umgebungen ohne Zugriff auf die Bewertungen (dieses Repo ist öffentlich),
3. einen versiegelten Versandnachweis, **bevor** ein Paket hinausgeht,
4. Fälle, die bisher nicht bewertet wurden und aus der normalen Bewertung herausgehalten werden.

## Gelernt

- Bewerter sind verschieden streng. Eine zweite Meinung zu 48 Karten lag im Mittel 8,6 Punkte tiefer,
  ordnete die Karten aber ähnlich (Spearman 0,83).
  `docs/analysis-reports/rating_second_opinion_sample_48_20261222.md` (2026-12-22).
- Blindstichprobe gegen eine Referenzlesung nach einem Leitfaden: die alten Urteile lagen im Mittel
  21,8 Punkte (Chulane, 548 Karten) und 28,4 Punkte (Tam, 549) zu hoch. Die Referenz wiederholte sich
  auf 2,3 und 3,0 Punkte (je 100 Karten). Ein Teil der Wiederholungen lief beim selben Leser, diese
  Wiederholgenauigkeit ist deshalb wahrscheinlich zu günstig. (#2532, 2026-12-23)
- Ein Leitfaden mit festen Ankerkarten und verdeckten Kontrollkarten je Auftrag hält den Maßstab;
  zwei Tam-Blöcke (b031, b035) lagen an den Kontrollkarten über 5 Punkten und wurden neu gelesen,
  dabei wurde ein weiterer Auftrag abgewiesen (#2532, 2026-12-24).

## Hat nicht geholfen

- Alte Quellen auf einen Maßstab umrechnen: alle 22 Quellen wichen um 11,6 bis 39,1 Punkte ab, 16
  ordneten die Karten schlechter als Spearman 0,70. Deshalb wurde neu gelesen (#2532, 2026-12-23).
- Von 633 Korrekturvorschlägen wurden 120 blind gegengelesen: Vorschlag im Mittel 65,7, blind 38,8,
  alter Wert 48,1. Die Vorschläge wurden nicht übernommen (#2462, 2026-12-21).

# Kartenbewertungen (Chulane und Tam)

## Stand (Chulane 2026-12-27, Tam 2026-12-28; #2532, #2603, #2608)

- Alle gültigen Bewertungen liegen in `data/ratings/`. Skala, Spalten, Zählungen und das Vorgehen für
  neue Karten stehen in `data/ratings/README.md`.
- Die Tierliste (`bewertungen.html`, `/api/ratings`) und der Deckbau lesen direkt von dort. Ein
  frisches Studio zeigt alle Werte ohne Import; Bilder, Typen und Besitz brauchen weiter den Store.
- `tierliste.html` zeigt nur noch die Nutzungsdaten.
- Chulane (unverändert, 27.12.2026): 6.892 von 18.681 gelesen, 11.789 aussortiert (altes Arbeitsurteil
  bis 55). Tam (neu nach Aufgaben, 28.12.2026, #2608): 5.791 von 32.576 gelesen (`S=3, A=41, B=273,
  C=882, D=2.494, F=2.098`; `3.891` zweimal, `123` dreimal nach Tie-Break, `1.777` einmal unter 35 und
  nicht im Besitz), 26.785 aussortiert. Alle `2.177` Tam-Karten ab 35 Punkten und alle `319`
  Planeswalker haben mindestens 2 Lesungen.
- Tam nutzt `leitfaden/tam-aufgaben.md` mit 5 Teilnoten (`parts`, `0..4`), optionaler Zweitaufgabe
  (`second_role`) und Wettbewerbsrang je Aufgabe (`role_rank`/`role_total` in `rating_board`). Die 34
  älteren Tam-Blöcke (23.–27.12.) wurden ersetzt; `blindprobe/20261223-tam.jsonl`,
  `rohlesung/20261227.jsonl` und die nachgereichten Rohlesungen vom 28.12.
  (`rohlesung/20261228.jsonl`, `11.805` Zeilen inkl. abgewiesener Versuche) bleiben als historische
  Belege erhalten.
- Owner-Adjudikation Option 1 (28.12.2026, #2608): `g2` gesamt (`CTL-only far=0,123`), `g2/004`
  Versuch 1 (`CTL-only dist=9,0, far=0,100, rho=0,70`) und `f1/000` Versuch 1 (`CTL-only far=0,233,
  rho=0,73`) einzeln dokumentiert übernommen; die Schwellenwerte in `scripts/card_ratings.py` bleiben
  unverändert. Die abgewiesenen Versuche verfehlten ebenfalls: `f1/000` Versuch 2 (`ALL n=38,
  off=−0,39, dist=11,18, far=0,263, rho=0,64`; `CTL n=32*, off=−0,62, dist=12,19, far=0,281,
  rho=0,55`), `g2/004` Versuch 2 (`ALL n=50, off=+0,60, dist=10,60, far=0,140, rho=0,78`;
  `CTL n=37*, off=−0,27, dist=11,35, far=0,216, rho=0,64`) und `f3_1` Versuch 1 (`ALL n=32,
  off=−0,62, dist=9,69, far=0,250, rho=0,65`, FAIL: `rho < 0,70`, abgewiesen). Mit `*` markierte
  `CTL`-Mengen stammen aus dem laufweiten `controls`-Wörterbuch (`key_f1.json`/`key_g2.json`) und
  können einzelne Kontrollkarten aus anderen Aufträgen desselben Laufs enthalten. Die
  Kontrollkarten stammen aus derselben früheren Modell-Referenz (`kontrolle/tam.jsonl`) und sind
  daher **kein** unabhängiger Beleg. Die 85-%-Kontrollgrenze der Sichtung (`sicht/*.txt` fehlend)
  ist `UNKNOWN / NOT_RUN`.
- Besitz wirkte nie als Bonus und war für Leser unsichtbar, steuerte bei Tam aber die Auswahl für
  die zweite Lesung unter 35 (`f_zweit` + 70 Besitzkarten 25/30 in `20261228-aufgaben-nachlese.jsonl`),
  was den gemittelten Endwert gegenüber einfach gelesenen Karten verändern kann.
- Abstand zur Referenzlesung und Details der Adjudikation: `data/ratings/README.md`.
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

- Leser sind je nach Tag anders streng: In den vier großen Läufen vom 27.12. lagen
  sie im Mittel 6 Punkte über der Referenz, je Auftrag über alle Läufe zwischen −0,1 und +11,0.
  `collect` gleicht deshalb jeden Auftrag an 15 oder mehr Referenzkarten an und prüft das an
  zurückgehaltenen Karten (#2603, 2026-12-27).
- Kontrollkarten müssen aus der ganzen Referenz kommen. Bis zum 24.12. kamen nur Karten infrage, bei
  denen Wert und Referenz schon übereinstimmten; so blieb ein Block mit −15,5 Punkten unbemerkt (#2603).
- Wer nur hohe Erstwerte zweimal liest, drückt den Durchschnitt: Zu hohe werden gemittelt, zu niedrige
  bleiben stehen. Grenzfälle unter der Schwelle gehören auch in die zweite Lesung (#2603).
- Von den aussortierten Karten lohnt sich das Nachlesen dort, wo der Commander selbst sie spielt: In
  mindestens 53 von 10.551 Chulane-Decks: 13 von 345 auf 60 oder mehr. In weniger als 25 Decks: 1 von
  681 (#2603).

## Hat nicht geholfen

- Eichkarten allein: Mit rund 40 Referenzkarten samt Wert vor dem Lesen blieben die Leser zu mild (Tam
  +5,3 statt +7,8, Chulane +6,7 statt +4,6 Punkte). Sie bleiben im Auftrag, ersetzen aber die
  Angleichung nicht (#2603, 2026-12-27).

- Alte Quellen auf einen Maßstab umrechnen: alle 22 Quellen wichen um 11,6 bis 39,1 Punkte ab, 16
  ordneten die Karten schlechter als Spearman 0,70. Deshalb wurde neu gelesen (#2532, 2026-12-23).
- Von 633 Korrekturvorschlägen wurden 120 blind gegengelesen: Vorschlag im Mittel 65,7, blind 38,8,
  alter Wert 48,1. Die Vorschläge wurden nicht übernommen (#2462, 2026-12-21).

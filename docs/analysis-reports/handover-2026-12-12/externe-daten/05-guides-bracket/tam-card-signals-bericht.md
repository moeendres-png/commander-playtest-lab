# Tam Card Signals — Extraktion und Validierung (2026-12-11)

Quelle: owner data folder: `09_Deckbuilder_Daten_1655/commander_card_signals_{1..4}.csv` (Drive, Stand/Upload 2026-11-17). Alle vier Teile heruntergeladen nach `drive-card-signals/`, SHA-256 im Datensatz festgehalten. Keine Drive-Änderung, keine Repo-Schreibzugriffe.

## Selbst nachgezählt

- Gesamtzeilen je Teil: 9.695 / 9.733 / 9.701 / 201. Tam-Zeilen (`commander_slug = tam-the-possibility`): **271, alle in Teil 3**, Teile 1/2/4 enthalten keine Tam-Zeilen.
- Nenner `potential_decks`: **9.094 bei 270 Zeilen**, 9.017 bei 1 Zeile (zeileneigener Nenner belassen, nichts geglättet).
- Eindeutige Karten: 271 von 271 — **keine Duplikate**.
- `num_decks ≤ potential_decks`: in allen 271 Zeilen verifiziert, 0 Verletzungen.
- Kategorien (`list_header`): Planeswalkers 50, Lands 50, Creatures 38, Enchantments 30, Instants 25, Sorceries 24, Mana Artifacts 15, Utility Lands 11, Top Cards 10, High Lift Cards 10, New Cards 5, Utility Artifacts 3 — kategorie-gekappt (max. 50), fehlende Karte ≠ Inclusion 0.
- Spitzen: Command Tower 8.316/9.094, Island 7.757, Forest 7.654, Sol Ring 7.564, Arcane Signet 7.508.
- Namens-Stichprobe gegen Scryfall (11 Karten inkl. Apostroph-Namen und neuer Karten wie Entrust the Spark, Konstrari Annex, The Aetherspark): 11/11 exakt kanonisch.

## Ergebnis

`tam-card-signals.json` (Schema `tam-card-signals-1`, analog `tam-bracket-signals-1`, `bracket: null` je Zeile).

## Label / Grenzen

EDHREC-Gesamt-Aggregat **ohne Bracket** — die Quelle poolt alle Brackets, eine Aufschlüsselung ist daraus nicht möglich. Snapshot 2026-11-17, Kartensignale ohne Decklisten, keine Owner-Verifikation. Nicht mit den Bracket-Signalen poolen und nicht als Bracket-Evidenz verwenden; als Gesamt-Inclusion (N=9.094) ist es die breiteste vorhandene Tam-Basis.

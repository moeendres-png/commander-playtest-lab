# Kartenpreise DE (EUR) — Runde 2, 2026-12-11

Quelle: Scryfall `default-cards` Bulk, Stand 2026-12-11 10:06 UTC.
`prices.eur`/`eur_foil` = Cardmarket-Trend je Printing. Nur lokal, kein Repo-Push.

Regeln (owner): Jede echte Karte bekommt einen Preis. Neue/Zukauf-Karten:
günstigste Variante. Sammlung: exakt das bekannte Printing (Set/Sammlernummer/
Finish aus `02_PHYSICAL_LOTS.csv`), wo unbekannt günstigste Variante als
Näherung markiert. Deckbuild-Datei enthält keine Printing-Daten → dort
günstigste Variante als Näherung markiert.

## Abdeckung

| Gruppe | Einträge | echte Karten | mit Preis | Summe |
|---|---:|---:|---:|---:|
| TAM-Finder | 1.803 | 1.663 | 1.662 | 12.026,99 € (günstigste Variante) |
| Chulane-Finder | 6.543 | 6.543 | 6.528 | 24.758,42 € (günstigste Variante) |
| Deckbuild (getrennt) | 1.325 | 1.324 | 1.323 | 284,21 € (günstigste, Näherung) |

76 Näherung günstigste Variante, 1 ohne Preis.
Teuerste je Kopie exakt: Hexing Squelcher 22,92 €, Hexhaven Invigorator
16,67 €, Faerie Mastermind 12,85 €, Silence 11,07 €, Goldspan Dragon 10,10 €.

## Aufgelöste Runde-1-Lücken

- TAM: 140 Decktitel/Nicht-Karten ehrlich aussortiert (Status
  `nicht_karte_oder_decktitel`). Echte Karten darunter aufgelöst, u. a.
  Esika/Jiang Yanggu/Mu Yanling über Front-Face bzw. Alias,
  „Shalai, Silent Arbiter" als zwei Karten (Summe günstigste je Karte),
  Tam-Namensvarianten → Tam, the Possibility. Karten ohne Nonfoil-Trend
  (z. B. Ajani, Inspiring Leader; Commodore Guff; Estrid, the Masked)
  mit Foil-Trend als günstigster verfügbarer Variante, markiert.
- Chulane: Estrid, Gideon-Varianten, Jace Ingenious Mind-Mage, Kestia,
  Kydele, Mu Yanling, Nazahn, Teferi Timebender, Tuvasa, Vivien u. a.
  aufgelöst (Foil-Trend wo kein Nonfoil-Trend).
  702 unter 1 €, 1.094 unter 5 €); Chulane 6.072 (6.057 mit Preis,
  4.222 unter 1 €, 5.363 unter 5 €), günstigste Variante, aufsteigend.

## Begründete Ausnahmen (kein EUR-Trend vorhanden)

  führen keinen EUR-Trend für irgendein Printing.
- Svega, the Unconventional (TAM): in Scryfall nicht auffindbar
  (unveröffentlicht oder Namensfehler in Quelle).
- Chulane 15 Tokens/Embleme (Beau, Cat Beast, Elf, Everywhere, Fractal,
  Koma's Coil, Mercenary, Robot, Treefolk, Volo's Journal,
  5 Embleme): kein EUR-Trend.
- Deckbuild „Jace": bekannte ausgeschlossene, mehrdeutige Zeile,
  keine eindeutige Karte.

## Dateien

- `preise_<gruppe>.csv/.json` mit Status, Oracle-Name/-ID, Preis,
  Variante/Set/Sammlernummer bzw. Sammlungs-Varianten, Preisart,
  Quelle, Bulk-Stand, Abruf.
  `preise_runde2.py` (wiederholbar, 429 = harter Stopp),
  `preise_sammeln.py` (Runde 1).
[Sammlungs-Aggregate aus Datenschutzgruenden entfernt.]

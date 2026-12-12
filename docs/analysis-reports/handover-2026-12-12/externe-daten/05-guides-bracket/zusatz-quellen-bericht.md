# Zusatz-Quellen Tam, the Possibility — weitere öffentliche Quellen (2026-12-11)

Datensatz: `zusatz-quellen.json`. Nur öffentliche Quellen, kein Moxfield, keine bezahlten Dienste, kein Rate-Limit-Bypass. **TurnZero und EDHREC wurden in diesem Lauf nicht erneut versucht** (429 am 2026-12-11, nur vermerkt); MoxGate/EDHMeta ebenfalls nicht erneut versucht (429 im Vorlauf). Keine Repo-Schreibzugriffe, keine Kommentare. Bracket nur quellenberichtet, Nenner je Quelle getrennt, nichts gepoolt, unbekannt ≠ 0.

## Ergebnis kurz

- **1 neue vollständige, attribuierbare Liste erfasst** (Proxy Scriptorium, B3).
- **23 Ablehnungs-Gruppen** mit Grund/Bracket im Datensatz, darunter große öffentliche Kohorten, die per Textabruf nicht als vollständige Listen erfassbar sind (Archidekt 1000+ Treffer, MTGGoldfish 119 Decks, TableCommander 219 Decks mit Tam, DeckCheck 25 suchsichtbare Decks).
- **Kein neues verifiziertes B5-Deck.** Einziger B5-Hinweis: Archidekt-Suchsnippet mit einem 100-Karten-Deck „Bracket: cEDH (5)“, Autor/Titel/Liste nicht sichtbar — unverifiziert.

## 1. Erfasst: Proxy Scriptorium B3

| Feld | Wert (Herkunft: Seite, Abruf 2026-12-11) |
|---|---|
| Quelle / URL | Proxy Scriptorium, https://proxyscriptorium.com/blogs/deck-guides/how-to-play-tam-the-possibility-in-commander |
| Autor | nicht genannt → `null`, Attribution an die Quelle (wie Nerd Leagues) |
| Publiziert / Update | 2026-10-12 (Additional Details: 2026-10-12T20:51:48-07:00) |
| Bracket (Quelle) | **B3** („Bracket 3 · Planeswalker Tribal · 100 cards“; 1 Game Changer: Narset, Parter of Veils) |
| Liste | **100 Karten, selbst gezählt**: Commander 1, Creatures 14, Planeswalkers 22, Instants 6, Sorceries 6, Artifacts 6, Enchantments 9, Lands 36; genau 1× Tam, the Possibility |
| Chandra, Torch of Defiance | **ja** (1/1 in dieser Quelle) |
| Primer/Match | Deck-Guide/Primer mit Rollen, Combos, How-to-Play, Bracket/Rule-0; keine Match-Daten. Seite bewirbt zugleich ein Proxy-Deck ($45) — Liste ist die Guide-Liste |
| Fingerprint | `1e7b43f0dbea7826` (kanonisch wie `validate_decks.py`: SHA-256 über sortierte `qty×name`, 16 Hex) |

**Validierung (selbst nachgerechnet):** 100/100, 100 eindeutige Namen, 0 Singleton-Verletzungen (keine Mehrfachmengen), 0 gebannte Karten, 0 unbekannte Namen, alle 100 Commander-legal. Referenz: Scryfall-Facts + Banned-Liste (83 Karten, `banned:commander`) aus der Validierung vom 2026-12-11; für Raffine's Tower (nicht im Vorbestand) 1 Einzelabfrage Scryfall `/cards/named` (legal, Land — Plains Island Swamp).

**Duplikate:** gegen alle 29 vorhandenen Listen geprüft (kuratiert.json: 7 kuratiert + 5 TopDeck; kohorte-breit-validiert.json: 17) — **0 exakte Duplikate**. Höchste Überschneidung: Nerd-Leagues-B3 **85/100** gemeinsame Namen, Nerd-Leagues-B4 82/100, Playgroup „Super Duper Friends“ 80/94 (unvollständig extrahiert). Die Proxy-Liste ist damit inhaltlich sehr nah an der Nerd-Leagues-/Average-Deck-Familie — **nicht als unabhängiger Vote werten**.

**Inclusion je Quelle getrennt:** Proxy Scriptorium N=1 valide Liste → jede Karte 1/1, Chandra ToD 1/1; keine Aussage darüber hinaus, nichts gepoolt. Alle abgelehnten Quellen: N=0 erfasste Listen, Inclusion **unbekannt** (nicht 0).

## 2. Ablehnungen (23 Gruppen, Details + URLs im Datensatz)

**Listen vorhanden, aber im Textabruf nicht extrahierbar:**
- **DeckCheck:** 25 suchsichtbare Tam-Decks mit Creator + Bracket (B2: 2, B3: 10, B4: 13; alle 25 mit URL/Creator/Bracket in `deckcheck_candidates`). Verifiziert an SzethTruthless (B4): Overview + „Decklist (100 cards)“, aber keine Kartennamen im Abruf, kein Datum.
- **MTGGoldfish:** Archetyp-Seite meldet **119** Tam-Commander-Decks. Verifiziert an „Super Friends“ (Estimated Bracket 3, 2 Game Changers, Deck Date 2026-10-20, Primer-Wincons): keine Liste/kein Autor im Abruf. Beispiele im Datensatz (u. a. Tam 5c V7 est. 1+, 2026-09-24, Primer; WUBRG Planeswalkers nur 99 Karten; Bracket-1-Deck von Progatus, 2026-10-07).
- **Archidekt:** Suchsnippet **1000+** Tam-Decks; Textabruf rendert keine Listen (verifiziert: Finneon10001, 100 Karten, 2026-12-07). Snippet-Notizen: SirJonas „F.R.I.E.N.D.S“ B4-Primer (105 Karten), Deicide2020 B4, ein **B5-(cEDH)-100er ohne sichtbaren Autor** (unverifiziert), unvollständige Decks (21 bzw. 65 Karten).
- **TableCommander:** Karten-Seite meldet Tam in **219 Decks**; 3 Deckseiten nur als Summary (B4-Schätzung, 5 Spiele/60 %; B4-Schätzung, 6 Game Changers; B3-Schätzung, 3 Spiele/67 %), keine Namen/Autoren/Daten. Bracket dort ist Plattform-Schätzung, keine Autor-Angabe.
- **EDH.Wiki:** 5 Average-Decks (B2 Core, B3 Upgraded, B4 Optimized, Budget, Expensive), Kategorie-Header je 99+Commander, Chandra ToD in B2/B3/B4/Budget-Snippets ja, Expensive unbekannt. Aggregat ohne Autor/Datum; B3-Abruf lieferte nur die 22 Planeswalker-Namen.
- **Deckstats** (B4-Titeldeck, nur Kategorie-Zähler = 100; Laurenz 100 Karten 2026-09-30; Niijima 100 Karten 2026-09-28; marakov62 117 Karten), **ManaBox** (nur Titel), **MetaMox Luno B4** (Snippet, bekannte Extraktionsgrenze).

**Unvollständig extrahiert (Playgroup, bekanntes Muster):** Beosys 94/100 Namen (Header 100, Chandra ja), G59$ 96 reale Namen + Token/Embleme (Chandra ja), Tptchris95 96/100 (Chandra ja). Keine Bracket-/Datums-/Match-Angaben auf den `/cards`-Seiten; fehlende Karten nicht rekonstruierbar.

**Vollständig, aber nicht attribuierbar:** KoTT zweites Community-Deck (99+Tam=100, Chandra ja) ohne Autor/Datum/Bracket — gleiche Ablehnung wie das erste KoTT-Deck in `kuratiert.json`.

**Sonstige:** mtgcommander.ai B3 (KI-Liste, kein Autor), Christopher's Corner V1 B3-Auto-Schätzung (Pilot Galahad21588, 2 Spiele 0–2, 110 bekannte Karten/105 distinct, replay-abgeleitet, evtl. partiell), MTGDecks-Mirrors der TopDeck-Turnierdecks Cianci/James Taylor (Duplikat-Quelle, nicht doppelt zählen), YouTube Standard-Brawl (kein Commander-100), Instagram/Facebook-Videos ohne vollständige Liste.

**Nicht erneut versucht (429-Disziplin):** TurnZero (weitere Decks nur aus Snippets vermerkt: B2-Floor-Deck mit Chandra ToD, „Tam Superfriends“ B4-Floor mit 97 Karten), EDHREC (weitere Deckpreviews nur in Snippets gesehen), MoxGate/EDHMeta (429 im Vorlauf).

## 3. Einordnung

Die kuratierte Bracket-Evidence wächst durch diesen Lauf um genau **eine B3-Liste** (Proxy Scriptorium, quellenverwandt zur Nerd-Leagues-Familie, 85/100 Überschneidung mit deren B3). Für B4/B5 bleibt die verifizierte Basis unverändert dünn bzw. leer — obwohl öffentlich große B3/B4-Kohorten existieren (DeckCheck, Archidekt, MTGGoldfish, TableCommander), sind sie mit den hier erlaubten Mitteln (Textabruf, kein Moxfield, kein Rate-Limit-Bypass) nicht als vollständige attribuierbare Listen erfassbar. Dafür wäre ein Live-Browser-Abruf der jeweiligen Deckseiten oder ein normaler API-Zugang nötig; das ist hier nicht möglich/beauftragt und wird als offene Grenze benannt, nicht geraten.

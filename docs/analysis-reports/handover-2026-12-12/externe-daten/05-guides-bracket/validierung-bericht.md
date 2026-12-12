# Validierung der gesammelten Tam-Decks + Guide-Evidence (2026-12-11)

Datensätze: `kohorte-breit-validiert.json` (17 Decks, Nenner je Slice getrennt), `guide-evidence-validiert.json` (299 Zeilen). Referenz: Scryfall-API `/cards/collection` (527 Namen in 8 Anfragen) + `/cards/named` nur für 9 DFC-Namen (8 namensgleich aufgelöst) + Banned-Liste per Suche `q=banned:commander` (**83 Karten, Abruf 2026-12-11**). Keine Repo-Schreibzugriffe, keine Kommentare, nichts gepoolt, unbekannt nie als 0. Skripte: `validate_fetch.py`, `validate_decks.py`.

## EDHREC Optimized/Planeswalkers (12 Decks): 12/12 valide

- Struktur selbst nachgerechnet: alle 12 genau **100 Karten, genau 1× Tam, the Possibility**, keine Singleton-Verletzung (Mehrfachmengen nur Basic Lands; auffällig, aber legal: Deck `83883d06…` mit 23× Island, 33 Länder gesamt).
- Namen: 1.519/1.526 Deck-Zeilen exakt kanonisch; 7 Zeilen sind legitime Front-Face-Namen von DFCs, kanonisch zugeordnet (Tamiyo, Inquisitive Student; Esika, God of the Tree ×2; Nicol Bolas, the Ravager; Mila, Crafty Companion ×2; Ojer Taq, Deepest Foundation). **0 UNKNOWN in den Decks.**
- Legalität: alle 1.526 erfassten Deck-Karten `legal` in Commander, **0 gebannte Karten**; Farbidentität jeder Karte ⊆ WUBRG (Tam-Identität WUBRG per Scryfall bestätigt).
- Chandra, Torch of Defiance nachgezählt: **8/12** — Flag im Datensatz korrekt.

## Playgroup Top 5: 0/5 valide, Lücken exakt beziffert

Alle erfassten Karten sind kanonisch, legal, Singleton-konform; einziger Fehler je Deck ist die Kartenzahl. Welche konkreten Karten fehlen, ist aus den erfassten Daten **nicht bestimmbar** (Kategorie-Zähler der Seiten liegen nur als Summen vor) — die Lücke ist nicht schliessbar, die Listen bleiben unvollständig markiert:

| Deck | erfasst | Kategorie-Zähler | fehlt gg. Zähler | fehlt gg. 100 |
|---|---|---|---|---|
| Super Duper Friends | 94 | 100 | 6 | 6 |
| Tam's Superfiends | 94 | 100 | 6 | 6 |
| Walking Planes | 56 | 68 (ohne Lands-Abschnitt) | 12 | 44 |
| The Walkers | 97 | 100 | 3 | 3 |
| Superfriends | 95 | 100 | 5 | 5 |

Walking Planes enthält 0 Länder in der Erfassung — der fehlende Lands-Abschnitt erklärt 32 der 44 fehlenden Karten nur der Grössenordnung nach, nicht als belegte Zahl. Chandra ToD in 2/5 erfassten (unvollständigen) Listen, nachgezählt und Flag korrekt.

## Duplikate

- **0 exakte Duplikate** (kanonische Multiset-Fingerprints neu berechnet), innerhalb und zwischen den Slices.
- **0 Fast-Duplikate ≥95 %** (Jaccard auf eindeutigen kanonischen Namen). Höchste Ähnlichkeit überhaupt: 44,8 % (EDHREC-Deck 8 vs. Super Duper Friends, 60 gemeinsame Karten); höchste innerhalb EDHREC: 37,0 % (Decks 5 vs. 8). Playgroup-Vergleiche bleiben wegen der Unvollständigkeit schwach.

## Guide-Evidence (299 Zeilen)

- 298/299 Zeilen exakt kanonisch, alle legal, 0 gebannte Karten, keine Aliasse/Schreibfehler zu korrigieren.
- **1 UNKNOWN: „Shalai, Silent Arbiter"** (Possibility Engine, `recommended`, Rolle protection). Kein Scryfall-Treffer; Fuzzy-Treffer „Silent Arbiter" ist eine andere Karte und wurde **nicht** zugeordnet. Damit: 150 eindeutige Roh-Namen → 149 kanonisch; 183 `recommended`-Zeilen auf 105 Roh-Namen → **104 kanonisch belegte Karten** + 1 unbekannt.
- Farbidentität aller 298 belegten Zeilen ⊆ WUBRG.

## Fazit

Die 12 EDHREC-Listen sind sauber validiert und für Inclusion-n/N (Nenner 12) verwendbar. Die 5 Playgroup-Listen sind strukturell fehlerfrei, aber unvollständig (3–44 Karten fehlen, nicht rekonstruierbar) und nur mit Vorbehalt nutzbar. Guide-Evidence ist bis auf einen unbekannten Kartennamen vollständig kanonisch.

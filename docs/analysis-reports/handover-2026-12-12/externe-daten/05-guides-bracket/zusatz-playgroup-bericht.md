# Zusatz Playgroup — Tam, the Possibility (2026-12-11)

Nur Playgroup, nur Textabruf (`browser.search/open`), kein Live-Browser, kein Moxfield, keine Repo-Schreibzugriffe. Datensatz: `zusatz-playgroup.json`. Alle Listen **partiell** — nichts geraten, Fingerprints nur als `partial` markiert.

## Commander-Seite (frisch, 2026-12-11)
https://playgroup.gg/commanders/4925-tam-the-possibility — 778 Decks (468 mit ≥1 Spiel), 1.404 Spiele, 506–821, 36 % WR, Elo 1.611, Rang #466, Refresh 11.12.2026. (Vorher: 1.403 Spiele/506–820.) Nur **Top 5** öffentlich gelistet, keine Bracket-Spalte, kein Verzeichnis aller 778 per Textabruf.

## Decks (7 erfasst, 0 vollständig)

| Deck / Autor | Rang | Bilanz | Bracket (Quelle) | Erstellt | Extrahiert / Kategorie-Summe | Fehlend gg. Zähler | Chandra ToD |
|---|---|---|---|---|---|---|---|
| Super Duper Friends / hoopsteve25 | 1 | 12/24 | null (unverifiziert) | — | 94/100 | 6 (PW 16/21, Creatures 14/15) | ja |
| Tam's Superfiends / AskUv | 2 | 3/4 | null | — | 94/100 | 6 (PW 16/22) | ja |
| Walking Planes / dag114 | 3 | 9/12 (8/10 + 1/2 Pilot) | null | — | 56/68 sichtbar | 12 sichtbar (PW 14/23, Creatures 8/10, Sorceries 5/6); **Lands-Sektion fehlt komplett**, kein Zähler | unbekannt |
| The Walkers / CrisRuts | 4 | 6/10 | null (unverifiziert) | — | 97/100 | 3 (PW 13/16) | unbekannt |
| Superfriends / [redacted] | 5 | 6/6 | **B3 · Upgraded** (Stats-Snippet, Crawl ~52 T. alt, damals 4–0) | 2026-09-29 | 95/100 | 5 (PW 29/33, Sorceries 5/6) | unbekannt |
| Tam & Superfriends / SirCarrot93 | — | ?/8 (Snippet alt: 4–3/7) | **B3 · Upgraded** (Snippet) | 2026-10-19 | 92/100 | 8 (PW 17/24, Instants 6/7) | unbekannt |
| fun bracket 3 / oldmansavage | — | ?/17 (Snippet alt: 3–1–6/10) | **B3 · Upgraded** (Snippet) | 2026-10-14 | 94/100 | 6 (PW 11/16, Creatures 15/16) | unbekannt |

URLs (Cards/Stats) je Deck im JSON. Stats-Zusatz: Super Duper Ø Gewinnrunde 9,8/Combat; Walkers 9,5; SirCarrot 8,0/Alternative; oldmansavage 9,3/Combat.

## Was exakt nicht geht (Textabruf-Grenzen)
1. **Vollständige Listen:** `/cards`-Textabruf lässt systematisch Namen aus, konzentriert bei Planeswalkern (s. Tabelle). Kategorie-Zähler summieren bei 6/7 Decks auf 100, extrahiert werden 92–97; bei Walking Planes fehlt die Lands-Sektion ganz (56 extrahiert, sichtbare Summe 68). Für die fehlenden Namen wäre ein Live-Browser nötig.
2. **Bracket-Tags:** Existieren auf Playgroup (Beweis: 3 Snippets „Bracket 3 · Upgraded“), aber der **Header der Stats-Seiten fehlt im frischen Textabruf** (Bracket/Created/Wins nicht enthalten). Für Super Duper Friends, The Walkers, Tam's Superfiends, Walking Planes lieferten gezielte Suchen keinen Tag → `null`, B3-Behauptung aus #2248 bleibt unverifiziert. Keine Bracket-Angabe wurde aus Game-Changer-Zahl o. Ä. abgeleitet.
3. **Alle 778 Decks / Ränge >5:** Commander-Seite zeigt nur Top 5; kein durchblätterbares Verzeichnis im Textabruf.
4. **Aktuelle Siege** bei SirCarrot/oldmansavage: nur Spielezahl (8 bzw. 17) frisch belegbar, Siege nur aus altem Snippet.

## Duplikate / Inclusion
- Top-5 sind dieselben Decks wie in `frag-playgroup.json`/`kohorte-breit-validiert.json` (Playgroup-Slice) bzw. `kuratiert.json` (Super Duper/The Walkers) — Partial-Mengen exakt gleich, keine neuen Duplikate. SirCarrot/oldmansavage: kein exakter Partial-Treffer; max. Overlap 29 bzw. 36 Namen (gg. Super Duper Friends). Vollständige Duplikate sind bei Partial-Listen nicht ausschließbar.
- Inclusion nur getrennt/beschreibend im JSON (≥4/7, Untergrenzen): u. a. Ajani Unrelenting, Sol Ring, Tam 7/7; Command Tower, Interplanar Beacon, Vraska Betrayal's Sting, Arcane Signet 6/7. Nicht poolen.

## Ablehnungen
Weitere Playgroup-Treffer aus Suche (Osharoo, G59$, Talen, mxyhxm, Tptchris95, marcoox94, Beosys, Ethan, ButteredFrog, BryantTheAuthor, Gravinct818) nicht aufgenommen: nicht Top-5, keine Bilanz/Bracket im Snippet belegt, Listen nur partiell — keine unkuratierten Partial-Listen ohne Match-/Bracket-Evidence. (marcoox94-Snippet zeigt viele Game Changers/Ad Nauseam/Thassa's Oracle, aber kein Bracket-Tag — nicht als B5 gewertet.)

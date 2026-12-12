# Kuratierte Tam-Referenzen + B5-Suche (#2248 / #2254)

Stand: 2026-12-11. Datensatz: `kuratiert.json` (Teil-Dateien: `kuratiert-teil-listen.json`, `kuratiert-teil-playgroup.json`, `kuratiert-teil-b5.json`, `kuratiert-teil-topdeck.json`). Nur öffentliche Quellen, kein Moxfield geöffnet, keine Repo-Schreibzugriffe. Bracket nur quellenberichtet; Kohorten getrennt, nichts gepoolt; unbekannt ≠ 0. Owner-Priorität B3–B5 eingehalten (B2 nur, weil sie in derselben Nerd-Leagues-Quelle ohne Mehraufwand mitkam).

## 1. Kuratierte Referenzen (7 erfasst, 5 vollständig)

| ID | Quelle / Autor | Datum | Bracket (Quelle) | Karten | Chandra ToD | Primer/Match |
|---|---|---|---|---|---|---|
| draftsim-b3 | Draftsim, A.L. Walser | pub. 2026-10-12 | **B3** („solidly a Bracket 3 deck") | **100** ✓ | nein | Primer ja, keine Match-Daten |
| foiltilt-b4 | FoilTilt „Treaty Violation", Autor nicht genannt | Liste updated 2026-11-19 | **B4** („single-bracket list at Bracket 4", 6 Game Changers) | **100** ✓ | nein | Play Guide, keine Match-Daten |
| nerdleagues-b2 | Nerd Leagues, Autor nicht genannt | pub./upd. 2026-10-08 | **B2** | **100** ✓ | **ja** | Guide, keine Match-Daten |
| nerdleagues-b3 | Nerd Leagues | 2026-10-08 | **B3** (1 Game Changer) | **100** ✓ | **ja** | Guide |
| nerdleagues-b4 | Nerd Leagues | 2026-10-08 | **B4** (9 Game Changers) | **100** ✓ | **ja** | Guide |
| playgroup-super-duper-friends | Playgroup, hoopsteve25 | Refresh 2026-12-10 | B3 behauptet (#2248-Kommentar), **im Abruf nicht verifizierbar** → null | **94/100** (6 Namen fehlen im Textabruf) | ja | **12 Siege / 24 Spiele**, häufigste Gewinnart Combat damage, Ø Gewinnrunde 9,8 |
| playgroup-the-walkers | Playgroup, CrisRuts | — | B3 behauptet, **nicht verifizierbar** → null | **97/100** (3 Planeswalker fehlen) | **unbekannt** (könnte unter den 3 Fehlenden sein) | **6 Siege / 10 Spiele**, Ø Gewinnrunde 9,5 |

Alle vollständigen Listen selbst gezählt: exakt 1× Tam, the Possibility + 99. Playgroup-Bilanzen 12/24 und 6/10 frisch bestätigt; Kategorie-Summen dort 100, aber der Textabruf listet weniger Namen — für die fehlenden 6 bzw. 3 Karten wäre ein Live-Browser-Abruf der `/cards`-Seiten nötig (in dieser Lane nicht möglich). Nichts geraten.

**Zielkorridor 10–20:** erreicht sind 5 vollständige Listen aus 3 Quellen + 2 Playgroup-Referenzen mit Match-Evidence (unvollständig extrahiert). Weitere Kandidaten-Suche (B3–B5 priorisiert) ergab **keine** weitere vollständig erfassbare, attribuierbare Liste; 17 Ablehnungen mit Grund und Bracket-Angabe im Datensatz, u. a.: TurnZero Precon+ „Spark Summit" (B3, 100 Karten, Abruf HTTP 429 — nicht wiederholt, Autor/Bracket unverifiziert), MainTable Beuuah (B4, nur 80 Karten), MainTable rhum78 (B3, 88 Karten), MetaMox-Listen (B3/B4, keine Kartennamen im Abruf), Archidekt „Tam and Jace Superfriends" / „Tam of Possibility" (je B3 laut Primer, keine Liste im Abruf), KI-/Auto-Listen ohne Autor. GameTyrant (Liste nur Moxfield) und DeckCortex (keine eigene Liste) bleiben nicht erfassbar.

## 2. Duplikate / Überschneidungen (selbst nachgerechnet)

Fingerprint = SHA-256 über sortierte (Name, Menge)-Paare inkl. Commander. Geprüft: 12 Listen (7 kuratiert + 5 TopDeck-Turnier). **Exakte Duplikate: keine.** Gemeinsame unterschiedliche Kartennamen unter den 5 vollständigen kuratierten Listen: Nerd-Leagues-intern hoch (B3∩B4 = 85, B2∩B3 = 74, B2∩B4 = 68 — gleiche Quelle, verwandte Builds, nicht unabhängige Votes), quellenübergreifend 29–49 (Draftsim∩FoilTilt = 29 als Minimum). Nenner bleiben getrennt.

## 3. B5-Suche (#2254): keine verifizierte B5-Liste gefunden

Nicht „es gibt keine" — Suchweg je Quelle im Datensatz (`b5_search`):
- **EDHTop16:** kein Tam-Treffer.
- **EDHREC:** Bracket-Filter 1–5 vorhanden, aber keine indexierte cEDH-Ansicht, keine sichtbare Bracket-Verteilung → B5-Inhalt unbelegt (unbekannt ≠ 0).
- **Playgroup:** 778 Tam-Decks, 1.403 Spiele, 36 % WR — kein Bracket-Feld/Label; kein B5-Tag auffindbar.
- **Web:** kein explizites „Bracket 5" für eine identifizierbare Tam-Liste. Aggregat-Hinweis: EDHTuner (09.12.2026) meldet 1 von 18 öffentlichen Tam-Decks als von Moxfield als „bracket 5" gelistet — ohne Autor/URL/Karten, Moxfield auftragsgemäß nicht geöffnet → nicht verifizierbar.
- **TopDeck-API** (Attribution: Data provided by TopDeck.gg): Fenster 2026-10-01–12-11, 3.527 Turniere, **5 Tam-Turnierdecks**, alle Listen vollständig (1+99, selbst gezählt), **kein einziges mit explizitem Bracket-5-Label** → Turnier-Kontext, nicht B5:
  1. 2026-11-08 Lega Commander S2 Tappa 1, Platz 6/15, 1-0-2, Chandra ja
  2. 2026-11-21 Friday Night Fight – CEDH Style!, Platz 2/13, 2-0-1, Chandra nein
  3. 2026-11-28 Shuffle N Roll's cEDH Off Meta Tournament, Platz 17/22, 0-0-3, Chandra ja (Off-Meta-/Beginner-Event, Top-Commander gebannt)
  4. 2026-11-29 Lega Commander S2 Tappa 2, Platz 14/18, 0-0-3, Chandra ja
  5. 2026-12-05 Commander Navideño Barcelona, Platz 2/31, 0-0-2, Chandra ja
  Abdeckungsgrenze: Tam-Teilnahmen ohne eingereichte Deckliste sind über die API unsichtbar. Kein 429, Limits eingehalten.

## 4. Konsequenz für #2254

Verifizierte Bracket-Evidence aus dieser Sammlung: B3 = 2 vollständige Listen (Draftsim, Nerd Leagues) + 2 Playgroup-Referenzen mit B3-Behauptung (unverifiziert, Listen unvollständig); B4 = 2 vollständige Listen (FoilTilt, Nerd Leagues); **B5 = keine verifizierte Liste** (unbekannt, nicht 0). Die 5 TopDeck-Turnierlisten sind eine eigene Kohorte ohne Bracket-Label und dürfen nicht als B5 geführt werden. Für einen B4/B5-Boost ist die Basis damit weiterhin dünn (je 1–2 Listen, Nerd-Leagues-Listen quellenverwandt).

## Offene Punkte
- Playgroup-Listen vervollständigen (6 bzw. 3 fehlende Karten) und B3-Tags prüfen: Live-Browser-Abruf der `/cards`-Seiten nötig.
- TurnZero „Spark Summit" (B3) nach 429 später erneut versuchen.
- Overlap zu TAM-91/TAM-Chandra-381 weiterhin nur mit Owner-Exporten prüfbar.

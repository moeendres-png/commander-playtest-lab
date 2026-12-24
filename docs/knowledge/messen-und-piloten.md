# Messen und Piloten

Alle Zahlen sind `SIMULATED_RESULT`. Die Messregeln stehen in `AGENTS.md` §4.

## Laufzeiten zum Planen (Cloud-Container)

| Lauf | Worker | Pin | Dauer | Quelle |
|---|---|---|---|---|
| 36 Referenzspiele | 4 | `a1440b80` | rund 7,5 Minuten | #2485, 2026-12-22 |
| 120 Duell-Paare (240 Partien) | 4 | `a1440b80` | 35 bis 45 Minuten | #2487, 2026-12-23 |
| 8 Sitze, 4 Partien | 1 | `a321e213` | 482 bis 511 s | `docs/analysis-reports/tam-8seat-smoke-2226.md` |

- Gleiche Läufe schwanken um bis zu 50 s je 36 Spiele. Tempogewinne unter etwa 10 % brauchen
  Wiederholungen.
- Durchsatz nicht messen, während auf derselben Maschine Tests laufen (#2492).
- Ein Neustart des Containers beendet Hintergrundläufe. Lange Messungen in Teilen fahren und
  Ergebnisse je Teil sichern.

## Spielstärke messen

- Zwei Pilotstände gehören an denselben Tisch: gleiche Decks, gleicher Seed, jede Partie zweimal mit
  getauschten Sitzen. Läufe, in denen alle Sitze denselben Piloten haben, zeigen Verhalten, aber
  keine Stärke. Werkzeug: `scripts/pilot_duel.py` (2, 4, 6 oder 8 Sitze, `--record` für jede
  Entscheidung). Beispiel: `docs/analysis-reports/pilot_duel_abilities_names_2487_20261223.md`.
- Die meisten Paare enden gleich (64 von 74 im Entwicklungslauf zu Paket D). Der Umfang muss deshalb
  groß sein und vor der ersten Bestätigungspartie feststehen. Entwicklungs- und Bestätigungsseeds
  trennen.
- Bei gepaarten Deck-Vergleichen bringen identische Partien keine Information: 14 von 40 bei einer
  getauschten Karte, 0 von 40 bei neun (#2492).
- 40 Paare entscheiden nichts über ein Deck.
- Bei wenigen getauschten Karten übernimmt das Studio Partien, in denen keine davon auftauchte. Die
  strengere Regel nach dem Review lässt auf den gemessenen Protokollen (ein Tausch, dieser Tisch) 0 von 40
  ableiten; die erste Fassung übernahm 13 von 40, alle gleich der gespielten Partie. Ersparnis dort
  jetzt: keine Partie. Abschalten mit
  `COMMANDER_LAB_STUDIO_DERIVE_GAMES=0`. Bericht: `docs/analysis-reports/derived-games-2523-20261224.md`.

## Fallen

- XMage schreibt Kartennamen ohne Akzente. 90 Karten des Katalogs (zum Beispiel Andúril) waren
  dadurch für den Piloten unbekannt (#2487).
- Vor einer langen Messung im Claim nennen, welche Seeds laufen, damit sie niemand doppelt startet.

- `BRIDGE_ERROR` in einem Duell ist geschwärzt. Den Klartext trägt `diagnostics` der Ausnahme in
  `engine/rules/full_game.py`; einmal lokal in einer Kopie des Baums ausgeben. `DECISION_ADVANCE_TIMEOUT`
  mit `ManaOptions` im Stapel ist die Mana-Berechnung aus #2485, kein Pilotfehler.
- Eine Messung kann einen alten Fehler auslösen, den die Änderung nicht enthält: `ENGINE_FAILURE` mit
  `XMAGE_ACTION_EXECUTION_FAILED` nach einer begonnenen Kostenzahlung ist meist ein Pilot, der zu wenig
  auswählt. Die Partie mit `--record` nachspielen und die letzten Entscheidungen lesen.
- `pool.map` schreibt Teile der Reihe nach. Eine langsame erste Partie sieht wie ein Stillstand aus.

## Hat geholfen

- **Fähigkeiten nur, wo Kosten und Zeitpunkt passen** (Paket D): 199 von 200 Paaren, 54,5 % [51,5; 57,3].
- **Kartennamen ohne Akzente** (Paket F): 12 Paare, 58,3 % [50,0; 70,8], eine Richtung, kein Nachweis.

## Hat nicht geholfen

- **Angreifer, die zusammen töten, greifen zusammen an** (Paket A): 15 Paare, 14 gleich, 1 verloren,
  46,7 % [40; 50], `UNDECIDED`, zurückgenommen (#2487, 2026-12-22).
- **Vorausschau in der Engine** (#2483): 40 Paare, 48,8 % [37,5; 60,0], rund siebenmal so lange je
  Partie. Der Vorlauf mit 24 Paaren hatte 58,3 % gezeigt. Ein neuer Anlauf braucht zuerst eine bessere
  Stellungsbewertung. Code: Commit `2dd21d5f5`.
- **Deckplan aus der Precon-Anleitung:** 78 Paare, 50,0 % [43,6; 56,4]. Er ändert Partien, ohne den
  Piloten stärker zu machen, und macht Deckvergleiche damit nur unruhiger (#2487).

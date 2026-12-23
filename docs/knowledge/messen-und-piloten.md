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
  keine Stärke. Das Duell-Werkzeug entsteht in #2487.
- Die meisten Paare enden gleich (64 von 74 im Entwicklungslauf zu Paket D). Der Umfang muss deshalb
  groß sein und vor der ersten Bestätigungspartie feststehen. Entwicklungs- und Bestätigungsseeds
  trennen.
- Bei gepaarten Deck-Vergleichen bringen identische Partien keine Information: 14 von 40 bei einer
  getauschten Karte, 0 von 40 bei neun (#2492).
- 40 Paare entscheiden nichts über ein Deck.

## Fallen

- XMage schreibt Kartennamen ohne Akzente. 90 Karten des Katalogs (zum Beispiel Andúril) waren
  dadurch für den Piloten unbekannt (#2487).
- Vor einer langen Messung im Claim nennen, welche Seeds laufen, damit sie niemand doppelt startet.

## Hat nicht geholfen

- **Angreifer, die zusammen töten, greifen zusammen an** (Paket A): 15 Paare, 14 gleich, 1 verloren,
  46,7 % [40; 50], `UNDECIDED`, zurückgenommen (#2487, 2026-12-22).
- **Erster Versuch mit Vorausschau:** 16 Entscheidungen Horizont, 12 Suchen und 4 Partien reichten
  weder für eine Wirkung noch für einen Nachweis. Zweiter Anlauf in #2483.

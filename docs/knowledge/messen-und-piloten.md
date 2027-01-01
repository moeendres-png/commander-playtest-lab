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
- Bei wenigen getauschten Karten übernimmt das Studio Partien, in denen keine davon auftauchte. Auf
  40 gemessenen Protokollen (ein Tausch, dieser Tisch) sind 7 ableitbar, alle gleich der gespielten
  Partie; das spart rechnerisch 6 von 80 Partien. Abschalten mit
  `COMMANDER_LAB_STUDIO_DERIVE_GAMES=0`. Bericht: `docs/analysis-reports/derived-games-2523-20261224.md`.

## Fallen

- XMage schreibt Kartennamen ohne Akzente. 90 Karten des Katalogs (zum Beispiel Andúril) waren
  dadurch für den Piloten unbekannt (#2487).
- Vor einer langen Messung im Claim nennen, welche Seeds laufen, damit sie niemand doppelt startet.
- `BRIDGE_ERROR` in einem Duell ist geschwärzt. Den Klartext trägt `diagnostics` der Ausnahme in
  `engine/rules/full_game.py`; einmal lokal in einer Kopie des Baums ausgeben. `DECISION_ADVANCE_TIMEOUT`
  mit `ManaOptions` im Stapel ist die Mana-Berechnung der Engine, kein Pilotfehler
  (`engine-und-bridge.md`, „Lange Manalisten“).
- Eine Messung kann einen alten Fehler auslösen, den die Änderung nicht enthält: `ENGINE_FAILURE` mit
  `XMAGE_ACTION_EXECUTION_FAILED` nach einer begonnenen Kostenzahlung ist meist ein Pilot, der zu wenig
  auswählt. Die Partie mit `--record` nachspielen und die letzten Entscheidungen lesen.
- `BLOCKER_REASK_LIMIT` heißt: Die Engine hat die Blockerklärung 64-mal abgelehnt. Fall Seed 713101018:
  Nacatl War-Pride und ihre Kopien brauchen je genau einen Blocker, die Blocker liefen aber im
  Gleichschritt auf denselben Angreifer (#2487). Behoben im Piloten, Test
  `test_blockers_spread_over_attackers_that_each_need_exactly_one`. Seed 420879142 zeigte denselben
  Fall mit sechs Blockern als `BLOCK_DECLARATION_REJECTED`; dafür gibt es eine letzte Stufe mit einem
  festen Blocker je Angreifer. Grenze: Ab etwa 8 Blockern und 6 Angreifern (Modellrechnung) kommt das
  Limit von 64 Ablehnungen vor dieser Stufe, die Partie bricht dann weiter ab.
- **Gleicher Seed, gleiche Partie: beim Blocken seit Pin v20** (`d73c1016`, mage#87, #2560). Lehnte
  die Engine Blöcke ab, wählte sie vorher aus ungeordneten Mengen. Jetzt haben die Kampfmengen eine
  feste Reihenfolge. Seed 713101018, je vier Läufe: alt zwei Abbrüche und zwei verschiedene Partien,
  neu viermal dieselbe. Andere ungeordnete Mengen der Engine sind nicht vollständig durchsucht:
  `UNKNOWN`. „Semester's End“ (#2604) wurde im Pin v22 (`5fb31223`) auf `LinkedHashSet` umgestellt, die danach gefundenen Mengen dieser Art im Pin v23 (`73aec526`, #2622). Kehrt ein Abbruch einzeln nicht wieder, mehrfach mit `--record` spielen.
- Vor einer Tempomessung in beiden Bäumen dieselbe fertige Kartendatenbank unter
  `.runtime/engine/db/` ablegen und `PYTHONPATH` auf den gemessenen Baum setzen. Sonst misst man den
  Aufbau der Datenbank oder den falschen Piloten.
- `pilot_duel.py` braucht für beide Arme git-Stände (`git worktree add`), denn der Bericht liest
  Commit und Status mit git. Der Pin des JARs muss zur `config/rules_engines.json` des Baums passen,
  aus dem das Skript läuft, sonst `XMage commit mismatch`.
- Ein Teil (`--seeds-per-jvm`) liefert erst, wenn seine letzte Partie fertig ist, und `pool.map`
  schreibt der Reihe nach. Eine sehr langsame Partie hält den ganzen Teil fest und sieht wie ein
  Stillstand aus, und am Ende stehen Kerne leer. Das Skript hat kein Zeitlimit je Teil. Lange Läufe
  deshalb in kleine, unabhängige Läufe mit eigener Ausgabedatei und `timeout` teilen;
  `report` fasst die Dateien zusammen.
- **Ids:** Der Zustand nennt Gegner `op-N`, die Optionen nennen die zufällige Id der Engine. Ein direkter Vergleich
  passt nie und fällt nicht auf; `resolve_player` übersetzt. Nie nach Ids sortieren, sonst wiederholt sich eine
  Partie nicht (#2689).
- **Scheinbare Endlospartie:** Hunderte Kopien (Scute Swarm) machen jede Entscheidung langsam. Erst nachsehen, ob
  der Platz nur nicht angreift (#2689).

## Hat geholfen

- **Kampf-Vorausschau auf einer Spielkopie** (#2680): 120 Paare, 66,0 % [61,5; 70,8], etwa doppelte Zeit je
  Partie. Standard seit E35. Entscheidend waren ganze Kämpfe statt einzelner Züge und eine an 121 Partien
  angepasste Stellungsbewertung. Bericht: `docs/analysis-reports/pilot_combat_look_ahead_2680_20270101.md`.
- **Fähigkeiten nur, wo Kosten und Zeitpunkt passen** (Paket D): 199 von 200 Paaren, 54,5 % [51,5; 57,3].
- **Kartennamen ohne Akzente** (Paket F): 12 Paare, 58,3 % [50,0; 70,8], eine Richtung, kein Nachweis.

## Hat nicht geholfen

- **Fehler aus dem Code-Review** (R6-01 bis R6-06, R6-09, R6-10): 119 von 120 Paaren, 49,8 %
  [46,0; 53,6]. Die Regelfehler sind behoben, eine höhere Spielstärke ist nicht belegt.
  Bericht: `docs/analysis-reports/pilot_duel_review_fixes_2487_20261227.md`.

- **Angreifer, die zusammen töten, greifen zusammen an** (Paket A): 15 Paare, 14 gleich, 1 verloren,
  46,7 % [40; 50], `UNDECIDED`, zurückgenommen (#2487, 2026-12-22).
- **Vorausschau in der Engine** (#2483): 40 Paare, 48,8 % [37,5; 60,0], rund siebenmal so lange je
  Partie. Der Vorlauf mit 24 Paaren hatte 58,3 % gezeigt. Der neue Anlauf mit besserer
  Stellungsbewertung (#2680) steht oben. Code: Commit `2dd21d5f5`.
- **Vorausschau für Entfernen und Kontern** (#2686, 2027-01-01): 299 von 300 Paaren, 52,2 % [49,8; 54,5], p = 0,085,
  knapp am Kriterium vorbei, nicht übernommen. Nur etwa eine Entscheidung je Partie ändert sich. Die Proben sind aber ein
  gutes Mittel, um Pilotenfehler zu finden: Ein Zauber, nach dem die Kopie unverändert ist, kam nicht zustande.
  Fünf Fehler sind behoben, ohne messbaren Stärkegewinn (49 Paare, 49,0 % [45,9; 52,0]). Bericht: `docs/analysis-reports/pilot_spell_look_ahead_2686_20270101.md`.
- **Neue Stellungsbewertung** (#2689, 2027-01-01): 198 von 200 Paaren, 51,9 % [47,9; 55,9], nicht übernommen, obwohl sie den
  Sieger besser vorhersagt (Log-Loss 1,126 statt 1,146). Besser vorhersagen heißt nicht besser kämpfen: Mana, Steuer und
  Friedhof ändert ein Kampf kaum. Artefakte und Verzauberungen nach Kartenwert zu zählen half auch der Vorhersage nicht.
  Zwei Fehler sind behoben. Bericht: `docs/analysis-reports/pilot_board_evaluation_2689_20270101.md`.
- **Deckplan aus der Precon-Anleitung:** 78 Paare, 50,0 % [43,6; 56,4]. Er ändert Partien, ohne den
  Piloten stärker zu machen, und macht Deckvergleiche damit nur unruhiger (#2487).
- **Abwerfen nach Kartenwert** (Paket E): 200 Paare, 49,4 % [46,5; 52,1], nicht übernommen (#2487).
- **Neun belegte Spielfehler** (Paket S, #2559): 119 von 120 Seeds gewertet, 50,8 % [48,3; 53,4],
  p = 0,75. Kein Stärkegewinn gezeigt, kein neuer Abbruch. Übernommen, weil es Fehlerkorrekturen sind
  und das Kriterium vorab feststand
  ([Ergebnis in #2487](https://github.com/moeendres-png/commander-playtest-lab/issues/2487#issuecomment-8044565330),
  2026-12-24).
- **Gefahreneinschätzung** (Paket T): Entwicklungslauf 30 Paare 60,0 % [48,3; 70,0], Bestätigung 199 Paare 49,1 % [45,5; 52,9],
  nicht übernommen (#2487, 2026-12-24). Wieder täuschte der kleine Vorlauf.
- **Gelernte Vorlieben** (319 Lernpartien): Entwicklungslauf 117 von 120 Paaren, 51,7 % [46,6; 56,8], Hürde 52,5 %,
  nicht übernommen (#2487, 2026-12-25). Verfahren, Lücke und Dateien: `docs/analysis-reports/pilot_learning_20261224/`.

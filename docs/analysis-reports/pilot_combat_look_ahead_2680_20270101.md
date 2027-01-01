# Piloten mit Kampf-Vorausschau (#2680, Blueprint-Phase 2)

**Ergebnis:** Der Pilot, der seine Angriffe und Blocks vorher auf einer Kopie der Partie ausprobiert,
gewinnt gegen den bisherigen Piloten am selben Tisch **66,0 % [61,5; 70,8]** der Paarpunkte
(120 von 120 Paaren, 240 Partien, 0 Abbrüche). Das vorab festgelegte Kriterium ist erfüllt. Seit E35 ist er
Standard in PLAY und SIMULATE. Dieselben Partien dauern etwa doppelt so lang.

Einordnung: `SIMULATED_RESULT`. Gemessen ist die Stärke gegen den bisherigen Piloten auf Precon-Tischen mit
vier Plätzen, nicht gegen Menschen und nicht als Aussage über ein Deck.

## Was sich ändert

- **Bridge** (`XmageTacticalProbe`, Kind `BEHAVIOUR`, nur mit
  `-Dcommanderlab.fullGame.tacticalProbe=true`): Der Pilot nennt bei seiner Angriffs- oder Blockansage eine
  ganze Ansage. Die Engine spielt sie auf einer Kopie bis zum Ende des Kampfes; alle Plätze geben dabei die
  Priorität ab, beim Prüfen eines Blocks blocken andere Verteidiger nicht, jede andere Frage geht an den Aufrufer. Zurück kommt nur die Sicht des fragenden Platzes. Die
  Bridge bewertet und wählt nichts.
- **Verdeckte Karten:** Fremde Hände und alle Bibliotheken werden in der Kopie durch leere Karten ersetzt, bevor
  sie läuft. Zugriff auf eine verdeckte Karte beendet die Probe (`HIDDEN_INFO_BOUNDARY`). Die Kopie hat einen
  eigenen Zufall.
- **Pilot** (`full_game_pilot/tactics.py`): Er probiert zuerst seinen bisherigen Plan, dann „niemand“, „alle auf
  einen Spieler“ und einzelne Änderungen, höchstens 14 Proben je Ansage. Er wechselt nur, wenn die
  Stellung danach um mehr als 0,01 Gewinnchance besser bewertet ist. Lehnt die Engine eine Probe ab, entscheiden
  die bisherigen Regeln.
  *Berichtigung (#2689):* „Alle auf einen Spieler“ wurde in diesem Stand nie probiert. Der Zustand nennt Gegner
  anders (`op-N`) als die Angriffsoptionen (Engine-Id), deshalb fand der Pilot keinen Spieler. Die Messung unten
  gilt für den Code ohne diese Probe.
- **Stellungsbewertung:** neun Merkmale, angepasst an 5.553 Stellungen aus 121 Partien der Piloten
  untereinander. Log-Loss in der Kreuzvalidierung 1,167; nur Lebenspunkte 1,221; gleiche Chancen 1,297.
- **Herkunft:** Partien mit Vorausschau tragen die Policy-Version
  `xmage-full-game-policy-1.0.0+combat-look-ahead` und einen anderen Piloten-Fingerabdruck. Sie werden nie mit
  Partien ohne Vorausschau zusammengezählt; eine unterbrochene alte Serie lässt sich nicht damit fortsetzen.

## Stärke

| Lauf | Seeds | Paare | Ergebnis |
|---|---|---|---|
| Entwicklung (zählt nicht als Beleg, erste Gewichte aus 41 Partien) | `hash:look-dev-1:40` | 40/40 | 61,3 % [52,5; 70,0], p = 0,035 |
| **Bestätigung** | `hash:look-confirm-1:120` | 120/120 | **66,0 % [61,5; 70,8], p < 0,0001** |

Paarpunkte der Bestätigung: 41-mal 2, 3-mal 1,5, 72-mal 1, 4-mal 0. Kriterium vor dem ersten Lauf:
[#2680](https://github.com/moeendres-png/commander-playtest-lab/issues/2680#issuecomment-8266468327). Neu
`011eb5a84`, alt `0f7ab7711`, Pin `dd51327e3c`, Bridge-JAR `f3ee43cf905f…`. Ein Neustart des Rechners
unterbrach den Lauf nach 106 Paaren; die 14 fehlenden Seeds wurden danach gespielt, keiner zweimal gewertet.
Partien: `pilot_combat_look_ahead_2680_20270101.games.json`.

Nach der Bestätigung änderten sich am Piloten nur Typangaben, die Wahl des Passens über den Optionstyp statt
über die Position und die Art, wie der Schalter gesetzt wird. In der Bridge kamen `transient` an einem Feld
und die Korrekturen von `main` dazu.
Gegenprobe mit dem endgültigen Code: Die ersten zwei Paare der Bestätigung (4 Partien) sind Entscheidung für
Entscheidung gleich.

Die Bestätigung lief ohne `skipForcedDecisions`, das Studio spielt immer damit. Das Review fand dort einen Fehler:
Ohne Prioritätsfrage zwischen zwei Kämpfen galt ein Blockplan im nächsten Kampf weiter, und der Pilot blockte nicht.
Nach der Korrektur sind dieselben 12 Partien (Seeds 1 bis 12, Vorausschau auf allen Plätzen) in drei Läufen semantisch
gleich: vor der Korrektur ohne den Schalter, nach ihr ohne ihn und nach ihr mit ihm (je 12/12). Das spricht
dafür, dass das Ergebnis auch für den Studio-Modus gilt; ein eigenes Duell in diesem Modus ist `NOT_RUN`.

## Gleichheit und Wiederholbarkeit

| Prüfung | Ergebnis |
|---|---|
| Referenzsatz Seeds 1 bis 36, Schalter aus, vorher (`57c16f083`) gegen nachher | 36/36 semantisch und in den Frames gleich |
| dasselbe mit `--games-per-jvm 1`, Seeds 1 bis 6 | 6/6 gleich; im ersten Lauf brach Seed 1 beim Start mit `BRIDGE_ERROR` ab, Ursache ungeklärt, im zweiten Lauf gleich |
| Vorausschau auf allen vier Plätzen im Studio-Modus, Seeds 1 bis 12, zweimal gespielt | 12/12 semantisch und in den Frames gleich |
| `XmageTacticalProbeTest` | 9/9; ohne das Leeren der verdeckten Zonen schlägt der Test dafür fehl |

## Rechenzeit

Dieselben 12 Seeds im Studio-Modus, vier Arbeiter, vier Plätze: ohne Vorausschau 128 s, mit Vorausschau auf allen
Plätzen 249 und 245 s, also rund 93 % mehr. Ein Teil sind längere Partien (28 % mehr Entscheidungen), der Rest die
Proben. Das liegt weit über dem Ziel des Blueprints (höchstens 25 %); der
Owner hat es angenommen (E35). Die billigere Spielkopie der Engine (`createSimulationForPlayableCalc`) hilft nicht:
Sie setzt `checkPlayableState`, und damit wickelt die Engine Mana und Effekte anders ab.

## Lehre

Der erste Anlauf (#2483) brachte 48,8 % bei siebenfacher Zeit. Der Unterschied: Hier wird ein ganzer Kampf als
Ansage geprüft, und die Stellungsbewertung ist an Partien angepasst statt geschätzt.

## `UNKNOWN`

- Stärke an Tischen mit mehr oder weniger als vier Plätzen, mit Chulane oder Tam und gegen Menschen.
- Stellungen mit verdeckt liegenden Karten, die der Platz nicht ansehen darf: Dort entscheiden die bisherigen Regeln.
- Wie gut die Proben sind, wenn ein Gegner im Kampf Zauber spielt; in der Kopie geben alle ab.
- Rechenzeit auf dem Rechner des Owners (`NOT_RUN`).

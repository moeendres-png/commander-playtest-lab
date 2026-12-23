# Echte Chulane-Serie mit Stoppregel, 2026-12-23

**Stand:** Siegraten, Differenz, Paarzahlen und Streuung aus `games.jsonl` nachgerechnet. Laut Autor von
#2530 wurde die Entscheidungshilfe (#2491) mit diesem Ergebnis in Headless-Chromium bei 1440×900 und 390×844 angesehen;
Bilder liegen nicht bei. Refs #2490, #2491, #2492.
Alles ist `SIMULATED_RESULT`, Gewicht null in der Tierliste. Plan vor dem Lauf: #2492,
Kommentar 7982213197.

**Frage:** Ist Chulane stärker mit Beast Whisperer, Guardian Project und Peregrine Drake statt Detective
of the Month, Serene Sleuth und Killer Service? Die Wahl der Karten ist eine Annahme, kein Vorschlag.

| | Ergebnis |
|---|---|
| Entscheidung | `NOT_DECIDED`, Stoppgrund `FUTILITY` nach 180 von 200 Paaren (Blick 9 von 10) |
| Siegrate heute / Variante | 16,7 % / 13,9 % |
| Differenz | −2,8 Prozentpunkte, 95-%-Intervall −7,4 bis +1,8 |
| Wahrscheinlichkeit „Variante besser“ (Modell) | 13 % |
| Mittlerer Verlust beim Übernehmen / Behalten | 2,4 / 0,1 Prozentpunkte |
| Uneinige Paare | 6 für die Variante, 11 für die heutige Liste, 163 gleich |
| Vollständig gleich gespielte Paare | 69 von 180 |
| Paar-Streuung | sd 0,3069, deff 0,992 (45 Seeds) |
| Fehlgeschlagene Partien | 0 von 360 |
| Laufzeit | 2208 s mit 4 Workern, 364 Partien, davon 4 umsonst vorgespielt |

„Nicht entschieden“ heißt nicht „kein Unterschied“.

- **Stand:** `main` `f68332f80`, Pin `a1440b80`, Bridge-JAR `d3c392feb3ba` (`BRIDGE_AHEAD_OF_QUALIFICATION`),
  Seeds 61000 bis 61044, vier Sitze, 4 Worker im Cloud-Container. `main` steht inzwischen auf Pin
  `3010ad6d`; dort wurde die Serie nicht wiederholt (`NOT_RUN`).
- **Neustart:** Ein erster Lauf brach nach 294 Partien ab, weil der Container endete. Der zweite Lauf
  begann von vorn, mit denselben Seeds. Laut Autor des Laufs hatten alle 294 Partien
  denselben Transkript-Hash; die Daten des ersten Laufs liegen nicht bei.
- **Durchsatz:** rund 590 Partien je Stunde. In den ersten Minuten liefen Tests mit, der Wert ist also
  nicht lastfrei. Owner-PC: `NOT_RUN`.
- Die Partieprotokolle (203 MB) sind nicht im Repository. `run.sh` erzeugt sie neu.

## Dateien

`result.json` Ergebnis der Serie, `games.jsonl` je Partie Sieger und Transkript-Hash, `variant.json`
Variante, `run.sh` Wiederholung, `evaluate.py` Paar-Streuung.

In `result.json` fehlt das Feld `identity_bindings.expected_opponent_deck_hashes`: Der Geheimnis-Scan
hält den Hash neben `token_triumph` für einen Schlüssel. Die erwarteten Deck-Hashes waren:

- `dd038be0d31ef87f402d289858087014d1bb64a643b49d70fa794aea3971d24f` (Lorehold Spirit)
- `ef0d57182cb778d3aa8cfa30681d482559f8515fdd91bf60ebe1065cc839c8c8` (Animated Army)
- `e74f3aa36c21e40d1d7285ab9e2faf8bb9d330fdde840f245e94a5efc70a7f18` (Token Triumph)

Die Streuungen aus #2492 mit gleichem Spielplan (1 Tausch `0,2245`, 3 Tausche `0,3069`, 9 Tausche
`0,4794`) stehen in `MEASURED_PAIR_SPREAD_SAMPLES[4]` (`studio/paired_series.py`).

## Offen

Durchsatz auf dem Owner-PC: `NOT_RUN`. `PAIRED_MEASURED_THROUGHPUT` bleibt bis dahin leer.

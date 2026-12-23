# Echte Chulane-Serie mit Stoppregel, 2026-12-23

**Stand: Geprüft; Browseransicht der Entscheidungshilfe (#2491) in Chromium bei 1440×900 und 390×844 verifiziert.** Die Serie selbst ist fertig. Refs #2490, #2491, #2492.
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
  Seeds 61000 bis 61044, vier Sitze, 4 Worker im Cloud-Container.
- **Neustart:** Ein erster Lauf brach nach 294 Partien ab, weil der Container endete. Der zweite Lauf
  begann von vorn, mit denselben Seeds. Alle 294 Partien hatten denselben Transkript-Hash.
- **Durchsatz:** rund 590 Partien je Stunde. In den ersten Minuten liefen Tests mit, der Wert ist also
  nicht lastfrei. Owner-PC: `NOT_RUN`.
- Die Partieprotokolle (203 MB) sind nicht im Repository. `run.sh` erzeugt sie neu.

## Dateien

`result.json` Ergebnis der Serie, `games.jsonl` je Partie Sieger und Transkript-Hash, `variant.json`
Variante, `run.sh` Wiederholung, `evaluate.py` Paar-Streuung.

## Offen

1. ~~Diese Auswertung prüfen lassen.~~ Erledigt (Zahlen über `evaluate.py` und `decision_aid` bestätigt).
2. ~~Die Streuung als Zeile in `MEASURED_PAIR_SPREAD_SAMPLES[4]` (`studio/paired_series.py`) aufnehmen und
   die Erwartungen in `test_studio_paired_comparison.py` anpassen (kleinste Streuung wird 0,3069).~~
   Erledigt: Alle drei Messwerte mit gleichem Spielplan aus #2492 aufgenommen (1 Tausch: `0,2245`,
   3 Tausche: `0,3069`, 9 Tausche: `0,4794`; neue kleinste Streuung `0,2245`).
3. ~~Entscheidungshilfe einmal im Browser ansehen (#2491, `NOT_RUN`).~~ Erledigt in Headless-Chromium
   bei 1440×900 und 390×844.
4. Durchsatz auf dem Owner-PC messen. `PAIRED_MEASURED_THROUGHPUT` bleibt bis dahin leer.

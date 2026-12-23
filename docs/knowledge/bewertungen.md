# Kartenbewertungen (Chulane und TAM)

## Stand

- Alle Bewertungen sind ein vorläufiger Arbeitsstand auf einer eigenen Spur im Studio. #2108 und #2462
  sind so geschlossen (Owner, 2026-12-20 und 2026-12-21).
- Die Urteile liegen in drei Quellen im Repo, die nur zusammen vollständig sind (2026-12-23):
  18.680 Karten für Chulane und 32.571 für TAM.
  1. `data/research/tam-chulane-judgments-20261213/research-judgments.zip`: ältere Arbeitsurteile,
     5.660 Chulane und 1.649 TAM.
  2. `data/research/cpl_2108_ratings_20261220/`: 37.428 Urteile der vorläufigen Spur.
  3. `data/research/cpl_2108_ratings_20261223/`: weitere 6.514 Urteile, die volle Skalierung und 48
     Korrekturen. Die README dort nennt die Befehle, um die vorläufige Spur aufzubauen.
- Die vorläufige Spur (Quellen 2 und 3) hat 13.020 Urteile für Chulane und 30.922 für TAM. 7.283 der
  10.050 Skalierungszeilen gehören zu den älteren Arbeitsurteilen aus Quelle 1.
- Der ältere Ordner allein ist unvollständig und darf den Studio-Datenordner nicht überschreiben.
- Länder haben vorläufig einen Stern-Tier mit Hinweis (Owner, 2026-12-21).

## Importieren

- Werkzeug: `scripts/analysis/provisional_ratings_import_2108.py` (`--input`, `--scaling-input`,
  `--corrections-input`, `--include-lands`).
- Der Importer **ersetzt** die Zeilendatei je Deck. Die Eingabe muss die Vereinigung aus Bestand und
  Neuem sein, sonst gehen Urteile verloren.
- Korrekturen wirken nur auf Zeilen der vorläufigen Spur, nicht auf ältere Urteile.

## Unabhängige Qualifikation: `NOT_RUN`

Der letzte Anlauf (#2467) ist gesperrt und nicht mehr zu retten. Ein neuer braucht:

1. zwei benannte Bewerterfamilien, die keinen der Fälle kennen, und einen Verwahrer mit eigenem Konto,
2. getrennte Umgebungen ohne Zugriff auf Arbeitsurteile (dieses Repo ist öffentlich),
3. einen versiegelten Versandnachweis, **bevor** ein Paket hinausgeht,
4. Fälle, die aus der normalen Bewertung herausgehalten werden. Zurzeit gibt es keine, der ganze Pool
   ist bewertet.

## Gelernt

- Bewerter sind verschieden streng. Eine zweite Meinung zu 48 Karten lag im Mittel 8,6 Punkte tiefer,
  ordnete die Karten aber ähnlich (Spearman 0,83). Welches Niveau stimmt, ist `UNKNOWN`.
  `docs/analysis-reports/rating_second_opinion_sample_48_20261222.md`
- Von 633 Korrekturvorschlägen wurden 120 blind gegengelesen: Vorschlag im Mittel 65,7, blind 38,8,
  alter Wert 48,1. Die Vorschläge wurden deshalb nicht übernommen (#2462, 2026-12-21).
- Die 48 übernommenen Korrekturen wirken nur auf Zeilen der vorläufigen Spur (#2462, 2026-12-21).

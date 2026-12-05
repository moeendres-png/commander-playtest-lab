# Rating v4: Bericht Pilot Stufe P-A (2026-12-05)

Refs #2108. Plan: `rating_v4_plan_20261204.md` (§5 Gates und Entscheidungsregel), Nachträge 0 und 1. Ausgaben,
Einstufung, Auswertung: `data/research/chulane_rubric_v4_20261204/pilot/pilot_a_run/`. Die Auswertung ist durch
`tests/unit/test_rating_v4_pilot_a_result.py` byte-genau reproduzierbar.

## Ergebnis

**Stufe P-A: nicht bestanden.** Vier der zehn Muss-Gates sind verfehlt (S1, S2a, S2b, S3), sechs sind erfüllt
(S5, S6, S8, S9, K1, FM). Das Auswerteskript meldet formal **„kein Schluss (Sperre: A8)“**, weil das Laufprotokoll
Abweichungen vom Verfahren nennt (unten). Das ändert den Befund nicht: Auch ohne A8 wären dieselben vier Gates
verfehlt. Stufe P-B (R1) läuft nach der Regel von §5 nur nach bestandener Stufe P-A und läuft deshalb nicht.
Rater X lief in diesem Durchgang nicht (X1: unbekannt; im Pilot ohnehin nur berichtet).

Es wurde nichts übernommen: Es gibt keinen veröffentlichbaren H_v4; v2.1 bleibt unverändert.

## Gates (89 Nicht-Anker-Karten mit drei gültigen Ratern; eine Karte fehlt bei Rater C)

| Gate | Wert | Intervall / Teilwerte | Schwelle | Status |
|---|---|---|---|---|
| S1 ICC(2,1) A, B, C auf H | 0,853 | [0,798; 0,892] | Punkt ≥ 0,87, untere Grenze ≥ 0,80 | **verfehlt** (Punkt und untere Grenze 0,798) |
| S2a Anteil \|Δ\| ≥ 15 | 5,2 % (Mittel der drei Paare) | A-B 0 von 89, A-C 7 von 89, B-C 7 von 89 | ≤ 5,0 % | **verfehlt** |
| S2b Spearman der Raterpaare | Mittel 0,848, Minimum 0,794 | A-B 0,938, A-C 0,794, B-C 0,813 | Mittel ≥ 0,87, Minimum ≥ 0,83 | **verfehlt** |
| S3 Kartenart-Versatz | Paar A-B: −3,7 Punkte (−0,27 SD), z = 3,08 | A-C −5,1 (z 2,41), B-C −1,4 (z 0,78) | \|SD\| > 0,15 und z > 2,5 | **verfehlt** (nur Paar A-B) |
| S5 Anker-MAE, erste Platzierung | 4,57 (23 Terme) | A 4,35, B 4,57, C 9,35 | ≤ 6 | erfüllt |
| S6 Positionsdrift | größte Steigung 0,65 je 10 Positionen (B) | t höchstens 1,17 | > 1,5 und t > 2,44 | erfüllt |
| S8 Blindheit (Indiz, nicht Beweis) | 0 zählende Treffer, 0 Zugriffsproben-Verstöße der Rater, 0 Werkzeug-ungültig | 18 Instanzen | 0 | erfüllt |
| S9 höchste Korrelation zweier Kriterien | 0,793 (F und K) | | < 0,90 | erfüllt |
| K1 Kontrollkarten | Anteil 0 % (20 Karten), Verschiebung −0,5 | | ≤ 15 %, \|Verschiebung\| ≤ 4,0 | erfüllt |
| FM Fehlermodi | 0 Verstöße in 18 Einheiten | | ≤ 1 | erfüllt |

Nur berichtet: S2 nach v3-Definition 0,42 (Soll ≤ 0,39); H_frei ICC 0,799; Panel-Median H höchstens 65 (keine Karte ≥ 75).

## Formale Sperre A8 und wie ich sie lese

Das Laufprotokoll nennt sieben Einträge (`a8_abweichungen` in `run_log_pilot_a_public.json`; Wortlaut der Punkte 1 bis 9 auf #2108, Kommentar 7436126807). Die Punkte 1 bis 3 unten sind Abweichungen vom Verfahren, Punkt 4 eine Einschränkung der Prüfung, Punkt 5 feststehende Grenzen (zusammen die sieben Einträge):

1. Zwei Zugriffsproben schlugen an, beide durch **meine eigenen** Lesungen (Start-Prompts nach dem Scharfstellen; ein `grep` nach Ende der Wiederholungsinstanzen); die Zeitpunkte liegen vor dem Start beziehungsweise nach dem Ende der Instanzen. Die Meta-Dateien führen deshalb `guard_verstoss: false`.
2. C:1 bis C:3 wurden im ersten Versuch von einer Ratenbegrenzung des Harness abgebrochen, ungesehen archiviert und frisch wiederholt (`frisch_wiederholt: true`). Die Wiederholung von C:1 lieferte nur 144 statt 152 Zeilen (eine Karte fehlt, 18 von 19 Karten gültig); sie blieb unverändert, die Karte fehlt in den Paaren mit C.
3. Die Wiederholung C:3 meldet einen einmaligen Shell-Lesezugriff auf die erlaubte Anweisungsdatei (7 Werkzeugaufrufe, Grenze 12); die Charge blieb gültig.
4. Selbstauskünfte einzelner Instanzen über ihre Werkzeugaufrufe weichen von der Harness-Zahl ab (A:2: 5 gegen 6, C:4: 7 gegen 6); gezählt wird die Harness-Zahl. Mehrere Instanzen haben ihre Ausgabe nur stichprobenartig zurückgelesen; die Gültigkeit prüft allein das Auswerteskript.
5. Grenzen, die schon vor dem Lauf feststanden: Modell-ID je Instanz wird vom Harness nicht gemeldet, Web- und Fremddateizugriff nicht prüfbar, das Projekt-Regelwerk kann als Kontext injiziert sein, Rater X nicht gelaufen. (Dass es keine Transkripte der Unter-Agenten gibt, steht nicht im Laufprotokoll, sondern in Plan §3.)

Der Plan lässt jede gemeldete Abweichung als Sperre wirken (A8); ich habe die Liste nach dem Ergebnis nicht verkleinert (alle sieben Einträge stehen unverändert in der Auswertung).
Weil die Sperre den Befund nicht ändert, behandle ich P-A als **nicht bestanden** und zähle die nächste Runde als
**Anpassungsrunde 1 von höchstens 2** (§5 Nr. 3). Das ist die strengere Lesart: Sie verbraucht eine Runde, auch wenn die
Sperre allein einen Wiederholungslauf mit unverändertem Guide gerechtfertigt hätte.

## Wo der Fehlschlag sitzt (explorativ, nach dem Öffnen der Ausgaben)

Diese Zahlen sind keine Gates und ändern keine Schwelle; sie dienen nur der Auswahl der Guide-Präzisierungen in Nachtrag 2.

- **Die Fehlschläge von S2a und S2b stehen in den Paaren mit C; S3 scheitert nur im Paar A-B; T ist in allen Paaren schwach.** Das ist ein Muster der Pilotdaten, keine Ursachenfeststellung. A und B stimmen auf H sehr gut überein (Spearman 0,938, mittlere \|Δ\| 3,9, kein Sprung ≥ 15). Sprünge ≥ 15 gibt es nur in den Paaren mit C (je 7 von 89), keinen in A-B. C weicht auch auf den verdeckten Ankern am stärksten ab (MAE 9,3 gegen 4,3 und 4,6).
- **C häuft Werte auf 25, 50 und 75** (Kriterien E bis N, alle Platzierungen: 46 % der Werte gegen 20 % bei A und 20 % bei B), obwohl Regel 7 und FM10 das ausdrücklich verbieten.
- **Je Kriterium** (Spearman A-B / A-C / B-C): E 0,87 / 0,64 / 0,70; F 0,94 / 0,80 / 0,79; T 0,75 / 0,65 / 0,63; R 0,92 / 0,79 / 0,84; K 0,92 / 0,84 / 0,87; N 0,93 / 0,71 / 0,73. Am schwächsten sind **T** (auch zwischen A und B) und **E** und **N** bei C.
- **Beobachtete Muster in den größten Abweichungen von C** (Beispiele, keine Verallgemeinerung über 89 Karten): ein Zusatzkosten-Satz („behold or pay {2}“, Kinsbaile Aspirant) wird als Ein-Mana-Karte gelesen; Länder, die getappt ins Spiel kommen, erhalten bei C N 25 (Sejiri Steppe, Azorius Guildgate), während der Anker „Tranquil Cove: enters tapped“ N 50 setzt und A und B 50 bis 55 geben; das ungetappte Filterland Skycloud Expanse erhält bei C N 20 gegen 55 (A) und 35 (B); ein vom Spieler gezielter Massen-Rückkehreffekt (Aether Gale) wird als symmetrisch mit N 75 gewertet (A 30, B 35); der Schwellwert zwischen „dual, bedingt untapped“ und „dual, getappt“ (Canopy Vista) liegt bei C auf E 40 gegen 75.
- **Offen, ob ein Guide das beheben kann:** Ein Teil der Abweichungen von C sind Lesefehler am Kartentext (Kinsbaile Aspirant); ob Präzisierungen im Guide sie senken, zeigt erst die nächste Runde. Die Schwellen und die Rater-Stufen sind nach dem Plan unveränderlich.
- Verglichen mit den alten Läufen unter derselben H-Definition (Plan §5) ist S2a besser (5,2 % gegen 7,6 % auf 922 Karten), S1 und S2b sind etwa auf dem Niveau der alten Läufe (0,853 gegen 0,868; 0,848 gegen 0,866), jeweils auf 89 Karten gegen 922, also mit großer Stichprobenunsicherheit (S1: Intervall 0,80 bis 0,89).

## Nächste Schritte

1. **Nachtrag 2** (nur Guide: Präzisierungen und Fehlermodus-Regeln für die oben genannten Muster, Abweichungsliste §12 mit allen sieben Einträgen des Laufprotokolls), im Repo committet und gemergt **vor** dem erneuten Bewerten.
2. **Frische Ziehung** derselben Schichten ohne die 90 Nicht-Anker-Karten von P-A, Seed aus der Merge-Commit-SHA des Nachtrags-PR; neue Rater-Ordner, frische Instanzen, Laufprotokoll mit Hashes **vor** dem ersten Start.
3. Besteht diese Runde, folgt P-B (R1), danach Rater X (Sitzung eines Modells einer anderen Familie auf dem Rechner des Owners) und der Vollauf. Besteht sie nicht, bleibt höchstens eine weitere Runde; danach gilt der Bericht „nicht erfüllt“, es gibt keinen Vollauf und v2.1 bleibt unverändert; die Entscheidung über das weitere Vorgehen liegt beim Owner (Plan §5).

## Offene Unsicherheit

- Keine Transkripte der Unter-Agenten: S8 ist ein Indiz (Verweis-Scan, Zugriffsprobe, Werkzeugzahl), kein Beweis der Blindheit.
- Das Projekt-Regelwerk kann dem Agententyp als Kontext mitgegeben worden sein (nicht abschaltbar); es enthält keine Kartenwerte.
- Ein Pilot mit 89 Karten hat bei S1 ein Intervall von ±0,05; ein Fehlschlag bei 0,853 ist von 0,87 nicht trennscharf zu unterscheiden. Die Regel des Plans (Schwellen nie senken) bleibt trotzdem unverändert.
- Rater einer anderen Modellfamilie (X) fehlt weiterhin; ohne ihn kann es keinen Vollauf und keine Übernahme geben.

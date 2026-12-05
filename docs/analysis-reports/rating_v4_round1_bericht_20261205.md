# Bewertung v4: Ergebnis Anpassungsrunde 1, Panel P-A (2026-12-05)

- **Stand:** Refs #2108. Ergebnis des Panels P-A der Anpassungsrunde 1 ([Nachtrag 2](rating_v4_plan_nachtrag2_20261205.md), Freeze [#2118](rating_v4_round1_freeze_20261205.md)), ausgewertet mit dem unveränderten Auswerteskript über den Runden-Wrapper (`rating_v4_round_eval.py --round r1`, Skript-SHA-256 `5e102c53…`). Rohdaten, Auswertung und Prüfsummen liegen unter `data/research/chulane_rubric_v4_20261204/pilot/r1/pilot_a_run/`; `tests/unit/test_rating_v4_round1_result.py` rechnet die Auswertung aus den eingefrorenen Ausgaben byte-gleich nach.
- **Entscheidung (Skript, Plan §5):** Stufe P-A **nicht bestanden**. **Eines von zehn Gates verfehlt: S3** (Kartenart-Versatz im Raterpaar A–B). Gesperrt ist nichts (`Sperren: keine`, auch A8 nicht), unbekannt ist nichts. Stufe P-B und der Vollauf laufen nicht. Das ist **Anpassungsrunde 1 von höchstens 2**; eine zweite, letzte Runde ist möglich (Nachtrag 3, wieder nur Leitfaden, frische Ziehung ohne alle bisherigen Pilotkarten). Schwellen wurden nicht verändert.

## 1. Ergebnis der Gates (Nicht-Anker-Karten mit drei gültigen Ratern: 89 von 90)

| Gate | Erste Runde (P-A, #2116) | Anpassungsrunde 1 | Schwelle | Status Runde 1 |
|---|---|---|---|---|
| S1 ICC(2,1) des Panels | 0,853 [0,798; 0,892] | **0,912** [0,875; 0,939] | Punkt ≥ 0,87 und untere Grenze ≥ 0,80 | erfüllt |
| S2a Anteil Sprünge ≥ 15 | 5,2 % | **4,9 %** (A–B 0, A–C 5,6 %, B–C 9,0 %) | ≤ 5,0 % | erfüllt (knapp) |
| S2b Spearman der Raterpaare | Mittel 0,848, Minimum 0,794 | **Mittel 0,911, Minimum 0,883** (A–B 0,963, A–C 0,887, B–C 0,883) | Mittel ≥ 0,87, Minimum ≥ 0,83 | erfüllt |
| S3 Kartenart-Versatz | verfehlt (A–B) | **verfehlt (A–B)** | > 0,15 SD und z > 2,5 | **verfehlt** |
| S5 Anker-MAE (roh) | 4,57 | 4,57 (A 3,26, B 5,22, C 8,04) | ≤ 6,0 | erfüllt |
| S6 Positionsdrift | erfüllt | erfüllt | – | erfüllt |
| S8 Blindheit (Indiz) | 0 Treffer, 0 Zugriffe, 0 Werkzeug-ungültig | 0 / 0 / 0 | 0 | erfüllt |
| S9 höchste Korrelation | 0,793 (FK) | 0,797 (EF) | < 0,9 | erfüllt |
| K1 Kontrollkarten | Anteil 0, Verschiebung −0,53 | Anteil 0, Verschiebung **−2,83** | Anteil ≤ 0,15, \|Verschiebung\| ≤ 4,0 | erfüllt |
| FM Fehlermodi | 0 Verstöße in 18 Einheiten | 1 Verstoß in 14 Einheiten (Psychosis Crawler, FM3, Grenze K) | ≤ 1 (10 % der Einheiten) und kein Zwilling > 15 | erfüllt; **FM2 nicht geprüft** |
| R1, X1 | – | nicht berechnet (P-B nicht gestartet, X nicht gelaufen) | – | UNBEKANNT |

Rater X lief nicht (Plan: erst nach einem bestandenen Pilot nötig). Die Anker-MAE ist in beiden Runden zufällig gleich (4,5652 bei je 23 Ankerzeilen); je Rater unterscheiden sie sich.

## 2. Verfahren und Abweichungen

- Seed der Ziehung `123053355` (= `0x0755a52b`, Merge-Commit von #2117); Pins, Manifeste und Hashes vor dem ersten Start im Freeze (#2118) und im Kommentar auf #2108 (7436931369). Panel: 18 frische Instanzen (A große, B mittlere, C kleine Stufe, je Charge eine), Wellen A, B, C; unmittelbar nach jeder Welle `guard-check`: **0 Verstöße**, die Probe sah Lesezugriffe. Verweis-Scan: **0 Treffer** (SHA-256 der Treffer- und der Einstufungsdatei vor der Auswertung auf #2108 gepostet, Kommentare 7440162097 und 7440163759).
- **Abweichungsliste (`a8_abweichungen`): leer.** Der erste Anlauf von Welle B wurde vom Harness beim Start wegen Ratenbegrenzung (HTTP 429) beendet, ohne dass eine Datei entstand; Welle B lief danach nach dem Protokoll vor dem Start („Neustart nur bei Abbruch durch die Infrastruktur“) frisch neu, die sechs Instanzen tragen `frisch_wiederholt = true`. Das ist keine Abweichung, sondern der vorab festgelegte Fall.
- Grenzen (unverändert zum ersten Pilot, keine Abweichungen): keine Transkripte der Unter-Agenten, das Harness meldet keine Modell-ID, das Projekt-Regelwerk kann als Kontext injiziert sein; ein Ordner auf einem anderen Gerät (`/mnt/project-files`, Sicherungen der ersten Runde) war nur mit einer Probe geschützt, die dort keinen Lesezugriff zeigen kann (UNBEKANNT). Die Ausgabe von A:4 hat 144 statt 152 Zeilen (Instanz meldete 152); das Skript wertet 18 von 19 Karten dieser Charge als gültig (A1 nicht verletzt, A5: 2 von 19), die Charge blieb unverändert, weil kein Abbruch durch die Infrastruktur vorlag.
- **FM2 wurde nicht geprüft** (Nachtrag 2 §3: die drei Karten der Klasse gingen in die erste Ziehung). Ein Bestehen hätte nicht als Beleg für FM2 gegolten; das FM-Gate zählt nur die 14 vorhandenen Einheiten (8 FM1, 4 FM3, 2 Zwillingspaare).

## 3. Lesart (keine Gate-Änderung; erkundend, nicht vorab festgelegt)

**Was sich geändert hat.** Alle Gates, die in der ersten Runde an der kleinen Stufe hingen, sind erfüllt: S1 und S2b liegen klar über der Schwelle, auch die Paare mit C (A–C 0,887, B–C 0,883). Der Befund der ersten Runde, dass die Fehlschläge in den Paaren mit C liegen, hat sich damit **nicht** als Eigenschaft der Stufe C bestätigt; eine Leitfaden-Klärung für die in der ersten Runde auffälligen Muster (Nachtrag 2) war ausreichend. Der Leitfaden-Eingriff ist allerdings **kein** kontrollierter Versuch (andere Karten, andere Instanzen); er erklärt die Verbesserung nicht, er ist nur die einzige beabsichtigte Änderung.

**S3 bleibt, und zwar im selben Paar mit derselben Größe.** A–B, Kontrast (Kreaturen minus Nicht-Kreaturen, in H_v4-Punkten): erste Runde −3,67 (−0,265 SD, z 3,08), Runde 1 **−3,65 (−0,229 SD, z 2,86)**, auf zwei vollständig verschiedenen Kartensätzen. Die beiden anderen Paare schwanken dagegen stark (A–C −0,368 → +0,052 SD; B–C −0,103 → +0,281 SD, z 2,45, also knapp unter der Fehlerlinie). Das spricht für einen **stabilen Unterschied der beiden Stufen A und B**, nicht für Stichprobenrauschen. Zerlegung nach Kriterium (mittlere Differenz A − B in Punkten, erste Runde / Runde 1):

| Kriterium | Kreaturen | Nicht-Kreatur-Spells |
|---|---|---|
| E | −4,1 / −2,6 | +4,5 / +3,0 |
| R | −0,4 / −0,5 | +4,0 / +7,7 |
| T | −2,0 / +1,5 | −1,0 / +5,0 |
| N | −4,3 / −2,3 | −4,5 / −2,8 |
| H_v4 | −0,8 / −0,5 | +2,9 / +3,5 |

Stufe B vergibt bei Nicht-Kreatur-Spells durchgehend etwas weniger E und R als Stufe A (und bei Kreaturen etwas mehr E); die Unterschiede sind klein und breit gestreut: in Runde 1 haben nur 7 Nicht-Kreatur-Karten einen R-Abstand ≥ 15 (alle 7 mit A höher), 18 einen Abstand ≥ 10 (17 davon mit A höher). Gegen die Anker lässt sich nicht entscheiden, welche Stufe „richtig“ liegt (3 bis 4 Nicht-Kreatur-Anker je Kriterium; beide liegen bei E und R unter den Ankerwerten). Ein Leitfadentext, der an einzelnen Karten ansetzt, trifft diese breite Verschiebung vermutlich nur teilweise.

**Sensitivitäten (nur berichtet, vorab nicht festgelegt, kein Gate).**
- *S5 ohne die Zeile `Sol Ring` T* (Nachtrag 2 §8, Hinweis zur Verdeckung): 22 Zeilen, MAE **4,77** (mit der Zeile 4,57), Schwelle 6,0 weiter erfüllt.
- *Skalenstauchung von H_v4.* Die Standardabweichung der H_v4-Werte je Rater liegt bei 14,5 bis 16,9 (die des freien H bei 15,1 bis 20,6), der höchste Wert unter allen 100 Karten (mit Ankerkarten) bei 69,5 (erste Runde 71,0). Rechnet man die Sprungschwelle 15 im Verhältnis der beiden Standardabweichungen um (Schwelle 12,5 bis 13,4), steigt der Anteil großer Sprünge in Runde 1 auf A–B 3,4 %, A–C 6,7 %, B–C 10,1 % (Mittel 6,7 %; erste Runde 2,2 %, 15,7 %, 15,7 %, Mittel 11,2 %). Die Tendenz (Runde 1 besser als erste Runde) bleibt, die absolute Schwelle von 5 % wäre dann nicht erfüllt. Das Gate bleibt wie festgelegt (absolute Punkte); die Zahl ist für die Entscheidung vor einem Vollauf relevant (siehe §4).
- *K1* verschob sich von −0,53 auf −2,83 (Grenze 4,0): Nachtrag 2 §6 hatte das als Zusatzrisiko benannt; es ist eingetreten, aber noch innerhalb der Grenze.
- *S2a* liegt mit 4,9 % knapp unter der Grenze; das Gate hat bei 89 Karten wenig Reserve.

## 4. Das Zweitgutachten eines Modells einer anderen Familie (#2119) und die Würdigung

Auf #2108 (Kommentar 7438855308) und im Repo (`chulane_rubric_zweitgutachten_*_20261205.md`) liegt seit 13:34 UTC ein unabhängiges Zweitgutachten, das parallel entstand (Schritt 1 blind versiegelt vor der Bestandslektüre, Schritte 2 bis 4 mit eigener Nachrechnung, Gegenentwurf und Gate-Bereitschaft). Es hat keine Rater-Ausgabe der Runde 1 gesehen und keine Instanz der Runde beeinflusst: die Instanzen liefen in der Umgebung dieser Sitzung, deren Arbeitsverzeichnis erst nach dem Panel-Lauf um die Gutachten-Dateien erweitert wurde (Stand `main` bis dahin vor #2119). Meine Würdigung als Lead (Entscheidungen, Begründungen und was an den Owner geht):

| Punkt des Zweitgutachtens | Eigene Prüfung | Entscheidung |
|---|---|---|
| Fünf Bestands-Behauptungen, Verdikte | Zahlen der fünf Behauptungen bestätigt; Deutungen zu 1 (Drift-Test misst Wiederholung, nicht Verfahrensbruch), 2 (Treiber sind Kreaturen) und 3 („17 %-Überkorrektur“ falscher Vergleichswert, aber ein Einzelkartenschaden) sind plausibel und stützen sich auf eingecheckte Rohdaten | In den Abschlussbericht übernehmen (Gegenprüfung durch mich dort); keine Änderung am laufenden Verfahren |
| Dissens 5: Rohausgaben von R2 Welle 2 liegen im Repo | **Richtig.** `second_run_full_20261122/rater/rr2_output_1..8.jsonl` sind eingecheckt; die Aussage in `rating_v4_phase1_bestand_20261204.md` §1 („nicht eingecheckt, rekonstruiert“) war falsch | Erratum unten; die rekonstruierten Werte sind damit Gegenprobe, nicht Notbehelf |
| Dissens 1: `H_v4` staucht die Skala (Command Tower 62, Sol Ring 70, höchster Wert < 80) | **Zahlen bestätigt** (Command Tower 62,0 in der ersten Runde, 63,5 in Runde 1; Sol Ring 71,0 / 69,5; höchster Wert 71,0 / 69,5; Streuung wie in §3). Die Obergrenze für Länder folgt aus den Ankerzeilen des Leitfadens (F 50, T 0, K 0), nicht aus einem Ratefehler | Die Formel ist vorab festgelegt (Plan E2, nur `H_v4` ist veröffentlichungsfähig) und wird in einer Anpassungsrunde nicht geändert. **Konstruktfrage für den Owner vor einem Vollauf** (siehe §5, Punkt 1) |
| Dissens 2: Rater C gehört nicht ins Panel | **Von Runde 1 nicht gestützt:** mit C bestehen S1, S2b, S5, K1; der Fehlschlag liegt im Paar A–B. Eine Streichung von C ist eine Panel-Änderung (Owner-Entscheid „drei Stufen“, 2026-11-23), keine Leitfaden-Änderung | Panel bleibt; Option „Panel A, B und X statt A, B, C“ geht als Entscheidungsoption an den Owner, falls auch Runde 2 an einer Stufe scheitert |
| Dissens 3: Anker `Command Tower`, `Counterspell` (Entscheidung E1) | Der blinde Erstentwurf des Zweitgutachtens setzt `Command Tower` bei etwa 95 an; das ist ein unabhängiger zweiter Hinweis, kein Beweis. E1 wurde mit Begründung entschieden; die Anker aus v4-Ausgaben neu zu setzen, würde S5 bestehbar machen (Plan E1) | E1 bleibt für die laufenden Runden; **Owner-Frage 7 bleibt offen** (§5, Punkt 1) |
| Dissens 4: Achse T instabil | In der ersten Runde war T die schwächste Achse (A–B 0,75); der Wert für Runde 1 steht im Abschlussbericht | Kein Eingriff in die Kriterien; im Abschlussbericht je Kriterium ausweisen |
| Anker-Leck durch Regel P4 (`Sol Ring` T = 25), FM2-Lücke | In Nachtrag 2 §8 und §3 selbst benannt; S5 ohne die Zeile: 4,77 (§3) | Erledigt; in jedem Bericht der Runde ausgewiesen |
| Gegenentwurf (K1 bis K5, Land-Profil, Veto-Regeln, A+B+X-Panel, zusätzliche Gates) | Eine Modellierung, noch nie erprobt; kein Beleg, dass sie die Verfahrensgrenzen (Blindheit, Teilnehmerzahl) einhält | Nicht übernommen; als **Gegenprobe** auf Wunsch des Owners möglich (blinde, frische Instanzen) |
| Rolle als Gate-Prüfer und Rater X | Rollentrennung (die Gutachter-Sitzung hat Pilot-A-Ausgaben gelesen und darf nie blinder Rater X sein) ist richtig und deckt sich mit meinem Plan: X läuft in frischen, isolierten Instanzen | Angenommen; der X-Lauf wird erst nach einem bestandenen Pilot vorbereitet |

## 5. Offene Konstruktfragen für den Owner (vor einem Vollauf, nicht für die Runde)

1. **Soll `H_v4` mit seinen Ankerzeilen so veröffentlicht werden, wie es ist?** Die Formel wird von keinem Gate geprüft, ob sie *richtig* ordnet, nur ob sie *reproduzierbar* ist. Die Prüfung zeigt: Fixing-Länder und universelle Staples liegen durch die Ankerzeilen (E1, Owner-Frage 7) deutlich unter dem freien H (`Command Tower` 62 gegen etwa 95). Empfehlung des Leads: vor dem Vollauf als *getrennte* Frage entscheiden, nach dem Pilot; ein Vollauf mit gestauchter Skala ist nach Plan zulässig, aber nur mit dem Hinweis auf diese Bandbreite im Datensatz (Feld für den freien H bleibt daneben).
2. **Falls auch die zweite Runde S3 im Paar A–B verfehlt:** Optionen (a) Panel A, B und eine Stufe mit anderem Verhalten (C) beibehalten und „nicht erfüllt“ berichten, (b) Panel um einen Rater der anderen Familie ergänzen oder tauschen, (c) die Kartenart-Versatz-Korrektur des Plans (Versatz je Rater, Kriterium und Kartenart) im Vollauf anwenden und S3 danach prüfen. Keine dieser Optionen lässt sich ohne Entscheidung des Owners wählen (Schwellen werden nie gesenkt).

## 6. Erratum zu `rating_v4_phase1_bestand_20261204.md` §1

Dort steht, die Rohausgaben von R2 Welle 2 seien nicht eingecheckt und würden als `2 · gepoolt − F1` rekonstruiert. Sie sind eingecheckt (`data/research/chulane_rubric_v2_20261118/second_run_full_20261122/rater/rr2_output_1..8.jsonl`, geprüft am 2026-12-05); der Bestandsbericht selbst bleibt unverändert, dieses Erratum gilt für §1 (Zeile 43) und die Anmerkung in Zeile 153. Die dortigen Zahlen beruhen auf der Rekonstruktion, die an den 300 Rohzeilen der Welle 1 auf 0,0 genau stimmte; eine Nachrechnung aus den Rohdateien der Welle 2 durch das Zweitgutachten bestätigt die fünf Zahlen der Behauptungen.

## 7. Wie es weitergeht

1. Dieser PR hält das Ergebnis fest (Rohdaten, Auswertung, Test). Er ändert keine Schwelle, kein Skript, keinen Leitfaden.
2. **Anpassungsrunde 2 (letzte):** Nachtrag 3 mit ausschließlich Leitfaden-Änderungen, die aus den Mustern beider Runden folgen (Ziel: Kartenart-Versatz zwischen A und B bei E, R, T), danach Freeze mit frischer Ziehung ohne alle 180 bisherigen Nicht-Anker-Karten, Seed aus dem Merge-Commit des Nachtrags 3. Ausblick der Ziehung (aus den Klassenlisten, nicht aus Ergebnissen): FM2 und Zwillinge sind erschöpft, FM3 hat 2 Karten, FM1 8, schwer 22, Kontrolle 20, Länder 10; FM-Einheiten 10, erlaubt 1 Verstoß. **Erwartung offen:** die Größe und Stabilität des A–B-Unterschieds spricht dafür, dass auch ein gezielter Leitfaden den Kontrast nur teilweise senkt; ich nenne keine Erfolgswahrscheinlichkeit.
3. Besteht Runde 2 nicht, gilt Plan §5: Bericht „nicht erfüllt“, kein Vollauf, v2.1 bleibt, Entscheidung mit dem Owner (§5 Punkt 2 oben).

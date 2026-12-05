# Rating v4: Plan-Nachtrag 3, Anpassungsrunde 2 (letzte Runde, 2026-12-05)

Refs #2108. Plan: `rating_v4_plan_20261204.md` §5 Nr. 3 („höchstens zwei Anpassungsrunden“), Nachträge 0 bis 2.
Anlass: Anpassungsrunde 1 hat S3 (Kartenart-Versatz im Raterpaar A–B) verfehlt und ist wegen der Abweichungsliste
formal „kein Schluss (Sperre: A8)“, Bericht `rating_v4_round1_bericht_20261205.md` (PR #2120). Die Runde ist als
**Anpassungsrunde 1 von höchstens 2 verbraucht** gezählt (Begründung im Bericht §2). Dieser Nachtrag steht im Repo **vor**
dem erneuten Bewerten. Er ändert nur den Leitfaden und fügt ein Werkzeugdetail hinzu (die Runde `r2` im Guide-Renderer).
Schwellen, Gewichte, Rater-Stufen, Chargenform, Ankersatz, Deck-Kontext und das Auswerteskript ändern sich **nicht**.

## 1. Was dieser Nachtrag ändert (Guide, `guide_v4_body_r2.md` → `GUIDE_v4_r2.md`)

Der Guide von Runde r2 ist der Guide von Runde r1 plus **eine** neue Regel (Q mit Q1 bis Q3) und ein Zeiger darauf im
R-Absatz („A requirement on a target or a condition is rated by rule Q.“). Die Ankertabellen, der Deck-Kontext und die
Strike-Liste (leer) sind byte-gleich; `GUIDE_v4.md` und `GUIDE_v4_r1.md` bleiben unverändert im Repo.

**Muster, aus dem die Regel stammt (beide Runden, Nicht-Kreatur-Karten, R-Abstand A − B ≥ 15; beobachtet, kein Nachweis).**
In beiden Runden hat Stufe B bei Nicht-Kreatur-Karten im Mittel weniger R vergeben als Stufe A (A − B: erste Runde +4,0,
Runde 1 +7,7 Punkte); die Abstände ≥ 15 haben in allen 13 Fällen A höher:

| Runde | Karte (Schicht): R von A / B / C | Merkmal der Karte |
|---|---|---|
| erste | Crib Swap (grenz): 90 / 75 / 75 | Antwort, braucht ein Ziel der Gegner |
| erste | Dive Down (Zwillinge): 50 / 35 / 25 | Schutz, wartet auf Entfernung gegen die eigene Kreatur |
| erste | Razor Barrier (Kontrolle): 45 / 30 / 25 | Schutz, wartet auf Entfernung gegen die eigene Kreatur |
| erste | Trollhide (Kontrolle): 40 / 25 / 50 | braucht eine eigene Kreatur |
| erste | Chase Inspiration (Zwillinge): 50 / 30 / 25 | braucht eine eigene Kreatur und einen gezielten Zauber des Gegners |
| erste | Vigorbloom Charm (grenz): 85 / 65 / 75 | Wahlzauber, ein Modus braucht eine eigene Kreatur |
| 1 | Into the Roil (Zwillinge): 85 / 70 / 75 | Antwort, braucht ein Ziel der Gegner |
| 1 | Journey to Nowhere (grenz): 85 / 70 / 75 | Antwort, braucht eine gegnerische Kreatur |
| 1 | Broken Wings (grenz): 65 / 45 / 45 | Antwort auf enge Typen (Artefakt, Verzauberung, Flieger) |
| 1 | Disorder in the Court (grenz): 65 / 45 / 55 | braucht Kreaturen auf dem Feld, zwei Farben |
| 1 | Rule of Law, Treasure Cruise, Scepter of Empires | **ohne** Ziel- oder Bedingungsmerkmal: nicht von Regel Q erfasst |

Zehn von dreizehn Karten tragen eine Anforderung an ein Ziel oder eine Bedingung; B und die Notizen nennen sie
(„needs a creature target“, „situational“) als Grund für weniger R, A nennt „almost always has a target“. Die
Anker der R-Tabelle (sichtbar: ein Ein-Mana-Entfernungszauber, der jede Kreatur trifft, R 100; ein Gegenzauber, R 75;
ein Kampftrick, R 25) legen für die erste Gruppe (Anforderung auf Seite der Gegner) nahe, dass die Anforderung allein
R nicht senken soll, für die letzte (wartet auf eine Handlung der Gegner) dass R niedrig liegt. Q folgt den Ankern und
verengt dadurch den Abstand zwischen A und B in **beide** Richtungen (Q1 hebt B, Q3 senkt A); die Regel ist damit **nicht**
auf die Lesart einer Stufe zugeschnitten.

| Teil | Inhalt | Anker, mit dem sie übereinstimmt |
|---|---|---|
| Q1 Anforderung auf Seite der Gegner | Antwort, die das Ziel entfernt oder zurückschickt (zerstören, Exil, auf die Hand) und jede Kreatur oder jedes Permanent trifft: R 75 bis 100, oben für eine billige Antwort ohne zweite Bedingung; Gegenzauber für jeden Zauber: R 65 bis 80; mit zweiter Bedingung (getappt, angreifend, eine Farbe, enger Typ) oder wenn sie Kreaturen auf dem Feld braucht: R 55 bis 80; Farbkosten wie bisher aus den Fakten; ein Effekt, der nur einen Gegner für einen Zug aufhält, ist keine Antwort in diesem Sinn | Entfernungszauber R 100, Gegenzauber R 75 |
| Q2 Anforderung auf der eigenen Seite | braucht eine eigene Kreatur (der Deck-Kontext nennt 41 Kreaturen unter 99 Karten): R 10 bis 20 unter demselben Effekt ohne die Anforderung; nur im Kampf oder mit einer zweiten Voraussetzung nützlich: R 25 bis 50 | Kampftrick R 25 |
| Q3 Wartet auf eine Handlung der Gegner | Schutz oder Antwort auf einen gezielten Zauber: R 25 bis 45, bis 55 nur wenn das in fast jeder Partie dieser Art vorkommt | Kampftrick R 25 |

**Was ich bewusst nicht ändere.** Es gibt **keine** E-Regel: die E-Abstände zwischen A und B bei Nicht-Kreatur-Karten sind
in Runde 1 gemischt (drei Karten mit B höher: Kartenziehen und eine Verzauberung; vier mit A höher: Schutz, Nebel, eine Sperrverzauberung
und ein Rückkehrzauber), also ohne gemeinsames Merkmal, an dem eine Regel ansetzen könnte; eine Regel auf Verdacht wäre eine
Anpassung an eine Stufe. Auch T bekommt keine neue Regel (Runde 1: 4 Karten mit Abstand ≥ 15, alle A höher; erste Runde: 3 Karten, gemischt; kein gemeinsames Merkmal erkennbar).
Die Formel von `H_v4` (Skalenstauchung, Zweitgutachten), die Anker und Gewichte bleiben unberührt (Konstruktfragen des Owners).

**Verdeckte Anker.** Die zehn verdeckten Anker bleiben dieselben. Zwei verdeckte Zeilen liegen im Anwendungsbereich von Q:
*Swords to Plowshares* (R 100) und *Sleep* (R 30, sperrt einen Gegner für einen Zug). Q1 nennt für die Spitze nur den
sichtbaren Entfernungszauber (R 100) und schließt Sleep ausdrücklich aus („hält nur einen Gegner für einen Zug auf“); der
Wert von Sleep (R 30) wird nicht wiedergegeben. Beide Karten wurden in beiden Runden von A, B und C bei R 25 bis 50 (Sleep)
und 90 bis 100 (Swords) bewertet. **Risiko:** Q1 könnte Sleep nach oben ziehen; S5 (MAE ≤ 6,0, Runde 1: 4,57 bei 23 Zeilen)
hat dafür eine Reserve von etwa 1,4 Punkten, eine einzelne Zeile mit Abstand 25 würde etwa 1,1 davon verbrauchen.

**Zusatzrisiken (vorab benannt).** (a) K1 verschob sich in Runde 1 auf −2,83 (Grenze 4,0); R-Werte der Kontrollkarten können
sich ändern. (b) S2a lag mit 4,9 % knapp unter der Grenze; ein neuer Text kann sie in beide Richtungen bewegen. (c) Nach den Daten
beider Runden hängt der Kontrast, der S3 verfehlt, nur zum Teil an R (der R-Anteil am Kontrast, Gewicht 0,2 mal der Unterschied der R-Abstände von Kreaturen und Nicht-Kreaturen, beträgt in Runde 1 etwa 1,6 der
3,65 Punkte, in der ersten Runde etwa 0,9 von 3,67); den Rest tragen E und T, an denen diese Runde nichts ändert. **Ich nenne keine
Erfolgswahrscheinlichkeit; wahrscheinlich bleibt S3 knapp.** Bleibt S3 verfehlt, ist Plan §5 Nr. 3 zu Ende.

## 2. Was gleich bleibt

- Schwellen und Formeln: das Auswerteskript `rating_v4_eval.py` wird **nicht** geändert (SHA-256
  `5e102c532bf604f874d10673fb213267b9770da5d18f377064153d2a1db363a3`); die Auswertung läuft durch den Wrapper
  `scripts/analysis/rating_v4_round_eval.py --round r2`, der nur die Pins des Rundenmanifests einsetzt (Pins setzt der Freeze-PR **vor** dem ersten Start).
- Rater-Stufen A, B, C, Instanz pro (Rater, Charge), 6 Chargen zu 19 Karten, 90 Nicht-Anker-Karten, dieselben 10 verdeckten Anker,
  Anweisung und Schema für die Rater, Verweis-Scan, Zugriffsprobe. Der Ankersatz bleibt (61 Anker, nichts gestrichen, kein zweiter Scan).
- Die Auswertungen der ersten Runde und von Runde 1 werden durch den Wrapper weiter byte-gleich reproduziert (Tests).

## 3. Frische Ziehung

- **Seed:** `int(sha[:8], 16)` der Merge-Commit-SHA **dieses** Nachtrags-PR; der Freeze-PR von Runde 2 legt sie fest.
- **Ziehung:** `select_pilot_v4.py draw --seed S --exclude pilot/pilot_draw_v4.json --exclude pilot/r1/pilot_draw_v4_r1.json`:
  dieselben Schichten und Quoten, soweit die Klassen es erlauben (FM2 und Zwillinge sind leer, siehe unten), aber ohne die 180 Nicht-Anker-Karten der beiden bisherigen Pilotstufen (ein Zwillingspaar mit
  einem ausgeschlossenen Mitglied entfällt als Ganzes).
- **Folge für die Schichten (aus den Klassenlisten, nicht aus Ergebnissen; Probeziehung mit einem Wegwerf-Seed):** FM2 hat 0 Karten
  und die Klasse „Zwillinge“ 0 Paare (alle in den beiden bisherigen Ziehungen verbraucht); FM3 hat 2, FM1 8, Kontrolle 20, Länder 10, „schwer“ 22
  (14 davon als Auffüllung für FM2 und Zwillinge). **FM-Einheiten: 8 (FM1) + 2 (FM3) = 10; erlaubte Verstöße nach der Regel „10 % der
  Einheiten, abgerundet“ = 1.** Der Fehlermodus FM2 wird in Runde 2 **nicht** geprüft; das FM-Gate gilt, wie das Auswerteskript es meldet
  (10 Einheiten, 1 Verstoß erlaubt, kein Zwillingspaar), und der Bericht sagt, dass FM2 in keiner der beiden Anpassungsrunden geprüft wurde. Weil es in Runde 2 keine Zwillingspaare gibt, wird auch der Teil des FM-Gates über den Abstand der Zwillinge (größer als 15) nicht geprüft.
- P-B (Wiederholung derselben 90 Karten mit anderer Zusammensetzung, Seed S + 100) läuft nur bei bestandener Stufe P-A.

## 4. Werkzeug (nur Verwaltung, keine Regel)

`build_guide_v4.py --round r2` rendert `GUIDE_v4_r2.md`; `rating_v4_inputs.py build --round r2` benutzt diesen Guide und schreibt
`"runde": "r2"` ins Manifest; `rating_v4_round_eval.py --round r2` verweigert ohne Pin im Freeze. Tests: `tests/unit/test_rating_v4_round2_guide.py`
und die bestehenden Rundentests.

## 5. Ablauf Runde 2 (Verfahren aus P-A und Runde 1)

1. Dieser PR (MATERIAL, Fresh-Context-Review) wird gemergt; daraus der Seed.
2. Freeze-PR: Ziehung, Manifeste für P-A und P-B (P-B bleibt ungenutzt, solange P-A nicht besteht), Pins, Freeze-Notiz.
3. Laufprotokoll **vor** dem ersten Start auf #2108 (Modell-IDs nur dort; Hashes von Manifesten, Guide, Eingaben, Anweisungen, Skripten).
4. Zugriffsprobe: Start-Prompts **vor** dem Scharfstellen lesen, nach jeder Welle **sofort** `guard-check`, davor nichts Geschütztes lesen; die Liste
   der geschützten Dateien liegt auf demselben Gerät wie die Probe.
5. Ein Abbruch durch eine Ratenbegrenzung führt zu einer frischen Wiederholung der betroffenen Instanz (`frisch_wiederholt`), ungesehen
   verworfen, **und steht in der Abweichungsliste** (Nachtrag 2 §5 Nr. 5; in Runde 1 zuerst vergessen, siehe Bericht §2).
   **Folge, vorab benannt:** jeder Eintrag in der Liste sperrt den Schluss (A8). Ein Neustart macht „bestanden“ in dieser Runde unmöglich;
   sind dann alle zehn Muss-Gates erfüllt, ist das Ergebnis „kein Schluss“ und der Owner entscheidet, ob ein Wiederholungslauf desselben
   Leitfadens erlaubt wird. Ein Neustart mit einem verfehlten Gate gibt ebenfalls „kein Schluss (Sperre: A8)“ (wie in Runde 1); **das zählt als Anpassungsrunde 2 verbraucht und als „nicht erfüllt“ nach Plan §5 Nr. 3, ein dritter Versuch wird dadurch nicht eröffnet.** Ich ändere diese Regel **nicht** vor dem Lauf; ich vermeide Neustarts, indem ich die Wellen so starte, dass die
   Stufen genug Spielraum haben (eine Stufe nach der anderen, nicht gleichzeitig).
6. In `a8_abweichungen` stehen **nur** echte Abweichungen vom Verfahren (jeder Neustart durch die Infrastruktur, jede Zugriffsverletzung); Grenzen der Umgebung
   stehen im Kommentar. Die Liste wird **vor** der Auswertung festgelegt und danach nicht mehr geändert.
7. Auswertung durch den Wrapper; Bericht; Entscheidung nach §5 des Plans.

## 6. Zählung und Folgen

1. Besteht Stufe P-A: Stufe P-B, dann das Paket für Rater X (frische, isolierte Instanzen einer anderen Modellfamilie auf dem Gerät des Owners), dann der Vollauf; das
   Ergebnis wird als versionierter Datensatz übernommen, nur wenn alle Gates (auch X1 als Bericht) erfüllt sind.
2. Besteht sie nicht: Bericht „nicht erfüllt“, **kein Vollauf**, v2.1 bleibt, Entscheidung mit dem Owner. Optionen für diese Entscheidung stehen im Bericht
   von Runde 1 (§5 Punkt 2). Schwellen werden nie gesenkt.

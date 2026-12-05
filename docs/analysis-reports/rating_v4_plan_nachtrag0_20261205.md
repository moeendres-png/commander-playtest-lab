# Bewertung v4: Plan-Nachtrag 0, Korrekturen vor dem ersten Lauf (2026-12-05)

- **Stand:** Refs #2108. Ergänzt den [Plan v4](rating_v4_plan_20261204.md) (gemergt in #2110, main `ced9693c`). Es existiert **keine** v4-Ausgabe, keine Pilotziehung und kein Rater-Lauf; dieser Nachtrag fällt also nicht unter „nach dem Öffnen der ersten Ausgabe“ (Plan, Kopf). **Keine Schwelle wird gesenkt, kein Gate entfällt.** Der Nachtrag hält fest, was sich beim Bau von Ankersatz, Klassenlisten und Auswerteskript gezeigt hat und was der Plan offen ließ, damit es vor dem Lauf feststeht.
- **Zwei Stellen gelten strenger oder anders als der Plan-Wortlaut:** Nr 1 (FM-Einheiten) und Nr 2 (S8 zählt nur das Panel). Beide sind unten begründet.

## Nr 1: Klasse FM2 ist im Pool kleiner als ihre Quote

- **Befund:** Die Klasse FM2 (Einmal-Bounce/-Blink) hat laut Plan §5 die Quote 6. Die in §5 beschriebene Regel (Nicht-Kreatur, die **eine eigene Kreatur** einmal zurückholt oder blinzelt, ohne Wiederholungsmechanik) trifft im Pool **eine** Karte. Ein Fehler der Regel ist es nicht: Die übrigen Karten dieser Art sagen „permanent you control“.
- **Änderung der Regel vor jeder Ziehung:** FM2 umfasst „creature **or permanent** you control“ (Rückkehr auf die Hand oder Blinzeln, einmalig, kein Doppelpunkt, kein „whenever“, kein „at the beginning of“). Das ist die Klasse 16 des Audits („Nichtkreaturen, die Kreaturen/Permanents zurückholen oder flickern“). Danach trifft die Regel **drei** Karten. Beide Größen (1, dann 3) wurden gesehen, bevor eine Ziehung existierte; es lief **keine** Ziehung, mit keinem Seed, und die Regel wird nicht weiter angepasst.
- **Folge:** Die Quote 6 bleibt. Fehlende Karten werden nach Plan §5 aus „schwer“ aufgefüllt und berichtet (hier 3). Die FM-Einheiten des Pilots sind dann **8 (FM1) + 3 (FM2) + 4 (FM3) + 3 Zwillingspaare = 18** statt 21.
- **FM-Schwelle bei weniger Einheiten:** Der Plan nennt „höchstens 2 Verstöße von 21 Einheiten“ (9,5 %) und im Vollauf „höchstens 10 % Verstöße“. Die Pilot-Schwelle gilt als **höchstens 10 % der tatsächlichen Einheiten, abgerundet** (`floor(0,10 · Einheiten)`): 21 Einheiten ergeben 2 (wie im Plan), 18 ergeben **1**. Das ist bei 18 Einheiten **strenger** als „2 von 21“, nicht lockerer. „Kein Zwillingspaar mit |ΔH| > 15“ bleibt unverändert. Das Auswerteskript rechnet so (`fm_allowed`, Test mit 18 Einheiten).

## Nr 2: S8 (Blindheit) zählt nur das Panel

- **Lücke im Plan:** §3 und §5 sagen „S8: 0 zählende“, nennen aber nicht, ob Verstöße des Raters X zählen. X ist im Pilot **kein Gate** (§5). Ein Blindheitsverstoß von X macht **seine** Chargen ungültig (A2) und wird berichtet (`je_gruppe`), lässt aber **S8 des Panels** nicht scheitern; auch eine fehlende X-Meta macht S8 nicht unbekannt. Im Vollauf gilt X1 für X.
- **Fehlende Panel-Meta:** macht S8 **unbekannt** (nie bestanden). Ein Pilot mit `unbekannt` ist nicht bestanden (§5).

## Nr 3: Auslegungen des Auswerteskripts (nur Präzisierungen)

- Werkzeugzahl über 12 ohne Wiederholung: Ausgabe `NEU_STARTEN` mit der Liste der Chargen, **bevor** ein S-Wert berechnet wird; ein zweiter Fall derselben Charge ist ungültig (A2). Ein früher gefrorener Lauf derselben Charge braucht den Eintrag `a2_verstoesse_frueher` im Laufprotokoll (wie v3).
- P-B hat im Laufprotokoll eigene Instanzschlüssel (`instanzen_b`); die Treffer-Listen von P-A und P-B stehen in einer Liste mit den Kennungen `pa:` und `pb:`. S8 der Stufe P-B wird berichtet, **R1** entscheidet die zweite Hälfte.
- Gestrichene Anker (nur durch den Defekt-Scan, Plan §5) tragen im Manifest `anker.gestrichen: true`; S5 schließt sie aus und berichtet zusätzlich „mit gestrichenen“.
- Das freie H wird **ohne Formel** erhoben (Fehlermodus FM9) und geht in kein Gate ein; berichtet werden seine Verteilung, seine ICC und der Anteil |H_frei − H_ref| > 15 je Rater (nur Information, kein Korridor).
- Die Ziehung der Pilotkarten, der Wiederholung und der X-Stichprobe ist in Plan §5, §6.1 und §2 festgelegt; dieser Nachtrag ändert daran nichts.

## Nr 4: Ankersatz (Ergebnis des Auswahlverfahrens, Plan §4 Nr 6)

- **61 Ankerkarten** (40 aus den alten Tabellen mit mindestens einer Kriterienzeile, 21 neu): neu 18 Kriterien-Anker (E 4, F 4, T 3, R 4, K 3) und 3 N-Anker, keine neuen Land-Anker; **leere Zellen: T70, K70, N70** (wie in v3 vorhergesagt). Die sechs Karten, die nur in den H-Tabellen standen, sind keine Anker mehr. Die festen v1-H-Werte sind entfallen (Plan E1).
- Das Auswahlverfahren benutzt **einen** `random.Random(20261128)` über alle Zellen in der Reihenfolge E, F, T, R, K, dann N, Stufen aufsteigend; leere Zellen verbrauchen keine Ziehung (der Plan ließ offen, ob je Zelle oder je Lauf; hier je Lauf).
- Der **Defekt-Scan** (Plan §5) kann vor dem Pilot bis zu 3 Anker streichen; dann wird `anchors_v4.json` neu gebaut und die Klassenlisten mit ihm (Anker sind aus allen Klassen ausgeschlossen).

## Klassengrößen (Pool 922, ohne Anker)

| Klasse | Größe | Quote |
|---|---|---|
| kaum_fair | 58 | 6 |
| FM1 | 51 | 8 |
| FM2 | 3 | 6 (3 Auffüller aus „schwer“) |
| FM3 | 10 | 4 |
| Zwillingspaare | 5 | 3 |
| Länder | 37 | 10 |
| Spitze (H_alt ≥ 65) | 25 | 8 |
| Grenzbereich (40 bis 55) | 113 | 14 |
| Kontrolle | 37 Kreaturen, 58 andere | 10 und 10 |
| schwer | 170 | 8 (plus Auffüller) |

Die Größen zeigen: Keine andere Klasse ist kleiner als ihre Quote. Die Größen hängen am Ankersatz und ändern sich, wenn der Defekt-Scan Anker streicht.

# Pilot-Duell: Fehlerkorrekturen aus dem Code-Review (#2487)

**Ergebnis: UNDECIDED.** Der korrigierte Pilot spielt gemessen gleich stark wie der alte. Die
Korrekturen bleiben, weil sie belegte Fehler beheben, nicht weil sie mehr Siege bringen.
Einstufung `SIMULATED_RESULT`.

| Größe | Wert |
|---|---|
| Alt / Neu | `6a2aca526` / `e059c9743` |
| Seeds | `hash:review-r6:120`, vorab festgelegt (#2487, Kommentar 8103890968) |
| Decks | `data/decks/precons`, vier Plätze, je Paar zwei Partien mit getauschten Plätzen |
| Engine-Pin / Bridge-JAR | `d73c1016a0f5` / SHA-256 `6494b8ba719f…` |
| Gewertete Paare | 119 von 120 |
| Anteil Neu | 49,8 %, 95 %-Intervall [46,0; 53,6] |
| Paare 0 / 1 / 1,5 / 2 Punkte | 11 / 97 / 1 / 10 |

## Abnahme

- Vorab festgelegt: kein Abbruch durch den neuen Piloten, Intervall nicht ganz unter 50 %. Beides
  erfüllt. „Stärker“ hätte eine Untergrenze über 50 % gebraucht: nicht erfüllt.
- Eine Partie brach ab (Seed 420879142, zweite Partie, `BLOCK_DECLARATION_REJECTED`). Drei Nacatl
  War-Pride brauchen je genau einen Blocker; die Antwortfolge des Piloten fand die erlaubte Erklärung
  nicht. Der Code dafür (`combat.py`, `full_game_pilot_blocks.py`) ist in beiden Ständen gleich, der
  Fehler also älter. Das Paar bleibt ungewertet.
- Danach behoben mit einer letzten Stufe, die nur dort greift, wo der Pilot bisher abbrach. Beide
  Partien des Seeds laufen damit zu Ende. Der gemessene Stand ändert sich sonst nicht: 900 von 900
  modellierten Blockrunden ohne Abbruch blieben gleich.
- Seed 933823542 (früherer Abbruch, #2487): beide Partien beendet.

## Offen

- Grenze der letzten Stufe: Bei vielen Blockern und Angreifern greift vorher das Limit der Bridge von
  64 Ablehnungen (Modellrechnung: ab etwa 8 mal 6).
- Ob einzelne Korrekturen in passenden Decks helfen, ist mit diesem Lauf nicht zu sagen: `UNKNOWN`.

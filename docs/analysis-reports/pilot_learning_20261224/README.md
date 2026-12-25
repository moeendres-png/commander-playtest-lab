# Lernversuch: Vorlieben der Piloten aus eigenen Partien schätzen (2026-12-24/25)

Ergebnis: **nicht übernommen.** `SIMULATED_RESULT`, vier Sitze, Lab `a24ce4d2e`, Pin `d73c1016a0`, kein Deckplan. Kriterium vorab: [#2487](https://github.com/moeendres-png/commander-playtest-lab/issues/2487#issuecomment-8048588609).

1. **Daten:** 319 gewertete Partien, 15.296 Tischrunden. Jeder Sitz bekam je Runde kleine zufällige Zusatzvorlieben (31 Größen).
2. **Schätzung:** Ein Modell bewertet die sichtbare Stellung; der Zusammenhang zwischen Vorliebe und Änderung der Gewinnaussicht ergibt den Kandidaten. Prüfgröße 57,5 bei 31 Größen (Zufall: rund 31). Einzelwerte schwankten mit jeder Datenmenge.
3. **Entwicklungslauf:** `hash:dev-l1-*`, geplant 120 Paare, gewertet 117: **51,7 %, 95-%-Intervall [46,6; 56,8]**, 0 gescheiterte Partien. Hürde war 52,5 %.
4. **Lücke:** Drei Paare (`hash:dev-l1-1_10:3`) wurden nicht fertig: erst Zeitgrenze von 15 Minuten, im zweiten Anlauf Neustart des Containers. Mit allen sechs Punkten daraus wären es 52,9 %; streng genommen ist die Hürde also nicht vollständig entschieden. Das Intervall schließt 50 % klar ein, ein Stärkegewinn ist nicht gezeigt.

**Lehre:** Vor weiterem Lernen zuerst die belegten Spielfehler beheben (`../code_review_20261224/R6-engine-pilots.md`, Nr. 01 bis 06 und 09).

Dateien: `hooks.patch.txt` (Eingriff in Piloten und Duellskript), `rl_log.py.txt`, `rl_fit.py.txt`, `theta.py.txt` (berechnet den Kandidaten, Schrittweite 3), `candidate.json` (seine Werte), `fit.json` (Schätzung). Rohdaten der Partien sind nicht im Repository.

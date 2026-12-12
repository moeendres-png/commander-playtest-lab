# CCER/Deck-Fit Phase B, Lane 2 — Chulane U-OK: 376 vs. 5.188

Stand 2026-12-12. Nur lesend nachgerechnet; keine Produktion, keine
Scorekorrektur, keine personenbezogenen Daten.

## Ursache (belegt, exakt reproduziert)

Kein Rechenfehler, kein Pooling, keine Archidekt-Beimischung — zwei
verschiedene Quellen/Definitionen:

| Zahl | Quelle | Definition |
|---|---|---|
| **376/6.329 = 5,94 %** | EDHREC-Bracket-**Signal-CSVs** (Snapshot 2026-11-15), Union B2–B5 | Kategorie-gekappte Top-Listen (Creatures/Lands je 50) + ~5-%-Inclusion-Floor; nur Karten mit Signalzeile. B3 allein: 229/6.329 = 3,62 % (Modal-Nenner 763). |
| **5.188/6.329 = 81,97 %** | `data/research/chulane_decklist_inclusion_20261112.csv`, Slice `source=edhrec, bracket=3` (PR-#2325-Status `U:edhrec-b3-inclusion_OK`) | Aus vollständigen Decklisten gezählte Inclusion, **nicht gekappt**: jede Karte mit `decks_with_card ≥ 1` im Universum von **755 Decks**. 5.352 distinkte Karten im Slice, exakter Namens-Join ∩ 6.329 V2C-Karten = **5.188**; Komplement 1.141 = exakt `BLIND_ONLY` in PR-#2325-`summary.json`. |

Nachrechnung: beide Zahlen aus den Rohdateien exakt reproduziert
(376 inkl. Kohorten 241/205/229/247/221 über Signalname exakt gegen
V2C-Vorderseitennamen; 5.188/1.141 über exakten Join, V2 wie V2C
identisch). Die früher ungeklärten Deck-Fit-Nenner sind damit
geschlossen: 755/695 (EDHREC B3/B4) und 213/199 (Archidekt B3/B4)
sind die Universen genau dieser Inclusion-Datei; Summe
755+695+213+199 = 1.862 = der dokumentierte Teilexport. Sie sind
**nicht** die Signal-Nenner (763/697, 2026-11-15) und nicht die
Korpus-README-Bestände (764/700, 269/263) — gefilterte/deduplizierte
Universen eines älteren Exports (2026-11-12), Filterdefinition in der
Datei nicht dokumentiert (nur `universe_snapshot`-Hash je Slice).

Abgrenzungen: TAM nutzt im selben Lauf `edhrec-b3-capped-list`
(265 OK) — Chulane ist der einzige Fall mit Listen-Inclusion.
PR #2325 (Head `6f4030ab`, Basis Main `7e24e108`) enthält nur
Bibliothek, Tests und Aggregate; der Applied-Run-Generator und die
Applied-Zeilen fehlen im PR — 5.188 ist aus dem PR allein nicht
reproduzierbar, wohl aber aus der Inclusion-Datei auf Main.
Sensitivität `usage_min_n_100/200/400` unverändert ist konsistent:
alle U-Zeilen tragen denselben Nenner n = 755.

## Korrekte Zahl unter Hybrid-Regeln

Δ = 1,5U+2,0P+0,5Q, Kappe ±4, Mindest-n Usage 100 effektiv, keine
Poolung, fehlend nie 0:

- **U-OK = 5.188/6.329 (81,97 %)** — B3-only, n = 755 ≥ 100, keine
  Poolung (B3+B4-Union wäre 5.934, EDHREC+Archidekt-B3 5.471; beides
  nicht geschehen), 1.141 ohne Inclusion-Zeile = unbekannt
  (`BLIND_ONLY`), nicht 0. Die 376 ist unter Hybrid **nicht** die
  U-Abdeckung, sondern die Abdeckung der gekappten Signal-Listen
  (Union über vier Brackets, also selbst gepoolt im
  Abdeckungs-Sinn); B3-Signal allein wären 229.
- **Join-Vorbehalt (156 Karten):** Der exakte Namens-Join verfehlt
  DFC-Karten, die in der Inclusion-Datei nur mit Vorderseite stehen,
  in V2C aber als `Vorderseite // Rückseite`. Front-normalisiert
  wären **5.344/6.329 (84,44 %)** abgedeckt, 985 ohne Treffer. Ohne
  Oracle-ID in der Inclusion-Datei ist 5.344 eine
  Normalisierungs-Schätzung, keine exakte Zahl; 5.188 ist die
  reproduzierbare Untergrenze.
- **OK ≠ informativ:** Von den 5.188 haben 2.031 Karten
  `decks_with_card = 1` und nur 929 ≥ 10; Δ≠0 sind 1.028
  (16,24 % aller Karten), 4.160 OK-Zeilen haben U-Rohwert 0
  (positive-only, L95-Abweichung ≤ 0). Abdeckung darf nicht als
  Evidenzstärke gelesen werden.
- **Provenienz-Vorbehalt:** Universum 755 (Export 2026-11-12,
  Filter undokumentiert) vs. Signal-Nenner 763 / Korpus 764
  (2026-11-15). Für den Freeze ist ein datierter Inclusion-Export
  aus dem aktuellen Korpus mit dokumentiertem Filter und Oracle-IDs
  nötig; bis dahin 755 als eigenen Nenner führen, nie mit 763/764
  mischen.

## Empfehlung

1. 5.188 als Hybrid-U-Abdeckung führen (mit Join- und
   Provenienz-Vorbehalt oben), 376 nur noch als
   Signal-Listen-Abdeckung zitieren — die beiden Zahlen nie wieder
   als Widerspruch gegenüberstellen.
2. Vor Phase-B-Freeze: Inclusion aus dem aktuellen Korpus neu
   exportieren (B3-only, dokumentierter Filter/Dedup, Oracle-ID-Join,
   Snapshot-Datum + Hash), dann U-OK neu zählen (erwartet ≈ 5.344,
   exakt erst mit Oracle-Join).
3. Applied-Run-Generator + Eingabe-Hashes in PR #2325 ergänzen,
   sonst bleibt die Zahl PR-extern reproduziert statt PR-intern
   belegt.
4. Im Bericht immer drei Zahlen getrennt: U-OK 5.188, Δ≠0 1.028,
   unbekannt 1.141 — fehlend bleibt unbekannt, nie 0.

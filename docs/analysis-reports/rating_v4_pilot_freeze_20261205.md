# Bewertung v4: Freeze des Pilots (2026-12-05)

- **Stand:** Refs #2108. Dieser PR ist der Freeze-PR des [Plans v4](rating_v4_plan_20261204.md) (§5, §13 Nr 2a). Er enthält die **einmalige** Pilot-Ziehung, die Manifeste und Eingabedateien beider Stufen (P-A und P-B) und die Pins der Manifest-Hashes im Auswerteskript. Er wird **vor der ersten Instanz** gemergt; bis dahin existiert keine Rater-Ausgabe.
- **Seed:** `int(sha[:8], 16)` der Merge-Commit-SHA von PR-B2 (#2114), `850578a668ef54638a65641be0bb0af2aa28383d`, also `0x850578a6 = 2231728294`. PR-B2 ist der letzte gemergte PR, der Klassenregeln, Auswahlskript, Leitfaden oder Ankersatz geändert hat; danach (und in diesem PR) hat sich keine dieser Dateien geändert (`git diff 850578a6 -- pilot_classes_v4.json scripts/select_pilot_v4.py scripts/build_guide_v4.py GUIDE_v4.md guide_v4_body.md anchors_v4.json anchors_v4.md anchor_strikes_v4.json` im Ordner `data/research/chulane_rubric_v4_20261204/` und `scripts/analysis/rating_v4_inputs.py` ist leer). Die Ziehung lief **einmal**; der Befehl steht unten.
- **P-B** nutzt dieselben 90 Nicht-Anker-Karten und dieselben 10 verdeckten Anker mit einer **anderen** Zusammensetzung der Chargen (`Seed + 100`); X bewertet nur in P-A (dieselben 6 Chargen wie das Panel, eigene Reihenfolge, Nachtrag 1 Nr 3). P-B wird hier schon gebaut und gepinnt, weil seine Zusammensetzung aus demselben Seed folgt; bewertet wird es erst nach einem bestandenen P-A.

## Was im PR liegt

| Datei | SHA-256 (Anfang) |
|---|---|
| `pilot/pilot_draw_v4.json` (Ziehung, 90 Karten) | `07c70fcb056fd414` |
| `pilot/pilot_a_inputs/v4_manifest_pilot_a.json` (**gepinnt**) | `703d3fc4ed77ea81` |
| `pilot/pilot_b_inputs/v4_manifest_pilot_b.json` (**gepinnt**) | `cc8bf46f43e6506c` |
| `GUIDE_v4.md` (Basisleitfaden, unverändert seit dem Scan) | `8b9602b66173825c` |
| `output_schema_v4.json` | `b556aace4903531a` |
| `v4_rater_instructions.md` (Vorlage) | `9bc14cbfd9cc1389` |

Die Manifeste führen die SHA-256 aller Eingabedateien und Chargen-Leitfäden; die Pins stehen in `PINNED_MANIFEST_SHA256` (`scripts/analysis/rating_v4_eval.py`), jeder Befehl des Auswerteskripts verweigert sich bei einem anderen Hash. Je Phase liegen im Ordner nur die Eingaben, Leitfäden und das Manifest; die Rater-Ordner mit unratbaren Namen entstehen außerhalb des Repos.

## Zusammensetzung (Zahlen, keine Namen)

- 100 Karten je Stufe: 90 Nicht-Anker in den Schichten kaum_fair 6, FM1 8, FM2 3, FM3 4, Zwillinge 6 (3 Paare, nie in derselben Charge), Länder 10, Spitze 8, Grenzbereich 14, Kontrolle 20, schwer 11 (8 plus 3 Auffüller für die kleine Klasse FM2, Nachtrag 0 Nr 1) und 10 verdeckte Anker (3 alte Zauber, 2 alte Länder, 5 neue Zauber).
- 6 Chargen zu je 19 Karten (15 Nicht-Anker plus 4 Ankerplätze); jeder Anker steht in mindestens zwei Chargen und nie zweimal in einer. Kein gestrichener Anker (`anchor_strikes_v4.json`: `struck: []`).
- Der Leitfaden jeder Charge enthält die Ankertabellen **ohne** die Anker dieser Charge (Leave-one-out); ein Test prüft, dass kein Kartenname der Charge im Leitfaden steht.

## Wiederholbarkeit (Befehle)

```
python3 data/research/chulane_rubric_v4_20261204/scripts/select_pilot_v4.py draw --seed 2231728294 \
    --out data/research/chulane_rubric_v4_20261204/pilot/pilot_draw_v4.json
PYTHONPATH=src python3 scripts/analysis/rating_v4_inputs.py build --phase pilot_a --with-x --repo . \
    --draw data/research/chulane_rubric_v4_20261204/pilot/pilot_draw_v4.json \
    --struck data/research/chulane_rubric_v4_20261204/anchor_strikes_v4.json \
    --inputs-out <DIR> --rater-root <DIR> --analyst-out <DIR>
```

(`pilot_b` ohne `--with-x`.) Zwei Läufe schreiben byte-gleiche Manifeste und Eingaben; nur die Ordnernamen der Rater unterscheiden sich. `tests/unit/test_rating_v4_freeze.py` prüft Seed, Ziehung, Pins, Dateilisten, Chargenform, Leitfaden-Auslassung und den Wiederaufbau (der Wiederaufbau meldet „NOT RUN“, wo der Kartenpool nicht gebaut werden kann).

## Was als Nächstes kommt (nicht in diesem PR)

- Datierter Laufprotokoll-Kommentar auf #2108 **vor** der ersten Instanz: Familie, Stufe, vom Harness gemeldete Modell-ID, Aufwand, Werkzeugliste, Ordnerschema, Seeds, SHA-256 von Leitfaden, Schema, Anweisung, Eingaben und der Start-Prompts. Modell-IDs stehen nie in Repo-Dateien.
- Pilot P-A: 18 Panel-Instanzen (A große, B mittlere, C kleine Stufe, je Charge eine frische Instanz) und X. Danach die Auswertung nach Plan §5; P-B nur bei bestandenem P-A.

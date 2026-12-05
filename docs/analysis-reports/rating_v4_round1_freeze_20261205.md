# Bewertung v4: Freeze der Anpassungsrunde 1 (2026-12-05)

- **Stand:** Refs #2108. Dieser PR ist der Freeze-PR der Anpassungsrunde 1 ([Nachtrag 2](rating_v4_plan_nachtrag2_20261205.md), §3 bis §5; Plan v4 §5 Nr. 3). Er enthält die **einmalige** frische Ziehung der Runde, die Manifeste und Eingabedateien beider Stufen (P-A und P-B der Runde) und die Pins der Manifest-Hashes im Rundenwerkzeug. Er wird **vor der ersten Instanz** gemergt; bis dahin existiert keine Rater-Ausgabe der Runde.
- **Seed:** `int(sha[:8], 16)` der Merge-Commit-SHA von Nachtrag 2 (#2117), `0755a52bb6cf057530d8d5d96a328f689a55c0f7`, also `0x0755a52b = 123053355`. #2117 ist der letzte gemergte PR, der Leitfaden, Auswahlskript oder Rundenwerkzeug geändert hat. Danach (und in diesem PR) hat sich keine dieser Dateien geändert: `git diff 0755a52b -- ` für `pilot_classes_v4.json`, `scripts/`, `GUIDE_v4.md`, `GUIDE_v4_r1.md`, `guide_v4_body.md`, `guide_v4_body_r1.md`, `anchors_v4.json`, `anchors_v4.md`, `anchor_strikes_v4.json` (alle im Ordner `data/research/chulane_rubric_v4_20261204/`) sowie `scripts/analysis/rating_v4_inputs.py` und `scripts/analysis/rating_v4_eval.py` ist leer. Geändert wird in diesem PR an Skripten nur `rating_v4_round_eval.py`: die Pins von Runde 1 (`ROUND_PINNED_MANIFEST_SHA256`); dazu kommen die neuen Daten unter `pilot/r1/`, diese Notiz, der Freeze-Test und eine Anpassung eines Tests von `test_rating_v4_rounds.py` (der Test „Manifest ohne Pin“ leert den Pin jetzt selbst, weil Runde 1 gepinnt ist). Die Ziehung lief **einmal**; der Befehl steht unten.
- **P-B der Runde** nutzt dieselben 90 Nicht-Anker-Karten und dieselben 10 verdeckten Anker mit einer **anderen** Zusammensetzung der Chargen; X bewertet nur in P-A. P-B wird hier schon gebaut und gepinnt, weil seine Zusammensetzung aus demselben Seed folgt; bewertet wird es erst nach einem bestandenen P-A der Runde.
- **Was sich gegenüber dem ersten Pilot ändert:** nur der Leitfaden (`GUIDE_v4_r1.md`, Nachtrag 2 §1) und die Karten. Schwellen, Gewichte, Rater-Stufen, Chargenform (6 mal 19), Ankersatz (dieselben 10 verdeckten Anker, kein gestrichener), Eingabeformat, Rater-Anweisung, Schema und das Auswerteskript (`rating_v4_eval.py`, SHA-256 unverändert `5e102c53…`) sind dieselben.

## Was im PR liegt

| Datei | SHA-256 (Anfang) |
|---|---|
| `pilot/r1/pilot_draw_v4_r1.json` (Ziehung, 90 Karten) | `f0fc8dcf59971db2` |
| `pilot/r1/pilot_a_inputs/v4_manifest_pilot_a.json` (**gepinnt**) | `826fe2781defdcc0` |
| `pilot/r1/pilot_b_inputs/v4_manifest_pilot_b.json` (**gepinnt**) | `846d1cd233343cbf` |
| `GUIDE_v4_r1.md` (Leitfaden der Runde; liegt als `GUIDE_v4.md` in beiden Eingabeordnern) | `73e4a112b89dc607` |
| `output_schema_v4.json` (unverändert) | `b556aace4903531a` |
| `v4_rater_instructions.md` (Vorlage, unverändert) | `9bc14cbfd9cc1389` |

Die Manifeste tragen `"runde": "r1"` und führen die SHA-256 aller Eingabedateien und Chargen-Leitfäden; die Pins stehen in `ROUND_PINNED_MANIFEST_SHA256` (`scripts/analysis/rating_v4_round_eval.py`). Der Wrapper verweigert sich bei einem Manifest einer anderen Runde, bei einem anderen Hash und bei Pins, die denen des ersten Pilots gleichen. Je Phase liegen im Ordner nur Eingaben, Leitfäden und das Manifest; die Rater-Ordner mit unratbaren Namen entstehen außerhalb des Repos.

## Zusammensetzung (Zahlen, keine Namen)

- 100 Karten je Stufe: 90 Nicht-Anker und 10 verdeckte Anker (3 alte Zauber, 2 alte Länder, 5 neue Zauber, dieselben wie im ersten Pilot).
- Schichten der 90 Nicht-Anker: kaum_fair 6, FM1 8, **FM2 0**, FM3 4, Zwillinge 4 (**2 Paare**, nie in derselben Charge), Länder 10, Spitze 8, Grenzbereich 14, Kontrolle 20, schwer **16** (8 nach Quote plus 8 Auffüller: 6 Plätze der erschöpften Klasse FM2 und 2 Plätze des fehlenden dritten Zwillingspaars). Kein Kartenname dieser Ziehung stand im ersten Pilot (Test, 90 Ausgeschlossene, Schnittmenge leer).
- **FM-Gate der Runde:** 14 Einheiten (8 FM1, 4 FM3, 2 Paare), erlaubt 1 Verstoß. **FM2 wird in dieser Runde nicht geprüft** (Nachtrag 2 §3): der Wrapper gibt dazu einen Hinweis aus, und der Bericht der Runde schreibt „FM2 nicht geprüft“; ein Bestehen gilt nicht als Beleg für FM2.
- 6 Chargen zu je 19 Karten (15 Nicht-Anker plus 4 Ankerplätze); jeder Anker steht in mindestens zwei Chargen und nie zweimal in einer.
- Der Leitfaden jeder Charge enthält die Ankertabellen **ohne** die Anker dieser Charge (Leave-one-out); ein Test prüft, dass kein Kartenname der Charge im Leitfaden steht, und dass der Chargen-Leitfaden genau der Leitfaden der Runde ohne die Anker der Charge ist.

## Wiederholbarkeit (Befehle)

```
python3 data/research/chulane_rubric_v4_20261204/scripts/select_pilot_v4.py draw --seed 123053355 \
    --exclude data/research/chulane_rubric_v4_20261204/pilot/pilot_draw_v4.json \
    --out data/research/chulane_rubric_v4_20261204/pilot/r1/pilot_draw_v4_r1.json
PYTHONPATH=src python3 scripts/analysis/rating_v4_inputs.py build --phase pilot_a --with-x --round r1 --repo . \
    --draw data/research/chulane_rubric_v4_20261204/pilot/r1/pilot_draw_v4_r1.json \
    --struck data/research/chulane_rubric_v4_20261204/anchor_strikes_v4.json \
    --inputs-out <DIR> --rater-root <DIR> --analyst-out <DIR>
```

(`pilot_b` ohne `--with-x`.) Zwei Läufe schreiben byte-gleiche Manifeste und Eingaben (lokal geprüft); nur die Ordnernamen der Rater unterscheiden sich. `tests/unit/test_rating_v4_freeze_r1.py` prüft Seed, Ziehung, Ausschluss der Karten des ersten Pilots, Pins, Dateilisten, Chargenform, Leitfaden-Auslassung und den Wiederaufbau (der Wiederaufbau meldet „NOT RUN“, wo der Kartenpool nicht gebaut werden kann).

## Was als Nächstes kommt (nicht in diesem PR)

- Datierter Laufprotokoll-Kommentar auf #2108 **vor** der ersten Instanz: Familie, Stufe, vom Harness gemeldete Modell-ID, Werkzeugliste, Ordnerschema, Seeds, SHA-256 von Leitfaden, Schema, Anweisung, Eingaben, Skripten (Auswerteskript und Wrapper nach dem Merge dieses PR) und der Start-Prompts. Modell-IDs stehen nie in Repo-Dateien. Im Feld der Abweichungen des Laufprotokolls stehen nur echte Abweichungen; Grenzen des Verfahrens (keine Transkripte, X nicht gelaufen) stehen im Kommentar.
- Panel der Runde (P-A): 18 Instanzen (A große, B mittlere, C kleine Stufe, je Charge eine frische Instanz), Schutz gegen Einsicht (Zugriffsprüfung, Verweis-Scan, Werkzeugaufrufe) wie im ersten Pilot. Danach die Auswertung mit `rating_v4_round_eval.py --round r1`; P-B der Runde nur bei bestandenem P-A. X (Modell einer anderen Familie) wird erst nach einem bestandenen Pilot gebraucht.
- Besteht auch diese Runde nicht, gilt Nachtrag 2 §6: höchstens eine weitere Anpassungsrunde (Runde 2), danach „nicht erfüllt“ und die Entscheidung mit dem Owner.

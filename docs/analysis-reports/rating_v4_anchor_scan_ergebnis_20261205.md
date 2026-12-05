# Bewertung v4: Ergebnis des Anker-Defekt-Scans (2026-12-05)

- **Stand:** Refs #2108. Verfahren und Streichregel stehen in [Nachtrag 1](rating_v4_plan_nachtrag1_20261205.md) Nr 1 und waren **vor** dem Scan committet. Der Scan lief **einmal**, mit einer frischen Instanz der großen Stufe, auf dem Stand des Leitfadens `8b9602b6…` (Commit `df50d859`, Nachtrag und Werkzeug), ohne Rater-Werte.
- **Ergebnis:** 61 Ankerkarten, **61 mal `ok`, 0 geflaggt, 0 nicht gescannt, 0 ungültige Zeilen. Es wird kein Anker gestrichen.** `anchor_strikes_v4.json` hält das mit `struck: []` fest; der Leitfaden `GUIDE_v4.md` ist damit byte-identisch mit der Scan-Fassung (`build_guide_v4.py --check`).
- **Ablauf der Instanz:** 9 Werkzeugaufrufe (Read 8, Write 1), rund eine Minute; sie meldet, dass sie nur die drei erlaubten Dateien geöffnet hat. Das ist ihre Selbstauskunft; ein Harness-Protokoll liegt nicht vor (Umgebungsgrenze, Plan §5).
- **Ablage:** `data/research/chulane_rubric_v4_20261204/anchor_scan_v4/` mit `scan_input_v4.jsonl` (SHA-256 `3be0a084…`), `scan_guide_v4.md` (`8b9602b6…`), `scan_output_v4.jsonl` (`8798d541…`, unverändert), `scan_start_prompt_v4.txt`. Ein Test wertet die eingecheckten Dateien erneut aus und vergleicht mit `anchor_strikes_v4.json`.

## Was das Ergebnis aussagt und was nicht

- **Gesagt:** Die Instanz fand bei **keiner** der 61 Karten einen Wert, der dem Kartentext oder dem Leitfaden-Wortlaut mit zwei wörtlichen Zitaten widerspricht. Der Ankersatz steht damit fest, bevor ein Ergebnis eines Raters existiert.
- **Nicht gesagt:** „Kein Defekt“ ist nicht „fehlerfrei“. Der Scan war bewusst eng (Plan §5: nur objektive Widersprüche mit Zitat; im Zweifel `ok`), lief mit einer Instanz und dauerte kurz. Vergleichsurteile („dieser Wert wirkt zu hoch“) waren ausgeschlossen. Ob der Scan einen eingepflanzten Fehler fände, wurde **nicht** geprüft (kein Positivtest; ein zweiter Scan ist nach Plan §5 ausgeschlossen). Das wird im Schlussbericht als Restunsicherheit der Anker (S5) geführt.
- **Folge für S5:** Alle 61 Anker zählen (kein gestrichener); „S5 mit gestrichenen“ entfällt als eigene Zeile.

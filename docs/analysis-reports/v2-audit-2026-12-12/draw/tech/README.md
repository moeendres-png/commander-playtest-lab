# V2 Draw-Guard-Paket (Lane TECH, 2026-12-12)

Schließt die zwei technischen Audit-Befunde an der Freeze-Pipeline:
portabler Validator-Import (kein harter Workspace-Pfad) und ein
Draw-Guard, der Blocker nur durch gehashte, ans Freeze-Manifest
gebundene Nachweise löscht statt durch Wahrheitswerte.

**Keine Ziehung, kein Seed, keine Scoreänderung, keine
Produktionsfreigabe, keine Kalibrierung.** Pilot-frisch heißt:
Rater blind zu früheren Einzelurteilen, wellen-exponiert, keine
absolute Unberührtheit; diagnostischer Pilot ohne Human-Holdout.

## Inhalt

- `freeze_pipeline.py` — Freeze-Pipeline (57 Sitzungen, Envelope-/
  Rating-/G_hol-/Tasks-Validatoren, Registry-Recount, Self-Test).
  Importiert den Validator relativ zum eigenen Paket (`validator/`),
  per SHA-256 gepinnt; `V2_VALIDATOR_DIR` als expliziter Override.
  Fehlender/abweichender Validator = harter Stopp mit Pfadliste.
- `draw_guard.py` — Evidence-Guard (Schema: `EVIDENCE-SCHEMA.md`).
- `validator/` — gebündelte Kopie des Validators mit geschlossenen
  Lücken (`v2-freeze-2026-12-12/validator/tech`, 87 Tests), inkl.
  eigener `freeze-manifest.json`, `README.md`, `SCHEMA.md`, Tests.
- `tests/` — neue Tests: Draw-Guard (30) + portabler Import (6).
- `build_zip.py` — deterministisches ZIP + `MANIFEST.sha256`.
- `REPORT.md` — Stand, Testzahlen, ehrliche Grenzen.

## Laufen lassen (aus entpacktem ZIP, ohne Workspace)

```sh
unzip v2-draw-2026-12-12-tech.zip
python3 v2-draw-tech/freeze_pipeline.py --self-test
python3 -m unittest discover -s v2-draw-tech/tests            # 36 Tests
python3 -m unittest discover -s v2-draw-tech/validator/tests  # 87 Tests
python3 v2-draw-tech/freeze_pipeline.py --draw-guard evidence-manifest.json \
    --freeze-manifest freeze-manifest.json
```

Nur Python-3-Standardbibliothek, kein PYTHONPATH nötig.

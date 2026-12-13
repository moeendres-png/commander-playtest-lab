# REPORT — Lane TECH (2026-12-12)

Auftrag: (1) portabler Validator-Import der Freeze-Pipeline, (2)
Draw-Guard an gehashte Nachweise binden statt Wahrheitswerte,
(3) Tests + ZIP + Manifest. Basis nur gelesen
(`v2-freeze-2026-12-12/freeze/pipeline/freeze_pipeline.py`,
`v2-freeze-2026-12-12/validator/tech/`,
`bewertungsmodell-v2-2026-12-12/tech/`); geschrieben nur unter
`v2-draw-2026-12-12/tech/`.

**Keine Ziehung, kein Seed gelesen, keine Scoreänderung, keine
Produktionsfreigabe, keine Kalibrierung.** Kontext bleibt: pilot-frisch
= Rater blind zu früheren Einzelurteilen, wellen-exponiert, keine
absolute Unberührtheit; diagnostischer Pilot ohne Human-Holdout.

## 1. Portabler Import

- Die Pipeline importierte bisher hart
  `~/workspace/projects/bewertungsmodell-v2-2026-12-12/tech` — und damit
  die **ältere** Validator-Version (validate_v2.py 34.815 Bytes) statt
  des Stands mit geschlossenen Lücken (44.196 Bytes, 87 Tests).
- Neu: gebündelte Kopie des geschlossenen Validators in `validator/`
  (byte-identisch zur Basis, inkl. Tests/README/SCHEMA/
  freeze-manifest.json). Auflösung relativ zur Pipeline-Datei:
  `V2_VALIDATOR_DIR` (explizit) → `validator/` → `validator/tech/` →
  `../validator/tech/` → Pipeline-Verzeichnis selbst. Kein
  Workspace-/HOME-Fallback; fehlender Validator = harter Stopp mit
  Liste der gesuchten Pfade.
- Die drei importierten Module (`validate_v2.py`, `v2core.py`,
  `evaluate_v2.py`) sind per SHA-256 gepinnt. Abweichung (z. B. alte
  Workspace-Toolchain oder Manipulation) = harter Stopp, keine stille
  Ersatzversion. Validator-Update erfordert bewusstes Pin-Update.
- Übrige Pipeline-Logik unverändert übernommen (Diff zur Basis nur
  Import-Block, Draw-Guard-Anbindung, Self-Test-Guard-Teil, CLI).

Beweis (frisch entpacktes ZIP in `/tmp`, `HOME` auf leeres Verzeichnis
umgebogen, `env -i`, kein PYTHONPATH): Self-Test OK
(`validator_dir` zeigt ins entpackte Paket), `sha256sum -c
MANIFEST.sha256` OK, beide Test-Suiten grün (s. u.). Zusätzlich als
Tests automatisiert (`tests/test_portable_import.py`, 6 Tests:
kopierter Baum + leeres HOME, fehlender Validator, Pin-Manipulation,
Env-Override, kein harter Pfad im Quelltext, CLI-Boolean-Stopp).

## 2. Draw-Guard an Nachweise gebunden

Neues Modul `draw_guard.py`, Schema in `EVIDENCE-SCHEMA.md`:

- Evidence-Manifest (`DRAW_EVIDENCE_MANIFEST_V1`) mit exakt den sechs
  Blockern; je Blocker Eintrag mit Datei-Pfad (relativ zum
  Evidence-Root, kein `..`/absolut/Symlink-Ausbruch), SHA-256 der
  Dateibytes, gebundener Freeze-Manifest-SHA, Zeitstempel, Aussteller,
  Verdikt aus Allowlist (`ACCEPTED`/`ATTESTED`/`RECOUNT_HASHED`/
  `HASHED`/`PASS`/`RECORDED_EXTERNALLY`).
- Evidence-Datei (`DRAW_EVIDENCE_V1`) muss in Blocker, Verdikt,
  Bindung, Aussteller und Zeitstempel mit dem Eintrag übereinstimmen;
  blockerspezifische Pflicht-Details (u. a. Owner-Nachweis muss
  `production_release: false` und `calibration_claim: false`
  enthalten; externe Aufzeichnung muss die aktuelle Freeze-SHA
  nennen; optionales `subject_path` wird hash-verifiziert).
- Guard rechnet alle Hashes aus den Dateibytes nach, prüft
  Schlüssel-Allowlists (keine Zusatzfelder), Platzhalter/Synthetik
  (Marker, `synthetic: true`, Null-Hashes), Frische (Default max.
  30 Tage, Zukunfts-/Ablaufprüfung, Evidence nicht nach Manifest),
  Datei-/Inhalts-Eindeutigkeit je Blocker, Audit-Unabhängigkeit
  (Aussteller ≠ Owner und ≠ Tasks-Attestor) und Freeze-Manifest
  selbst (JSON + Schema, `sample_state` nur `NOT_DRAWN`,
  `seed_read: true` blockiert). Jede Änderung am Freeze-Manifest
  invalidiert alle Bindungen.
- Manuelles `true` ohne/mit falschem Nachweis = harter Stopp:
  Boolean-State-Dict, Boolean-Eintrag im Manifest und CLI-State-Datei
  mit sechs `true` werden abgelehnt (Exit 2, alle Blocker offen).
- `build_evidence_manifest()` baut das Manifest aus vorhandenen
  Evidence-Dateien (Hashes aus Bytes); der Guard prüft unabhängig nach.
- Es wird **keine** Evidence-Datei mitgeliefert, die einen Blocker
  löschen könnte; Test-Fixtures entstehen nur in Temp-Verzeichnissen.

Negativtests (in `tests/test_draw_guard.py`, 30 Tests): fehlende
Datei, Hash-Mismatch, falsche Freeze-Bindung (Eintrag, Dokument,
Top-Level, Freeze-Manifest nachträglich geändert), Platzhalter/
synthetic/Null-Hash, Boolean-only (State + Eintrag), fehlender/
zusätzlicher Blocker, falsches Verdikt, Produktionsfreigabe im
Owner-Nachweis, falsche aufgezeichnete SHA, veraltet/zukünftig/
abgelaufen/naiver Zeitstempel, Pfad-Ausbruch absolut + relativ,
Datei-Wiederverwendung, Audit nicht unabhängig, Aussteller-Mismatch,
Zusatzschlüssel, Subjekt-Hash-Mismatch, bereits gezogenes
Freeze-Manifest, fehlende Manifeste. Positiv: vollständige gültige
Nachweise löschen alle sechs Blocker; Subjekt-Datei korrekt gebunden.

## 3. Tests, ZIP, Manifest

Selbst gefahren, im Paket und aus dem entpackten ZIP in `/tmp`:

- Bestehende Validator-Tests: **87/87 OK**
  (`python3 -m unittest discover -s validator/tests`)
- Neue Tests: **36/36 OK** (30 Draw-Guard + 6 portabler Import)
  (`python3 -m unittest discover -s tests`)
- Pipeline-Self-Test: OK (57 Sitzungen, synthetisch, `NOT_DRAWN`)
- Gesamt: **123 Tests + Self-Test, alle grün**
- `build_zip.py` schreibt `MANIFEST.sha256` (alle Paketdateien außer
  ZIP und Manifest selbst) und das deterministische
  `v2-draw-2026-12-12-tech.zip` (sortiert, festes Datum, Top-Ordner
  `v2-draw-tech/`). Die ZIP-SHA steht bewusst nicht hier (Zirkularität),
  sondern in der Übergabe-Meldung.

## Ehrliche Grenzen

- Der Guard verifiziert Form, Integrität, Bindung, Frische und
  Konsistenz von Nachweisen — **nicht** die reale Wahrheit einer
  Aussteller-Angabe (z. B. ob die externe Aufzeichnung wirklich
  stattfand oder ein Audit wirklich unabhängig war). Wer
  Evidence-Dateien schreiben kann, kann formal gültige Nachweise
  fabrizieren; Gegengewichte sind externes Audit + extern
  aufgezeichnete Freeze-SHA (beide selbst Blocker). Keine Signaturen —
  Aussteller ist ein String, keine kryptografische Identität.
- Detail-Hashes (Tasks/Registry/Anker/Audit-Report) werden nur dann
  gegen Dateibytes geprüft, wenn `subject_path` angegeben ist; sonst
  sind sie gebundene Behauptungen im gehashten Nachweis.
- Frische-Fenster (30 Tage) ist ein Default-Parameter, keine
  Owner-Entscheidung; vor echter Verwendung ggf. festlegen.
- Pin-Update bei Validator-Weiterentwicklung ist manuell und gewollt;
  die Pipeline startet sonst nicht (fail-closed).
- `validator/` ist eine Kopie: Änderungen an der Basis werden nicht
  automatisch übernommen (gewollt, Freeze-Charakter; Pin schlägt an).
- Kein Blocker ist durch dieses Paket gelöscht: Es liegen keine echten
  Nachweise vor, der Guard meldet ohne Evidence-Manifest alle sechs
  Blocker offen. Ziehung bleibt blockiert, bis echte Nachweise
  vorliegen und verifiziert sind — und selbst dann zieht diese
  Pipeline nicht; sie enthält keine Draw-Funktion und liest keinen Seed.

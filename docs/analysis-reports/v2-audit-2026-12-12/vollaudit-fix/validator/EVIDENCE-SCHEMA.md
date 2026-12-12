# Evidence-Manifest-Schema (Draw-Guard)

Der Draw-Guard löscht einen Freeze-Blocker nur durch einen gehashten
Nachweis, der an die SHA-256 des **aktuellen** Freeze-Manifests gebunden
ist. Wahrheitswerte (`true`) löschen nichts — weder als State-Dict noch
als Eintrag im Evidence-Manifest (harter Stopp, `BOOLEAN_STATE_REJECTED`
bzw. `EVIDENCE_BOOLEAN_ONLY`).

## Dateien

Alle Nachweise liegen als JSON-Dateien unterhalb eines Evidence-Roots
(Verzeichnis des Evidence-Manifests). Pfade im Manifest sind relativ zu
diesem Root; absolute Pfade, `..` und Symlinks aus dem Root heraus werden
abgelehnt. Jede Blocker-Datei muss verschieden sein (Pfad und Inhalt).

### Evidence-Datei (`DRAW_EVIDENCE_V1`, exakt diese Schlüssel, `expires_at` optional)

| Feld | Regel |
|---|---|
| `schema` | exakt `DRAW_EVIDENCE_V1` |
| `blocker` | exakt der Blocker, für den die Datei steht |
| `verdict` | Allowlist je Blocker (s. u.), kein Freitext |
| `freeze_manifest_sha256` | SHA-256 der Dateibytes des aktuellen Freeze-Manifests |
| `issued_at` | ISO-8601 mit Zeitzone, nicht in der Zukunft (>5 min Toleranz), nicht älter als `max_age_days` (Default 30), nicht nach `created_at` des Manifests |
| `issuer` | nicht leer; muss mit dem Manifest-Eintrag übereinstimmen |
| `expires_at` | optional; wenn vorhanden und erreicht → Blocker offen |
| `details` | blockerspezifisch (s. u.), nicht leer |

Platzhalter-/Synthetik-Marker (`synthetic`, `placeholder`, `platzhalter`,
`example`, `beispiel`, `todo`, `tbd`, `dummy`, `fake`, `lorem`, `xxx`,
`<`, `>`, `details.synthetic: true`, Null-Hashes) führen zum Stopp.

### Evidence-Manifest (`DRAW_EVIDENCE_MANIFEST_V1`, exakt diese Schlüssel)

```json
{
  "schema": "DRAW_EVIDENCE_MANIFEST_V1",
  "freeze_manifest_sha256": "<sha256 des Freeze-Manifests>",
  "created_at": "2026-12-12T11:00:00Z",
  "evidence": {
    "<blocker>": {
      "path": "evidence/<blocker>.json",
      "sha256": "<sha256 der Evidence-Dateibytes>",
      "freeze_manifest_sha256": "<wie oben>",
      "issued_at": "2026-12-12T10:00:00Z",
      "issuer": "<wie in der Evidence-Datei>",
      "verdict": "<Allowlist-Wert>"
    }
  }
}
```

`evidence` muss exakt die sechs Blocker enthalten (keine fehlenden,
keine zusätzlichen). Der Guard rechnet jede SHA-256 aus den Dateibytes
nach und gleicht Aussteller/Zeitstempel/Verdikt/Bindung zwischen
Manifest-Eintrag und Evidence-Datei ab. `build_evidence_manifest()` in
`draw_guard.py` baut das Manifest aus vorhandenen Evidence-Dateien
(Hashes aus Bytes, Metadaten aus den Dokumenten); der Guard prüft
danach trotzdem unabhängig alles nach.

## Blocker, Verdikte, Pflicht-Details

| Blocker | Verdikt | Pflicht in `details` |
|---|---|---|
| `owner_pilot_fresh_acceptance` | `ACCEPTED` | `scope` (nicht leer), `production_release: false`, `calibration_claim: false` |
| `tasks_attested` | `ATTESTED` | `tasks_sha256` (hex64), `task_counts` (Objekt positiver ints) |
| `registry_recount_hashed` | `RECOUNT_HASHED` | `registry_sha256` (hex64), `pool_counts` exakt `{tam, chulane}` positiver ints |
| `anchor_criteria_hashed` | `HASHED` | `anchor_criteria_sha256` (hex64) |
| `external_audit_phase_a_pass` | `PASS` | `report_sha256` (hex64), `phase: "A"`, `auditor` (nicht leer) |
| `freeze_manifest_sha_recorded_externally` | `RECORDED_EXTERNALLY` | `external_location` (nicht leer), `recorded_sha256` = Freeze-Manifest-SHA |

Optional in `details`: `subject_path` (relativ zum Evidence-Root) — wenn
angegeben, muss die Datei existieren und ihre SHA-256 muss dem
Subjekt-Hash (`tasks_sha256`/`registry_sha256`/`anchor_criteria_sha256`/
`report_sha256`) entsprechen.

Unabhängigkeit: Der Aussteller des externen Audits darf weder der Owner
noch der Tasks-Attestor sein (`EVIDENCE_AUDIT_NOT_INDEPENDENT`).

Freeze-Manifest: muss JSON-Objekt mit `schema` sein; `sample_state`
darf nur `NOT_DRAWN` (oder fehlen) sein, `seed_read: true` blockiert.
Jede Änderung am Freeze-Manifest ändert seine SHA und macht alle
gebundenen Nachweise ungültig — das ist gewollt.

## Aufruf

```sh
python3 freeze_pipeline.py --draw-guard evidence-manifest.json \
    --freeze-manifest freeze-manifest.json [--max-age-days 30]
# Exit 0 = alle Nachweise verifiziert; Exit 2 = Blocker offen.
# Die Pipeline zieht selbst nie; es gibt keine Draw-Funktion und keinen Seed.
```

## Ehrliche Grenze

Der Guard verifiziert Form, Integrität (SHA-256 über Dateibytes),
Bindung ans Freeze-Manifest, Frische und interne Konsistenz. Er kann
nicht verifizieren, dass eine Aussteller-Angabe in der realen Welt wahr
ist (z. B. dass die externe Aufzeichnung wirklich stattfand). Wer
Evidence-Dateien schreiben kann, kann formal gültige Nachweise
fabrizieren; Gegengewichte sind das externe Audit und die extern
aufgezeichnete Freeze-Manifest-SHA — deshalb sind beide selbst Blocker.

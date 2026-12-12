# Fortschritts-Ledger — Anleitung (57 Zeilen)

Datei: `fortschritts-ledger-57.csv` — exakt 57 Datenzeilen (Seq 1–57 in
Queue-Reihenfolge aus `../01-dispatch/dispatch-queue-57.json`), alle initial
`NOT_DISPATCHED`, ohne Karten, Pakete oder Scores. Audit-/Adjudikations-
Sitzungen werden als Zusatzzeilen unterhalb der 57 angehängt (Seq
`AUDIT-*`/`ADJ-*`), nie in die 57 eingemischt.

## Spalten

`seq, wave, session_key, stage, deck, kind, slot, family, n_items,
depends_on, status, packet_id, packet_sha256, dispatched_utc, returned_utc,
raw_return_sha256, validator_result, lock_utc, checkpoint_id, notes`

## Status-Werte (nur diese)

`NOT_DISPATCHED → DISPATCHED → RETURNED → VALIDATED_PASS | VALIDATED_REJECT |
LEAKAGE_STOP → LOCKED` (Hauptlauf-Sitzungen nach Sperre). G_hol/Retest enden
bei `VALIDATED_PASS` bzw. `LOCKED`, sobald ihre Rohdateien in die
Stage-Sperre eingehen. Kein Status wird zurückgesetzt; Korrekturen nur über
`notes` mit UTC-Zeitstempel, nie durch Überschreiben von Hashes/Zeiten.

## Fortschreibung = Checkpoint nach jeder Sitzung

1. Bei Dispatch: `packet_id`, `packet_sha256`, `dispatched_utc` (echt, UTC),
   Status `DISPATCHED`. Vorher Abhängigkeiten prüfen (G_hol-Sperre,
   Retest-24h, Stage-Gate) — unerfüllte Abhängigkeit heißt: kein Dispatch,
   Zeile bleibt `NOT_DISPATCHED`, Grund in `notes`.
2. Bei Rückgabe: Rohdatei unverändert sichern, `raw_return_sha256`,
   `returned_utc`, Status `RETURNED` (bzw. `LEAKAGE_STOP` bei
   Isolation-Breach).
3. Nach Validator: `validator_result` = `PASS` oder `REJECT: <Gründe>`,
   Status entsprechend. Warnungen (`FAMILY_EVIDENCE_MISSING`,
   `EDGES_SCHEMA_OPEN`) wörtlich in `notes`.
4. `checkpoint_id` vergeben und Ledger sichern, **bevor** die nächste
   Sitzung desselben Slots dispatcht wird.
5. Hauptlauf-Sperre je Slot/Deck/Stage: `lock_utc` in allen betroffenen
   Hauptlauf-Zeilen setzen, Status `LOCKED`; erst danach ist die
   G_hol-Zeile dispatchbar. Retest-Frühestzeit = max(Hauptlauf-/G_hol-Ende
   beider Decks desselben Slots) + 24 h, in der Retest-Zeile unter `notes`
   festhalten und dem Validator als `--retest-not-before-utc` übergeben.

Fortschritt jederzeit ablesbar: Zählung je Status/Welle/Slot aus dem Ledger,
ohne Rückgriff auf Chat-Verläufe. Bei Quota-/Sitzungsabbruch ist der letzte
Checkpoint der verbindliche Stand.

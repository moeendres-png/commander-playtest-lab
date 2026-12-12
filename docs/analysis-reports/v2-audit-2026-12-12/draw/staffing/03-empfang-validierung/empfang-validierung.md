# Empfang und Validierung der Rückgaben (Envelope, strikter Validator)

## Rückgabeform: genau 1 Datei je Sitzung

Jede Sitzung gibt genau ein JSON-Objekt zurück (Envelope), als eine Datei
`<session_key>.return.json`:

```json
{
  "provenance": {
    "session_key": "...", "session_id": "...", "rater_id": "A|B|C",
    "family": "Anthropic|OpenAI|Google",
    "packet_id": "...", "packet_sha256": "<64-hex>",
    "model_name_as_displayed": "...|unknown",
    "model_version_as_displayed": "...|unknown",
    "effort_as_displayed": "...|unknown",
    "memory_mode": "fresh_subagent|temporary_chat|memory_off|unknown",
    "started_utc": "<ISO-8601 UTC>", "ended_utc": "<ISO-8601 UTC>",
    "isolation_attested": true, "isolation_breach": false,
    "breach_note": null, "web_used": false
  },
  "rows": [ "... exakt N Zeilen nach Rückgabeformat im Paket ..." ]
}
```

Formales Schema: `envelope.schema.json`. Zeilenformate je Art stehen im
Paket (Basis: `bewertungsmodell-v2-preflight-2026-12-12/04-return-format/`):
cards/retest = Kartenbewertung, pairs, mechanics, ghol (nur Gesamturteil,
keine Komponenten). **Offene Lücke, ehrlich:** Für `edges` (nur Chulane-
Pilot, 3 Sitzungen) liegt in der Basis kein Zeilenformat vor; das Format
muss vor dem Pilot-Dispatch eingefroren werden. Der Validator prüft für
edges bis dahin nur Envelope/Provenienz/Zeilenzahl/`task_id`-Präsenz und
meldet das als `EDGES_SCHEMA_OPEN` — ein edges-PASS ist damit kein
vollständiges Format-PASS.

## Empfang (Koordinator, nach jeder Sitzung = Checkpoint)

1. Roh-Rückgabe **unverändert** sichern, nie überschreiben, nie reparieren,
   keine stillen Typkonversionen. SHA-256 bilden, Empfangszeit (UTC, echt)
   und Hash ins Ledger.
2. Liefert ein Chat statt der Envelope zwei Blöcke (JSONL + Provenienz-JSON,
   Altformat der Preflight-Prompts) oder Fließtext um das JSON, wird der
   Rohtext unverändert gehasht gesichert und **mechanisch** in die Envelope
   überführt (nur Einwickeln, keine inhaltliche Änderung); beide Hashes und
   der Vorgang kommen ins Ledger (`notes`). Inhaltliche Reparaturen
   (fehlende Felder ergänzen, Werte korrigieren, Zeilen streichen) sind
   verboten.
3. Validator laufen lassen:
   `validate_return.py --queue ../01-dispatch/dispatch-queue-57.json
   --session-key <key> --packet-sha256 <sha> --file <return.json>`
   plus bei G_hol `--main-lock-utc <Sperrzeit>` und bei Retest
   `--retest-not-before-utc <frühester Start>`.
4. Ergebnis ins Ledger (`validator_result`), `checkpoint_id` vergeben,
   erst dann nächste Sitzung desselben Slots dispatchen.

## Was der strikte Validator prüft (alles hart, kein Ermessen)

- Envelope: exakt die Felder `provenance` + `rows`; Provenienz exakt die
  16 Felder oben, keine zusätzlichen/fehlenden.
- Bindung an die Queue: `session_key`, `rater_id` = Slot, `family`,
  Zeilenzahl = `n_items`; `packet_sha256` = übergebene Paket-SHA (64-hex).
- Isolation: `isolation_attested: true`, `web_used: false`;
  `isolation_breach: true` ⇒ `rows` leer und `breach_note` nicht leer
  (Leakage-Fall, zählt gegen die Gates, kein Ersatz-Dispatch an denselben
  Slot mit denselben Karten); `false` ⇒ `breach_note: null`.
- Zeiten: echte ISO-8601-UTC-Zeiten, `ended_utc >= started_utc`; G_hol-Start
  nicht vor Hauptlauf-Sperre; Retest-Start nicht vor der 24-h-Grenze.
  Datei-mtimes zählen nie als Sitzungszeiten.
- Modell/Effort: Strings; `unknown` ist zulässig und ehrlich, erfundene
  Angaben sind ein Provenienz-Fehler (manuell/adjudikativ zu ahnden, der
  Validator kann Anzeige-Wahrheit nicht beweisen). `memory_mode` muss zur
  Familie passen: A = `fresh_subagent`, B/C = `temporary_chat` oder
  `memory_off`; `unknown` bei B/C ⇒ Familie zählt nicht für G1 (Validator
  meldet `FAMILY_EVIDENCE_MISSING`, kein stilles PASS).
- Zeilen: exakte Feldmengen je Art, keine Zusatz-/Fehlfelder; cards:
  Status-Enum, Score-Bereiche und 5er-Schritte, HOLD ⇒ Score-Felder `null`,
  Claim-Formen exakt (Span ≥ 8 Zeichen), TAM `risk`/`table_sensitivity`
  `null`, Chulane-Objekte; pairs: Choice-Enum, `CONTEXT` mit Bedingung in
  `reason`; mechanics: `ANSWER|HOLD`, HOLD ⇒ `answer: null`; ghol: nur
  `{oracle_id, holistic, primary_role, reason, confidence, uncertainty}`,
  keine Komponenten/Teilwerte. Zahlen als Zahlen, nicht als Strings.

## REJECT-Verfahren

- REJECT = Rückgabe zählt nicht als valide Sitzung; Rohdatei und Gründe
  bleiben gesichert und im Ledger sichtbar. Keine Reparatur durch den
  Koordinator, keine Rückfrage an dieselbe Sitzung mit Korrekturhinweisen
  (das wäre Feedback an den Rater).
- Ob eine fehlerhafte Sitzung mit **neuem** Paket/frischer Sitzung wiederholt
  werden darf, entscheidet die Gate-/Freeze-Regel, nicht der Koordinator
  ad hoc; bei Isolation-Breach ist Wiederholung mit denselben Karten an
  denselben Slot ausgeschlossen. Jeder Wiederholungs-Dispatch bekommt eine
  neue `session_id` und einen eigenen Ledger-Vermerk; die ursprüngliche
  Zeile wird nicht überschrieben.
- Semantische Fehler (falsche Regelanwendung bei formal gültiger Zeile)
  sind kein Validator-REJECT, sondern Adjudikations-Sache
  (`adjudikation-audit-trennung.md`).

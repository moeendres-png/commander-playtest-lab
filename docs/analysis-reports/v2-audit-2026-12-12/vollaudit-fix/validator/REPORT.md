# Lane A — Validator-Fixes F01–F14 (Vollaudit 2026-12-12)

**Kein Draw, keine Scoreänderung, kein Seed gelesen.** Gearbeitet wurde
nur in `v2-vollaudit-fix-2026-12-12/validator/` (Kopien). Basis:
`v2-draw-2026-12-12/tech/` (Validator identisch zu
`v2-freeze-2026-12-12/validator/tech`, Pipeline neuerer Stand mit
Draw-Guard/Portabilität). Originale unverändert (SHA-256 aller 7
Basis-Module nach der Arbeit erneut verifiziert, 7/7 OK).

## Fail-before / Pass-after (eigene Reproduktion)

`repro_adversarial.py` (portabel, synthetisch, keine Workspace-Pfade)
bildet die Audit-Probes F01–F14 plus Positivkontrolle nach; der
Angreifer berechnet alle selbstreferenziellen Hashes neu.

| Lauf | Ergebnis |
|---|---|
| Vor Fix (`repro-before.log`) | 15 Probes, **14 unerwartete Akzeptanzen**, Kontrolle ok, Exit 1 |
| Nach Fix (`repro-after.log`) | 15 Probes, **0 unerwartete Akzeptanzen**, Kontrolle ok, Exit 0 |
| Aus entpacktem ZIP, leeres HOME, kein PYTHONPATH (`repro-portable.log`) | Exit 0, 0 unerwartete Akzeptanzen |

## Fixes je Befund

| ID | Fix | Wo |
|---|---|---|
| F01 | Card-Source-Faces exakt aus Facts abgeleitet (face_id + Feld-Gleichheit), Guide-Source = Paket-Guide, keine Card-Source ausserhalb `cards[]`; extern registrierte `expected_oracle_digests`/`expected_source_sha256` (API + CLI-Flags) gegen Registry-Receipt | `validator/validate_v2.py` |
| F02 | Äussere = innere Facts-Oracle-ID zwingend (`FACTS_ORACLE_ID_MISMATCH`) | `validate_v2.py:check_card_facts` |
| F03 | Blind-Allowlist für Facts (nur objektive Kartendaten) + rekursiver Verbot-Scan (previous_score, Preis, Usage, Simulation, Owner, Wave …) über Sources/Cards; unbekannte Facts-Keys abgelehnt | `validate_v2.py` |
| F04/F05 | `packet_sha256` Pflicht + Korrektheit (kanonischer Digest); `packet_bytes_sha256` bindet Dateibytes | `freeze_pipeline.py:validate_envelope` |
| F06 | Stage/Session strikt: `session_key` eine der exakt 57 Sitzungen, alle Envelope-Felder feldgenau gleich, Item-Anzahl = `n_items`, Envelope-Feld-Allowlist | `freeze_pipeline.py` |
| F07 | `verify_session_plan` feldgenauer Inhaltsvergleich aller 57 (kind/n_items/Deps/Familie/Flags), kein `assert` (wirkt unter `python -O`, per Subprozess-Test belegt), liefert `content_sha256` = `0f29ea58e3cadba80dbd1f2207b27630e07eefb831e51d8dfb3473b9d0bf4f9d` | `freeze_pipeline.py` |
| F08/F09 | G_hol: Erwartungsmenge nicht leer/UUID/`expected_n` (6/24), `reason`/`uncertainty` echte Strings statt `str(None)`, null nur mit Grund+Uncertainty, Fake-ID abgelehnt | `freeze_pipeline.py:validate_ghol_rows` |
| F10 | Attestierung extern gebunden (`expected_attestation_sha256` Pflicht, sonst fail closed; optional Attest-Bytes; Null-Hash/Platzhalter abgelehnt); Mechanics/Edges nichtleere typed `expected` gegen gültige `answer_spec`; Paare `a_side` A/B/C identisch L/R, `strict_dominance` echter Bool | `freeze_pipeline.py:validate_tasks_key` |
| F11 | Task-IDs + normalisierte Fragen global eindeutig über Decks/Stages/Kinds — keine Aufgabe doppelt Preflight+Pilot | `validate_tasks_key` |
| F12 | Registry: Zeilen-Allowlist exakt 6 Felder (versteckte Scores = Fehler), UUID, echte Bools, Enums, Ausschluss-Konsistenz, Duplikate je Deck; Vollständigkeit nur mit externem Ledger `expected_ids_by_deck`, sonst `REGISTRY_LEDGER_UNBOUND` + Mindestmenge nicht erfüllt | `freeze_pipeline.py:registry_recount` |
| F13 | Nur Registry-Familien zählen; erfundene Familien = 0 | `validator/evaluate_v2.py:normalize_family` |
| F14 | Provider/Modell-Konflikt (OpenAI + „Claude X") = unbekannt/STOP statt Modellfamilie; keine Unabhängigkeit aus Textlabels | `evaluate_v2.py` |

Validator-Pins in `freeze_pipeline.py` bewusst auf den gefixten Stand
aktualisiert (`validate_v2.py` 28c6f12c…, `evaluate_v2.py` e5cff61d…,
`v2core.py` unverändert a99a9510…).

## Tests (tatsächlich ausgeführt)

| Suite | Ergebnis |
|---|---|
| Bestand vor Fix (Kopien) | 123/123 OK |
| Bestand nach Fix | 123/123 OK (2 Fixture-/Erwartungs-Anpassungen, beide Verschärfungen: Retest-Paket ohne fremde Card-Sources; Fremd-Claim dort jetzt `UNKNOWN_SOURCE` statt `CLAIM_CARD_MISMATCH`) |
| Neu `tests/test_vollaudit_f01_f14.py` | 51 Negativ-/Kontrolltests, alle OK |
| Gesamt `python3 -m unittest discover -s tests` | **174/174 OK** |
| Gesamt aus entpacktem ZIP (leeres HOME, kein PYTHONPATH) | **174/174 OK** (`tests-portable.log`) |
| `freeze_pipeline.py --self-test` (auch portabel) | OK, `NOT_DRAWN` (`selftest-portable.log`) |
| `MANIFEST.sha256` im entpackten ZIP | alle Einträge OK |

## Reproduktion

ZIP entpacken, dann ohne Workspace-Pfade/PYTHONPATH:

```
python3 repro_adversarial.py            # Exit 0 = F01-F14 alle abgelehnt
python3 -m unittest discover -s tests   # 174 Tests
python3 freeze_pipeline.py --self-test
sha256sum -c MANIFEST.sha256
```

## Grenzen / Restbindung (ehrlich)

- Interne Konsistenz beweist keine Provenienz: Wer Facts+Source+alle
  Hashes konsistent fälscht, wird nur über die extern registrierten
  Digests (`expected_oracle_digests`, `expected_source_sha256`,
  Attest-Hash, Ledger-IDs, Packet-Hash aus dem Coordinator-Receipt)
  gefangen. Diese Werte müssen aus Registry/Freeze-Receipt kommen,
  nie aus dem geprüften Paket — die APIs erzwingen das Vorhandensein
  (fail closed), nicht die Herkunft des Aufrufers.
- Task-Pakete (pairs/mechanics/edges) tragen keine `cards[]`; ihre
  Card-Sources sind feld-allowlisted, aber nur über
  `expected_source_sha256` extern bindbar.
- `family_evidence` bleibt ein Textfeld des Evaluators; echte
  Rater-Unabhängigkeit ist Nachweis-Sache (Draw-Guard/Receipts),
  nicht aus Labels ableitbar.
- F15–F20/H01/D01 sind nicht Lane A; hier nichts davon als erledigt
  behauptet. Kein Phase-A-PASS, keine Freigabe.

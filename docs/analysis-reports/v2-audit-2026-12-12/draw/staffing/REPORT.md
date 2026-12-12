# REPORT — Lane STAFFING: modellübergreifende Durchführung (57 Sitzungen)

Stand 2026-12-12. **Nur Organisation:** keine Stichprobe gezogen, kein Seed
gelesen/erzeugt, keine Kartenpakete mit echten Pilotkarten, keine Scores,
kein Rater kontaktiert, kein Dispatch. Geschrieben wurde ausschließlich
unter `~/workspace/projects/v2-draw-2026-12-12/staffing/`.
Basis (nur gelesen): `v2-freeze-2026-12-12/freeze/`
(`01-session-plan-57.json`, `03-staffing-cross-model.md`,
`04-pilot-frisch-grenze.md`) und
`bewertungsmodell-v2-preflight-2026-12-12/` (Guides/Prompts/Rückgabeformat).

Rahmen (akzeptiert): pilot-frisch, rater-blind, diagnostischer Pilot ohne
Human-Holdout, **keine Produktion, keine Kalibrierung**; G12
`NOT_ESTABLISHED`. Erlaubter Claim-Wortlaut laut Freeze:
„Pilot-V3 ist eine Reliabilitäts-Diagnostik auf pilot-frischen,
wellen-exponierten Karten, rater-blind zu Wellenwerten."

## Besetzung und Ablauf (verifiziert nachgerechnet)

A = Claude/Anthropic, B = ChatGPT/OpenAI, C = Gemini/Google, je **19/57**
(Preflight 8 + Pilot 11; TAM-Pilot 15, Chulane-Pilot 18). Queue und Ledger
wurden maschinell aus dem Sitzungsplan erzeugt und gegengeprüft
(57 eindeutige Session-Keys, 19 je Slot, Wellen 18/6/21/6/6).

| Welle | Inhalt | Sitzungen | Owner (B+C) |
|---|---|---:|---:|
| 1 | Preflight Hauptlauf (cards/mechanics/pairs, beide Decks) | 18 | 12 |
| 2 | Preflight G_hol, separat blind, erst nach Hauptlauf-Sperre | 6 | 4 |
| — | Preflight-Auswertung; Pilot nur bei Pass + unverändertem Freeze | 0 | 0 |
| 3 | Pilot Hauptlauf (TAM 9, Chulane 12 inkl. edges) | 21 | 14 |
| 4 | Pilot G_hol, erst nach Hauptlauf-Sperre | 6 | 4 |
| 5 | Pilot Retest, ≥ 24 h nach Hauptlauf+G_hol-Ende beider Decks/Slot | 6 | 4 |

## Was im Paket liegt

- `01-dispatch/` — je Familie ein Dispatch-Dokument mit **vollständigen,
  eigenständigen Sitzungs-Prompts** (Hauptlauf + G_hol; Retest = Hauptlauf-
  Prompt, frischer Kontext): frischer/temporärer Chat, Memory aus, genau ein
  Paket, Isolation-STOPP mit leerer Rückgabe, Provenienz
  session/rater/family/Modell/Effort nur wie angezeigt sonst `unknown`,
  echte UTC-Zeiten, Envelope-Rückgabeformat. Dazu
  `dispatch-queue-57.json` (Seq/Welle/Abhängigkeiten, ohne Karten),
  `reihenfolge-abhaengigkeiten.md` (Sperren, 24-h-Regel, Checkpoint nach
  jeder Sitzung) und `fill_prompt.py` (füllt Platzhalter aus der Queue,
  verweigert unbekannte Keys/Hashes; synthetisch getestet).
- `02-durchfuehrbarkeit/` — ehrliche Durchführbarkeit je Familie mit
  Handgriff-Zählung und Owner-Option A/B mit Empfehlung.
- `03-empfang-validierung/` — Empfangsverfahren (Rohdatei unverändert,
  Hash, mechanisches Einwickeln nur ohne Inhaltsänderung, REJECT ohne
  Reparatur), `envelope.schema.json`, strikter Validator
  `validate_return.py` (Queue-Bindung, Isolation, G_hol-Sperre,
  Retest-24h, exakte Zeilenfelder je Art; **Self-Test 10/10 synthetisch**),
  Adjudikations-/Audit-Trennung (keine Familie auditiert eigene Antworten
  allein; Matrix Erst-/Zweitprüfer; Koordinator nie allein auf Slot A).
- `04-ledger/` — Fortschritts-Ledger-Vorlage mit exakt **57 Zeilen** (alle
  `NOT_DISPATCHED`) plus Anleitung (Statusmodell, Checkpoint-Pflicht).
- `MANIFEST.sha256` über alle Paketdateien außer Manifest und ZIP;
  `staffing-paket-2026-12-12.zip` enthält das vollständige Paket inkl.
  aller Prompts.

## Handgriffe Owner (ehrlich gezählt)

- Slot A (Claude, 19 Sitzungen): **0** — Muse dispatcht isolierte
  Subagenten, empfängt, validiert, checkpointet.
- Slots B+C (ChatGPT/Gemini, 19+19 = **38 Sitzungen**): Muse kann diese
  Sitzungen nicht selbst starten; Owner sendet jede einzeln.
  Je Sitzung 5 Handgriffe (temporären Chat öffnen/Memory aus/Modell wählen,
  kopierfertigen Prompt einfügen, genau 1 Paketdatei anhängen, senden,
  Rückgabe als 1 Datei zurückgeben) = **190 Handgriffe, 76 Übertragungen**.
  Davon Preflight 16 Sitzungen; Pilot 22 nur nach Preflight-Pass, Retest
  (4) frühestens am Folgetag.
- Zusätzlich außerhalb der 38: externe Audit-/Adjudikations-Sitzungen für
  markierte Zeilen (Anzahl erst nach Rückgaben feststellbar) — nicht
  versteckt, gebündelt je Deck/Familie zu minimieren.

## Grenzen und offene Punkte

1. **Claude-Isolation attestiert, nicht erzwungen** (Standing-Context,
   Toolzugriff der Subagenten); Koordinator und Slot A sind dieselbe
   Familie — G1 braucht die externen Familien mit Temporary-Chat-/
   Memory-aus-Attest, sonst zählt die Familie nicht (Validator warnt
   `FAMILY_EVIDENCE_MISSING` statt still zu bestehen).
2. **Option A (modellübergreifend, 38 Owner-Sitzungen) ist die
   Empfehlung.** Einfamilig (alles Claude, 0 Handgriffe) erfüllt G1 per
   Konstruktion nicht und verbraucht trotzdem die Stichprobe — nur mit
   ausdrücklichem Owner-Entscheid als gedeckelte Intra-Familien-Diagnostik,
   sonst lieber verschieben. Gespiegelt zweifamilig (29 Owner-Sitzungen)
   ist der Freeze-Fallback, falls nur Gemini fehlt.
3. **`edges`-Zeilenformat fehlt in der Basis** (3 Chulane-Pilot-Sitzungen):
   vor Pilot-Dispatch einzufrieren; Validator meldet `EDGES_SCHEMA_OPEN`
   und prüft bis dahin nur Envelope/Provenienz/Zeilenzahl/`task_id`.
4. Modell-/Effort-Anzeige und Memory-Einstellung können vom Validator nicht
   bewiesen, nur attestiert und auf Konsistenz geprüft werden.
5. Draw-Guard-Blocker des Freeze (u. a. Tasks-Attestierung, Registry,
   externes Audit Phase A) sind durch dieses Paket nicht erledigt; es
   organisiert nur die Durchführung, sobald Ziehung und Pakete vorliegen.

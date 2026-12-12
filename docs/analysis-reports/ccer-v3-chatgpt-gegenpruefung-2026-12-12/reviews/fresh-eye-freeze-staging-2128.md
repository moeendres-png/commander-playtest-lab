# Fresh-Eye adversarial Review — Freeze-Staging v2 (2026-12-12 21:28 CET)

Geprüft: `freeze-pr-staging-v2/repo-tree/` (37 Dateien), `paths.nul`,
`dateiliste-und-mapping.md`, `pr-body-entwurf.md`, `README.md`.
Maßstab: Hans-Scope neu — Brackets Fokus B3/B4/B5, B5 ausdrücklich,
Bracket 2 depriorisiert/raus aus Pilot, keine Poolung, UNKNOWN ehrlich,
Produktion BLOCKED, keine Scorekorrekturen/Gate-Senkung, keine sensiblen
Daten/Collection-Namen, keine Modell-/Agentennamen in PR-Texten.
Kein Push ausgeführt.

## Verdict: FAIL (nicht push-/mergefertig unter neuem Scope)

Code/Tests/Staging-Mechanik sind sauber; der Scope ist es nicht. Das
Staging friert einen reinen Bracket-3-Piloten ein und bildet den neuen
B3/B4/B5-Fokus nirgends als Design ab.

## P1

- **P1-1 Neuer Bracket-Scope nicht umgesetzt (B4/B5 fehlen, B2 nicht
  ausgeschlossen).** Freeze v3 §3.1/§3.3: Pilot „ausschließlich …
  Bracket 3", Zielkontext `bracket = 3`, „Nur Bracket 3".
  `b3-tooling/sampler.py:201-202` erzwingt hart `bracket == "B3"`
  (HOLD sonst); einziger Bracket-4-Treffer im Code ist ein Negativtest
  (`test_b3_tooling.py:848`). Bracket 5 kommt nur als Crosswalk-Zählung
  vor (`phase-b-b0-rest-229-230-crosswalk.md:35,94-95,117`) und als
  Insuffizienz-Notiz „TAM B5 EDHREC N = 10" (`phase-b-u-pipeline-final.md:239`)
  — kein B4-/B5-Design, keine Power, keine Gates, keine ehrliche
  UNKNOWN-Disposition je Bracket. Bracket 2 ist nirgends ausdrücklich
  aus dem Piloten ausgeschlossen; der Crosswalk führt weiter die
  „Union B2–B5" (380 distinkt) als Größe. Der Validator lässt generisch
  Bracket 1–5 zu (`ccer_validator.py:441,472,498`), der Sampler nur B3 —
  Scope-Enforcement widersprüchlich. Fix: v4-Amendment/Vollversion mit
  B3/B4/B5 je eigenem Kontext (keine Poolung), B2 explizit raus,
  B5-Datenlage ehrlich UNKNOWN/INSUFFICIENT wo N zu klein, Sampler/
  Validator/Tests darauf; oder Hans entscheidet ausdrücklich, dass
  dieser PR nur den B3-Stand archiviert — dann muss der PR-Text das
  sagen statt „Freeze-Kandidat" ohne Bracket-Scope.
- **P1-2 PR-Body verschweigt den Scope-Konflikt und die offenen B1-P1.**
  `pr-body-entwurf.md` nennt weder Brackets (B3/B4/B5/B2) noch, dass
  `review-b1-v3.md` FAIL ist und seine 2 P1 nur in einem nicht
  aktivierten v4-Amendment-Entwurf dispositioniert sind
  (`delta-review.md`: „B1-P1 nur als v4-Amendment-Entwurf
  dispositioniert, NICHT aktiviert"). „Kein Merge ohne Fresh-Eye ohne
  offene P1" im selben Text ist damit selbstwidersprüchlich, wenn
  dieser PR gemergt werden soll. Fix: PR-Text nennt offene P1 +
  Bracket-Scope ehrlich; Merge eines BLOCKED-Kandidaten nur mit
  ausdrücklicher Kennzeichnung als nicht aktivierter Stand.

## P2

- **P2-1 Superseded-Dateien ohne Banner im eigenen Kopf.**
  `phase-b-pilot-final.md` heißt weiter „Pilot Finalwahl" mit alten
  Design-B-Umfängen (48/24/≥48, Triaden-Gate ≥44/48, 1.506 Einheiten);
  dass v3 §10.2 sie in Umfängen superseded, steht nur in v3, nicht in
  der Datei. Ebenso `phase-b-datenvertrag-final.md`: Freeze-ID
  `CPL-CCER-V3-HYBRID/2.0.0` und `q_P ≤ 0,5` (inkl. 0) gegen v3 3.0.0 /
  `q_P ∈ (0; 0,5]` (W11-Blocker) — kein Hinweis im Kopf. Wer die
  Dateien einzeln liest, liest den falschen Vertrag. Fix: Banner
  „superseded/Amendment offen, v3 gilt" in beiden Köpfen (neue
  Dateiversionen, Hashes/Mapping neu).
- **P2-2 Modell-/Agentennamen im PR-Inhalt.** PR-Body selbst ist sauber,
  aber die zu pushenden Dateien enthalten „ChatGPT-Finalwahl"
  (`phase-b-pilot-final.md:20`, `phase-b-u-pipeline-final.md:7`) und
  einen Branch mit Agentennamen (`phase-b-claim-check-2039.md:56`).
  Nach der Regel „keine Modell-/Agentennamen in PR-Texten" vor Push
  neutralisieren oder ausdrücklich freigeben lassen.
- **P2-3 Karten-Einzelnamen im Crosswalk.** Zwei konkrete Kartennamen
  mit Bracket-Zuordnung (`phase-b-b0-rest-229-230-crosswalk.md:94,117`).
  Herkunft (Signal-Union, nicht Sammlung) ist aus der Datei nicht
  belegt; vor Push Provenienz klären, sonst Namen durch Zähler ersetzen
  (Collection-Namen-Regel). Commander-Namen TAM/Chulane sind Scope und
  unbedenklich.
- **P2-4 Verweise auf nicht enthaltene Dateien.** Pilot/Datenvertrag
  verweisen auf `phase-b-pilot-vorregistrierung.md`, `phase-a-bericht.md`
  („in diesem Verzeichnis" — falsch, nicht im Staging),
  `datenvertrag-entwurf.md`, `phase-b-entscheidungsvorlage.md`,
  v1/v2-Freeze. Im Zielverzeichnis laufen diese Verweise ins Leere;
  als Historie/extern kennzeichnen.
- **P2-5 Namens-Kollision B2/B3/B4.** Freeze-Phasen B0–B4 und Brackets
  B2–B5 teilen dieselben Kürzel; nur `phase-b-pilot-final.md:15-16`
  warnt einmal. Unter neuem Bracket-Fokus ist das eine reale
  Verwechslungsquelle in PR-Titel („B0-B4"), Dateinamen und Gates.
  Fix: in PR-Text und Freeze-Kopf „Freeze B3 ≠ Bracket 3" explizit,
  Brackets durchgehend „Bracket 3/4/5" schreiben.

## P3

- **P3-1 Mapping-Summe falsch.** `dateiliste-und-mapping.md` Kopf:
  777.481 Bytes; tatsächliche Summe (37 Zeilen, alle SHA-256 verifiziert)
  = 777.593 Bytes (Differenz 112). Einzel-Hashes/Größen stimmen alle.
- **P3-2 PR-Body unvollständig.** Nennt B2 53/53, B3 60/60, B4 83/83,
  verschweigt phase-b-tests 82/82; „Gates NOT_RUN/CI-blockiert" ist
  doppeldeutig (NOT_RUN ≠ blockiert). Refs #2108/#2272, kein Closes,
  #2330-Dispositions-Hinweis: korrekt.
- **P3-3 Claim-Check-Dateien altern.** `phase-b-claim-check-2039.md`
  und `reviews-2026-12-12/claim-check-live-2026-12-12-2110.md` frieren
  PR-Stände von ~21:10 ein; vor Push frischer Claim-Check nötig
  (README sagt das korrekt).

## Verifiziert OK

- **Tests lokal ausgeführt** (TMPDIR=~/workspace/tmp/pytest-tmp,
  venv commander-lab): b2-validator **53 passed** (+95 Subtests),
  b3-tooling **60 passed**, b4-harness **83 passed**,
  phase-b-tests **82 passed** — exakt die erwarteten Zahlen, synthetisch.
  `__pycache__` aus den Läufen entfernt, Baum wieder 37 Dateien.
- **paths.nul vollständig:** 37 Pfade, NUL-delimitiert mit abschließendem
  NUL (3.199 Bytes), keine fehlenden/zusätzlichen/doppelten Pfade gegen
  repo-tree; alle Pfade nur unter
  `docs/analysis-reports/ccer-v3-phase-b-freeze-2026-12-12/`, nur neue
  Dateien, kein WS17/Workflow/pyproject/scripts-Anfassen.
- **Dateigrößen:** max. 67.889 Bytes (Methodenfreeze v3), alle 37
  < 128 KB API-Push-Limit, alle UTF-8-Text (push-files-tauglich).
- **Mapping:** 37/37 SHA-256 + Einzelgrößen stimmen (Summenfehler P3-1).
- **Secrets/PII-Scan:** keine Tokens/Keys/Passwörter/E-Mails/lokalen
  Pfade; `custodian_secret`/`seed_file` im Sampler sind Parameter-/
  Dateinamen, keine Werte. Repo-/Runner-Namen und „Hans" als
  Entscheider kommen vor (kein Secret, aber P2-2 beachten).
- **Ehrlichkeit im Bestand:** Produktion BLOCKED, Pilot NOT_RUN,
  Kalibrierung NOT_ESTABLISHED, UNKNOWN ≠ PASS, keine Poolung,
  keine Gate-Senkung/Scorekorrektur in v3/Pilot/Datenvertrag
  durchgehend so benannt; Δ-Kappe ±4 ehrlich als nie bindend offengelegt.

## Empfehlung

Nicht pushen. Erst P1-1 entscheiden (B3/B4/B5-Design als v4 oder
ausdrückliche B3-Archivierung mit ehrlichem PR-Text), P1-2/P2-1/P2-2
fixen, Mapping-Summe korrigieren, dann frischer Claim-Check + Hans-Go.

# V2 Freeze — Lane C (2026-12-12)

Status: **`NOT_DRAWN` — keine Ziehung, kein Dispatch, kein Seed gelesen,
keine Stichprobe verbraucht.** Entscheidungs-Freeze zu den 12 Punkten der
Pilot-V3-Checkliste; die Ziehung bleibt durch den Draw-Guard gesperrt,
bis die unten genannten externen Eingaben vorliegen.

Basis: `v2-gesamtbestand-audit-2026-12-12/` (inkl. `pilot-v3-prep/`,
`strict-pipeline.md`) + `bewertungsmodell-v2-preflight-2026-12-12/`;
V2-Vertrag/Tech wie dort referenziert (`bewertungsmodell-v2-2026-12-12/`,
hash-gebunden in `freeze-manifest.json`).

## Kernergebnisse

1. **57 statt 63 Sitzungen — verifiziert.** Preflight 24 (4 Arten × 3 Rater
   × 2 Decks) + Pilot 33 (TAM 3×5=15, Chulane 3×6=18; Edges nur Chulane)
   = **57**. Die 63 entstand aus der Pilot-Tabellenzeile „6 TAM / 7 Chulane
   je Rater", während die Artenlisten im selben Plan (und in
   `session-plan.json`, `04-pakete/README.md`) 5 bzw. 6 Arten führen:
   24+3·6+3·7=63 (falsch) vs. 24+3·5+3·6=57 (richtig). Enumeriert +
   maschinell nachgerechnet in `01-session-plan-57.json` /
   `pipeline/freeze_pipeline.py:verify_session_plan`. Betroffene Altstellen
   (nicht editiert, hier superseded): Plan-Tabelle §4, `session-plan.json`
   (`total_sessions: 63`, Pilot 39), Receipt-Template („63 Einträge"),
   Paket-README („63 Pakete"), alter Self-Test (assertet 63).
2. **12/12 Freeze-Punkte entscheidungsseitig geschlossen**
   (`02-freeze-decisions-12.md` + `.json`), davon 8 vollständig in Code/
   Regel umgesetzt; 4 brauchen noch eine externe Eingabe, die nicht
   erfunden werden darf (Owner-Akzeptanz Punkte 1+12, echte Tasks +
   Attestierung Punkt 8, Registry-/Pool-Daten Punkt 10). Der Draw-Guard
   (`pipeline/freeze_pipeline.py --draw-guard`) verweigert die Ziehung,
   solange ein Blocker offen ist.
3. **Ausführbare Pipeline getestet, nur synthetisch:**
   `pipeline/freeze_pipeline.py --self-test` grün (Sitzungsplan,
   Own-Card-Claim-Bindung, Modell-Bindung, Enum-Aliasse, 0-Zeilen,
   G_hol strikt, Tasks-Validator, Registry-Recount, Familien-Alias,
   Retest-24h, Draw-Guard). V2-Tech-Suite 51/51, Preflight-Self-Test ok.
   Details `TEST-REPORT.md`.
4. **Modellübergreifende Besetzung ohne Stichprobenverbrauch:**
   feste Slots A=Claude (Anthropic), B=ChatGPT (OpenAI), C=Gemini (Google)
   in beiden Decks → je Deck 3 Familien (G1 erfüllbar, Schwelle bleibt ≥2),
   je Familie exakt 19 der 57 Sitzungen. Plan, Reihenfolge, Audit-/
   Adjudikations-Trennung und Fallback in `03-staffing-cross-model.md`.
   Kein Rater wurde kontaktiert; die Besetzung ist reine Planung.
5. **Grenze „pilot-frisch" dokumentiert** (`04-pilot-frisch-grenze.md`):
   zulässig nur „pilot-frisch, wellen-exponiert, rater-blind zu
   Wellenwerten"; nie „unberührt/vertragsfrisch" ohne Owner-Entscheid.

## Dateien

| Datei | Inhalt |
|---|---|
| `01-session-plan-57.json` | 57 enumerierte Sitzungen + Nachrechnung |
| `02-freeze-decisions-12.md/.json` | 12 Punkte: Entscheidung, Umsetzung, Rest-Blocker |
| `03-staffing-cross-model.md` | Besetzung, Reihenfolge, Audit/Adjudikation, Fallback |
| `04-pilot-frisch-grenze.md` | Ehrlichkeitsgrenze + erlaubte/verbotene Claims |
| `05-evaluation-contract.frozen.json` | Schwellen unverändert, Familien/Kappen angepasst |
| `pipeline/freeze_pipeline.py` | Ausführbare Pipeline + synthetischer Self-Test |
| `TEST-REPORT.md` | Echte Testergebnisse dieser Lane |
| `freeze-manifest.json` | Hash-Bindung Basis + dieses Paket, Draw-Blocker-Status |
| `MANIFEST.sha256` | Hashes aller Paketdateien außer Manifest selbst |

## Was vor einer Ziehung noch fehlt (Draw-Guard-Blocker)

`owner_pilot_fresh_acceptance`, `tasks_attested`,
`registry_recount_hashed`, `anchor_criteria_hashed` (Kriterien hier
festgelegt, Hash extern festzuhalten), `external_audit_phase_a_pass`,
`freeze_manifest_sha_recorded_externally`. Erst danach Stage-1-Preflight
nach DRAW-SPEC; Pilot (Stage 2) erst nach Preflight-Auswertung bei
unverändertem Freeze — so bleibt die Pilot-Stichprobe bei Preflight-Fail
unverbraucht.

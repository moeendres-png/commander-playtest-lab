# Kontext- & Token-Ökonomie — Verfahren zu EFF-08–10

Refs #1972. Dieses Dokument beschreibt **Verfahren**, keine neuen Regeln:
`AGENTS.md` und `CLAUDE.md` bleiben die verbindlichen Policy-Texte und wurden
für dieses Paket **nicht verändert** (siehe „Offene Owner-Punkte"). Wo dieses
Dokument und die Policy-Texte auseinanderlaufen, gilt die Policy.

Die operative Linie (EFF-09) gilt für alle drei Teile: **Präzision bleibt,
Verschwendung fällt.** Präzise und nie zu verdichten sind exakte Commit-SHAs,
`file:line`-Koordinaten, Exit-Codes, explizite `PASS`/`FAIL`/`UNKNOWN`-Verdicts,
fehlschlagende Stack-Traces und Interface-Kontrakte. Verschwendung sind
narrative Prosa, die Diffs zusammenfasst, wiederholte Ganz-Datei-Lesungen,
Passing-Test-stdout und verlassene Chat-Pfade.

## EFF-08 — Präfix-stabile Prompt-Architektur

Jedes Orchestrator-Template und jeder Session-Header besteht aus zwei Blöcken,
in dieser Reihenfolge, durch Marker getrennt:

1. **Statischer Präfix** (`<!-- STATIC-PREFIX-BEGIN -->` bis
   `<!-- STATIC-PREFIX-END -->`): byte-identischer Kontext, über Sessions und
   Turns hinweg unverändert — Gates-Verweise, Invarianten, Repo-Map-Verweis,
   Read-only-Schemata. Der Präfix muss oberhalb der Caching-Mindestschwelle
   (1.024–2.048 Tokens) liegen, sobald er mit den realen Headern gefüllt wird.
2. **Volatiler State** (`<!-- VOLATILE-STATE-BEGIN -->` bis
   `<!-- VOLATILE-STATE-END -->`): Issue-Spec, Live-Claims, Diff, letzter
   Test-Output, Zeitstempel — strikt am Ende.

**Verboten im statischen Präfix:** `current_time` und jede andere Uhrzeit,
Zufalls-Run-IDs, die aktuelle Main-SHA, Live-Claims, Diffs, Test-Outputs und
sämtliche `{{…}}`-Platzhalter. Die Invariante ist per Test abgesichert
(`tests/unit/test_eff08_10_context.py`).

Gelieferte Templates:

- `docs/workflow/session_header_template.md` — Header für Arbeits-Sessions.
- `docs/workflow/orchestrator_template.md` — Header für Orchestrator-Prompts.

Anbieter-Notizen (aus dem Audit, unverändert zu prüfen, nicht als Regel):
Anthropic-Cache mit 5-Min.-TTL (Break-even ab dem ersten Folge-Turn) oder
1-Std.-TTL für lange Sessions; bei Gemini 2.5+ implizites Caching statt
explizitem; in Aider `--cache-prompts` aktivieren.

**Safeguard:** Nach Turn 2 muss der Cache-Read-Anteil der Session über 60 %
liegen (`cacheReadInputTokens` / `cached_content_token_count` in den Logs);
darunter gilt der Präfix als still gebrochen (Cache-Miss) und die Template-
Verwendung wird geprüft, nicht das Gate geschwächt.

**Messplan:** `cache_read / total_input_tokens` und gesamte Input-Tokens pro
gemergtem Issue loggen (Claude `/usage`, Gemini `usage_metadata`):
10 Baseline-Tasks gegen 10 umgeordnette Tasks.

## EFF-09 — Kontext-Diät

### Repo-Map (Maßnahme 1)

`docs/REPO_MAP.md` wird aus dem AST (Python: Top-Level-Klassen/-Funktionen,
`__all__` bevorzugt) plus einem Export-Regex für das Studio-JavaScript
generiert und ist hart auf **≤ 1.500 Tokens** gedeckelt (Schätzung Zeichen/4):

```bash
python scripts/generate_repo_map.py            # schreiben
python scripts/generate_repo_map.py --check    # veraltet/über Budget => Exit 1
```

Bei jedem Commit, der `src/` berührt, neu generieren. Agents springen über die
Map direkt zu begrenzten Zeilenbereichen, statt Dateien erneut ganz zu lesen.

### HANDOFF.json und Disk-Compaction (Maßnahme 2, Format-Teil)

Vor jeder Kompaktierung und vor jedem `/clear` schreibt der PreCompact-Schritt
den dauerhaften Task-State auf Disk — `base_sha`, Branch, berührte Dateien,
verifizierte Test-Kommandos **mit Zahlen**, offene Risiken, exakte nächste
Aktion:

```bash
python scripts/handoff_packet.py write-handoff \
    --test "python -m pytest -q tests/unit/test_x.py|12|0" \
    --risk "CI auf exaktem Head noch nicht gesehen" \
    --next-action "Branch pushen und PR öffnen"
python scripts/handoff_packet.py check HANDOFF.json --kind handoff
```

Schema: `docs/workflow/handoff.schema.json`, Beispiel:
`docs/workflow/handoff.example.json`. Disziplin dazu: `/clear` zwischen
unverbundenen Tasks; fokussiertes `/compact <focus>`, bevor Sessions über
~50k Tokens aufblähen. Die Verdrahtung als automatischer Hook in der lokalen
Tool-Konfiguration ist ein offener Owner-Punkt (unten).

### Such-Routing (Maßnahme 3)

Breite Codebase-Suchen laufen über Read-only-Subagents (nur Read/Grep/Glob,
leichtes Modell für mechanische Suche). Ihre Summaries sind auf ≤ 300 Tokens
strukturiert und tragen exakte `file:line`-Anker, damit der Writer die
Roh-Quellzeilen vor dem Editieren verifiziert; Such-Rauschen erreicht das
Fenster des Haupt-Writers nicht.

### Evidence Packets statt Schluss-Prosa (Maßnahme 4)

Jeder Schluss-Bericht ist ein kompaktes Evidence Packet
`{head_sha, delta_files, tests_run, tests_failed, gate_verdicts, findings[]}`
(JSON oder YAML-Frontmatter), kein narrativer Text:

```bash
python scripts/handoff_packet.py write-evidence --head-sha <40-hex> \
    --tests-run 12 --tests-failed 0 --file scripts/x.py \
    --gate quality=PASS --gate infrastructure=UNKNOWN
python scripts/handoff_packet.py check packet.json --kind evidence
```

Schema: `docs/workflow/evidence_packet.schema.json`, Beispiel:
`docs/workflow/evidence_packet.example.json`. Verdikte nur aus
`PASS | FAIL | UNKNOWN | NOT_RUN`.

**Messplan:** Gesamte Tokens (Input + Output) pro gemergtem Issue,
Kompaktierungen pro Issue und Post-Compaction-Rework-Vorfälle aufzeichnen:
15 Baseline-Issues gegen 15 Issues nach der Änderung.

## EFF-10 — Risiko-getriggertes Cross-Model-Review

Das Same-Model-Fresh-Context-Review bleibt Baseline-Gate (b). Zusätzlich —
nur für Hochrisiko-Pfade — läuft ein einläufiges, headless Cross-Model-Review
über `scripts/cross_review.py`:

| Risiko-Klasse | Pfade (Muster im Skript: `HIGH_RISK_PATTERNS`) |
|---|---|
| `bridge` | `engine-bridge/`, Rules-/Bridge-Code unter `src/commander_lab/engine/` |
| `schema` | `schemas/`, `*/migrations/`, Storage-/Schema-/Migration-Module |
| `simulation_harness` | Evals, Semantic Replay, Simulate-/Statistik-Module, Mess-/Benchmark-/Sweep-Skripte |
| `ci_closing` | `.github/workflows/`, CI-/Gate-/Closeout-/Check-Skripte |

Ablauf:

```bash
python scripts/cross_review.py check --files engine-bridge/src/X.java
CROSS_REVIEW_CMD='gemini -p' python scripts/cross_review.py run \
    --diff-file diff.patch --files src/commander_lab/storage/store.py
```

**Blindheit ist Konstruktion, nicht Versprechen:** Der Reviewer erhält exakt
Diff, die berührten Interface-Definitionen (Signaturen, keine Bodies) und die
Invarianten-Checkliste aus AGENTS.md §3–§5. Das Writer-Transkript und dessen
Self-Review-Schlüsse sind keine Parameter des Wrappers und können nicht
durchgereicht werden.

**Ein Durchlauf, strikt.** Wiederholte Runden erhöhten die False Positives
ohne Recall-Gewinn (Audit-Befund). Outputs sind Kandidaten-Defekte: Jedes
Finding muss einen konkreten Fehlerpfad oder eine verletzte Invariante
zitieren; der Writer verifiziert jedes Finding gegen Code und Tests, bevor
es zählt. Nur gleich starke oder stärkere Frontier-Modelle paaren.

**Abschalt-Regel (Kill-Switch):** Jede beurteilte Finding-Entscheidung wird
ins Outcome-Ledger geschrieben (`record --accepted|--rejected`). Ab
mindestens 8 beurteilten Findings deaktiviert sich der Wrapper selbst, sobald
die True-Positive-Präzision unter **25 %** fällt (`PRECISION_KILL_THRESHOLD =
0.25` im Skript; die Mindeststichprobe verhindert Abschalten auf Rauschen).
Reaktivierung nur nach menschlicher Ledger-Prüfung und -Rücksetzung:

```bash
python scripts/cross_review.py record --finding CR-1 --accepted
python scripts/cross_review.py status
```

**Messplan:** Einzigartig bestätigte Bugs, die das Cross-Model-Review fing
(und das Fresh-Context-Review verpasste), False-Positive-Verwerfungs-Rate und
zusätzliche Schluss-Sekunden über die ersten 20 Hochrisiko-PRs loggen.

## Offene Owner-Punkte (bewusst NICHT ausgeführt)

1. **EFF-09 Maßnahme 2, CLAUDE.md-Trim.** Das Issue verlangt, CLAUDE.md strikt
   auf kurze deklarative Bullets zu trimmen. **Nicht ausgeführt:** CLAUDE.md
   ist — wie AGENTS.md — Policy-Text (MATERIAL-Klasse nach AGENTS.md §10);
   Kürzen oder Umformulieren ändert den Wortlaut verbindlicher Regeln und
   braucht einen ausdrücklichen Owner-Entscheid. AGENTS.md wurde in diesem
   Paket ebenfalls nicht angefasst (Owner-Auflage). Sobald der Owner den
   Trim freigibt, ist er ein eigenes, reviewbares Paket; die Invarianten
   müssen dabei wortgleich in der getrimmten Fassung überleben.
2. **PreCompact-Hook-Verdrahtung.** Format und Schreiber (`HANDOFF.json` via
   `scripts/handoff_packet.py`) sind geliefert; das Einhängen als
   automatischer PreCompact-Hook ist lokale Tool-Konfiguration auf dem
   Owner-Gerät und wurde hier nicht vorgenommen.
3. **CONVENTIONS.md.** Das Issue nennt eine schlanke `CONVENTIONS.md` als
   Teil des statischen Kontexts; die Datei existiert im Repo nicht. Die
   Templates verweisen stattdessen auf die vorhandenen Policy-Texte
   (AGENTS.md, CLAUDE.md). Anlegen wäre ein eigener Owner-Entscheid.

## Artefakte dieses Pakets

| Datei | Inhalt |
|---|---|
| `docs/workflow/context_economy.md` | Dieses Verfahren (EFF-08–10, Messpläne, Safeguards) |
| `docs/workflow/session_header_template.md` | Präfix-stabiler Session-Header |
| `docs/workflow/orchestrator_template.md` | Präfix-stabiles Orchestrator-Template |
| `docs/workflow/handoff.schema.json` / `handoff.example.json` | HANDOFF.json-Format (EFF-09) |
| `docs/workflow/evidence_packet.schema.json` / `evidence_packet.example.json` | Evidence-Packet-Format (EFF-09) |
| `docs/REPO_MAP.md` | Generierte Repo-Map, ≤ 1.500 Tokens (EFF-09) |
| `scripts/generate_repo_map.py` | Repo-Map-Generator (AST + JS-Exporte, `--check`) |
| `scripts/handoff_packet.py` | HANDOFF.json / Evidence Packets schreiben und prüfen |
| `scripts/cross_review.py` | Cross-Model-Review-Wrapper (EFF-10, Trigger + Kill-Switch) |
| `tests/unit/test_eff08_10_context.py` | Invarianten- und Funktionstests zu EFF-08–10 |

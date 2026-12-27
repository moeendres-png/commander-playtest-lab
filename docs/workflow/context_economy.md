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

Die Werkzeuge für HANDOFF.json, Evidence Packets und das Cross-Model-Review
(EFF-10) wurden am 2026-12-26 als ungenutzt entfernt (#2570, Git-Historie); den
Unabhängigkeits-Review regelt `AGENTS.md` §10.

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

### Such-Routing (Maßnahme 3)

Breite Codebase-Suchen laufen über Read-only-Subagents (nur Read/Grep/Glob,
leichtes Modell für mechanische Suche). Ihre Summaries sind auf ≤ 300 Tokens
strukturiert und tragen exakte `file:line`-Anker, damit der Writer die
Roh-Quellzeilen vor dem Editieren verifiziert; Such-Rauschen erreicht das
Fenster des Haupt-Writers nicht.

## Offene Owner-Punkte (bewusst NICHT ausgeführt)

1. **EFF-09 Maßnahme 2, CLAUDE.md-Trim.** Das Issue verlangt, CLAUDE.md strikt
   auf kurze deklarative Bullets zu trimmen. **Nicht ausgeführt:** CLAUDE.md
   ist — wie AGENTS.md — Policy-Text (MATERIAL-Klasse nach AGENTS.md §10);
   Kürzen oder Umformulieren ändert den Wortlaut verbindlicher Regeln und
   braucht einen ausdrücklichen Owner-Entscheid. AGENTS.md wurde in diesem
   Paket ebenfalls nicht angefasst (Owner-Auflage). Sobald der Owner den
   Trim freigibt, ist er ein eigenes, reviewbares Paket; die Invarianten
   müssen dabei wortgleich in der getrimmten Fassung überleben.
2. **CONVENTIONS.md.** Das Issue nennt eine schlanke `CONVENTIONS.md` als
   Teil des statischen Kontexts; die Datei existiert im Repo nicht. Die
   Templates verweisen stattdessen auf die vorhandenen Policy-Texte
   (AGENTS.md, CLAUDE.md). Anlegen wäre ein eigener Owner-Entscheid.

## Artefakte dieses Pakets

| Datei | Inhalt |
|---|---|
| `docs/workflow/context_economy.md` | Dieses Verfahren (EFF-08–10, Messpläne, Safeguards) |
| `docs/workflow/session_header_template.md` | Präfix-stabiler Session-Header |
| `docs/workflow/orchestrator_template.md` | Präfix-stabiles Orchestrator-Template |
| `docs/REPO_MAP.md` | Generierte Repo-Map, ≤ 1.500 Tokens (EFF-09) |
| `scripts/generate_repo_map.py` | Repo-Map-Generator (AST + JS-Exporte, `--check`) |
| `tests/unit/test_eff08_10_context.py` | Invarianten- und Funktionstests zu EFF-08–10 |

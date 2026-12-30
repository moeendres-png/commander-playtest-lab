# Status aller 270 Befunde aus dem Code-Review vom 2026-12-24

Quelle der Befundliste: `docs/analysis-reports/code_review_20261224/R*.md` (Basis Lab `19b4f191c`, Engine-Pin v20 `d73c1016a0`).
Nachprüfung aller 185 P3-Zeilen gegen den Code am 2026-12-29 (#2622): 155 bestätigt, 27 nur teilweise und 3 unklar; die Zeilen unten sind danach berichtigt. „PR zu #2622“ meint den PR, der diese Fassung enthält.

Stand der Engine: v21 (`7f869c9bc6`, Epoche `1bd46408b937-84b8fce0c8af`, PR #2614) und v22 (`5fb312233b`, Epoche `166c0f3ddbd3-a3052084c4bb`, PR #2619) sind versiegelt. v23 (`73aec526ed`) steht in PR #2629 und ist noch nicht qualifiziert.

## Zusammenfassung

- **Gesamt:** 270/270 Befunde (`P1`: 11, `P2`: 74, `P3`: 185)
- **`behoben`:** 248/270
- **`widerlegt`:** 1/270
- **`bewusst akzeptiert`:** 21/270
- **Nicht in diesem Abschluss enthalten (`NOT_RUN` / zurückgestellt / Owner-only):**
  - Echte Windows-Dateisperren (`#2590`) und Start-/Durchsatzmessungen auf dem PC des Owners (`#2485`, `#2492`).
  - Tam-Neubewertung (`#2608`) ist mit PR #2620 erledigt. Nur die 85-%-Kontrolle der Sichtung bleibt `NOT_RUN`, weil die Rohdateien `sicht/*.txt` fehlen.
  - Sechs mittlere Determinismus-Befunde im Fork (`#2604`) sind im Fork gemergt und mit Pin v22 (`5fb312233b`) versiegelt; dieselbe Fehlerklasse in weiteren Karten und Hilfsklassen ist mit Pin v23 behoben (#2622).
  - Testfall `#2586` (`open_hostility_split`) ist mit PR #2624 geschlossen: Ursache war ein Fehler im Testhelfer (`target_amount`), dazu neue Seeds (58 und 2). Alle 5 Fälle liefen lokal mit echter Engine auf Pin v22 durch; auf Pin v23 ist das nicht geprüft (`NOT_RUN`).
  - `R9-DEP-01` (Rest): Das ungenutzte Zusatzpaket `openai` kann erst weg, wenn der Owner die Untergrenze der Lock-Prüfung (100 Pakete) senken lässt. Der Fork-Rückbau (`R11-fork-12`) ist eine Owner-Entscheidung.

## Einzelnachweis (270/270)

| Befund | Paket | Schwere | Status | Nachweis / Begründung |
| --- | --- | --- | --- | --- |
| `R1-studio-core-01` | `R1-studio-core.md` | P1 | behoben | PR #2583 (`82c3ca7e5`), Windows-Nachbesserung PR #2589 (`8c3829ee7`), Seed-/Warmup-Härtung PR #2612 (`80976c1b1`); echte Windows-Dateisperren `NOT_RUN`. |
| `R1-studio-core-02` | `R1-studio-core.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R1-studio-core-03` | `R1-studio-core.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R1-studio-core-04` | `R1-studio-core.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R1-studio-core-05` | `R1-studio-core.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R1-studio-core-06` | `R1-studio-core.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R1-studio-core-07` | `R1-studio-core.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R1-studio-core-08` | `R1-studio-core.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R1-studio-core-09` | `R1-studio-core.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R1-studio-core-10` | `R1-studio-core.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R1-studio-core-11` | `R1-studio-core.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R1-studio-core-12` | `R1-studio-core.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R1-studio-core-13` | `R1-studio-core.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R1-studio-core-14` | `R1-studio-core.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R1-studio-core-15` | `R1-studio-core.md` | P3 | behoben | PR #2577 (`05764e94f`, Commit `07573feff` unter R4-19): doppelte `start_game`-Aufrufe in `web.py` auf je einen Aufruf reduziert (frühere Fehlklassifizierung als `widerlegt` in #2564 berichtigt). |
| `R1-studio-core-16` | `R1-studio-core.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R1-studio-core-17` | `R1-studio-core.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R1-studio-core-18` | `R1-studio-core.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R1-studio-core-19` | `R1-studio-core.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R10-ci-docs-01` | `R10-ci-docs.md` | P1 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-02` | `R10-ci-docs.md` | P2 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-03` | `R10-ci-docs.md` | P2 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-04` | `R10-ci-docs.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-05` | `R10-ci-docs.md` | P3 | bewusst akzeptiert | In PR #2596 (Commit `417c81173`) wiederhergestellt; `qualification/ws88-xmage-integrated-successor-promotion/PIN_CONSUMER_INVENTORY.json` nennt den Workflow (`AGENTS.md` §9). |
| `R10-ci-docs-06` | `R10-ci-docs.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R10-ci-docs-07` | `R10-ci-docs.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R10-ci-docs-08` | `R10-ci-docs.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-09` | `R10-ci-docs.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-10` | `R10-ci-docs.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-11` | `R10-ci-docs.md` | P3 | bewusst akzeptiert | Der Job in `production-qualification.yml` weist das Fehlen eines Provider-Kommandos ehrlich als FAIL aus. Er gehört zu einer Gate-Definition; Entfernen ist Owner-Sache (`AGENTS.md` §8). |
| `R10-ci-docs-12` | `R10-ci-docs.md` | P3 | bewusst akzeptiert | PR #2596 (`2e0a91822`) hat die Pin-Literale entfernt. PR #2629 (Refs #2622): Drei der vier Workflows holen den Pin jetzt mit `scripts/docker_resolve_engine_pin.py`; die Ausgabe ist gleich. `pb03-runtime-qualification.yml` behält den kleinen Block, weil der Skriptaufruf dort auch die Auslöseliste (`paths`) ändern müsste; die Auslöser bleiben in diesem Schritt unverändert. |
| `R10-ci-docs-13` | `R10-ci-docs.md` | P3 | behoben | `.devcontainer/devcontainer.json` reicht seit dem PR zu #2622 die Build-Argumente durch, die `scripts/docker_resolve_engine_pin.py` liefert; kein zweites Pin-Literal. Der Containerbau selbst ist `NOT_RUN`. |
| `R10-ci-docs-14` | `R10-ci-docs.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-15` | `R10-ci-docs.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). Überholter Text zum Stärke-Index erst im PR zu #2622 entfernt. |
| `R10-ci-docs-16` | `R10-ci-docs.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R10-ci-docs-17` | `R10-ci-docs.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-18` | `R10-ci-docs.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-19` | `R10-ci-docs.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-20` | `R10-ci-docs.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R10-ci-docs-21` | `R10-ci-docs.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). `STUDIO_TARGET_SCOPE.md` erst im PR zu #2622 ins Archiv verschoben. |
| `R10-ci-docs-22` | `R10-ci-docs.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R10-ci-docs-23` | `R10-ci-docs.md` | P3 | behoben | PR #2595 (`a71742643`). Diagnoseskript mit privaten Pfaden erst im PR zu #2622 entfernt. |
| `R10-ci-docs-24` | `R10-ci-docs.md` | P3 | behoben | PR #2629 (Refs #2622): die Merge-Freigabe ohne Repo-Einschränkung ist entfernt; es bleibt nur die auf das Lab begrenzte Regel. |
| `R11-fork-01` | `R11-fork.md` | P2 | behoben | Im Fork gemergt (`moeendres-png/mage#88`), als Pin v21 (`7f869c9bc6`) in PR #2602 (`ccf78264e`) übernommen und durch Siegel 2 PR #2614 (`2af0e0262`) qualifiziert. |
| `R11-fork-02` | `R11-fork.md` | P2 | behoben | Im Fork gemergt (`moeendres-png/mage#88`), als Pin v21 (`7f869c9bc6`) in PR #2602 (`ccf78264e`) übernommen und durch Siegel 2 PR #2614 (`2af0e0262`) qualifiziert. |
| `R11-fork-03` | `R11-fork.md` | P2 | behoben | Im Fork gemergt (`moeendres-png/mage#88`), als Pin v21 (`7f869c9bc6`) in PR #2602 (`ccf78264e`) übernommen und durch Siegel 2 PR #2614 (`2af0e0262`) qualifiziert. |
| `R11-fork-04` | `R11-fork.md` | P2 | behoben | Im Fork gemergt (`moeendres-png/mage#88`), als Pin v21 (`7f869c9bc6`) in PR #2602 (`ccf78264e`) übernommen und durch Siegel 2 PR #2614 (`2af0e0262`) qualifiziert. |
| `R11-fork-05` | `R11-fork.md` | P2 | behoben | Im Fork gemergt (`moeendres-png/mage#88`), als Pin v21 (`7f869c9bc6`) in PR #2602 (`ccf78264e`) übernommen und durch Siegel 2 PR #2614 (`2af0e0262`) qualifiziert. |
| `R11-fork-06` | `R11-fork.md` | P2 | behoben | Im Fork gemergt (`moeendres-png/mage#88`), als Pin v21 (`7f869c9bc6`) in PR #2602 (`ccf78264e`) übernommen und durch Siegel 2 PR #2614 (`2af0e0262`) qualifiziert. |
| `R11-fork-07` | `R11-fork.md` | P3 | behoben | Im Fork gemergt (`moeendres-png/mage#88`), als Pin v21 (`7f869c9bc6`) in PR #2602 (`ccf78264e`) übernommen und durch Siegel 2 PR #2614 (`2af0e0262`) qualifiziert. |
| `R11-fork-08` | `R11-fork.md` | P3 | behoben | Im Fork gemergt (`moeendres-png/mage#88`), als Pin v21 (`7f869c9bc6`) in PR #2602 (`ccf78264e`) übernommen und durch Siegel 2 PR #2614 (`2af0e0262`) qualifiziert. |
| `R11-fork-09` | `R11-fork.md` | P3 | behoben | Im Fork gemergt (`moeendres-png/mage#88`), als Pin v21 (`7f869c9bc6`) in PR #2602 (`ccf78264e`) übernommen und durch Siegel 2 PR #2614 (`2af0e0262`) qualifiziert. |
| `R11-fork-10` | `R11-fork.md` | P3 | behoben | Im Fork gemergt (`moeendres-png/mage#88`), als Pin v21 (`7f869c9bc6`) in PR #2602 (`ccf78264e`) übernommen und durch Siegel 2 PR #2614 (`2af0e0262`) qualifiziert. |
| `R11-fork-11` | `R11-fork.md` | P3 | behoben | Im Fork gemergt (`moeendres-png/mage#88`), als Pin v21 (`7f869c9bc6`) in PR #2602 (`ccf78264e`) übernommen und durch Siegel 2 PR #2614 (`2af0e0262`) qualifiziert. |
| `R11-fork-12` | `R11-fork.md` | P3 | bewusst akzeptiert | Rückbau von Draft-/Server-Änderungen im Fork ist Owner-Entscheidung (nicht Teil des Go vom 27.12.). |
| `R2-simulate-01` | `R2-simulate.md` | P1 | behoben | PR #2579 (`3836e1e5c`). |
| `R2-simulate-02` | `R2-simulate.md` | P1 | behoben | PR #2579 (`3836e1e5c`), PR #2581 (`4a32c0a1d`) und Nachbesserung PR #2589 (`8c3829ee7`). |
| `R2-simulate-03` | `R2-simulate.md` | P1 | behoben | PR #2580 (`cf73a15ca`). |
| `R2-simulate-04` | `R2-simulate.md` | P2 | behoben | PR #2580 (`cf73a15ca`). |
| `R2-simulate-05` | `R2-simulate.md` | P2 | behoben | PR #2580 (`cf73a15ca`). |
| `R2-simulate-06` | `R2-simulate.md` | P2 | behoben | PR #2580 (`cf73a15ca`). |
| `R2-simulate-07` | `R2-simulate.md` | P2 | behoben | PR #2580 (`cf73a15ca`) und Nachbesserung PR #2589 (`8c3829ee7`). |
| `R2-simulate-08` | `R2-simulate.md` | P2 | behoben | PR #2580 (`cf73a15ca`). |
| `R2-simulate-09` | `R2-simulate.md` | P2 | behoben | PR #2580 (`cf73a15ca`). |
| `R2-simulate-10` | `R2-simulate.md` | P2 | behoben | PR #2581 (`4a32c0a1d`). |
| `R2-simulate-11` | `R2-simulate.md` | P2 | behoben | PR #2579 (`3836e1e5c`). |
| `R2-simulate-12` | `R2-simulate.md` | P2 | behoben | PR #2581 (`4a32c0a1d`). |
| `R2-simulate-13` | `R2-simulate.md` | P2 | behoben | PR #2581 (`4a32c0a1d`). |
| `R2-simulate-14` | `R2-simulate.md` | P2 | behoben | PR #2581 (`4a32c0a1d`). |
| `R2-simulate-15` | `R2-simulate.md` | P2 | behoben | PR #2581 (`4a32c0a1d`). |
| `R2-simulate-16` | `R2-simulate.md` | P2 | behoben | PR #2581 (`4a32c0a1d`) und Nachbesserung PR #2589 (`8c3829ee7`). |
| `R2-simulate-17` | `R2-simulate.md` | P3 | behoben | PR #2581 (`4a32c0a1d`). |
| `R2-simulate-18` | `R2-simulate.md` | P3 | behoben | PR #2582 (`bf1ee0e55`). |
| `R2-simulate-19` | `R2-simulate.md` | P3 | behoben | PR #2582 (`bf1ee0e55`). |
| `R2-simulate-20` | `R2-simulate.md` | P3 | behoben | PR #2582 (`bf1ee0e55`). |
| `R2-simulate-21` | `R2-simulate.md` | P3 | behoben | PR #2582 (`bf1ee0e55`); der öffentliche Fallback in `from_saved_series` bleibt für direkte Aufrufe ohne kwargs bewusst akzeptiert. |
| `R2-simulate-22` | `R2-simulate.md` | P3 | behoben | PR #2582 (`bf1ee0e55`). |
| `R2-simulate-23` | `R2-simulate.md` | P3 | behoben | PR #2579 (`3836e1e5c`). |
| `R2-simulate-24` | `R2-simulate.md` | P3 | behoben | PR #2582 (`bf1ee0e55`). |
| `R2-simulate-25` | `R2-simulate.md` | P3 | behoben | PR #2580 (`cf73a15ca`). |
| `R2-simulate-26` | `R2-simulate.md` | P3 | behoben | PR #2579 (`3836e1e5c`). |
| `R2-simulate-27` | `R2-simulate.md` | P3 | behoben | PR #2581 (`4a32c0a1d`). |
| `R3a-build-01` | `R3a-build.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-02` | `R3a-build.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-03` | `R3a-build.md` | P2 | behoben | PR #2591 (`13a48e84d`); zusätzlich wurde `{C}` in `castability.py` (`requirement()`, ab Z. 81) in PR #2611 (`468be18bc`) behoben. |
| `R3a-build-04` | `R3a-build.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R3a-build-05` | `R3a-build.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-06` | `R3a-build.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-07` | `R3a-build.md` | P3 | behoben | PR #2596 (`2e0a91822`). Die drei ungelesenen Felder `zero_count_thin`, `confidence_basis`, `mixed_cohorts_note` erst im PR zu #2622 entfernt. |
| `R3a-build-08` | `R3a-build.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R3a-build-09` | `R3a-build.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R3a-build-10` | `R3a-build.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R3a-build-11` | `R3a-build.md` | P3 | behoben | PR #2595 (`a71742643`). `fallback_tier` und ungenutzte `cuts` erst im PR zu #2622 entfernt. |
| `R3a-build-12` | `R3a-build.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R3a-build-13` | `R3a-build.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-14` | `R3a-build.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-15` | `R3a-build.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R3a-build-16` | `R3a-build.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-17` | `R3a-build.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-18` | `R3a-build.md` | P2 | behoben | PR #2596 (`2e0a91822`). |
| `R3a-build-19` | `R3a-build.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R3a-build-20` | `R3a-build.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-21` | `R3a-build.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-22` | `R3a-build.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-23` | `R3a-build.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-24` | `R3a-build.md` | P3 | behoben | PR #2591 (`13a48e84d`). |
| `R3a-build-25` | `R3a-build.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R3a-build-26` | `R3a-build.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R3a-build-27` | `R3a-build.md` | P3 | behoben | `subarchetypes.py`, Skript und Test im PR zu #2622 entfernt; `docs/STUDIO_CHARTA_V2.md:35` führt sie unter „Entfernen“, die frühere Begründung „Teil der Charta“ war falsch. |
| `R3a-build-28` | `R3a-build.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R3b-tam-01` | `R3b-tam.md` | P2 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-02` | `R3b-tam.md` | P2 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-03` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-04` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-05` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-06` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-07` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-08` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-09` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-10` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-11` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-12` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-13` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-14` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-15` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R3b-tam-16` | `R3b-tam.md` | P3 | behoben | PR #2584 (`60803929c`). Referenzseite gegen echten Scryfall-Import `NOT_RUN`; die Neubewertung #2608 ist mit PR #2620 erledigt. |
| `R4-play-01` | `R4-play.md` | P1 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-02` | `R4-play.md` | P1 | behoben | PR #2575 (`d9c587f84`), Seitenkanal PR #2578 (`c851f95b4`) und Nachbesserung `prompt`/`source` PR #2588 (`6a2aca526`). Letzter Rest (verdeckte Karte im Bestätigungstext) in PR #2626. |
| `R4-play-03` | `R4-play.md` | P2 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-04` | `R4-play.md` | P2 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-05` | `R4-play.md` | P2 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-06` | `R4-play.md` | P2 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-07` | `R4-play.md` | P2 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-08` | `R4-play.md` | P2 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-09` | `R4-play.md` | P3 | bewusst akzeptiert | Öffentliche Decklisten; in `tests/js/browser/fixed_overview_keyboard_2194.js:61,77` erwartet. |
| `R4-play-10` | `R4-play.md` | P3 | behoben | PR #2575 (`d9c587f84`) und Nachbesserung PR #2588 (`6a2aca526`). |
| `R4-play-11` | `R4-play.md` | P3 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-12` | `R4-play.md` | P3 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-13` | `R4-play.md` | P3 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-14` | `R4-play.md` | P3 | behoben | PR #2575 (`d9c587f84`) und Nachbesserung PR #2588 (`6a2aca526`). |
| `R4-play-15` | `R4-play.md` | P3 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-16` | `R4-play.md` | P3 | behoben | PR #2575 (`d9c587f84`). |
| `R4-play-17` | `R4-play.md` | P3 | behoben | PR #2577 (`05764e94f`). |
| `R4-play-18` | `R4-play.md` | P3 | behoben | PR #2577 (`05764e94f`). |
| `R4-play-19` | `R4-play.md` | P3 | behoben | PR #2577 (`05764e94f`). |
| `R4-play-20` | `R4-play.md` | P3 | behoben | PR #2577 (`05764e94f`). |
| `R4-play-21` | `R4-play.md` | P3 | behoben | PR #2577 (`05764e94f`). |
| `R5-build-ui-01` | `R5-build-ui.md` | P2 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-02` | `R5-build-ui.md` | P2 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-03` | `R5-build-ui.md` | P1 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-04` | `R5-build-ui.md` | P2 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-05` | `R5-build-ui.md` | P2 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-06` | `R5-build-ui.md` | P2 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-07` | `R5-build-ui.md` | P2 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-08` | `R5-build-ui.md` | P3 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-09` | `R5-build-ui.md` | P3 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-10` | `R5-build-ui.md` | P3 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-11` | `R5-build-ui.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R5-build-ui-12` | `R5-build-ui.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R5-build-ui-13` | `R5-build-ui.md` | P3 | behoben | PR #2595 (`a71742643`). `reminderFor` erst im PR zu #2622 entfernt. |
| `R5-build-ui-14` | `R5-build-ui.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R5-build-ui-15` | `R5-build-ui.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R5-build-ui-16` | `R5-build-ui.md` | P3 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-17` | `R5-build-ui.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R5-build-ui-18` | `R5-build-ui.md` | P3 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-19` | `R5-build-ui.md` | P2 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-20` | `R5-build-ui.md` | P3 | behoben | PR #2584 (`60803929c`, Commit `598f2d1f8`): toter Zweig und `staleApprox` entfernt, auf `approx && approxStale` umgestellt (frühere Fehlklassifizierung als `widerlegt` in #2564 berichtigt). `withinBudget` im PR zu #2622 entfernt. |
| `R5-build-ui-21` | `R5-build-ui.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R5-build-ui-22` | `R5-build-ui.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R5-build-ui-23` | `R5-build-ui.md` | P3 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-24` | `R5-build-ui.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R5-build-ui-25` | `R5-build-ui.md` | P3 | behoben | PR #2596 (`2e0a91822`). |
| `R5-build-ui-26` | `R5-build-ui.md` | P2 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-27` | `R5-build-ui.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R5-build-ui-28` | `R5-build-ui.md` | P3 | bewusst akzeptiert | Import eigener Bewertungen (#2272) ist eine benutzte Funktion der Oberfläche, kein toter Code; bleibt. |
| `R5-build-ui-29` | `R5-build-ui.md` | P3 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-30` | `R5-build-ui.md` | P3 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R5-build-ui-31` | `R5-build-ui.md` | P3 | behoben | PR #2591 (`13a48e84d`). Live-PC-Browser-Prüfung 24/24 Ansichten (`390x844` und `2560x1440`) ohne Overflow/Fehler; Cloudflare-Web-BUILD Datenschutz- und Link-Fixes in PR #2610 (`2424e6d8a`) und PR #2615 (`dc0f4aecd`). |
| `R6-engine-pilots-01` | `R6-engine-pilots.md` | P2 | behoben | PR #2593 (`ac69e60ca`). Drei P3-Restpunkte bleiben in #2487 dokumentiert (keine Änderung ohne belegtes ≥10-Seed-Duell). |
| `R6-engine-pilots-02` | `R6-engine-pilots.md` | P2 | behoben | PR #2593 (`ac69e60ca`). Drei P3-Restpunkte bleiben in #2487 dokumentiert (keine Änderung ohne belegtes ≥10-Seed-Duell). |
| `R6-engine-pilots-03` | `R6-engine-pilots.md` | P2 | behoben | PR #2593 (`ac69e60ca`). Drei P3-Restpunkte bleiben in #2487 dokumentiert (keine Änderung ohne belegtes ≥10-Seed-Duell). |
| `R6-engine-pilots-04` | `R6-engine-pilots.md` | P2 | behoben | PR #2593 (`ac69e60ca`). Drei P3-Restpunkte bleiben in #2487 dokumentiert (keine Änderung ohne belegtes ≥10-Seed-Duell). |
| `R6-engine-pilots-05` | `R6-engine-pilots.md` | P2 | behoben | PR #2593 (`ac69e60ca`). Drei P3-Restpunkte bleiben in #2487 dokumentiert (keine Änderung ohne belegtes ≥10-Seed-Duell). |
| `R6-engine-pilots-06` | `R6-engine-pilots.md` | P2 | behoben | PR #2593 (`ac69e60ca`). Drei P3-Restpunkte bleiben in #2487 dokumentiert (keine Änderung ohne belegtes ≥10-Seed-Duell). |
| `R6-engine-pilots-07` | `R6-engine-pilots.md` | P2 | behoben | PR #2583 (`82c3ca7e5`), Warmup/Seed-Härtung PR #2612 (`80976c1b1`). |
| `R6-engine-pilots-08` | `R6-engine-pilots.md` | P2 | behoben | PR #2583 (`82c3ca7e5`), Warmup/Seed-Härtung PR #2612 (`80976c1b1`). |
| `R6-engine-pilots-09` | `R6-engine-pilots.md` | P2 | behoben | PR #2593 (`ac69e60ca`). Drei P3-Restpunkte bleiben in #2487 dokumentiert (keine Änderung ohne belegtes ≥10-Seed-Duell). |
| `R6-engine-pilots-10` | `R6-engine-pilots.md` | P3 | behoben | PR #2593 (`ac69e60ca`). Drei P3-Restpunkte bleiben in #2487 dokumentiert (keine Änderung ohne belegtes ≥10-Seed-Duell). |
| `R6-engine-pilots-11` | `R6-engine-pilots.md` | P3 | behoben | PR #2583 (`82c3ca7e5`), Warmup/Seed-Härtung PR #2612 (`80976c1b1`). |
| `R6-engine-pilots-12` | `R6-engine-pilots.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R6-engine-pilots-13` | `R6-engine-pilots.md` | P2 | bewusst akzeptiert | `tactical.py` und `phase85.py` sind in versiegelten Nachweisen unter `qualification/current-boundary-epochs/0ced01256e20-a0d04d5caffb/` mit Pfad/Hash gebunden (`AGENTS.md` §9). |
| `R6-engine-pilots-14` | `R6-engine-pilots.md` | P3 | bewusst akzeptiert | PR #2595 (`a71742643`). Korvold ist entfernt. Die RogShai-Teilpiloten bleiben als Regressionsdaten (`AGENTS.md` §1), benannt von `config/pilot_ensembles.json` und Tests. |
| `R6-engine-pilots-15` | `R6-engine-pilots.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R6-engine-pilots-16` | `R6-engine-pilots.md` | P3 | behoben | Teilweise in PR #2595 (`a71742643`) entfernt; Rest im PR zu #2622 entfernt. |
| `R6-engine-pilots-17` | `R6-engine-pilots.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R6-engine-pilots-18` | `R6-engine-pilots.md` | P3 | behoben | PR #2595 (`a71742643`). Doppelter Executor-Code im PR zu #2622 zusammengeführt; `_is_startup_collision` im Skript bleibt, weil es bewusst mehr Startfehler erkennt. |
| `R6-engine-pilots-19` | `R6-engine-pilots.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R7-bridge-01` | `R7-bridge.md` | P1 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-02` | `R7-bridge.md` | P1 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-03` | `R7-bridge.md` | P1 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-04` | `R7-bridge.md` | P2 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-05` | `R7-bridge.md` | P2 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-06` | `R7-bridge.md` | P2 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-07` | `R7-bridge.md` | P3 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-08` | `R7-bridge.md` | P3 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-09` | `R7-bridge.md` | P3 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-10` | `R7-bridge.md` | P3 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-11` | `R7-bridge.md` | P3 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-12` | `R7-bridge.md` | P3 | behoben | PR #2585 (`beac7b655`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`, Epoche `1bd46408b937-84b8fce0c8af`). |
| `R7-bridge-13` | `R7-bridge.md` | P3 | behoben | PR #2598 (`994a31da2`), Referenzsatz 36/36 identisch. Bewusst belassen: Fingerprint der öffentlichen Sicht vor der Aktion und erneutes Senden von looks/reveals je Frame; Kosten nie gemessen. |
| `R7-bridge-14` | `R7-bridge.md` | P3 | behoben | PR #2592 (`5980f8c94`). Zweite Ganzzahlprüfung im PR zu #2622 entfernt. |
| `R7-bridge-15` | `R7-bridge.md` | P3 | behoben | PR #2592 (`5980f8c94`). |
| `R7-bridge-16` | `R7-bridge.md` | P3 | bewusst akzeptiert | In PR #2598 (`994a31da2`) auf explizites `legacy-jsonl` eingegrenzt. Die Spur bleibt, weil sie noch läuft: `.github/workflows/external-engine-integration.yml:76`, `bridge_launcher.py`, `scripts/measure_precon_imports.py`. |
| `R8-qualification-01` | `R8-qualification.md` | P2 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8-qualification-02` | `R8-qualification.md` | P2 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8-qualification-03` | `R8-qualification.md` | P2 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8-qualification-04` | `R8-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8-qualification-05` | `R8-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8-qualification-06` | `R8-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8-qualification-07` | `R8-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8-qualification-08` | `R8-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). |
| `R8-qualification-09` | `R8-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8-qualification-10` | `R8-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). |
| `R8-qualification-11` | `R8-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). |
| `R8-qualification-12` | `R8-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8-qualification-13` | `R8-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8-qualification-14` | `R8-qualification.md` | P3 | bewusst akzeptiert | `semantic.py` und `shortcut_campaign.py` sind in versiegelter Epoche `qualification/current-boundary-epochs/0ced01256e20-a0d04d5caffb/` mit Pfad und Hash gebunden (`AGENTS.md` §9; konsistent zu `R6-engine-pilots-13`). |
| `R8-qualification-15` | `R8-qualification.md` | P3 | bewusst akzeptiert | `semantic.py` und `shortcut_campaign.py` sind in versiegelter Epoche `qualification/current-boundary-epochs/0ced01256e20-a0d04d5caffb/` mit Pfad und Hash gebunden (`AGENTS.md` §9; konsistent zu `R6-engine-pilots-13`). |
| `R8-qualification-16` | `R8-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). |
| `R8-qualification-17` | `R8-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). |
| `R8-qualification-18` | `R8-qualification.md` | P3 | bewusst akzeptiert | Teilweise in PR #2592 (`5980f8c94`) bereinigt; Rest wird von versiegelten Datensätzen oder Werkzeugen benannt. |
| `R8-qualification-19` | `R8-qualification.md` | P3 | bewusst akzeptiert | Teilweise in PR #2592 (`5980f8c94`) und in PR #2629 (Refs #2622) bereinigt: die unerreichbaren Zweige in `full107.py`, im Runner und der ungemessene Satz über zwei Anbieter in `_af11_measure` sind entfernt, das Ergebnis für `xmage` ist unverändert. Bewusst geblieben: die Bedingungen in `game_driver.py`, weil Tests darüber mit einem Test-Anbieter den Weg für die Startspielerwahl der Engine prüfen, und die Prüfung auf getrennte Adapter in `_af11_measure`, die bei einem zweiten Anbieter ein falsches PASS verhindert. |
| `R8-qualification-20` | `R8-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). |
| `R8-qualification-21` | `R8-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8-qualification-22` | `R8-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). `git_blob_identity` und `requires_starting_state` erst im PR zu #2622 entfernt. |
| `R8-qualification-23` | `R8-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). |
| `R8-qualification-24` | `R8-qualification.md` | P3 | bewusst akzeptiert | Werkzeuge der wiederholbaren Archivprüfung `rating_v2_archive_verification_20261212.md`; bleiben, damit die Prüfung wiederholbar ist. |
| `R8-qualification-25` | `R8-qualification.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R8b-qualification-01` | `R8b-qualification.md` | P2 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8b-qualification-02` | `R8b-qualification.md` | P2 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). Nachgezogen im PR zu #2622: AF06/AF08 nennen teilweise beobachtete und `NOT_BOUND_INDIVIDUALLY`-Zeilen als nicht blockierende Einschränkung. |
| `R8b-qualification-03` | `R8b-qualification.md` | P2 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8b-qualification-04` | `R8b-qualification.md` | P2 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8b-qualification-05` | `R8b-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8b-qualification-06` | `R8b-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8b-qualification-07` | `R8b-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8b-qualification-08` | `R8b-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8b-qualification-09` | `R8b-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). |
| `R8b-qualification-10` | `R8b-qualification.md` | P3 | bewusst akzeptiert | Teilweise in PR #2592 (`5980f8c94`) zusammengeführt. Im PR #2629 (Refs #2622) erneut verglichen: die vier restlichen Angebotsfunktionen in `knowledge_projection.py` liefern nicht dasselbe wie die gemeinsame Funktion (andere Fehlertexte, andere Behandlung von Leerzeichen bei Stapelnamen, andere Zuordnung von Bibliothekskarten). Weil dieser Code verdeckte Informationen schützt, bleiben sie unverändert. |
| `R8b-qualification-11` | `R8b-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). |
| `R8b-qualification-12` | `R8b-qualification.md` | P3 | behoben | PR #2587 (`513438b6f`), qualifiziert durch Siegel 2 PR #2614 (`2af0e0262`). |
| `R8b-qualification-13` | `R8b-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). Doppelter Schlüssel `projection` erst im PR zu #2622 entfernt. |
| `R8b-qualification-14` | `R8b-qualification.md` | P3 | behoben | PR #2592 (`5980f8c94`). |
| `R9-01` | `R9-scripts-rest.md` | P2 | behoben | PR #2594 (`3d7dd4f45`). |
| `R9-D-A` | `R9-scripts-rest.md` | P3 | bewusst akzeptiert | PR #2595 (`a71742643`). Entfernt sind `anchor_scan` und `scale_sens`; die übrigen 13 Dateien wurden wiederhergestellt (`36e06d440`, `7d2cb1741`), weil Code sie importiert oder das Studio sie braucht. |
| `R9-D-B` | `R9-scripts-rest.md` | P3 | behoben | PR #2595 (`a71742643`). |
| `R9-D-C` | `R9-scripts-rest.md` | P3 | behoben | PR #2595 (`a71742643`); nur `scripts/data_wave1/_common.py` bleibt als genutzte Datei für `tests/unit/test_studio_tam_prices.py:1574`. |
| `R9-D-D` | `R9-scripts-rest.md` | P3 | bewusst akzeptiert | PR #2595 (`a71742643`). Ausnahme: `scripts/check_studio_data_gate.py` samt Test bleibt, als „nicht angeschlossen“ gekennzeichnet (Gate-Definitionen sind Owner-Sache). |
| `R9-D-E` | `R9-scripts-rest.md` | P3 | widerlegt | `src/commander_lab/technical_truth.py` wird von `tests/qualification/test_freeze_record_assembler.py:30` importiert, in `PIN_CONSUMER_INVENTORY.json` genannt und nutzt selbst `project_context` sowie `storage.database.SCHEMA_VERSION`; `semantic_replay/capability.py` ist in `RETENTION_PREDICATES.json` gebunden. Die beiden toten Funktionen `compute_scenario_hash` und `save_model` sind im PR zu #2622 entfernt. |
| `R9-D-F` | `R9-scripts-rest.md` | P3 | bewusst akzeptiert | Manuelle Werkzeuge/CLI (nicht als tot gezählt); Beibehalt bis zu einer expliziten Rückbau-Entscheidung. |
| `R9-DEP-01` | `R9-scripts-rest.md` | P3 | bewusst akzeptiert | Ungenutzte Konfigurationsdatei in PR #2613 (`07cfe5849`) entfernt. Das Zusatzpaket `openai` bleibt vorerst: Ohne es zählt die Lock-Prüfung nur noch 87 Pakete, sie und ihr Test verlangen mindestens 100. Diese Untergrenze zu senken schwächt eine Prüfung und braucht eine Entscheidung des Owners (`AGENTS.md` §8); PR #2629 (Refs #2622). Die Verbots-Einträge in `tests/architecture/test_layer_boundaries.py:15-16` bleiben offen. |
| `R9-DEP-02` | `R9-scripts-rest.md` | P3 | behoben | PR #2629 (Refs #2622): `pytest-asyncio` aus `pyproject.toml`, `requirements/lock.in` und `requirements/lock.txt` entfernt. Kein anderes Paket hat sich geändert, die Prüfsummen sind neu erzeugt. |
| `R9-DEP-03` | `R9-scripts-rest.md` | P3 | behoben | PR #2594 (`3d7dd4f45`) hat PyYAML verschoben. PR #2629 (Refs #2622): `jsonschema` steht im eigenen kleinen Zusatzpaket `qualification`, weil nur die Erstellung des Freeze-Records es braucht und die App es nie lädt. In `dev` bleibt es für die Tests. |
| `R9-DEP-04` | `R9-scripts-rest.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R9-02` | `R9-scripts-rest.md` | P2 | behoben | PR #2594 (`3d7dd4f45`). |
| `R9-03` | `R9-scripts-rest.md` | P3 | bewusst akzeptiert | `scripts/studio_start.ps1` bleibt laut Owner-Register (`docs/OWNER_DECISIONS_STUDIO_20261118.md:997`); das zugehörige `scripts/studio_start.sh` bleibt konsistent dazu erhalten. Der eigentliche Fehler (veraltete `ENGINE_PIN.txt`/`.sha256` nach dem Kopieren) ist im PR zu #2622 behoben. |
| `R9-04` | `R9-scripts-rest.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R9-05` | `R9-scripts-rest.md` | P3 | behoben | PR #2594 (`3d7dd4f45`). |
| `R9-06` | `R9-scripts-rest.md` | P2 | behoben | PR #2591 (`13a48e84d`). |
| `R9-07` | `R9-scripts-rest.md` | P3 | bewusst akzeptiert | `scripts/import_deck.py` bleibt laut Owner-Register E1 (`docs/OWNER_DECISIONS_STUDIO_20261118.md:90`) unverändert. |
| `R9-08` | `R9-scripts-rest.md` | P3 | behoben | PR #2595 (`a71742643`). Unerreichbare Prüfung in `verify_packaging_smoke.py` im PR zu #2622 entfernt. |

# CCER Phase B — Live Claim-Check CPL (2026-12-12, Stand 20:46 CET)

Repo: `moeendres-png/commander-playtest-lab` (privat). Weg: Token-Helper `gh.py` (nur Reads, keine Kommentare, kein Code).
Maßstab: Hans-Update / Kommentar [#2330#issuecomment-7658465809](https://github.com/moeendres-png/commander-playtest-lab/pull/2330#issuecomment-7658465809)
(2026-12-12 19:36:46 UTC): H V3 Balanced 0,45/0,25/0,30/0,30, K3 −40..+40, U bedingt symmetrisch,
P ≥300/Arm + Qualitätsdeckel 0,5, strikte Tischtrennung, G=null/`BLIND_ONLY`,
Zähler OBSERVED/JOINED/ADMISSIBLE/CONTRIBUTING getrennt, Blöcke B0–B4,
B4: MAE-Verbesserung ≥1, untere 95-%-Grenze >0. Produktion BLOCKED, Gate NOT PASSED / NOT_RUN.
Der Kommentar ist ausdrücklich „recommendation for freeze, NOT a review PASS or release", kein Merge.

## 1. Live-Stand in Zahlen

| Größe | Stand |
|---|---|
| Main | [`7e24e108`](https://github.com/moeendres-png/commander-playtest-lab/commit/7e24e108254569dded323a5cbea520610f893d23) (Merge PR #2311, 17:35 UTC), am Ende des Checks erneut gelesen: unverändert |
| Offene PRs | **11** (#2320, #2322, #2324–#2332; davon 1 Draft: #2324), alle `mergeable=true / mergeable_state=blocked`, 10 auf Basis `7e24e108`, nur #2324 auf älterer Basis `b03b2c72` |
| Offene Issues (ohne PRs) | **24** (Repo-Zähler 35 inkl. PRs). Kein eigenes CCER-Phase-B-Issue; Eltern-Claims: [#2108](https://github.com/moeendres-png/commander-playtest-lab/issues/2108) (83 Kommentare) und [#2272](https://github.com/moeendres-png/commander-playtest-lab/issues/2272) (16 Kommentare) |
| Branches | **508** gesamt, 11 mit offenem PR, **496 ohne offenen PR** (exkl. `main`) — überwiegend Altbestand. Kein Branch mit `phase-b`, `deck-fit` oder `ccer` außer `docs/ccer-v3-phase-a` (#2330) |
| Datei-Überschneidung offen↔offen | Nur **2** geteilte Dateien unter allen 11 offenen PRs (vollständige Dateilisten gelesen, inkl. #2322 Seite 2, 177/177): `static/app.js` (#2320/#2329), `test_studio_static_guards.py` (#2320/#2328). Keine Überschneidung zwischen #2330, #2325, #2322, #2324, #2326 |
| CI exakt am Head | **Kein offener PR grün.** Alle 10 PRs außer #2331: CI + Production Qualification (+ Signal u. a.) `completed/failure` am exakten Head — Ursache laut #2331/#2333: GitHub-hosted Minuten erschöpft, Jobs sterben ohne Runner. Main: nur Shadow + Tree Integrity (`workflow_run`, beide failure, zuletzt 19:38:50 UTC, Runs 49017382396/49017382419); Shadow ist per Regel kein Gate |
| Runner | 1 self-hosted Runner `MoritzPC` (Linux/X64), Status `online`, nicht busy (API-Read 20:46 CET) |

## 2. Offene PRs (Claim-relevant zuerst)

| PR | Head / Branch | Umfang | Claim / Bezug zu Phase B |
|---|---|---|---|
| [#2330](https://github.com/moeendres-png/commander-playtest-lab/pull/2330) CCER V3 Phase A | `d77e6853` `docs/ccer-v3-phase-a` | 14 neue Dateien, +5.523/−0, nur `docs/analysis-reports/ccer-v3-phase-a/` | **Claimt Phase-A-Raum**: Methoden-/Datenvertrag-Entwürfe, Pilotvertrag Phase B, Datenabdeckung TAM/Chulane, Negativtests (72/72 lokal laut PR-Text). Inhaltlich überholt durch die Adjudikation (PR-Text: Owner-Entscheid offen, Optionen inkl. ±8, U positive-only vs. symmetrisch, `G=H` vs. `g=null`). CI failure (Run 49015653427) |
| [#2325](https://github.com/moeendres-png/commander-playtest-lab/pull/2325) Deck Fit V3 Prototyp | `6f4030ab` `studio/model-a-external-delta-2108` | 6 neue Dateien, +1.274/−0: `scripts/analysis/external_evidence.py`, `deck_fit_sensitivity.py`, `tests/unit/test_external_evidence.py`, 3 Doku-Dateien | **Claimt U/P/Q-Prototyp-Code** (delta=1,5U+2P+0,5Q, Cap 4, U positive-only). Fresh-Eye-Fixes in `6f4030ab` (52/52 lokal), Produktion BLOCKED. Die B2-P1s aus dem #2330-Kommentar sitzen in diesen Dateien. CI failure (Run 49015303021) |
| [#2322](https://github.com/moeendres-png/commander-playtest-lab/pull/2322) V2 Audit Packages | `80d24e97` `docs/v2-audit-packages-2108` | 177 Dateien, +44.609/−2, fast nur `docs/analysis-reports/v2-audit-2026-12-12/` + `WS17_SHA256SUMS` | **Claimt V2-Freeze/Draw/Validator** (F01–F20, freeze_pipeline, draw_guard, evaluate_v2, Staffing 57 Sessions). Status laut Kommentaren: DRAW/RELEASE BLOCKED, 0/6 Draw-Receipts, 0/57 Sessions. **Nicht** CCER-Phase-B-Stichprobe. CI failure (Run 49008305667) |
| [#2324](https://github.com/moeendres-png/commander-playtest-lab/pull/2324) V2C-Daten (Draft) | `166cea15` `data/v2-provisional-corrected-4to8p-2026-12-12` | 12 neue Dateien, +9.063/−0, Basis alt (`b03b2c72`) | V2-Kontrolldaten (7.978 Karten), nicht kalibriert. Für Phase B nur Kontrolle, keine historischen Row-Edits. CI failure |
| [#2326](https://github.com/moeendres-png/commander-playtest-lab/pull/2326) Rating-Import härten | `039ee80a` | 3 Dateien, +183/−32 (`rating_import.js` u. a.) | UI-Import-Raum geclaimt; kein CCER-Score-Bezug. CI failure |
| [#2331](https://github.com/moeendres-png/commander-playtest-lab/pull/2331) Self-hosted Runner | `caa48d21` `ci/self-hosted-linux-runner` | 18 Workflow-Dateien, +28/−28, nur `runs-on` (27 Jobs) | **Claimt den gesamten Linux-Workflow-Raum** (s. §4). CI-Workflow `in_progress`, Production Qualification failure, PR Integrity Signal success (Run 49016384939) |
| [#2332](https://github.com/moeendres-png/commander-playtest-lab/pull/2332) SIMULATE Pair-Plan | `33fbdedf` | 2 Dateien, +183/−27 | Kein Phase-B-Bezug (#2226). CI failure |
| [#2329](https://github.com/moeendres-png/commander-playtest-lab/pull/2329) Chulane Diagnostics | `7c8fbed3` | 4 Dateien, +936/−186 | Kein Phase-B-Bezug. CI failure |
| [#2328](https://github.com/moeendres-png/commander-playtest-lab/pull/2328) Tierliste usage-only | `a66a18af` | 9 Dateien, +544/−1.018 | E15-Usage-Oberfläche; Phase B lässt E15 unverändert — Berührung nur, falls Score-Anzeige geplant wäre (ist sie nicht). CI failure |
| [#2327](https://github.com/moeendres-png/commander-playtest-lab/pull/2327) CI-Tabellen-Drift | `92ebfe11` | 1 Datei, +2/−3 | Doku; inhaltlich von #2331 überholt, sobald Runner-Wechsel merged. CI failure |
| [#2320](https://github.com/moeendres-png/commander-playtest-lab/pull/2320) Draft-Stamp P0 | `6ce0e967` | 11 Dateien, +985/−105 | Kein Phase-B-Bezug (#2312). CI failure |

## 3. Claim-Tabelle B0–B4

| Block | Geclaimt durch | Frei / Rest | Überschneidungsrisiko |
|---|---|---|---|
| **B0 Reconciliation** | Teilweise erledigt im [#2330-Kommentar](https://github.com/moeendres-png/commander-playtest-lab/pull/2330#issuecomment-7658465809): 6.329 Chulane-Oracle-IDs, EDHREC B3 5.352 Namen, 5.188 exakt (81,97 %), 5.287 mit DFC-Front (83,54 %), Nenner 755 roh, Bracket-Signale 907 Zeilen/380 Namen, 1.028 Nonzero-Deltas (16,24 %). Dazu #2330 `datenabdeckung-*.md`, #2325-Prototypzählungen | **Rest frei, kein PR/Branch dafür:** 1 offene Diskrepanz (B3: 229 Phase A vs. 230 nachgerechnet), Provenienz/Filter/Release-Zeit-Eligibility, Cluster-Struktur, Zähler OBSERVED/JOINED/ADMISSIBLE/CONTRIBUTING als ausführbare Definition. Zahlen aus dem Kommentar übernehmen, nicht neu erfinden | Mittel: Doppelzählung, wenn B0 die Kommentar-Zahlen ohne Source-Lock (Main `7e24e108`, #2325 `6f4030ab`, #2330 `d77e6853`) wiederholt |
| **B1 Methodenfreeze** | Entwurfsraum geclaimt durch #2330 (`methodenvertrag-entwurf.md` 581 Zeilen, `pilotvertrag-phase-b.md` 512 Zeilen) — aber Stand **vor** Adjudikation, Owner-Entscheid im PR-Text offen | **Freeze selbst frei:** kein Branch, kein PR, kein Issue mit B1-Freeze. Neue Freeze-Datei(en) mit Adjudikations-Parametern (H-Gewichte, K3-Skala, U-Symmetrie-Bedingungen, P ≥300/≥20 Piloten/≥25 Decks/≤15 % Pilotanteil, Q ≥2 unabhängige Quellen, Tischtrennung, `BLIND_ONLY`) | Hoch, wenn in #2330-Dateien editiert wird (gestapelter Claim + veraltete Optionen). Sicher: neue Dateien, #2330 als Phase-A-Historie stehen lassen bzw. erst dessen Disposition klären |
| **B2 Daten-/Testvertrag inkl. #2325-P1s** | Vertragsentwurf + Negativtests in #2330 (`datenvertrag-entwurf.md` 779 Zeilen, `negativtests/` 3 Code-Dateien); Prototyp-Implementierung in #2325 | **Schema/Validator + Negativtests als neue Dateien frei** (kein offener PR fasst neue Pfade außerhalb seiner eigenen Verzeichnisse an). P1-Liste aus dem Kommentar als Negativtest-Pflicht: `usage_raw` rohes n + Wald, P-Minimum 200 ohne Pilot/Deck-Floors, Caller-Defaults ohne Scope-Beweis, Duplicate-Selection vor Min-n, Q-Distinct-IDs ≠ Unabhängigkeit, Sensitivity rechnet blockiertes U / first400-Tie-Order | Hoch bei Edits an `external_evidence.py`/`deck_fit_sensitivity.py` (Claim #2325, 5 Commits, Fresh-Eye läuft dort). Niedrig bei neuem Verzeichnis + eigenen Tests; #2325 dann als Prototyp-Referenz, Fix-oder-Ersatz-Entscheid danach |
| **B3 Stichproben/Blindheit** | **V2**-Freeze/Draw geclaimt durch #2322 (177 Dateien) plus PR-loser Stack-Branch `studio/v2-authoritative-hardening-2108` (`f2695f78`, 7 Commits ahead / 26 behind Main, 184 Dateien im Compare; laut #2322-Kommentar PR erst nach #2322-Merge). V2-Status: DRAW BLOCKED, 0/57 Sessions | **CCER-B3 frei:** 24 Regel-Fälle, 48 Methoden-Karten, 120 Kalibrierung, 120 versiegeltes Holdout je Commander, 5 Sitze getrennt, disjunkte Oracle-IDs inkl. Cross-Commander, 60 Paare, ≥12 Retests/Rater, ≥3 Modell-Rater/≥2 Familien, 2 Human-Experts + Adjudicator — dafür existiert kein PR/Branch/Issue. H-Elicitation-Vorbereitung (Prompts, Roster, Blindheit) ebenfalls frei | Mittel: Verwechslung mit V2-Draw (57 Sessions, eigene Freeze-Pipeline in #2322). Namens-/Verzeichnis-Trennung Pflicht; V2-Tooling nur als Muster lesen, nicht weiterbauen, solange #2322 ungemergt ist |
| **B4 Auswertung (MAE ≥1, untere 95 % >0)** | Nichts geclaimt. Nächste Nachbarn: #2322 `evaluate_v2.py` (V2), #2325 Sensitivity (Prototyp, first400-Tie-P1) | **Komplett frei:** gepaarte H-vs-G-MAE auf versiegeltem Holdout, Bootstrap über Oracle-ID (10.000 Replikate), BH q=0,05 explorativ, beide Commander getrennt, `BLIND_ONLY`-Fallback nur als Analyse-Vorhersage. Harness + synthetische Tests vor B3 baubar, echter Lauf erst nach B1-Freeze + B3-Versiegelung, genau einmal | Niedrig (neue Dateien). Risiko nur methodisch: Holdout-Tuning oder gepoolte Rettung — per Freeze ausgeschlossen |

Ursprünglich geplante Phase-B-Arbeiten, abgebildet: Datenvertrag-Schema/Validator+Negativtests → B2 (frei, neue Dateien);
Pilot-Freeze-Tooling → B1/B3 (frei, aber V2-Tooling in #2322 nicht doppeln);
H-Elicitation-Vorbereitung → B1/B3 (frei, erst nach B1-Parametern sinnvoll);
U-Evidenz-Pipeline → B0/B2 (Zähler/Pipeline frei; Prototyp-Code in #2325 geclaimt, UI-Import in #2326, Usage-Oberfläche in #2328).

Relevante PR-lose Branches (von 496): `ci/self-hosted-pr-gates` (`87a497d4`, #2333, s. §4),
`studio/v2-authoritative-hardening-2108` (`f2695f78`, V2-Stack auf #2322),
Audit-Branch (`e55fbfe9`; ursprünglicher Branch-Name in dieser Fassung neutral redigiert, SHA unverändert), `audit/studio-quality-2123-20261212` (`724e7560`),
`methodenpruefung/rating-v4-synthese-20261207` (`d4241eab`), `rating-v4/final-pilot-run` (`bb557c6b`),
`docs/owner-kalibration-inklusion-lift-2108` (`8e06de93`). Keiner claimt CCER Phase B.

## 4. #2331 / #2333 Workflow-Duplikat — Stand: aufgelöst

- [#2331](https://github.com/moeendres-png/commander-playtest-lab/pull/2331) (offen, erstellt 19:25:26 UTC, Head `caa48d21`):
  alle 18 Linux-Workflows / 27 Jobs auf `[self-hosted, linux, x64]`, nur `runs-on`, +28/−28.
  `windows-runtime.yml` bleibt `windows-latest` (kein Gate).
- [#2333](https://github.com/moeendres-png/commander-playtest-lab/pull/2333) (Draft, erstellt 19:33:34 UTC, Head `87a497d4`):
  nur PR-Gate-Kette, 6 Dateien / 15 Jobs, +15/−15 — exakte Teilmenge von #2331 (alle 6 Dateien geteilt).
  **Geschlossen 19:38:59 UTC, nicht gemergt**, mit Schließ-Kommentar
  [7658500386](https://github.com/moeendres-png/commander-playtest-lab/pull/2333#issuecomment-7658500386):
  Duplikat von #2331, parallele Vorbereitung ohne Kenntnis, Warteschlangen-Konflikt auf dem einen Runner,
  Runs abgebrochen (4/4 `cancelled`). Branch bleibt für den Fall, dass der enge Gate-only-Scope bevorzugt wird.
  Scope-Differenz für den Merge-Entscheid ist im Kommentar dokumentiert (schwere Dispatch-Lanes in #2331 mitmigriert).
- #2331 ist **nicht mergefertig**: Kommentar [7658507142](https://github.com/moeendres-png/commander-playtest-lab/pull/2331#issuecomment-7658507142)
  (19:39:17 UTC) nennt zwei Blocker am Head `caa48d21`: (1) Runner-Platte voll (`No space left on device`, 109× Errno 28),
  Cleanup auf MoritzPC nötig; (2) WS17-Hash-Manifest für `production-qualification.yml` nach `runs-on`-Änderung veraltet,
  Manifest im PR neu generieren. Belegt positiv: `security-secret-scan` + PR Integrity Signal liefen auf MoritzPC grün.
  Exakt-Head-Runs: CI `in_progress` (49016017852), Production Qualification failure (49016017910),
  7 schwere Lanes `cancelled`, Signal success.
- Konsequenz für Phase B: Bis #2331 (oder Reopen von #2333 im engen Scope) gemergt ist, kann **kein** Phase-B-PR
  grüne Pflicht-Checks (quality/security/infrastructure) bekommen; alle 11 offenen PRs stehen `blocked`.

## 5. Empfehlung Bau-Reihenfolge

0. **CI entblocken (Owner-PC + #2331):** Platte auf MoritzPC aufräumen, WS17-Manifest in #2331 regenerieren,
   Scope-Entscheid breit (#2331) vs. eng (#2333-Reopen) treffen, dann seriell mergen und offene PR-Branches auf neuen Main ziehen.
   Ohne diesen Schritt ist jeder Phase-B-PR nur lokal testbar, nicht gate-fähig.
1. **B0 Rest-Reconciliation** (neue Dateien): 229-vs-230-Diskrepanz schließen, Provenienz/Eligibility/Cluster klären,
   vier Zähler ausführbar definieren. Baut auf Kommentar-Zahlen auf, keine Neuzählung ohne Source-Lock.
2. **B1 Methodenfreeze** (neue Dateien, Adjudikation als Freeze-Text): Parameter, Gates (ICC ≥0,80 je Commander+Sitz,
   44/48 Triaden, Retest-Regeln, 0 materielle Regelfehler), Sensitivitäten, Power-Bericht. Parallel #2330-Disposition klären
   (als Phase-A-Bericht mergen oder schließen) — nicht in dessen Dateien weiterbauen.
3. **B2 Schema/Validator + Negativtests** (neues Verzeichnis): Datenvertrag inkl. aller #2325-P1s als Negativtests,
   U-Evidenz-Pipeline (OBSERVED→CONTRIBUTING) darauf. Danach Entscheid: #2325-Prototyp fixen oder durch B2-Validator ersetzen;
   bis dahin `external_evidence.py` nicht anfassen.
4. **B3 Stichproben-/Blindheits-Tooling + H-Elicitation-Vorbereitung:** deterministische stratifizierte Auswahl, Seed/Reserven/Hashes,
   versionierte Prompts, Roster. Strikt getrennt vom V2-Draw (#2322 + Stack-Branch), eigener Namensraum.
5. **B4 Auswertungs-Harness** (synthetische Tests sofort, echter Lauf zuletzt): gepaarte MAE, Bootstrap, BH — Ausführung genau einmal
   auf versiegeltem Holdout nach B1+B3. Kein PASS vor diesem Lauf; Produktion bleibt BLOCKED.

Nicht anfassen / nicht doppeln: #2330-Dateien (Phase-A-Claim), #2325-Code (Prototyp-Claim), #2322-V2-Pakete + Stack-Branch,
#2324-V2C-Daten (Kontrolle), Workflow-Dateien (Claim #2331, MATERIAL), #2326-Import-UI, #2328-Tierliste.

## 6. Methode / Grenzen

Gelesen per Token-Helper (Pause+Retry-Regel; kein 429 aufgetreten): Repo, Main (2×), 11 offene PRs inkl. vollständiger
Dateilisten und Kommentare der claim-relevanten PRs, #2333 inkl. Schließ-Kommentar, 24 offene Issues (Titel/Body-Keyword-Scan:
kein CCER-Phase-B-Issue), alle 508 Branches (6 Seiten), Actions-Runs je PR-Branch + Main, Runner-Liste, Compare für 2 PR-lose Branches.
Nicht gelesen: Job-Logs (Blocker-Ursachen aus PR-Kommentaren übernommen, als solche gekennzeichnet), Issue-Kommentare von #2108/#2272
im Volltext (Claim-Aussage stützt sich auf PR-/Branch-/Dateiebene), geschlossene PRs außer #2333.
Alle Zeitangaben UTC, wo nicht anders markiert.

# Lane A Claim-Check Freeze-PR — 2026-12-12 21:28–21:34 CET (20:28–20:34Z)

Nur Reads via `gh.py get` (Token-Helper), **kein Push, kein Branch, kein PR in dieser Lane**.
Repo `moeendres-png/commander-playtest-lab`. Kein 429 aufgetreten (Retry-Regel
Pause+Retry wäre angewendet worden; Helper-Docstring „429 hard stop" ist veraltet
gegenüber Hans' stehender Regel + Connector-Doc).

## Ergebnis: Claim frei, Push mechanisch bereit, CI-Gate offen

- **Main-Head live, Anfang+Ende identisch:** `7e24e108254569dded323a5cbea520610f893d23`
  (protected, Merge PR #2311). Letzte CI auf Main (ci.yml Run 49004656031,
  17:35Z) `success`, Production Qualification (49004656072) `success`.
  Die danach auf Main rot laufenden `CI Definition Integrity Shadow` +
  `Repository Tree Integrity` (zuletzt 20:27Z, Runs 49022347833/49022347840,
  workflow_run-getriggert) sind nicht die Pflicht-Gates quality/security/
  infrastructure; Shadow ist absichtlich rot.
- **11 offene PRs** (Anfang+Ende gleich, kein neuer): #2334 `64699223`,
  #2331 `3307fd2c`, #2330 `d77e6853`, #2329 `7c8fbed3`, #2328 `a66a18af`,
  #2327 `92ebfe11`, #2326 `039ee80a`, #2325 `6f4030ab`, #2324 `166cea15`
  (Draft), #2322 `80d24e97`, #2320 `6ce0e967`. Alle gegen `main`.
- **#2330 offen, Anker Disposition B bestätigt:** `docs/ccer-v3-phase-a`,
  Head `d77e68537a91d47fa8fc46c7099790a9e2dce4fa`, 14 Dateien, +5523/−0,
  mergeable=true, mergeable_state=blocked, nicht Draft, nicht gemergt,
  updated 19:36Z. Nicht mergen/editieren; Schließung erst nach Freeze-Merge.
  CI am Head rot (hosted, ohne Runner): CI Run 49015653427 quality+security
  failure, Production Qualification 49015653415 infrastructure failure.
  https://github.com/moeendres-png/commander-playtest-lab/pull/2330
- **#2331 offen:** `ci/self-hosted-linux-runner`, Head
  `3307fd2c8648c82485631e7df9f240229edba6b7`, 19 Dateien (18 Workflows +
  `WS17_SHA256SUMS`, +29/−29, nur runs-on), mergeable=true/blocked.
  https://github.com/moeendres-png/commander-playtest-lab/pull/2331
- **Branch `docs/ccer-v3-phase-b-freeze`: existiert nicht** (404 Branch +
  404 git/ref, Anfang+Ende). 509 Branches gesamt (6 Seiten), kein
  phase-b/ccer-Treffer außer `docs/ccer-v3-phase-a` (#2330).
- **Zielverzeichnis `docs/analysis-reports/ccer-v3-phase-b-freeze-2026-12-12/`
  frei:** 404 auf Main, 404 auf allen 11 offenen PR-Heads (per Head-SHA
  geprüft), 0 Ziel-Treffer in allen PR-Dateilisten (#2322 vollständig:
  177 Dateien über 2 Seiten), Code-Search Default-Branch total_count=0.
  Nicht geprüft: die übrigen ~498 Nicht-PR-Branches einzeln (kein
  PR-/Merge-Risiko; Claim über Branch-Name + offene PRs ist der relevante).

## CI / Runner MoritzPC / Platte (#2331)

- Runner live: 1 Runner `MoritzPC`, online, labels self-hosted/Linux/X64;
  20:31Z nicht busy → 20:33Z busy (infrastructure läuft).
- Platten-Historie aus #2331-Kommentaren: 19:39Z ENOSPC (109× Errno 28) auf
  altem Head `caa48d21`; 20:07Z Install-Fehler, Ursache UNKNOWN (Logs 403);
  **20:28:51Z (21:28 CET) Diagnose: kein ENOSPC mehr, aber CPL-Runner-
  Workspace durch Aufräumen beschädigt** (Checkout-HEAD `bf85362c`, Baum fast
  leer, `src/`/`scripts/`/`requirements/lock.txt` fehlen; Fix auf MoritzPC:
  `rm -rf ~/actions-runner-cpl/_work/commander-playtest-lab`, dann Rerun).
- Stand 20:33Z am exakten #2331-Head `3307fd2c`: Production Qualification
  Run 49019278589 Attempt 2 `in_progress`, Job `infrastructure` läuft auf
  MoritzPC; CI Run 49019278802 Attempt 6 `queued` (9 Jobs queued, `changes`
  success auf MoritzPC; quality/security-Aggregatjobs noch nicht erzeugt).
  8 weitere Workflows am Head `cancelled`, PR Integrity Signal `success`.
  **quality/security/infrastructure: NICHT grün, Ergebnis offen** — ob der
  Workspace-Fix schon lief, ist aus der API nicht belegbar (UNKNOWN);
  infrastructure-Checkout-Schritt lief 20:31Z.
  https://github.com/moeendres-png/commander-playtest-lab/actions/runs/49019278802
  https://github.com/moeendres-png/commander-playtest-lab/actions/runs/49019278589
- Check-Runs-API mit PAT: 403 „Resource not accessible" (bekannt) → CI nur
  über Actions-Runs/Jobs lesbar; Commit-Status `pending`, keine Statuses.
- Folge für Freeze-PR: Vor #2331-Merge laufen neue PRs auf hosted (Minuten
  erschöpft, Jobs failen in ~3 s ohne Runner, wie #2330/#2334 zeigen:
  quality/security/infrastructure failure). Freeze-PR kann gepusht/eröffnet
  werden, **Merge erst nach #2331 + Branch-Update + quality+security+
  infrastructure grün am exakten Freeze-Head**. Ein Runner = serielle Queue
  (aktuell CI #2331 queued hinter infrastructure).

## Staging (parallel verändert — vor Push einfrieren!)

- `freeze-pr-staging-v2/` wuchs während des Checks 37 → **38 Dateien,
  796.637 B** (B5-Scope-Amendment `phase-b-b5-scope-amendment.md` 19.044 B
  kam 21:30 CET dazu; `paths.nul`+`dateiliste-und-mapping.md`+PR-Body wurden
  parallel mitgezogen). Stand 21:33 CET: paths.nul = repo-tree, 38/38,
  keine Duplikate, NUL-terminiert, alle UTF-8 (Text-only OK), max. Datei
  67.889 B (< ~128 KB), alle unter Zielverzeichnis, grober Secret-Scan ohne
  Treffer. B2-Amendment-Datei war bis 21:33 nicht im Staging.
- **Blocker vor Push:** Scope-Amendment-Lane (B5/B2) muss fertig melden,
  dann Dateiliste/Hashes final einfrieren und paths.nul erneut gegen
  repo-tree verifizieren. Nicht aus beweglichem Staging pushen.

## Exakte Push-Schritte (verifiziert, NICHT ausgeführt)

1. Frisch-Check unmittelbar vor Push: Main-Head, Branch 404, offene PRs
   (dieser Bericht ersetzt das nicht; Main kann sich bewegen).
2. Branch anlegen — zwei Wege:
   a. MCP (etablierter CPL-Weg, Tools live gelistet: `create_branch`
      required owner/repo/branch, optional from_branch):
      `/opt/hatch/bin/github call-tool --name create_branch --arguments-json '{"owner":"moeendres-png","repo":"commander-playtest-lab","branch":"docs/ccer-v3-phase-b-freeze","from_branch":"main"}'`
      (Syntax per `call-tool --help` verifiziert; Schreib-Approval-Karte;
      Branch steht dann auf Main zum Anlage-Zeitpunkt, Lesson 21).
   b. gh.py: Body-Datei `{"ref":"refs/heads/docs/ccer-v3-phase-b-freeze","sha":"<frischer Main-SHA>"}`
      → `python3 ~/workspace/custom-connectors/custom.github-readonly/bin/gh.py request POST /repos/moeendres-png/commander-playtest-lab/git/refs <body.json>`
      **Schreib-Scope des PAT für CPL ist unverifiziert** (Connector-Doc:
      verifiziert nur deckbuild-studio+raid-desk; CPL-Reads gehen). Bei
      403/404 auf Weg (a) ausweichen, nicht raten.
3. Push Text-only (Lesson 10/11), ein Batch:
   `/opt/hatch/bin/github push-files --owner moeendres-png --repo commander-playtest-lab --branch docs/ccer-v3-phase-b-freeze --message "docs(ccer): Phase-B Freeze-Kandidat B0-B4 (Methodenfreeze v3, Produktion BLOCKED)" --source-dir ~/workspace/cpl-ccer-v3/freeze-pr-staging-v2/repo-tree --paths-file ~/workspace/cpl-ccer-v3/freeze-pr-staging-v2/paths.nul`
   (Schreib-Approval-Karte möglich; paths.nul NUL-delimitiert mit
   Abschluss-NUL, Pfade relativ zur Repo-Wurzel = relativ zu source-dir.)
4. Verifikation nach Push (Lesson 21): Branch-Head lesen
   (`gh.py get /repos/.../branches/docs%2Fccer-v3-phase-b-freeze`),
   Drei-Punkt-Diff `main...head` = exakt die eingefrorenen Dateien,
   Blob-SHA-Vergleich Remote vs. lokal je Datei, Zielverzeichnis-Listing
   per contents-API am Head-SHA. Zwei-Punkt-Diff gegen altes Main wäre
   Base-Drift-Fehlalarm.
5. PR erstellen — gh.py-Weg (Schreib-Scope s. o. unverifiziert):
   Body-JSON aus `pr-body-entwurf.md` bauen (Titel-Zeile abtrennen):
   `{"title":"docs(ccer): Phase-B Freeze-Kandidat B0-B4 (Methodenfreeze v3, Produktion BLOCKED)","head":"docs/ccer-v3-phase-b-freeze","base":"main","body":"<Body inkl. Scope-Entscheid 21:27/21:28, Refs #2108, #2272, kein Closes>"}`
   → `gh.py request POST /repos/moeendres-png/commander-playtest-lab/pulls <body.json>`;
   Fallback MCP `create_pull_request` (required owner/repo/title/head/base,
   live gelistet). Danach PR per GET zurücklesen (Nummer, Head-SHA,
   changed_files = eingefrorene Zahl, mergeable nach ~40 s Lag erneut lesen).
6. Kein Merge ohne: Fresh-Eye ohne offene P1, #2331 gemergt + Freeze-Branch
   auf neues Main aktualisiert, quality+security+infrastructure grün am
   exakten Head (Actions-Jobs, nicht Check-Runs-API). #2330 erst nach
   Freeze-Merge schließen (Disposition B).

## Blocker / offen

1. Scope-Amendment B5/B2 parallel — Staging erst einfrieren, wenn Lane meldet.
2. #2331 CI offen (infrastructure läuft, CI queued, Workspace-Fix-Status
   UNKNOWN) — blockiert grüne Gates für jeden neuen PR, nicht Push/PR-Anlage.
3. PAT-Schreib-Scope CPL unverifiziert — MCP-Weg als Fallback einplanen.
4. Produktion BLOCKED, Pilot NOT_RUN (unverändert, kein Claim hier geprüft).

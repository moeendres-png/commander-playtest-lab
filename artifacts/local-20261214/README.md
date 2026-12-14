# CPL Lokale Arbeitsartefakte (2026-12-14)

Dieses Archiv enthält alle lokalen, nicht auf GitHub gepushten Arbeitsdateien aus dem Abschluss von **Commander Playtest Lab (`moeendres-png/commander-playtest-lab`)** bis `main` `84c09e8bc6870b49c65d26b22662ff5be4ff03ad` (Tree `12910c2839eaa453fd47f4a48884f203c28adc3e`).

Keine Secrets, Tokens, Passwörter, privaten Store-Kopien oder personenbezogene Daten sind enthalten.

## Inhalt & Zuordnung zu Issues / PRs

### `kalibrierung/` (Issue `#2108`, PR `#2413` & PR `#2438`)
- **`v22_c1_c2/`** (9 Dateien, PR `#2413` / `21cd955a8`):
  - `panel_rosters.json` — Strata-Zuordnung der 24 ungesehenen TAM-Direktmana-Länder für Panel C1 & C2.
  - `c1_rater_a.json`, `c1_rater_b.json`, `c2_rater_a.json`, `c2_rater_b.json` — neutralisierte, unterschiedlich gemischte Blind-Pakete ohne Strata/Vorscores.
  - `c1_ballot_a.json`, `c1_ballot_b.json`, `c2_ballot_a.json`, `c2_ballot_b.json` — unveränderte Roh-Ballots aller vier isolierten Blind-Rater (SHA-256 byte-exakt zu `data/research/tam_land_calibration_20261214/calibration_adjudication_20261214.json`). Ergebnis: C1 `PASS` (10/12), C2 `HOLD` (9/12).
- **`v23_c3_c4/`** (9 Dateien, PR `#2438` / `84c09e8bc`):
  - `panel_rosters.json` — Strata-Zuordnung der 24 brandneuen ungesehenen TAM-Direktmana-Länder für Panel C3 & C4 (0 Überlappung mit RC2, `research-judgments.zip`, `#2358`, C1/C2).
  - `c3_rater_a.json`, `c3_rater_b.json`, `c4_rater_a.json`, `c4_rater_b.json` — neutralisierte, unterschiedlich gemischte Blind-Pakete.
  - `c3_ballot_a.json`, `c3_ballot_b.json`, `c4_ballot_a.json`, `c4_ballot_b.json` — unveränderte Roh-Ballots aller vier isolierten Blind-Rater (SHA-256 byte-exakt zu `data/research/tam_land_calibration_20261214/calibration_v23_adjudication_20261214.json`). Ergebnis: C3 `PASS` (12/12), C4 `PASS` (11/12), Gesamt `PASS`.
- **Warum nicht auf GitHub:** Freeze-Manifeste und Adjudikations-JSONs liegen auf `main`; die Roh-Ballots/Blind-Pakete blieben als lokale Custody-/Scratch-Nachweise außerhalb des Repos.

### `screenshots/` (Issue `#2123`, PR `#2436` & final `84c09e8bc`)
- 9 kanonische, verlustfreie `2560×1440`-Screenshots der BUILD-Abnahme (`01_index_build.png` bis `10_curated_chulane_2560x1440.png`, byte-exakt zu den SHA-256-Summen in `docs/analysis-reports/build_acceptance_2123_20261214.md` auf `main`), abdeckend Chulane (`100/100`), TAM (`60/100 → 61/100`), Check-Tabs, `/decks.html`, `/tierliste.html`, `/daten.html` und `/curated_view/` (TAM & Chulane).
- `11_partie_play_84c09e8bc_2560x1440.png` — Finaler `2560×1440`-Screenshot von `/partie.html` (PLAY) auf `main` `84c09e8bc`.
- Hinweis: Reine Duplikat-Screenshots identischer Ansichten aus den Zwischenläufen wurden zugunsten des 8-MiB-Upload-Limits weggelassen (kein Verlust eindeutiger Ansichten).
- **Warum nicht auf GitHub:** Große Binär-Screenshots gehören laut Repo-Hygiene nicht in Git; im Repo liegen Bericht und SHA-256-Summen.

### `xmage-smoke/` (Issue `#2226`, `#2123`)
- `xmage_identity_smoke_seed1.log` — Vollständiges Konsolenprotokoll des nativen XMage-Einzel-Seed-Identitätslaufs (`scripts/check_studio_series_identity.py --mode batch --seeds 1 --workers 1 --games-per-jvm 1`) gegen `xmage-engine-bridge.jar` (Actions Run `49393049869`, SHA-256 `f8aecd8b2fedebaaa0bf4c806d174876a949d5aa710482e22fa26eea9ace8282`, Pin `a321e213c9bec166544153675ec720fcb0fa5b94`): **`IDENTITY PASS`** (`1/1 identical`, Semantik-Transkript `2f833902bdb2eb75`).
- Hinweis: `/tmp/xmage-smoke-2226/` und `/tmp/cpl-release-21cd955a/` (559 MB) wurden am Ende des Laufs wie vorgeschrieben bereinigt; das Release-Artifact ist jederzeit über Actions Run `49393049869` abrufbar.

### `sonstiges/` (Issues `#2123`, `#2226`, `#1662`, `#2108`)
- `run_build_accept_2123.py` — Lokales Playwright-Abnahmeskript (`2560×1440`).
- `acceptance_summary_2123.json`, `flows_summary_2123.json` — Strukturierte Messergebnisse der BUILD-Abnahme (`db9d1731`).
- `playwright_final_84c09e8bc.log` — Log der finalen 6-Routen-Playwright-Abnahme auf `84c09e8bc`.
- `pytest_build_final_84c09e8bc.log` — Log der finalen BUILD-Python-Testsuite (`554 passed, 29 subtests passed`).
- `pytest_play_simulate_182.log` — Log der PLAY/SIMULATE-Vertragstests (`182 passed`).
- **Warum nicht auf GitHub:** Einmalige Ausführungs-Logs und lokale Scratch-Skripte.

## Integritätsprüfung
Alle Dateien (außer `MANIFEST.sha256` selbst) sind in `MANIFEST.sha256` mit SHA-256 gelistet und können nach dem Entpacken mit `sha256sum -c MANIFEST.sha256` verifiziert werden.

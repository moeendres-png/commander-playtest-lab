# CCER V3 — ChatGPT-Gegenprüfung, Index (2026-12-12, Stand ~22:22 CET)

Zweck: alles Fertige gegenprüfbar an einem Ort. **Produktion BLOCKED,
Pilot NOT_RUN, Kalibrierung NOT_ESTABLISHED, Gates NOT_PASSED/NOT_RUN/
UNKNOWN (UNKNOWN ≠ PASS, NOT_RUN ≠ PASS). Keine Scorekorrektur, keine
Gate-Senkung in diesem Paket.** Scope Karten-Rating: BR3/BR4/BR5
(B2/BR2 nicht wichtig, Bracket-Gewicht B2=0).

## PRs (live geprüft 2026-12-12 ~22:22 CET, Basis main `7e24e108`)

| PR | Inhalt | Head | CI auf Head |
|---|---|---|---|
| [#2339](https://github.com/moeendres-png/commander-playtest-lab/pull/2339) | Blind-Bewertung + Vergleich vs. Lead + Fresh-Eye (10 Dateien, `docs/analysis-reports/ccer-v3-blind-rating-vergleich-2026-12-12/`) | `1b0b0e35` | **rot**: CI/PR-Integrity/Production-Qualification failure (changes/lint/quality/security failure, tests skipped) |
| [#2336](https://github.com/moeendres-png/commander-playtest-lab/pull/2336) | Phase-B Freeze-Kandidat B0–B4, Methodenfreeze v3 + Scope-Amendment BR3/BR4/BR5 (40 Dateien) | `be863cb2` | **rot**: dito |
| [#2335](https://github.com/moeendres-png/commander-playtest-lab/pull/2335) | Lead Blind-Re-Rating 7.978 Zeilen + Deck-Fit-Δ, Gates NOT PASSED | `be20509a` (bewegt! Vergleichsbericht in #2339 rechnete auf `553980e5` — Zahlen dort beziehen sich auf jenen Head) | rot laut Vergleichsbericht (auf `553980e5`) |
| dieser PR | Index + Blind-Rohpaket + Phase-A/Verträge + Rating-Readiness + Reviews + TAM-Evidence | siehe PR-Head | siehe Checks |

CI-Rot ist auf allen drei Heads gleichförmig (auch `changes` failure,
Tests skipped) — Ursache nicht als Code-Befund behauptet; Merge erst
nach grünen Required Checks auf exaktem Head (quality/security/
infrastructure; ci-definition-integrity-shadow ist per Design rot).

## Zahlen (eigene Blind-Bewertung, `blind-rating/` in diesem PR)

- Kanonisch 7.978 Zeilen = TAM 1.649 + Chulane 6.329, je BR3/BR4/BR5;
  Expandiert 66.855 Zellen (TAM 9.894 Pod + Chulane 18.987 Bracket +
  37.974 Pod). Datei hier als `blind-rating-canonical.jsonl.gz`;
  entpackt SHA-256 `0a01cb705ebd3c10b82ad738a50397f9d9de12366c097acb45855f25c107f301`
  (= `own_file_sha256` in der Attestierung, `SHA256SUMS` im Paket).
- 1 Rater/Commander → Freeze-H/Δ/G durchgehend `null`, `BLIND_ONLY`;
  nur Einzel-Rater-H_r. TAM-Mittel H_r BR3 57,38/57,01, BR4 56,51/56,15,
  BR5 48,72/48,36 (5P/6P); Chulane BR3 53,88, BR4 53,63, BR5 50,25.
- Validator **INVALID** (Exit 1): 19.788 Fehler = nur fehlende
  TAM-confidence/rationale (9.894×2), 18.987 Warnungen; Identität
  EXACT, H-Nachrechnung 0 Fehler. Kein Validator-PASS.
  Tests `test_blind_rating`: 39/39 grün (2026-12-12 erneut gelaufen).
- Vergleich vs. Lead (nur BR3, Bericht in #2339): Tam Bias −4,56,
  MAE 12,18, Spearman 0,240 (5P, n=1.645); Chulane Bias −2,78,
  MAE 9,85, Spearman 0,271 (n=6.321). Hauptquelle K1-Ankerung.
  Lead-Nachrechnung 7.978 Zeilen, 0 Fehler (auf Head `553980e5`).
- Offene Ehrlichkeits-Punkte: TAM-Blindheitsvorfall (Archidekt-
  inclusion_top30 sichtbar, nicht adjudiziert), TAM-Strategie
  angenommen statt eingefroren, Chulane-Differenzierung flach
  (Pod-Adjustment 0,0 in 87,5 %), 2 TAM-Raster-5-Abweichungen
  wörtlich übernommen, nicht korrigiert. Details: `blind-rating/README.md`.

## Inhalt dieses PRs

- `blind-rating/` — Rohpaket: kanonische Datei (gz), Universen,
  Validator/Schema/Tests, Builder+Round-Trip, Rater-Skripte,
  Oracle-Fakten (gz), Provenienz/Methode, Berichte, `SHA256SUMS`.
- `phase-a-und-vertraege/` — Phase-A-Bericht, Lineage-/Quellen-Audit,
  Nachrechnung, Datenabdeckung TAM/Chulane, Variantenvergleich
  DeckFit vs. CCER, Methoden-/Daten-/Pilotvertrag (Entwürfe),
  Entscheidungsvorlage, Pilot-Vorregistrierung, Welle-0-Checkliste,
  Claim-Check 21:28.
- `rating-readiness/` — Readiness, Welle-0-Feasibility, Rater-Holdout,
  synthetischer Dry-Run + Tests.
- `reviews/` — Fresh-Eye/Delta-Review Freeze, Claim-Check live 21:10.
- `tam-evidence/` — TAM-Evidence-Datensätze 2026-12-11 (JSON gz,
  README mit Grenzen; Inclusion = Provenienz, nie Blind-Input).
- `MANIFEST.sha256` — SHA-256 aller Dateien dieses Verzeichnisses
  (außer sich selbst), Stand Push.

Nicht enthalten (bewusst): Sammlungs-/Coverage-Daten, Roh-Fetch-Logs,
externe Lead-Input-Pakete (nur Hashes in #2335), Secrets/Tokens.
Gegenprüfen: `sha256sum -c MANIFEST.sha256`, gz entpacken,
`python3 -m unittest test_blind_rating` in `blind-rating/`
(kanonische Datei vorher entpacken), Validator-Kommando in
`blind-rating/README.md` (erwartet Exit 1, s. o.).

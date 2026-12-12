# Blind-Rating Infrastruktur — Validator/Harness/Vergleich (2026-12-12)

**Status: gebaut + synthetisch getestet. Lead-Werte (PR #2335) NICHT
geöffnet. Echter Vergleich NOT_RUN. Pilot NOT_RUN, Produktion BLOCKED.**

## Kanonisches Format

Eine JSONL-Zeile je Item `(commander, oracle_id)`:

- **Vollständigkeit: TAM 1.649 + Chulane 6.329 = 7.978 Items**
  (Zähler aus `../data/main/manifest.json` counts; keine Zeilenwerte gelesen).
- Je Item genau **BR3, BR4, BR5** → **23.934 Bracket-Zellen**.
  BR1/BR2 verboten (`OUT_OF_PILOT_SCOPE`), keine Heilung durch Nachbarzelle.
- Je Zelle: `status` (`RATED`/`UNKNOWN`/`HOLD`), `k1/k2/k4` 0–100,
  `k3` −40…+40, `h`, `holistic` ganzzahlig 0–100, `confidence`,
  `rationale`, `reason_code`, `pod_size` (5/6/null), `sources`.
- `h = clip(0,100, 0,45·k1 + 0,25·k2 + 0,30·k4 + 0,30·k3)`
  (Methodenfreeze v3 §4.1, Einzel-Rater-`H_r`; Validator rechnet nach,
  Toleranz 0,51; kein Median aus <3 Ratern behauptet).
- Provenienz je Item Pflicht inkl. `blind_attestation: true`.

## UNKNOWN-Regeln

- `UNKNOWN`/`HOLD` ⇒ Scores `null` (**nie 0**), Grundcode Pflicht.
- `RATED` mit `null`-Komponente ungültig — keine Imputation/Renormierung.
- `pod_size: null` = Kontext UNKNOWN (Warnung, kein 5P-/6P-Claim);
  4P/7P/8P ungültig.
- Blindheit: Usage-/Preis-/Besitz-/Lead-/Delta-/EDHREC-Felder verboten;
  Begründung mit Verweis auf Verbotenes (Deny-Scan inkl. „2335") =
  Blindheitsvorfall/HOLD.
- Zellen getrennt berichtet (Commander × Bracket, Nenner, >5 % fehlend
  = HOLD-Flag); Mean/Median nur über RATED; keine Poolung.

## Dateien / Ablauf

| Datei | Zweck |
|---|---|
| `schema.json` | Deklaratives JSON-Schema (Spiegelung) |
| `blind_rating_validator.py` | Schema, 7.978, BR3/4/5, UNKNOWN, Blindheit, H-Nachrechnung |
| `harness_check.py` | Synthetischer Validator→B4-Harness-Check + optional eigene Datei |
| `compare_lead.py` | Vergleich nur vorbereitet, gesperrt (s. u.) |
| `test_blind_rating.py` | 30 Tests (5 positiv, 21 negativ, 4 Vergleich/Sperre) |
| `bericht-validator-harness-2026-12-12.md` | Zahlen + offene Punkte |

```bash
python3 -m unittest test_blind_rating -v
python3 harness_check.py [--rating eigene.jsonl --universe universum.jsonl]
python3 blind_rating_validator.py eigene.jsonl --universe universum.jsonl \
    --attestation-out attestierung.json
```

Ohne `--universe` (blind-sicher: nur `commander/oracle_id/card_name`)
bleibt die Karten-Identität ausdrücklich `UNKNOWN_NO_UNIVERSE`; mit
Universum exakte Mengenprüfung (`EXACT`/`MISMATCH`).

## Vergleichsvorbereitung (gesperrt)

`compare_lead.py` öffnet die Lead-Datei erst nach Attestierung
(`own_rating_complete`, `lead_not_opened_before_completion`,
`completed_at`, `own_file_sha256` = Hash der eigenen Datei); sonst
`VERGLEICH GESPERRT`, bevor Lead gelesen wird. Danach Feld-für-Feld
auf `(commander, oracle_id, bracket)`, Status-Abweichungen getrennt
von Deltas (UNKNOWN nie als 0), Summen je Commander × Bracket × Feld,
**Abweichung ohne Quelle in `--adjudications` = `UNRESOLVED_NO_SOURCE`**,
kein Befund. Keine Scorekorrekturen. Lead-Format blind unbekannt
(Wide + Aliase akzeptiert); Mapping nach Entblindung bestätigen.

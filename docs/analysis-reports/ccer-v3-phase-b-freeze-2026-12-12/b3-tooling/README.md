# B3-Tooling (CCER Phase B, B1 v3: 24/48/120/120/60 Paare Holdout/12 Retest, nur 6P/B3)

Deterministische Stichprobenziehung + Blindheits-Hilfen +
Power-Planungsrechnung. **Nur synthetisch getestet; keine echte
Ziehung, keine Piloturteile, Produktion BLOCKED.** Spezifikation:
`../phase-b-b3-zeichnung-blindheit-v2.md`, Power:
`../phase-b-b3-powerplanung-v2.md`, Testlauf:
`../phase-b-b3-testlauf-v2.md`.

| Datei | Inhalt |
|---|---|
| `sampler.py` | Hash-Rang-Ziehung (HMAC-SHA256, Custodian-Seed + Commitments), Schichtung Rolle/Flags/Δ-Klasse, globale Disjunktheit inkl. Cross-Commander-Overlap, Ersatzlisten/-regeln (burned-/gezogene-/quotenbrechende Kandidaten übersprungen und protokolliert, sonst HOLD unmutiert; Overlap-Paar-Schlüssel kanonisch aus `sorted((a, b))`, Frame-Reihenfolge ändert `result_hash` nicht; Kalibrierungs-Ersatz verboten, da Paare/Retest seed-abgeleitete Commitments sind — Begründung im Docstring von `apply_replacement`), Paare/Retest, Einschlusswahrscheinlichkeiten je Zelle (`quota/available_n` zum Ziehungszeitpunkt, nominal) + Δ-Klassen-Zählung der Kalibrierung im Ergebnis, Paket-Allowlist + Deny-Scan, pseudonyme `item_id`s, Access-Log (hash-verkettet, Head-Hash-Pin gegen Trunkierung), Zustandsautomat (HOLD-Ausgang nur zurück in den Herkunftszustand oder ABORT, nie UNBLINDED/HOLDOUT_EVAL). Fail-closed (`HoldError`). |
| `power.py` | Analytische Power-Referenzwerte (MAE-Kriterium, ICC-KI Bonett, Binomial-Gates). Planungsarithmetik, keine Messwerte. |
| `test_b3_tooling.py` | 60 Tests, synthetische Daten; jede Fehlerklasse mit Known-Positive-Test. |

## Läufe

```bash
cd b3-tooling
python3 -m unittest test_b3_tooling -v   # 60 Tests
python3 sampler.py synthetic             # synthetischer Testlauf (SYN-IDs)
python3 power.py                         # Power-Tabellen als JSON
```

Echte Ziehung (erst nach Freeze B0–B4 + Design-Entscheidung,
s. Spezifikation §0/§9) — Rahmen/Config als JSON, Seed-Geheimnis
als Datei der Verwahrung, wird nie ausgegeben:

```bash
python3 sampler.py draw --frame frame.json --config config.json \
    --seed-file custodian-secret.txt --out sealed-draw.json
```

Rahmen-JSON: `{"contexts": [{"context": {commander, bracket,
pod_size, strategy_id, strategy_version, snapshot_id}, "cards":
[{oracle_id, card_digest, primary_role, flags{weak,new,
rare_mechanic}, delta_class}]}]}` — Allowlist, alles andere ist
HOLD. Config-JSON wie `sampler.default_config()`; Umfänge sind
Vertragswerte und werden hart geprüft (24/48/120/120, 60 Paare,
Retest ≥ 12).

Stdlib only, Python ≥ 3.12. Lint: `ruff check` + `ruff format`.

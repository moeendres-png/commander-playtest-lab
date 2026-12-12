# CCER V3 Phase A — synthetische Negativtests

Kein Produktionscode, keine Repo-Integration in Produktionspfade.
Achtung G-Semantik: Diese Tests implementieren die Lesart
`G = clip(H + U + P + E)` (fehlende Evidenz ⇒ `G = H`, Status
`unbekannt`); der Datenvertrag definiert dagegen `g = null`/
`MISSING` ohne verwertbaren Kanal (V-09). Widerspruch offen,
Entscheidung als Entweder-oder (d) in `../phase-a-bericht.md` §7.3.

## Dateien

- `ccer_v3_reference.py` — Referenzimplementierung der Formeln als reines Python (stdlib only)
- `test_ccer_v3_negativtests.py` — CCER-Testsuite, 40 Tests (unittest, auch unter pytest lauffähig)
- `test_deckfit_variante.py` — Deck-Fit-Varianten-Tests, 32 Tests
- `README.md` — diese Datei

## Ausführen

```sh
cd docs/analysis-reports/ccer-v3-phase-a/negativtests
python3 -m unittest discover -v
```

Ergebnis 2026-12-12: **72 Tests, 72 pass, 0 fail** (40 CCER +
32 Deck-Fit-Variante; lokal per unittest erneut ausgeführt).

## Formeln (wörtlich)

- `H = clip(0,100, 0.45·K1 + 0.25·K2 + 0.30·K4 + 0.30·K3)`
- `G = clip(0,100, H + U + P + E)`
- `U = 3·q_U·clip(−1,1,(p̃−p0)/0.40)`, `p̃=(n+κ·p0)/(N+κ)`, `κ=50`, `N_eff≥30` sonst unbekannt
- `P = 4·q_P·clip(−1,1,d*/0.05)`, `d*` = konservative 95 %-Intervallgrenze (0 wenn CI 0 enthält);
  Mindest-n 300/Arm, ≥20 Piloten, ≥25 Decks, ≤15 % ein Pilot
- `E = (r+−r−)/(r++r−+2)·q_E`, ≥2 unabhängige Quellen
- Unbekannt = `None`, nie 0; fehlende Evidenz wird in G ausgelassen, Status `unbekannt`

⚠️ **Offene Auffälligkeit:** Die H-Koeffizienten summieren sich auf 1,30
(0,45+0,25+0,30+0,30). Implementiert ist die Formel wörtlich inkl. Clip
(alle K=100 → roh 130 → H=100, per Test gepinnt). Eine Normalisierung
wäre eine inhaltliche Entscheidung und wurde nicht still vorgenommen.

## Testmatrix → Tests

| Geforderter Fall | Test(s) |
|---|---|
| 8/10 vs 800/1000 Shrinkage (30,00 % vs 77,14 % bei p0=20 %) | `test_shrinkage_8_von_10_vs_800_von_1000`, `test_kleine_stichprobe_trotz_80_prozent_unbekannt`, `test_grosse_stichprobe_bekommt_maximalen_bonus` |
| B5 10/10 kein B3-Bonus | `test_b5_10_von_10_kein_b3_bonus` (inkl. Kontrolle B3) |
| Fehlende EDHREC-Zeile = unbekannt | `test_fehlende_edhrec_zeile_unbekannt` |
| Neue Karte kein Abzug | `test_neue_karte_kein_abzug` |
| Abweichender Nenner | `test_abweichender_nenner_unbekannt` (Flag, n>N, N≤0, n<0) |
| Doppelte Quelle nicht doppelt | `test_doppelte_quelle_nicht_doppelt`, `test_widerspruechliches_duplikat_wird_ausgeschlossen` |
| Unbekanntes Bracket | `test_unbekanntes_bracket_unbekannt` |
| Playgroup 4P ≠ 8P | `test_playgroup_4p_ungleich_8p` |
| Pilot dominiert → blockiert | `test_pilot_dominiert_blockiert` (+ Mindest-Gates) |
| CI über 0 → P=0 gerichtet | `test_ci_ueber_null_p_ist_0_gerichtet` |
| Regelfehler → HOLD, kein G | `test_regelfehler_hold_kein_g` |
| Preis/Besitz/Simulation ändern G nicht | `test_preis_besitz_simulation_aendern_g_nicht` |
| Commander-Wechsel isoliert | `test_commander_wechsel_isoliert` |
| Infinite Loop kein Bonus (Flag ohne Scorewirkung) | `test_infinite_loop_flag_ohne_bonus` |
| Max. Delta ±8 | `test_max_delta_plus_minus_8` (erreicht ±7,98; strikt <8, da \|E\|<1) |
| Fehlende Evidenz → G=H, Status unbekannt | `test_fehlende_evidenz_g_gleich_h_status_unbekannt` |
| H fehlt + Usage 100 % → kein G | `test_h_fehlt_usage_100_prozent_kein_g` |
| Reproduzierbarkeit | `test_reproduzierbarkeit` (+ Reihenfolge-Unabhängigkeit bei E) |
| Rundung/Tie-Cases | `TestRundungUndTies` (Half-Even, Clip-Grenzen, −0.0, Gate-Grenzen 30/15 %) |

## Synthetische Annahmen (im Code dokumentiert)

Wo der Auftrag nur den Testfall nennt, ist die kleinste ausführbare
Lesart gewählt und im Modul-Docstring ausgewiesen: Baseline p0 je
(Bracket, Pod-Größe); neue Karte → U unbekannt; inkonsistenter Nenner
→ U unbekannt statt Clamping; widersprüchliche Quellen-Duplikate
werden ausgeschlossen; ungültiges CI (lo>hi) → P unbekannt;
q außerhalb [0,1] / p0 außerhalb [0,1] → `ValueError`
(Programmierfehler, keine fehlende Evidenz).

# CCER Phase B — Negativtests Finalwahl + Update (Lane 5)

Nur lokal, kein Produktionscode, kein Repo-Push.

## Dateien

- `ccer_hybrid_reference.py` — reine Python-Referenz (stdlib only)
- `test_ccer_hybrid_finalwahl.py` — Testsuite (unittest)

## Ausführen

```sh
cd ~/workspace/cpl-ccer-v3/phase-b-tests
python3 -m unittest discover -v
```

Ergebnis 2026-12-12: **82 Tests, 82 pass, 0 fail** (Phase A
`../negativtests/` unverändert erneut ausgeführt: 72/72 pass).

## Regelstand (Update, maßgeblich)

- **H Balanced:** `H = clip(0,100, 0.45·K1 + 0.25·K2 + 0.30·K4 +
  0.30·K3)`, K1/K2/K4 ∈ [0,100], K3 ∈ [−40,40]; fehlende
  Komponente ⇒ `H = null`. Nur Balanced (Robustness/Synergy
  werden abgelehnt). Koeffizientensumme 1,30 wörtlich inkl. Clip.
- **Δ:** `clip(−4,+4, 1,5U + 2,0P + 0,5Q)`, keine Renormierung.
- **U bedingt symmetrisch:** negativ nur mit nachgewiesener
  Nichtauswahl (vollständiger Nenner + Nichtauswahl belegt);
  unbelegtes Negativ ist unbekannt/ausgeschlossen (kein Malus,
  kein qualifizierendes 0). Mindest-`n_eff` 100.
- **P:** ≥ 300/Arm, ≥ 25 Decks, ≥ 20 Piloten, Pilotanteil
  ≤ 15 % und bekannt; **Qualitätsdeckel `q_P ≤ 0,5`** (höher wird
  gekappt, 0/unbekannt blockiert). CI enthält 0 ⇒ `P = 0` neutral.
- **Strikte Tischtrennung:** Evidenz und H nur bei exakt gleicher
  Tischgröße; Aggregat-Kontexte (4–8P) und unbekannte Tischgröße
  unzulässig, Kontextfaktor heilt keinen Mismatch.
- **G = null / BLIND_ONLY** ohne qualifizierende Evidenz (H
  getrennt); qualifiziert-neutral ⇒ `Δ = 0,0`, `G = H`.
- **Statuskette je Familie:** `OBSERVED → JOINED → ADMISSIBLE →
  CONTRIBUTING` mit monotonen Zählern (`FamilyStage`); neutrales
  0-Signal ist CONTRIBUTING, Gate-Fehlschlag bleibt ADMISSIBLE,
  falsche Karte bleibt OBSERVED, Kontext-/Bedingungsverstoß
  bleibt JOINED.
- **MAE-Gate:** Mehrwert `MAE_H − MAE_HΔ ≥ 1,0` **und** untere
  95-%-Bootstrap-Grenze `> 0` (strikt) ⇒ PASS, sonst FAIL; ohne
  bestimmbares Δ UNKNOWN. Δ-unbekannt wird ausgelassen, nie als
  0 eingesetzt; Abdeckung `n_used/n_total` wird berichtet.
  Bootstrap deterministisch (fester Seed, 2.000 Replikationen).
- Weiterhin: Kontextfaktoren nur {1,0; 0,5; 0,25; 0},
  B3-Pooling verboten, Q ≥ 2 unabhängige Quellen,
  Lineage-Duplikat kein Bonus, E15 kein Index-Gewicht,
  Preis/Besitz/Simulation ohne Scorewirkung.

## Ablösung / ehrliche Grenzen

Das Update löst die vorherige Finalwahl-Lesart ab: U war
positive-only (erreichbar −2,5..+4), P-Gate war 200/Arm ohne
Qualitätsdeckel. Jetzt ist Δ auf Signal-Ebene in [−4,+4]
erreichbar; über den Evidenzpfad begrenzen Qualitätsdeckel und
Q-Shrinkage auf |Δ| < 3,0, die ±4-Kappe ist Sicherheitsnetz.
Dies widerspricht in diesen Punkten dem Entwurf
`../phase-b-datenvertrag-final.md` (U positive-only, P 200/Arm,
Tisch-Transfer per Faktor) — das Update ist hier als neuerer
Auftrag umgesetzt, der Entwurf wurde nicht angepasst.
Annahmen, wo der Auftrag nur die Regel nennt, stehen im
Modul-Docstring (u. a. P-Signal `d*/0,05`, Q-Shrinkage +2,
ADMISSIBLE-Definition, Bootstrap-Perzentil).

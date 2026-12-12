# Delta-Review 2026-12-12 (nach P1-Fixes)
- B2: q_P=0/2.0.0/TRANSFER-SENS/schema 2.9.9 abgelehnt; 53/53 (+95 Subtests).
- B3: Paare=Holdout-Partition, Retest exakt 12, Δ-Quoten 30/42/24/24 hart,
  nur 6P/B3; Ersatz Kalibrierung+Holdout HOLD; 60/60, synthetisch 624/624 disjunkt.
- B4: Defaults 120/360, MAE-Floors 72/36/mean|Δeff|>=1 UNKNOWN statt PASS,
  Retest fehlend UNKNOWN, G7-Vollständigkeit; 83/83, run_synthetic 2x byte-identisch.
- phase-b-tests 82/82 (W15, keine v3-Referenz).
- B1-P1 nur als v4-Amendment-Entwurf dispositioniert, NICHT aktiviert.
Verdict: Code-P1 geschlossen; Freeze weiter BLOCKED (B1 v4, B0/B2-Artefakte,
Power NOT_RUN, Roster, Gates NOT_RUN). Kein Merge, kein Push.

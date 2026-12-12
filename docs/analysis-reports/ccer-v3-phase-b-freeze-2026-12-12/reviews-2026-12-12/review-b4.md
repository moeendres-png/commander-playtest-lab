# Fresh-Eye-Review B4 Statistik+Harness (2026-12-12)
Tests lokal 80/80 synthetisch.
## P1
- B4-P1-1 Defaults Design B superseded: ICC planned_rows=24, Agreement-Nenner 72, Triaden-Platzierungsgate 44/48. B1 v3: Kalibrierung 120, G2/G3 Nenner 360, G7 Vollständigkeit 44/48 (kein Platzierungsgate). Default-Aufruf gatet falsche Population. Fix Defaults+G7-Funktion, Triaden als superseded markieren.
- B4-P1-2 MAE ohne Entscheidungsfähigkeits-Floors B1 §8.3 (n_c>=72, Δ≠0>=36, mean|Δeff|>=1): kleines n kann PASS. Fix Default-Floors, synthetische Klein-n-Tests explizit als Nicht-Primär deklarieren.
- B4-P1-3 Retest fehlend/ungültig kann PASS (required-Skalierung) vs B1 §8.2: >=1 fehlend/ungültig => G4/G5 UNKNOWN. Fix.
## P2
- Paar-Konkordanz (B1 §7.2 sekundär) nicht implementiert; BH-Familie offen; Power-Simulation NOT_RUN.
- PCG64-Seeding weicht von B1-Wortlaut ab (State/Inc SHA256 statt PCG64(seed)), muss Freeze-Protokoll pinnen.
- Staging-Kopien B4 stale.
Verdict: FAIL bis P1-Fixes+Delta. Pilot NOT_RUN.

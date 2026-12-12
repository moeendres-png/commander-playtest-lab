# Fresh-Eye-Review B3 Zeichnung/Blindheit+Sampler (2026-12-12)
Tests lokal 58/58 (README), Testlauf-Datei noch 40/40 (stale).
## P1
- B3-P1-1 Paare aus Kalibrierung (Sampler+Spec §4.4) vs B1 v3 §7.2 Holdout-Partition (W10). Fix Sampler+Tests; Ersatz dann in Kalibrierung (Retest) und Holdout (Paare) fail-closed.
- B3-P1-2 Freeze-Werte nicht hart erzwungen: retest_n >=12 statt exakt 12; holdout_delta_totals beliebig Summe 120 statt 30/42/24/24; Kontexte beliebige Sitze/Brackets statt nur 6P/B3 (B1 §3/§7). Config könnte Freeze still verletzen. Fix hart.
## P2
- Spec/Testlauf stale: 40 Tests, Konflikt A/B + Human-Umfang durch B1 v3 entschieden; ≥12-Retest-Sprache superseded.
- Bracket String "B3" vs B2 int 3.
- Staging-Kopien B3 stale (Sampler/Test/README nach Staging geändert).
Verdict: FAIL bis P1-Fixes+Delta. Keine echte Ziehung.

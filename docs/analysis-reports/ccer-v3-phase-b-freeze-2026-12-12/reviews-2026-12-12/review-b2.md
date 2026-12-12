# Fresh-Eye-Review B2 Datenvertrag+Validator (2026-12-12)
Tests lokal 50/50 (+93 Subtests), phase-b-tests 82/82 (W15: keine v3-Referenz).
## P1
- B2-P1-1 `q_P=0` erlaubt (Config + Admissibility `q_p<0`): erzeugt P=0 NEUTRAL CONTRIBUTING, verletzt B1 v3 §5.3/W11 `q_P in (0;0,5]`. Fix+Negativtest.
- B2-P1-2 Primär-Freeze-ID Validator/Datenvertrag `CPL-CCER-V3-HYBRID/2.0.0` vs B1 v3 3.0.0: Datensätze zitieren falsche Vertragsversion. Fix Validator auf 3.0.0, Schema-Version exakt 2.0.0 unter Primär-ID (2.9.9 wurde akzeptiert).
- B2-P1-3 `-TRANSFER-SENS`-Freeze-ID wird akzeptiert, rechnet aber exakt wie Primär (kein Diskont/Etikett): Fehletikettierungsrisiko. Fix: fail-closed ablehnen bis implementiert.
## P2
- Schema-Divergenz flach vs §10.5 verschachtelt (README offen), config_hash nicht vergleichbar.
- P-Konsistenz distinct_decks/pilots vs games/share nicht geprüft.
- Bracket-Typ B2 int vs B3 String "B3".
Verdict: FAIL bis P1-Fixes+Delta.

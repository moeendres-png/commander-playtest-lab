# Test-Report Lane C — ausführbare Pipeline (2026-12-12)

Alle Läufe synthetisch bzw. auf Bestands-Code; **keine Ziehung, kein Seed
gelesen, kein echter Pool berührt.**

## 1. Lane-Pipeline Self-Test

`python3 pipeline/freeze_pipeline.py --self-test` → **OK**

- `session_plan_57`: total 57, Preflight 24, Pilot 33 (TAM 15, Chulane 18),
  je Familie 19; Fehlerquelle 6/7 statt 5/6 nachgerechnet.
- `synthetic_rating_ok`: synthetisches 12-Karten-Paket + Zeilen bestehen
  strikte Validierung mit Envelope-Bindung.
- `foreign_card_claim_rejected`: Claim an fremde Karte desselben Pakets
  (Restlücke 1 aus `strict-pipeline.md`) wird abgelehnt.
- `wrong_model_rejected`: konsistent falsche `model_id` wird durch
  Pflicht-Erwartungswerte abgelehnt (Restlücke 2).
- `enum_aliases_rejected`: `land_fixing` und `HOLD_INPUT` abgelehnt,
  keine stille Konversion.
- `zero_rows_rejected`: leerer Lauf ist nie ok (fail-closed).
- `ghol_strict`: exakte ID-Menge, Duplikat/fehlende Zeile/falsche Rolle
  abgelehnt.
- `tasks_validator`: gültiges Design (alle Zählungen/Designs) ok;
  `synthetic_example=true` und Platzhalter-Frage = Stopp.
- `registry_recount`: synthetische Registry, Overlap=1 gezählt,
  Score-Feld in Registry = Fehler, Mindestpool-Check.
- `family_alias`: Anthropic+Claude = 1 Familie; Anthropic/OpenAI/Google
  = 3; unbekannt = 0.
- `retest_24h`: frühester Retest = max(Hauptlauf-Ende, G_hol-Ende)+24 h.
- `draw_guard_refuses_by_default`: ohne Blocker-Nachweise verweigert der
  Guard mit allen 6 Blockern.

## 2. V2-Tech-Suite (Bestand)

`env -i PATH=/usr/bin:/bin HOME=/tmp python3 -m unittest discover -s tests`
in `bewertungsmodell-v2-2026-12-12/tech/` → **51 Tests OK** (2,882 s).
Deckt u. a. die 8 auditierten Checker-Negativfälle in strikter Form,
0-Karten fail-closed, HOLD-Felder, gleiche Primär-/Sekundärrolle,
Alias-Familie, Retest-Zeit, Manifest-/Receipt-Bindung und CLI aus
fremdem cwd ab.

## 3. Preflight-Builder Self-Test (Bestand)

`prepare_preflight.py --self-test` →
`SELF-TEST OK: 12 Karten, 4 Schichten, Paketbau, kein Schluessel`
(synthetisch, zieht nichts Echtes).

## Nicht gelaufen / bewusst nicht berührt

- Alter Pilot-V3-Self-Test assertet die falschen 63 Sitzungen und liest
  den versiegelten Seed zur Commitment-Prüfung — beides hier nicht
  ausgeführt; die korrigierte Zählung ersetzt die Assertion, der Seed
  bleibt ungelesen.
- Kein Draw, kein Dispatch, keine echten Tasks/Registry gebaut
  (Eingaben fehlen, siehe Draw-Blocker im README).

# Interrupt-Routing, Decision Cards und Issue-Pre-Flight (EFF-23, #1976)

## 1. Stufenmodell (P0 / P1 / P2)

- **P0 (sofort unterbrechen):** Invarianten-Brüche (§2/§4/§5/§12), Sicherheits-Defekte oder 2–3 aufeinanderfolgende harte Rate-Limit-/429-Abbrüche.
- **P1 (gebündelter Entscheidungs-Digest):** Produkt- oder Architektur-Entscheide auf einer Einweg-Tür (*One-Way Door*), gebündelt als Decision Card (≤ 150 Wörter).
- **P2 (nur Pull-Status):** Routine-Fortschritt und gemergte PRs in die ruhige Status-Übersicht schreiben, keine Push-Unterbrechung.

## 2. One-Way-Door-Allowlist (immer P1, nie still entscheiden)

- UI/UX-Richtungswechsel
- XMage-Regelverhalten / Engine-Fork-Änderungen (`moeendres-png/mage`)
- SQLite-Schema / Owner-Datenformate (`#1703`, `#1746`)
- Statistische Schwellen / Qualifikations-Gates
- Externe Daten-Provenienz / Secrets / Sichtbarkeit

Reversible Zwei-Wege-Türen (interne Helfer-Struktur, Fixture-Layout) werden autonom umgesetzt und in P2 dokumentiert.

## 3. Decision-Card-Format (≤ 150 Wörter)

Jede P1-Karte enthält: `decision_id`, `blocked_lanes`, `options` (mindestens 2, z. B. A/B), `recommendation`, `reversibility` (`1-way` | `2-way`), `summary`.

## 4. Issue-Pre-Flight-Gate

Vor jedem Lane-Claim prüft `preflight_issue(title, body, ...)` auf:
- vorhandene Abnahme-Kriterien (`- [ ]` oder `Abnahme:`)
- keine ungelösten One-Way-Door-Ambiguitäten ohne Owner-Entscheid

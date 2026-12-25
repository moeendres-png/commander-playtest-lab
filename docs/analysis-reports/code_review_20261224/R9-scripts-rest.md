# R9-scripts-rest (commit 19b4f191c)

## Findings

### R9-01 P2 BUG  scripts/pilot_decision_report.py:1178-1197
Scenario: a report made with `--games-per-jvm >1` (rows carry `decisions_recorded: False`, no decision
keys) is compared with a normal report. `compare_reports` reads missing keys as 0 (`game_b.get(key, 0)`),
so every decision metric reads "before N -> after 0" and can come out `significant`/CHANGED, with no warning.
(`totals()` handles these rows; `compare_reports` does not.) UNKNOWN turned into 0.
VERIFIED: 12+12 synthetic pairs, `compare_reports(..., primary='spells_cast')` -> before 60.0, after 0.0,
significant True, warnings [].
Fix: in `compare_reports` drop pairs where either row lacks the metric (count them, warn). ~5 lines added.
MATERIAL: no (measurement tool) / yes if its verdict gates a pilot change.

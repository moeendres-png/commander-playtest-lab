# DML-Q1 V2 Schema Clarification (`v2.1-key-contract`) — Effective for New Panels Only

**Date:** 2026-12-13  
**Tracking Issue:** Refs #2108  
**Base Frozen Protocol:** [`lands_6p_b3_frozen_protocol_20261213.md`](./lands_6p_b3_frozen_protocol_20261213.md) (`sha256: 0c13a027f7a56acc85f219fbb27f08de2c1dd9b4af29109f16ca0c72d05d7c0e`)  
**Scope:** Applies **only** to new DML-Q1 V2 diagnostic panels frozen after this commit. The original TAM Panel 1 (`dml-q1-v2-tam-panel-1`, `e196aecf`) remains immutable on `HOLD` and is never regraded against this clarification.

---

## Clarification: `early_3t_g` Boolean & Per-Turn Contract

Per review checkpoint on `e196aecf`:

1. **`early_3t_g.success` (strict `bool`):** Means producing usable `{G}` in **all three** successive tested own main phases (**3/3**).
2. **`early_3t_g.per_turn_success` (strict `list[bool]`, length 3):** Records the three per-turn observations `[t1_success, t2_success, t3_success]`.
3. **`early_3t_g.net_usable_mana` (strict `int`):** Sums the usable `{G}` produced across the three successive tested own main phases separately.
4. **Canonical example:** A Turn-1-tapped green land (e.g., `[false, true, true]`) records:
   - `success = false`
   - `per_turn_success = [false, true, true]`
   - `net_usable_mana = 2`
   - This boolean contract has **no automatic implication for primary `H`** on its own (`H` remains an independent whole-slot judgment sealed before mechanical proof and `K1`–`K4`).
5. **No rubric or scale change:** The DML-Q1 V2 protocol, `H` scale (`0–100` in 5-point increments), band definitions, and qualification gates (`>= 10/12` same H-band and `|ΔH| <= 5`, neither rater strictly higher on `>= 9` cases, zero failed controls, zero unresolved mechanical errors) remain completely unchanged.

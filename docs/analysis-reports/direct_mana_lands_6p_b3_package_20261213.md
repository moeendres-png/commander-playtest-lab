# Pilot Package: Direct Mana Lands (6P / Bracket 3) — Package & Source Lock

**Date:** 2026-12-13  
**Tracking Issue:** Refs #2108  
**Branch:** `gemini/rating-direct-mana-lands-6p-b3`  
**Main Source Lock SHA:** `f0d563fe63b5252515d02609241a0941799fcba4`  
**Table Context:** 6 Players / Bracket 3 (`6P/B3`) — findings apply strictly to `6P/B3` and are not transferred to other player counts or brackets.  
**Decks (strictly separated):**
- **TAM** — `Tam, the Possibility` (`{1}{G}{U}`, color identity `WUBRG`): Planeswalker deck plan (early `{G}{U}` for commander, planeswalkers across all five colors, `{W}{U}{B}{R}{G}` proliferate activation).
- **Chulane** — `Chulane, Teller of Tales` (`{2}{G}{W}{U}`, color identity `GWU`): Ramp, Landfall, and Card Advantage (finite synergies allowed; forced infinite win is not a goal).

---

## 1. Frozen Rubric Status (HOLD Gate)

- **Rubric status on `main` (`f0d563fe63b5252515d02609241a0941799fcba4`):** **MISSING** for `6P/B3` TAM + Chulane.
  - On `main`, only historical Chulane-only rubric v4 artifacts (`2026-12-04`) and provisional v2 files (`2026-12-12`) exist in the file tree; none were opened to preserve strict blindness.
  - Open PRs `#2339` and `#2343` (CCER V3) are marked `Produktion BLOCKED` in their titles and were not opened.
- **Consequence (fail-closed):** No point scale or numeric score is invented. All numeric/categorical card ratings remain `HOLD` (`MISSING_FROZEN_RUBRIC`) until a frozen `6P/B3` rubric is provided.
- **Active scope in this package:** Verifiable **mechanics facts** (`Mechanikfakten`), structured negative control cases (`Negativfälle`), automated validation tests, and blind dual-verification of 12 fresh source cases per commander (12 TAM + 12 Chulane, strictly separated), plus qualitative non-numeric holistic sealing (`H = HOLD_NO_FROZEN_RUBRIC`) and final adjudication.

---

## 2. Overlap Check (Metadata Only)

Checked `gh pr list --state open` and `git ls-remote --heads origin` at `2026-12-13` using metadata only (no rating files, evaluation files, or public diagnosis results opened):

| Open PR | Branch | Scope (from title/branch) | Overlap with `direct-mana-lands-6p-b3` |
|---|---|---|---|
| `#2356` | `dot/cpl-draft-conflict-recovery-20261213` | BUILD draft-conflict recovery UI | None |
| `#2354` | `dot/cpl-rescue-role-study-20261213` | 4P/B3 TAM & Chulane rescue-role candidates | None (different role and player count) |
| `#2352` | `dot/cpl-tier-usage-counts-20261213` | Measured deck usage counts | None |
| `#2350` | `dot/cpl-rating-research-provenance-20261213` | Historical rating research provenance | None |
| `#2343` | `docs/ccer-v3-chatgpt-gegenpruefung-20261212` | CCER V3 counter-check (2026-12-12, BLOCKED) | None |
| `#2341` | `docs/handover-20261212` | Handover package (2026-12-12) | None |
| `#2339` | `docs/ccer-v3-blind-rating-vergleich-20261212` | CCER V3 blind rating comparison (BLOCKED) | None |
| `#2334` | `studio/paired-budget-identity-2226` | Budget-bound paired plan identity | None |
| `#2328` | `audit/block8-tierliste-usage-only-2315` | Tier list usage-only cleanup | None |

**Result:** The pilot role **Direct Mana Lands (`6P/B3`, TAM & Chulane separated)** is unclaimed and free of overlap.

---

## 3. Mechanics Dimensions & Negative Controls Planned

Each candidate land is analyzed strictly on four separate mechanics dimensions:

1. **Color Production Timing (`immediate_colors` vs. `delayed_colors`):** Which colors the land can produce immediately upon entering (Turn 1 / without prior setup) vs. only later (delayed, conditional, fetch/search, filter, or activated).
2. **Entered-Tapped Semantics (`enters_tapped`):** Never (`UNTAPPED`), always (`ALWAYS_TAPPED`), conditional (`CONDITIONAL_UNTAPPED` with explicit condition, including 6P opponent-count semantics), or optional via cost (`OPTIONAL_UNTAPPED_WITH_COST`).
3. **Costs & Prerequisites (`costs_and_prerequisites`):** Life payment, mana activation cost, sacrifice, reveal, basic land count, opponent count (`>= 2` opponents holds easily at 6P start, degrades only if table shrinks to 2 players), bounce/return, charge counters, or other explicit requirements.
4. **Standalone Functionality (`works_standalone`):** Whether the land produces usable mana without other cards on the battlefield, in hand, or in the graveyard.

**Planned Negative Controls (per mechanic):**
- Right color, but too late (e.g., enters tapped unconditionally or delayed fetch-to-battlefield-tapped).
- Colorless mana instead of missing colored mana (e.g., produces `{C}` only, or requires another colored source/filter before producing colors).
- Search to hand instead of mana on the battlefield (e.g., land that tutors a land to hand or cycles instead of directly ramping/fixing mana onto the battlefield).
- Opponent-dependent / conditional untapped failure or non-standalone dependency (e.g., requires another permanent/land/creature to tap for colored mana, or returns a land on entry).

---

## 4. Source Authorities & Blindness Boundaries

- **Oracle & Rules Sources:**
  - Local `data/cards/pilot_card_knowledge.json` (schema `pilot-card-knowledge-1.0.0`, generated `2026-11-12T13:04:40Z`, Scryfall bulk snapshot `2026-11-09`)
  - Local `data/cards/xmage_card_facts.json` (schema `xmage-card-facts-1.0.0`, supplied XMage card repository)
  - Live Scryfall public card API (`https://api.scryfall.com`, accessed `2026-12-13` for Oracle-ID, exact face/Oracle text, and Commander legality verification)
- **Strict Blindness & Privacy:**
  - Owned and purchase cards are treated identically; no ownership, price, EDHREC/Playgroup/decklist usage, guide picks, simulation outputs, or prior ratings enter the neutral assessment packets.
  - No automated EDHREC requests.
  - No private raw packets, collection mappings, prompts, credentials, or personal e-mails are committed.
  - `UNKNOWN` stays `UNKNOWN`.

---

## 5. Milestone Plan

1. **Milestone 1 (this commit):** Package definition, overlap check, source lock, Draft PR (`Refs #2108`).
2. **Milestone 2:** Oracle-verified mechanics facts + negative controls + 12 TAM + 12 Chulane fresh source cases + automated unit tests.
3. **Milestone 3:** Blind dual-assessor verification + sealing proof (status, counts, SHA-256 checksums only; no individual judgments published prior to counter-check opening).
4. **Milestone 4:** Final adjudication, publicly releasable diagnostic mechanics results (`PASS`/`HOLD`), and full handover update in the Draft PR.

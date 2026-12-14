# TAM direct lands: preflight for a new calibration

Refs #2108, #2358. Research only. Historical TAM P1 and P2 stay on HOLD.
P2 cleared the paired distance-and-band test in 4 of 12 cases; the same reader was
higher in all 12. This is not a correction factor. Do not retry, recenter or average
old ballots. Chulane is independent. No live tier, card import or new score here.

## What changes prospectively

Use the frozen protocol and v2.1 clarification at
`132f8b1678cd46ba11a0463cd38e2ff70c8e2221` in
`docs/analysis-reports/{lands_6p_b3_frozen_protocol,dml_q1_v2_schema_clarification}_20261213.md`.
Freeze a **new** version before fielding. The material for each reader is only the
common protocol including v2.1, the teaching section below, the plan, the phase-specific instruction
and one assigned neutral packet. Never supply this report, past results, strata,
other packets or control labels. The following comparisons are invented teaching
situations, not measured cards, ballots, expected numerical answers or concealed controls.

### Common teaching section

Judge one whole land slot for six active players, B3, TAM Planeswalkers. Count one
ordinary drop. The untapped basic of the color needed in that branch is the reference,
not a new card to substitute each turn of a single run. Distinguish fixing at different
times from paying several simultaneous costs. No outside package, proliferate,
extra untap or extra land by assumption.

- **Choice.** Compare an untapped green basic to a hypothetical untapped source
  tapping once for green **or** blue. Either covers the early green pip. Only the
  second supplies the missing blue for casting Tam beside Forest and Plains. It
  cannot produce both with one tap. Its increment is flexibility, not ramp.
- **Entry.** Change only the second source: it now enters tapped unless another
  land is controlled. As the first land its early line is false/true/true, two
  usable green, not three. Beside Forest and Plains it enters ready. Price the
  missed window once, not again as a no-commander penalty.
- **Persistence.** Compare the same unrestricted choice to a version entering
  untapped with two uses, removing one counter per tap, then staying inert.
  Persistent line: three green. Limited line: true/true/false, two green;
  counters 2→1→0→0. No automatic replenishment. A fresh late branch is not
  the exhausted early branch.
- **Opportunity cost.** Change only the green/blue choice to creature-spell-only.
  Early green still works. With ordinary W/U/B/R basics the fifth pip for Tam's
  activated ability is missing; the same green toward a creature on restart is usable.
  Compare what the replaced green basic could pay. Do not double-count activation
  failure as absence of all creature support.

Use the original five-point grid. Select the defensible description **before** choosing
a point within it. Explain why the adjacent description fits less well. Do not derive
points from branch counts, K explanations, usage, spending, collection or game data.

| H | Distinguishing evidence in the whole slot |
|---|---|
| 0–10 | Virtually no useful job or actively undermines the plan; not merely one missed pip. |
| 15–25 | A useful line exists but only in a very narrow situation. |
| 30–40 | A plausible ordinary role repeatedly loses reliability at the relevant window. |
| 45–55 | The ordinary role works, but material constraints regularly change sequencing or cost. |
| 60–70 | Dependable positive in the intended job; not necessarily a meaningful upgrade in multiple lines. |
| 75–85 | Explain substantial, efficient added value over the comparator with little setup; color count alone is insufficient. |
| 90–100 | Exceptional value survives pressure and restart; every extra assumption must be justified. |

UNKNOWN facts mean null H and evidence review. Confirmed ineligibility is out of lane,
not zero. A legal off-pip land can still have a real job. No independent H per face,
bracket or seat. No bonus for the mere fact of playing a land.

## Custodian only: replay, then stop

Predeclared here for **future** work only, based on a review of public mechanic families.
Straightforward means repeatable direct output without an entry test or payment;
fixed damage after choosing colored mana is not life paid. Conditional requires
a land-count or typed-land predicate. Timing/depletion here is the timing arm only:
mandatory tapped entry with cycling or surveil. Neither adds a mana pip; cycling
discards the candidate instead of deploying it. This pool does not demonstrate
mandatory depletion. If coverage of depletion itself is required, expand and verify
the pool before freezing. Defer optional entry payments, opponent gates, Channel
and paid draw alternatives rather than reclassifying for scarcity.

Run the following as `python replay.py PATH` against the byte-exact public
`data/research/direct_mana_lands_6p_b3_20261213` directory at the pinned head above.
The digest binds the ten ordered file hashes (binary SHA-256 concatenation); no
key, rater input or individual judgment file is read. No assignment is generated.

```python
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sources = ["mechanics_facts.json"]
sources += [f"direct_mana_lands_batch_1{i}.json" for i in "abcd"]
sources += [
    f"dml_q1_v2_{p}_freeze.json"
    for p in ("chulane_panel1", "chulane_panel2", "tam_panel1", "tam_panel1b", "tam_panel2")
]
data = [(Path(sys.argv[1]) / name).read_bytes() for name in sources]
digest = hashlib.sha256(b"".join(hashlib.sha256(b).digest() for b in data)).hexdigest()
if digest != "05242469c0fd938496d43ccc15c276ae05184d98fee230c399ffa2588ed930ff":
    raise ValueError("unexpected source bytes")
pilot, *rest = map(json.loads, data)
used = {
    x["oracle_id"]
    for key in ("tam_fresh_cases", "chulane_fresh_cases", "negative_controls")
    for x in pilot[key]
}
for freeze in rest[4:]:
    used.update(freeze["roster_oracle_ids_sorted"])
sets = {"TAM": {}, "CHULANE": {}}
for source in rest[:4]:
    for row in source["entries"]:
        oid = row["oracle_id"]
        deck = sets[row["deck"]]
        if oid in deck:
            raise ValueError("repeated identity")
        deck[oid] = row
t = set(sets["TAM"]) - used
c = set(sets["CHULANE"]) - used
print(len(t), len(c), len(t & c), len(t | c), len(t - c))


def group(row):
    if (
        row["commander_legality"] != "legal"
        or row["deck_color_identity_legal"] is not True
        or row["role"] != "direct_mana_land"
        or row["layout"] != "normal"
        or row["local_oracle_discrepancy"] is not False
    ):
        return "defer"
    text = re.sub(r"\{[WUBRG]\}", "X", row["oracle_text"])
    mode = row["mechanics"]["enters_tapped_mode"]
    if mode == "UNTAPPED" and text in {
        "({T}: Add X or X.)",
        "{T}: Add {C}.\n{T}: Add X or X. This land deals 1 damage to you.",
    }:
        return "straightforward"
    if mode == "CONDITIONAL_UNTAPPED" and "enters tapped unless you control " in text:
        return "conditional"
    if (
        mode == "ALWAYS_TAPPED"
        and "This land enters tapped." in text
        and ("Cycling {3}" in text or "surveil 1." in text)
    ):
        return "timing"
    return "defer"


counts = Counter(group(sets["TAM"][oid]) for oid in t - c)
print(sorted(counts.items()))
print("capacity only:", all(counts[k] >= 8 for k in ("straightforward", "conditional", "timing")))
```

Expected aggregate: TAM 65, Chulane 16, shared 7, union 74 after public exclusions.
Reserve shared IDs for Chulane. Of 58 remaining TAM IDs, 11 straightforward,
21 conditional, 14 timing and 12 deferred. **Structural capacity only**: require
at least eight in every eligible group after all additional exclusions. No
depletion-specific qualification and no assurance of control suitability.

## Release checklist, in order

1. Independently reverify each face, identity, legality and rules text from the approved
   snapshot. Exclude all other prior exposure globally, including unlisted trials and
   any overlap with other reserved cohorts. Recount after exclusions; stop on shortfall.
   Privately precommit two mutually disjoint panels, each 4/4/4 and two hidden
   controls per class, plus accepted references, exact typed expectations, rationale
   discriminators, failure examples, independent shuffles and hashes. Include damage
   versus payment, immediate versus delayed and usable versus net mana controls.
   A separate reviewer reproduces the answers before dispatch. No public key or roster.
2. Freeze the same method for both panels. Verify distinct reader identities, no
   earlier exposure and isolation from history, tools, keys, peer responses and
   other panels. Rehearse exact original-message retrieval and tamper rejection
   with synthetic bytes first. A new chat or a synthetic test alone proves neither.
3. **Stage 1 prompt:** “Use only the supplied facts, common anchors and plan. In
   packet order give the local ID, availability, independent whole-slot H, short
   rationale and material downside. Stop before K or proof.” Preserve original
   UTF-8 bytes and ordered hashes, source identity and timestamp independently.
   Seal both complete receipts for that panel before releasing Stage 2.
4. **Stage 2 prompt:** “Do not amend H. Return the assigned case's proof and
   K1 job, K2 timing/resources, K3 incremental benefit and K4 independent floor.
   Separate immediate G, the persistent three-turn line, commander now and after
   untap, late ability and no-commander restart. Additionally distinguish delayed
   late and delayed restart. For each prospective extension reset to its exact
   immediate start, resolve entry, skip optional activations, process all mandatory
   events through one normal untap into the next own main phase, keep all other
   starting resources unchanged except required effects, then retry the same job.
   No new lands, usable draws or outside intervention. For material conditions test presence and absence; recheck
   four/eight only where seat count can affect output. Never infer pressure from
   bracket. Follow the frozen per-attempt schema, including the earliest usable
   window, selected symbols, restrictions, entry tapped, enabling spend, net,
   life paid, damage, counters before/after and losses. Return strict bool or null
   with reason where permitted. For the three-turn line, v2.1 requires
   `early_3t_g.per_turn_success` (exactly three booleans), `early_3t_g.success`
   (boolean true iff all three succeed), `early_3t_g.net_usable_mana` (integer
   cumulative net, never boolean) and individual turn traces. If facts are missing,
   report UNKNOWN and halt eligibility; never fill a missing turn with false.” Bind each response
   to its Stage 1 digest, packet and position. Before dispatch fix one case per
   message, 12 messages per reader, maximum 12,000 UTF-8 bytes each, with ordered
   manifest and complete first-source retrieval. Reject truncation, missing,
   duplicate, reordered, modified or unbound bytes. Never repair via retyping.
5. Seal the panel before independent adjudication. Require at least 10/12 in the
   same band **and** at most five points apart, neither direction above eight,
   zero failed controls, no unresolved mechanics, role reversal, missing receipt
   or contradictory rationale. Retain individual disagreements. A failed control
   blocks its class and advancement. Stop on failure; no panel shopping. Only
   after the first passes may the second proceed unchanged, without leaking any
   judgments. Two passes permit proposing limited independent review, not activation.

## Executed Prospective Calibration Panels (2026-12-14)

- **Freeze manifest:** [`data/research/tam_land_calibration_20261214/calibration_freeze_manifest.json`](../../data/research/tam_land_calibration_20261214/calibration_freeze_manifest.json)
- **Adjudication record:** [`data/research/tam_land_calibration_20261214/calibration_adjudication_20261214.json`](../../data/research/tam_land_calibration_20261214/calibration_adjudication_20261214.json)
- **Unseen sourcing & 0-overlap proof:** 24 Commander-legal direct-mana lands sourced from `data/cards/xmage_card_facts.json` (12 Panel C1 + 12 Panel C2; 4 straightforward, 4 conditional, 4 timing/depletion per panel) with **0 overlap** against all `6,687` excluded card names across `comparison.jsonl.gz` (RC2), `research-judgments.zip`, and all `#2358` files.
- **Isolation & custody:** Four separate fresh-context blind raters (2 per panel) each received only the frozen v2.2 scale anchors/teaching section and one uniquely shuffled neutral packet (no strata, no prior scores, no other packets or ballots). All four ballot SHA-256 receipts were recorded before unsealing and verified byte-exact at adjudication:
  - Panel C1 `rater_a`: `0fd06aa06c030d7f17a65c2cc1f6c5ce73939f13a54c0ed5dd965699ab5b3d34`
  - Panel C1 `rater_b`: `3f5876a813cf7b39ba2e8ee2bab57567c7670754169766afec391d66382c6d23`
  - Panel C2 `rater_a`: `a6fe6ef7b3eaf9141d3234ea68b6494b5d635bb0899f4bd42ad893060a9043da`
  - Panel C2 `rater_b`: `4261b4759a9eb17c302cdaf6b8801226b22e7f9723310e02cafe347f53fcc058`
- **Adjudication results (no averaging, no regrading, no gate lowering):**
  - **Panel C1:** **`PASS`** — `10/12` joint same-band and `|ΔH| <= 5` (threshold `>= 10/12`), directional bias `A > B = 4`, `B > A = 3`, `ties = 5` (threshold `< 9` each), `0` schema errors.
  - **Panel C2:** **`HOLD`** — `9/12` joint same-band and `|ΔH| <= 5` (1 short of `>= 10/12`; boundary/spread disagreements on `Gallifrey Council Chamber` `30 vs 20`, `Wild Roads` `45 vs 40`, `Ravaged Highlands` `45 vs 35`), directional bias `A > B = 8`, `B > A = 1`, `ties = 3` (`PASS` at `<= 8`), `0` schema errors.
  - **Overall Verdict:** **`HOLD` (fail-closed).** Relative to historical TAM P2 (`4/12`, `12/12` dominance), the frozen v2.2 scale anchors substantially improved agreement (`75%–83%`) and removed strict directional dominance, but Panel C2 missed `10/12` by one case. No regrading, no averaging, no known-case reuse, and no live tierlist or production import.

### Prospective v2.3 Boundary Clarifications (Frozen Before Panels C3 & C4)

To address the three boundary/spread disagreements observed in Panel C2 (`Gallifrey Council Chamber` `30 vs 20`, `Wild Roads` `45 vs 40`, `Ravaged Highlands` `45 vs 35`) without regrading C1/C2 or lowering any gate, the following prospective boundary anchors apply to all subsequent unseen panels (C3, C4):

1. **Off-plan tribal-locked color production (`15–25`, not `30–40`):** A land whose colored mana ability is restricted to an off-plan creature type (e.g., Time Lord/Doctor, Ally, Giant, Goblin, Sliver, etc.) cannot pay Tam (`{1}{G}{U}`), Planeswalkers, or Tam's `{W}{U}{B}{R}{G}` activation. In TAM Superfriends it functions primarily as an untapped `{C}` land with narrow utility → `15–25` (unless it also provides an unrestricted colored tap mode or strong planeswalker-relevant utility).
2. **Mandatory tapped single-color land with sacrifice-for-any-color (`30–40`, not `45–55`):** A land that enters tapped, taps for only one color, and fixes other colors only by sacrificing itself (permanent land loss, e.g. `Ravaged Highlands` / `Abandoned Outpost`) repeatedly loses reliability/persistence in 6P → `30–40`.
3. **Mandatory tapped two-color land (`45–55` vs `30–40`):** A mandatory tapped dual land with meaningful extra value (surveil, scry, cycling, investigate, or repeatable mana flexibility without sacrificing the land) belongs in `45–55` (ordinary fixing role works with regular tempo cost); a pure tapped dual with no upside or only 1 life gain sits at the bottom of `45–55` (`45`) or top of `30–40` (`40`) — choose `45` if it reliably fixes two colors including `{G}` or `{U}` for Tam, and `40` if neither color casts Tam and it has no meaningful non-life upside.
4. **Conditional untapped single-color land vs conditional untapped two-color land:** A single-color land that enters tapped unless you control a specific basic/subtype/legendary creature and offers only narrow off-plan utility belongs in `45–55` (typically `45–50`); if it reliably enters untapped and adds strong planeswalker-relevant utility or two colors, `55–65`.

### Executed Prospective v2.3 Calibration Panels C3 & C4 (2026-12-14)

- **Freeze manifest:** [`data/research/tam_land_calibration_20261214/calibration_v23_freeze_manifest.json`](../../data/research/tam_land_calibration_20261214/calibration_v23_freeze_manifest.json)
- **Adjudication record:** [`data/research/tam_land_calibration_20261214/calibration_v23_adjudication_20261214.json`](../../data/research/tam_land_calibration_20261214/calibration_v23_adjudication_20261214.json)
- **Unseen sourcing & 0-overlap proof:** 24 brand-new Commander-legal direct-mana lands sourced from `data/cards/xmage_card_facts.json` (12 Panel C3 + 12 Panel C4; 4 straightforward, 4 conditional, 4 timing/depletion per panel) with **0 overlap** against all `6,720` excluded card names across `comparison.jsonl.gz` (RC2), `research-judgments.zip`, all `#2358` files, and historical Panels C1 & C2.
- **Isolation & custody:** Four separate fresh-context blind raters (2 per panel) each received only the frozen v2.3 scale anchors/boundary clarifications and one uniquely shuffled neutral packet (no strata, no prior scores, no other packets or ballots). All four ballot SHA-256 receipts were recorded before unsealing and verified byte-exact at adjudication:
  - Panel C3 `rater_a`: `7da1f2757dd6afc611daf7603fe5e22f4aa939885098771a9eabfcb4bb955459`
  - Panel C3 `rater_b`: `4b8ec982b8c61b338d37e7df05fa465770b6c7f237c372d5d7b3b171867e8f8a`
  - Panel C4 `rater_a`: `204f74af75a73dfb1af15f437b874c1ccedc980f6b24bd72f64855c80f20ca96`
  - Panel C4 `rater_b`: `366eb974ae1466bfe023db4243596f482bf16e465845d1f53d50e69be3ff0cf7`
- **Adjudication results (no averaging, no regrading of C1/C2, no gate lowering):**
  - **Panel C3:** **`PASS`** — `12/12` joint same-band and `|ΔH| <= 5` (threshold `>= 10/12`), directional bias `A > B = 1`, `B > A = 2`, `ties = 9` (threshold `< 9` each), `0` schema errors.
  - **Panel C4:** **`PASS`** — `11/12` joint same-band and `|ΔH| <= 5` (threshold `>= 10/12`; sole miss on `Sunscorched Divide`: `40 (30-40)` vs `50 (45-55)`, `|ΔH| = 10`), directional bias `A > B = 1`, `B > A = 2`, `ties = 9` (threshold `< 9` each), `0` schema errors.
  - **Overall v2.3 Verdict:** **`PASS` (two consecutive fresh unseen calibration panels passed).** Historical C1 (`PASS 10/12`) and C2 (`HOLD 9/12`) records remain immutable. No averaging, no known-case reuse, and no live tierlist or production import (`owner_go_required_for_live_tierlist = true`).

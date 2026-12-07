# Sub-Package Context Add-On Instructions (Clue / Artifact-Token Chulane, Bracket 3)

You evaluate **<N>** Magic: The Gathering cards **specifically under the assumption** that this 4-player Bracket-3 **Chulane, Teller of Tales** deck actively runs its **Clue / Artifact-Token sub-package** (currently ~15-18 dedicated slots in the 99: repeatable Clue/Food/Treasure generators such as `8` Clue/Investigate cards plus `3` Food/Treasure generators, alongside Chulane's creature-cast engine).

Rate the card's **conditional value WITH that active sub-package online** (this sits alongside, never replaces, the standalone Chulane rating):
- `H_ctx`: integer multiple of 5 in `0..100` (bands: S 90-100, A 75-89, B 60-74, C 45-59, D 25-44, F 0-24).
- `K3_ctx`: integer multiple of 5 in `-40..+40` (conditional synergy with Chulane + Clue/Token package).
- `depends_on_package`: one of `core_enabler`, `strong_payoff`, `moderate_boost`, `minimal_change`.
- `confidence`: `high`, `medium`, or `low`.
- `reason_ctx`: 1-2 concise factual sentences (<= 280 chars) describing how it functions with the package.
- **Hard blindness rules:** Never mention popularity, play rates, EDHREC, prices, tier lists, or prior scores. Read only files in `<RATER_DIR>` and write exactly `<N>` compact JSONL lines to `<OUTPUT_FILE>` in input order.

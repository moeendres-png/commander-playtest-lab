# Current-main Convoke diagnostic, 2026-12-09

Refs #1981, #1979 and #1528. Owner directed a new run on current main, and closure only if the remaining uncertainty applies solely to the historical data.

## Source lock and procedure

- Lab `7b3c64dd829d97ee6ea55115c411488403ac330c`, tree `719f9611984766336f9168edafa53c7bcd5baa7a`.
- Canonical XMage pin `a321e213c9bec166544153675ec720fcb0fa5b94`. [Release artifact 16304722006, run 48343649804](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/48343649804) ZIP and contained bridge checksum verified. Bridge SHA-256 `9129d6f11368ab7e2fd9a5c5b542ef20ae5473373b76327717de7b80368baa7b`; the running provider handshake returned the same pin.
- `python -m commander_lab.studio --data <private-out> compare-decks`, `--pairs 4 --look-every 4 --base-seed 12060 --rotate-seats --series-id chulane-1981-current --workers 2 --games-per-jvm 4 --record-pilot-audit`; no baseline reuse or mixed provenance. `COMMANDER_LAB_STUDIO_SERIES_POOL=0`, `PYTHONHASHSEED=0`.
- New explicitly derived B36/V40 from tracked Chulane snapshot and §2 of the #1528 plan. Keep B36 ordering; in V40 remove the four named nonlands, increase Forest by two, append Glacial Fortress then Adarkar Wastes. The three opponents were Lorehold Spirit, Animated Army, Token Triumph in that order. SHA-256 input manifest in order: B36 `04d329d6e6fcd7ac4b88cd1f685e6e9995dc55b55c580d020b281b462c002bab`; V40 `8257b6f12f1d035af6f32fad418ae2bb148bb922d3986fd7acd25ede2b505407`; the three opponents `96b61a1f8efc40532eeccb062fda30cefa02f827705d9b593901b07aab83a17f`, `683aa706980a51eca34f51f8e53883e14685a6635f5ea83b74026c6e8a94184f`, `675d9ec47eadd380aa283619e237ada011f1871cb5adc5a0ffd8a284f2949da7`. These are new artifact identities, not claims about the generated historical files.
- Census both arms/all principals from each audit decision: match `target` or `choose_object` and native `context.target_name` naming Convoke (not the parent special mana action). Join `option_id` and metadata object ID to the deciding player's battlefield in the *same* `pilot_state`. Check tapped flag and face-up names versus option label and metadata name. No private contents or item identifiers emitted.

## Observations

| Scope | Completed audits | Convoke creature-choice decisions | Options |
| --- | ---: | ---: | ---: |
| B36 arm | 4 | 21 | 185 |
| V40 arm | 4 | 8 | 30 |
| Total (4 completed pairs, 22,480 decisions overall) | 8 | 29 | 215 |

**0/215** options absent from the deciding actor's battlefield, already tapped or with inconsistent option/metadata IDs. No name mismatch for face-up options; face-down names were not tested. **0/29** unverifiable decisions for the battlefield comparison. No current symptom reproduced within this seed/rotation under the tested pin, bridge and deck composition. This covers the bridge's observed options and same-frame public projection; not an independent native eligibility-set completeness proof, universal no-defect proof, land-count result or qualification.

Historical I168: **UNKNOWN / NOT_RUN**. Original plan and artifacts were not found in accessible locations. Section 5 establishes that the original sample did not create its key; an ordinal from the new diagnostic cannot identify that case. #1524's distinct prior 104-decision corpus is not this run.

Sampler separately: existing merged #1979 verified, 21 local tests; synthetic 480-file mix yielded 240 skipped, identical remaining 240 item mappings and blind sheets, duplicate seats exit 3. No sampler code change. No raw gameplay logs or generated keys are in this report.

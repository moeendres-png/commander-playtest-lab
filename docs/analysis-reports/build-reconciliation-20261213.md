# BUILD and research reconciliation, 13 December 2026

Refs #2123, #2108, #2272. Integration point `934e5ce94c1a5ce5eee6510773b7c1a7bd23f65b`.
This checkpoint does not release a tier, a production import, or a full BUILD acceptance.

## Two formats and their precedence

The three files in the supplied local preview ZIP match the corresponding #2370 files byte for byte.
Chromium loaded the page from loopback and then went offline. Both supplied V1 array files
passed their internal checks. Both object files from #2373 were rejected there, as required.
The separate #2375 viewer at `c6a7d2d0d7ad228755cda3724c7595837a79934e` opened
both original curated files offline after local page load, at 1366×768 and 390×844.
Pagination, reviewed filter, last-ID search and clearing after a one-byte mutation passed.
Direct file navigation was blocked by the managed browser. No direct file result is claimed.

For each commander separately, decode the semicolon CSV as UTF-8 with BOM, key by Oracle-ID,
read V1 rows after the header and key by column zero, then compare to oracle_id in the curated
JSONL. Check duplicate keys before joining. Compare H numerically, keeping null distinct from zero.

| Deck | Equal ID sets across all three | CSV H agrees with curated | V1 H agrees with curated | Reviewed in curated |
| --- | ---: | ---: | ---: | ---: |
| TAM | 1,649/1,649 | 1,649/1,649 | 1,640/1,649 | 577/1,649 |
| Chulane | 5,660/5,660 | 5,660/5,660 | 5,660/5,660 | 442/5,660 |

All V1 names and roles match within each deck. Use the #2373 working H for this six-seat B3
projection. Keep the CSV conditions, historical readings and other non-overlapping evidence
with their own sources. Never manufacture a V1 second reading to encode an adjudication.
The nine V1 TAM holds below are resolved in both the CSV and the curated projection.
The retained decisions follow the individual role and condition, without averaging.

| Card | Working H | Why this decision applies to TAM |
| --- | ---: | --- |
| Gideon's Sacrifice | 60 | One mana redirects damage while a chosen recipient remains available. Later damage can get through after it leaves. |
| Elixir of Immortality | 20 | Life and recycling do not put a blocker or a specific recovery card in hand. |
| Hythonia the Cruel | 30 | A six-mana blocker needs eight further mana for the wipe, which also threatens friendly non-Gorgons. |
| Invasion of Tolvada | 65 | Five mana recovers a suitable nonbattle permanent from the graveyard. Do not assume the siege flips. |
| Guff Rewrites History | 30 | Each player needs a legal target and opponents can benefit from free spells. |
| Amphibian Downpour | 75 | Instant-speed creature interaction scales with earlier spells from any player. Storm copies do not themselves add casts. |
| Enclave Cryptologist | 40 | Early filtering helps, but unassisted net draw requires seven mana invested in a fragile creature. |
| Sphere Grid | 25 | The deck cannot rely on offensive combat damage to establish a defensive counter engine. |
| Echo Mage | 25 | Seven setup mana, two blue for activation, tap readiness and a suitable spell make the first copy expensive. |

A single reading remains a single reading for 1,072/1,649 TAM and 5,218/5,660 Chulane.
The 42 seat examples and #2354's 48 narrow rescue scenarios are separate evidence.
Do not infer B4/B5 rates, pool cohorts, or restrict deck construction. No new usage denominator
or complete current TAM owner list was established here. Independent adjudication of every
remaining case and a freeze are outstanding.

## BUILD observations

At baseline `b22a31883` and the separate #2365 and #2369 heads, Chromium displayed a 100/100
deck and 925/926 pool cards using isolated copies of the Studio store. At 1440×900 and
390×844 there was no document overflow. At 1366×768 the first card top moved from 896 to
703 CSS pixels with #2365. The exposed strip opened the modal after scrolling.
The #2369 dialog exposed 16/16 destinations. Metrics and Cards were exercised at both sizes.
Listing 16 destinations does not demonstrate 16 successful journeys.

On #2364, holding Enter at the quantity limit reversed the edit and could open the adjacent
card. The #2374 regression failed before the fix. In an isolated Chromium fixture, repeated
Enter stopped at the limit, neighbouring row and empty-board fallback in both stack and curve.
Fresh Enter and Space remained functional. The combined #2374 and integration-point tree passed
21 cockpit and workbench tests. Full end-to-end coverage remains open.

Dated attribution: Codex GPT-6 reconciliation and local integration checks, Astra 6.3 Medium
fresh reviews, Sol 6.2 Medium keyboard diagnosis and fix, Terra 6.1 Medium viewport tests,
Luna 6 Medium offline viewer and tests. The original research attribution remains with #2373.

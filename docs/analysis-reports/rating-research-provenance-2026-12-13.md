# Historical rating research: source index and limits

Status: research only. This index does not import historical data or ratings and does not qualify any score.
The [active rating decision](https://github.com/moeendres-png/commander-playtest-lab/issues/2108#issuecomment-7670398860)
keeps independent strength and any future calibrated tiers separate from usage. A historical
composite formula is not a current scoring rule.

| Historical package | Reviewed head | What to keep | Limits before reuse |
| --- | --- | --- | --- |
| [Handoff #2341](https://github.com/moeendres-png/commander-playtest-lab/pull/2341) | `80c84eb07239923e20d50fcb7de08b160b93293c` | Guide pointers, denominator checks, and caveats for truncated bracket lists. | The price report uses Scryfall bulk EUR. Keep Scryfall as the source; the report does not establish a direct native Cardmarket or Germany-only observation. Verify rights, dates, printing, identity, and permissions before importing. |
| [Provenance and validation #2343](https://github.com/moeendres-png/commander-playtest-lab/pull/2343) | `7379afb0550decfb8eff1d4d0049dd6da65ead38` | Phase-A source overlap audit, provenance notes, and historical validator receipts. | The validator result is INVALID, not PASS. The copied comparison references an older #2335 revision and cannot validate the final #2335 head. |
| [Comparison #2339](https://github.com/moeendres-png/commander-playtest-lab/pull/2339) | `1b0b0e355870eacbfe4dee34274a5a14d6702918` | Comparison method and documented limitations, frozen against #2335 at `553980e5f018978b2f6deb348ae8080023236e93`. | Hashes establish file integrity, not blinded exposure. The comparison covers bracket 3–5 at five and six seats and does not establish a calibrated 4–8-player result or independently validated verdicts for every card. |

Keep source families and brackets separate. Name source, date and denominator when measuring
usage; no entry is not a measured zero. Do not copy raw bundles or unresolved records into
operational data, and do not infer calibration from lineage or CI checks. The superseded V2 score artifacts and their closed branches were removed from the
current tree by owner instruction on 2026-12-13; this index keeps only the provenance
limits above. The curated judgments in #2373 are the current research snapshot.

# Refs #2108 · synthetic byte custody rehearsal

Research-only. Run `python -m pytest -q tests/unit/test_synthetic_custody_2108.py`.
No real assignments, ballots, packet identities, answers or existing keys.

Eight artificial session labels × two phase labels. Each source first splits
67,461 bytes into sixteen full 4,096-byte blocks and a final 1,925-byte block.
The source commits a canonical manifest of version, session, phase, size,
whole digest, block size, count and ordered (index, length, digest) tuples.
The receiving side must have the trusted manifest digest separately. It
compares canonical bytes directly and never decodes individual blocks.
Exact reconstruction succeeded for all 16 messages (272 blocks, 1,079,376
bytes). Rejected 224/224 corrupted inputs, including changed bytes, missing
or swapped blocks, duplicate substitution, truncation, newline conversion,
extra or oversize blocks, empty input, session or phase confusion, manifest
edits, and replacement of both bytes and manifest against the old pin.
Two additional out-of-bounds source sizes refused. The 18 pytest cases
contain these checks; they are not 242 independent experiments.

The anchor here is simulated in memory. This does not demonstrate provider
identity, timing, reviewer isolation, signed custody, a real transport, or
an original response beyond any transcript limit. A real custodian must
generate and independently timestamp immutable manifest commitments from
the source emission itself before any new phase, verify the reader can
retrieve every byte through the actual channel, bind exact debiased packet,
protocol, source and per-reviewer isolation commitments, reject replay,
and preserve the embargo across all reviewers. No independent anchor or
unavailable original means STOP, not reconstruction by continuation.

This does not modify the #2396 nonland preregistration. Its mixed packets,
two verified independent model families, independent custodian, required
rules clarification and per-cell escalation remain required. No extension
to other seats or brackets; no production import.

Separately, #2358 land calibration cannot be recovered by this rehearsal.
Use only invented non-roster examples for training, never previous panels.
A neutral rules reviewer and a second independent evaluator should check
the basic-land comparator, entry prerequisites with and without support,
single-tap alternatives, depletion, timing, net mana, life payment versus
damage, simultaneous payment, and commander-absent restart against explicit
resource ledgers. Resolve every factual or interpretive ambiguity and sign
the final wording and exact control schema before any new draw. No target
scores, prior answer exposure, numerical rescaling or gate changes. If
instructions change, precommit a new version, globally exclude exposed IDs
and require two new disjoint balanced panels per affected plan under the
same version. No retroactive qualification of either historical panel.

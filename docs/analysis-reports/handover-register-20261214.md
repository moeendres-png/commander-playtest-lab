# Handover register | 2026-12-14 (Refs #1656, #2108)

Dated inventory so any continuing session can find every input it needs in
this repository, and can tell apart what is deliberately not here. Live
repository state (main head, open PRs/issues, exact-head CI) always wins
over this page; re-check it before acting. This page adds no product
behaviour, no rating, and no gate change.

## Canonical inputs in this repository (verified 2026-12-14)

- Research judgments (provisional, 6-player Bracket 3, no live tier list):
  `data/research/tam-chulane-judgments-20261213/research-judgments.zip`
  (941,452 bytes, SHA-256
  `b1f5c36c5f30e7c6c1b15b73e456e532edd26c2c967d99ba977352d7a74b5499`),
  with `manifest.json` beside it (SHA-256
  `2a40df9f70afd3681162ebb3c77df0fb775685299ef124e99a979bccd507bd53`).
  All eight ZIP members were re-hashed against the manifest: match.
  TAM 1,649 (577 reviewed, 1,072 single) + Chulane 5,660 (442 reviewed,
  5,218 single) = 7,309 records, 6,687 distinct Oracle IDs.
  Report: `docs/analysis-reports/tam-chulane-judgments-2026-12-13.md`.
- Option A follow-up (Refs #2108): the 294-card priority set
  (115 TAM + 179 Chulane) is reproducible deterministically from the ZIP
  above; preregistration and synthetic custody rehearsal are in
  `docs/analysis-reports/option_a_followup_2108.md`,
  `docs/analysis-reports/option-a-seat-controls-20261213.md` and the
  `scripts/analysis/option_a_*.py` helpers with their unit tests.
  Freeze state remains PARTIAL; production import remains blocked until
  the gates in #2108 pass. #2108 stays open.
- Objective evidence (usage, guide, price, reference-deck data) stays in
  the repository data trees and is curated there; superseded score
  artefacts were removed and must not be reintroduced. Simulation
  results never enter any tier list or rating.
- BUILD acceptance evidence is in the analysis reports merged with the
  acceptance work (Refs #2123). PLAY and SIMULATE remain `NOT_RUN` for a
  human-played game; #1662 (first self-played game) is Owner acceptance
  and cannot be self-certified by a session. `NOT_RUN` is not PASS and
  unknown is not 0.
- Draft/HOLD PR #2358 stays untouched until its missing historical
  inputs exist and its gates pass; a green exact-head CI alone does not
  release the HOLD.
- Privacy: the current tree is guarded by
  `tests/unit/test_privacy_sensitive_data.py`. The repository is public
  by Owner decision (Option C); older history is not rewritten without
  an explicit Owner decision. No personal exports, e-mail addresses, or
  real person names belong in new repository content.

## Deliberately not in this repository

These exist only in Owner-side local archives. They are inputs to the
canonical projection above, not additional authority, and must not be
re-uploaded without an Owner decision:

- Source overviews and raw first/second readings behind the ZIP
  (spreadsheet/CSV overviews, raw JSONL working files, an offline
  preview bundle, and superseded intermediate tables kept for
  provenance only). Their SHA-256 values, for identity checks against
  the local archive: TAM overview
  `1875b05187eb4bbee7afe8fac26f6c6ab579524901e53e82dfc0afcde07d5682`,
  Chulane overview
  `cf17d2ae244cb8409f94f9148d1f453a530fca2bb5fd565e6fd0f6599cb1906b`,
  TAM raw JSONL
  `e7f914320785a4e344cdc9ebf54e4e7efc80bbe0dd3d6c8d7239057f0ab92f03`,
  Chulane raw JSONL
  `8acf885822cbdd019022b3d01f6600c9973a2a534d43964a03def2b51bd7be30`.
  The public ZIP is the curated projection; it intentionally excludes
  alternative blind ballots, personal metadata, and raw external
  archives, and blind-study material must stay unexposed to raters.
- Personal deck/collection exports and personal rating runs. In
  particular, the Owner's local TAM exports are not on any session
  machine and are not in this repository; do not invent or reconstruct
  them. A confirmed TAM Owner deck list is likewise not included; the
  dated Chulane list in the judgments directory is the only confirmed
  deck snapshot.
- Dated session prompts and cross-project review notes from
  2026-12-13. They describe a superseded stand (main has moved on);
  the live issues/PRs and this register replace them as handover.

## Continuing work

Claim visibly on the issue before writing code, never edit another
lane's branch, merge serially on collision files, fresh-eye review
before merge, and merge only with green CI on the exact head.
Owner decisions are presented as options with a recommendation;
everything else is finished autonomously and reported with numbers,
SHAs, and links. Open coordination: #1656 (tracking), #2108
(ratings), #1167 (PLAY/SIMULATE overview), #2123 (runtime full test),
#1533 (qualification epoch, sealed only at project completion).

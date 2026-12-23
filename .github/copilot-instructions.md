# Repository deckbuilding scope

Follow `AGENTS.md` for Rules authority, source truth, privacy, CI, and Git governance. For current personal deckbuilding, Chulane pilot or simulation work, also read `docs/OWNER_DECK_FOCUS_CURRENT.md`. For Commander Studio work (deck building, simulating, playing) read the charter `docs/STUDIO_CHARTA_V2.md` with the decision register `docs/OWNER_DECISIONS_STUDIO_20261118.md` (with its older part `docs/OWNER_DECISIONS_STUDIO_20261112.md`) and `docs/STUDIO_AGENT_ONBOARDING.md` first.

**Only Chulane, Teller of Tales** is the active owner-deck focus. Canonical candidate: `data/decks/deckbau/chulane_current.json`. Historical RogShai data remains regression-only; do not resume RogShai optimization or read `data/collections/**` in the Chulane lane. No direct main commits or XMage repins.

Working with the other agents (`AGENTS.md` §11): start with `python3 .claude/skills/lab-ops/scripts/team.py state`, claim with `team.py claim`, and put ideas, plans, references, research, results and lessons on the board with `team.py share`. Without the script, write the `team` block by hand (`docs/STUDIO_AGENT_ONBOARDING.md`, section 2).

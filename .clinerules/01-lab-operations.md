# Cline operating notes

The binding rules are in the repository-root `AGENTS.md`, which Cline loads natively.
For owner-deck building/evaluation, read `docs/OWNER_DECK_FOCUS_CURRENT.md`: Chulane only, not RogShai. Do not read `data/collections/**`.

Cline is a worker (`AGENTS.md` §6): own branch `cline/<topic>`, draft PR, never merge,
no Owner-only decisions, no edits to sealed evidence under `qualification/`.

Model and effort:
- Use the highest reasoning effort the Cline model settings offer (never below `high`).
  Cline sets effort in its UI model settings, so this file states the expectation: check it first.
- Use Plan mode to analyse, then Act mode to change.
- Before a matching task load its skill file (`.claude/skills/<name>/SKILL.md`) and say which one you loaded.
- Prefer the deterministic scripts over improvising: `python3 .claude/skills/lab-ops/scripts/gh_ops.py brief`
  (PR/CI status), `pb03_packet.py`, `real_rows.py`.
- Request budget: batch reads, fewer bigger steps, one test command per surface, one job at a time,
  no parallel runs. A quota refusal ends the run: checkpoint, stop; never switch models.

Working with the other agents (`AGENTS.md` §11): start with `python3 .claude/skills/lab-ops/scripts/team.py state`,
claim with `team.py claim`, put everything others can use on the board with `team.py share`.

Practical points an outside agent does not know:
- Setup (Python 3.12): `pip install --require-hashes -r requirements/lock.txt`, then
  `pip install --no-deps -e .`. Java 17 + Maven only for `engine-bridge/` work.
- Before every push: `ruff check`, `ruff format --check` and the affected tests
  (`python -m pytest -q <path>`).
- Dirty worktrees in `pytest`: `tests/conftest.py` makes `technical_truth` see a clean tracked tree, and the old tool-service guard `stale canonical inputs` was removed; only `tests/unit/test_packaging_smoke.py` still needs `src` edits committed (it compares the wheel with the committed source).
- A change to `.github/workflows/production-qualification.yml` needs its digest updated in
  `WS17_SHA256SUMS` (`tests/qualification/test_ws17_qualification.py`).
- CI `ci-definition-integrity-shadow` is green with a warning and a report when gate tests or
  workflows change (a review request, not a PASS); red means a violation or an unclear result;
  required checks are `quality`, `security`, `infrastructure`.
- Report only what you ran yourself; a red test is reported with its output, never skipped.

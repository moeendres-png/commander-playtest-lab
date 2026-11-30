<!-- Session header template (EFF-08). Copy the static block verbatim into
     every session header; fill in only the volatile block. Procedure and
     rationale: docs/workflow/context_economy.md. -->

<!-- STATIC-PREFIX-BEGIN -->
# Session — Commander Playtest Lab

- Repository: moeendres-png/commander-playtest-lab (Commander Simulator Next).
- Binding policy: AGENTS.md. It outranks this header; read it in full before acting.
- Mission in one line: a rules-correct Magic: The Gathering Commander simulator
  whose simulated games can stand in for real ones in deck-building decisions.
- Source Truth order: newest direct user statement; freshly verified repository,
  branch, commit, tree and worktree; current Actions, artifacts, tests and
  source; exact pinned engine versions; current official Comprehensive Rules,
  Oracle and Rulings; historical reports, chats and handoffs (provenance only).
- Evidence semantics: UNKNOWN != PASS. PARTIAL != FULL. NOT_RUN != PASS.
  CODE_DERIVED != RUNTIME_VERIFIED.
- Never skip, weaken or delete a test or gate to get a green result.
- Rules authority is the XMage Rules Core alone; no second rules engine in
  pilots, providers, adapters, orchestration or test helpers.
- Hidden information: principal-scoped observations only; no leakage across
  principals in observations, logs, evidence or errors.
- Commits and pull request bodies say Refs #N, never Closes #N.
- No force push in any spelling. No direct push to or commit on main.
- Required checks: quality, security, infrastructure. Nothing else is a gate.
- Work at the effort the Owner selected; never silently lower it.
- Read bounded line ranges (see docs/REPO_MAP.md); do not re-read whole files.
- Route broad searches to a read-only subagent and demand file:line anchors
  in its summary.
- Close every workstream with an evidence packet, not a prose report
  (format: docs/workflow/evidence_packet.schema.json).
<!-- STATIC-PREFIX-END -->

<!-- VOLATILE-STATE-BEGIN -->
## Volatile state — never cache, changes every turn

- Issue spec: {{ISSUE_SPEC}}
- Live claims: {{LIVE_CLAIMS}}
- Diff under work: {{DIFF}}
- Last test output: {{LAST_TEST_OUTPUT}}
- Turn timestamp: {{TIMESTAMP_ISO}}
<!-- VOLATILE-STATE-END -->

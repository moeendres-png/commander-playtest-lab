# Research Guardrails & Do-Not-Build Reference (#1977)

Binding guardrails extracted from the 2026-11-28 PLAY/SIMULATE research review:

1. **Single Rules Authority:** XMage (`engine-bridge/`) is the sole rules authority (`AGENTS.md` §2). Never re-implement MTG rules, legality, mana calculation, or combat resolution in Python or JavaScript.
2. **No Fabricated UI State:** Never guess or synthesize unpublished engine fields (no client-side open-mana guessing, no fabricated loss reasons, no hidden-information leakage).
3. **Truthful Labels:** Every simulation metric remains `SIMULATED_RESULT` (`weight = 0` in tier lists), with explicit `n/N`, cohort separation, and `BRIDGE_AHEAD_OF_QUALIFICATION` disclosure when unsealed.
4. **No Unapproved Scope:** No scraping without a public API, no personal data or pricing leakage outside the scoped TAM purchase list, and no silent weakening of CI/qualification gates.

Refs #1977, #1167

# XMage bridge integration point

## Pin authority

The sole machine-readable authority for the current XMage pin is
`config/rules_engines.json` (`primary_engine`: compatibility-fork repository,
commit, `source_archive`, license; `protocol_version` for the current Lab
bridge protocol). This README must not restate the commit or the protocol
version and must not be read as a second pin source. If this file and the
manifest ever disagree, the manifest wins and this file is stale.

## Where the integration lives

The Lab-owned Java bridge lives under `engine-bridge/` and identifies the real provider as
`engine=xmage`, `runtime_kind=external_rules_engine`. How to build and start it:
`docs/engine_setup.md`. What the bridge can do is stated by machine-readable capability truth in
`config/rules_engines.json`, not by this file. Mock bridges and fixtures never substitute for real
XMage execution.

## Historical provenance

`docs/J_P3_PROVIDER_DECISION.json` records the state before the production bridge existed and must
not be rewritten to describe later milestones.

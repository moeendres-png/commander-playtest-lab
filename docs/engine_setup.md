# External rules-engine setup

## Status of this repository

Current provider truth is `XMAGE_SELECTED`: XMage was selected at the Owner-signed Architecture Freeze (2026-10-10), and the D5 runtime switch made the XMage full-game lane the launched production runtime. Start it with the bridge's single argument `full-game` (for example `ENGINE_START_COMMAND="java -jar <bridge.jar> full-game"`); any other argument shape starts the historical B4-D compatibility bridge, which is not the production runtime. XMage is the only rules engine: Forge was removed from the Lab (Owner decision 2026-10-13); its historical evidence stays in the sealed records. Phase 8.5 prepared an earlier runtime path and remains historical provenance only.

## Pinned providers

| Candidate role | Provider | Current evidence pin (authority) | License | Current status |
|---|---|---|---|---|
| Production Provider | XMage | `primary_engine` in `config/rules_engines.json` (fork pin) | MIT | `FULL_GAME_LANE_PRODUCTION_PROVIDER` |

Do not copy commits out of the manifest into this table: the manifest is the sole
pin authority (see its `authority_note`). Superseded pins — the J-P3
`xmage_1.4.60V3` line — remain provenance
only in `docs/J_P3_PROVIDER_DECISION.json`, the Phase-8.5 artifacts, and
`historical_phase85` in the manifest.

XMage is the production provider and the only rules engine.
`docs/J_P3_PROVIDER_DECISION.json` is the historical decision record;
`config/rules_engines.json` is the current machine-readable truth
(`provider_decision: XMAGE_SELECTED`, `current_runtime.provider_selected: true`,
`architecture_freeze`).

## Prerequisites

- Git
- a JDK; JDK 21 is the common supported development baseline
- Maven 3.9.16 or the repository Maven wrapper
- Python 3.12+
- network access to GitHub and Maven Central for a source build
- optional Docker/Compose for the container path
- enough disk space for engine source, Maven dependencies and build products

## Local source build

Linux:

```bash
cp .env.example .env
export ENGINE_PROVIDER=xmage
./scripts/bootstrap_engine_linux.sh
```

macOS:

```bash
export ENGINE_PROVIDER=xmage
./scripts/bootstrap_engine_macos.sh
```

Windows PowerShell:

```powershell
$env:ENGINE_PROVIDER="xmage"
.\scripts\bootstrap_engine_windows.ps1
```

The bootstrap is idempotent, verifies the pinned Git commit and uses a project
Maven wrapper when present. If Maven is absent, the Unix bootstrap downloads
Maven 3.9.16 locally and verifies the official SHA-512 sidecar before extraction.

## External bridge requirement

Building the upstream engine does not by itself create the Commander Lab JSONL
bridge. Configure a provider-specific bridge command that binds the upstream
engine to `schemas/engine_adapter_protocol.schema.json`:

```bash
export ENGINE_START_COMMAND='java -jar /path/to/commander-lab-xmage-bridge.jar full-game'
export ENGINE_PROVIDER=xmage
export ENGINE_MODE=external
./scripts/verify_engine.sh
```

The bridge JAR starts only with a lane name: `full-game` (the product lane), `midgame`,
`legacy-jsonl` (the older Protocol-2 lane, some of whose seats answer with defaults; used by the
external engine integration through `COMMANDER_LAB_XMAGE_BRIDGE_CMD`), `full-game-replay <export>`
or `phase6 <input> <output>`. Without one it exits with code 2 and answers nothing.

The bridge is healthy only after an external capability handshake. Merely
starting XMage, a mock, or the Tactical Oracle is insufficient.

## Docker

The supported container path resolves engine identity from
`config/rules_engines.json` (the sole pin authority) at build time. Never copy
a commit SHA into a Docker command: run the wrapper, which derives the
canonical provider repository, commit and bridge protocol version and exports
them for `docker-compose.engine.yml` build-arg
interpolation (`--profile` still selects the requested service):

```bash
export ENGINE_START_COMMAND='java -jar /workspace/vendor/engine-binaries/xmage/bridge.jar full-game'
./scripts/docker_build_engine.sh xmage build
./scripts/docker_build_engine.sh xmage up
```

The dev container (`.devcontainer/devcontainer.json`) holds no pin either: it
takes the build arguments from the environment of the process that opens it, so
export them first and start the editor from that shell:

```bash
set -a; eval "$(python3 scripts/docker_resolve_engine_pin.py --provider xmage)"; set +a
code .
```

A plain `docker compose -f docker-compose.engine.yml --profile xmage build`
without the wrapper fails closed (the required build variables are unset)
instead of materializing a stale engine. The Dockerfiles declare their build
args without defaults and re-validate repository shape, full 40-hex commit and
provider match at materialization time, then record what was built in
`/opt/engine-provenance.json`. At container start the entrypoint unconditionally
verifies that record against the mounted manifest (provider, repository,
commit, protocol) and refuses to start when identity cannot be proven or
contradicts authority — missing record, missing manifest, missing gate
tooling, unknown provider, or any mismatch all stop startup non-zero. A failed
external start never silently falls back; the bridge handshake additionally
enforces provider identity and bridge protocol version at runtime (see Start,
status and stop).

Inspect what an image actually materialized (provenance is also printed during
`docker build`). The `--entrypoint` override is required because the image
entrypoint unconditionally demands `ENGINE_START_COMMAND` and ignores
container arguments:

```bash
docker run --rm --entrypoint cat <image> /opt/engine-provenance.json
docker run --rm --entrypoint git <image> -C /opt/engine-source rev-parse HEAD
```

A failed external start never silently falls back; the bridge handshake still
enforces provider identity and bridge protocol version at runtime (see Start,
status and stop).

Historical note: Docker was not available in the Phase-8.5 build container, so
the Phase-8.5 Dockerfiles were prepared but not executed there. WS-A1D
re-pinned the container path to manifest authority; whether an image was
actually materialized during WS-A1D is recorded in the workstream handoff, not
here. No container build output is Rules behavior evidence.

## Offline mode

Already downloaded inputs may be supplied through:

```bash
export ENGINE_SOURCE_PATH=/absolute/path/to/pinned/source
export ENGINE_BINARY_PATH=/absolute/path/to/verified/binaries
```

or placed below `vendor/engine-source/<provider>` and
`vendor/engine-binaries/<provider>`. Presence does not imply verification; run
`./scripts/verify_engine.sh`.

## Start, status and stop

```bash
./scripts/verify_engine.sh       # start, handshake and stop once
# The start_engine.sh / stop_engine.sh supervisor scripts and the engine-status command were removed.
```

A failed external start never silently falls back. Tactical fallback requires an
explicit separate configuration and cannot produce external validation.

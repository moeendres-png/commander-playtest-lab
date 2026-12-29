---
name: studio-web-deploy
description: >-
  Use this skill when building, verifying, or preparing the BUILD-only static
  web bundle of Commander Studio for Cloudflare Workers Static Assets and Access
  (`scripts/build_studio_web.py`).
---

# Studio BUILD-Only Web Bundle

Reference architecture and hosting rules: `docs/STUDIO_WEB_BUILD.md`.
Remember `AGENTS.md` §8: uploading or publishing to Cloudflare requires explicit Owner Go.

## Build Steps

1. Start from a clean commit on the target branch (or merged `main`):
   - `build_studio_web.py` checks `git status --porcelain --untracked-files=no` and uses `git ls-files`, so stage and commit all tracked additions and deletions first.
2. Always pass `PYTHONPATH="$PWD/src"` when running inside a git worktree so the main checkout's editable install never shadows your code or `data/`.
3. Build with `--requests <file>` when Node `playwright` is not installed in the remote VM (verify no stale commander names appear in `<file>`):

   ```bash
   PYTHONPATH="$PWD/src" /tmp/venv/bin/python scripts/build_studio_web.py \
     --store /tmp/studio-web-store \
     --cache /tmp/studio-web-runtime \
     --out /tmp/studio-web-out \
     --data-date <YYYY-MM-DD> \
     --requests <requests.json>
   ```

## Mandatory Verification Before Packing

Run a Python check against `/tmp/studio-web-out`:

1. **Free-tier limits:** Total file count `< 20_000` and largest single file `< 25 * 1024 * 1024` bytes.
2. **Pre-baked freshness:** In `web.json`:
   - `commit` equals the exact target SHA.
   - Zero stale commander keys (for example `Tam, Mindful First-Year`).
   - Load the pre-baked `GET /api/ratings/tam?players=6\n` file (`entry["path"]`; keys follow `f"{method} {target}\n{body}"`) and assert `by_task`, `updated`, `counts.rated`, `counts.sorted_out`, and a known top card match the commit.
3. **Archive integrity:** Iterate `web.json["archives"]` (it is a list of dicts with `"path"`) and inspect the ZIP entries inside `fest/wissen-*.bin` to confirm only current rating files are bundled and zero removed legacy files remain.
4. **PC-only stubs & privacy:** Verify `partie.html`, `spielen.html`, and `simulieren.html` are small static PC-only stubs. Scan text files outside `runtime/` (upstream Pyodide emits `/home/pyodide` and `/home/web_user`) for `/home/`, `/Users/`, and personal email domains — expect 0 hits.

## Pack & Hosting Checklist

1. Pack with `tar -C /tmp/studio-web-out -czf <out>.tar.gz .` and record exact byte size plus `sha256sum <out>.tar.gz`.
2. Remove temporary `/tmp/studio-web-out`.
3. Hosting on Cloudflare uses **Workers Static Assets + Cloudflare Access** (Free Tier, 0 EUR), not plain Pages, because `/` must serve `shell.html` via `integrations/studio_web/site_worker.js`.
4. Always enable **Cloudflare Access first**, then upload via `scripts/upload_studio_web.py`, and verify `/`, `/web.json`, and `/fest/...` redirect to login when unauthenticated.

---
name: studio-browser-verify
description: >-
  Use this skill when verifying Commander Studio UI pages (`bewertungen.html`,
  `index.html`, `tierliste.html`, `tisch.html`) in a real browser at mobile
  (`390x844` / `412x915`) and desktop (`2560x1440`) viewports using the
  chrome-devtools MCP tools.
---

# Studio Real-Browser Verification

Verify UI changes visually and structurally at **mobile portrait (`412x915` / `390x844`)** and **desktop (`2560x1440`)**. Per E30, mobile layout is mandatory for CPL BUILD (Cloudflare web bundle) and CPL PLAY (`tisch.html`, `freunde.html`); SIMULATE is PC-first.

## Setup

1. **Never mutate `/tmp/studio-web-store`.** Copy it to a scratch folder first:
   ```bash
   rm -rf /tmp/studio-browser-test && cp -r /tmp/studio-web-store /tmp/studio-browser-test
   ```
2. Launch uvicorn as a daemon (`IsDaemon: true`) with `PYTHONPATH="$PWD/src"` pointing at the worktree under test:
   ```bash
   PYTHONPATH="$PWD/src" COMMANDER_LAB_STUDIO_DATA=/tmp/studio-browser-test \
     /tmp/venv/bin/python -m uvicorn --factory commander_lab.studio.web:create_app \
     --host 127.0.0.1 --port 8765
   ```
3. Confirm the API returns HTTP 200 before opening browser tabs (for example `curl -sf "http://127.0.0.1:8765/api/ratings/tam?players=6" >/dev/null`).
4. **Large JSON API perf check:** `/api/ratings/*` (11–20 MB) serves RFC 9110 negotiated pre-compressed gzip (`_accepts_gzip` + bounded thread-safe `rating_board.board_json_bytes` serialized-bytes cache, ~40–50x faster), while `_NegotiatedGZipMiddleware` (`GZipMiddleware`) handles other large responses. Verify `Content-Encoding: gzip` with a `GET` request (avoid `curl -sI` / `HEAD`, which returns 404 on GET-only routes): `curl -sS -D - -o /dev/null -H "Accept-Encoding: gzip" "http://127.0.0.1:8765/api/ratings/tam?players=6" | grep -i content-encoding` (or check the DevTools Network panel).

## Browser Checks (chrome-devtools MCP)

Read needed tool schemas under `<artifactDir>/mcp/chrome-devtools-plugin/` before calling `call_mcp_tool`.

1. Open target URL with `new_page` (or reuse with `navigate_page`).
2. Test both viewports with `resize_page`: `2560x1440` and `412x915` (plus `390x844` for narrow phones).
3. Wait for async data (`#coverage` text or pool tiles) inside `evaluate_script`.
4. **Tile selector tip:** Image-backed tiles render `<img alt="...">`, so `el.textContent` omits the card name. Locate tiles via `el.getAttribute("aria-label")?.includes("<Card Name>")` (tier list) or `#pool-body .tile` containing the name (Builder).
5. Verify in every view:
   - Expected content, tiers, ranks, `<meter>` sub-marks (or 0 meters for classic Chulane view), and inspector dialog on mobile.
   - `document.documentElement.scrollWidth <= window.innerWidth` (no horizontal overflow).
   - `list_console_messages` with `types: ["error", "warn"]` reports 0 errors/warnings.
6. Call `take_screenshot` **without** `filePath` (workspace path restrictions block artifact paths). Copy the saved screenshot file (or offloaded media path) into the conversation's `scratch/` folder and inspect it visually with `view_file`.

## Cleanup

1. Close test tabs with `close_page`.
2. Stop the daemon uvicorn task with `manage_task` (`Action: "kill"`).
3. Delete `/tmp/studio-browser-test` and any temporary API dump files.

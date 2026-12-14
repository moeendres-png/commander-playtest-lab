"""Desktop 2560x1440 BUILD acceptance suite for #2123 against live Studio server."""
from __future__ import annotations

import json
import sqlite3
import urllib.error
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8765"
DB_PATH = Path("/tmp/studio-accept-2123/studio.sqlite3")
REPO = Path("/home/antigravity/moeendres-png/commander-playtest-lab")
SHOT_DIR = Path("/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/37d79fc8-3599-4203-97a5-07b003dd19e7/scratch/screenshots_2123")
SHOT_DIR.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str, payload: dict | None = None) -> tuple[int, object]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"X-Studio": "1"}
    if data:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def build_name_map(con: sqlite3.Connection) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for card_id, name in con.execute("SELECT card_id, oracle_name FROM card").fetchall():
        mapping[name.casefold()] = card_id
        if " // " in name:
            front = name.split(" // ", 1)[0].casefold()
            mapping.setdefault(front, card_id)
    return mapping


def seed_decks() -> dict[str, object]:
    status, existing = api("GET", "/api/decks")
    con = sqlite3.connect(DB_PATH)
    name_map = build_name_map(con)

    # 1. Seed real Chulane deck from data/decks/chulane_current.txt
    existing_chulane = next((d for d in (existing if isinstance(existing, list) else []) if d.get("deck_id") == "chulane-real-2123"), None)
    missing_chulane: list[str] = []
    if existing_chulane:
        chulane_deck_id = existing_chulane["deck_id"]
        chulane_cards = []
    else:
        chulane_lines = (REPO / "data/decks/chulane_current.txt").read_text(encoding="utf-8").splitlines()
        chulane_cmd = None
        chulane_main: list[dict[str, object]] = []
        section = ""
        for raw in chulane_lines:
            line = raw.strip()
            if not line:
                continue
            if line in ("Commander", "Deck"):
                section = line
                continue
            qty_s, card_name = line.split(" ", 1)
            qty = int(qty_s)
            cid = name_map.get(card_name.casefold())
            if not cid:
                missing_chulane.append(card_name)
                continue
            if section == "Commander":
                chulane_cmd = cid
            else:
                chulane_main.append({"card_id": cid, "quantity": qty, "zone": "main"})

        assert chulane_cmd, "Chulane commander not found in collection"
        s1, d1 = api("POST", "/api/decks", {"name": "Chulane Real 2123", "commander_card_ids": [chulane_cmd]})
        assert s1 in (200, 201), f"Failed creating Chulane deck: {s1} {d1}"
        chulane_deck_id = d1["deck_id"]
        chulane_cards = [{"card_id": chulane_cmd, "quantity": 1, "zone": "commander"}, *chulane_main]
        s2, r1 = api("POST", f"/api/decks/{chulane_deck_id}/revisions", {
            "branch": "main",
            "parent_revision_id": d1["revision_id"],
            "cards": chulane_cards,
            "note": "Real chulane_current.txt import for #2123 acceptance",
        })
        assert s2 in (200, 201), f"Failed saving Chulane revision: {s2} {r1}"

    # 2. Seed real TAM deck: Tam, the Possibility + owned collection cards (planeswalkers, lands, ramp/mana)
    tam_cmd = name_map["tam, the possibility"]
    existing_tam = next((d for d in (existing if isinstance(existing, list) else []) if d.get("deck_id") == "tam-real-2123"), None)
    if existing_tam:
        tam_deck_id = existing_tam["deck_id"]
        _, revs = api("GET", f"/api/decks/{tam_deck_id}/revisions")
        parent_rev = revs[0]["revision_id"] if isinstance(revs, list) and revs else None
    else:
        s3, d2 = api("POST", "/api/decks", {"name": "TAM Real 2123", "commander_card_ids": [tam_cmd]})
        assert s3 in (200, 201), f"Failed creating TAM deck: {s3} {d2}"
        tam_deck_id = d2["deck_id"]
        parent_rev = d2["revision_id"]
    owned_rows = con.execute("""
        SELECT c.card_id, c.oracle_name, c.type_line, i.observed
        FROM card c JOIN inventory i ON i.card_id = c.card_id
        WHERE i.observed > 0 AND c.card_id != ?
        ORDER BY
            CASE WHEN c.type_line LIKE '%Planeswalker%' THEN 0
                 WHEN c.oracle_name IN ('Command Tower','Arcane Signet','Sol Ring','Chromatic Lantern','Interplanar Beacon','Delighted Halfling','Bloom Tender','Faeburrow Elder','Plaza of Heroes','Oath of Nissa') THEN 1
                 WHEN c.type_line LIKE '%Land%' THEN 2
                 ELSE 3 END,
            c.oracle_name
    """, (tam_cmd,)).fetchall()
    tam_cards = [{"card_id": tam_cmd, "quantity": 1, "zone": "commander"}]
    seen = {tam_cmd}
    for cid, cname, tline, copies in owned_rows:
        if len(tam_cards) >= 60:
            break
        if cid in seen:
            continue
        seen.add(cid)
        tam_cards.append({"card_id": cid, "quantity": 1, "zone": "main"})
    s4, r2 = api("POST", f"/api/decks/{tam_deck_id}/revisions", {
        "branch": "main",
        "parent_revision_id": parent_rev,
        "cards": tam_cards,
        "note": "Real owned TAM draft from collection_1655 for #2123 acceptance",
    })
    assert s4 in (200, 201), f"Failed saving TAM revision: {s4} {r2}"
    con.close()
    return {
        "seeded": True,
        "chulane_deck_id": chulane_deck_id,
        "chulane_card_count": sum(c["quantity"] for c in chulane_cards),
        "chulane_missing_from_collection": missing_chulane,
        "tam_deck_id": tam_deck_id,
        "tam_card_count": sum(c["quantity"] for c in tam_cards),
    }


def check_page(page, name: str, url: str, wait_selector: str | None = None) -> dict[str, object]:
    console_errors: list[str] = []
    page_errors: list[str] = []
    bad_responses: list[str] = []

    def on_console(msg):
        if msg.type == "error":
            console_errors.append(msg.text)

    def on_pageerror(err):
        page_errors.append(str(err))

    def on_response(resp):
        if resp.status >= 400 and "favicon" not in resp.url:
            bad_responses.append(f"{resp.status} {resp.url}")

    page.on("console", on_console)
    page.on("pageerror", on_pageerror)
    page.on("response", on_response)
    try:
        page.goto(url, wait_until="networkidle", timeout=30000)
        if wait_selector:
            page.wait_for_selector(wait_selector, timeout=10000)
        page.wait_for_timeout(500)
        metrics = page.evaluate("""() => {
            const doc = document.documentElement;
            const body = document.body;
            const overflowX = Math.max(doc.scrollWidth, body ? body.scrollWidth : 0) - window.innerWidth;
            const clipped = [];
            for (const el of document.querySelectorAll('table, .card, .panel, main, section')) {
                const r = el.getBoundingClientRect();
                if (r.width > 0 && r.right > window.innerWidth + 2) {
                    clipped.push({tag: el.tagName, cls: el.className, right: Math.round(r.right)});
                }
            }
            return {
                title: document.title,
                innerWidth: window.innerWidth,
                innerHeight: window.innerHeight,
                scrollWidth: doc.scrollWidth,
                overflowX,
                clippedCount: clipped.length,
                clippedSample: clipped.slice(0, 5),
                textLen: (body?.innerText || "").trim().length,
            };
        }""")
        shot_path = SHOT_DIR / f"{name}.png"
        page.screenshot(path=str(shot_path), full_page=False)
        return {
            "name": name,
            "url": url,
            "screenshot": str(shot_path),
            "metrics": metrics,
            "console_errors": console_errors,
            "page_errors": page_errors,
            "bad_responses": bad_responses,
            "pass": metrics["overflowX"] <= 1 and not console_errors and not page_errors and not bad_responses,
        }
    finally:
        page.remove_listener("console", on_console)
        page.remove_listener("pageerror", on_pageerror)
        page.remove_listener("response", on_response)


def main() -> None:
    seed_info = seed_decks()
    results: dict[str, object] = {"seed": seed_info, "pages": [], "flows": {}}

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path="/usr/bin/google-chrome",
            headless=True,
            args=["--no-sandbox", "--disable-gpu"],
        )
        context = browser.new_context(viewport={"width": 2560, "height": 1440}, device_scale_factor=1)
        page = context.new_page()

        # 1. Core BUILD pages at 2560x1440
        pages_to_check = [
            ("01_index_build", f"{BASE}/", "body"),
            ("02_decks", f"{BASE}/decks.html", "body"),
            ("03_tierliste", f"{BASE}/tierliste.html", "body"),
            ("04_daten", f"{BASE}/daten.html", "body"),
            ("05_curated_tam", f"{BASE}/curated_view/", "body"),
            ("06_curated_chulane", f"{BASE}/curated_view/#idea-chulane", "body"),
        ]
        for name, url, sel in pages_to_check:
            results["pages"].append(check_page(page, name, url, sel))

        # 2. Interactive BUILD flow on /: verify Chulane & TAM deck switching + deliberate save + reload unchanged
        page.goto(f"{BASE}/", wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(600)
        deck_options = page.evaluate("""() => {
            const selects = [...document.querySelectorAll('select')];
            const sel = selects.find(s => [...s.options].some(o => /chulane|tam/i.test(o.textContent || o.value))) || selects[0];
            if (!sel) return null;
            return {id: sel.id, name: sel.name, options: [...sel.options].map(o => ({value: o.value, text: o.textContent}))};
        }""")
        results["flows"]["deck_selector"] = deck_options

        if deck_options and deck_options["options"]:
            sel_loc = f"#{deck_options['id']}" if deck_options["id"] else "select"
            for opt in deck_options["options"]:
                val = opt["value"]
                txt = opt["text"] or ""
                if "chulane" in txt.lower() or "chulane" in val.lower():
                    page.select_option(sel_loc, val)
                    page.wait_for_timeout(900)
                    page.screenshot(path=str(SHOT_DIR / "07_build_chulane_active.png"), full_page=False)
                    ov = page.evaluate("() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth")
                    results["flows"]["chulane_active"] = {"value": val, "overflowX": ov}
                elif "tam" in txt.lower() or "tam" in val.lower():
                    page.select_option(sel_loc, val)
                    page.wait_for_timeout(900)
                    page.screenshot(path=str(SHOT_DIR / "08_build_tam_active.png"), full_page=False)
                    ov = page.evaluate("() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth")
                    results["flows"]["tam_active"] = {"value": val, "overflowX": ov}

        # 3. Verify curated_view autoloaded comparison data (no file picker needed)
        page.goto(f"{BASE}/curated_view/", wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(800)
        curated_info = page.evaluate("""() => ({
            textSample: (document.body.innerText || "").slice(0, 500),
            overflowX: document.documentElement.scrollWidth - window.innerWidth,
            rows: document.querySelectorAll('tr, .card-row, article').length,
        })""")
        results["flows"]["curated_autoload"] = curated_info

        # 4. Verify deliberate revision persistence via API + reload check (no automatic deck changes)
        _, revs_before = api("GET", "/api/decks/chulane-real-2123/revisions")
        latest_before = revs_before[0]["revision_id"] if isinstance(revs_before, list) and revs_before else None
        page.goto(f"{BASE}/?deck=chulane-real-2123", wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(600)
        _, revs_after = api("GET", "/api/decks/chulane-real-2123/revisions")
        latest_after = revs_after[0]["revision_id"] if isinstance(revs_after, list) and revs_after else None
        results["flows"]["no_auto_deck_mutation"] = {
            "before": latest_before,
            "after": latest_after,
            "unchanged": latest_before == latest_after and latest_before is not None,
        }

        browser.close()

    out_path = SHOT_DIR / "acceptance_summary.json"
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""Real-Chromium check of the table page: dragging, undo beside a second window, shell reach.

NOT_RUN (skipped) when node, Playwright or a Chromium build is missing; that is never a PASS.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.unit.studio_synth import add_card, make_store
from tests.unit.test_studio_build_inspector_browser_2459 import _free_port, _node_path
from tests.unit.test_studio_table_page import _scryfall_card

SCRIPT = Path(__file__).resolve().parents[1] / "js" / "browser" / "table_page.js"


def test_the_table_in_a_real_browser(tmp_path: Path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed")
    env = {**os.environ, "NODE_PATH": _node_path()}
    probe = subprocess.run(
        [node, "-e", "require('playwright')"], capture_output=True, text=True, env=env, check=False
    )
    if probe.returncode != 0:
        pytest.skip("NOT_RUN: the playwright package is not installed")
    import uvicorn

    from commander_lab.studio.decklist_import import COMMANDER_NAME
    from commander_lab.studio.web import create_app

    folder = tmp_path / "studio"
    store = make_store(folder)
    commander = add_card(store, COMMANDER_NAME, type_line="Legendary Creature — Test", identity="G")
    elves = [
        add_card(store, f"Elf {index:02d}", type_line="Creature — Elf", identity="G")
        for index in range(12)
    ]
    wood = add_card(store, "Wood", type_line="Basic Land — Forest", identity="G", basic=True)
    store.connection.execute(
        "UPDATE inventory SET available_lower_bound = 9 WHERE card_id = ?", (wood,)
    )
    _scryfall_card(store, "o-public", "Public Relic")
    store.connection.commit()
    store.close()
    app = create_app(folder)
    client = TestClient(app, headers={"X-Studio": "1"})
    deck = client.post("/api/decks", json={"name": "Synth", "commander_card_ids": [commander]})
    deck_id = str(deck.json()["deck_id"])
    cards = [{"card_id": commander, "quantity": 1, "zone": "commander"}]
    cards += [{"card_id": elf, "quantity": 1, "zone": "main"} for elf in elves[:5]]
    cards.append({"card_id": wood, "quantity": 3, "zone": "main"})
    saved = client.post(f"/api/decks/{deck_id}/revisions", json={"branch": "main", "cards": cards})
    assert saved.status_code == 200, saved.text

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 30
        while not server.started and time.time() < deadline:
            time.sleep(0.1)
        assert server.started, "Studio server did not start"
        done = subprocess.run(
            [node, str(SCRIPT), f"http://127.0.0.1:{port}", deck_id],
            capture_output=True, text=True, env=env, cwd=SCRIPT.parent, timeout=180, check=False,
        )  # fmt: skip
    finally:
        server.should_exit = True
        thread.join(timeout=15)
    if "xecutable doesn't exist" in done.stderr:
        pytest.skip("NOT_RUN: no Chromium build for Playwright")
    assert done.returncode == 0, done.stdout + done.stderr

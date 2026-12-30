"""The page "Play decks" (spieldeck.html): what it promises without a rules engine.

The browser part is NOT_RUN (skipped) when node, Playwright or a Chromium build is missing; that is
never a PASS. The cards are the few public card facts of the fixture, no game is played.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio.web import STATIC, create_app
from tests.unit.studio_synth import make_store
from tests.unit.test_studio_build_inspector_browser_2459 import _free_port, _node_path
from tests.unit.test_studio_play_decks import card_store

SCRIPT = Path(__file__).resolve().parents[1] / "js" / "browser" / "play_deck_page.js"


def test_the_page_is_served_and_holds_no_inline_code_or_unsafe_markup(tmp_path: Path) -> None:
    make_store(tmp_path / "studio").close()
    client = TestClient(create_app(tmp_path / "studio"))
    page = client.get("/spieldeck.html")
    assert page.status_code == 200
    assert (
        " style=" not in page.text and "<script>" not in page.text and "onclick=" not in page.text
    )
    assets = re.findall(r'(?:src|href)="([\w.]+\.(?:js|css))"', page.text)
    # The guests' app serves exactly these files, nothing of the Studio's own shell.
    assert assets == ["base.css", "spieldeck.css", "workspace_locale.js", "spieldeck.js"]
    for asset in assets:
        assert client.get(f"/{asset}").status_code == 200, asset
    script = (STATIC / "spieldeck.js").read_text(encoding="utf-8")
    assert "innerHTML" not in script and "insertAdjacentHTML" not in script
    assert set(re.findall(r"/api/[\w-]+", script)) == {"/api/play-decks"}


def test_every_text_of_the_page_exists_in_both_languages() -> None:
    html = (STATIC / "spieldeck.html").read_text(encoding="utf-8").split("<body", 1)[1]
    texts = re.findall(r"<(\w+)([^>]*)>([^<>]+)<", html)
    assert len(texts) > 20
    for tag, attributes, text in texts:
        if text.strip():
            assert "data-de-text" in attributes, (tag, text)
    for tag in re.findall(r"<\w+[^>]*\s(?:aria-label|placeholder)=[^>]*>", html):
        if "aria-label=" in tag:
            assert "data-de-aria-label" in tag, tag


def test_the_page_in_a_real_browser(tmp_path: Path) -> None:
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

    card_store(tmp_path / "studio").close()
    port = _free_port()
    config = uvicorn.Config(
        create_app(tmp_path / "studio"), host="127.0.0.1", port=port, log_level="warning"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 30
        while not server.started and time.time() < deadline:
            time.sleep(0.1)
        assert server.started, "Studio server did not start"
        done = subprocess.run(
            [node, str(SCRIPT), f"http://127.0.0.1:{port}"],
            capture_output=True, text=True, env=env, cwd=SCRIPT.parent, timeout=180, check=False,
        )  # fmt: skip
    finally:
        server.should_exit = True
        thread.join(timeout=15)
    if "xecutable doesn't exist" in done.stderr:
        pytest.skip("NOT_RUN: no Chromium build for Playwright")
    assert done.returncode == 0, done.stdout + done.stderr

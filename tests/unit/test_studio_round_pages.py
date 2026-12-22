"""The pages "Play" and "Simulate": what they promise without a rules engine.

The browser part is NOT_RUN (skipped) when node, Playwright or a Chromium build is missing; that is
never a PASS. All data is synthetic, no game is played.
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

TESTS_JS = Path(__file__).resolve().parents[1] / "js"
PAGES = ("spielen", "simulieren")


def test_the_pages_are_served_and_hold_no_inline_code_or_unsafe_markup(tmp_path: Path) -> None:
    make_store(tmp_path / "studio").close()
    client = TestClient(create_app(tmp_path / "studio"))
    for name in PAGES:
        page = client.get(f"/{name}.html")
        assert page.status_code == 200
        html = page.text
        assert " style=" not in html and "<script>" not in html and "onclick=" not in html
        for asset in re.findall(r'(?:src|href)="([\w.]+\.(?:js|css))"', html):
            assert client.get(f"/{asset}").status_code == 200, (name, asset)
        assert "innerHTML" not in (STATIC / f"{name}.js").read_text(encoding="utf-8")
    assert "innerHTML" not in (STATIC / "runde.js").read_text(encoding="utf-8")


def test_every_text_of_the_pages_exists_in_both_languages() -> None:
    for name in PAGES:
        html = (STATIC / f"{name}.html").read_text(encoding="utf-8")
        body = html.split("<main", 1)[1].split("</main>", 1)[0]
        texts = re.findall(r"<(\w+)([^>]*)>([^<>]+)<", body)
        assert len(texts) > 10, name
        for tag, attributes, text in texts:
            if text.strip():
                assert "data-de-text" in attributes, (name, tag, text)
        labelled = re.findall(r"<\w+[^>]*\baria-label=[^>]*>", body)
        assert labelled, name
        for tag in labelled:
            assert "data-de-aria-label" in tag, (name, tag)


def test_a_series_is_named_as_what_it_is() -> None:
    script = (STATIC / "simulieren.js").read_text(encoding="utf-8")
    for promise in (
        "SIMULATED_RESULT",
        "never counts for the tier list",
        "95% Wilson interval",
        "They are not in the win rate.",
        "(MODELED)",
    ):
        assert promise in script, promise
    lobby = (STATIC / "spielen.html").read_text(encoding="utf-8")
    assert "Single games in which the AI played every seat (SIMULATED_RESULT)" in lobby


def test_pure_parts_of_the_pages() -> None:
    """Runs tests/js/round_pages.test.mjs. No node: skipped, which is NOT_RUN, not a pass."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed")
    suite = TESTS_JS / "round_pages.test.mjs"
    done = subprocess.run([node, "--test", str(suite)], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout[-3000:]


def test_the_pages_in_a_real_browser(tmp_path: Path) -> None:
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

    make_store(tmp_path / "studio").close()
    port = _free_port()
    config = uvicorn.Config(
        create_app(tmp_path / "studio"), host="127.0.0.1", port=port, log_level="warning"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    script = TESTS_JS / "browser" / "round_pages.js"
    try:
        deadline = time.time() + 30
        while not server.started and time.time() < deadline:
            time.sleep(0.1)
        assert server.started, "Studio server did not start"
        done = subprocess.run(
            [node, str(script), f"http://127.0.0.1:{port}"],
            capture_output=True, text=True, env=env, cwd=script.parent, timeout=180, check=False,
        )  # fmt: skip
    finally:
        server.should_exit = True
        thread.join(timeout=15)
    if "xecutable doesn't exist" in done.stderr:
        pytest.skip("NOT_RUN: no Chromium build for Playwright")
    assert done.returncode == 0, done.stdout + done.stderr

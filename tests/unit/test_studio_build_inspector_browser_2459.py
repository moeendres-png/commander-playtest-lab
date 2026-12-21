"""Real-Chromium acceptance of the BUILD workbench and card inspector (#2459).

Runs the real Studio server on a synthetic store (invented card names) and drives it at
2560x1440, 1440x900 and 390x844. NOT_RUN (skipped) when node, Playwright or a Chromium build is
missing; that is never a PASS.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest

from tests.unit.studio_synth import add_card, make_store

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tests" / "js" / "browser" / "build_inspector_2459.js"


def _node_path() -> str:
    parts = [p for p in os.environ.get("NODE_PATH", "").split(os.pathsep) if p]
    for candidate in (
        "/usr/local/lib/node_modules_global",
        "/usr/lib/node_modules",
        "/usr/local/lib/node_modules",
        "/opt/node-tools/node_modules",
    ):
        if Path(candidate, "playwright").is_dir():
            parts.append(candidate)
    return os.pathsep.join(parts)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def test_build_workbench_and_inspector_in_a_real_browser_at_three_sizes(tmp_path: Path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed")
    env = {**os.environ, "NODE_PATH": _node_path()}
    probe = subprocess.run(
        [node, "-e", "require('playwright')"], capture_output=True, text=True, env=env, check=False
    )
    if probe.returncode != 0:
        pytest.skip("NOT_RUN: the playwright package is not installed")
    uvicorn = pytest.importorskip("uvicorn")
    from commander_lab.studio.web import create_app

    folder = tmp_path / "studio"
    store = make_store(folder)
    add_card(store, "Cmd A", type_line="Legendary Creature — Test", identity="G")
    for index in range(70):
        add_card(
            store,
            f"Card {index:02d}",
            type_line="Creature — Test" if index % 3 else "Sorcery",
            identity="G",
        )
    store.connection.commit()
    store.close()

    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(create_app(folder), host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 30
        while not server.started and time.time() < deadline:
            time.sleep(0.1)
        assert server.started, "Studio server did not start"
        shots = os.environ.get("BUILD_INSPECTOR_SHOTS", "")
        done = subprocess.run(
            [node, str(SCRIPT), f"http://127.0.0.1:{port}", *([shots] if shots else [])],
            capture_output=True,
            text=True,
            env=env,
            cwd=SCRIPT.parent,
            timeout=240,
            check=False,
        )
    finally:
        server.should_exit = True
        thread.join(timeout=15)
    if "xecutable doesn't exist" in done.stderr or "Executable doesn" in done.stderr:
        pytest.skip("NOT_RUN: no Chromium build for Playwright")
    assert done.returncode == 0, done.stdout + done.stderr
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    result = json.loads(lines[-1])
    assert result["ok"] is True
    assert result["results"] == [
        "2560x1440 PASS",
        "1440x900 PASS",
        "390x844 PASS",
        "reduced-motion PASS",
    ]

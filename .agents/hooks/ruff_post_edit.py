#!/usr/bin/env python3
"""PostToolUse hook: auto-fix and format edited Python files with ruff.

Handles Antigravity camelCase PostToolUse JSON payloads on stdin and always emits
strict ``{}`` on stdout with exit code 0 (fail-open). Only files under
``src/``, ``tests/``, ``scripts/``, ``.claude/``, and ``.agents/`` inside an
enclosing repository or git worktree are touched.
"""

from __future__ import annotations

import contextlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

SCOPES = ("src/", "tests/", "scripts/", ".claude/", ".agents/")


def _find_root(target: Path) -> Path | None:
    for parent in target.resolve().parents:
        if (parent / "pyproject.toml").is_file() and (parent / ".git").exists():
            return parent
    return None


def _find_ruff(root: Path) -> list[str] | None:
    for candidate in (Path("/tmp/venv/bin/ruff"), root / ".venv" / "bin" / "ruff"):
        if candidate.is_file():
            return [str(candidate)]
    found = shutil.which("ruff")
    if found:
        return [found]
    probe = subprocess.run(
        [sys.executable, "-m", "ruff", "--version"], capture_output=True, check=False
    )
    return [sys.executable, "-m", "ruff"] if probe.returncode == 0 else None


def _run_hook() -> None:
    try:
        payload = json.load(sys.stdin)
    except (ValueError, OSError):
        return
    if not isinstance(payload, dict):
        return
    tool_call = payload.get("toolCall")
    args = tool_call.get("args") if isinstance(tool_call, dict) else None
    if not isinstance(args, dict):
        return
    # ``Path`` for write_file/edit_file, ``TargetFile`` for the retired tool names.
    raw_target = args.get("Path") or args.get("TargetFile") or args.get("target_file") or ""
    if not isinstance(raw_target, str) or not raw_target:
        return
    target = Path(raw_target)
    raw_cwd = payload.get("cwd")
    if not target.is_absolute() and isinstance(raw_cwd, str) and raw_cwd:
        target = Path(raw_cwd) / target
    if target.suffix != ".py" or not target.is_file():
        return
    root = _find_root(target)
    if root is None:
        return
    try:
        relative = target.resolve().relative_to(root).as_posix()
    except ValueError:
        return
    if not relative.startswith(SCOPES):
        return
    ruff = _find_ruff(root)
    if ruff is None:
        return
    subprocess.run(
        [*ruff, "check", "--fix", "--quiet", relative], cwd=root, capture_output=True, check=False
    )
    subprocess.run(
        [*ruff, "format", "--quiet", relative], cwd=root, capture_output=True, check=False
    )


def main() -> int:
    with contextlib.suppress(Exception):
        _run_hook()
    print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

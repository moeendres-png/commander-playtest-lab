"""Declared dependencies, compiler input and compiled lock describe the same set (#2622)."""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK_IN = ROOT / "requirements" / "lock.in"
LOCK = ROOT / "requirements" / "lock.txt"
# Tools that CI lanes install from the lock but that the package does not declare.
CI_TOOLS = {"build", "cyclonedx-bom", "pip-audit", "pip-licenses", "setuptools", "wheel"}


def _name(requirement: str) -> str:
    match = re.match(r"[A-Za-z0-9._-]+", requirement)
    assert match is not None, requirement
    return re.sub(r"[-_.]+", "-", match.group(0)).lower()


def _declared() -> set[str]:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    groups = [project["dependencies"], *project["optional-dependencies"].values()]
    return {_name(item) for group in groups for item in group}


def _compiler_input() -> set[str]:
    lines = LOCK_IN.read_text(encoding="utf-8").splitlines()
    return {_name(line) for line in lines if line.strip() and not line.startswith("#")}


def _lock_parents() -> dict[str, set[str]]:
    """Each locked package with the packages its ``# via`` comment names."""
    parents: dict[str, set[str]] = {}
    current = ""
    via = False
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        entry = re.match(r"([A-Za-z0-9._-]+)(\[[^\]]*\])?==", line)
        if entry:
            current, via = _name(entry.group(1)), False
            parents[current] = set()
        elif current and line.startswith("    # via"):
            via = True
            single = line.removeprefix("    # via").strip()
            if single:
                parents[current].add(single)
        elif via and line.startswith("    #   "):
            parents[current].add(line.removeprefix("    #   ").strip())
        else:
            via = False
    return parents


def test_compiler_input_is_the_declared_set_plus_ci_tools() -> None:
    assert _compiler_input() == _declared() | CI_TOOLS


def test_every_locked_package_is_needed_by_the_compiler_input() -> None:
    parents = _lock_parents()
    needed = {name for name, via in parents.items() if "-r requirements/lock.in" in via}
    while True:
        more = {
            name
            for name, via in parents.items()
            if name not in needed and any(_name(item) in needed for item in via if item[0] != "-")
        }
        if not more:
            break
        needed |= more
    assert sorted(set(parents) - needed) == []
    assert sorted(_compiler_input() - set(parents)) == []


def test_unused_asyncio_plugin_stays_out() -> None:
    present = _declared() | _compiler_input() | set(_lock_parents())
    assert sorted(present & {"pytest-asyncio"}) == []


def _imported_by_source() -> set[str]:
    imported: set[str] = set()
    for path in (ROOT / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
    return imported - set(sys.stdlib_module_names) - {"commander_lab"}


def test_source_imports_are_declared_outside_the_dev_extra() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = project["optional-dependencies"]
    groups = [project["dependencies"], *(v for k, v in extras.items() if k != "dev")]
    shipped = {_name(item) for group in groups for item in group}
    assert sorted({_name(item) for item in _imported_by_source()} - shipped) == []

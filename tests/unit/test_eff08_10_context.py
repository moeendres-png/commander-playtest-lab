"""Invariants and behaviour for the EFF-08-10 context-economy package (#1972).

EFF-08: prompt templates are prefix-stable -- a byte-identical static block
strictly in front, all volatile state strictly behind it, and no volatile
value (time, run id, SHA, placeholder) inside the static block.
EFF-09: the repo map is generated, deterministic and within its token
budget; the HANDOFF.json and evidence-packet formats parse and validate.
EFF-10: the cross-review wrapper triggers only on high-risk paths, builds a
blind prompt (diff + interfaces + checklist, no transcript channel), runs
exactly one pass, and its kill switch trips below 25 % precision.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / "docs" / "workflow"
TEMPLATES = [
    WORKFLOW / "session_header_template.md",
    WORKFLOW / "orchestrator_template.md",
]

STATIC_BEGIN = "<!-- STATIC-PREFIX-BEGIN -->"
STATIC_END = "<!-- STATIC-PREFIX-END -->"
VOLATILE_BEGIN = "<!-- VOLATILE-STATE-BEGIN -->"
VOLATILE_END = "<!-- VOLATILE-STATE-END -->"

VOLATILE_PATTERNS = [
    re.compile(r"\{\{"),  # no template placeholders
    re.compile(r"\d{4}-\d{2}-\d{2}"),  # no ISO dates
    re.compile(r"\b[0-9a-f]{40}\b"),  # no commit SHAs
    re.compile(r"current_time", re.IGNORECASE),
    re.compile(r"run[_-]id", re.IGNORECASE),
    re.compile(r"timestamp", re.IGNORECASE),
]


def _load(name: str, relpath: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


repo_map = _load("generate_repo_map_under_test", "scripts/generate_repo_map.py")


def _blocks(text: str) -> tuple[str, str]:
    static = text.split(STATIC_BEGIN)[1].split(STATIC_END)[0]
    volatile = text.split(VOLATILE_BEGIN)[1].split(VOLATILE_END)[0]
    return static, volatile


# ---------------------------------------------------------------- EFF-08


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda p: p.name)
def test_template_static_block_precedes_volatile(template: Path):
    text = template.read_text(encoding="utf-8")
    assert text.index(STATIC_BEGIN) < text.index(STATIC_END)
    assert text.index(STATIC_END) < text.index(VOLATILE_BEGIN)
    assert text.index(VOLATILE_BEGIN) < text.index(VOLATILE_END)


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda p: p.name)
def test_template_static_block_has_no_volatile_content(template: Path):
    static, volatile = _blocks(template.read_text(encoding="utf-8"))
    for pattern in VOLATILE_PATTERNS:
        assert not pattern.search(static), f"{template.name}: {pattern.pattern} in static block"
    # The volatile block is where the turn timestamp belongs -- and only there.
    assert "{{TIMESTAMP_ISO}}" in volatile


# ---------------------------------------------------------------- EFF-09


def test_repo_map_mini_tree_extraction(tmp_path: Path):
    pkg = tmp_path / "src" / "pkg"
    (pkg / "static").mkdir(parents=True)
    (pkg / "mod.py").write_text(
        "class Foo:\n    pass\n\n\ndef bar():\n    pass\n\n\ndef _hidden():\n    pass\n",
        encoding="utf-8",
    )
    (pkg / "static" / "app.js").write_text(
        "function baz() {}\nexport function qux() {}\n",
        encoding="utf-8",
    )
    rendered = repo_map.render_map(tmp_path)
    assert "mod.py" in rendered and "app.js" in rendered
    assert "Foo" in rendered and "bar" in rendered and "_hidden" not in rendered
    assert "baz" in rendered and "qux" in rendered
    assert repo_map.render_map(tmp_path) == rendered  # deterministic


def test_repo_map_within_budget_and_current():
    rendered = repo_map.render_map(ROOT)
    assert repo_map.estimate_tokens(rendered) <= repo_map.DEFAULT_BUDGET == 1500
    committed = (ROOT / "docs" / "REPO_MAP.md").read_text(encoding="utf-8")
    assert committed == rendered


# ---------------------------------------------------------------- EFF-10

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
import inspect
import json
import os
import re
import shutil
import subprocess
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
packets = _load("handoff_packet_under_test", "scripts/handoff_packet.py")
cross_review = _load("cross_review_under_test", "scripts/cross_review.py")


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


def test_schemas_parse_and_match_validators():
    handoff_schema = json.loads((WORKFLOW / "handoff.schema.json").read_text(encoding="utf-8"))
    evidence_schema = json.loads(
        (WORKFLOW / "evidence_packet.schema.json").read_text(encoding="utf-8")
    )
    assert set(handoff_schema["required"]) == set(packets.HANDOFF_REQUIRED)
    assert set(evidence_schema["required"]) == set(packets.EVIDENCE_REQUIRED)
    # The validators mirror the schemas: no fields beyond the schema properties.
    assert handoff_schema["additionalProperties"] is False
    assert evidence_schema["additionalProperties"] is False
    assert set(handoff_schema["properties"]) == set(packets.HANDOFF_REQUIRED)
    assert set(evidence_schema["properties"]) == set(packets.EVIDENCE_REQUIRED)


def test_example_packets_validate():
    handoff = json.loads((WORKFLOW / "handoff.example.json").read_text(encoding="utf-8"))
    evidence = json.loads((WORKFLOW / "evidence_packet.example.json").read_text(encoding="utf-8"))
    assert packets.validate_handoff(handoff) == []
    assert packets.validate_evidence_packet(evidence) == []


def test_handoff_validation_is_fail_closed():
    good = packets.build_handoff(
        base_sha="a" * 40,
        branch="feat/x",
        touched_files=["scripts/x.py"],
        verified_tests=[{"command": "pytest -q", "passed": 3, "failed": 0}],
        open_risks=[],
        next_action="push",
    )
    assert packets.validate_handoff(good) == []
    assert packets.validate_handoff({**good, "base_sha": "short"}) != []
    missing = {k: v for k, v in good.items() if k != "open_risks"}
    assert packets.validate_handoff(missing) != []
    bad_tests = {**good, "verified_tests": [{"command": "pytest -q"}]}
    assert packets.validate_handoff(bad_tests) != []
    # Schema parity (additionalProperties: false, minimum: 0).
    assert packets.validate_handoff({**good, "surprise": 1}) != []
    extra_entry = {
        **good,
        "verified_tests": [{"command": "pytest -q", "passed": 3, "failed": 0, "extra": 1}],
    }
    assert packets.validate_handoff(extra_entry) != []
    negative_entry = {
        **good,
        "verified_tests": [{"command": "pytest -q", "passed": -1, "failed": 0}],
    }
    assert packets.validate_handoff(negative_entry) != []


def test_evidence_packet_validation_is_fail_closed():
    good = packets.build_evidence_packet(
        head_sha="b" * 40,
        delta_files=["scripts/x.py"],
        tests_run=5,
        tests_failed=1,
        gate_verdicts={"quality": "PASS", "infrastructure": "UNKNOWN"},
        findings=[{"path": "scripts/x.py", "message": "fact"}],
    )
    assert packets.validate_evidence_packet(good) == []
    assert packets.validate_evidence_packet({**good, "tests_failed": 9}) != []
    assert packets.validate_evidence_packet({**good, "gate_verdicts": {"quality": "OK"}}) != []
    assert packets.validate_evidence_packet({**good, "findings": [{"path": "x"}]}) != []
    # Schema parity (additionalProperties: false, minimum: 0).
    assert packets.validate_evidence_packet({**good, "surprise": 1}) != []
    assert packets.validate_evidence_packet({**good, "tests_run": -1}) != []
    assert packets.validate_evidence_packet({**good, "tests_failed": -1}) != []
    extra_finding = {**good, "findings": [{"message": "fact", "severity": "P1"}]}
    assert packets.validate_evidence_packet(extra_finding) != []


@pytest.mark.skipif(shutil.which("git") is None, reason="git not available")
def test_collect_handoff_from_live_git_state(tmp_path: Path):
    env = {
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
        "PATH": os.environ["PATH"],
    }

    def git(*args: str) -> str:
        out = subprocess.run(
            ["git", "-C", str(tmp_path), *args],
            capture_output=True,
            text=True,
            check=True,
            env=env,
        )
        return out.stdout.strip()

    git("init", "-b", "feat/x")
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "base")
    (tmp_path / "a.py").write_text("x = 2\n", encoding="utf-8")

    handoff = packets.collect_handoff(
        tmp_path,
        verified_tests=[{"command": "pytest -q", "passed": 1, "failed": 0}],
        open_risks=["none known"],
        next_action="continue",
    )
    assert packets.validate_handoff(handoff) == []
    assert handoff["base_sha"] == git("rev-parse", "HEAD")
    assert handoff["branch"] == "feat/x"
    assert handoff["touched_files"] == ["a.py"]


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


@pytest.mark.parametrize(
    ("path", "risk_class"),
    [
        ("engine-bridge/src/main/java/Bridge.java", "bridge"),
        ("src/commander_lab/engine/rules/full_game.py", "bridge"),
        ("src/commander_lab/storage/store.py", "schema"),
        ("schemas/studio.sql", "schema"),
        ("src/commander_lab/evals/differential.py", "simulation_harness"),
        ("scripts/benchmark_xmage_full_games.py", "simulation_harness"),
        (".github/workflows/ci.yml", "ci_closing"),
        ("scripts/ci_gate.py", "ci_closing"),
    ],
)
def test_cross_review_triggers_on_high_risk_paths(path: str, risk_class: str):
    reasons = cross_review.trigger_reasons([path])
    assert risk_class in reasons[path]
    assert cross_review.should_trigger([path])


@pytest.mark.parametrize(
    "path",
    [
        "docs/workflow/context_economy.md",
        "src/commander_lab/studio/static/app.js",
        "tests/unit/test_eff08_10_context.py",
        "README.md",
    ],
)
def test_cross_review_ignores_routine_paths(path: str):
    assert cross_review.trigger_reasons([path]) == {}
    assert not cross_review.should_trigger([path])


def test_cross_review_prompt_is_blind_and_complete():
    prompt = cross_review.build_review_prompt("DIFF-SENTINEL", "def api(x)")
    assert "DIFF-SENTINEL" in prompt
    assert "def api(x)" in prompt
    assert "UNKNOWN != PASS" in prompt  # invariant checklist is included
    # Blindness by construction: the builder has no transcript parameter.
    assert list(inspect.signature(cross_review.build_review_prompt).parameters) == [
        "diff_text",
        "interface_text",
    ]


def test_cross_review_runs_exactly_one_pass():
    calls: list[str] = []

    def fake_runner(prompt: str) -> str:
        calls.append(prompt)
        return "NO FINDINGS"

    result = cross_review.run_cross_review("diff", "interfaces", fake_runner)
    assert result == "NO FINDINGS"
    assert len(calls) == 1


def test_extract_interfaces_signatures_only(tmp_path: Path):
    target = tmp_path / "mod.py"
    target.write_text(
        "class Api:\n    pass\n\n\ndef serve(port):\n    return 'BODY-SENTINEL'\n",
        encoding="utf-8",
    )
    interfaces = cross_review.extract_interfaces(["mod.py"], tmp_path)
    assert "class Api" in interfaces
    assert "def serve(port)" in interfaces
    assert "BODY-SENTINEL" not in interfaces


def test_cross_review_kill_switch(tmp_path: Path):
    ledger = tmp_path / "outcomes.jsonl"
    assert cross_review.PRECISION_KILL_THRESHOLD == 0.25
    assert cross_review.cross_review_enabled(ledger)  # nothing judged yet

    # Below the minimum sample the switch must not trip, even at 0 % precision.
    for i in range(cross_review.MIN_JUDGED_FOR_KILL - 1):
        cross_review.record_outcome(ledger, f"F{i}", accepted=False)
    assert cross_review.cross_review_enabled(ledger)

    # At the minimum sample with precision 0.0 < 0.25 the switch trips.
    cross_review.record_outcome(ledger, "F-last", accepted=False)
    assert cross_review.precision(ledger) == 0.0
    assert not cross_review.cross_review_enabled(ledger)

    healthy = tmp_path / "healthy.jsonl"
    for i in range(6):
        cross_review.record_outcome(healthy, f"A{i}", accepted=True)
    for i in range(2):
        cross_review.record_outcome(healthy, f"R{i}", accepted=False)
    assert cross_review.precision(healthy) == pytest.approx(0.75)
    assert cross_review.cross_review_enabled(healthy)

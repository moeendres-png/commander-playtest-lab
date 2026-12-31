"""Checks for workspace Antigravity customizations (GEMINI.md, .agents/skills, hooks)."""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOOK_SCRIPT = ROOT / ".agents" / "hooks" / "ruff_post_edit.py"
EXPECTED_SKILLS = {
    "engine-perf-duel",
    "qualification-seal",
    "studio-browser-verify",
    "studio-web-deploy",
}


def _frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), path
    block = text.split("---\n", 2)[1]
    fields: dict[str, str] = {}
    current: str | None = None
    for line in block.splitlines():
        if line[:1].isspace() and current is not None:
            fields[current] = (fields[current] + " " + line.strip()).strip()
            continue
        key, sep, value = line.partition(":")
        if sep:
            current = key.strip()
            cleaned = value.strip()
            fields[current] = "" if cleaned in {">", ">-", "|", "|-"} else cleaned
    return fields


def test_gemini_md_exists_references_agents_and_fits_budget() -> None:
    gemini = ROOT / "GEMINI.md"
    raw = gemini.read_bytes()
    assert 0 < len(raw) < 24_000
    text = raw.decode("utf-8")
    assert "AGENTS.md" in text
    assert "PYTHONPATH" in text


def test_agents_skills_json_points_to_valid_skills() -> None:
    config = json.loads((ROOT / ".agents" / "skills.json").read_text(encoding="utf-8"))
    entries = config["entries"]
    assert isinstance(entries, list) and entries
    for entry in entries:
        base = ROOT / entry["path"]
        assert base.is_dir(), base
        names = entry.get("include_only") or []
        assert names
        for name in names:
            skill_md = base / name / "SKILL.md"
            assert skill_md.is_file(), skill_md
            fm = _frontmatter(skill_md)
            assert fm.get("name") == name
            assert fm.get("description")


def test_workspace_skills_have_valid_frontmatter() -> None:
    skills_dir = ROOT / ".agents" / "skills"
    found = {p.name for p in skills_dir.iterdir() if p.is_dir()}
    assert found == EXPECTED_SKILLS
    for name in sorted(EXPECTED_SKILLS):
        skill_md = skills_dir / name / "SKILL.md"
        assert skill_md.is_file(), skill_md
        fm = _frontmatter(skill_md)
        assert fm.get("name") == name
        assert fm.get("description")


def test_hooks_json_references_existing_hook_script() -> None:
    config = json.loads((ROOT / ".agents" / "hooks.json").read_text(encoding="utf-8"))
    groups = config["ruff-after-edit"]["PostToolUse"]
    assert len(groups) == 1
    # Matchers compare the tool name verbatim: the current file tools, and the retired names.
    for tool in ("write_file", "edit_file", "write_to_file", "replace_file_content"):
        assert re.fullmatch(groups[0]["matcher"], tool), tool
    assert not re.fullmatch(groups[0]["matcher"], "read_file")
    command = groups[0]["hooks"][0]["command"]
    assert command == "python3 ./hooks/ruff_post_edit.py"
    assert HOOK_SCRIPT.is_file()


def _make_fake_repo(tmp_path: Path) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "docs").mkdir()
    return tmp_path


def _run_hook(payload: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(HOOK_SCRIPT)],
        input=payload,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def test_ruff_post_edit_formats_in_scope_python_file(tmp_path: Path) -> None:
    repo = _make_fake_repo(tmp_path)
    target = repo / "src" / "sample.py"
    target.write_text("import os\nx=1+2\n", encoding="utf-8")
    done = _run_hook(json.dumps({"toolCall": {"args": {"TargetFile": str(target)}}}))
    assert done.returncode == 0
    assert done.stdout.strip() == "{}"
    assert target.read_text(encoding="utf-8") == "x = 1 + 2\n"


def test_ruff_post_edit_ignores_out_of_scope_and_non_python(tmp_path: Path) -> None:
    repo = _make_fake_repo(tmp_path)
    doc_py = repo / "docs" / "note.py"
    raw_doc = "x=1+2\n"
    doc_py.write_text(raw_doc, encoding="utf-8")
    txt = repo / "src" / "note.txt"
    raw_txt = "hello\n"
    txt.write_text(raw_txt, encoding="utf-8")
    for path in (doc_py, txt):
        done = _run_hook(json.dumps({"toolCall": {"args": {"TargetFile": str(path)}}}))
        assert done.returncode == 0
        assert done.stdout.strip() == "{}"
    assert doc_py.read_text(encoding="utf-8") == raw_doc
    assert txt.read_text(encoding="utf-8") == raw_txt


def test_ruff_post_edit_fails_open_on_malformed_json() -> None:
    done = _run_hook("{not valid json")
    assert done.returncode == 0
    assert done.stdout.strip() == "{}"


def test_ruff_post_edit_resolves_relative_target_against_payload_cwd(tmp_path: Path) -> None:
    repo = _make_fake_repo(tmp_path)
    target = repo / "src" / "rel.py"
    target.write_text("x=1+2\n", encoding="utf-8")
    done = _run_hook(
        json.dumps({"cwd": str(repo), "toolCall": {"args": {"TargetFile": "src/rel.py"}}})
    )
    assert done.returncode == 0
    assert done.stdout.strip() == "{}"
    assert target.read_text(encoding="utf-8") == "x = 1 + 2\n"


@pytest.mark.parametrize("argument", ["Path", "TargetFile"])
def test_hook_command_runs_beside_hooks_json_on_a_file_tool_event(
    tmp_path: Path, argument: str
) -> None:
    """The command path is relative to the folder of ``hooks.json``, not to the repository root."""
    repo = _make_fake_repo(tmp_path)
    target = repo / "src" / "sample.py"
    target.write_text("x=1+2\n", encoding="utf-8")
    config = json.loads((ROOT / ".agents" / "hooks.json").read_text(encoding="utf-8"))
    command = config["ruff-after-edit"]["PostToolUse"][0]["hooks"][0]["command"]
    event = {
        "toolCall": {"id": "t1", "name": "write_file", "args": {argument: str(target)}},
        "stepIdx": 0,
        "cwd": str(repo),
    }
    done = subprocess.run(
        command.replace("python3", shlex.quote(sys.executable), 1),
        shell=True,
        cwd=ROOT / ".agents",
        input=json.dumps(event),
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert (done.returncode, done.stdout.strip()) == (0, "{}")
    assert target.read_text(encoding="utf-8") == "x = 1 + 2\n"


def test_environment_json_uses_separate_xmage_pin_worktree() -> None:
    """environment.json must build the pinned engine in ../xmage-pin without switching ../mage."""
    env_path = ROOT / ".agents" / "environment.json"
    config = json.loads(env_path.read_text(encoding="utf-8"))
    install = config["install"]
    assert isinstance(install, str) and install.strip()

    syntax = subprocess.run(
        ["bash", "-n"],
        input=install,
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )
    assert syntax.returncode == 0, syntax.stderr

    assert "$PWD/../xmage-pin" in install
    assert "worktree add --detach" in install
    assert '(cd "$PIN_DIR" && mvn ' in install
    assert 'git -C "$MAGE_DIR" checkout' not in install
    assert "--depth=1" not in install

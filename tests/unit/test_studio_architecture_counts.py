"""Cache invalidation and SyntaxError filename preservation for studio_architecture_counts."""

from __future__ import annotations

from pathlib import Path

import pytest
from scripts import studio_architecture_counts as sac


def test_source_cached_scans_reflect_edits_immediately(tmp_path: Path) -> None:
    studio = tmp_path / "studio"
    engine = tmp_path / "engine"
    studio.mkdir()
    engine.mkdir()
    helper = studio / "helper.py"
    helper.write_text("VALUE = 1\n", encoding="utf-8")
    target = studio / "mod.py"
    target.write_text("x = 1\n", encoding="utf-8")
    runner = engine / "full_game.py"
    runner.write_text("def _secret() -> None:\n    pass\n", encoding="utf-8")
    engine_base = engine / "base.py"
    engine_base.write_text(
        "class Base:\n    def _hook(self) -> None:\n        pass\n", encoding="utf-8"
    )

    assert sac.qualification_imports(studio) == {}
    assert sac.studio_import_graph(studio) == ({"helper": set(), "mod": set()}, 0)
    assert "x" in sac._defined_names([target])
    assert "f" not in sac._defined_names([target])
    assert sac.private_runner_accesses([target], [runner]) == []
    assert sac.private_engine_overrides([target], [engine_base]) == []

    target.write_text(
        "from commander_lab.qualification import q\n"
        "from commander_lab.studio import helper\n"
        "from commander_lab.engine.base import Base\n"
        "class Sub(Base):\n"
        "    def _hook(self) -> None:\n"
        "        pass\n"
        "def f(r):\n"
        "    return (q, helper, r._secret)\n",
        encoding="utf-8",
    )

    assert sac.qualification_imports(studio) == {"mod -> commander_lab.qualification": 1}
    assert sac.studio_import_graph(studio) == ({"helper": set(), "mod": {"helper"}}, 0)
    assert {"Sub", "f", "_hook"}.issubset(sac._defined_names([target]))
    assert sac.private_runner_accesses([target], [runner]) == ["mod.py:8 _secret"]
    assert sac.private_engine_overrides([target], [engine_base]) == ["mod.py:5 _hook"]


def test_source_cached_scans_preserve_syntax_error_filename(tmp_path: Path) -> None:
    studio = tmp_path / "studio"
    studio.mkdir()
    bad = studio / "broken_mod.py"
    bad.write_text("def broken(:\n", encoding="utf-8")
    runner = tmp_path / "full_game.py"
    runner.write_text("def _secret() -> None:\n    pass\n", encoding="utf-8")

    calls = (
        lambda: sac.qualification_imports(studio),
        lambda: sac.studio_import_graph(studio),
        lambda: sac._defined_names([bad]),
        lambda: sac.private_runner_accesses([bad], [runner]),
        lambda: sac.private_engine_overrides([bad], [runner]),
    )
    assert len(calls) == 5
    for call in calls:
        with pytest.raises(SyntaxError) as exc_info:
            call()
        assert exc_info.value.filename == str(bad)

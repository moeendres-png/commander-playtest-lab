from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from commander_lab.cards.catalog import CardCatalog
from commander_lab.engine.structural import (
    StructuralProfileCatalog,
    load_project_structural_decks,
)
from commander_lab.models import CardIdentity


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("shards", "parallel shards (tests/pytest_shards.py)")
    group.addoption("--shards", type=int, default=1, metavar="N", help="run N parallel processes")
    group.addoption("--shard-weights", default=None, metavar="PATH", help="weight table to use")


@pytest.hookimpl(tryfirst=True)
def pytest_cmdline_main(config: pytest.Config) -> int | None:
    """``pytest --shards=N`` runs the suite as N pytest processes (tests/pytest_shards.py).

    The module is imported here and only here: a module conftest imports at load time would be
    a measured input of every test (PB-03 trigger completeness, workflow-impact gates). A shard
    child never shards again, whatever ``PYTEST_ADDOPTS`` it inherited.
    """
    if int(config.getoption("shards")) <= 1 or os.environ.get("COMMANDER_LAB_PYTEST_SHARD"):
        return None
    from tests import pytest_shards

    return pytest_shards.command_line_main(config)


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


@pytest.fixture
def subprocess_env() -> dict[str, str]:
    """Environment for a child interpreter that must import ``commander_lab``.

    ``pyproject.toml`` sets ``pythonpath = ["src"]``, which applies to the *pytest
    process only* and is not inherited by child interpreters. CI installs the project
    (``pip install --no-deps -e .``), so child processes import it there; a bare local
    ``pytest`` run does not, and any test spawning ``sys.executable`` then fails with
    ``ModuleNotFoundError: No module named 'commander_lab'``.

    Prepending ``src`` makes those tests behave identically whether or not the project
    happens to be installed, instead of silently depending on ambient install state.
    ``src`` goes first so the checked-out tree wins over any stale installed copy.

    Function-scoped and freshly built per test; copy it before mutating.
    """
    environment = os.environ.copy()
    src = str(Path(__file__).resolve().parents[1] / "src")
    existing = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = f"{src}{os.pathsep}{existing}" if existing else src
    return environment


@pytest.fixture(autouse=True, scope="session")
def clean_tracked_worktree() -> Iterator[None]:
    """Run ``technical_truth`` as if the checkout had no uncommitted tracked edits.

    ``technical_truth`` reports ``tracked_dirty`` from ``git status``; that is right for
    recorded evidence, but it made unit tests fail for any developer with an uncommitted edit
    anywhere in the repository (even ``CHANGELOG.md``).

    Session-scoped so module-scoped fixtures see it too. Only a module the session already
    imported is patched: importing it here would add its whole import graph to every test's
    measured inputs (PB-03 trigger completeness and the workflow-impact gates).
    """
    with pytest.MonkeyPatch.context() as patch:
        truth = sys.modules.get("commander_lab.technical_truth")
        if truth is not None:
            real_git = truth._git

            def clean_status_git(root: Path, *args: str) -> str | None:
                if args == ("status", "--porcelain", "--untracked-files=no"):
                    return ""
                return real_git(root, *args)

            patch.setattr(truth, "_git", clean_status_git)
        yield


@pytest.fixture(scope="session")
def catalog(repo_root: Path) -> CardCatalog:
    result = CardCatalog.from_json(repo_root / "data/cards/oracle_subset.json")
    overlay = json.loads(
        (repo_root / "data/decks/rogshai_current_card_catalog_overrides.json").read_text(
            encoding="utf-8"
        )
    )
    for row in overlay["cards"]:
        result.add(CardIdentity.model_validate(row))
    return result


@pytest.fixture(scope="session")
def structural_profiles(repo_root: Path) -> StructuralProfileCatalog:
    return StructuralProfileCatalog.from_json(
        repo_root / "data/cards/structural_role_profiles.json"
    )


@pytest.fixture(scope="session")
def structural_decks(repo_root: Path):
    return load_project_structural_decks(
        repo_root,
        include_synthetic_fixtures=True,
        include_current_opponents=True,
    )


@pytest.fixture
def fixed_bridge_jar_for_the_experiment_start_gate() -> Iterator[None]:
    """Experiment tests play with a fake player and have no bridge JAR; the start gate (#1926)
    treats an undeterminable JAR as UNKNOWN and refuses. Test modules that reach the gate opt in
    with ``pytestmark = pytest.mark.usefixtures("fixed_bridge_jar_for_the_experiment_start_gate")``;
    the gate's own test module controls the value itself. It is opt-in, never autouse: an autouse
    import of the studio package would count the whole studio import chain as measured inputs of
    the PB-03 offline tests (no workflow trigger covers it), and a ``sys.modules`` check would make
    the patch depend on test order. The patch has its own context (a test's ``monkeypatch.undo()``
    leaves it in place)."""
    import importlib

    module = importlib.import_module("commander_lab.studio.experiments")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(module, "current_bridge_sha", lambda _data_path: "f" * 64)
        yield

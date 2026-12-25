"""Synthetic preparation contracts. No real game or qualification evidence."""

import pytest
from scripts import prepare_studio_card_repository as prepare

from tests.unit.card_repository_fixture import DATABASE, write_card_repository


@pytest.fixture
def inputs(tmp_path):
    jar = tmp_path / "bridge with spaces.jar"
    jar.touch()
    return jar, tmp_path / "runtime"


def test_prepare_uses_isolated_runtime_and_explicit_jar(inputs, monkeypatch, capsys):
    jar, runtime = inputs

    def initialize(command, *, cwd, deck):
        assert tuple(command) == ("java", "-Xmx3g", "-jar", str(jar), "full-game")
        assert cwd == runtime and not list(runtime.iterdir())
        assert deck is not None
        write_card_repository(runtime / "db")
        return True

    monkeypatch.setattr(prepare, "ensure_shared_card_repository", initialize)
    assert prepare.main(["--jar", str(jar), "--runtime", str(runtime)]) == 0
    assert "PREPARED" in capsys.readouterr().out


@pytest.mark.parametrize("outcome", ["absent", "empty", "unverified", "error", "reused"])
def test_no_success_without_new_database(inputs, monkeypatch, capsys, outcome):
    jar, runtime = inputs

    def initialize(*args, **kwargs):
        if outcome == "error":
            raise OSError("private diagnostic")
        if outcome == "empty":
            (runtime / "db").mkdir()
            (runtime / "db" / DATABASE).write_bytes(b"")
        elif outcome != "absent":
            write_card_repository(runtime / "db", ready=outcome != "unverified")
        return outcome != "reused"

    monkeypatch.setattr(prepare, "ensure_shared_card_repository", initialize)
    assert prepare.main(["--jar", str(jar), "--runtime", str(runtime)]) != 0
    out, err = capsys.readouterr()
    assert not out and err and "private diagnostic" not in err


def test_refuse_existing_runtime_and_missing_jar(inputs, monkeypatch):
    jar, runtime = inputs
    monkeypatch.setattr(prepare, "ensure_shared_card_repository", lambda *a, **k: pytest.fail())
    args = ["--jar", str(jar), "--runtime", str(runtime)]
    runtime.mkdir()
    marker = runtime / "existing"
    marker.write_bytes(b"preserve")
    assert prepare.main(args) != 0
    assert marker.read_bytes() == b"preserve"
    other = runtime / "new"
    assert prepare.main(["--jar", str(other), "--runtime", str(other)]) != 0
    assert not other.exists()

"""The table on its own (``serve --play-only``): what another deck builder may start and reach."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import oneclick as oc
from commander_lab.studio.web import create_app

MARK = {"x-studio": "1"}


def test_the_table_alone_has_no_decks_of_the_studio_and_no_simulation(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path, play_only=True), base_url="http://127.0.0.1") as table:
        start = table.get("/?deck=pd-0123456789ab", follow_redirects=False)
        assert start.headers["location"] == "/freunde.html?deck=pd-0123456789ab"
        for page in ("freunde", "partie", "spieldeck"):
            reply = table.get(f"/{page}.html")
            assert reply.status_code == 200 and 'data-play-only="1"' in reply.text
            assert "Content-Security-Policy" in reply.headers
        for path in ("/ui.js", "/base.css", "/api/friends/host", "/api/play-decks", "/api/games"):
            assert table.get(path).status_code == 200, path
        for path in (
            "/vergleich.html",
            "/simulieren.html",
            "/api/decks",
            "/api/table",
            "/api/play/..%2F..%2Fvergleich.html",
        ):
            assert table.get(path).status_code == 404, path
        assert table.post("/api/games", json={}, headers=MARK).status_code == 404
        body = {"name": "Von nebenan", "text": "1 Island"}
        saved = table.post("/api/play-decks", json=body, headers=MARK)
        assert saved.status_code == 200
        assert table.post("/api/play-decks", json=body).status_code == 403


def test_the_studio_itself_is_unchanged(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as studio:
        assert studio.get("/", follow_redirects=False).headers["location"] == "spielen.html"
        for old in ("/index.html", "/tisch.html"):  # bookmarks from before #2674
            assert studio.get(old, follow_redirects=False).headers["location"] == "spielen.html"
        assert "data-play-only" not in studio.get("/freunde.html").text
        # what the table on its own refuses exists here, so the 404 there is the refusal
        for path in ("/vergleich.html", "/api/decks", "/api/table"):
            assert studio.get(path).status_code == 200, path


def test_the_table_refuses_a_folder_with_a_collection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from commander_lab.studio import __main__ as cli
    from commander_lab.studio.store import StudioStore

    served: list[object] = []
    ports: list[int] = []
    monkeypatch.setattr(
        "uvicorn.run", lambda app, **kw: (served.append(app), ports.append(kw["port"]))
    )
    monkeypatch.setenv(oc.STUDIO_DATA_ENV, str(tmp_path / "studio"))
    assert cli.main(["serve", "--play-only"]) == 0 and len(served) == 1
    assert ports == [oc.PLAY_PORT]  # not the port of the Studio
    assert (tmp_path / "studio-play" / oc.DATABASE_NAME).is_file()
    assert not (tmp_path / "studio").exists()
    store = StudioStore.open(tmp_path / "full")
    store.connection.execute("PRAGMA foreign_keys=OFF")
    columns = [
        row
        for row in store.connection.execute("PRAGMA table_info(card)")
        if (row[3] and row[4] is None) or row[5]
    ]
    names = ", ".join(row[1] for row in columns)
    store.connection.execute(
        f"INSERT INTO card ({names}) VALUES ({', '.join('?' for _ in columns)})",
        ["1"] * len(columns),
    )
    store.connection.commit()
    store.close()
    assert cli.main(["--data", str(tmp_path / "full"), "serve", "--play-only"]) == 2
    assert "collection" in capsys.readouterr().err and len(served) == 1
    assert oc.main(["--nur-play", "--data", str(tmp_path / "full"), "--ohne-start"]) == 2


def test_the_two_refused_cards_were_checked_at_the_current_pin() -> None:
    from commander_lab.studio import play_decks

    config = json.loads((Path(oc.__file__).parents[3] / "config/rules_engines.json").read_text())
    checked = play_decks.IMPORT_CHECKED_AT
    assert len(checked) == 12 and config["primary_engine"]["commit"].startswith(checked)


def _umgebung(tmp_path: Path, calls: list[list[str]], **options: Any) -> oc.Umgebung:
    def run(cmd: Any, **_kw: Any) -> oc.Lauf:
        calls.append([str(part) for part in cmd])
        return oc.Lauf(0)

    return oc.Umgebung(
        repo=tmp_path / "repo",
        data=tmp_path / "data",
        windows=False,
        interaktiv=False,
        ja=False,
        env={},
        run=run,
        sagen=lambda _text: None,
        port_offen=lambda _port: False,
        nur_play=True,
        **options,
    )


def test_the_starter_reads_card_facts_and_never_a_collection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    u = _umgebung(tmp_path, calls)
    cards = tmp_path / "oracle-cards.jsonl"
    cards.write_text("{}\n", encoding="utf-8")
    oc.erstimport(u, oc.Bericht(), cards, nur_pruefen=False)
    assert calls[0][-2:] == ["import-scryfall", str(cards)]
    # the same file is not read twice, a newer one is
    monkeypatch.setattr(oc, "store_zustand", lambda *_a: "voll")
    oc.erstimport(u, oc.Bericht(), cards, nur_pruefen=False)
    assert len(calls) == 1
    cards.write_text("{}\n{}\n", encoding="utf-8")
    oc.erstimport(u, oc.Bericht(), cards, nur_pruefen=False)
    assert len(calls) == 2
    assert oc.starte(u, oc.PLAY_PORT) == 0
    assert calls[-1][-3:] == ["--port", "8770", "--play-only"]
    marker = json.loads((u.data / oc.STATE_FOLDER / oc.IMPORT_MARKER).read_text("utf-8"))
    assert marker["karten"].startswith("oracle-cards.jsonl:")


def test_the_table_never_uses_the_folder_of_the_studio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[Path, int | None]] = []
    monkeypatch.setenv(oc.STUDIO_DATA_ENV, str(tmp_path / "studio"))
    monkeypatch.setattr(oc, "ablauf", lambda u, args, _again: seen.append((u.data, args.port)) or 0)
    assert oc.main(["--nur-play"]) == 0 and oc.main([]) == 0
    assert oc.main(["--nur-play", "--port", "8765"]) == 0
    folders = [tmp_path / "studio-play", tmp_path / "studio", tmp_path / "studio-play"]
    assert seen == list(zip(folders, [None, None, 8765], strict=True))


def test_the_table_keeps_its_folder_when_the_starter_restarts_after_an_update(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folders: list[Path] = []

    def ablauf(u: oc.Umgebung, _args: Any, again: Any) -> int:
        folders.append(u.data)
        if len(folders) > 1:
            return 0

        def run(cmd: list[str], *, env: dict[str, str], **_kw: Any) -> oc.Lauf:
            monkeypatch.setenv(oc.STUDIO_DATA_ENV, env[oc.STUDIO_DATA_ENV])
            return oc.Lauf(oc.main(cmd[3:]))

        u.run = run
        return int(again())

    monkeypatch.setenv(oc.STUDIO_DATA_ENV, str(tmp_path / "studio"))
    monkeypatch.setattr(oc, "ablauf", ablauf)
    assert oc.main(["--nur-play"]) == 0
    assert folders == [tmp_path / "studio-play"] * 2


def test_the_starter_tells_the_running_studio_from_the_table(tmp_path: Path) -> None:
    """Against real servers: each start page is recognised as itself and never as the other."""
    import threading
    import time

    import uvicorn

    for play_only in (False, True):
        app = create_app(tmp_path / str(play_only), play_only=play_only)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 20
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.02)
        port = server.servers[0].sockets[0].getsockname()[1]
        try:
            assert oc._studio_answers(port, play_only)
            assert not oc._studio_answers(port, not play_only)
        finally:
            server.should_exit = True
            thread.join(timeout=20)

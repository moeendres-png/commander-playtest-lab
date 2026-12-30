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


def test_the_table_alone_has_no_collection_and_no_deck_builder(tmp_path: Path) -> None:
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
            "/daten.html",
            "/simulieren.html",
            "/bewertungen.html",
            "/api/collection",
            "/api/decks",
            "/api/table",
            "/api/data-report",
            "/api/playground",
            "/api/simulations",
        ):
            assert table.get(path).status_code == 404, path
        body = {"name": "Von nebenan", "text": "1 Island"}
        saved = table.post("/api/play-decks", json=body, headers=MARK)
        assert saved.status_code == 200
        assert table.post("/api/play-decks", json=body).status_code == 403


def test_the_studio_itself_is_unchanged(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as studio:
        assert studio.get("/", follow_redirects=False).headers["location"] == "tisch.html"
        assert "data-play-only" not in studio.get("/freunde.html").text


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
    assert not any("import-all" in call for call in calls)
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
    seen: list[tuple[Path, int]] = []
    monkeypatch.setenv(oc.STUDIO_DATA_ENV, str(tmp_path / "studio"))
    monkeypatch.setattr(oc, "ablauf", lambda u, args, _again: seen.append((u.data, args.port)) or 0)
    assert oc.main(["--nur-play"]) == 0 and oc.main([]) == 0
    assert seen == [(tmp_path / "studio-play", 8770), (tmp_path / "studio", 8765)]

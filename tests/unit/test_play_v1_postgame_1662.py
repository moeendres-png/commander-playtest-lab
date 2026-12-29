"""Unit tests for #1662 part 4: PLAY v1 postgame sheet, play_session, and play_note."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import StudioStore, card_outcomes, games, postgame
from commander_lab.studio.store import SCHEMA_VERSION, DataClass
from commander_lab.studio.web import create_app

_DECK_HASH = "a" * 64
_BRIDGE_SHA = "b" * 64
_HEADERS = {"X-Studio": "1"}


def _write_log(
    data_folder: Path,
    game_id: str,
    *,
    header: dict[str, object],
    frames: list[dict[str, object]],
    result: dict[str, object] | None,
    gzipped: bool = True,
) -> Path:
    folder = games.games_folder(data_folder)
    lines = [
        json.dumps(
            {
                "kind": "header",
                "schema": games.LOG_SCHEMA,
                "game_id": game_id,
                "rules_authority": "xmage",
                **header,
            }
        ),
        *[json.dumps({"kind": "frame", **frame}) for frame in frames],
    ]
    if result is not None:
        lines.append(json.dumps({"kind": "result", **result}))
    payload = "\n".join(lines) + "\n"
    if gzipped:
        path = folder / f"{game_id}.jsonl.gz"
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            handle.write(payload)
        return path
    path = folder / f"{game_id}.jsonl"
    path.write_text(payload, encoding="utf-8")
    return path


def _played_header(
    *,
    deck_id: str = "chulane",
    revision_id: str = "chulane@rev1",
    human_seats: list[int] | None = None,
    started_at: str = "2026-11-27T18:00:00Z",
) -> dict[str, object]:
    seats_human = [0] if human_seats is None else human_seats
    return {
        "data_class": "PLAYED_GAME" if seats_human else "SIMULATED_RESULT",
        "seed": 42,
        "engine_commit": "c" * 40,
        "bridge_jar_sha256": _BRIDGE_SHA,
        "bridge_qualification_state": "ALIGNED",
        "pilot": "GenericCommanderPilot 1.0.0",
        "pilot_fingerprint": "f" * 64,
        "decision_policy": "xmage-full-game-policy-1.0.0",
        "started_at": started_at,
        **({"human_seats": seats_human} if seats_human else {}),
        "seats": [
            {
                "seat": 0,
                "deck_id": deck_id,
                "studio_revision_id": revision_id,
                "deck_hash": _DECK_HASH,
                "commanders": ["Chulane, Teller of Tales"],
                "pilot": "Mensch" if 0 in seats_human else "KI",
            },
            {
                "seat": 1,
                "deck_id": "precon-opp",
                "deck_hash": "d" * 64,
                "commanders": ["Kinnan, Bonder Prodigy"],
                "pilot": "KI",
            },
        ],
    }


def _sample_played_frames() -> list[dict[str, object]]:
    return [
        {
            "n": 1,
            "turn": 1,
            "phase": "precombat_main",
            "step": "precombat_main",
            "active_seat": 0,
            "seat": 0,
            "decision_class": "mulligan",
            "chosen": ["Keep hand"],
            "players": [
                {
                    "seat": 0,
                    "life": 40,
                    "hand_count": 2,
                    "hand": ["Forest", "Sol Ring"],
                    "battlefield": [],
                },
                {"seat": 1, "life": 40, "hand_count": 2},
            ],
            "stack": [],
        },
        {
            "n": 2,
            "turn": 1,
            "phase": "precombat_main",
            "step": "precombat_main",
            "active_seat": 0,
            "seat": 0,
            "decision_class": "priority",
            "chosen": ["Sol Ring — Cast Sol Ring"],
            "players": [
                {
                    "seat": 0,
                    "life": 40,
                    "hand_count": 3,
                    "hand": ["Forest", "Sol Ring", "Llanowar Elves"],
                    "battlefield": [],
                },
                {"seat": 1, "life": 40, "hand_count": 2},
            ],
            "stack": [],
        },
        {
            "n": 3,
            "turn": 1,
            "phase": "precombat_main",
            "step": "precombat_main",
            "active_seat": 0,
            "seat": 1,
            "decision_class": "priority",
            "chosen": ["Pass priority"],
            "players": [
                {
                    "seat": 0,
                    "life": 40,
                    "hand_count": 2,
                    "hand": ["Forest", "Llanowar Elves"],
                    "battlefield": [],
                },
                {"seat": 1, "life": 40, "hand_count": 2, "hand": ["Island", "Opt"]},
            ],
            "stack": ["Sol Ring"],
        },
        {
            "n": 4,
            "turn": 2,
            "phase": "precombat_main",
            "step": "precombat_main",
            "active_seat": 0,
            "seat": 0,
            "decision_class": "priority",
            "chosen": ["Pass priority"],
            "players": [
                {
                    "seat": 0,
                    "life": 40,
                    "hand_count": 1,
                    "hand": ["Llanowar Elves"],
                    "battlefield": [{"name": "Forest"}, {"name": "Sol Ring"}],
                },
                {"seat": 1, "life": 0, "lost": True, "hand_count": 1},
            ],
            "stack": [],
        },
    ]


def test_postgame_reports_terminal_loss_for_known_seats_only(tmp_path: Path) -> None:
    data = tmp_path / "studio"
    _write_log(
        data,
        "terminal-loss",
        header=_played_header(),
        frames=_sample_played_frames()[:2],
        result={
            "status": "finished",
            "winner_seats": [1],
            "event_log": [
                {"type": "LOST", "player_player": "P1"},
                {"type": "LOST", "player_player": "P1"},
                {"type": "LOST", "player_player": "P99"},
                {"type": "LOST", "target_player": "P2"},
            ],
        },
    )
    with TestClient(create_app(data), headers=_HEADERS) as client:
        response = client.get("/api/games/terminal-loss/postgame")
    assert response.status_code == 200
    assert response.json()["recorded_lost_seats"] == [0]


def test_schema_version_is_22_and_postgame_tables_exist(tmp_path: Path) -> None:
    # Schema 22a: the version moves 21 -> 22 (Owner decision 2026-11-28, #1703/#1856)
    assert SCHEMA_VERSION == 22
    store = StudioStore.open(tmp_path / "studio")
    try:
        version = store.connection.execute(
            "SELECT value FROM meta WHERE key = 'schema_version'"
        ).fetchone()[0]
        assert version == "22"
        tables = {
            str(row[0])
            for row in store.connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        assert {"play_session", "play_note"} <= tables
        assert store.count("play_session") == 0
        assert store.count("play_note") == 0
    finally:
        store.close()


def test_postgame_endpoint_summarizes_played_game_and_records_session_idempotently(
    tmp_path: Path,
) -> None:
    studio_dir = tmp_path / "studio"
    StudioStore.open(studio_dir).close()
    _write_log(
        studio_dir,
        "played-1",
        header=_played_header(),
        frames=_sample_played_frames(),
        result={
            "status": "finished",
            "winner_seats": [0],
            "ended_at": "2026-11-27T18:05:30Z",
            "bridge_jar_sha256": _BRIDGE_SHA,
            "bridge_qualification_state": "ALIGNED",
            "event_log": [
                {
                    "sequence": 1,
                    "type": "SPELL_CAST",
                    "turn": 1,
                    "step": "PRECOMBAT_MAIN",
                    "player_player": "P1",
                    "source_name": "Sol Ring",
                },
                {
                    "sequence": 2,
                    "type": "SPELL_CAST",
                    "turn": 1,
                    "step": "POSTCOMBAT_MAIN",
                    "player_player": "P2",
                    "source_name": "Opt",
                },
            ],
        },
    )

    with TestClient(create_app(studio_dir)) as client:
        resp = client.get("/api/games/played-1/postgame")
        assert resp.status_code == 200
        data = resp.json()
        assert data["game_id"] == "played-1"
        assert data["data_class"] == DataClass.PLAYED_GAME.value
        assert data["status"] == "finished"
        assert data["finished"] is True
        assert data["outcome"] == "won"
        assert data["winner_seats"] == [0]
        assert data["seed"] == 42
        assert data["deck_id"] == "chulane"
        assert data["revision_id"] == "chulane@rev1"
        assert data["deck_hash"] == _DECK_HASH
        assert data["human_seat"] == 0
        assert data["bridge_jar_sha256"] == _BRIDGE_SHA
        assert data["bridge_qualification_state"] == "ALIGNED"
        assert data["cards_drawn"] == ["Forest", "Sol Ring", "Llanowar Elves"]
        assert "Sol Ring" in data["cards_cast"]
        assert "Forest" in data["cards_cast"]
        assert "Opt" not in data["cards_cast"]
        assert data["cards_left_in_hand"] == ["Llanowar Elves"]
        assert data["human_clicks"] == 3
        assert data["duration_seconds"] == pytest.approx(330.0)
        assert data["total_turns"] == 2
        assert data["notes"] == []

        # Second call stays idempotent in play_session
        again = client.get("/api/games/played-1/postgame")
        assert again.status_code == 200
        assert client.get("/api/games/no-such-game/postgame").status_code == 404

    store = StudioStore.open(studio_dir)
    try:
        rows = store.connection.execute("SELECT * FROM play_session").fetchall()
        assert len(rows) == 1
        row = dict(rows[0])
        assert row["game_id"] == "played-1"
        assert row["data_class"] == "PLAYED_GAME"
        assert row["outcome"] == "won"
        assert row["human_seat"] == 0
        assert row["human_clicks"] == 3
        assert row["bridge_jar_sha256"] == _BRIDGE_SHA
        assert len(json.loads(row["table_json"])) == 2
    finally:
        store.close()


def test_notes_roundtrip_validation_and_revision_filtering(tmp_path: Path) -> None:
    studio_dir = tmp_path / "studio"
    StudioStore.open(studio_dir).close()
    _write_log(
        studio_dir,
        "played-r1",
        header=_played_header(deck_id="chulane", revision_id="chulane@rev1"),
        frames=_sample_played_frames(),
        result={"status": "finished", "winner_seats": [1], "ended_at": "2026-11-27T18:02:00Z"},
    )
    _write_log(
        studio_dir,
        "played-r2",
        header=_played_header(deck_id="chulane", revision_id="chulane@rev2"),
        frames=_sample_played_frames(),
        result={"status": "finished", "winner_seats": [0], "ended_at": "2026-11-27T18:10:00Z"},
    )

    with TestClient(create_app(studio_dir)) as client:
        # Empty/whitespace text -> 422
        assert (
            client.post(
                "/api/games/played-r1/notes",
                json={"note_text": "   ", "card_name": "Llanowar Elves"},
                headers=_HEADERS,
            ).status_code
            == 422
        )
        # Unknown game -> 404
        assert (
            client.post(
                "/api/games/does-not-exist/notes",
                json={"note_text": "Gute Karte"},
                headers=_HEADERS,
            ).status_code
            == 404
        )

        # Create notes without passing deck_id/revision_id -> derived from game log
        created1 = client.post(
            "/api/games/played-r1/notes",
            json={
                "note_text": "Kam zu spät, lieber ersetzen",
                "card_name": "Llanowar Elves",
                "action_hint": "replace",
            },
            headers=_HEADERS,
        )
        assert created1.status_code == 200
        note1 = created1.json()
        assert note1["deck_id"] == "chulane"
        assert note1["revision_id"] == "chulane@rev1"
        assert note1["card_name"] == "Llanowar Elves"
        assert note1["action_hint"] == "replace"

        created2 = client.post(
            "/api/games/played-r2/notes",
            json={"note_text": "Sol Ring stark auf Turn 1", "card_name": "Sol Ring"},
            headers=_HEADERS,
        )
        assert created2.status_code == 200
        assert created2.json()["revision_id"] == "chulane@rev2"

        # Postgame includes game notes
        pg1 = client.get("/api/games/played-r1/postgame").json()
        assert pg1["outcome"] == "lost"
        assert [n["note_text"] for n in pg1["notes"]] == ["Kam zu spät, lieber ersetzen"]

        # Deck endpoint filters by revision_id when given, or returns all notes for deck
        rev1_notes = client.get("/api/decks/chulane/play-notes?revision_id=chulane@rev1").json()
        assert rev1_notes["deck_id"] == "chulane"
        assert rev1_notes["revision_id"] == "chulane@rev1"
        assert len(rev1_notes["notes"]) == 1
        assert rev1_notes["notes"][0]["action_hint"] == "replace"
        assert rev1_notes["notes"][0]["card_name"] == "Llanowar Elves"

        all_deck_notes = client.get("/api/decks/chulane/play-notes").json()
        assert len(all_deck_notes["notes"]) == 2


def test_negative_control_played_sessions_and_notes_never_touch_card_outcomes(
    tmp_path: Path,
) -> None:
    studio_dir = tmp_path / "studio"
    StudioStore.open(studio_dir).close()

    # One simulated game for chulane
    _write_log(
        studio_dir,
        "sim-1",
        header=_played_header(human_seats=[]),
        frames=[
            {
                "n": 1,
                "turn": 1,
                "phase": "precombat_main",
                "step": "precombat_main",
                "active_seat": 0,
                "seat": 0,
                "decision_class": "mulligan",
                "chosen": ["Keep hand"],
                "players": [
                    {"seat": 0, "hand": ["Forest", "Sol Ring"], "battlefield": []},
                    {"seat": 1, "hand_count": 7, "battlefield": []},
                ],
                "stack": [],
            }
        ],
        result={"status": "finished", "winner_seats": [0], "ended_at": "2026-11-27T18:01:00Z"},
    )
    baseline = card_outcomes.outcomes_for_folder(
        games.games_folder(studio_dir), deck_id="chulane", min_exposed=1
    )

    # Add a PLAYED_GAME, persist play_session and play_note
    _write_log(
        studio_dir,
        "played-only",
        header=_played_header(human_seats=[0]),
        frames=_sample_played_frames(),
        result={"status": "finished", "winner_seats": [1], "ended_at": "2026-11-27T18:03:00Z"},
    )
    with TestClient(create_app(studio_dir)) as client:
        pg_played = client.get("/api/games/played-only/postgame").json()
        assert pg_played["data_class"] == "PLAYED_GAME"
        pg_sim = client.get("/api/games/sim-1/postgame").json()
        assert pg_sim["data_class"] == "SIMULATED_RESULT"
        assert pg_sim["human_seat"] is None
        assert pg_sim["human_clicks"] is None
        client.post(
            "/api/games/played-only/notes",
            json={"note_text": "Notiz beeinflusst Simulationen nicht", "action_hint": "cut"},
            headers=_HEADERS,
        )

    after = card_outcomes.outcomes_for_folder(
        games.games_folder(studio_dir), deck_id="chulane", min_exposed=1
    )
    assert after["games_total"] == baseline["games_total"] == 1
    assert after["cards"] == baseline["cards"]
    assert after["played_cohort"]["games"] == 1
    assert after["played_cohort"]["games_finished"] == 1


def test_postgame_handles_running_and_draw_and_empty_note_error(tmp_path: Path) -> None:
    studio_dir = tmp_path / "studio"
    store = StudioStore.open(studio_dir)
    try:
        with pytest.raises(ValueError, match="note_text"):
            postgame.add_play_note(store, game_id="g", note_text="  ")

        _write_log(
            studio_dir,
            "running-1",
            header=_played_header(),
            frames=_sample_played_frames()[:1],
            result=None,
            gzipped=False,
        )
        with TestClient(create_app(studio_dir)) as client:
            live_stub = type("_LiveStub", (), {"is_running": True})()
            client.app.state.play_manager._sessions["running-1"] = live_stub  # type: ignore[attr-defined]
            try:
                running = client.get("/api/games/running-1/postgame").json()
            finally:
                client.app.state.play_manager._sessions.pop("running-1", None)  # type: ignore[attr-defined]
            assert running["finished"] is False
            assert running["status"] == "running"
            assert running["outcome"] == "incomplete"
            assert running["duration_seconds"] is None
        # Running games are not recorded into play_session
        assert store.count("play_session") == 0

        _write_log(
            studio_dir,
            "draw-1",
            header=_played_header(),
            frames=[],
            result={"status": "finished", "winner_seats": [0, 1]},
        )
        draw_summary = postgame.summarize_game_for_postgame(studio_dir, "draw-1")
        assert draw_summary["outcome"] == "draw"
        assert draw_summary["human_clicks"] is None
        assert draw_summary["total_turns"] is None
        assert draw_summary["duration_seconds"] is None
    finally:
        store.close()


@pytest.mark.parametrize("tape_present", [True, False])
def test_postgame_projects_recorded_damage_sources(tmp_path: Path, tape_present: bool) -> None:
    result: dict[str, object] = {"status": "finished", "winner_seats": [0]}
    if tape_present:
        hit = {
            "type": "DAMAGED_PLAYER",
            "source_name": "Grizzly Bears",
            "target_player": "P2",
            "player_player": "P2",
            "combat": True,
            "amount": 2,
        }
        result["event_log"] = [
            hit,
            {**hit, "amount": 3},
            {**hit, "target_player": "P1", "source_name": None, "combat": False},
            {**hit, "type": "LIFE_LOST", "amount": 20},
            {**hit, "type": "DAMAGED_PERMANENT", "amount": 20},
        ]
    _write_log(
        tmp_path, "damage", header=_played_header(), frames=_sample_played_frames(), result=result
    )
    summary = postgame.summarize_game_for_postgame(tmp_path, "damage")
    assert summary["recorded_damage"] == (
        [
            {"seat": 0, "source": None, "combat": False, "amount": 2, "events": 1},
            {"seat": 1, "source": "Grizzly Bears", "combat": True, "amount": 5, "events": 2},
        ]
        if tape_present
        else None
    )


def _play_session_rows(studio_dir: Path) -> list[dict[str, object]]:
    store = StudioStore.open(studio_dir)
    try:
        return [
            dict(row)
            for row in store.connection.execute(
                "SELECT * FROM play_session ORDER BY game_id"
            ).fetchall()
        ]
    finally:
        store.close()


def _write_finished_played(studio_dir: Path, game_id: str = "played-identity") -> None:
    StudioStore.open(studio_dir).close()
    _write_log(
        studio_dir,
        game_id,
        header=_played_header(),
        frames=_sample_played_frames(),
        result={"status": "finished", "winner_seats": [0], "ended_at": "2026-11-27T18:05:30Z"},
    )


def test_postgame_foreign_seat_get_never_overwrites_human_session(tmp_path: Path) -> None:
    """AUD-P01 (#1662): viewing an AI seat must not replace the human session row."""
    studio_dir = tmp_path / "studio"
    _write_finished_played(studio_dir)

    with TestClient(create_app(studio_dir)) as client:
        # Legitimate save path: the default (human-seat) view records the session.
        human = client.get("/api/games/played-identity/postgame")
        assert human.status_code == 200
        assert human.json()["deck_id"] == "chulane"
        assert human.json()["outcome"] == "won"
        before = _play_session_rows(studio_dir)
        assert len(before) == 1
        assert before[0]["deck_id"] == "chulane"
        assert before[0]["outcome"] == "won"
        assert before[0]["human_seat"] == 0
        assert before[0]["human_clicks"] == 3

        # A -> B -> A: the foreign-seat view is read-only for play_session, and
        # returning to the human seat leaves the stored row byte-identical.
        foreign = client.get("/api/games/played-identity/postgame", params={"seat": 1})
        assert foreign.status_code == 200
        foreign_data = foreign.json()
        assert foreign_data["focus_seat"] == 1
        assert foreign_data["human_seat"] == 0
        assert foreign_data["deck_id"] == "precon-opp"
        assert foreign_data["outcome"] == "lost"
        assert _play_session_rows(studio_dir) == before

        assert (
            client.get("/api/games/played-identity/postgame", params={"seat": 0}).status_code == 200
        )
        assert _play_session_rows(studio_dir) == before
        assert client.get("/api/games/played-identity/postgame").status_code == 200
        assert _play_session_rows(studio_dir) == before


def test_postgame_foreign_seat_first_get_writes_nothing_then_human_view_saves(
    tmp_path: Path,
) -> None:
    studio_dir = tmp_path / "studio"
    _write_finished_played(studio_dir)

    with TestClient(create_app(studio_dir)) as client:
        foreign = client.get("/api/games/played-identity/postgame", params={"seat": 1})
        assert foreign.status_code == 200
        assert _play_session_rows(studio_dir) == []

        human = client.get("/api/games/played-identity/postgame", params={"seat": 0})
        assert human.status_code == 200
        rows = _play_session_rows(studio_dir)
        assert len(rows) == 1
        assert rows[0]["deck_id"] == "chulane"
        assert rows[0]["outcome"] == "won"
        assert rows[0]["human_clicks"] == 3


def test_postgame_unknown_game_and_seat_error_paths_write_nothing(tmp_path: Path) -> None:
    studio_dir = tmp_path / "studio"
    _write_finished_played(studio_dir)

    with TestClient(create_app(studio_dir)) as client:
        assert client.get("/api/games/no-such-game/postgame").status_code == 404
        assert client.get("/api/games/no-such-game/postgame", params={"seat": 1}).status_code == 404
        # Seat 7 is inside the query range but not at this two-seat table.
        assert (
            client.get("/api/games/played-identity/postgame", params={"seat": 7}).status_code == 404
        )
        assert (
            client.get("/api/games/played-identity/postgame", params={"seat": 8}).status_code == 422
        )
        assert (
            client.get("/api/games/played-identity/postgame", params={"seat": -1}).status_code
            == 422
        )
    assert _play_session_rows(studio_dir) == []


def test_record_play_session_refuses_foreign_focus_seat(tmp_path: Path) -> None:
    studio_dir = tmp_path / "studio"
    store = StudioStore.open(studio_dir)
    try:
        foreign_summary: dict[str, object] = {
            "game_id": "g-foreign",
            "deck_id": "precon-opp",
            "human_seat": 0,
            "focus_seat": 1,
            "outcome": "lost",
            "human_clicks": 1,
            "data_class": "PLAYED_GAME",
        }
        with pytest.raises(ValueError, match="focus_seat"):
            postgame.record_play_session(store, foreign_summary)
        assert store.count("play_session") == 0

        human_summary = {
            **foreign_summary,
            "deck_id": "chulane",
            "focus_seat": 0,
            "outcome": "won",
            "human_clicks": 3,
        }
        recorded = postgame.record_play_session(store, human_summary)
        assert recorded["deck_id"] == "chulane"
        assert recorded["outcome"] == "won"

        # A later foreign-focus summary cannot replace the stored human row.
        with pytest.raises(ValueError, match="focus_seat"):
            postgame.record_play_session(store, foreign_summary)
        rows = _play_session_rows(studio_dir)
        assert len(rows) == 1
        assert rows[0]["deck_id"] == "chulane"
        assert rows[0]["outcome"] == "won"
        assert rows[0]["human_clicks"] == 3
    finally:
        store.close()


def test_postgame_simulated_foreign_seat_get_does_not_flip_session(tmp_path: Path) -> None:
    studio_dir = tmp_path / "studio"
    StudioStore.open(studio_dir).close()
    _write_log(
        studio_dir,
        "sim-identity",
        header=_played_header(human_seats=[]),
        frames=_sample_played_frames(),
        result={"status": "finished", "winner_seats": [0], "ended_at": "2026-11-27T18:01:00Z"},
    )

    with TestClient(create_app(studio_dir)) as client:
        foreign = client.get("/api/games/sim-identity/postgame", params={"seat": 1})
        assert foreign.status_code == 200
        assert foreign.json()["human_seat"] is None
        assert _play_session_rows(studio_dir) == []

        assert client.get("/api/games/sim-identity/postgame").status_code == 200
        before = _play_session_rows(studio_dir)
        assert len(before) == 1
        assert before[0]["deck_id"] == "chulane"
        assert before[0]["human_seat"] is None

        assert client.get("/api/games/sim-identity/postgame", params={"seat": 1}).status_code == 200
        assert _play_session_rows(studio_dir) == before


def test_postgame_excludes_bridge_token_permanent_from_cards_drawn(tmp_path: Path) -> None:
    """R3a-16: frame_of keeps bridge ``is_token`` so postgame skips tokens in battlefield state."""
    studio_dir = tmp_path / "studio"
    StudioStore.open(studio_dir).close()

    def _state(hand: list[dict[str, object]], bf: list[dict[str, object]]) -> dict[str, object]:
        return {
            "seat": 0,
            "decision_class": "priority",
            "prompt": "Choose priority action",
            "legal_options": [{"option_id": "pass", "label": "Pass priority"}],
            "pilot_state": {
                "turn_number": 2,
                "phase": "precombat_main",
                "step": "precombat_main",
                "active_player_id": "p0",
                "stack": [],
                "players": [
                    {
                        "seat": 0,
                        "player_id": "p0",
                        "life": 40,
                        "hand": hand,
                        "hand_count": len(hand),
                        "library_count": 90,
                        "battlefield": bf,
                        "graveyard": [],
                        "command": [],
                        "exile": [],
                    }
                ],
            },
        }

    # Frame 1 holds a card named "Copy"; frame 2 shows a token named "Copy" entering battlefield
    # (fails if frame_of drops is_token: _extract_card_activity would report "Copy" as cast).
    f1 = games.frame_of(
        1,
        _state(
            [{"name": "Forest", "object_id": "h1"}, {"name": "Copy", "object_id": "h2"}],
            [{"name": "Plains", "object_id": "l1", "is_token": False}],
        ),
        {"selected_option_ids": ["pass"]},
        ids=True,
    )
    f2 = games.frame_of(
        2,
        _state(
            [{"name": "Forest", "object_id": "h1"}, {"name": "Copy", "object_id": "h2"}],
            [
                {"name": "Plains", "object_id": "l1", "is_token": False},
                {"name": "Copy", "object_id": "tok1", "is_token": True},
            ],
        ),
        {"selected_option_ids": ["pass"]},
        ids=True,
    )
    assert f1["players"][0]["battlefield"][0].get("is_token") is None  # type: ignore[index]
    assert f2["players"][0]["battlefield"][1].get("is_token") is True  # type: ignore[index]

    _write_log(
        studio_dir,
        "tok-game",
        header=_played_header(human_seats=[0]),
        frames=[f1, f2],
        result={"status": "finished", "winner_seats": [0], "ended_at": "2026-12-29T17:00:00Z"},
    )
    loaded = games.read_game(studio_dir, "tok-game")
    drawn, cast, _seen_bf = postgame._extract_card_activity(
        loaded["frames"],
        loaded["result"],
        0,  # type: ignore[arg-type]
    )
    assert "Copy" not in cast
    assert "Plains" not in drawn
    assert drawn == ["Forest", "Copy"]

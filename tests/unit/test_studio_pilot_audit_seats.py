"""Pilot-audit seats must be bound to the table recorded in the game header."""

import json
from pathlib import Path

import pytest

from commander_lab.studio import pilot_audit as audit
from commander_lab.studio import pilot_audit_sample as sample


def _header(size: int, *, offset: int = 0, tested: int = 0) -> dict[str, object]:
    return {
        "data_class": "SIMULATED_RESULT",
        "pilot_fingerprint": "synthetic",
        "seats": [
            {"seat": index + offset, "deck_id": "tested" if index == tested else "other"}
            for index in range(size)
        ],
    }


def _decision(seat: object) -> dict[str, object]:
    return {
        "kind": "decision",
        "seq": 1,
        "decision_id": "first",
        "decision_class": "priority",
        "seat": seat,
        "minimum_selections": 1,
        "legal_options": [
            {"option_id": "land", "option_type": "play_land", "label": "Play Forest"},
            {"option_id": "pass", "option_type": "pass", "label": "Pass"},
        ],
        "response": {"selected_option_ids": ["pass"]},
    }


def _write(path: Path, header: dict[str, object], *entries: dict[str, object]) -> None:
    start = {
        "kind": "header",
        "schema": audit.AUDIT_SCHEMA,
        "game_id": path.stem,
        "recorded_at": "2026-12-01T00:00:00Z",
        "header": header,
    }
    path.write_text("\n".join(json.dumps(item) for item in (start, *entries)), encoding="utf-8")


@pytest.mark.parametrize("seat", [4, 5, -1, True, "2", None])
def test_bad_decision_disqualifies_four_seat_audit(tmp_path: Path, seat: object) -> None:
    path = tmp_path / "four.audit.jsonl"
    _write(path, _header(4), _decision(seat))

    assert audit.summarize_audit_file(path) is None
    with pytest.raises(sample.AuditSampleError, match="decision seat"):
        sample.load_candidates(
            tmp_path, sample.make_plan(seed=1, tested_deck_id="tested", created_at="2026-11-30")
        )


@pytest.mark.parametrize("seats", [[6], [1, 1]])
def test_stored_summary_cannot_report_phantom_or_duplicate_seats(
    tmp_path: Path, seats: list[int]
) -> None:
    path = tmp_path / "four.audit.jsonl"
    bogus = {"commander_turn_limit": 6, "by_seat": [{"seat": seat} for seat in seats]}
    _write(path, _header(4), _decision(3), {"kind": "end", "omissions": bogus})

    assert audit.summarize_audit_file(path) is None


def test_recorder_discards_wrong_seat_without_changing_pilot_response(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    recorder = audit.PilotAuditRecorder(tmp_path, "four", _header(4))
    response = {"selected_option_ids": ["pass"]}

    class Echo:
        def decide(self, decision: dict[str, object]) -> dict[str, object]:
            return response

    assert audit.PilotAuditPolicy(Echo(), recorder).decide(_decision(5)) == response
    assert audit.audit_log_path(tmp_path, "four") is None
    assert recorder.close(status="finished")[1]["reason"] == "invalid_decision_seat"
    assert "decision seat is outside the recorded table" in caplog.text


@pytest.mark.parametrize(("first_tested", "second_tested"), [(0, 0), (0, -1), (-1, 0)])
def test_second_header_cannot_expand_or_hide_the_recorded_table(
    tmp_path: Path, first_tested: int, second_tested: int
) -> None:
    path = tmp_path / "four.audit.jsonl"
    _write(
        path,
        _header(4, tested=first_tested),
        _decision(0),
        {
            "kind": "header",
            "schema": audit.AUDIT_SCHEMA,
            "recorded_at": "2026-12-01T00:00:00Z",
            "header": _header(8, tested=second_tested),
        },
        _decision(5),
    )
    plan = sample.make_plan(seed=1, tested_deck_id="tested", created_at="2026-11-30")
    assert audit.summarize_audit_file(path) is None
    with pytest.raises(sample.AuditSampleError, match="duplicate audit header"):
        sample.load_candidates(tmp_path, plan)


@pytest.mark.parametrize("offset", [0, 1])
def test_sampler_keeps_last_real_seat_and_legacy_numbering(tmp_path: Path, offset: int) -> None:
    _write(tmp_path / "first.audit.jsonl", _header(8, offset=offset), _decision(0))
    _write(tmp_path / "last.audit.jsonl", _header(8, offset=offset, tested=7), _decision(7))
    plan = sample.make_plan(seed=1, tested_deck_id="tested", created_at="2026-11-30")

    candidates, meta = sample.load_candidates(tmp_path, plan)

    assert [(candidate.seat, candidate.tested) for candidate in candidates] == [
        (0, True),
        (7, True),
    ]
    assert meta["tested_seats_seen"] == [0, 7]


@pytest.mark.parametrize("seats", [[0, 1, 1, 3], [0, 1, 2, 5], [0, 1, 2, True], [0, 1, 2, "3"]])
def test_audit_cannot_infer_a_table_from_malformed_seats(
    tmp_path: Path, seats: list[object]
) -> None:
    header = _header(4)
    header["seats"] = [{"seat": seat, "deck_id": "tested"} for seat in seats]
    with pytest.raises(ValueError, match="seat list"):
        audit.PilotAuditRecorder(tmp_path, "four", header)


def test_baseline_with_out_of_table_seat_is_not_counted_as_a_valid_skip(tmp_path: Path) -> None:
    _write(tmp_path / "baseline.audit.jsonl", _header(4, tested=-1), _decision(5))
    plan = sample.make_plan(seed=1, tested_deck_id="tested", created_at="2026-11-30")
    with pytest.raises(sample.AuditSampleError, match="decision seat"):
        sample.load_candidates(tmp_path, plan)

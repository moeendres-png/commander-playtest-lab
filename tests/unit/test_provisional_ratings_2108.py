"""Provisional working-rating store: loader, writer and fail-closed negative controls (#2108).

All data is synthetic. The provisional lane is owner-local data outside Git; it is never a
qualified rating, never carries a receipt and never grants a tier.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from commander_lab.studio import provisional_ratings

OID_A = "20000000-0000-4000-8000-000000000001"
OID_B = "20000000-0000-4000-8000-000000000002"
OID_C = "20000000-0000-4000-8000-000000000003"


def _scaling(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "anchor_players": 6,
        "direction": "positive",
        "mechanism": "direct",
        "deltas": {"4": -10, "5": -5, "6": 0, "7": 5, "8": 10},
        "note": "Synthetic delta.",
        "confidence": "working_single",
    }
    base.update(over)
    return base


def _row(oid: str = OID_A, **over: object) -> dict[str, object]:
    row: dict[str, object] = {
        "oracle_id": oid,
        "name": "Synthetic Card",
        "h_base": 80,
        "status": "ok",
        "player_scaling": _scaling(),
        "role": "ramp",
        "reason": "Synthetic reason.",
        "limit": None,
        "basis": "synthetic working label",
        "land": False,
    }
    row.update(over)
    return row


def _write(tmp_path: Path, rows: list[dict[str, object]], deck: str = "chulane") -> Path:
    data = tmp_path / "data"
    provisional_ratings.write_provisional_ratings(data, {deck: rows}, repo_root=tmp_path / "repo")
    return data


def _rewrite(data: Path, deck: str, lines: list[str], *, row_count: int | None = None) -> None:
    """Replace the deck file; keep the manifest honest unless a tamper test says otherwise."""
    folder = data / "provisional_ratings"
    payload = "".join(line + "\n" for line in lines).encode("utf-8")
    (folder / f"{deck}.jsonl").write_bytes(payload)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    manifest["decks"][deck] = {
        "sha256": hashlib.sha256(payload).hexdigest(),
        "row_count": len(lines) if row_count is None else row_count,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_roundtrip_writes_manifest_and_loads_validated_rows(tmp_path: Path) -> None:
    data = _write(tmp_path, [_row(OID_A), _row(OID_B, h_base=45, player_scaling=None)])
    manifest = json.loads((data / "provisional_ratings" / "manifest.json").read_text("utf-8"))
    assert manifest["schema"] == "cpl.provisional_working_ratings.v1"
    assert manifest["qualified"] is False
    assert manifest["provisional"] is True
    assert manifest["decks"]["chulane"]["row_count"] == 2
    raw = (data / "provisional_ratings" / "chulane.jsonl").read_bytes()
    assert manifest["decks"]["chulane"]["sha256"] == hashlib.sha256(raw).hexdigest()

    loaded = provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
    assert loaded is not None
    assert sorted(loaded) == [OID_A, OID_B]
    assert loaded[OID_A]["h_base"] == 80
    assert loaded[OID_A]["status"] == "ok"
    assert loaded[OID_B]["player_scaling"] is None
    scaling = loaded[OID_A]["player_scaling"]
    assert isinstance(scaling, dict) and scaling["deltas"]["8"] == 10
    assert scaling["confidence"] == "working_single"


def test_loader_returns_none_without_files_or_for_other_deck(tmp_path: Path) -> None:
    data = _write(tmp_path, [_row()])
    assert provisional_ratings.load_provisional_ratings(None, "chulane") is None
    assert provisional_ratings.load_provisional_ratings(tmp_path / "nothing", "chulane") is None
    assert (
        provisional_ratings.load_provisional_ratings(data, "tam", repo_root=tmp_path / "r") is None
    )
    with pytest.raises(ValueError, match="unsupported commander deck"):
        provisional_ratings.load_provisional_ratings(data, "rogshai")


def test_loader_rejects_hash_mismatch(tmp_path: Path) -> None:
    data = _write(tmp_path, [_row()])
    path = data / "provisional_ratings" / "chulane.jsonl"
    path.write_bytes(path.read_bytes() + b"\n")
    assert (
        provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
        is None
    )


def test_loader_rejects_row_count_mismatch(tmp_path: Path) -> None:
    data = _write(tmp_path, [_row(OID_A), _row(OID_B)])
    folder = data / "provisional_ratings"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    manifest["decks"]["chulane"]["row_count"] = 5
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert (
        provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
        is None
    )


def test_loader_rejects_duplicate_oracle_id_never_partial(tmp_path: Path) -> None:
    data = _write(tmp_path, [_row(OID_A), _row(OID_B)])
    lines = [json.dumps(_row(OID_A)), json.dumps(_row(OID_B)), json.dumps(_row(OID_A))]
    # The manifest counts the two distinct ids, so only the duplicate check can refuse the file.
    _rewrite(data, "chulane", lines, row_count=2)
    assert (
        provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
        is None
    )


@pytest.mark.parametrize(
    "bad",
    [
        _row(player_scaling=_scaling(deltas={"4": -10, "5": -5, "6": 5, "7": 5, "8": 10})),
        _row(player_scaling=_scaling(deltas={"4": -10, "5": -5, "6": 0, "7": 5, "8": 20})),
        _row(player_scaling=_scaling(deltas={"4": -10, "5": -3, "6": 0, "7": 5, "8": 10})),
        _row(player_scaling=_scaling(direction="neutral")),
        _row(player_scaling=_scaling(direction="bogus")),
        _row(player_scaling=_scaling(confidence="qualified")),
        _row(h_base=82),
        _row(h_base=105),
        _row(h_base=True),
        _row(h_base=None),
        _row(status="reviewed"),
        _row(status="hold"),
        _row(oracle_id="NOT-A-UUID"),
        _row(name=""),
        _row(land="no"),
    ],
)
def test_loader_rejects_each_invalid_row_and_returns_nothing(
    tmp_path: Path, bad: dict[str, object]
) -> None:
    data = _write(tmp_path, [_row(OID_B)])
    _rewrite(data, "chulane", [json.dumps(_row(OID_B)), json.dumps(bad)])
    assert (
        provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
        is None
    )


def test_hold_row_requires_null_h_and_loads_without_score(tmp_path: Path) -> None:
    data = _write(tmp_path, [_row(OID_A)])
    hold = _row(OID_B, status="hold", h_base=None, player_scaling=None)
    _rewrite(data, "chulane", [json.dumps(_row(OID_A)), json.dumps(hold)])
    loaded = provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
    assert loaded is not None
    assert loaded[OID_B]["status"] == "hold"
    assert loaded[OID_B]["h_base"] is None


@pytest.mark.parametrize(
    "key", ["bracket", "bracket_score", "price_eur", "owned", "usage_weight", "simulation_weight"]
)
def test_loader_rejects_bracket_price_ownership_usage_simulation_keys(
    tmp_path: Path, key: str
) -> None:
    data = _write(tmp_path, [_row(OID_A)])
    _rewrite(data, "chulane", [json.dumps(_row(OID_A, **{key: 1}))])
    assert (
        provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
        is None
    )


def test_loader_rejects_nested_forbidden_key_in_scaling(tmp_path: Path) -> None:
    data = _write(tmp_path, [_row(OID_A)])
    bad = _row(OID_A, player_scaling=_scaling(bracket_weight=3))
    _rewrite(data, "chulane", [json.dumps(bad)])
    assert (
        provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
        is None
    )


def test_loader_rejects_data_folder_inside_repository(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    data = repo / "studio-data"
    provisional_ratings.write_provisional_ratings(
        tmp_path / "outside", {"chulane": [_row()]}, repo_root=repo
    )
    # Same bytes copied under the repository root: the loader must still refuse them.
    folder = data / "provisional_ratings"
    folder.mkdir(parents=True)
    for item in (tmp_path / "outside" / "provisional_ratings").iterdir():
        (folder / item.name).write_bytes(item.read_bytes())
    assert provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=repo) is None
    assert (
        provisional_ratings.load_provisional_ratings(
            tmp_path / "outside", "chulane", repo_root=repo
        )
        is not None
    )


def test_loader_rejects_symlinked_file_and_directory(tmp_path: Path) -> None:
    data = _write(tmp_path, [_row()])
    folder = data / "provisional_ratings"
    real = tmp_path / "elsewhere.jsonl"
    real.write_bytes((folder / "chulane.jsonl").read_bytes())
    (folder / "chulane.jsonl").unlink()
    (folder / "chulane.jsonl").symlink_to(real)
    assert (
        provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
        is None
    )

    data2 = _write(tmp_path / "second", [_row()])
    moved = tmp_path / "moved"
    (data2 / "provisional_ratings").rename(moved)
    (data2 / "provisional_ratings").symlink_to(moved, target_is_directory=True)
    assert (
        provisional_ratings.load_provisional_ratings(data2, "chulane", repo_root=tmp_path / "r")
        is None
    )


def test_loader_rejects_symlinked_manifest(tmp_path: Path) -> None:
    data = _write(tmp_path, [_row()])
    folder = data / "provisional_ratings"
    real = tmp_path / "manifest-real.json"
    real.write_bytes((folder / "manifest.json").read_bytes())
    (folder / "manifest.json").unlink()
    (folder / "manifest.json").symlink_to(real)
    assert (
        provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
        is None
    )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m.update(qualified=True),
        lambda m: m.update(provisional=False),
        lambda m: m.update(schema="cpl.qualified_rating_import.v1"),
        lambda m: m["decks"]["chulane"].update(sha256="0" * 64),
        lambda m: m.pop("decks"),
    ],
)
def test_loader_rejects_manifest_that_claims_qualification_or_breaks_schema(
    tmp_path: Path, mutate: object
) -> None:
    data = _write(tmp_path, [_row()])
    path = data / "provisional_ratings" / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    mutate(manifest)  # type: ignore[operator]
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert (
        provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
        is None
    )


def test_loader_rejects_duplicate_json_key_and_non_finite_number(tmp_path: Path) -> None:
    data = _write(tmp_path, [_row()])
    dup = json.dumps(_row()).replace('"status": "ok"', '"status": "ok", "status": "ok"')
    _rewrite(data, "chulane", [dup])
    assert (
        provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
        is None
    )
    nan = json.dumps(_row()).replace('"h_base": 80', '"h_base": NaN')
    _rewrite(data, "chulane", [nan])
    assert (
        provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
        is None
    )


def test_writer_refuses_data_folder_inside_repository_and_writes_nothing(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    with pytest.raises(provisional_ratings.ProvisionalRatingsError, match="inside repository"):
        provisional_ratings.write_provisional_ratings(
            repo / "data", {"chulane": [_row()]}, repo_root=repo
        )
    assert not (repo / "data").exists()


def test_writer_rejects_invalid_duplicate_or_land_rows_without_partial_output(
    tmp_path: Path,
) -> None:
    data = tmp_path / "data"
    for rows in (
        [_row(OID_A), _row(OID_A)],
        [_row(OID_A, h_base=83)],
        [_row(OID_A, bracket=3)],
        [_row(OID_A, land=True)],
    ):
        with pytest.raises(provisional_ratings.ProvisionalRatingsError):
            provisional_ratings.write_provisional_ratings(
                data, {"chulane": rows}, repo_root=tmp_path / "repo"
            )
        assert not (data / "provisional_ratings").exists()


def test_writer_rejects_unknown_deck_and_keeps_other_deck_entry(tmp_path: Path) -> None:
    data = _write(tmp_path, [_row(OID_A)], deck="chulane")
    provisional_ratings.write_provisional_ratings(
        data, {"tam": [_row(OID_B)]}, repo_root=tmp_path / "repo"
    )
    both_c = provisional_ratings.load_provisional_ratings(data, "chulane", repo_root=tmp_path / "r")
    both_t = provisional_ratings.load_provisional_ratings(data, "tam", repo_root=tmp_path / "r")
    assert both_c is not None and sorted(both_c) == [OID_A]
    assert both_t is not None and sorted(both_t) == [OID_B]
    with pytest.raises(ValueError, match="unsupported commander deck"):
        provisional_ratings.write_provisional_ratings(
            data, {"rogshai": [_row()]}, repo_root=tmp_path / "repo"
        )


def test_writer_is_deterministic_and_leaves_no_temp_files(tmp_path: Path) -> None:
    rows = [_row(OID_B), _row(OID_A)]
    first = _write(tmp_path / "one", rows)
    second = _write(tmp_path / "two", list(reversed(rows)))
    a = (first / "provisional_ratings" / "chulane.jsonl").read_bytes()
    b = (second / "provisional_ratings" / "chulane.jsonl").read_bytes()
    assert a == b
    names = sorted(p.name for p in (first / "provisional_ratings").iterdir())
    assert names == ["chulane.jsonl", "manifest.json"]


def test_provisional_files_never_enable_the_qualified_release_gate(tmp_path: Path) -> None:
    from commander_lab.studio import rating_release_gate

    data = _write(tmp_path, [_row()])
    gate = rating_release_gate.evaluate_release_gate("chulane", 6, data_folder=data)
    assert gate["live_sf_tiers_enabled"] is False
    assert gate["nonland_sf_tiers_enabled"] is False
    assert gate["land_sf_tiers_enabled"] is False
    assert gate["evidence_only"] is True
    assert gate["receipt_sha256"] is None
    assert rating_release_gate.load_qualified_ratings(data, "chulane", 6) is None

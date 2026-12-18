"""Local regression tests for the fresh Builder rating/proof boundary (#2108)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import builder, finder_pool_filter, rating_release_gate, web
from tests.unit.test_finder_pool_filter_2108 import OID_OWNED_EXPENSIVE, _seed_synthetic_studio
from tests.unit.test_finder_pool_l3_working_retention_2108 import _standalone_l3_fixture


@pytest.mark.parametrize("deck", ["chulane", "tam"])
def test_owned_default_revalidates_proof_with_warm_raw_pool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, deck: str
) -> None:
    data = _seed_synthetic_studio(tmp_path / "sample")
    work = {
        "oracle_id": OID_OWNED_EXPENSIVE,
        "name": "Owned Expensive Relic",
        "land": False,
        "h_base": 75,
        "status": "reviewed",
    }
    monkeypatch.setattr(
        finder_pool_filter, "_load_working_scores", lambda *_: {OID_OWNED_EXPENSIVE: work}
    )
    _standalone_l3_fixture(tmp_path, data, deck, [{**work, "h_base": 95}])
    receipt = data / "qualified_ratings" / f"{deck}_receipt.json"
    original_receipt = receipt.read_bytes()
    base_calls = 0
    real = builder.pool_cards

    def tracked(*args, **kwargs):
        nonlocal base_calls
        base_calls += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(builder, "pool_cards", tracked)
    api = TestClient(web.create_app(data))
    params = {"commander": finder_pool_filter.COMMANDERS[deck]}

    def request(view: dict[str, str] | None = None):
        response = api.get("/api/pool", params={**params, **(view or {})})
        assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
        value = response.json()
        card = next(row for row in value["cards"] if row["oracle_id"] == OID_OWNED_EXPENSIVE)
        return value["rating_release_status"], card["rating_h"], card["rating_tier"]

    assert request() == ("RELEASED_NONLAND_L3_LAND_HOLD", 95, "S")
    assert request() == ("RELEASED_NONLAND_L3_LAND_HOLD", 95, "S")
    assert base_calls == 1

    # Same-content JSON with different bytes no longer matches the imported proof.
    receipt.write_bytes(original_receipt + b"\n")
    assert request() == ("STOP", 75, None)
    assert base_calls == 1
    receipt.write_bytes(original_receipt)
    assert request() == ("RELEASED_NONLAND_L3_LAND_HOLD", 95, "S")

    # A revoked receipt must not reappear via any prior, warm owned/relevant view.
    receipt.unlink()
    assert request() == ("STOP", 75, None)
    assert base_calls == 1
    assert request({"include_unowned": "true", "relevant_pool": "true"}) == ("STOP", 75, None)

    # Race fixture: the same request must not combine the old gate and a valid new import.
    receipt.write_bytes(original_receipt)
    alternate = tmp_path / "synthetic-second-profile"
    _standalone_l3_fixture(alternate, alternate, deck, [{**work, "h_base": 90}])
    new_files = alternate / "qualified_ratings"
    old_files = data / "qualified_ratings"
    actual_load = rating_release_gate.load_qualified_ratings

    def rotate(*args, **kwargs):
        for item in sorted(new_files.iterdir()):
            (old_files / item.name).write_bytes(item.read_bytes())
        return actual_load(*args, **kwargs)

    monkeypatch.setattr(rating_release_gate, "load_qualified_ratings", rotate)
    assert request() == ("STOP", 75, None)
    monkeypatch.setattr(rating_release_gate, "load_qualified_ratings", actual_load)
    assert request() == ("RELEASED_NONLAND_L3_LAND_HOLD", 90, "S")
    raw_pin = old_files / f"{deck}.json"
    altered_pin = json.loads(raw_pin.read_text(encoding="utf-8"))
    altered_pin["dataset_sha256"] = "0" * 64
    raw_pin.write_text(json.dumps(altered_pin), encoding="utf-8")
    assert request() == ("STOP", 75, None)

"""The board reads the latest approved projection, never H from the usage model."""

import gzip
import json
from collections import Counter
from pathlib import Path

import pytest

from commander_lab.studio import card_assessments as ratings
from commander_lab.studio.curated_snapshot import STUDIO


def test_snapshot_identity_counts_and_held_null() -> None:
    tam, chulane = (ratings.snapshot(d) for d in ("tam", "chulane"))
    assert [len(tam), len(chulane)] == [1649, 5660]
    assert len(set(tam) | set(chulane)) == 6687
    assert len(set(tam) & set(chulane)) == 622
    assert sum(r["land"] is True for r in tam.values()) == 401
    assert sum(r["land"] is True for r in chulane.values()) == 425
    rows = [*tam.values(), *chulane.values()]
    assert Counter(r["status"] for r in rows) == {"reviewed": 1312, "single": 5996, "hold": 1}
    assert Counter(r["version"] for r in rows) == {"rc2": 7015, "partial1": 282, "partial2": 12}
    assert [r["name"] for r in rows if r["h"] is None] == ["Carpet of Flowers"]
    assert sum(r["h"] == 0 for r in rows) == 3
    assert all("tier" not in row for row in rows)
    by_name = {r["name"]: r for r in chulane.values()}
    assert by_name["Glimpse of Nature"]["h"] == 65
    assert by_name["Glimpse of Nature"]["version"] == "partial2"


def test_rejects_source_drift_even_after_cache(tmp_path: Path) -> None:
    name = "comparison.jsonl.gz"
    packed = (STUDIO / name).read_bytes()
    target = tmp_path / name
    target.write_bytes(packed)
    assert len(ratings.snapshot("tam", tmp_path)) == 1649
    for data in (packed[:-1], packed + b"!", packed[:-2] + b"!!", gzip.compress(b"{}")):
        target.write_bytes(data)
        with pytest.raises(ValueError):
            ratings.snapshot("tam", tmp_path)
    target.unlink()
    with pytest.raises(OSError):
        ratings.snapshot("tam", tmp_path)
    with pytest.raises(ValueError):
        ratings.snapshot("other")


def test_panel_is_separate_and_has_no_point_estimates_or_tiers(tmp_path: Path) -> None:
    data = ratings.land_controls("tam")
    assert len(data) == 24 and not ratings.land_controls("chulane")
    assert set(data).isdisjoint(set(ratings.snapshot("tam")) | set(ratings.snapshot("chulane")))
    assert Counter(x["band"] for x in data.values()) == {
        "15-25": 4,
        "30-40": 5,
        "45-55": 12,
        "60-70": 2,
        None: 1,
    }
    assert [r["name"] for r in data.values() if r["band"] is None] == ["Sunscorched Divide"]
    assert all(set(r) == {"name", "panel", "band"} for r in data.values())
    path = tmp_path / "land_review.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        ratings.land_controls("tam", tmp_path)


def test_preserves_replaced_values_never_crosses_decks(tmp_path: Path) -> None:
    ch = ratings.board("chulane", tmp_path)
    assert ch["context"] is None and ch["controls"] == {}
    oracle_id = "2ffc6372-f63b-4f32-8dd0-2d7938aeb412"
    assert ratings.snapshot("tam")[oracle_id]["h"] == 75
    assert ratings.snapshot("chulane")[oracle_id]["h"] is None
    assert not list(tmp_path.iterdir())


def test_independent_capsule_matches_both_receipts() -> None:
    from scripts.analysis.land_review_projection import project

    controls = ratings.land_controls("tam")
    identities = {item["name"]: oid for oid, item in controls.items()}
    assert project(identities) == (STUDIO / "land_review.json").read_bytes()
    identities["Blooming Marsh"] = identities["Mech Hangar"]
    with pytest.raises(ValueError):
        project(identities)


def test_context_uses_exact_commanders_and_unique_ids_only() -> None:
    import sqlite3

    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE card_fact (card_id, oracle_name, oracle_id, commander_legal, color_identity, type_line);
        CREATE TABLE inventory (card_id, owned_lower_bound, quantity_exact, available_lower_bound);
        CREATE TABLE scryfall_card (oracle_id, name, type_line, mana_cost, keywords, image_front, image_back);
        CREATE TABLE card_signal (commander_name,signal,card_name,numerator,denominator,source_id);
        CREATE TABLE source (source_id,snapshot_date);
        INSERT INTO source VALUES ('src','2026-11-15');
        INSERT INTO card_fact VALUES ('cmd','Chulane, Teller of Tales','cmd',1,'WUG','Creature');
        INSERT INTO card_fact VALUES ('other','Wrong','bad',1,'WUG','Creature');
        INSERT INTO inventory VALUES ('other',1,1,1);
        INSERT INTO card_signal VALUES ('Tam, the Possibility','edhrec_bracket_inclusion:upgraded','Card',8,9,'src'),
          ('Chulane, Teller of Tales','edhrec_bracket_inclusion:optimized','Card',0,7,'src'),
          ('Chulane, Teller of Tales','edhrec_bracket_inclusion:cedh','Card',3,2,'src');
    """)
    oid = "2ffc6372-f63b-4f32-8dd0-2d7938aeb412"
    db.execute("INSERT INTO card_fact VALUES ('test','Card',?,1,'G','Creature')", (oid,))
    db.execute("INSERT INTO inventory VALUES ('test',2,1,0)")
    db.execute(
        "INSERT INTO scryfall_card VALUES (?, 'Card', 'Creature', '{G}', 'Landfall, Other', null,null)",
        (oid,),
    )
    catalog = {oid: "Card"}

    def read() -> ratings._LocalContext:
        return ratings.local_context(db, "chulane", catalog)

    result = read()
    assert result["facts"][oid]["keywords"] == ["Landfall"]
    db.execute("ALTER TABLE card_fact ADD COLUMN oracle_text TEXT")
    db.execute("UPDATE card_fact SET oracle_text='real effect' WHERE card_id='test'")
    detail = ratings._inspection(db, "chulane", oid, result)
    assert detail["card_id"] == "test" and detail["available"] == 0
    assert detail["text"] == "real effect" and detail["commander"] == "Chulane, Teller of Tales"
    assert detail["observations"] == {"B4": {"n": 0, "total": 7, "date": "2026-11-15"}}
    assert not ({"h", "scores", "inventory", "tier"} & detail.keys())
    with pytest.raises(KeyError):
        ratings._inspection(db, "chulane", "bad", result)
    assert result["unresolved"] == 1
    assert result["inventory"][oid]["owned"] and result["inventory"][oid]["free"] == 0
    assert result["inclusion"][oid] == {"B4": {"n": 0, "total": 7, "date": "2026-11-15"}}
    db.execute("INSERT INTO card_signal SELECT * FROM card_signal WHERE numerator=0")
    assert read()["inclusion"][oid] == {}
    db.execute("UPDATE inventory SET owned_lower_bound=0, quantity_exact=0")
    assert not read()["inventory"]
    db.execute("UPDATE inventory SET quantity_exact=1")
    assert read()["inventory"][oid]["owned"] is False
    with pytest.raises(KeyError):
        ratings._inspection(db, "chulane", oid, read())
    for owned, free in [(0, 1), (1, -1), (1, None), (1, "1")]:
        db.execute(
            "UPDATE inventory SET owned_lower_bound=?, available_lower_bound=?", (owned, free)
        )
        assert not read()["inventory"] and read()["unresolved"] == 2
    db.execute("UPDATE inventory SET owned_lower_bound=1, available_lower_bound=1")
    db.execute("UPDATE scryfall_card SET name='Wrong'")
    assert not read()["inventory"] and not read()["inclusion"]
    with pytest.raises(KeyError):
        ratings._inspection(db, "chulane", oid, read())
    db.close()


def test_http_reads_only_fixed_assessments_no_fallback_or_other_scopes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from commander_lab.studio.web import create_app

    endpoint = "/api/card-assessments/"
    with TestClient(create_app(tmp_path)) as client:
        for deck, n, status in (
            ("tam", 1649, "historical_c4_exposure"),
            ("chulane", 5660, "not_applicable"),
        ):
            response = client.get(endpoint + deck)
            assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
            body = response.json()
            assert body["evidence_only"] is True and body["control_status"] == status
            assert len(body["scores"]) == n and body["players"] == 6 and body["bracket"] == 3
        assert client.get(endpoint + "other").status_code == 422
        scoped = endpoint + "tam/owned/2ffc6372-f63b-4f32-8dd0-2d7938aeb412"
        assert client.get(scoped + "?players=4").status_code == 422
        assert client.get(scoped).status_code == 503  # No local profile, no cross-scope fallback.
        for query in ("players=4", "players=8", "bracket=4", "bracket=5", "deck=chulane"):
            assert client.get(endpoint + "tam?" + query).status_code == 422

        def no_snapshot(*args: object) -> dict:
            raise ValueError("archive changed")

        monkeypatch.setattr(ratings, "snapshot", no_snapshot)
        assert client.get(endpoint + "tam").status_code == 503

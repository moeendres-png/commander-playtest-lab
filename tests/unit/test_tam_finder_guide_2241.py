"""One explicitly selected local guide projection; all values are synthetic."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import StudioStore, tam_finder_evidence, tam_prices
from commander_lab.studio.tam_prices import selected_guide_value
from commander_lab.studio.web import create_app
from tests.unit.test_studio_tam_finder_evidence import (
    DFC,
    INEXACT,
    LOOKALIKE,
    MAIN,
    TAM_COMMANDER_NAME,
    UNKNOWN,
    UNOWNED,
    ZERO,
    _facts,
)

_CARD = "00000000-0000-4000-8000-000000000001"
_OTHER = "00000000-0000-4000-8000-000000000002"
_DAY = date(2026, 12, 10)
_SCHEMA = """
CREATE TABLE tam_cardmarket_guide (
    oracle_id TEXT PRIMARY KEY, low_cents, low_finish, low_set_code,
    low_collector_number, trend_cents
);
CREATE TABLE tam_cardmarket_guide_snapshot (
    snapshot_id INTEGER PRIMARY KEY, guide_date, date_basis, imported_at,
    printings_known, printings_matched, name_mismatches, name_check, file_sha256
);
"""


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    connection.executescript(_SCHEMA)
    try:
        yield connection
    finally:
        connection.close()


def _seed(
    db,
    *,
    low=123,
    trend=234,
    finish="foil",
    snapshot_day="2026-12-10",
    checked=1,
    digest="a" * 64,
    date_basis="createdAt",
    with_value=True,
    with_snapshot=True,
):
    with db:
        if with_snapshot:
            db.execute(
                "INSERT INTO tam_cardmarket_guide_snapshot VALUES (1, ?, ?, 'fixture', "
                "2, 1, 0, ?, ?)",
                (snapshot_day, date_basis, checked, digest),
            )
        db.execute(
            "INSERT INTO tam_cardmarket_guide VALUES (?, 345, 'nonfoil', 'syn', '002', 456)",
            (_OTHER,),
        )
        if with_value:
            db.execute(
                "INSERT INTO tam_cardmarket_guide VALUES (?, ?, ?, 'syn', '001', ?)",
                (_CARD, low, finish, trend),
            )
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")


def _pick(db, **options):
    return selected_guide_value(
        db,
        **{
            "oracle_id": _CARD,
            "authorized_oracle_id": _CARD,
            "ownership": "not_owned",
            "today": _DAY,
            **options,
        },
    )


@pytest.mark.parametrize(
    "options",
    [
        {"authorized_oracle_id": None},
        {"authorized_oracle_id": _OTHER},
        {"oracle_id": "synthetic-name", "authorized_oracle_id": "synthetic-name"},
        {"ownership": "owned"},
        {"ownership": "unknown"},
    ],
)
def test_authority_refusal_executes_no_price_queries(db, options):
    _seed(db)
    observed = []
    db.set_trace_callback(observed.append)
    assert _pick(db, **options) is None
    assert observed == []


def test_caller_must_supply_an_active_read_transaction(db):
    _seed(db)
    db.rollback()
    observed = []
    db.set_trace_callback(observed.append)
    assert _pick(db) is None
    assert observed == []


@pytest.mark.parametrize("row_factory", [None, sqlite3.Row], ids=["tuple", "named"])
def test_one_exact_card_low_does_not_expose_any_other_price_or_private_metadata(db, row_factory):
    db.row_factory = row_factory
    _seed(db)
    observed = []
    db.set_trace_callback(observed.append)
    assert _pick(db) == {
        "eur_cents": 123,
        "currency": "EUR",
        "source": "cardmarket_guide",
        "as_of": "2026-12-10",
        "basis": "low",
        "finish": "foil",
    }
    assert len(observed) == 2
    assert _OTHER not in "".join(observed)
    assert all(query.lstrip().startswith("SELECT") for query in observed)


def test_absent_low_uses_only_valid_trend_without_inventing_finish(db):
    _seed(db, low=None, trend=234, finish="foil", snapshot_day="2026-11-26")
    answer = _pick(db)
    assert answer is not None
    assert (
        answer["basis"],
        answer["eur_cents"],
        answer["finish"],
        answer["as_of"],
    ) == (
        "trend",
        234,
        None,
        "2026-11-26",
    )


@pytest.mark.parametrize(
    "options",
    [
        {"low": 0},
        {"low": -1},
        {"low": 123.9},
        {"low": 123.0},
        {"low": "123"},
        {"low": b"123"},
        {"low": 100_000_001},
        {"low": 123, "finish": None},
        {"low": 123, "finish": "unknown"},
        {"low": None, "trend": 0},
        {"low": None, "trend": 1.25},
        {"with_value": False},
    ],
)
def test_nonverified_figure_never_becomes_zero_or_rounded_integer(db, options):
    _seed(db, **options)
    assert _pick(db) is None


@pytest.mark.parametrize(
    "options",
    [
        {"with_snapshot": False},
        {"snapshot_day": "2026-11-25"},
        {"snapshot_day": "2026-12-11"},
        {"snapshot_day": "2026-02-29"},
        {"snapshot_day": "20261210"},
        {"snapshot_day": "2026-12-10T00:00:00+00:00"},
        {"checked": 0},
        {"checked": "1"},
        {"digest": "unknown"},
        {"date_basis": "file_mtime"},
    ],
)
def test_missing_stale_future_or_unverified_guide_does_not_read_card_amount(db, options):
    _seed(db, **options)
    observed = []
    db.set_trace_callback(observed.append)
    assert _pick(db) is None
    assert len(observed) == 1
    assert "tam_cardmarket_guide_snapshot" in observed[0]


def test_pre_migration_missing_optional_price_tables_are_unknown():
    db = sqlite3.connect(":memory:")
    try:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        assert _pick(db) is None
    finally:
        db.close()


_DETAIL = "/api/tam/shortlist"
_VIEW = {**MAIN, "draft_stamp": ""}
_HEADERS = {"X-Studio": "1"}


@pytest.fixture
def route_store(tmp_path):
    folder = tmp_path / "values"
    path = _facts(folder)
    today = datetime.now(UTC).date().isoformat()
    with closing(StudioStore.open(folder)) as store, store.connection as connection:
        connection.execute(
            "INSERT INTO tam_cardmarket_guide_snapshot VALUES "
            "(1, ?, 'createdAt', ?, 'synthetic', 5, 5, 5, 0, 1, 5)",
            (today, "a" * 64),
        )
        connection.executemany(
            "INSERT INTO tam_cardmarket_guide VALUES (?, ?, 'foil', 'syn', '1', 234)",
            [(ZERO, 351), (DFC, 542), (UNKNOWN, 739), (INEXACT, 987), (LOOKALIKE, 1052)],
        )
    return folder, path, today


def _trace_selected(monkeypatch):
    events = []
    original = tam_finder_evidence.read_snapshot

    @contextmanager
    def observe(*args):
        with original(*args) as connection:
            assert connection.execute("PRAGMA query_only").fetchone() == (1,)
            assert connection.in_transaction
            connection.set_trace_callback(events.append)
            yield connection

    monkeypatch.setattr(tam_finder_evidence, "read_snapshot", observe)
    return events


def _detail(client, oracle=ZERO, **scope):
    return client.get(
        _DETAIL,
        params={**_VIEW, "oracle_id": oracle, "selection": "detail", **scope},
        headers=_HEADERS,
    )


def test_native_selected_route_reads_only_one_exact_nonowned_off_deck_card(
    route_store, monkeypatch
):
    folder, path, today = route_store
    app = create_app(folder)
    before = {f.name: f.read_bytes() for f in folder.iterdir() if f.is_file()}
    events = _trace_selected(monkeypatch)

    def forbidden(*_args, **_kwargs):
        pytest.fail("opening selected detail must not prepare or migrate the store")

    monkeypatch.setattr(StudioStore, "open", forbidden)
    monkeypatch.setattr(tam_prices, "_local_finder_snapshot", forbidden)
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = _detail(client)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["referrer-policy"] == "no-referrer"
        result = response.json()
        assert set(result) == {"states", "card", "guide"}
        assert result["card"]["oracle_id"] == ZERO
        assert not any(state["enabled"] for state in result["states"])
        assert result["guide"] == {
            "eur_cents": 234,
            "basis": "trend",
            "finish": None,
            "source": "cardmarket_guide",
            "currency": "EUR",
            "as_of": today,
        }
        queries = [command for command in events if "tam_cardmarket_guide" in command]
        assert len(queries) == 2 and ZERO in queries[1]
        assert DFC not in response.text and DFC not in queries[1]
        assert all(sql.lstrip().startswith("SELECT") for sql in events)
        assert path.exists()
    assert {f.name: f.read_bytes() for f in folder.iterdir() if f.is_file()} == before


@pytest.mark.parametrize("oracle", [DFC, UNKNOWN, INEXACT, UNOWNED])
def test_priced_owned_and_unproven_cards_are_unknown_without_guide_sql(
    route_store, monkeypatch, oracle
):
    folder, _, _ = route_store
    events = _trace_selected(monkeypatch)

    def forbidden(*_args, **_kwargs):
        pytest.fail("unproven ownership must not read the Finder file")

    monkeypatch.setattr(tam_prices, "_local_finder_snapshot", forbidden)
    with TestClient(create_app(folder), client=("127.0.0.1", 50000)) as client:
        response = _detail(client, oracle)
    assert response.status_code == 200 and response.json()["guide"] is None
    assert not any("tam_cardmarket_guide" in command for command in events)


def test_wrong_deck_revision_oracle_missing_marker_lan_and_batch_rejected_without_guide_sql(
    route_store, monkeypatch
):
    folder, _, _ = route_store
    events = _trace_selected(monkeypatch)
    params = {**_VIEW, "oracle_id": ZERO, "selection": "detail"}

    def forbidden(*_args, **_kwargs):
        pytest.fail("unauthorized selection must not read the Finder file")

    monkeypatch.setattr(tam_prices, "_local_finder_snapshot", forbidden)
    with TestClient(create_app(folder), client=("127.0.0.1", 50000)) as client:
        assert client.get(_DETAIL, params=params).status_code == 403
        assert (
            client.get(
                _DETAIL, params=params, headers={**_HEADERS, "Host": "outside.invalid"}
            ).status_code
            == 403
        )
        assert _detail(client, deck_id="chulane", revision_id="chulane-r1").status_code == 403
        assert _detail(client, revision_id="tam-r0").status_code == 409
        assert _detail(client, draft_stamp="2026-12-10T01:23:45Z").status_code == 409
        assert _detail(client, LOOKALIKE).status_code == 404
        assert _detail(client, ZERO.upper().replace("0", "A", 1)).status_code == 422
        assert _detail(client, after=ZERO).status_code == 422
        assert _detail(client, selection="all").status_code == 422
        assert _detail(client, selection="detail", guide="all").status_code == 422
        assert (
            client.get(
                _DETAIL, params=[*params.items(), ("oracle_id", DFC)], headers=_HEADERS
            ).status_code
            == 422
        )
    assert not any("tam_cardmarket_guide" in command for command in events)


def test_regular_card_marks_list_ability_search_and_evidence_never_read_projection(
    route_store, monkeypatch
):
    folder, _, _ = route_store
    events = _trace_selected(monkeypatch)

    def forbidden(*_args, **_kwargs):
        pytest.fail("non-detail reads must never open the Finder file")

    monkeypatch.setattr(tam_prices, "_local_finder_snapshot", forbidden)
    with TestClient(create_app(folder), headers=_HEADERS, client=("127.0.0.1", 50000)) as client:
        selected = client.get(_DETAIL, params={**_VIEW, "oracle_id": ZERO})
        assert selected.status_code == 200
        assert set(selected.json()) == {"key", "states", "card"}
        write = client.put(
            _DETAIL,
            json={
                **_VIEW,
                "oracle_id": ZERO,
                "marker": "interesting",
                "enabled": True,
                "expected_generation": 0,
            },
        )
        assert write.status_code == 200
        page = client.get(_DETAIL, params=_VIEW)
        assert page.status_code == 200 and set(page.json()["cards"][0]) == {"key", "states", "card"}
        evidence = client.get("/api/tam/planeswalker-evidence", params={**_VIEW, "oracle_id": ZERO})
        assert evidence.status_code == 200
        assert set(evidence.json()) == {"oracle_id", "ownership", "inclusion", "limited"}
        search = client.get(
            "/api/tam/planeswalker-abilities",
            params={"commander": TAM_COMMANDER_NAME, "q": "Exact Zero"},
        )
        assert search.status_code == 200 and set(search.json()["rows"][0]) == {
            "oracle_id",
            "face",
            "prefix",
            "text",
        }
    assert not any("tam_cardmarket_guide" in command for command in events)


def test_detail_missing_database_does_not_create_a_store(tmp_path):
    absent = tmp_path / "not-initialized"
    with TestClient(create_app(absent)) as client:
        response = _detail(client)
    assert response.status_code == 503 and not absent.exists()


def test_cross_deck_branch_mismatch_is_denied_even_when_other_revision_is_tam(
    route_store, monkeypatch
):
    folder, _, _ = route_store
    with closing(StudioStore.open(folder)) as store, store.connection as connection:
        connection.execute(
            "UPDATE deck_revision_card SET card_id='tam-c' WHERE revision_id='chulane-r1'"
        )
        connection.execute(
            "UPDATE deck_branch SET revision_id='chulane-r1' WHERE deck_id='tam' AND branch='main'"
        )
    events = _trace_selected(monkeypatch)
    with TestClient(create_app(folder)) as client:
        assert _detail(client, revision_id="chulane-r1").status_code == 403
    assert not any("tam_cardmarket_guide" in command for command in events)


def test_same_snapshot_keeps_price_and_ownership_consistent_during_concurrent_owner_write(
    route_store, monkeypatch
):
    folder, path, _ = route_store
    with closing(sqlite3.connect(path)) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    original = tam_finder_evidence._ownership
    commits = []

    def update_while_reading(connection, oracle):
        ownership = original(connection, oracle)
        if not commits:
            assert ownership == "not_owned" and connection.in_transaction
            with closing(sqlite3.connect(path, timeout=1)) as writer, writer:
                writer.execute("UPDATE inventory SET owned_lower_bound=1 WHERE card_id='zero-c'")
                writer.execute(
                    "UPDATE tam_cardmarket_guide SET trend_cents=259 WHERE oracle_id=?", (ZERO,)
                )
            commits.append(True)
        return ownership

    monkeypatch.setattr(tam_finder_evidence, "_ownership", update_while_reading)
    with TestClient(create_app(folder), client=("127.0.0.1", 50000)) as client:
        first = _detail(client)
        assert first.status_code == 200 and first.json()["guide"]["eur_cents"] == 234
        latest = _detail(client)
        assert latest.status_code == 200 and latest.json()["guide"] is None
    assert commits == [True]


def _finder_record(identity, stamp, *, amount=4.25, foil=False):
    return {
        "name_roh": "Stand-in row title",
        "oracle_name": "Stand-in Oracle name",
        "oracle_id": identity,
        "status": "karte",
        "eur_preis": amount,
        "variante": "foil (kein Nonfoil-Trend)" if foil else "nonfoil",
        "set": "syn",
        "sammlernummer": "12a",
        "preisart": "guenstigste Variante (Cardmarket-Trend)",
        "quelle": "Scryfall (Cardmarket-Trend EUR)",
        "bulk_stand": stamp.isoformat(timespec="milliseconds"),
        "abruf": stamp.isoformat(),
    }


def _write_finder(folder, stamp, *, amount=4.25, foil=False):
    target = folder / "tam-finder-preise.json"
    staged = folder / "stand-in-replacement.json"
    staged.write_text(
        json.dumps(
            [
                _finder_record(ZERO, stamp, amount=amount, foil=foil),
                _finder_record(DFC, stamp, amount=9.87),
            ]
        ),
        encoding="utf-8",
    )
    staged.replace(target)
    return target


@pytest.mark.parametrize("guide_failure", ["only_low", "stale", "entered_date", "unchecked"])
def test_opened_card_uses_local_snapshot_only_without_qualified_trend(route_store, guide_failure):
    folder, path, _ = route_store
    stamp = datetime.now(UTC) - timedelta(minutes=5)
    change, params = {
        "only_low": ("UPDATE tam_cardmarket_guide SET trend_cents=NULL WHERE oracle_id=?", (ZERO,)),
        "stale": (
            "UPDATE tam_cardmarket_guide_snapshot SET guide_date=?",
            ((stamp.date() - timedelta(days=20)).isoformat(),),
        ),
        "entered_date": ("UPDATE tam_cardmarket_guide_snapshot SET date_basis='angegeben'", ()),
        "unchecked": ("UPDATE tam_cardmarket_guide_snapshot SET name_check=0", ()),
    }[guide_failure]
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(change, params)
    price_file = _write_finder(folder, stamp)
    before = {f.name: f.read_bytes() for f in folder.iterdir() if f.is_file()}
    with TestClient(create_app(folder), client=("127.0.0.1", 50000)) as client:
        response = _detail(client)
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        assert response.json()["guide"] == {
            "eur_cents": 425,
            "currency": "EUR",
            "source": "scryfall_finder_estimate",
            "basis": "estimate",
            "finish": "nonfoil",
            "as_of": stamp.date().isoformat(),
        }
        assert DFC not in response.text and str(price_file) not in response.text
        assert _detail(client, DFC).json()["guide"] is None
    assert {f.name: f.read_bytes() for f in folder.iterdir() if f.is_file()} == before


def test_reopening_card_rereads_atomic_replacement_and_stale_or_invalid_becomes_unknown(
    route_store,
):
    folder, path, _ = route_store
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM tam_cardmarket_guide_snapshot")
    stamp = datetime.now(UTC) - timedelta(minutes=5)
    price_file = _write_finder(folder, stamp)
    with TestClient(create_app(folder), client=("127.0.0.1", 50000)) as client:
        assert _detail(client).json()["guide"]["eur_cents"] == 425
        _write_finder(folder, stamp, amount=1.23, foil=True)
        guide = _detail(client).json()["guide"]
        assert guide["eur_cents"] == 123 and guide["finish"] == "foil_fallback"
        _write_finder(folder, stamp - timedelta(days=15))
        assert _detail(client).json()["guide"] is None
        _write_finder(folder, stamp + timedelta(days=1))
        assert _detail(client).json()["guide"] is None
        price_file.write_text("invalid local snapshot", encoding="utf-8")
        assert _detail(client).json()["guide"] is None
        price_file.unlink()
        assert _detail(client).json()["guide"] is None


def test_remote_peer_with_loopback_host_never_reads_or_receives_price(route_store, monkeypatch):
    folder, _, _ = route_store
    events = _trace_selected(monkeypatch)

    def forbidden(*_args, **_kwargs):
        pytest.fail("remote peer must not run the price reader")

    monkeypatch.setattr(tam_prices, "selected_finder_price", forbidden)
    with TestClient(
        create_app(folder), base_url="http://127.0.0.1", client=("192.0.2.1", 50000)
    ) as client:
        response = _detail(client)
        assert response.status_code == 200
        assert response.json()["guide"] is None
    assert not any("tam_cardmarket_guide" in sql for sql in events)


def test_fixed_snapshot_rejects_nonfiles_symlinks_and_oversize(route_store, tmp_path):
    folder, _, _ = route_store
    fixed = folder / "tam-finder-preise.json"
    fixed.mkdir()
    assert tam_prices._local_finder_snapshot(folder) is None
    fixed.rmdir()
    with fixed.open("wb") as stream:
        stream.truncate(4 * 1024 * 1024 + 1)
    assert tam_prices._local_finder_snapshot(folder) is None
    fixed.unlink()
    alternate = tmp_path / "stand-in-outside.json"
    alternate.write_text("[]", encoding="utf-8")
    try:
        fixed.symlink_to(alternate)
    except OSError:
        pytest.skip("Creating symlinks is not permitted on this host")
    assert tam_prices._local_finder_snapshot(folder) is None


def test_fixed_snapshot_never_reads_a_repository_location(route_store, monkeypatch):
    folder, _, _ = route_store
    _write_finder(folder, datetime.now(UTC) - timedelta(minutes=5))
    monkeypatch.setattr(tam_prices, "_repository_root", lambda: folder.parent)
    assert tam_prices._local_finder_snapshot(folder) is None

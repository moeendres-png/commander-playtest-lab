"""Synthetic wire-level truth table for the source-only TAM rulings audit."""

import gzip
import hashlib
import io
import json
import socket
import sys
import urllib.error
from email.message import Message
from importlib import import_module
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    audit = import_module("verify_tam_ruling_source")
finally:
    sys.path.pop(0)

ORACLE_STAMP = "2026-12-10T12:01:07.381+00:00"
RULINGS_STAMP = "2026-12-10T12:00:49.062+00:00"
ORACLE_URL = f"{audit.CDN}/oracle-cards/oracle-cards-20261210120107.jsonl.gz"
RULINGS_URL = f"{audit.CDN}/rulings/rulings-20261210120049.jsonl.gz"
IDS = tuple(f"00000000-0000-4000-8000-{i:012x}" for i in range(1, 12))
TAM, PLAIN, BACK, DIGITAL, BANNED, EMBD, OTHER, OUT, REV, MISSING, EMPTY = IDS
WALKER = "Legendary Planeswalker — Fixture"
CREATURE = "Creature — Fixture"
NOTE = "SYNTHETIC ruling note must not be emitted"
PRICE = "SYNTHETIC price must not be emitted"


def _card(oracle: str, kind: str = CREATURE, **extra):
    return {
        "object": "card",
        "oracle_id": oracle,
        "layout": "normal",
        "name": f"Fixture {oracle}",
        "type_line": kind,
        "games": ["paper", "mtgo"],
        "legalities": {"commander": "legal"},
        "prices": {"eur": PRICE},
        **extra,
    }


def _face(kind, **extra):
    return {"object": "card_face", "type_line": kind, **extra}


def _ruling(oracle: str, **extra):
    return {
        "object": "ruling",
        "oracle_id": oracle,
        "source": "wotc",
        "comment": NOTE,
        "published_at": "2026-11-27",
        **extra,
    }


def _gzip(rows):
    return gzip.compress(b"".join(json.dumps(row).encode() + b"\n" for row in rows), mtime=0)


def _oracle_rows():
    return [
        _card(TAM, name="Tam, the Possibility"),
        _card(PLAIN, WALKER),
        _card(EMPTY, WALKER),
        _card(BACK, layout="transform", card_faces=[_face(CREATURE), _face(WALKER)]),
        _card(DIGITAL, WALKER, games=["arena"]),
        _card(BANNED, WALKER, legalities={"commander": "banned"}),
        _card(EMBD, "Emblem—Planeswalker"),
        _card(OTHER, name="Tam, the Possibility Replica"),
        {
            "object": "card",
            "layout": "reversible_card",
            "name": "Two-faced print",
            "games": ["paper"],
            "card_faces": [
                _face(WALKER, oracle_id=PLAIN),
                _face(CREATURE, oracle_id=REV),
            ],
        },
    ]


def _ruling_rows():
    return [
        _ruling(TAM),
        _ruling(TAM, source="scryfall", comment="Another synthetic origin"),
        _ruling(BACK),
        _ruling(PLAIN, source="scryfall"),  # positive in Scryfall only; zero in Wizards scope
        _ruling(DIGITAL),
        _ruling(OUT),
    ]


def _manifest(oracle, rulings):
    return {
        "object": "list",
        "has_more": False,
        "data": [
            {
                "object": "bulk_data",
                "id": audit.BULK_IDS[kind],
                "type": kind,
                "updated_at": stamp,
                "jsonl_download_uri": url,
                "compressed_size": len(payload),
            }
            for kind, stamp, url, payload in (
                ("oracle_cards", ORACLE_STAMP, ORACLE_URL, oracle),
                ("rulings", RULINGS_STAMP, RULINGS_URL, rulings),
            )
        ],
    }


class _Response(io.BytesIO):
    def __init__(self, data, url, *, declared=None, status=200, fragmented=False):
        super().__init__(data)
        self.url = url
        self.status = status
        self.fragmented = fragmented
        self.headers = Message()
        if declared != "missing":
            self.headers["Content-Length"] = str(len(data) if declared is None else declared)

    def geturl(self):
        return self.url

    def read(self, size=-1):
        if self.fragmented and size >= 0:
            size = min(size, 17)
        return super().read(size)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise AssertionError("live network is forbidden in the source verifier tests")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture
def scenario():
    oracle = _gzip(_oracle_rows())
    rulings = _gzip(_ruling_rows())
    manifest = _manifest(oracle, rulings)
    expected = {
        "oracle_cards": audit._timestamp(ORACLE_STAMP),
        "rulings": audit._timestamp(RULINGS_STAMP),
    }
    requests = []
    pauses = []
    wire = {ORACLE_URL: oracle, RULINGS_URL: rulings}
    response_options = {}

    def opener(request, *, timeout):
        assert request.get_method() == "GET"
        assert request.get_header("Accept") == "application/json, application/gzip"
        assert request.get_header("User-agent") == audit.common.USER_AGENT
        assert timeout == audit.common.REQUEST_TIMEOUT_SECONDS
        url = request.full_url
        requests.append(url)
        data = wire.get(url, json.dumps(manifest).encode() if url == audit.INDEX else None)
        assert data is not None, f"unexpected request {url}"
        options = response_options.get(url, {}).copy()
        return _Response(data, options.pop("url", url), **options)

    def run():
        return audit._verify(expected, opener=opener, sleep=pauses.append)

    return {
        "run": run,
        "opener": opener,
        "requests": requests,
        "pauses": pauses,
        "wire": wire,
        "manifest": manifest,
        "responses": response_options,
    }


def test_verifies_two_complete_sources_and_distinguishes_known_zero_from_outside(
    scenario,
):
    scenario["responses"][audit.INDEX] = {"fragmented": True, "declared": "missing"}
    scenario["responses"][RULINGS_URL] = {"declared": "missing"}
    result = scenario["run"]()
    assert scenario["requests"] == [audit.INDEX, ORACLE_URL, RULINGS_URL]
    assert scenario["pauses"] == [2, 2]
    assert result["tam_oracle_id"] == TAM
    assert result["ruling_counts_by_oracle_id_and_publisher"] == {
        TAM: {"wotc": 1, "scryfall": 1},
        PLAIN: {"wotc": 0, "scryfall": 1},
        EMPTY: {"wotc": 0, "scryfall": 0},
        BACK: {"wotc": 1, "scryfall": 0},
    }
    assert result["in_scope_ruling_counts_by_publisher"] == {"wotc": 2, "scryfall": 2}
    assert result["outside_scope"] == "UNKNOWN"
    assert (
        result["ruling_bound"]
        == "publisher-specific records in this dated Scryfall Rulings snapshot only"
    )
    assert result["oracle_snapshot"]["rows"] == len(_oracle_rows())
    assert result["rulings_snapshot"]["rows"] == len(_ruling_rows())
    assert result["rulings_snapshot"]["unique_rows"] == len(_ruling_rows())
    assert result["rulings_snapshot"]["exact_repeated_rows"] == 0
    assert result["oracle_snapshot"]["updated_at"] != result["rulings_snapshot"]["updated_at"]
    for key, url in [
        ("oracle_snapshot", ORACLE_URL),
        ("rulings_snapshot", RULINGS_URL),
    ]:
        body = scenario["wire"][url]
        assert result[key]["bytes"] == result[key]["compressed_bytes"] == len(body)
        assert result[key]["sha256"] == hashlib.sha256(body).hexdigest()
    assert NOTE not in json.dumps(result) and PRICE not in json.dumps(result)
    assert "status" not in result  # synthetic injection never claims an authenticated direct read


def _set_rulings_wire(scenario, payload):
    scenario["wire"][RULINGS_URL] = payload
    scenario["manifest"]["data"][1]["compressed_size"] = len(payload)


def test_exact_ruling_repeats_are_not_extra_positives_or_partial_receipts(scenario):
    baseline = _ruling_rows()
    same_card_publisher_date_distinct_comment = _ruling(TAM, comment="A distinct synthetic ruling")
    same_card_date_comment_distinct_publisher = _ruling(TAM, source="scryfall")
    wire = [
        baseline[0],
        dict(reversed(baseline[0].items())),  # different raw order, same canonical fields
        *baseline[1:],
        baseline[-1],  # outside-scope repeats still count among the wire rows
        baseline[0],
        same_card_publisher_date_distinct_comment,
        same_card_date_comment_distinct_publisher,
    ]
    payload = _gzip(wire)
    _set_rulings_wire(scenario, payload)
    result = scenario["run"]()
    source = result["rulings_snapshot"]
    assert source["rows"] == len(wire)
    assert source["unique_rows"] == len(baseline) + 2
    assert source["exact_repeated_rows"] == 3
    assert source["rows"] == source["unique_rows"] + source["exact_repeated_rows"]
    assert source["bytes"] == len(payload)
    assert source["sha256"] == hashlib.sha256(payload).hexdigest()
    assert result["ruling_counts_by_oracle_id_and_publisher"] == {
        TAM: {"wotc": 2, "scryfall": 2},
        PLAIN: {"wotc": 0, "scryfall": 1},
        EMPTY: {"wotc": 0, "scryfall": 0},
        BACK: {"wotc": 1, "scryfall": 0},
    }
    assert result["in_scope_ruling_counts_by_publisher"] == {"wotc": 3, "scryfall": 3}
    assert result["outside_scope"] == "UNKNOWN"
    assert NOTE not in json.dumps(result)


def test_malformed_row_after_exact_ruling_repeat_still_aborts(scenario):
    baseline = _ruling_rows()
    payload = _gzip([*baseline, baseline[0], _ruling(OUT, source="unknown-publisher")])
    _set_rulings_wire(scenario, payload)
    with pytest.raises(audit.SourceNotVerified, match="unsupported ruling publisher"):
        scenario["run"]()
    assert scenario["requests"] == [audit.INDEX, ORACLE_URL, RULINGS_URL]


def test_truncated_ruling_gzip_after_exact_repeat_still_aborts(scenario):
    baseline = _ruling_rows()
    payload = _gzip([*baseline, baseline[0]])[:-4]  # remove the gzip trailer, not an earlier row
    _set_rulings_wire(scenario, payload)
    with pytest.raises(EOFError):
        scenario["run"]()
    assert scenario["requests"] == [audit.INDEX, ORACLE_URL, RULINGS_URL]


@pytest.mark.parametrize(
    "action",
    [
        "duplicate-kind",
        "duplicate-id",
        "missing",
        "wrong-origin",
        "wrong-timestamp",
        "wrong-size",
        "pagination",
        "old-download-field",
        "wrong-object",
    ],
)
def test_source_manifest_drift_is_refused_before_any_bulk_request(scenario, action):
    root = scenario["manifest"]
    first = root["data"][0]
    if action == "duplicate-kind":
        root["data"].append({**first, "id": OUT})
    elif action == "duplicate-id":
        root["data"].append({**first, "type": "some_other_bulk"})
    elif action == "missing":
        root["data"].pop()
    elif action == "wrong-origin":
        first["jsonl_download_uri"] = ORACLE_URL.replace(
            "data.scryfall.io", "data.scryfall.io.invalid"
        )
    elif action == "wrong-timestamp":
        first["updated_at"] = RULINGS_STAMP
    elif action == "wrong-size":
        first["compressed_size"] = True
    elif action == "pagination":
        root["has_more"] = True
    elif action == "old-download-field":
        first["download_uri"] = first.pop("jsonl_download_uri")
    elif action == "wrong-object":
        first["object"] = "ruling"
    with pytest.raises(audit.SourceNotVerified):
        scenario["run"]()
    assert scenario["requests"] == [audit.INDEX]


@pytest.mark.parametrize("url", [ORACLE_URL, RULINGS_URL])
@pytest.mark.parametrize(
    "mode", ["truncated-wire", "truncated-gzip", "oversized-wire", "wrong-source"]
)
def test_partial_or_wrong_wire_bytes_never_yield_a_receipt(scenario, url, mode):
    files = scenario["wire"]
    target = files[url]
    position = (ORACLE_URL, RULINGS_URL).index(url)
    row = scenario["manifest"]["data"][position]
    if mode == "truncated-wire":
        files[url] = target[:-4]
        scenario["responses"][url] = {"declared": "missing"}
    elif mode == "truncated-gzip":
        files[url] = target[:-4]
        row["compressed_size"] = len(files[url])
    elif mode == "oversized-wire":
        files[url] = target + b"extra"
        scenario["responses"][url] = {"declared": "missing"}
    elif mode == "wrong-source":
        scenario["responses"][url] = {"url": url + "?not-the-selected-request"}
    with pytest.raises((audit.SourceNotVerified, EOFError)):
        scenario["run"]()
    assert scenario["requests"][-1] == url
    assert scenario["requests"].count(url) == 1
    assert len(scenario["requests"]) == position + 2


@pytest.mark.parametrize(
    ("position", "mutant", "error"),
    [
        (0, lambda rows: [*rows, rows[1]], "duplicate canonical Oracle ID"),
        (0, lambda rows: rows[1:], "exact Tam"),
        (0, lambda rows: [*rows, _card(OUT, name=audit.TAM)], "ambiguous"),
        (0, lambda rows: [*rows, _card(OUT, WALKER, games="paper")], "valid games"),
        (0, lambda rows: [*rows, _card(OUT, WALKER, legalities={})], "legality"),
        (
            0,
            lambda rows: [*rows, _card(OUT, WALKER, card_faces=[None, _face(WALKER)])],
            "invalid Oracle card faces",
        ),
        (
            0,
            lambda rows: [*rows, _card(OUT, WALKER, layout="transform")],
            "omitted faces",
        ),
        (
            0,
            lambda rows: (
                [*rows, _card(OUT, WALKER, layout="transform", card_faces=[_face(CREATURE)])]
            ),
            "invalid Oracle card faces",
        ),
        (
            0,
            lambda rows: ([*rows, _card(OUT, WALKER, card_faces=[_face(None), _face(WALKER)])]),
            "source string",
        ),
        (0, lambda rows: [*rows, _card("unknown", WALKER)], "Oracle ID"),
        (
            0,
            lambda rows: (
                [
                    *rows[:-1],
                    {
                        **rows[-1],
                        "card_faces": [
                            _face(WALKER, oracle_id=MISSING),
                            _face(CREATURE, oracle_id=REV),
                        ],
                    },
                ]
            ),
            "reversible-face",
        ),
        (1, lambda rows: [*rows, _ruling(OUT, source="fixture")], "publisher"),
        (1, lambda rows: [*rows, _ruling(OUT, comment=123)], "source string"),
        (1, lambda rows: [*rows, _ruling(OUT, published_at="2026-45-49")], "month"),
        (1, lambda rows: [*rows, _ruling(OUT, object="card")], "not a ruling"),
    ],
)
def test_invalid_rows_even_outside_membership_are_not_silently_discarded(
    scenario, position, mutant, error
):
    url, source_rows = ((ORACLE_URL, _oracle_rows), (RULINGS_URL, _ruling_rows))[position]
    bad = _gzip(mutant(source_rows()))
    scenario["wire"][url] = bad
    scenario["manifest"]["data"][position]["compressed_size"] = len(bad)
    with pytest.raises(ValueError, match=error):
        scenario["run"]()
    assert scenario["requests"][-1] == url


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"not json\n",
        b'{"object":"ruling","object":"ruling"}\n',
        b'{"k":NaN}\n',
        b"[1]\n",
        b'"\xff"\n',
    ],
)
def test_empty_malformed_ambiguous_or_non_jsonl_gzip_is_rejected(scenario, payload):
    broken = gzip.compress(payload, mtime=0)
    scenario["wire"][RULINGS_URL] = broken
    scenario["manifest"]["data"][1]["compressed_size"] = len(broken)
    with pytest.raises(audit.SourceNotVerified, match=r"empty bulk source|invalid JSONL record"):
        scenario["run"]()
    assert scenario["requests"][-1] == RULINGS_URL


def test_cli_requires_explicit_opt_in_and_verified_timestamps_and_never_retries_refusal(
    monkeypatch, capsys
):
    requests = []

    def refused(request, *, timeout):
        requests.append(request.full_url)
        raise urllib.error.HTTPError(request.full_url, 429, "fixture", Message(), None)

    monkeypatch.setattr(audit.common, "_default_opener", refused)
    assert audit.main([]) == 0
    assert "NOT_RUN" in capsys.readouterr().out
    assert audit.main(["--allow-network", "--oracle-updated-at", ORACLE_STAMP]) == 2
    assert "UNKNOWN" in capsys.readouterr().err
    assert requests == []
    assert (
        audit.main(
            [
                "--allow-network",
                "--oracle-updated-at",
                ORACLE_STAMP,
                "--rulings-updated-at",
                RULINGS_STAMP,
            ]
        )
        == 2
    )
    captured = capsys.readouterr()
    assert not captured.out and "HTTP 429; no retry" in captured.err
    assert requests == [audit.INDEX]


@pytest.mark.parametrize("mode", ["missing", "blank", "wrong-type"])
@pytest.mark.parametrize(
    ("position", "row_index", "face_index", "field", "label"),
    [
        (0, 0, None, "name", "oracle_cards: name"),
        (0, 0, None, "layout", "oracle_cards: layout"),
        (0, 1, None, "type_line", "oracle_cards: type_line"),
        (0, 3, 1, "type_line", "oracle_cards: card_faces.type_line"),
        (0, 8, 0, "type_line", "oracle_cards (reversible_card): card_faces.type_line"),
        (1, 5, None, "source", "rulings: source"),
        (1, 5, None, "published_at", "rulings: published_at"),
        (1, 5, None, "comment", "rulings: comment"),
    ],
)
def test_required_source_string_diagnostic_is_field_only(
    scenario, monkeypatch, capsys, mode, position, row_index, face_index, field, label
):
    url, source_rows = ((ORACLE_URL, _oracle_rows), (RULINGS_URL, _ruling_rows))[position]
    rows = source_rows()
    record = rows[row_index]
    target = record if face_index is None else record["card_faces"][face_index]
    if mode == "missing":
        del target[field]
    else:
        target[field] = " \t\n" if mode == "blank" else {"synthetic": [NOTE, OUT, url]}
    bad = _gzip(rows)
    scenario["wire"][url] = bad
    scenario["manifest"]["data"][position]["compressed_size"] = len(bad)
    monkeypatch.setattr(audit.common, "_default_opener", scenario["opener"])
    monkeypatch.setattr(audit.time, "sleep", scenario["pauses"].append)

    result = audit.main(
        [
            "--allow-network",
            "--oracle-updated-at",
            ORACLE_STAMP,
            "--rulings-updated-at",
            RULINGS_STAMP,
        ]
    )

    captured = capsys.readouterr()
    assert result == 2
    assert captured.out == ""
    assert captured.err == f"UNKNOWN: required source string missing or invalid ({label})\n"
    assert scenario["requests"] == [audit.INDEX, ORACLE_URL, RULINGS_URL][: position + 2]
    assert scenario["pauses"] == [2] * (position + 1)


def test_a_valid_official_manifest_for_a_different_expected_snapshot_stops_before_download(
    scenario, monkeypatch, capsys
):
    monkeypatch.setattr(audit.common, "_default_opener", scenario["opener"])
    code = audit.main(
        [
            "--allow-network",
            "--oracle-updated-at",
            ORACLE_STAMP,
            "--rulings-updated-at",
            "2026-12-10T12:00:49.063+00:00",
        ]
    )
    result = capsys.readouterr()
    assert code == 2 and not result.out and "expected snapshot differs" in result.err
    assert scenario["requests"] == [audit.INDEX]


def test_a_complete_but_differently_sized_http_body_cannot_be_a_verified_source(
    scenario,
):
    scenario["responses"][ORACLE_URL] = {"declared": len(scenario["wire"][ORACLE_URL]) + 1}
    with pytest.raises(audit.SourceNotVerified, match="Content-Length differs"):
        scenario["run"]()
    assert scenario["requests"] == [audit.INDEX, ORACLE_URL]


def test_ambiguously_declared_manifest_bytes_are_refused_before_bulk_request(scenario):
    def opener(request, *, timeout):
        response = scenario["opener"](request, timeout=timeout)
        response.headers["Content-Length"] = response.headers["Content-Length"]
        return response

    with pytest.raises(audit.SourceNotVerified, match="invalid response Content-Length"):
        audit._verify(
            {
                "oracle_cards": audit._timestamp(ORACLE_STAMP),
                "rulings": audit._timestamp(RULINGS_STAMP),
            },
            opener=opener,
            sleep=lambda _delay: None,
        )
    assert scenario["requests"] == [audit.INDEX]


@pytest.mark.parametrize("limit", ["LINE_LIMIT", "UNPACKED_LIMIT"])
def test_decompressed_source_limits_stop_cleanly_even_when_wire_bytes_match(
    scenario, monkeypatch, limit
):
    monkeypatch.setattr(audit, limit, 32)
    with pytest.raises(audit.SourceNotVerified, match="decompressed bounds"):
        scenario["run"]()
    assert scenario["requests"] == [audit.INDEX, ORACLE_URL]


def test_membership_and_tally_are_order_independent_but_receipts_bind_wire_bytes(
    scenario,
):
    first = scenario["run"]()
    assert scenario["run"]() == first
    for i, url, rows in [
        (0, ORACLE_URL, _oracle_rows()),
        (1, RULINGS_URL, _ruling_rows()),
    ]:
        scenario["wire"][url] = _gzip(list(reversed(rows)))
        scenario["manifest"]["data"][i]["compressed_size"] = len(scenario["wire"][url])
    reordered = scenario["run"]()
    assert (
        reordered["ruling_counts_by_oracle_id_and_publisher"]
        == first["ruling_counts_by_oracle_id_and_publisher"]
    )
    assert (
        reordered["in_scope_ruling_counts_by_publisher"]
        == first["in_scope_ruling_counts_by_publisher"]
    )
    for key in ("oracle_snapshot", "rulings_snapshot"):
        assert reordered[key]["sha256"] != first[key]["sha256"]

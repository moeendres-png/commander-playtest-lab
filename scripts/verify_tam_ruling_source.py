"""Audit TAM ruling coverage against two exact, directly retrieved Scryfall bulk snapshots.

This is source evidence only, not a Studio import or an offline proof. The tool takes no
local manifests, claims, or artifact files. It writes no raw data, prices, or ruling text;
its JSON summary cannot confer verified coverage on a later import. System-trusted HTTPS is
this run's authority: byte counts and hashes record what was checked, not a publisher signature.
See Scryfall's Bulk Data API and Card object contracts: https://scryfall.com/docs/api/bulk-data and
https://github.com/scryfall/api-types. Pass --allow-network explicitly to retrieve anything.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.request
import zlib
from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Any, BinaryIO

from data_wave1 import _common as common

INDEX = "https://api.scryfall.com/bulk-data"
CDN = "https://data.scryfall.io"
BULK_IDS = {
    "oracle_cards": "27bf3214-1271-490b-bdfe-c0be6c23d02e",
    "rulings": "06f54c0b-ab9c-452d-b35a-8297db5eb940",
}
TAM = "Tam, the Possibility"
PUBLISHERS = ("scryfall", "wotc")
LEGALITIES = frozenset({"legal", "not_legal", "banned", "restricted"})
MULTIFACE = frozenset({"adventure", "flip", "modal_dfc", "split", "transform"})
MANIFEST_LIMIT = 1 << 20
COMPRESSED_LIMIT = 128 << 20
UNPACKED_LIMIT = 512 << 20
LINE_LIMIT = 2 << 20
PAUSE_SECONDS = 2
STAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)"
)
ORACLE_ID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")


class SourceNotVerified(ValueError):
    """The output must remain unknown; do not emit a partial receipt."""


@dataclass(frozen=True)
class Snapshot:
    id: str
    updated_at: str
    url: str
    compressed_bytes: int


@dataclass(frozen=True)
class RulingRows:
    rows: int  # All wire records, including exact repeats.
    unique_rows: int
    exact_repeated_rows: int


def _timestamp(value: object) -> datetime:
    if not isinstance(value, str) or not STAMP.fullmatch(value):
        raise SourceNotVerified("snapshot timestamp is not an exact UTC date-time")
    return datetime.fromisoformat(value)


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise SourceNotVerified("duplicate JSON object key")
    return result


def _nonfinite(_value: str) -> None:
    raise SourceNotVerified("non-finite JSON number")


def _json_object(raw: bytes) -> dict[str, Any]:
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_nonfinite)
    if not isinstance(value, dict):
        raise SourceNotVerified("JSON object required")
    return value


def _snapshots(index: dict[str, Any], expected: dict[str, datetime]) -> dict[str, Snapshot]:
    entries = index.get("data")
    if (
        index.get("object") != "list"
        or index.get("has_more") is not False
        or not isinstance(entries, list)
    ):
        raise SourceNotVerified("bulk manifest must be one complete list")
    if any(not isinstance(item, dict) for item in entries):
        raise SourceNotVerified("invalid bulk manifest row")
    result = {}
    for kind, bulk_id in BULK_IDS.items():
        matching = [
            item for item in entries if item.get("type") == kind or item.get("id") == bulk_id
        ]
        if len(matching) != 1:
            raise SourceNotVerified(f"{kind}: missing or duplicate bulk metadata")
        row = matching[0]
        stamp = _timestamp(row.get("updated_at"))
        slug = kind.replace("_", "-")
        uri = f"{CDN}/{slug}/{slug}-{stamp:%Y%m%d%H%M%S}.jsonl.gz"
        size = row.get("compressed_size")
        if (
            row.get("object") != "bulk_data"
            or row.get("id") != bulk_id
            or row.get("type") != kind
            or row.get("jsonl_download_uri") != uri
            or type(size) is not int
            or not 1 <= size <= COMPRESSED_LIMIT
            or stamp != expected[kind]
        ):
            raise SourceNotVerified(
                f"{kind}: official manifest metadata or expected snapshot differs"
            )
        result[kind] = Snapshot(bulk_id, row["updated_at"], uri, size)
    return result


class _Body:
    """Hash exact wire bytes and meter reads; gzip never writes compressed data to disk."""

    def __init__(self, stream: BinaryIO, limit: int, expected: int | None) -> None:
        self.stream = stream
        self.limit = limit
        self.expected = expected
        self.size = 0
        self.digest = hashlib.sha256()
        self.eof = False

    def read(self, size: int) -> bytes:
        if size == 0:
            return b""
        if size < 0:
            raise SourceNotVerified("unbounded response read refused")
        chunk = self.stream.read(min(size, self.limit + 1 - self.size))
        self.eof = not chunk
        self.size += len(chunk)
        if self.size > self.limit:
            raise SourceNotVerified("response exceeds declared or maximum byte count")
        self.digest.update(chunk)
        return chunk

    def verified(self) -> dict[str, int | str]:
        if not self.eof or (self.expected is not None and self.size != self.expected):
            raise SourceNotVerified("incomplete response bytes")
        return {"bytes": self.size, "sha256": self.digest.hexdigest()}


@contextmanager
def _get(opener: common.Opener, url: str, *, expected: int | None = None) -> Iterator[_Body]:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": common.USER_AGENT,
            "Accept": "application/json, application/gzip",
        },
        method="GET",
    )
    with closing(opener(request, timeout=common.REQUEST_TIMEOUT_SECONDS)) as response:
        if response.status != 200 or response.geturl() != url:
            raise SourceNotVerified("official HTTP 200 without redirects required")
        lengths = response.headers.get_all("Content-Length", [])
        limit = expected if expected is not None else MANIFEST_LIMIT
        if lengths:
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0]):
                raise SourceNotVerified("invalid response Content-Length")
            declared = int(lengths[0])
            if not 1 <= declared <= limit or (expected is not None and declared != expected):
                raise SourceNotVerified("Content-Length differs from official metadata or limit")
            expected = limit = declared
        yield _Body(response, limit, expected)


def _rows(body: _Body) -> Iterator[dict[str, Any]]:
    size = 0
    rows = 0
    with gzip.GzipFile(filename="", fileobj=body, mode="rb") as decoded:
        while line := decoded.readline(LINE_LIMIT + 1):
            rows += 1
            size += len(line)
            if len(line) > LINE_LIMIT or size > UNPACKED_LIMIT:
                raise SourceNotVerified("bulk source exceeds decompressed bounds")
            try:
                yield _json_object(line)
            except (UnicodeError, ValueError, RecursionError) as error:
                raise SourceNotVerified(f"invalid JSONL record {rows}") from error
    if not rows:
        raise SourceNotVerified("empty bulk source")


def _nonempty(value: object, *, field_label: str) -> str:
    # Callers supply a fixed schema label, never a value or key from the wire.
    if not isinstance(value, str) or not value.strip():
        raise SourceNotVerified(f"required source string missing or invalid ({field_label})")
    return value


def _oracle_id(value: object) -> str:
    if not isinstance(value, str) or not ORACLE_ID.fullmatch(value):
        raise SourceNotVerified("invalid canonical Oracle ID")
    return value


def _planeswalker(type_line: str) -> bool:
    # Match a type before the subtype separator; e.g. Emblem — Planeswalker is not a match.
    return "Planeswalker" in type_line.partition("—")[0].split()


def _faces(row: dict[str, Any]) -> list[dict[str, Any]]:
    faces = row.get("card_faces", [])
    if (
        not isinstance(faces, list)
        or ("card_faces" in row and len(faces) < 2)
        or any(not isinstance(face, dict) or face.get("object") != "card_face" for face in faces)
    ):
        raise SourceNotVerified("invalid Oracle card faces")
    return faces


def _membership(rows: Iterator[dict[str, Any]]) -> tuple[set[str], str, int]:
    seen: set[str] = set()
    covered: set[str] = set()
    reversible_only: set[str] = set()
    tam = None
    count = 0
    for row in rows:
        count += 1
        if row.get("object") != "card":
            raise SourceNotVerified("Oracle snapshot record is not a card")
        name = _nonempty(row.get("name"), field_label="oracle_cards: name")
        layout = _nonempty(row.get("layout"), field_label="oracle_cards: layout")
        games = row.get("games")
        if (
            not isinstance(games, list)
            or not games
            or any(not isinstance(game, str) or not game for game in games)
        ):
            raise SourceNotVerified("Oracle card has no valid games list")
        faces = _faces(row)
        if layout == "reversible_card":
            # This print has separate face identities and no canonical parent Oracle ID. Audit
            # any paper Planeswalker face against its own canonical row, not this print's legality.
            if "oracle_id" in row or not faces:
                raise SourceNotVerified("invalid reversible Oracle card shape")
            for face in faces:
                face_id = _oracle_id(face.get("oracle_id"))
                face_type = _nonempty(
                    face.get("type_line"),
                    field_label="oracle_cards (reversible_card): card_faces.type_line",
                )
                if "paper" in games and _planeswalker(face_type):
                    reversible_only.add(face_id)
            continue
        oracle = _oracle_id(row.get("oracle_id"))
        if oracle in seen:
            raise SourceNotVerified("duplicate canonical Oracle ID")
        seen.add(oracle)
        legalities = row.get("legalities")
        commander = legalities.get("commander") if isinstance(legalities, dict) else None
        if not isinstance(commander, str) or commander not in LEGALITIES:
            raise SourceNotVerified("unknown Commander legality field")
        if name == TAM:
            if tam is not None:
                raise SourceNotVerified("Tam identity is ambiguous")
            tam = oracle
        if "paper" in games and commander == "legal":
            if faces:
                types = [
                    _nonempty(
                        face.get("type_line"), field_label="oracle_cards: card_faces.type_line"
                    )
                    for face in faces
                ]
            else:
                types = [_nonempty(row.get("type_line"), field_label="oracle_cards: type_line")]
                if layout in MULTIFACE or " // " in types[0]:
                    raise SourceNotVerified("multiface Oracle card omitted faces")
            if any(map(_planeswalker, types)):
                covered.add(oracle)
    if tam is None or reversible_only - seen:
        raise SourceNotVerified("exact Tam or relevant reversible-face canonical identity missing")
    covered.add(tam)
    return covered, tam, count


def _tally(
    rows: Iterator[dict[str, Any]], scope: set[str]
) -> tuple[Counter[tuple[str, str]], Counter[str], RulingRows]:
    seen: set[bytes] = set()
    count: Counter[tuple[str, str]] = Counter()
    publishers: Counter[str] = Counter()
    wire_rows = repeated_rows = 0
    for row in rows:
        wire_rows += 1
        if row.get("object") != "ruling":
            raise SourceNotVerified("Rulings snapshot record is not a ruling")
        oracle = _oracle_id(row.get("oracle_id"))
        source = _nonempty(row.get("source"), field_label="rulings: source")
        published = _nonempty(row.get("published_at"), field_label="rulings: published_at")
        comment = _nonempty(row.get("comment"), field_label="rulings: comment")
        if source not in PUBLISHERS or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", published):
            raise SourceNotVerified("unsupported ruling publisher or invalid publication date")
        date.fromisoformat(published)
        # Exact canonical equality (not a digest-only match). Keys stay in memory only;
        # every repeat was validated above and the stream must still reach a verified end.
        key = json.dumps(
            [oracle, source, published, comment], ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        if key in seen:
            repeated_rows += 1
            continue
        seen.add(key)
        if oracle in scope:
            count[oracle, source] += 1
            publishers[source] += 1
    unique_rows = len(seen)
    if wire_rows != unique_rows + repeated_rows:
        raise SourceNotVerified("Rulings source row counts do not reconcile")
    return count, publishers, RulingRows(wire_rows, unique_rows, repeated_rows)


def _verify(
    expected: dict[str, datetime], *, opener: common.Opener, sleep: common.Sleeper
) -> dict[str, Any]:
    with _get(opener, INDEX) as body:
        data = b"".join(iter(lambda: body.read(64 << 10), b""))
        receipt = body.verified()
        snapshots = _snapshots(_json_object(data), expected)
    oracle = snapshots["oracle_cards"]
    sleep(PAUSE_SECONDS)
    with _get(opener, oracle.url, expected=oracle.compressed_bytes) as body:
        scope, tam, oracle_rows = _membership(_rows(body))
        oracle_receipt = {**asdict(oracle), **body.verified(), "rows": oracle_rows}
    rulings = snapshots["rulings"]
    sleep(PAUSE_SECONDS)
    with _get(opener, rulings.url, expected=rulings.compressed_bytes) as body:
        positive, publishers, ruling_rows = _tally(_rows(body), scope)
        ruling_receipt = {**asdict(rulings), **body.verified(), **asdict(ruling_rows)}
    return {
        "format": "tam-ruling-source-audit-v1",
        "purpose": "source audit only, not an import or offline proof of coverage",
        "source": "Scryfall bulk data",
        "scope_rule": (
            "Planeswalker faces whose Oracle representative lists paper and legal Commander, "
            "plus the exact Tam identity"
        ),
        "ruling_bound": "publisher-specific records in this dated Scryfall Rulings snapshot only",
        "outside_scope": "UNKNOWN",
        "manifest": {"url": INDEX, **receipt},
        "oracle_snapshot": oracle_receipt,
        "rulings_snapshot": ruling_receipt,
        "tam_oracle_id": tam,
        "ruling_counts_by_oracle_id_and_publisher": {
            oracle_id: {source: positive[oracle_id, source] for source in PUBLISHERS}
            for oracle_id in sorted(scope)
        },
        "in_scope_ruling_counts_by_publisher": {
            source: publishers[source] for source in PUBLISHERS
        },
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--allow-network", action="store_true", help="make the three named HTTPS GETs"
    )
    parser.add_argument(
        "--oracle-updated-at", help="exact UTC updated_at from the official manifest"
    )
    parser.add_argument(
        "--rulings-updated-at", help="exact UTC updated_at from the official manifest"
    )
    args = parser.parse_args(argv)
    if not args.allow_network:
        print("NOT_RUN: use --allow-network with both exact snapshot timestamps")
        return 0
    try:
        expected = {
            "oracle_cards": _timestamp(args.oracle_updated_at),
            "rulings": _timestamp(args.rulings_updated_at),
        }
        audit = _verify(expected, opener=common._default_opener, sleep=time.sleep)
    except urllib.error.HTTPError as error:
        error.close()
        print(
            f"UNKNOWN: official source replied HTTP {error.code}; no retry",
            file=sys.stderr,
        )
        return 2
    except SourceNotVerified as error:
        print(f"UNKNOWN: {error}", file=sys.stderr)
        return 2
    except (
        ValueError,
        OSError,
        EOFError,
        http.client.HTTPException,
        RecursionError,
        zlib.error,
    ):
        # Do not echo arbitrary response content, URL, or transport exceptions.
        print(
            "UNKNOWN: malformed, incomplete or inaccessible official source",
            file=sys.stderr,
        )
        return 2
    print(json.dumps({"status": "DIRECTLY_VERIFIED_SOURCE_READ", **audit}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Read-only, saved-variant-scoped evidence for one exact TAM Finder Oracle ID."""

from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal, NotRequired, TypedDict
from urllib.parse import urlsplit

from . import tam_abilities, tam_evidence_order
from .store import DATABASE_NAME, studio_data_dir
from .tam_import import OBSERVED_THEME_DATA_CLASS, TAM_COMMANDER_NAME
from .tam_shortlist import ShortlistRefused

_MAX_DECKS = 2048
_MAX_EVIDENCE_ROWS = 96
_CHUNK = 400
_COHORT = re.compile(r"(?:tam:[a-zA-Z0-9_:.-]{1,78}|bracket:[45])")
_ORACLE_ID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
_SOURCE_DIGEST = re.compile(r"[0-9a-f]{64}")


class ScopeError(LookupError):
    """No authoritative current saved TAM branch/draft pair authorizes this read."""


class Inclusion(TypedDict):
    cohort: str
    source: Literal["local_tam_decklists", "imported_edhrec_view", "imported_tam_evidence"]
    snapshot_date: str | None
    snapshot_ref: str | None
    status: Literal["recorded", "lower_bound", "unknown"]
    n: int | None
    total: int | None
    covered_decks: int | None
    classification: str


class Evidence(TypedDict):
    oracle_id: str
    ownership: Literal["owned", "not_owned", "unknown"]
    inclusion: list[Inclusion]
    limited: bool
    evidence: NotRequired[object]


def _unique_canonical(db: sqlite3.Connection, name: str) -> str | None:
    rows = db.execute(
        "SELECT oracle_id FROM scryfall_card WHERE name = ? LIMIT 2", (name,)
    ).fetchall()
    if len(rows) != 1:
        return None
    value = rows[0][0]
    return value if isinstance(value, str) and _ORACLE_ID.fullmatch(value) else None


def _is_tam(db: sqlite3.Connection, rows: list[tuple[object, object]], tam_id: str) -> bool:
    if len(rows) != 1:
        return False
    card_id, quantity = rows[0]
    if not isinstance(card_id, str) or type(quantity) is not int or quantity != 1:
        return False
    stored = db.execute("SELECT oracle_id FROM card WHERE card_id = ?", (card_id,)).fetchone()
    return stored[0] == tam_id if stored is not None else card_id == f"scryfall:{tam_id}"


def _authorize(
    db: sqlite3.Connection, deck_id: str, branch: str, revision_id: str, draft_stamp: str
) -> str:
    tam_id = _unique_canonical(db, TAM_COMMANDER_NAME)
    if tam_id is None:
        raise ScopeError
    # The branch's two foreign keys do not require its revision to belong to the same deck.
    head = db.execute(
        "SELECT b.revision_id FROM deck_branch b JOIN deck_revision r "
        "ON r.revision_id = b.revision_id AND r.deck_id = b.deck_id "
        "WHERE b.deck_id = ? AND b.branch = ?",
        (deck_id, branch),
    ).fetchone()
    if (
        head is None
        or head[0] != revision_id
        or not _is_tam(
            db,
            db.execute(
                "SELECT card_id, quantity FROM deck_revision_card WHERE revision_id = ? "
                "AND zone = 'commander' LIMIT 2",
                (revision_id,),
            ).fetchall(),
            tam_id,
        )
    ):
        raise ScopeError
    draft = db.execute(
        "SELECT CASE WHEN length(cards) <= 200000 THEN cards END, base_revision_id, updated_at "
        "FROM deck_draft WHERE deck_id = ? AND branch = ?",
        (deck_id, branch),
    ).fetchone()
    if draft is None:
        if draft_stamp:
            raise ScopeError
        return tam_id
    cards, base, current_stamp = draft
    if base != revision_id or not draft_stamp or current_stamp != draft_stamp:
        raise ScopeError
    try:
        raw = json.loads(cards)
    except (ValueError, TypeError, RecursionError):
        raise ScopeError from None
    if (
        not isinstance(raw, list)
        or len(raw) > 512
        or any(not isinstance(item, dict) for item in raw)
        or not _is_tam(
            db,
            [
                (item.get("card_id"), item.get("quantity"))
                for item in raw
                if item.get("zone") == "commander"
            ],
            tam_id,
        )
    ):
        raise ScopeError
    return tam_id


def _finder_card(db: sqlite3.Connection, oracle_id: str) -> bool:
    raw = db.execute(
        "SELECT name, type_line, layout, oracle_text, mana_cost FROM scryfall_card "
        "WHERE oracle_id = ? AND commander_legality = 'legal' "
        "AND length(name) <= 256 AND length(oracle_text) <= ?",
        (oracle_id, tam_abilities._TEXT_LIMIT),
    ).fetchone()
    if (
        raw is None
        or not isinstance(raw[1], str)
        or tam_abilities._known_walker_meld_result(oracle_id, raw[2], raw[4])
    ):
        return False
    faces = tam_abilities._face_texts(raw[0], raw[1].split(" // "), raw[3], raw[2]) or []
    return any(
        match is not None and line[match.end() :].strip()
        for _, text in faces
        for line in text.split("\n")
        if (match := tam_abilities._LOYALTY.match(line)) is not None
    )


def _ownership(db: sqlite3.Connection, oracle_id: str) -> Literal["owned", "not_owned", "unknown"]:
    # Inventory rows count the normalized card across its lots, not its free copies.
    # Require explicit all-lot exact zeros for every local card row with this identity.
    total, any_owned, exact_zeros = db.execute(
        "SELECT COUNT(*), SUM(CASE WHEN typeof(i.owned_lower_bound) = 'integer' "
        "AND i.owned_lower_bound > 0 THEN 1 ELSE 0 END), "
        "SUM(CASE WHEN typeof(i.owned_lower_bound) = 'integer' AND i.owned_lower_bound = 0 "
        "AND typeof(i.quantity_exact) = 'integer' AND i.quantity_exact = 1 THEN 1 ELSE 0 END) "
        "FROM card c LEFT JOIN inventory i USING (card_id) WHERE c.oracle_id = ?",
        (oracle_id,),
    ).fetchone()
    if any_owned:
        return "owned"
    return "not_owned" if total and exact_zeros == total else "unknown"


def _date(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value).date().isoformat()
    except ValueError:
        return None


def _https(url: str) -> bool:
    if any(ord(char) < 33 or ord(char) == 127 for char in url):
        return False
    try:
        parsed = urlsplit(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname is not None
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
        )
    except ValueError:
        return False


def _citation_identity(url: str) -> str | None:
    """Canonical HTTPS authority only; retain the exact rest of the citation."""
    if not _https(url):
        return None
    parsed = urlsplit(url)
    hostname, authority = parsed.hostname, parsed.netloc
    if not hostname or "\\" in authority:
        return None
    if authority.startswith("["):
        bracketed_host, separator, port = authority.partition("]")
        raw_host, host = bracketed_host + separator, f"[{hostname}]"
    else:
        raw_host, separator, raw_port = authority.partition(":")
        host, port = hostname, separator + raw_port
    if raw_host.lower() != host.lower() or (
        port not in ("", ":") and (not port.startswith(":") or parsed.port != 443)
    ):
        return None
    _scheme, separator, after_scheme = url.partition("://")
    if not separator or not after_scheme.startswith(authority):
        return None
    # urlunsplit would also drop empty query/fragment delimiters. Preserve
    # every byte past the original authority, even an empty '?' or '#'.
    return f"https://{host}{after_scheme[len(authority) :]}"


def _snapshot_ref(source_id: object, digest: object) -> str | None:
    # Standard source IDs carry a prefix of a potentially private file digest.
    # Only show a domain-separated opaque reference, never IDs, titles, URLs or the digest itself.
    if (
        not isinstance(digest, str)
        or not _SOURCE_DIGEST.fullmatch(digest)
        or source_id != f"src:{digest[:16]}"
    ):
        return None
    return sha256(b"commander-studio/tam-finder-snapshot/v1:" + bytes.fromhex(digest)).hexdigest()[
        :16
    ]


def _decklists(db: sqlite3.Connection, oracle_id: str, tam_id: str) -> tuple[list[Inclusion], bool]:
    decks = db.execute(
        "SELECT d.deck_id, d.cohort, d.source_id, s.snapshot_date, s.sha256, "
        "NOT EXISTS (SELECT 1 FROM commander_binding other WHERE other.kind = b.kind "
        "AND other.key = b.key AND other.commander_name != b.commander_name) "
        "FROM commander_binding b JOIN corpus_deck d ON d.deck_id = b.key "
        "JOIN source s USING (source_id) "
        "WHERE b.kind = 'corpus_deck' AND b.commander_name = ? AND d.duplicate_of IS NULL "
        "ORDER BY d.deck_id LIMIT ?",
        (TAM_COMMANDER_NAME, _MAX_DECKS + 1),
    ).fetchall()
    if len(decks) > _MAX_DECKS:
        return [], True  # A truncated sample cannot supply a denominator.
    groups: dict[tuple[str, str, str | None], set[str]] = defaultdict(set)
    ids: dict[str, tuple[str, str | None]] = {}
    refs: dict[str, str | None] = {}
    unambiguous: set[str] = set()
    covered: set[str] = set()
    hits: set[str] = set()
    for deck, cohort, source, snapshot, digest, one_binding in decks:
        if not isinstance(source, str):
            return [], True
        key = (source, _date(snapshot))
        ids[deck] = key
        refs[source] = _snapshot_ref(source, digest)
        if one_binding:
            unambiguous.add(deck)
        if isinstance(cohort, str) and _COHORT.fullmatch(cohort):
            groups[(cohort, *key)].add(deck)
    deck_ids = list(ids)
    for start in range(0, len(deck_ids), _CHUNK):
        batch = deck_ids[start : start + _CHUNK]
        marks = ",".join("?" for _ in batch)
        memberships = db.execute(
            f"SELECT cohort, deck_id FROM corpus_cohort WHERE deck_id IN ({marks}) "
            "AND (cohort GLOB 'tam:*' OR cohort IN ('bracket:4', 'bracket:5')) LIMIT ?",
            (*batch, _MAX_DECKS * 8 + 1),
        ).fetchall()
        if len(memberships) > _MAX_DECKS * 8:
            return [], True
        for cohort, deck in memberships:
            if isinstance(cohort, str) and _COHORT.fullmatch(cohort):
                groups[(cohort, *ids[deck])].add(deck)
        # An import-declared binding supplies cohort membership, not proof of the commander
        # or a complete list. Count exactly one identified Commander plus 99 resolved main
        # copies. Malformed or extra commander rows invalidate the exact subject; no sideboard
        # or companion row can supply a hit or make up a missing mainboard entry.
        # A recorded Oracle ID is necessary, but an independently known full name
        # must not identify a different card. Unknown source aliases do not supply
        # identity and do not invalidate an otherwise established ID. Use that same
        # decision for commander verification, full coverage, and positive hits.
        for deck, cmd_rows, tam_rows, main_count, unresolved, hit in db.execute(
            "WITH scoped_cards AS ("
            "SELECT c.deck_id, c.section, c.card_name, c.oracle_id, c.quantity, "
            "CASE WHEN sc.oracle_id IS NOT NULL "
            "AND length(c.oracle_id) = 36 AND substr(c.oracle_id, 9, 1) = '-' "
            "AND substr(c.oracle_id, 14, 1) = '-' AND substr(c.oracle_id, 19, 1) = '-' "
            "AND substr(c.oracle_id, 24, 1) = '-' AND length(replace(c.oracle_id, '-', '')) = 32 "
            "AND replace(c.oracle_id, '-', '') NOT GLOB '*[^0-9a-f]*' "
            "AND typeof(c.quantity) = 'integer' AND c.quantity BETWEEN 1 AND 99 "
            "AND NOT EXISTS (SELECT 1 FROM scryfall_card named WHERE named.name = c.card_name "
            "AND named.oracle_id != c.oracle_id) THEN 1 ELSE 0 END AS identified "
            "FROM corpus_deck_card c LEFT JOIN scryfall_card sc ON sc.oracle_id = c.oracle_id "
            f"WHERE c.deck_id IN ({marks}) AND c.section IN ('main', 'mainboard', 'commander')) "
            "SELECT deck_id, SUM(section = 'commander'), "
            "SUM(CASE WHEN section = 'commander' AND identified AND card_name = ? "
            "AND oracle_id = ? AND quantity = 1 THEN 1 ELSE 0 END), "
            "SUM(CASE WHEN section != 'commander' AND identified THEN quantity ELSE 0 END), "
            "SUM(CASE WHEN section != 'commander' AND (NOT identified OR oracle_id = ?) "
            "THEN 1 ELSE 0 END), "
            "MAX(CASE WHEN section != 'commander' AND identified AND oracle_id = ? "
            "THEN 1 ELSE 0 END) FROM scoped_cards GROUP BY deck_id",
            (*batch, TAM_COMMANDER_NAME, tam_id, tam_id, oracle_id),
        ):
            if deck in unambiguous and cmd_rows == tam_rows == 1:
                if main_count == 99 and unresolved == 0:
                    covered.add(deck)
                if hit:
                    hits.add(deck)
    if len(groups) > _MAX_EVIDENCE_ROWS:
        return [], True
    result: list[Inclusion] = []
    for (cohort, source, snapshot), members in sorted(groups.items()):
        n, total, coverage = len(hits & members), len(members), len(covered & members)
        status: Literal["recorded", "lower_bound", "unknown"] = (
            "recorded" if coverage == total else "lower_bound" if n else "unknown"
        )
        result.append(
            {
                "cohort": cohort,
                "source": "local_tam_decklists",
                "snapshot_date": snapshot,
                "snapshot_ref": refs[source],
                "status": status,
                "n": n if status != "unknown" else None,
                "total": total,
                "covered_decks": coverage,
                "classification": "local captured decklists",
            }
        )
    return result, False


def _split_names(db: sqlite3.Connection) -> list[tuple[str, str]]:
    """Every multi-face name, padded for the face test below; one scan, read once per request."""
    return db.execute(
        "SELECT oracle_id, ' // ' || name || ' // ' FROM scryfall_card "
        "WHERE instr(name, ' // ') > 0"
    ).fetchall()


def _exact_observation_name(
    db: sqlite3.Connection, oracle_id: str, split_names: list[tuple[str, str]]
) -> str | None:
    found = db.execute(
        "SELECT name FROM scryfall_card WHERE oracle_id = ?", (oracle_id,)
    ).fetchone()
    if (
        not found
        or not isinstance(name := found[0], str)
        or _unique_canonical(db, name) != oracle_id
    ):
        return None
    # Full public Oracle names alone qualify. If that name can also denote another
    # Oracle card's face, or a local exact-name mapping conflicts, do not attribute a count.
    if (
        any(other != oracle_id and f" // {name} // " in faces for other, faces in split_names)
        or db.execute(
            "SELECT 1 FROM scryfall_card WHERE oracle_id != ? AND front_name = ? LIMIT 1",
            (oracle_id, name),
        ).fetchone()
        or db.execute(
            "SELECT 1 FROM card WHERE oracle_name = ? AND oracle_id IS NOT NULL "
            "AND oracle_id != ? LIMIT 1",
            (name, oracle_id),
        ).fetchone()
    ):
        return None
    return name


def _legacy_front_link(db: sqlite3.Connection, name: str) -> str | None:
    front, separator, _ = name.partition(" // ")
    if not separator:
        return None
    exact = db.execute("SELECT card_id FROM card WHERE oracle_name = ? LIMIT 2", (name,)).fetchall()
    if len(exact) == 1:
        return None
    candidates = db.execute(
        "SELECT card_id FROM card_fact WHERE engine_name = ? OR oracle_name = ? LIMIT 2",
        (front, front),
    ).fetchall()
    if len(candidates) != 1:
        return None
    ((card_id,),) = candidates
    return card_id if isinstance(card_id, str) else None


def _cohort_classification(cohort: str) -> str:
    """Source classification shown with every imported evidence row."""
    if cohort.startswith("tam:edhrec_bracket:"):
        thin = "; thin denominator" if cohort.endswith(":5") else ""
        return f"EDHREC bracket-variant classification, category-capped signals{thin}"
    if cohort == "tam:edhrec_overall":
        return "EDHREC overall signals, no bracket split"
    if cohort.startswith("tam:archidekt_bracket:"):
        return "author-declared bracket, captured sample (not owner-verified, name-based)"
    if cohort.startswith("tam:curated_bracket:"):
        return "curated reference lists, source-reported bracket (name-based)"
    if cohort == "tam:topdeck_tournament":
        return "tournament lists (data provided by TopDeck.gg), no bracket label (name-based)"
    return "imported evidence cohort"


def _observations(db: sqlite3.Connection, oracle_id: str) -> tuple[list[Inclusion], bool]:
    name = _exact_observation_name(db, oracle_id, _split_names(db))
    if name is None:
        return [], False
    guessed_link = _legacy_front_link(db, name)
    front = name.split(" // ")[0]
    # A stored row under the bare front-face name with no Oracle identity
    # may belong to this card or to another card sharing that face. When
    # the face is ambiguous the row must surface as unknown for this card,
    # never silently vanish and never count as recorded evidence.
    ambiguous_front = front != name and (
        db.execute(
            "SELECT 1 FROM scryfall_card WHERE oracle_id != ? AND "
            "(front_name = ? OR instr(' // ' || name || ' // ', ?) > 0) LIMIT 1",
            (oracle_id, front, f" // {front} // "),
        ).fetchone()
        is not None
    )
    managed = tam_evidence_order.ORDERED_COHORTS
    marks = ",".join("?" for _ in managed)
    rows = db.execute(
        "SELECT o.cohort, o.numerator, o.denominator, o.snapshot, s.snapshot_date, "
        "o.source_id, s.sha256, o.card_id, c.oracle_id, c.oracle_name, "
        "o.card_name, o.oracle_id "
        "FROM observation o LEFT JOIN card c USING (card_id) JOIN source s ON s.source_id = o.source_id "
        "JOIN commander_binding b ON b.kind = 'observation_cohort' AND b.key = o.cohort "
        "WHERE b.commander_name = ? AND o.metric = 'inclusion_pct' "
        "AND (o.oracle_id = ? OR (o.oracle_id IS NULL AND o.card_name IN (?, ?))) "
        "AND o.data_class = ? AND (o.cohort GLOB 'tam:edhrec_view:*' "
        "OR o.cohort GLOB 'tam:edhrec_bracket:*' OR o.cohort = 'tam:edhrec_overall' "
        "OR o.cohort GLOB 'tam:archidekt_bracket:*' "
        "OR o.cohort GLOB 'tam:curated_bracket:*' "
        "OR o.cohort = 'tam:topdeck_tournament') "
        f"AND o.cohort NOT IN ({marks}) "
        "AND NOT EXISTS (SELECT 1 FROM commander_binding other WHERE other.kind = b.kind "
        "AND other.key = b.key AND other.commander_name != b.commander_name) "
        "ORDER BY o.cohort, o.source_id, o.observation_id LIMIT ?",
        (
            TAM_COMMANDER_NAME,
            oracle_id,
            name,
            front,
            OBSERVED_THEME_DATA_CLASS,
            *managed,
            _MAX_EVIDENCE_ROWS + 1,
        ),
    ).fetchall()
    result: list[Inclusion] = []
    recorded_keys: set[tuple[str, object]] = set()
    result_keys: list[tuple[str, object, bool]] = []
    for row in rows[:_MAX_EVIDENCE_ROWS]:
        (
            cohort,
            n,
            total,
            snapshot,
            source_date,
            source,
            digest,
            link,
            linked_id,
            linked_name,
            row_name,
            row_oracle_id,
        ) = row
        if not isinstance(cohort, str) or not _COHORT.fullmatch(cohort):
            continue
        # The importer can write a NULL FK or the sole collection row whose front
        # matches a different full card. Attribute by the uniquely proven full source
        # name in those cases, but never use an unexplained contradictory FK.
        if (
            link is not None
            and linked_id != oracle_id
            and not (linked_id is None and linked_name == name)
            and link != guessed_link
        ):
            continue
        valid_total = type(total) is int and total > 0
        known = valid_total and type(n) is int and 0 <= n <= total
        # Bare ambiguous front-face row without identity: unknown, not a
        # recorded count for this card. A unique front face identifies
        # the card and stays recorded.
        ambiguous_row = (
            ambiguous_front and row_oracle_id is None and row_name == front and row_name != name
        )
        conflicting_name = row_oracle_id is not None and row_name != name
        attributable = known and not ambiguous_row and not conflicting_name
        if attributable:
            recorded_keys.add((cohort, source))
        result_keys.append((cohort, source, ambiguous_row))
        result.append(
            {
                "cohort": cohort,
                "source": (
                    "imported_edhrec_view"
                    if cohort.startswith("tam:edhrec_view:")
                    else "imported_tam_evidence"
                ),
                "snapshot_date": _date(snapshot) or _date(source_date),
                "snapshot_ref": _snapshot_ref(source, digest),
                "status": "recorded" if attributable else "unknown",
                "n": n if attributable else None,
                "total": total if valid_total and not conflicting_name else None,
                "covered_decks": total
                if attributable
                and not cohort.startswith("tam:edhrec_bracket:")
                and cohort != "tam:edhrec_overall"
                else None,
                "classification": _cohort_classification(cohort)
                + ("; ambiguous front-face name, identity unknown" if ambiguous_row else "")
                + ("; conflicting name and Oracle identity" if conflicting_name else ""),
            }
        )
    # An exact recorded row for the same cohort/source supersedes the
    # ambiguous front-face unknown, whichever order they were stored in.
    result = [
        row
        for row, (cohort, source, ambiguous_row) in zip(result, result_keys, strict=True)
        if not (ambiguous_row and (cohort, source) in recorded_keys)
    ]
    return result, len(rows) > _MAX_EVIDENCE_ROWS


@contextmanager
def read_snapshot(directory: str | Path | None) -> Iterator[sqlite3.Connection]:
    """Open an existing local store without preparing it; each read shares one snapshot."""
    folder = Path(directory).resolve() if directory is not None else studio_data_dir()
    path = folder / DATABASE_NAME
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=1)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        yield db


def read(
    directory: str | Path | None,
    deck_id: str,
    branch: str,
    revision_id: str,
    draft_stamp: str,
    oracle_id: str,
    *,
    project: Callable[[sqlite3.Connection, str], object] | None = None,
) -> Evidence:
    try:
        with read_snapshot(directory) as db:
            tam_id = _authorize(db, deck_id, branch, revision_id, draft_stamp)
            if not _finder_card(db, oracle_id):
                raise ScopeError
            cohorts, corpus_limited = _decklists(db, oracle_id, tam_id)
            views, view_limited = _observations(db, oracle_id)
            answer: Evidence = {
                "oracle_id": oracle_id,
                "ownership": _ownership(db, oracle_id),
                "inclusion": cohorts + views,
                "limited": corpus_limited or view_limited,
            }
            if project is not None:
                view = project(db, oracle_id)
                if view is not None:
                    answer["evidence"] = view
            return answer
    except (sqlite3.Error, OSError, RuntimeError) as error:
        raise ShortlistRefused("store_unavailable") from error

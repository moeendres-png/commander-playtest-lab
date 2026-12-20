"""Negative controls for the prospective scope authority on synthetic data only.

The runner tests stub ``_scopes`` and ``_checked_exclusion_union``; these tests exercise the real
intake parser, the Run-1 / Run-2 floors, the disjointness proof, the eligibility gate and the
catalog loader. No authentic registration, scope or card data is used.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from scripts.analysis import qualification_prospective_scope_2108 as scope
from scripts.analysis import qualification_readiness_2108 as qr

RUN_ID = "cpl-2108-prospective-20261218-" + "a" * 24
HIST_FLOOR = 3299
PUBLIC_FLOOR = 9111


def uid(group: int, n: int) -> str:
    return f"{group:04x}{n:04x}-0000-4000-8000-000000000000"


def uids(group: int, count: int) -> list[str]:
    return [uid(group, n) for n in range(count)]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def put(root: Path, name: str, payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    (root / name).write_bytes(raw)
    return sha(raw)


class Intake:
    """Builds a valid private intake directory; ``write`` can override one part."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.scope = {
            "chulane": {
                "schema": "cpl.qualification.approved_scope.v1",
                "commander": "chulane",
                "oracle_ids": uids(1, 30),
            },
            "tam": {
                "schema": "cpl.qualification.approved_scope.v1",
                "commander": "tam",
                "oracle_ids": uids(2, 30),
            },
        }
        self.exposure = {
            "schema": "cpl.qualification.exposure_union.v1",
            "source_pins": {
                name: f"{i:064x}" for i, name in enumerate(sorted(scope.SOURCE_EVIDENCE_GROUPS), 1)
            },
            "historic_working_before_run1": uids(10, HIST_FLOOR),
            "run1": uids(11, 63),
            "run2": uids(12, 48),
            "other_preexisting": uids(13, 5),
            "current_reservations": uids(14, 5),
        }
        self.intake = {
            "schema": "cpl.qualification.prospective_intake.v1",
            "run_id": RUN_ID,
            "catalog_sha256": scope.CATALOG["sha256"],
            "scope_authority_ref": "test-only-scope-authority",
            "exposure_authority_ref": "test-only-exposure-authority",
        }

    def write(self) -> str:
        pins = {
            "chulane_scope_sha256": put(self.root, "chulane-scope.json", self.scope["chulane"]),
            "tam_scope_sha256": put(self.root, "tam-scope.json", self.scope["tam"]),
            "exposure_sha256": put(self.root, "exposure.json", self.exposure),
        }
        return put(self.root, "prospective-intake.json", {**self.intake, **pins})

    def parse(self, run_id: str = RUN_ID):
        return scope._scopes(self.root, self.write(), run_id)


@pytest.fixture
def intake(tmp_path):
    root = tmp_path / "test-only-intake"
    root.mkdir()
    return Intake(root)


def test_valid_intake_is_parsed_into_exact_scopes_and_exposure(intake):
    scopes, exposure = intake.parse()
    assert scopes == {"chulane": set(uids(1, 30)), "tam": set(uids(2, 30))}
    assert set(exposure) == scope.EXPOSURE_GROUPS
    assert len(exposure["run1"]) == 63 and len(exposure["run2"]) == 48


def test_intake_pin_must_match_the_exact_bytes(intake):
    pin = intake.write()
    with pytest.raises(scope.Stop, match="same-byte proof"):
        scope._scopes(intake.root, "0" * 64, RUN_ID)
    with pytest.raises(scope.Stop, match="malformed independently supplied"):
        scope._scopes(intake.root, "not-a-pin", RUN_ID)
    (intake.root / "prospective-intake.json").write_bytes(b"{}")
    with pytest.raises(scope.Stop, match="same-byte proof"):
        scope._scopes(intake.root, pin, RUN_ID)


def test_intake_must_be_a_real_directory(intake, tmp_path):
    pin = intake.write()
    link = tmp_path / "link-to-intake"
    link.symlink_to(intake.root, target_is_directory=True)
    with pytest.raises(scope.Stop, match="real directory"):
        scope._scopes(link, pin, RUN_ID)
    with pytest.raises(scope.Stop, match="real directory"):
        scope._scopes(tmp_path / "absent", pin, RUN_ID)


def test_intake_is_strict_json_with_exact_fields(intake):
    raw = (b'{"schema": "x", "schema": "y"}', b'{"a": NaN}', b"[]", b"\xff")
    for payload in raw:
        (intake.root / "prospective-intake.json").write_bytes(payload)
        with pytest.raises(scope.Stop, match="intake"):
            scope._scopes(intake.root, sha(payload), RUN_ID)
    intake.intake["unexpected"] = 1
    with pytest.raises(scope.Stop, match="incorrect schema fields in intake"):
        intake.parse()


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("schema", "cpl.qualification.prospective_intake.v2", "wrong prospective run identity"),
        ("run_id", "cpl-2108-prospective-20261218-" + "b" * 24, "wrong prospective run identity"),
        ("catalog_sha256", "0" * 64, "different Oracle snapshot"),
        ("scope_authority_ref", "", "authority reference"),
        ("scope_authority_ref", "   ", "authority reference"),
        ("scope_authority_ref", 7, "authority reference"),
        ("exposure_authority_ref", "x" * 251, "authority reference"),
    ],
)
def test_intake_identity_and_authority_fields_each_fail_closed(intake, field, value, reason):
    intake.intake[field] = value
    with pytest.raises(scope.Stop, match=reason):
        intake.parse()


@pytest.mark.parametrize(
    "bad_run",
    ["", "cpl-2108-prospective-20261219-" + "a" * 24, "cpl-2108-prospective-x" + "a" * 24],
)
def test_expected_run_id_must_match_the_pinned_date_format(intake, bad_run):
    with pytest.raises(scope.Stop, match="wrong prospective run identity"):
        intake.parse(bad_run)


@pytest.mark.parametrize(
    ("deck", "mutate", "reason"),
    [
        ("chulane", {"schema": "cpl.qualification.approved_scope.v2"}, "schema or commander"),
        ("chulane", {"commander": "tam"}, "schema or commander"),
        ("tam", {"commander": "chulane"}, "schema or commander"),
        ("tam", {"oracle_ids": []}, "approved scope is empty"),
        ("tam", {"oracle_ids": "not-a-list"}, "expected Oracle ID array"),
        ("tam", {"oracle_ids": [uid(2, 1), uid(2, 1)]}, "invalid or duplicate"),
        ("tam", {"oracle_ids": [uid(0xA, 1).upper()]}, "invalid or duplicate"),
        ("tam", {"oracle_ids": ["not-a-uuid"]}, "invalid or duplicate"),
        ("tam", {"oracle_ids": [123]}, "invalid or duplicate"),
    ],
)
def test_each_approved_scope_is_checked_for_commander_schema_and_ids(intake, deck, mutate, reason):
    intake.scope[deck].update(mutate)
    with pytest.raises(scope.Stop, match=reason):
        intake.parse()


def test_scope_file_pin_is_bound_to_its_bytes(intake):
    pin = intake.write()
    (intake.root / "tam-scope.json").write_text(
        json.dumps({**intake.scope["tam"], "oracle_ids": [uid(2, 1)]}), encoding="utf-8"
    )
    with pytest.raises(scope.Stop, match=r"same-byte proof failed: tam-scope\.json"):
        scope._scopes(intake.root, pin, RUN_ID)


@pytest.mark.parametrize(
    ("group", "count", "reason"),
    [
        ("run1", 62, "known historical exposure records are incomplete"),
        ("run1", 64, "known historical exposure records are incomplete"),
        ("run2", 47, "known historical exposure records are incomplete"),
        ("run2", 49, "known historical exposure records are incomplete"),
        (
            "historic_working_before_run1",
            HIST_FLOOR - 1,
            "known historical exposure records are incomplete",
        ),
    ],
)
def test_run1_run2_and_historic_floors_are_enforced_exactly(intake, group, count, reason):
    intake.exposure[group] = intake.exposure[group][:count] + [
        uid(0xA0, n) for n in range(max(0, count - len(intake.exposure[group])))
    ]
    assert len(intake.exposure[group]) == count
    with pytest.raises(scope.Stop, match=reason):
        intake.parse()


def test_historic_floor_boundary_passes_and_more_is_allowed(intake):
    intake.exposure["historic_working_before_run1"] = uids(10, HIST_FLOOR + 1)
    _, exposure = intake.parse()
    assert len(exposure["historic_working_before_run1"]) == HIST_FLOOR + 1


@pytest.mark.parametrize(
    "mutate",
    [
        lambda e: e.update(schema="cpl.qualification.exposure_union.v2"),
        lambda e: e.pop("other_preexisting"),
        lambda e: e.update(extra=[]),
        lambda e: e["source_pins"].pop("run2"),
        lambda e: e["source_pins"].update(extra="a" * 64),
        lambda e: e.update(source_pins=[]),
    ],
)
def test_exposure_schema_and_source_matrix_are_complete(intake, mutate):
    mutate(intake.exposure)
    with pytest.raises(scope.Stop):
        intake.parse()


def test_exposure_source_pins_are_hex_and_distinct(intake):
    intake.exposure["source_pins"]["run1"] = "XYZ"
    with pytest.raises(scope.Stop, match="malformed independently supplied"):
        intake.parse()
    intake.exposure["source_pins"]["run1"] = intake.exposure["source_pins"]["run2"]
    with pytest.raises(scope.Stop, match="distinct source proofs"):
        intake.parse()


def test_exposure_groups_reject_duplicates_and_non_canonical_ids(intake):
    intake.exposure["other_preexisting"] = [uid(13, 1), uid(13, 1)]
    with pytest.raises(scope.Stop, match="invalid or duplicate canonical Oracle ID"):
        intake.parse()
    intake.exposure["other_preexisting"] = [uid(0xD, 1).upper()]
    with pytest.raises(scope.Stop, match="invalid or duplicate canonical Oracle ID"):
        intake.parse()


# --- _checked_exclusion_union -------------------------------------------------------------


def exposure_groups(**override):
    groups = {
        "historic_working_before_run1": set(uids(10, HIST_FLOOR)),
        "run1": set(uids(11, 63)),
        "run2": set(uids(12, 48)),
        "other_preexisting": set(uids(13, 5)),
        "current_reservations": set(uids(14, 5)),
    }
    groups.update(override)
    return groups


def known(public: int = PUBLIC_FLOOR - HIST_FLOOR):
    return SimpleNamespace(public_ids=frozenset(uids(20, public)))


def test_exclusion_union_contains_every_group_public_ids_and_the_carpet_card():
    groups = exposure_groups()
    kn = known()
    union = scope._checked_exclusion_union(kn, groups)
    assert union == (
        set(kn.public_ids) | set().union(*groups.values()) | {qr.CARPET_OF_FLOWERS_OID}
    )
    assert groups["current_reservations"] <= union and qr.CARPET_OF_FLOWERS_OID in union


def test_historical_floor_of_9111_is_exact():
    scope._checked_exclusion_union(known(PUBLIC_FLOOR - HIST_FLOOR), exposure_groups())
    with pytest.raises(scope.Stop, match="historical floor"):
        scope._checked_exclusion_union(known(PUBLIC_FLOOR - HIST_FLOOR - 1), exposure_groups())


@pytest.mark.parametrize(
    "overlap",
    [
        ("run1", "historic_working_before_run1"),
        ("run2", "historic_working_before_run1"),
        ("run1", "public"),
        ("run2", "public"),
        ("run2", "run1"),
    ],
)
def test_run1_run2_and_history_must_be_pairwise_disjoint(overlap):
    groups, kn = exposure_groups(), known()
    target, source = overlap
    shared = next(iter(kn.public_ids)) if source == "public" else next(iter(groups[source]))
    groups[target] = set(list(groups[target])[:-1]) | {shared}
    with pytest.raises(scope.Stop, match="disjointness differs"):
        scope._checked_exclusion_union(kn, groups)


def test_overlap_between_other_groups_and_run_records_is_not_a_disjointness_failure():
    # Only Run 1 / Run 2 against history and each other are proven disjoint; the union absorbs
    # the rest (other, reservations may legitimately repeat earlier exposure).
    groups = exposure_groups()
    groups["other_preexisting"] = set(list(groups["run1"])[:3])
    union = scope._checked_exclusion_union(known(), groups)
    assert set(list(groups["run1"])[:3]) <= union


# --- _eligible -------------------------------------------------------------------------------


def card(**override):
    base = {
        "oracle_id": uid(30, 1),
        "name": "Test fake card",
        "type_line": "Creature",
        "mana_cost": "{G}",
        "color_identity": ["G"],
        "legalities": {"commander": "legal"},
        "games": ["paper"],
        "layout": "normal",
        "set_type": "expansion",
    }
    base.update(override)
    return base


@pytest.mark.parametrize("deck", sorted(scope.DECKS))
def test_eligible_classifies_nonland_basic_and_nonbasic_lands(deck):
    assert scope._eligible(card(), deck) == "nonland"
    assert scope._eligible(card(type_line="Land"), deck) == "nonbasic_land"
    assert scope._eligible(card(type_line="Basic Land — Forest"), deck) == "basic_land"
    assert scope._eligible(card(type_line="Legendary Land"), deck) == "nonbasic_land"


def test_eligible_sees_a_land_back_face_only_behind_a_nonland_front():
    mdfc = card(type_line="Creature — Elf // Land", layout="modal_dfc")
    assert scope._eligible(mdfc, "chulane") == "land_back_face_boundary"
    land_front = card(type_line="Land // Creature — Elf", layout="modal_dfc")
    assert scope._eligible(land_front, "chulane") == "nonbasic_land"


@pytest.mark.parametrize(
    "override",
    [
        {"legalities": {"commander": "banned"}},
        {"legalities": {"commander": "not_legal"}},
        {"legalities": {}},
        {"legalities": "legal"},
        {"color_identity": ["R"]},
        {"color_identity": ["G", "B"]},
        {"color_identity": "G"},
        {"color_identity": ["GG"]},
        {"color_identity": ["G", "G"]},
        {"color_identity": [7]},
        {"games": ["mtgo"]},
        {"games": "paper"},
        {"set_type": "memorabilia"},
        {"oversized": True},
        {"digital": True},
        {"promo_types": ["playtest"]},
        {"security_stamp": "acorn"},
        {"type_line": ""},
        {"type_line": 7},
        {"layout": "token"},
        {"layout": "attraction"},
        {"type_line": "Plane — Test"},
        {"name": ""},
    ],
)
def test_eligible_rejects_anything_not_a_legal_paper_card_inside_the_identity(override):
    assert scope._eligible(card(**override), "chulane") is None


def test_eligible_color_identity_is_per_commander_and_the_commander_is_excluded():
    red = card(color_identity=["R"])
    assert scope._eligible(red, "chulane") is None
    assert scope._eligible(red, "tam") == "nonland"
    assert scope._eligible(card(color_identity=["W", "U", "G"]), "chulane") == "nonland"
    commander = card(oracle_id=scope.DECKS["chulane"].oracle_id)
    assert scope._eligible(commander, "chulane") is None
    assert scope._eligible(commander, "tam") == "nonland"
    colorless = card(color_identity=[])
    assert scope._eligible(colorless, "chulane") == "nonland"


# --- _catalog --------------------------------------------------------------------------------


def write_catalog(path: Path, ids: list[str], extra_lines: tuple[str, ...] = ()) -> dict:
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        for oid in ids:
            handle.write(json.dumps({"oracle_id": oid}) + "\n")
        for line in extra_lines:
            handle.write(line + "\n")
    return {"size": path.stat().st_size, "sha256": sha(path.read_bytes())}


@pytest.fixture(scope="module")
def full_catalog(tmp_path_factory):
    path = tmp_path_factory.mktemp("test-only-oracle") / "oracle.jsonl.gz"
    ids = [uid(0x40 + n // 60000, n % 60000) for n in range(39_415)]
    return path, ids, write_catalog(path, ids)


def test_catalog_loads_exactly_the_pinned_snapshot_size(full_catalog, monkeypatch):
    path, ids, pin = full_catalog
    monkeypatch.setattr(scope, "CATALOG", {**scope.CATALOG, **pin})
    cards = scope._catalog(path)
    assert set(cards) == set(ids) and len(cards) == 39_415


def test_catalog_rejects_wrong_count_digest_size_suffix_and_symlink(
    full_catalog, tmp_path, monkeypatch
):
    path, _, pin = full_catalog
    monkeypatch.setattr(scope, "CATALOG", {**scope.CATALOG, **pin})
    monkeypatch.setattr(scope, "CATALOG", {**scope.CATALOG, "sha256": "0" * 64})
    with pytest.raises(scope.Stop, match="wrong Oracle snapshot digest"):
        scope._catalog(path)
    monkeypatch.setattr(scope, "CATALOG", {**scope.CATALOG, **pin, "size": pin["size"] + 1})
    with pytest.raises(scope.Stop, match="wrong Oracle file type or length"):
        scope._catalog(path)
    monkeypatch.setattr(scope, "CATALOG", {**scope.CATALOG, **pin})
    link = tmp_path / "linked.jsonl.gz"
    link.symlink_to(path)
    with pytest.raises(scope.Stop, match="wrong Oracle file type or length"):
        scope._catalog(link)
    plain = tmp_path / "oracle.jsonl"
    plain.write_bytes(path.read_bytes())
    with pytest.raises(scope.Stop, match="wrong Oracle file type or length"):
        scope._catalog(plain)
    with pytest.raises(scope.Stop, match="wrong Oracle file type or length"):
        scope._catalog(tmp_path / "absent.jsonl.gz")


def test_catalog_rejects_short_snapshots_and_duplicate_identities(tmp_path, monkeypatch):
    short = tmp_path / "short.jsonl.gz"
    monkeypatch.setattr(scope, "CATALOG", {**scope.CATALOG, **write_catalog(short, uids(1, 5))})
    with pytest.raises(scope.Stop, match="did not load at the verified size"):
        scope._catalog(short)
    dup = tmp_path / "dup.jsonl.gz"
    monkeypatch.setattr(
        scope,
        "CATALOG",
        {
            **scope.CATALOG,
            **write_catalog(dup, uids(1, 5), (json.dumps({"oracle_id": uid(1, 2)}),)),
        },
    )
    with pytest.raises(scope.Stop, match="duplicate Oracle identity"):
        scope._catalog(dup)
    bad = tmp_path / "bad.jsonl.gz"
    monkeypatch.setattr(
        scope,
        "CATALOG",
        {**scope.CATALOG, **write_catalog(bad, uids(1, 2), (json.dumps({"oracle_id": "nope"}),))},
    )
    with pytest.raises(scope.Stop, match="invalid or duplicate canonical Oracle ID"):
        scope._catalog(bad)

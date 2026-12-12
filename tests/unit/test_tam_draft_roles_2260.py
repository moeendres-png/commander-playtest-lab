"""TAM draft role coverage: independently sourced rows, no guessed counts."""

from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Never
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from commander_lab.owner_data import OWNER_DATA_ENV
from commander_lab.studio import StudioStore, catalog, tam_protection
from commander_lab.studio import tam_draft_roles as roles
from commander_lab.studio.store import DATABASE_NAME, STUDIO_DATA_ENV
from commander_lab.studio.tam_import import TAM_COMMANDER_NAME
from commander_lab.studio.tam_shortlist import ShortlistRefused, VariantView
from commander_lab.studio.web import create_app

STAMP = "2026-12-11T00:00:00Z"
DFC = str(UUID(int=3))
LOOKALIKE = str(UUID(int=4))


def prepare(folder: Path) -> None:
    """Only these synthetic identities inhabit this temporary native Studio store."""
    tam = str(UUID(int=1))
    other = str(UUID(int=2))
    records = (
        (tam, TAM_COMMANDER_NAME, "Legendary Creature"),
        (other, "Chulane, Teller of Tales", "Legendary Creature"),
        (
            DFC,
            "Unrelated Front // Sole Walker",
            "Legendary Creature // Legendary Planeswalker — Jace",
        ),
        (LOOKALIKE, "Sole Walker", "Artifact"),
    )
    raw = folder.with_suffix(".jsonl")
    raw.write_text(
        "\n".join(
            json.dumps(
                {
                    "object": "card",
                    "id": oid,
                    "oracle_id": oid,
                    "name": name,
                    "type_line": kind,
                    "oracle_text": "",
                    "legalities": {"commander": "legal"},
                }
            )
            for oid, name, kind in records
        ),
        encoding="utf-8",
    )
    with closing(StudioStore.open(folder)) as store:
        catalog.import_scryfall_oracle(store, raw)
        db = store.connection
        with db:
            db.execute(
                "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
                "SELECT ?, oracle_id, name, color_identity, source_id FROM scryfall_card "
                "WHERE oracle_id = ?",
                ("tam-c", tam),
            )
            db.execute(
                "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
                "SELECT ?, oracle_id, name, color_identity, source_id FROM scryfall_card "
                "WHERE oracle_id = ?",
                ("other-c", other),
            )
            db.execute(
                "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
                "SELECT ?, oracle_id, name, color_identity, source_id FROM scryfall_card "
                "WHERE oracle_id = ?",
                ("lookalike", LOOKALIKE),
            )
            for deck, commander in (("tam", "tam-c"), ("chulane", "other-c")):
                rev = f"{deck}-r1"
                db.execute("INSERT INTO deck VALUES (?, ?, 'now')", (deck, deck))
                db.execute(
                    "INSERT INTO deck_revision(revision_id, deck_id, deck_hash, created_at) "
                    "VALUES (?, ?, ?, 'now')",
                    (rev, deck, rev),
                )
                db.execute("INSERT INTO deck_branch VALUES (?, 'main', ?)", (deck, rev))
                db.execute(
                    "INSERT INTO deck_revision_card VALUES (?, ?, 'commander', 1)",
                    (rev, commander),
                )


def card(n: int, name: str, kind: str | None, text: str | None = "") -> roles.Card:
    return roles.Card(str(UUID(int=n)), name, kind, text)


def row(answer: roles.Coverage, role: roles.Role) -> roles.RoleCoverage:
    return next(item for item in answer.roles if item.role == role)


def test_typed_roles_and_overlap_use_physical_copies() -> None:
    forest = card(1, "Forest", "Basic Land — Forest")
    walker = card(2, "Two Types", "Legendary Planeswalker — Jace Chandra", "+1: Draw a card.")
    profile = roles.Profile(
        roles.digest(walker),
        (
            roles.RoleFact("card_draw", "direct"),
            roles.RoleFact("loyalty_support", "conditional"),
            roles.RoleFact("finite_finisher", "assessed_absent"),
        ),
    )
    answer = roles.assess(
        [
            roles.Slot("forest", 4, forest),
            roles.Slot("walker", 1, walker),
            roles.Slot("another-printing", 1, walker),
            roles.Slot("unresolved", 2),
        ],
        {walker.oracle_id: profile},
    )
    assert answer.main_copies == 8
    assert answer.role_overlap_copies == 6
    assert row(answer, "land").direct == 4
    assert row(answer, "tam_color_source").direct == 4
    assert row(answer, "color_fixing").direct == 0
    assert row(answer, "ramp").unassessed == 8
    assert row(answer, "card_draw").direct == 2
    assert {item.source for item in row(answer, "card_draw").cards} == {"reviewed_profile", None}
    assert {item.source for item in row(answer, "land").cards} == {"catalogue_type", None}
    assert row(answer, "loyalty_support").conditional == 2
    finishers = row(answer, "finite_finisher")
    assert finishers.assessed_absent == 2
    assert finishers.unassessed == 6
    assert answer.fixed_walker_subtypes == ("Chandra", "Jace")
    for item in answer.roles:
        assert item.direct + item.conditional + item.assessed_absent + item.unassessed == 8


def test_faces_are_options_not_extra_physical_slots_or_guaranteed_types() -> None:
    optional = card(1, "Front // Back", "Legendary Planeswalker — Jace // Land", "A.\n//\nB.")
    alternatives = card(
        2,
        "One // Two",
        "Legendary Planeswalker — Chandra Jace // Planeswalker — Chandra Nissa",
        "A.\n//\nB.",
    )
    no_subtype = card(3, "No Subtype", "Legendary Planeswalker")
    answer = roles.assess(
        [
            roles.Slot("option", 1, optional),
            roles.Slot("alternative", 1, alternatives),
            roles.Slot("typeless", 1, no_subtype),
        ]
    )
    assert answer.main_copies == 3
    assert row(answer, "land").conditional == 1
    assert row(answer, "planeswalker").conditional == 1
    assert row(answer, "planeswalker").direct == 2
    assert answer.fixed_walker_subtypes == ("Chandra",)
    assert answer.face_dependent_walker_subtypes == ("Jace", "Nissa")


def test_only_exact_card_and_text_get_curated_role() -> None:
    verified = card(1, "Lookalike", "Creature", "Original")
    lookalike = card(2, "Lookalike", "Creature", "Original")
    changed = replace(verified, oracle_text="Revised")
    profile = roles.Profile(roles.digest(verified), (roles.RoleFact("card_draw", "direct"),))
    for unverified in (lookalike, changed, replace(verified, type_line=None)):
        answer = roles.assess([roles.Slot("card", 1, unverified)], {verified.oracle_id: profile})
        assert row(answer, "card_draw").unassessed == 1
    wrong_oid = roles.assess([roles.Slot("card", 1, verified)], {lookalike.oracle_id: profile})
    assert row(wrong_oid, "card_draw").unassessed == 1


def test_existing_scoped_protection_distinguishes_unknown_and_explicit_negative() -> None:
    crawlspace = card(
        1, "Crawlspace", "Artifact", "No more than two creatures can attack you each combat."
    )
    onakke = card(
        2,
        "Onakke Oathkeeper",
        "Creature — Ogre Spirit",
        "Creatures can't attack planeswalkers you control unless their controller pays {1} "
        "for each creature they control that's attacking a planeswalker you control.\n"
        "{4}{W}{W}, Exile this card from your graveyard: Return target planeswalker card from "
        "your graveyard to the battlefield.",
    )
    # Use the pinned card through the real catalogue below; this inexact text cannot borrow a fact.
    answer = roles.assess(
        [
            roles.Slot("attacks-you", 1, crawlspace),
            roles.Slot("not-byte-exact", 1, replace(onakke, oracle_text="No rules text verified")),
        ]
    )
    assert row(answer, "attack_protection").assessed_absent == 1
    assert row(answer, "attack_protection").unassessed == 1
    assert row(answer, "removal_response").unassessed == 2


def test_restricted_mana_never_counts_as_tam_activation_or_ramp() -> None:
    spell_only = card(
        1,
        "Restricted",
        "Artifact",
        "{T}: Add one mana of any color. Spend this mana only to cast a planeswalker spell.",
    )
    answer = roles.assess([roles.Slot("restriction", 1, spell_only)])
    assert row(answer, "walker_restricted_mana").conditional == 1
    assert row(answer, "tam_color_source").unassessed == 1
    assert row(answer, "color_fixing").unassessed == 1
    assert row(answer, "ramp").unassessed == 1


@pytest.mark.parametrize("quantity", [0, -1, True, 2**31])
def test_bad_physical_quantities_fail_closed(quantity: int) -> None:
    with pytest.raises(ShortlistRefused, match="variant_unavailable"):
        roles.assess([roles.Slot("card", quantity)])


def test_duplicate_rows_and_conflicting_curated_role_fail_closed() -> None:
    with pytest.raises(ShortlistRefused, match="variant_unavailable"):
        roles.assess([roles.Slot("repeated", 1), roles.Slot("repeated", 1)])
    exact = card(1, "Exact", "Artifact")
    profile = roles.Profile(
        roles.digest(exact),
        (roles.RoleFact("ramp", "direct"), roles.RoleFact("ramp", "conditional")),
    )
    with pytest.raises(ShortlistRefused, match="invalid_role_profile"):
        roles.assess([roles.Slot("exact", 1, exact)], {exact.oracle_id: profile})


def test_actual_store_draft_reads_only_current_scoped_exact_id(tmp_path: Path) -> None:
    folder = tmp_path / "synthetic"
    prepare(folder)
    main = VariantView("tam", "main", "tam-r1", "")
    with closing(StudioStore.open(folder)) as store:
        db = store.connection
        assert roles.read(store, main).main_copies == 0
        with db:
            db.execute("INSERT INTO deck_branch VALUES ('tam', 'sibling', 'tam-r1')")
            db.execute(
                "UPDATE scryfall_card SET type_line = ? WHERE oracle_id = ?",
                ("Legendary Creature // Legendary Planeswalker — Jace", DFC),
            )
            state = [
                {"card_id": "tam-c", "zone": "commander", "quantity": 1},
                {"card_id": "lookalike", "zone": "main", "quantity": 2},
                {"card_id": f"scryfall:{DFC}", "zone": "main", "quantity": 1},
                {"card_id": "unresolved", "zone": "main", "quantity": 1},
            ]
            db.execute(
                "INSERT INTO deck_draft VALUES ('tam', 'main', ?, 'tam-r1', ?)",
                (json.dumps(state), STAMP),
            )
        before = list(db.iterdump())
        answer = roles.read(store, replace(main, draft_stamp=STAMP))
        assert list(db.iterdump()) == before
        assert answer.main_copies == 4
        walkers = row(answer, "planeswalker")
        assert walkers.direct == 0
        assert walkers.conditional == 1
        assert walkers.assessed_absent == 2
        assert walkers.unassessed == 1
        assert {slot.oracle_id for slot in walkers.cards} == {DFC, LOOKALIKE, None}
        assert answer.face_dependent_walker_subtypes == ("Jace",)
        assert roles.read(store, replace(main, branch="sibling")).main_copies == 0
        with pytest.raises(ShortlistRefused, match="stale_variant"):
            roles.read(store, main)
        with pytest.raises(ShortlistRefused, match="variant_unavailable"):
            roles.read(store, VariantView("chulane", "main", "chulane-r1", ""))


def test_scoped_registry_does_not_promote_player_only_or_stale_matches() -> None:
    counterspell = card(1, "Counterspell", "Instant", "Counter target spell.")
    answer = roles.assess(
        [
            roles.Slot("exact", 1, counterspell),
            roles.Slot(
                "unknown", 1, replace(counterspell, oracle_text="Counter target creature spell.")
            ),
        ]
    )
    assert row(answer, "removal_response").conditional == 1
    assert row(answer, "removal_response").unassessed == 1
    assert row(answer, "attack_protection").unassessed == 2


def test_reject_ambiguous_prefixed_identity_without_stealing_catalogue_roles(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "synthetic-override"
    prepare(folder)
    main = VariantView("tam", "main", "tam-r1", STAMP)
    with closing(StudioStore.open(folder)) as store:
        db = store.connection
        alias = f"scryfall:{DFC}"
        with db:
            db.execute(
                "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
                "SELECT ?, oracle_id, oracle_name, color_identity, source_id FROM card "
                "WHERE card_id = 'lookalike'",
                (alias,),
            )
            state = [
                {"card_id": "tam-c", "zone": "commander", "quantity": 1},
                {"card_id": alias, "zone": "main", "quantity": 2},
            ]
            db.execute(
                "INSERT INTO deck_draft VALUES ('tam', 'main', ?, 'tam-r1', ?)",
                (json.dumps(state), STAMP),
            )
        answer = roles.read(store, main)
        assert answer.main_copies == 2
        facts = row(answer, "planeswalker")
        assert facts.direct == facts.conditional == facts.assessed_absent == 0
        assert facts.unassessed == 2
        assert facts.cards[0].oracle_id is None


def test_read_local_resolves_cookie_free_scope_without_preparing_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "readonly"
    prepare(folder)
    path = folder / DATABASE_NAME
    main = VariantView("tam", "main", "tam-r1", "")
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        db.execute("INSERT INTO deck_revision_card VALUES ('tam-r1', 'lookalike', 'main', 1)")
        db.execute("INSERT INTO deck_branch VALUES ('tam', 'working', 'tam-r1')")
        state = [
            {"card_id": "tam-c", "zone": "commander", "quantity": 1},
            {"card_id": f"scryfall:{DFC}", "zone": "main", "quantity": 2},
        ]
        db.execute(
            "INSERT INTO deck_draft VALUES ('tam', 'working', ?, 'tam-r1', ?)",
            (json.dumps(state), STAMP),
        )

    def cannot_prepare(*_args: object, **_kwargs: object) -> Never:
        pytest.fail("the read-only summary must not open or prepare a writable store")

    monkeypatch.setattr(StudioStore, "open", cannot_prepare)
    before = path.read_bytes()
    assert roles.read_local(folder, main).main_copies == 1
    working = replace(main, branch="working", draft_stamp=STAMP)
    summary = roles.read_local(folder, working)
    assert summary.main_copies == 2
    assert row(summary, "planeswalker").conditional == 2
    with pytest.raises(ShortlistRefused, match="stale_variant"):
        roles.read_local(folder, replace(working, draft_stamp=""))
    with pytest.raises(ShortlistRefused, match="variant_unavailable"):
        roles.read_local(folder, VariantView("chulane", "main", "chulane-r1", ""))
    assert path.read_bytes() == before


def test_read_local_missing_store_does_not_create_directory_or_database(tmp_path: Path) -> None:
    scope = VariantView("tam", "main", "tam-r1", "")
    folder = tmp_path / "absent"
    with pytest.raises(ShortlistRefused, match="store_unavailable"):
        roles.read_local(folder, scope)
    assert not folder.exists()
    folder.mkdir()
    with pytest.raises(ShortlistRefused, match="store_unavailable"):
        roles.read_local(folder, scope)
    assert list(folder.iterdir()) == []


@pytest.mark.parametrize("default_folder", (False, True))
def test_roles_http_is_read_only_scoped_and_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, default_folder: bool
) -> None:
    folder = tmp_path / "endpoint"
    monkeypatch.setenv(STUDIO_DATA_ENV, str(folder))
    prepare(folder)
    path = folder / DATABASE_NAME
    headers = {"X-Studio": "1"}
    url = "/api/tam/draft-roles"
    scope = {"deck_id": "tam", "branch": "main", "revision_id": "tam-r1", "draft_stamp": ""}
    app = create_app() if default_folder else create_app(folder)
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        state = [
            {"card_id": "tam-c", "zone": "commander", "quantity": 1},
            {"card_id": f"scryfall:{DFC}", "zone": "main", "quantity": 3},
        ]
        db.execute(
            "INSERT INTO deck_draft VALUES ('tam', 'main', ?, 'tam-r1', ?)",
            (json.dumps(state), STAMP),
        )
        db.execute("INSERT INTO deck_branch VALUES ('tam', 'saved', 'tam-r1')")

    def cannot_prepare(*_args: object, **_kwargs: object) -> Never:
        pytest.fail("the default and explicit endpoints must not prepare or open a writable store")

    monkeypatch.setattr(StudioStore, "open", cannot_prepare)
    before = path.read_bytes()
    with TestClient(app) as client:
        entrypoint = client.get("/index.html")
        module = client.get("/tam_draft_roles.js")
        assert entrypoint.status_code == module.status_code == 200
        assert entrypoint.text.index('src="tam_draft_roles.js"') < entrypoint.text.index(
            'src="tam_abilities.js"'
        )
        assert module.headers["Cache-Control"] == "no-cache"
        assert module.headers["X-Content-Type-Options"] == "nosniff"
        assert module.headers["Referrer-Policy"] == "no-referrer"
        exact = {**scope, "draft_stamp": STAMP}
        reply = client.get(url, params=exact, headers=headers)
        assert reply.status_code == 200 and reply.headers["Cache-Control"] == "no-store"
        answer = reply.json()
        assert answer["scope"] == exact and answer["basis"] == "working_draft"
        assert answer["main_copies"] == 3 and answer["walker_subtypes"]["face_dependent"] == [
            "Jace"
        ]
        assert {k for row_ in answer["roles"] for k in row_} == {
            "role",
            "direct",
            "conditional",
            "assessed_absent",
            "unassessed",
        }
        assert "oracle_id" not in reply.text and "card_id" not in reply.text
        empty = client.get(url, params={**scope, "branch": "saved"}, headers=headers)
        assert empty.status_code == 200
        assert empty.json()["basis"] == "saved_revision" and empty.json()["main_copies"] == 0
        assert client.get(url, params=exact).status_code == 403
        assert client.get(url, params=scope, headers=headers).status_code == 409
        other = {**scope, "deck_id": "chulane", "revision_id": "chulane-r1"}
        assert client.get(url, params=other, headers=headers).status_code == 403
        assert (
            client.get(url, params={**exact, "oracle_id": DFC}, headers=headers).status_code == 422
        )
        assert (
            client.get(
                url,
                params=[*exact.items(), ("draft_stamp", "")],
                headers=headers,
            ).status_code
            == 422
        )
        assert (
            client.get(
                url, params={k: v for k, v in exact.items() if k != "draft_stamp"}, headers=headers
            ).status_code
            == 422
        )
        assert client.post(url, params=exact, headers=headers).status_code == 405
    assert path.read_bytes() == before


@pytest.mark.parametrize("directory_mode", ("explicit", "studio_env", "owner_env"))
def test_roles_http_returns_503_without_creating_a_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, directory_mode: str
) -> None:
    folder = tmp_path / "studio"
    monkeypatch.delenv(STUDIO_DATA_ENV, raising=False)
    monkeypatch.setenv(OWNER_DATA_ENV, str(tmp_path))
    if directory_mode == "studio_env":
        monkeypatch.setenv(STUDIO_DATA_ENV, str(folder))
    app = create_app(folder) if directory_mode == "explicit" else create_app()
    scope = {"deck_id": "tam", "branch": "main", "revision_id": "tam-r1", "draft_stamp": ""}
    with TestClient(app) as client:
        absent = client.get("/api/tam/draft-roles", params=scope, headers={"X-Studio": "1"})
        assert absent.status_code == 503
        assert absent.json() == {"detail": "store_unavailable"}
        assert not folder.exists()
        folder.mkdir()
        empty = client.get("/api/tam/draft-roles", params=scope, headers={"X-Studio": "1"})
        assert empty.status_code == 503
        assert empty.json() == {"detail": "store_unavailable"}
        assert list(folder.iterdir()) == []


def test_tam_roles_node_contract() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: Node is not installed")
    run = subprocess.run(
        [node, "--test", "tests/js/tam_draft_roles.test.mjs"],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert run.returncode == 0, run.stdout + run.stderr


def test_legacy_meld_result_is_unresolved_but_front_and_dfc_keep_their_roles(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "legacy-meld-result"
    prepare(folder)
    result_id = "759406d7-44ae-4260-9ef5-3bb2c92f751a"
    front_id = str(UUID(int=20))
    raw = tmp_path / "meld-fixture.jsonl"
    raw.write_text(
        folder.with_suffix(".jsonl").read_text(encoding="utf-8")
        + "\n"
        + "\n".join(
            json.dumps(
                {
                    "object": "card",
                    "id": oid,
                    "oracle_id": oid,
                    "name": name,
                    "type_line": kind,
                    "layout": "meld",
                    "oracle_text": "+2: Draw." if cost == "" else "Meld.",
                    "mana_cost": cost,
                    "legalities": {"commander": "legal"},
                }
            )
            for oid, name, kind, cost in (
                (result_id, "Urza, Planeswalker", "Legendary Planeswalker — Urza", ""),
                (front_id, "Urza, Lord Protector", "Legendary Creature", "{1}{W}{U}"),
            )
        ),
        encoding="utf-8",
    )
    with closing(StudioStore.open(folder)) as store:
        catalog.import_scryfall_oracle(store, raw)
        with store.connection as db:
            assert db.execute(
                "SELECT layout, mana_cost, commander_legality FROM scryfall_card WHERE oracle_id=?",
                (result_id,),
            ).fetchone()[:] == ("meld", None, "legal")
            for card_id, oid in (
                ("legacy-result", result_id),
                ("meld-front", front_id),
                ("real-dfc", DFC),
            ):
                db.execute(
                    "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
                    "SELECT ?, oracle_id, name, color_identity, source_id FROM scryfall_card "
                    "WHERE oracle_id=?",
                    (card_id, oid),
                )
                db.execute(
                    "INSERT INTO deck_revision_card VALUES ('tam-r1', ?, 'main', 1)", (card_id,)
                )
            db.execute("INSERT INTO deck_branch VALUES ('tam','working','tam-r1')")
            ids = (f"scryfall:{result_id}", "meld-front", "real-dfc")
            draft = [{"card_id": "tam-c", "zone": "commander", "quantity": 1}]
            draft.extend({"card_id": item, "zone": "main", "quantity": 1} for item in ids)
            db.execute(
                "INSERT INTO deck_draft VALUES ('tam', 'working', ?, 'tam-r1', ?)",
                (json.dumps(draft), STAMP),
            )
    before = (folder / DATABASE_NAME).read_bytes()
    for scope in (
        VariantView("tam", "main", "tam-r1", ""),
        VariantView("tam", "working", "tam-r1", STAMP),
    ):
        result = roles.read_local(folder, scope)
        walkers = row(result, "planeswalker")
        assert result.main_copies == 3  # Keep the physical legacy ledger; do not rewrite it.
        assert walkers.direct == 0
        assert walkers.conditional == walkers.assessed_absent == walkers.unassessed == 1
        assert {item.oracle_id: item.assessment for item in walkers.cards} == {
            None: "unassessed",
            front_id: "assessed_absent",
            DFC: "conditional",
        }
        assert result.fixed_walker_subtypes == ()
        assert result.face_dependent_walker_subtypes == ("Jace",)
    assert (folder / DATABASE_NAME).read_bytes() == before


@pytest.mark.parametrize("default_folder", (False, True))
def test_protection_http_uses_only_existing_readonly_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, default_folder: bool
) -> None:
    folder = tmp_path / "protection"
    monkeypatch.setenv(STUDIO_DATA_ENV, str(folder))
    app = create_app() if default_folder else create_app(folder)
    url = "/api/tam/protection"
    headers = {"X-Studio": "1"}
    scope = {"deck_id": "tam", "branch": "main", "revision_id": "tam-r1", "draft_stamp": ""}

    def cannot_prepare(*_args: object, **_kwargs: object) -> Never:
        raise AssertionError("the protection read must not open or prepare a writable store")

    with TestClient(app) as client:
        with monkeypatch.context() as patched:
            patched.setattr(StudioStore, "open", cannot_prepare)
            absent = client.get(url, params=scope, headers=headers)
            assert absent.status_code == 503 and absent.json() == {"detail": "store_unavailable"}
            assert not folder.exists()

        prepare(folder)
        with closing(StudioStore.open(folder)) as store, store.connection as db:
            db.execute("INSERT INTO deck_revision_card VALUES ('tam-r1', 'lookalike', 'main', 1)")
            state = [
                {"card_id": "tam-c", "zone": "commander", "quantity": 1},
                {"card_id": f"scryfall:{DFC}", "zone": "main", "quantity": 2},
            ]
            db.execute("INSERT INTO deck_branch VALUES ('tam', 'working', 'tam-r1')")
            db.execute(
                "INSERT INTO deck_draft VALUES ('tam', 'working', ?, 'tam-r1', ?)",
                (json.dumps(state), STAMP),
            )

        path = folder / DATABASE_NAME
        baseline = {item.name: item.read_bytes() for item in folder.iterdir()}
        with monkeypatch.context() as patched:
            patched.setattr(StudioStore, "open", cannot_prepare)
            saved = client.get(url, params=scope, headers=headers)
            assert saved.status_code == 200 and saved.json()["total_copies"] == 1
            assert all(row["unassessed_copies"] == 1 for row in saved.json()["rows"])
            exact = {**scope, "branch": "working", "draft_stamp": STAMP}
            working = client.get(url, params=exact, headers=headers)
            assert working.status_code == 200 and working.json()["total_copies"] == 2
            assert working.headers["Cache-Control"] == "no-store"
            assert client.get(url, params=exact).status_code == 403
            assert (
                client.get(url, params={**exact, "draft_stamp": ""}, headers=headers).status_code
                == 409
            )
            other = {**scope, "deck_id": "chulane", "revision_id": "chulane-r1"}
            assert client.get(url, params=other, headers=headers).status_code == 403
            assert (
                client.get(url, params={**exact, "unexpected": "x"}, headers=headers).status_code
                == 422
            )
            duplicated = [*exact.items(), ("draft_stamp", "")]
            assert client.get(url, params=duplicated, headers=headers).status_code == 422
        assert {item.name: item.read_bytes() for item in folder.iterdir()} == baseline

        # Even with all tables present, unsupported versions must stay untouched.
        with closing(sqlite3.connect(path)) as db:
            row = db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            assert row is not None
            version = int(row[0])
        for bad in (str(version - 1), str(version + 1), "unknown", None):
            with closing(sqlite3.connect(path)) as db, db:
                if bad is None:
                    db.execute("DELETE FROM meta WHERE key='schema_version'")
                else:
                    db.execute("UPDATE meta SET value=? WHERE key='schema_version'", (bad,))
            baseline = {item.name: item.read_bytes() for item in folder.iterdir()}
            reply = client.get(url, params=scope, headers=headers)
            assert reply.status_code == 503 and reply.json() == {"detail": "store_unavailable"}
            assert {item.name: item.read_bytes() for item in folder.iterdir()} == baseline


def test_protection_http_rejects_checkout_directory_even_with_valid_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "synthetic"
    prepare(folder)
    baseline = {item.name: item.read_bytes() for item in folder.iterdir()}
    monkeypatch.setattr(tam_protection, "_repository_root", lambda: tmp_path)
    scope = {"deck_id": "tam", "branch": "main", "revision_id": "tam-r1", "draft_stamp": ""}
    with TestClient(create_app(folder)) as client:
        reply = client.get("/api/tam/protection", params=scope, headers={"X-Studio": "1"})
        assert reply.status_code == 503 and reply.json() == {"detail": "store_unavailable"}
    assert {item.name: item.read_bytes() for item in folder.iterdir()} == baseline


@pytest.mark.parametrize("sparse_legacy", (False, True))
def test_protection_leaves_empty_or_sparse_legacy_directory_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sparse_legacy: bool
) -> None:
    folder = tmp_path / "protection"
    folder.mkdir()
    if sparse_legacy:
        with closing(sqlite3.connect(folder / DATABASE_NAME)) as db, db:
            db.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.execute("INSERT INTO meta VALUES ('schema_version', '21')")
    baseline = {item.name: item.read_bytes() for item in folder.iterdir()}
    app = create_app(folder)
    scope = {"deck_id": "tam", "branch": "main", "revision_id": "tam-r1", "draft_stamp": ""}

    def cannot_prepare(*_args: object, **_kwargs: object) -> Never:
        raise AssertionError("the protection read must not open or prepare a writable store")

    with TestClient(app) as client:
        monkeypatch.setattr(StudioStore, "open", cannot_prepare)
        reply = client.get("/api/tam/protection", params=scope, headers={"X-Studio": "1"})
        assert reply.status_code == 503 and reply.json() == {"detail": "store_unavailable"}
    assert {item.name: item.read_bytes() for item in folder.iterdir()} == baseline

"""The reviewed public TAM captures against a disposable local catalog; no network."""

from __future__ import annotations

import json
import shutil
from contextlib import closing
from pathlib import Path
from typing import TypedDict
from uuid import UUID

import pytest

from commander_lab.studio import StudioStore, catalog, decks
from commander_lab.studio import tam_reference_admission as admission
from commander_lab.studio.tam_shortlist import VariantView

_TAM = "c92c7744-0c92-4a36-9ada-4ffca812009e"
_CAPTURE = (
    Path(__file__).resolve().parents[2]
    / "data/research/tam_evidence_20261211/tam_other_sources.json"
)


class _Claim(TypedDict):
    oracle_id: str
    canonical: str
    qty: int
    type_line: str
    color_identity: list[str]


def _claims() -> list[_Claim]:
    decks_ = json.loads(_CAPTURE.read_bytes())["other_sources"]["captured_decks"]
    (deck,) = [row for row in decks_ if row["id"] == "proxyscriptorium-b3"]
    claims: list[_Claim] = deck["validation"]["cards_validated"]
    return claims


def _local(tmp_path: Path, **changed: dict[str, object]) -> tuple[Path, VariantView]:
    """A later bulk file: the referenced cards plus one card the reference does not name.

    ``changed`` maps a canonical card name to replacement bulk fields; ``None`` drops it.
    """
    records: list[dict[str, object]] = []
    for index, claim in enumerate(_claims()):
        fields = changed.get(claim["canonical"], {})
        if fields is None:
            continue
        records.append(
            {
                "object": "card",
                "id": str(UUID(int=5000 + index)),
                "oracle_id": claim["oracle_id"],
                "name": claim["canonical"],
                "type_line": claim["type_line"],
                "color_identity": claim["color_identity"],
                "oracle_text": "",
                "legalities": {"commander": "legal"},
            }
            | fields
        )
    records.append(records[-1] | {"id": str(UUID(int=1)), "oracle_id": str(UUID(int=2))})
    records[-1]["name"] = "Printed After The Capture"
    bulk = tmp_path / "oracle-cards-2027-03-01.jsonl"
    bulk.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    folder = tmp_path / "data"
    with closing(StudioStore.open(folder)) as store:
        catalog.import_scryfall_oracle(store, bulk)
        revision = decks.create_revision(
            store,
            deck_id="tam-test",
            name="Tam",
            cards=[decks.RevisionCard(f"scryfall:{_TAM}", zone="commander")],
        )
    return folder, VariantView("tam-test", "main", revision, "")


def test_a_refreshed_catalog_keeps_the_reference_readable(tmp_path: Path) -> None:
    folder, scope = _local(tmp_path)
    before = (folder / "studio.sqlite3").read_bytes()
    view = admission.read_local(folder, scope)
    assert (folder / "studio.sqlite3").read_bytes() == before
    assert view["canonical_sha256"] == (
        "76bfb61cc47a706208461a8b45dd9442258e93af9fa47210a6985694e1361964"
    )
    assert (view["captured_on"], view["source_reported_bracket"]) == ("2026-12-11", 3)
    assert sum(row["quantity"] for row in view["rows"]) == 100 == len(view["rows"])
    assert (view["rows"][0]["zone"], view["rows"][0]["oracle_id"]) == ("commander", _TAM)
    assert {row["catalog"] for row in view["rows"]} == {"ok"}
    assert view["current_complete"] is False


def test_each_changed_referenced_card_is_reported_on_its_own_row(tmp_path: Path) -> None:
    names = [claim["canonical"] for claim in _claims()][1:6]
    folder, scope = _local(
        tmp_path,
        **{
            names[0]: {"legalities": {"commander": "banned"}},
            names[1]: {"name": "Renamed Card"},
            names[2]: {"type_line": "Artifact"},
            names[3]: {"color_identity": ["W", "U", "B"]},
            names[4]: None,
        },
    )
    rows = admission.read_local(folder, scope)["rows"]
    assert len(rows) == 100
    states = {row["name"]: row["catalog"] for row in rows if row["catalog"] != "ok"}
    assert states == {
        names[0]: "not_legal",
        names[1]: "changed",
        names[2]: "changed",
        names[3]: "changed",
        names[4]: "missing",
    }


@pytest.mark.parametrize("edited", [False, True])
def test_a_local_capture_override_is_read_only_with_reviewed_bytes(
    tmp_path: Path, edited: bool
) -> None:
    folder, scope = _local(tmp_path)
    override = folder / "tam-reference" / _CAPTURE.name
    override.parent.mkdir()
    shutil.copyfile(_CAPTURE, override)
    if not edited:
        assert len(admission.read_local(folder, scope)["rows"]) == 100
        return
    override.write_bytes(override.read_bytes() + b" ")
    with pytest.raises(admission.ReferenceRefused, match=r"^capture_hash_mismatch$"):
        admission.read_local(folder, scope)

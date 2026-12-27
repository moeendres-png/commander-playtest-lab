"""Unit tests for Chulane Rating v4.1 Studio loader, field builders, and JS boxV4 renderer (Refs #2108)."""

from __future__ import annotations

import json
import sqlite3
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.studio import (
    card_understanding,
    card_understanding_v4,
    number_contract,
    understanding_field_v4,
)

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _fake_store(cards: list[tuple[str, str | None, str, str]]) -> SimpleNamespace:
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE card (card_id TEXT PRIMARY KEY, oracle_id TEXT, oracle_name TEXT, type_line TEXT)"
    )
    conn.executemany("INSERT INTO card VALUES (?, ?, ?, ?)", cards)
    return SimpleNamespace(connection=conn)


def test_loader_reads_all_922_cards_and_meta() -> None:
    rows = card_understanding_v4.load()
    assert len(rows) == 922
    meta_path = card_understanding_v4.DATASET_PATH.with_suffix(".meta.json")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["n_cards"] == 922
    assert meta["version"] == "v4.1"
    assert meta["spread_floor"] == understanding_field_v4.SPREAD_FLOOR == 8
    assert meta["noise_gate"] == understanding_field_v4.NOISE_GATE == 10


def test_loader_fails_closed_on_missing_and_corrupt_files(tmp_path: Path) -> None:
    with pytest.raises(card_understanding.DatasetNotFoundError):
        card_understanding_v4.load(tmp_path / "missing.jsonl")

    bad_json = tmp_path / "bad.jsonl"
    bad_json.write_text("{not valid json\n", encoding="utf-8")
    with pytest.raises(card_understanding.UnderstandingDataError, match="line 1"):
        card_understanding_v4.load(bad_json)

    # Corrupt one field (off-grid H_hol) and wrong version
    first = json.loads(
        card_understanding_v4.DATASET_PATH.read_text(encoding="utf-8").splitlines()[0]
    )
    first_offgrid = dict(first, H_hol=63.0)
    with pytest.raises(card_understanding.UnderstandingDataError, match="H_hol"):
        card_understanding_v4.parse_row(first_offgrid)

    first_wrong_ver = dict(first, version="v3.0")
    with pytest.raises(card_understanding.UnderstandingDataError, match="version"):
        card_understanding_v4.parse_row(first_wrong_ver)

    # Duplicate oracle_id fails closed
    dup = tmp_path / "dup.jsonl"
    raw_line = json.dumps(first)
    dup.write_text(f"{raw_line}\n{raw_line}\n", encoding="utf-8")
    with pytest.raises(card_understanding.UnderstandingDataError, match="appears twice"):
        card_understanding_v4.load(dup)

    # Malformed optional Stage-2 JSON map fails closed
    bad_overlay = tmp_path / "overlay.json"
    bad_overlay.write_text('{"wrong": {}}', encoding="utf-8")
    with pytest.raises(card_understanding.UnderstandingDataError, match="cards"):
        card_understanding_v4.load_optional_json_map(bad_overlay, expected_key="cards")
    assert (
        card_understanding_v4.load_optional_json_map(tmp_path / "absent.json", expected_key="cards")
        is None
    )


def test_all_922_primary_and_risk_figures_pass_number_contract() -> None:
    rows = card_understanding_v4.load_cached()
    for oid, row in rows.items():
        cid = f"c-{oid[:8]}"
        pf = understanding_field_v4.primary_figure(cid, row)
        assert number_contract.check(pf) == []
        assert pf["klasse"] == number_contract.URTEIL
        assert pf["intervall"] is None
        rf = understanding_field_v4.risk_figure(cid, row)
        assert number_contract.check(rf) == []
        assert rf["klasse"] == number_contract.URTEIL


def test_pool_and_detail_contracts_and_commander_isolation() -> None:
    rows = card_understanding_v4.load_cached()
    by_name = {r["card"]: r for r in rows.values()}
    farewell = by_name["Farewell"]
    mantle = by_name["Spirit Mantle"]
    kelp = by_name["Tangletrove Kelp"]

    store = _fake_store(
        [
            ("c_fw", farewell["oracle_id"], "Farewell", "Sorcery"),
            ("c_sm", mantle["oracle_id"], "Spirit Mantle", "Enchantment — Aura"),
            ("c_tk", kelp["oracle_id"], "Tangletrove Kelp", "Creature — Plant Serpent"),
            ("c_un", "00000000-0000-0000-0000-000000000000", "Unrated Card", "Sorcery"),
        ]
    )

    # Non-Chulane commander gets None / anzeigen=False
    assert (
        understanding_field_v4.pool_understanding_v4(
            store,
            ["c_fw"],
            "Tam, Observant Sequencer // Deep Sight",  # type: ignore[arg-type]
        )
        is None
    )
    tam_detail = understanding_field_v4.card_detail_v4(
        store,
        "c_fw",
        "Tam, Observant Sequencer // Deep Sight",  # type: ignore[arg-type]
    )
    assert tam_detail["anzeigen"] is False

    # Wrong bracket returns verfuegbar=False
    b4 = understanding_field_v4.pool_understanding_v4(
        store,
        ["c_fw"],
        "Chulane, Teller of Tales",
        bracket="optimized",  # type: ignore[arg-type]
    )
    assert b4 is not None and b4["verfuegbar"] is False

    # Chulane Bracket 3 returns valid URTEIL figures + optional Stage-2 overlays
    ctx_overlay = {
        kelp["oracle_id"]: {
            "H_ctx_median": 55.0,
            "K3_ctx_median": 15.0,
            "delta_H_ctx_vs_standalone": 40.0,
            "depends_on_package": "strong_payoff",
            "n_passes": 3,
        }
    }
    bws_overlay = {
        farewell["oracle_id"]: {
            "bucket": "board_wipe",
            "rank": 1,
            "n_bucket": 2,
            "anchored_score": 65.0,
            "theta": 0.42,
        }
    }
    pool = understanding_field_v4.pool_understanding_v4(
        store,
        ["c_fw", "c_sm", "c_tk", "c_un"],
        "Chulane, Teller of Tales",
        dataset=rows,
        context_addon=ctx_overlay,
        bws_fits=bws_overlay,  # type: ignore[arg-type]
    )
    assert pool is not None and pool["verfuegbar"] is True
    expected_cohort = "Chulane, Teller of Tales · Bracket 3 · 4 Spieler (Annahme der Rater)"
    assert pool["kohorte"] == expected_cohort
    assert pool["n_bewertet"] == 3 and pool["n_gesamt"] == 4
    assert pool["klassen_zaehlung"]["n_board_wipes"] == 1  # type: ignore[index]
    assert pool["klassen_zaehlung"]["n_paket_abhaengig"] == 1  # type: ignore[index]
    assert "UNKNOWN" in str(pool["herkunft"]["panel_status"])  # type: ignore[index]

    # Single-card detail: Spirit Mantle shows keep_manual_flagged + R2/R3
    sm_det = understanding_field_v4.card_detail_v4(
        store,
        "c_sm",
        "Chulane, Teller of Tales",
        dataset=rows,
        context_addon=ctx_overlay,
        bws_fits=bws_overlay,  # type: ignore[arg-type]
    )
    assert sm_det["anzeigen"] is True and sm_det["bewertet"] is True
    assert sm_det["kohorte"] == expected_cohort
    assert sm_det["schiedslauf"]["review"]["decision"] == "keep_manual_flagged"  # type: ignore[index]
    assert sm_det["schiedslauf"]["review"]["flagged_raters"] == ["R2", "R3"]  # type: ignore[index]

    # Tangletrove Kelp carries paket_abhaengig AND Stage-2 overlay without mutating H_hol
    tk_det = understanding_field_v4.card_detail_v4(
        store,
        "c_tk",
        "Chulane, Teller of Tales",
        dataset=rows,
        context_addon=ctx_overlay,
        bws_fits=bws_overlay,  # type: ignore[arg-type]
    )
    assert tk_det["primaer"]["zahl"]["wert"] == 15.0  # type: ignore[index]
    assert tk_det["kontext"]["mode"] == "paket_abhaengig"  # type: ignore[index]
    assert tk_det["schicht2_kontext"]["H_ctx_median"] == 55.0  # type: ignore[index]

    # Unrated card stays unknown (never 0)
    un_det = understanding_field_v4.card_detail_v4(
        store,
        "c_un",
        "Chulane, Teller of Tales",
        dataset=rows,  # type: ignore[arg-type]
    )
    assert un_det["bewertet"] is False
    assert un_det["kohorte"] == expected_cohort
    assert un_det["primaer"] is None

    # Unknown card raises KeyError (404 at route)
    with pytest.raises(KeyError):
        understanding_field_v4.card_detail_v4(
            store,
            "does_not_exist",
            "Chulane, Teller of Tales",
            dataset=rows,  # type: ignore[arg-type]
        )


def test_js_box_v4_renders_and_hides_other_commander() -> None:
    rows = card_understanding_v4.load_cached()
    by_name = {r["card"]: r for r in rows.values()}
    mantle = by_name["Spirit Mantle"]
    store = _fake_store([("c_sm", mantle["oracle_id"], "Spirit Mantle", "Enchantment — Aura")])
    detail = understanding_field_v4.card_detail_v4(
        store,
        "c_sm",
        "Chulane, Teller of Tales",
        dataset=rows,
        context_addon={},
        bws_fits={},  # type: ignore[arg-type]
    )
    hidden = understanding_field_v4.card_detail_v4(
        store,
        "c_sm",
        "Other Commander",
        dataset=rows,  # type: ignore[arg-type]
    )
    script = f"""
const StudioZahl = require({json.dumps(str(STATIC / "zahl.js"))});
global.StudioZahl = StudioZahl;
global.StudioUI = {{
  num: (v, d = 0) => Number(v).toFixed(d).replace('.', ','),
  numFlex: (v, d = 1) => Number(v).toFixed(d).replace(/\\.0+$/, '').replace('.', ','),
  germanError: (e) => String(e),
}};
const KV = require({json.dumps(str(STATIC / "kartenverstaendnis.js"))});
const h = (tag, props = {{}}, ...kids) => ({{
  tag, props, kids: kids.flat(),
  append(...more) {{ this.kids.push(...more.flat()); }},
}});
const text = (n) => !n ? '' : typeof n === 'string' || typeof n === 'number' ? String(n) : (n.kids || []).map(text).join('');
const rendered = KV.boxV4(h, {json.dumps(detail, ensure_ascii=False)});
const hiddenNode = KV.boxV4(h, {json.dumps(hidden, ensure_ascii=False)});
console.log(JSON.stringify({{
  hasBox: typeof KV.box === 'function',
  hasBoxV4: typeof KV.boxV4 === 'function',
  hiddenIsNull: hiddenNode === null,
  text: text(rendered),
}}));
"""
    raw = subprocess.check_output(["node", "-e", script], text=True)
    out = json.loads(raw)
    assert out["hasBox"] is True and out["hasBoxV4"] is True
    assert out["hiddenIsNull"] is True
    rendered_text = out["text"]
    assert "Primärwert H_hol: 30" in rendered_text
    assert "N_risk 40" in rendered_text
    assert "keep_manual_flagged" in rendered_text
    assert "G_ref 13,05" in rendered_text
    assert "G_nodbl 24,75" in rendered_text
    assert "UNKNOWN" in rendered_text
    assert "unter 10 Punkten" in rendered_text

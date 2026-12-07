"""Unit tests for Stage-2 PRePair BWS, Bradley-Terry MLE, Context Add-On, and Owner Sheet (Refs #2108)."""

from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "analysis"))

import rating_v4_stage2_bws as bws  # noqa: E402

BWS_DIR = ROOT / "data" / "research" / "chulane_rubric_v4_20261204" / "stage2_slot_bws"
CTX_DIR = ROOT / "data" / "research" / "chulane_rubric_v4_20261204" / "stage2_context_addon"
OWNER_KEY = (
    ROOT
    / "data"
    / "research"
    / "chulane_rubric_v4_20261204"
    / "stage3_owner_kalibration_key_20261207.json"
)
SCORE_LEAK_KEYS = {
    "H_hol",
    "H_ref",
    "G_ref",
    "G_hol",
    "G_nodbl",
    "G_raw",
    "scores",
    "rater_scores",
    "band",
    "band_ref",
    "N_risk",
    "konsistenz_delta",
}


def test_build_bws_tuples_connectivity_and_balance() -> None:
    oids = [f"card-{i:02d}" for i in range(12)]
    tuples = bws.build_bws_tuples(oids, reps_per_card=4, seed=42, pass_id=1)
    assert len(tuples) == 12
    counts: collections.Counter[str] = collections.Counter()
    pos_counts: dict[str, collections.Counter[int]] = {o: collections.Counter() for o in oids}
    adj: dict[str, set[str]] = {o: set() for o in oids}
    for tup in tuples:
        assert len(tup) == 4
        assert len(set(tup)) == 4
        for pos, oid in enumerate(tup):
            counts[oid] += 1
            pos_counts[oid][pos] += 1
            for other in tup:
                if other != oid:
                    adj[oid].add(other)
    # Every card appears exactly 4 times across tuples
    assert all(counts[o] == 4 for o in oids)
    # No card is stuck in only one slot position
    assert all(len(pos_counts[o]) >= 2 for o in oids)
    # Comparison graph is fully connected
    visited = {oids[0]}
    queue = collections.deque([oids[0]])
    while queue:
        cur = queue.popleft()
        for nxt in adj[cur]:
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    assert visited == set(oids)

    # Edge case: 2-card bucket returns a single pair
    assert bws.build_bws_tuples(["a", "b"], reps_per_card=4, seed=42, pass_id=1) == [["a", "b"]]


def test_bws_to_pairs_and_bradley_terry_recovery() -> None:
    pairs = bws.bws_to_pairs(["a", "b", "c", "d"], best_oid="a", worst_oid="d")
    # 5 implied pairs: a>b, a>c, a>d, b>d, c>d
    assert len(pairs) == 5
    assert ("a", "b") in pairs
    assert ("a", "c") in pairs
    assert ("a", "d") in pairs
    assert ("b", "d") in pairs
    assert ("c", "d") in pairs

    # Synthetic strictly transitive ordering c0 > c1 > ... > c7
    oids = [f"c{i}" for i in range(8)]
    rank = {o: i for i, o in enumerate(oids)}
    all_pairs: list[tuple[str, str]] = []
    for pass_id in (1, 2):
        for tup in bws.build_bws_tuples(oids, reps_per_card=4, seed=99, pass_id=pass_id):
            best = min(tup, key=rank.__getitem__)
            worst = max(tup, key=rank.__getitem__)
            all_pairs.extend(bws.bws_to_pairs(tup, best, worst))
    theta = bws.fit_bradley_terry(oids, all_pairs, prior=0.25)
    recovered = sorted(oids, key=lambda o: -theta[o])
    assert recovered == oids

    ref = {o: 90.0 - 10.0 * i for i, o in enumerate(oids)}
    anchored = bws.anchor_theta_to_scale(theta, ref)
    assert all(0.0 <= v <= 100.0 for v in anchored.values())
    assert anchored["c0"] > anchored["c7"]


def test_validate_bws_and_context_files_fail_closed(tmp_path: Path) -> None:
    in_bws = tmp_path / "in_bws.jsonl"
    out_bws = tmp_path / "out_bws.jsonl"
    in_bws.write_text(
        json.dumps(
            {
                "tuple_id": "t1",
                "bucket": "removal",
                "pass": 1,
                "k": 4,
                "options": [
                    {"slot": 1, "oracle_id": "o1", "card": "A"},
                    {"slot": 2, "oracle_id": "o2", "card": "B"},
                    {"slot": 3, "oracle_id": "o3", "card": "C"},
                    {"slot": 4, "oracle_id": "o4", "card": "D"},
                ],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    out_bws.write_text(
        json.dumps(
            {
                "tuple_id": "t1",
                "best_oracle_id": "o1",
                "worst_oracle_id": "o4",
                "tie_top": False,
                "tie_bottom": False,
                "why": "One-mana instant exile beats three-mana sorcery destruction.",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert bws.validate_bws_file(in_bws, out_bws) == []

    # Reject identical best/worst
    out_bad = tmp_path / "out_bad.jsonl"
    out_bad.write_text(
        json.dumps(
            {
                "tuple_id": "t1",
                "best_oracle_id": "o1",
                "worst_oracle_id": "o1",
                "tie_top": False,
                "tie_bottom": False,
                "why": "Same card chosen twice.",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert bws.validate_bws_file(in_bws, out_bad)

    # Reject EDHREC leak in rationale
    out_leak = tmp_path / "out_leak.jsonl"
    out_leak.write_text(
        json.dumps(
            {
                "tuple_id": "t1",
                "best_oracle_id": "o1",
                "worst_oracle_id": "o4",
                "tie_top": False,
                "tie_bottom": False,
                "why": "Higher EDHREC play rate makes A better.",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert bws.validate_bws_file(in_bws, out_leak)

    # Context add-on validator: valid vs off-grid H_ctx
    in_ctx = tmp_path / "in_ctx.jsonl"
    out_ctx = tmp_path / "out_ctx.jsonl"
    in_ctx.write_text(
        json.dumps({"oracle_id": "o1", "card": "Tangletrove Kelp"}) + "\n", encoding="utf-8"
    )
    out_ctx.write_text(
        json.dumps(
            {
                "oracle_id": "o1",
                "H_ctx": 65,
                "K3_ctx": 20,
                "depends_on_package": "strong_payoff",
                "confidence": "medium",
                "reason_ctx": "Turns repeatable Clues into 6/6 attackers once the Clue engine is online.",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert bws.validate_context_file(in_ctx, out_ctx) == []

    out_ctx_bad = tmp_path / "out_ctx_bad.jsonl"
    out_ctx_bad.write_text(
        json.dumps(
            {
                "oracle_id": "o1",
                "H_ctx": 63,
                "K3_ctx": 20,
                "depends_on_package": "strong_payoff",
                "confidence": "medium",
                "reason_ctx": "Off-grid value.",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert bws.validate_context_file(in_ctx, out_ctx_bad)


def test_frozen_stage2_inputs_and_owner_key_blindness() -> None:
    bm = json.loads((BWS_DIR / "manifest_bws.json").read_text(encoding="utf-8"))
    assert bm["n_shortlist"] == 178
    assert len(bm["buckets"]) == 12

    in_files = sorted((BWS_DIR / "inputs").glob("bws_input_*.jsonl"))
    assert len(in_files) == 24
    for fp in in_files:
        txt = fp.read_text(encoding="utf-8")
        assert not re.search(r"\b(?:G_ref|G_hol|H_hol|H_ref|G_nodbl)\b", txt), fp.name
        for ln in txt.splitlines():
            obj = json.loads(ln)
            assert not (SCORE_LEAK_KEYS & set(obj.keys()))
            for opt in obj["options"]:
                assert not (SCORE_LEAK_KEYS & set(opt.keys()))

    cm = json.loads((CTX_DIR / "manifest_context.json").read_text(encoding="utf-8"))
    assert cm["n_cards"] >= 20
    ctx_in = CTX_DIR / cm["input_file"]
    for ln in ctx_in.read_text(encoding="utf-8").splitlines():
        obj = json.loads(ln)
        assert not (SCORE_LEAK_KEYS & set(obj.keys()))

    key = json.loads(OWNER_KEY.read_text(encoding="utf-8"))
    assert len(key["cards"]) == 36
    assert len(key["pairs"]) == 24

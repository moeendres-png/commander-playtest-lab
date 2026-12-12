"""Synthetic V2 run builder for tests (no real ratings, no real key).

Builds a complete, gate-passing small-contract run on disk so negative tests
can mutate exactly one aspect and observe exactly the expected failure.
"""
import json
import pathlib
import sys
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "validator"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "validator"))
from freeze_v2 import create_manifest  # noqa: E402
from v2core import digest_obj, sha256_bytes  # noqa: E402
from validate_v2 import raw_score, round5  # noqa: E402

GUIDE = "Guide: rate K1 base effect, K2 real cost, K4 without commander, K3 deck lever."
ORACLE = "Whenever you cast a creature spell, draw a card, then you may put a land onto the battlefield."
FACT_TEXT = "A spell with a target that has become illegal does not resolve; other targets are checked on resolution."
MODEL_IDS = {"tam": "TAM-FUNCTION-B3-4P-V2", "chulane": "CHULANE-LANDVALUE-B3-6TO8P-V2"}
RATERS = [
    {"rater_id": "rater-a", "model_name": "Claude Example", "model_version": "1.0",
     "family": "Anthropic", "family_evidence": "provider documentation",
     "effort": "high"},
    {"rater_id": "rater-b", "model_name": "GPT Example", "model_version": "2.0",
     "family": "OpenAI", "family_evidence": "provider documentation",
     "effort": "high"},
    {"rater_id": "rater-c", "model_name": "Gemini Example", "model_version": "3.0",
     "family": "Google", "family_evidence": "provider documentation",
     "effort": "high"},
]
CONTRACT = {
    "schema": "EVALUATION_CONTRACT_V2", "decks": ["tam", "chulane"],
    "raters_per_deck": 3, "pilot_n": 6, "retest_n": 3,
    "min_complete_triads": 6, "icc_min": 0.80, "median_abs_max": 10,
    "ge15_fraction_max": 0.20, "retest_median_max": 5, "retest_within10_min": 3,
    "pair_directed_accuracy_min": 0.80, "pair_tie_accuracy_min": 0.80,
    "min_directed_pairs": 4, "min_tie_pairs": 2, "min_families": 2,
    "retest_min_gap_hours": 24, "sensitivity_band_change_max": 0.20,
    "sensitivity_jump_max": 0.10, "allow_undetermined_controls": False,
    "model_ids": MODEL_IDS,
}
MECH_SPEC = {
    "target": {"type": "enum", "values": ["creature", "player", "any_target"]},
    "timing": {"type": "enum", "values": ["on_cast", "on_resolution", "upkeep"]},
    "amount": {"type": "int", "min": 0, "max": 10},
    "cost": {"type": "cost"},
    "conditions": {"type": "condition_codes",
                   "values": ["target_legal", "cost_paid", "zone_ok"]},
}
MECH_EXPECTED = {
    "M01": {"target": "creature", "timing": "on_resolution", "amount": 2,
            "cost": "{2}{R}", "conditions": ["target_legal"]},
    "M02": {"target": "any_target", "timing": "on_cast", "amount": 0,
            "cost": "{G}", "conditions": ["cost_paid", "zone_ok"]},
    "M03": {"target": "player", "timing": "upkeep", "amount": 1,
            "cost": "{1}{U}", "conditions": []},
}
EDGE_SPEC = {"draws": {"type": "int", "min": 0, "max": 20},
             "triggers": {"type": "bool"}}
EDGE_EXPECTED = {"E01": {"6": {"draws": 5, "triggers": True},
                         "8": {"draws": 7, "triggers": True}},
                 "E02": {"6": {"draws": 0, "triggers": False},
                         "8": {"draws": 0, "triggers": False}}}
PAIR_EXPECTED = {"P01": "L", "P02": "R", "P03": "L", "P04": "R",
                 "P05": "TIE", "P06": "TIE", "P07": "OPEN"}


def _source(source_id, kind, oracle_id, fact_id, fields, face_id="front"):
    src = {"source_id": source_id, "kind": kind, "oracle_id": oracle_id,
           "fact_id": fact_id, "authority": "synthetic test fixture",
           "faces": [{"face_id": face_id, "fields": fields}]}
    src["source_sha256"] = digest_obj(src)
    return src


def _sources(deck, card_ids):
    sources = [
        _source(f"{deck}-commander", "commander",
                str(uuid.UUID(int=999)), None,
                {"oracle_text": ORACLE, "name": "Synthetic Commander"}),
        _source(f"{deck}-guide", "guide", None, None, {"text": GUIDE},
                face_id="main"),
        _source(f"{deck}-fact-targets", "rule_fact", None, "RF-TARGETS",
                {"text": FACT_TEXT}, face_id="main"),
    ]
    for i, oid in enumerate(card_ids):
        sources.append(_source(
            f"{deck}-card-{i}", "card", oid, None,
            {"oracle_text": ORACLE, "mana_cost": "{2}{G}",
             "type_line": "Creature — Elf Druid", "name": f"Synthetic {i}"}))
    return sources


def _claim(deck, idx=0):
    return [{"claim_id": "c1", "text": "Draw trigger on creature cast.",
             "evidence": {"source_id": f"{deck}-card-{idx}", "face_id": "front",
                          "field": "oracle_text",
                          "span": "Whenever you cast a creature spell, draw a card"}}]


def _packet(deck, kind, sources, cards=None, tasks=None):
    packet = {"schema": "COMMANDER_BLIND_PACKET_V2",
              "packet_id": f"{deck}-{kind}-v2", "deck": deck,
              "model_id": MODEL_IDS[deck], "packet_kind": kind,
              "oracle_source_date": "2026-12-12T00:00:00Z",
              "guide": GUIDE, "guide_sha256": sha256_bytes(GUIDE.encode()),
              "sources": sources}
    if cards is not None:
        packet["cards"] = cards
    if tasks is not None:
        packet["tasks"] = tasks
    return packet


def _rating_row(deck, oid, digest, idx, k1):
    comp = {"K1": k1, "K2": 50, "K3": 0, "K4": 50}
    score = round5(raw_score(deck, comp))
    return {"model_id": MODEL_IDS[deck], "oracle_id": oid,
            "oracle_digest": digest, "status": "RATED",
            "primary_role": "advantage", "secondary_role": None,
            "reason": "Synthetic rating row for toolchain tests.",
            "notes": {k: f"{k} note" for k in ("K1", "K2", "K3", "K4")},
            "claims": _claim(deck, idx), "confidence": "high",
            "uncertainty": "", "components": comp, "holistic": score,
            "risk": None if deck == "tam" else
                    {"severity": "low", "reason": "Synthetic risk note."},
            "table_sensitivity": None if deck == "tam" else
                    {"six": "Synthetic six-player note.",
                     "eight": "Synthetic eight-player note."}}


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n"
                            for r in rows), encoding="utf-8")


def load_json(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def load_jsonl(path):
    return [json.loads(line) for line in
            pathlib.Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def build_run(root):
    """Create a complete valid run under root/run plus root/freeze."""
    root = pathlib.Path(root)
    run_dir = root / "run"
    key = {"schema": "REFERENCE_KEY_V2", "decks": {}}
    run = {"schema": "RATING_RUN_V2", "run_id": "synthetic-run-1",
           "contract": dict(CONTRACT), "key": None, "raters": {},
           "adjudication": {}}
    times = {"pilot": ("2026-12-12T10:00:00Z", "2026-12-12T11:00:00Z"),
             "pairs": ("2026-12-12T12:00:00Z", "2026-12-12T12:30:00Z"),
             "mechanics": ("2026-12-12T13:00:00Z", "2026-12-12T13:30:00Z"),
             "edges": ("2026-12-12T14:00:00Z", "2026-12-12T14:30:00Z"),
             "retest": ("2026-12-14T10:00:00Z", "2026-12-14T10:30:00Z")}
    for deck in ("tam", "chulane"):
        base = 1000 if deck == "tam" else 2000
        card_ids = [str(uuid.UUID(int=base + i)) for i in range(6)]
        cards = []
        for i, oid in enumerate(card_ids):
            facts = {"oracle_id": oid, "name": f"Synthetic {i}",
                     "oracle_text": ORACLE, "mana_cost": "{2}{G}",
                     "type_line": "Creature \u2014 Elf Druid"}
            cards.append({"oracle_id": oid, "oracle_digest": digest_obj(facts),
                          "facts": facts})
        sources = _sources(deck, card_ids)
        packets = {
            "pilot": _packet(deck, "pilot", sources, cards=cards),
            # Retest packet carries only its own card sources (plus
            # commander/guide/fact): extra card sources would leak other
            # cards' oracle text into the blind packet.
            "retest": _packet(deck, "retest",
                              [src for src in sources
                               if src["kind"] != "card"
                               or src["oracle_id"] in
                               {c["oracle_id"] for c in cards[:3]}],
                              cards=cards[:3]),
            "pairs": _packet(deck, "pairs", sources, tasks=[
                {"task_id": f"{deck}-{t}", "question": f"Pair {t}: which is stronger?"}
                for t in PAIR_EXPECTED]),
            "mechanics": _packet(deck, "mechanics", sources, tasks=[
                {"task_id": f"{deck}-{t}", "question": f"Mechanic {t}?",
                 "answer_spec": MECH_SPEC} for t in MECH_EXPECTED]),
        }
        if deck == "chulane":
            packets["edges"] = _packet(deck, "edges", sources, tasks=[
                {"task_id": f"{deck}-{t}", "question": f"Edge {t}?",
                 "contexts": [6, 8], "answer_spec": EDGE_SPEC}
                for t in EDGE_EXPECTED])
        packet_files = {}
        for tag, packet in packets.items():
            rel = f"packets/{deck}-{tag}.json"
            write_json(run_dir / rel, packet)
            packet_files[tag] = (rel, sha256_bytes((run_dir / rel).read_bytes()))
        key["decks"][deck] = {
            "pairs": {f"{deck}-{t}": {
                "expected": exp, "strict_dominance": exp in ("L", "R"),
                "a_side": {r["rater_id"]: ("L" if (i + j) % 2 == 0 else "R")
                           for j, r in enumerate(RATERS)}}
                for i, (t, exp) in enumerate(PAIR_EXPECTED.items())},
            "mechanics": {f"{deck}-{t}": {"expected": v}
                          for t, v in MECH_EXPECTED.items()},
            "edges": {f"{deck}-{t}": {"expected": v}
                      for t, v in EDGE_EXPECTED.items()} if deck == "chulane" else {},
        }
        k1_base = [20, 35, 50, 65, 80, 45]
        run["raters"][deck] = []
        for j, rater in enumerate(RATERS):
            rid = rater["rater_id"]
            outputs, labels, details = {}, {}, {}
            pilot_rows = [_rating_row(deck, oid, cards[i]["oracle_digest"], i,
                                      k1_base[i] + (5 if j == 1 and i % 2 else 0))
                          for i, oid in enumerate(card_ids)]
            retest_rows = [_rating_row(deck, oid, cards[i]["oracle_digest"], i,
                                       k1_base[i] + (5 if j == 1 and i % 2 else 0))
                           for i, oid in enumerate(card_ids[:3])]
            pair_rows = []
            for t, exp in PAIR_EXPECTED.items():
                a_side = key["decks"][deck]["pairs"][f"{deck}-{t}"]["a_side"][rid]
                choice = "TIE" if exp in ("TIE", "OPEN") else \
                    ("A" if exp == a_side else "B")
                pair_rows.append({"task_id": f"{deck}-{t}", "choice": choice,
                                  "reason": "Synthetic pair reasoning.",
                                  "claims": _claim(deck, 0)})
            mech_rows = [{"task_id": f"{deck}-{t}", "status": "ANSWER",
                          "answer": json.loads(json.dumps(v)),
                          "reason": "Synthetic mechanic reasoning.",
                          "claims": [{"claim_id": "c1", "text": "Target rule.",
                                      "evidence": {"fact_id": "RF-TARGETS",
                                                   "span": "A spell with a target that has become illegal"}}]}
                         for t, v in MECH_EXPECTED.items()]
            rows_by_tag = {"pilot": pilot_rows, "retest": retest_rows,
                           "pairs": pair_rows, "mechanics": mech_rows}
            if deck == "chulane":
                rows_by_tag["edges"] = [
                    {"task_id": f"{deck}-{t}", "status": "ANSWER",
                     "answers": json.loads(json.dumps(v)),
                     "reason": "Synthetic edge reasoning.",
                     "claims": _claim(deck, 0)}
                    for t, v in EDGE_EXPECTED.items()]
            for tag, rows in rows_by_tag.items():
                rel = f"raw/{deck}-{rid}-{tag}.jsonl"
                write_jsonl(run_dir / rel, rows)
                outputs[tag] = {
                    "file": rel,
                    "sha256": sha256_bytes((run_dir / rel).read_bytes()),
                    "packet_file": packet_files[tag][0],
                    "packet_sha256": packet_files[tag][1],
                    "session_id": f"session-{deck}-{rid}-{tag}",
                    "started_utc": times[tag][0], "ended_utc": times[tag][1]}
                ids = [r.get("oracle_id") or r.get("task_id") for r in rows]
                labels[tag] = {i: "PASS" for i in ids}
                details[tag] = {i: {"reason": "Synthetic semantic check.",
                                    "sources": ["RF-TARGETS"],
                                    "material_claims_checked": 1} for i in ids}
            audit = {"reviewer": "independent-reviewer",
                     "bound_output_sha256": {t: o["sha256"]
                                             for t, o in outputs.items()},
                     "labels": labels, "details": details}
            audit_rel = f"audit/{deck}-{rid}.json"
            write_json(run_dir / audit_rel, audit)
            run["raters"][deck].append({
                **rater, "isolation_attested": True,
                "independence_attested": True, "outputs": outputs,
                "semantic_audit": {
                    "file": audit_rel,
                    "sha256": sha256_bytes((run_dir / audit_rel).read_bytes())}})
    write_json(run_dir / "key.json", key)
    run["key"] = {"file": "key.json",
                  "sha256": sha256_bytes((run_dir / "key.json").read_bytes())}
    write_json(run_dir / "run.json", run)
    freeze_root = root / "freeze"
    freeze_root.mkdir(parents=True, exist_ok=True)
    (freeze_root / "contract.txt").write_text("synthetic frozen contract\n",
                                              encoding="utf-8")
    manifest = create_manifest(freeze_root)
    write_json(freeze_root / "freeze-manifest.json", manifest)
    return {"root": root, "run_dir": run_dir, "freeze_root": freeze_root,
            "freeze_sha256": sha256_bytes(
                (freeze_root / "freeze-manifest.json").read_bytes())}


def refresh_bindings(run_dir):
    """Recompute file hashes + audit bindings after a deliberate mutation,
    so a negative test isolates the intended failure, not a hash mismatch."""
    run_dir = pathlib.Path(run_dir)
    run = load_json(run_dir / "run.json")
    if (run_dir / run["key"]["file"]).exists():
        run["key"]["sha256"] = sha256_bytes(
            (run_dir / run["key"]["file"]).read_bytes())
    for deck, raters in run["raters"].items():
        for rater in raters:
            for tag, entry in rater["outputs"].items():
                entry["sha256"] = sha256_bytes((run_dir / entry["file"]).read_bytes())
                entry["packet_sha256"] = sha256_bytes(
                    (run_dir / entry["packet_file"]).read_bytes())
            audit_path = run_dir / rater["semantic_audit"]["file"]
            audit = load_json(audit_path)
            audit["bound_output_sha256"] = {
                t: o["sha256"] for t, o in rater["outputs"].items()}
            write_json(audit_path, audit)
            rater["semantic_audit"]["sha256"] = sha256_bytes(audit_path.read_bytes())
    write_json(run_dir / "run.json", run)
    return run

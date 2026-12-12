#!/usr/bin/env python3
"""Portable adversarial reproduction for Vollaudit findings F01-F14.

Synthetic fixtures only: no real cards, no scores, no seed, no draw.
Run from anywhere:  python3 repro_adversarial.py
Exit 0 = every probe rejected (fixed), exit 1 = at least one unexpected
acceptance (vulnerable), exit 2 = positive control broken.
"""
import copy
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "validator"))

import freeze_pipeline as f  # noqa: E402
import evaluate_v2 as e  # noqa: E402
from v2core import digest_obj  # noqa: E402

out = []


def record(name, expected, actual, accepted):
    out.append({"test": name, "expected": expected, "actual": actual,
                "unexpected_acceptance": bool(accepted)})


def chk(name, mutate=None):
    p, r, en = f._synthetic_packet()
    if mutate:
        mutate(p, r, en)
    try:
        err = f.strict_rating_issues(p, r, en)
        record(name, "reject", err, not err)
    except Exception as ex:  # crash is not a structured rejection
        record(name, "structured reject", f"{type(ex).__name__}: {ex}", True)


# Positive control: the unmutated synthetic packet must validate clean.
p, r, en = f._synthetic_packet()
control = f.strict_rating_issues(p, r, en)
record("CONTROL_valid_synthetic_packet", "accept (no errors)", control,
       bool(control))


def bad_source(p, r, en):
    src = next(s for s in p["sources"] if s["source_id"] == "tam-card-0")
    src["faces"][0]["fields"]["oracle_text"] = \
        "Whenever you cast a creature spell, draw ten cards."
    src["source_sha256"] = digest_obj(
        {k: v for k, v in src.items() if k != "source_sha256"})
    r[0]["claims"][0]["text"] = "Draw ten cards."
    r[0]["claims"][0]["evidence"]["span"] = "draw ten cards"
    _rebind_packet_hash(p, en)


def _rebind_packet_hash(p, en):
    # Attacker recomputes every self-referential hash they control.
    if "packet_sha256" in en:
        en["packet_sha256"] = digest_obj(p)


chk("F01_source_vs_facts_divergence", bad_source)


def mismatched_fact_id(p, r, en):
    p["cards"][0]["facts"]["oracle_id"] = p["cards"][1]["oracle_id"]
    p["cards"][0]["oracle_digest"] = digest_obj(p["cards"][0]["facts"])
    r[0]["oracle_digest"] = p["cards"][0]["oracle_digest"]
    _rebind_packet_hash(p, en)


chk("F02_inner_fact_oracle_id_mismatch", mismatched_fact_id)


def leak(p, r, en):
    p["cards"][0]["facts"]["previous_score"] = 95
    p["cards"][0]["oracle_digest"] = digest_obj(p["cards"][0]["facts"])
    r[0]["oracle_digest"] = p["cards"][0]["oracle_digest"]
    _rebind_packet_hash(p, en)


chk("F03_forbidden_fact_score_leak", leak)
chk("F04_missing_packet_hash", lambda p, r, en: en.pop("packet_sha256", None))
chk("F05_wrong_packet_hash",
    lambda p, r, en: en.update(packet_sha256="0" * 64))
chk("F06_wrong_stage_and_session",
    lambda p, r, en: en.update(stage="not_a_stage", session_key="foreign"))

# F07: 57 keys stay, kind falsified and n_items=0.
pl = f.session_plan()
pl[0]["kind"] = "pairs"
pl[0]["n_items"] = 0
try:
    res = f.verify_session_plan(pl)
    record("F07_session_plan_wrong_kind_size", "reject", res, True)
except Exception as x:
    record("F07_session_plan_wrong_kind_size", "reject", str(x), False)

# F08/F09: empty G_hol / null reason+uncertainty with fake ID.
for name, rows, ids in [
        ("F08_empty_ghol", [], []),
        ("F09_null_ghol_reason",
         [{"oracle_id": "fake", "holistic": None, "primary_role": "advantage",
           "reason": None, "confidence": "low", "uncertainty": None}],
         ["fake"])]:
    errors = f.validate_ghol_rows(rows, ids, "tam")
    record(name, "reject", errors, not errors)

# F10: invented attestation, empty expected/answer_spec, garbage a_side.
t = f._synthetic_tasks()
t["attested_by"] = "invented"
t["attestation_sha256"] = "not-a-hash"
t["decks"]["tam"]["preflight_mechanics"][0].update(expected={}, answer_spec={})
t["decks"]["tam"]["preflight_pairs"][0]["a_side"] = {s: "garbage" for s in "ABC"}
err = f.validate_tasks_key(t)
record("F10_fake_attestation_empty_vectors_invalid_side", "reject", err, not err)

# F11: same task_id across preflight/pilot.
t = f._synthetic_tasks()
t["decks"]["tam"]["pilot_mechanics"][0]["task_id"] = \
    t["decks"]["tam"]["preflight_mechanics"][0]["task_id"]
err = f.validate_tasks_key(t)
record("F11_duplicate_task_across_stage", "reject", err, not err)

# F12: registry duplicates, invalid ID, string bools, hidden previous_score.
reg = []
for d in f.DECKS:
    for s in f.STRATA:
        for _i in range(15):
            reg.append({"deck": d, "oracle_id": "invalid-repeated-id",
                        "stratum": s, "eligible": "false",
                        "wave_exposed": "false", "exclusion_reason": None,
                        "previous_score": 99})
x = f.registry_recount(reg)
record("F12_invalid_registry_duplicates_types_leak", "reject", x,
       not x["errors"] and all(z["stratum_minimum_15_met"]
                               for z in x["decks"].values()))

# F13/F14: invented families / provider-model conflict.
x = f.family_count([("invented-family-a", "unrecognized"),
                    ("invented-family-b", "unrecognized")])
record("F13_invented_family_counts", "0", x, x != 0)
x = e.normalize_family("OpenAI", "Claude X")
record("F14_conflicting_family_model", "reject or unknown (None)", x,
       x is not None)

print(json.dumps(out, ensure_ascii=False, indent=2))
bad = [o for o in out if o["unexpected_acceptance"]
       and not o["test"].startswith("CONTROL")]
control_bad = [o for o in out if o["test"].startswith("CONTROL")
               and o["unexpected_acceptance"]]
print(f"SUMMARY probes={len(out)} unexpected_acceptances={len(bad)} "
      f"control_broken={len(control_bad)}")
if control_bad:
    sys.exit(2)
sys.exit(1 if bad else 0)

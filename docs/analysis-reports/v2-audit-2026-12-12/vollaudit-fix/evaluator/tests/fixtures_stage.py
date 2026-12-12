"""Synthetische Fixtures in voller eingefrorener Vertragsgröße.
Keine echten Karten/Scores/Seeds; IDs sind UUID-artig synthetisch."""
import hashlib, json, pathlib, sys, uuid
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "validator"))
from v2core import digest_obj, sha256_bytes  # noqa
from validate_v2 import raw_score, round5  # noqa
from draw_guard import DRAW_BLOCKERS, EXPECTED_VERDICT, build_evidence_manifest  # noqa
from datetime import datetime, timezone

GUIDE = "Guide: rate K1 base effect, K2 real cost, K4 without commander, K3 deck lever."
ORACLE = "Whenever you cast a creature spell, draw a card, then you may put a land onto the battlefield."
FACT = "A spell with a target that has become illegal does not resolve; other targets are checked on resolution."
MODEL_IDS = {"tam": "TAM-FUNCTION-B3-4P-V2", "chulane": "CHULANE-LANDVALUE-B3-6TO8P-V2"}
RATERS = [("rater-a", "A", "Anthropic", "Claude Synthetic"),
          ("rater-b", "B", "OpenAI", "GPT Synthetic"),
          ("rater-c", "C", "Google", "Gemini Synthetic")]
MECH_SPEC = {"target": {"type": "enum", "values": ["creature", "player", "any_target"]},
             "amount": {"type": "int", "min": 0, "max": 10}}
EDGE_SPEC = {"draws": {"type": "int", "min": 0, "max": 20},
             "triggers": {"type": "bool"}}

def _src(sid, kind, oid, fid, fields, face="front"):
    s = {"source_id": sid, "kind": kind, "oracle_id": oid, "fact_id": fid,
         "authority": "synthetic fixture",
         "faces": [{"face_id": face, "fields": fields}]}
    s["source_sha256"] = digest_obj(s); return s

def _sources(deck, ids):
    out = [_src(f"{deck}-commander", "commander", str(uuid.UUID(int=999)), None,
                {"oracle_text": ORACLE, "name": "Synthetic Commander"}),
           _src(f"{deck}-guide", "guide", None, None, {"text": GUIDE}, "main"),
           _src(f"{deck}-fact", "rule_fact", None, "RF-TARGETS",
                {"text": FACT}, "main")]
    for i, oid in enumerate(ids):
        out.append(_src(f"{deck}-card-{i}", "card", oid, None,
                        {"oracle_text": ORACLE, "mana_cost": "{2}{G}",
                         "type_line": "Creature — Elf Druid",
                         "name": f"Synthetic {i}"}))
    return out

def _claim(deck, idx=0):
    return [{"claim_id": "c1", "text": "Draw trigger on creature cast.",
             "evidence": {"source_id": f"{deck}-card-{idx}", "face_id": "front",
                          "field": "oracle_text",
                          "span": "Whenever you cast a creature spell, draw a card"}}]

def _packet(deck, kind, sources, cards=None, tasks=None):
    p = {"schema": "COMMANDER_BLIND_PACKET_V2", "packet_id": f"{deck}-{kind}-syn",
         "deck": deck, "model_id": MODEL_IDS[deck], "packet_kind": kind,
         "oracle_source_date": "2026-12-12T00:00:00Z", "guide": GUIDE,
         "guide_sha256": sha256_bytes(GUIDE.encode()), "sources": sources}
    if cards is not None: p["cards"] = cards
    if tasks is not None: p["tasks"] = tasks
    return p

def _row(deck, oid, digest, idx, k1):
    comp = {"K1": k1, "K2": 50, "K3": 0, "K4": 50}
    return {"model_id": MODEL_IDS[deck], "oracle_id": oid,
            "oracle_digest": digest, "status": "RATED",
            "primary_role": "advantage", "secondary_role": None,
            "reason": "Synthetic rating row.",
            "notes": {k: f"{k} note" for k in ("K1", "K2", "K3", "K4")},
            "claims": _claim(deck, idx), "confidence": "high",
            "uncertainty": "", "components": comp,
            "holistic": round5(raw_score(deck, comp)),
            "risk": None if deck == "tam" else
                    {"severity": "low", "reason": "Synthetic risk."},
            "table_sensitivity": None if deck == "tam" else
                    {"six": "Synthetic six.", "eight": "Synthetic eight."}}

def write_json(p, o):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o, indent=2) + "\n")
def write_jsonl(p, rows):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))

def build_run(root, stage):
    """Vollständiger synthetischer Run der Stage; Freeze = Paket-Root."""
    root = pathlib.Path(root); run_dir = root / "run"
    pilot = stage == "pilot"
    n_cards = 48 if pilot else 12
    n_mech = 12 if pilot else 6
    pair_exp = (["L", "R"] * 6 + ["TIE"] * 6 + ["OPEN"] * 6) if pilot else \
               (["L", "R", "L", "R", "TIE", "TIE", "OPEN", "OPEN"])
    key = {"schema": "REFERENCE_KEY_V2", "decks": {}}
    contract_sha = sha256_bytes(
        (ROOT / "contract/05-evaluation-contract.frozen.json").read_bytes())
    run = {"schema": "RATING_RUN_V2_STAGE", "run_id": f"synthetic-{stage}",
           "stage": stage,
           "contract_ref": {"file": "contract/05-evaluation-contract.frozen.json",
                            "sha256": contract_sha},
           "key": None, "decks": {}}
    times = {"cards": ("2026-12-12T10:00:00Z", "2026-12-12T11:00:00Z"),
             "mechanics": ("2026-12-12T12:00:00Z", "2026-12-12T12:30:00Z"),
             "pairs": ("2026-12-12T13:00:00Z", "2026-12-12T13:30:00Z"),
             "edges": ("2026-12-12T14:00:00Z", "2026-12-12T14:30:00Z"),
             "ghol": ("2026-12-12T15:00:00Z", "2026-12-12T15:30:00Z"),
             "retest": ("2026-12-14T10:00:00Z", "2026-12-14T10:30:00Z")}
    for deck in ("tam", "chulane"):
        base = 10000 if deck == "tam" else 20000
        pilot_ids = [str(uuid.UUID(int=base + i)) for i in range(n_cards)]
        anchor_ids = [str(uuid.UUID(int=base + 500 + i)) for i in range(12)] \
            if pilot else []
        all_ids = pilot_ids + anchor_ids
        cards = []
        for i, oid in enumerate(all_ids):
            facts = {"oracle_id": oid, "name": f"Synthetic {i}",
                     "oracle_text": ORACLE}
            cards.append({"oracle_id": oid, "oracle_digest": digest_obj(facts),
                          "facts": facts})
        dig = {c["oracle_id"]: c["oracle_digest"] for c in cards}
        idx = {oid: i for i, oid in enumerate(all_ids)}
        sources = _sources(deck, all_ids)
        mech_ids = [f"{deck}-M{i:02d}" for i in range(n_mech)]
        mech_exp = {t: {"target": "creature", "amount": i % 5}
                    for i, t in enumerate(mech_ids)}
        pair_ids = [f"{deck}-P{i:02d}" for i in range(len(pair_exp))]
        edge_ids = [f"{deck}-E{i:02d}" for i in range(12)] \
            if pilot and deck == "chulane" else []
        edge_exp = {t: {"6": {"draws": 5, "triggers": True},
                        "8": {"draws": 7, "triggers": True}} for t in edge_ids}
        packets = {
            "cards": _packet(deck, "pilot", sources, cards=cards),
            "mechanics": _packet(deck, "mechanics", sources, tasks=[
                {"task_id": t, "question": f"Mechanic {t}?",
                 "answer_spec": MECH_SPEC} for t in mech_ids]),
            "pairs": _packet(deck, "pairs", sources, tasks=[
                {"task_id": t, "question": f"Pair {t}?"} for t in pair_ids]),
        }
        if pilot:
            packets["retest"] = _packet(deck, "retest", sources,
                                        cards=cards[:12])
        if edge_ids:
            packets["edges"] = _packet(deck, "edges", sources, tasks=[
                {"task_id": t, "question": f"Edge {t}?", "contexts": [6, 8],
                 "answer_spec": EDGE_SPEC} for t in edge_ids])
        packet_files = {}
        for tag, pkt in packets.items():
            rel = f"packets/{deck}-{tag}.json"
            write_json(run_dir / rel, pkt)
            packet_files[tag] = (rel, sha256_bytes((run_dir / rel).read_bytes()))
        ghol_ids = pilot_ids[:24] if pilot else pilot_ids[:6]
        ghol_packet = {"schema": "GHOL_PACKET_V1", "deck": deck,
                       "oracle_ids": ghol_ids}
        grel = f"packets/{deck}-ghol.json"; write_json(run_dir / grel, ghol_packet)
        packet_files["ghol"] = (grel, sha256_bytes((run_dir / grel).read_bytes()))
        key["decks"][deck] = {
            "mechanics": {t: {"expected": v} for t, v in mech_exp.items()},
            "edges": {t: {"expected": v} for t, v in edge_exp.items()},
            "pairs": {t: {"expected": e, "strict_dominance": e in ("L", "R"),
                          "a_side": {r[0]: "L" for r in RATERS}}
                      for t, e in zip(pair_ids, pair_exp)}}
        drec = {"raters": []}
        if pilot:
            anchors = {"deck": deck, "anchors": [
                {"oracle_id": oid, "label": "weak" if i < 6 else "strong",
                 "criteria_codes": ["SYN-CRIT"], "selector": "selector-1",
                 "checker": "checker-1",
                 "timestamp_utc": "2026-12-12T09:00:00Z"}
                for i, oid in enumerate(anchor_ids)]}
            arel = f"anchors/{deck}.json"; write_json(run_dir / arel, anchors)
            drec["anchors"] = {"file": arel,
                               "sha256": sha256_bytes((run_dir / arel).read_bytes())}
        for j, (rid, slot, fam, model) in enumerate(RATERS):
            def k1(i):
                if i >= n_cards:  # Anker: weak niedrig, strong hoch
                    return 20 if i - n_cards < 6 else 90
                return 25 + ((i * 7) % 55 // 5) * 5
            rows_by_tag = {
                "cards": [_row(deck, oid, dig[oid], idx[oid], k1(idx[oid]))
                          for oid in all_ids],
                "mechanics": [{"task_id": t, "status": "ANSWER",
                               "answer": dict(v), "reason": "Synthetic.",
                               "claims": [{"claim_id": "c1", "text": "Rule.",
                                   "evidence": {"fact_id": "RF-TARGETS",
                                       "span": "A spell with a target that has become illegal"}}]}
                              for t, v in mech_exp.items()],
                "pairs": [{"task_id": t,
                           "choice": "TIE" if e in ("TIE", "OPEN") else
                                     ("A" if e == "L" else "B"),
                           "reason": "Synthetic.", "claims": _claim(deck, 0)}
                          for t, e in zip(pair_ids, pair_exp)],
                "ghol": [{"oracle_id": oid, "holistic": 50,
                          "primary_role": "advantage", "reason": "Synthetic.",
                          "confidence": "high", "uncertainty": ""}
                         for oid in ghol_ids],
            }
            if pilot:
                rows_by_tag["retest"] = [
                    _row(deck, oid, dig[oid], idx[oid], k1(idx[oid]))
                    for oid in pilot_ids[:12]]
            if edge_ids:
                rows_by_tag["edges"] = [
                    {"task_id": t, "status": "ANSWER",
                     "answers": json.loads(json.dumps(v)),
                     "reason": "Synthetic.", "claims": _claim(deck, 0)}
                    for t, v in edge_exp.items()]
            outputs, labels = {}, {}
            for tag, rows in rows_by_tag.items():
                rel = f"raw/{deck}-{rid}-{tag}.jsonl"
                write_jsonl(run_dir / rel, rows)
                outputs[tag] = {"file": rel,
                    "sha256": sha256_bytes((run_dir / rel).read_bytes()),
                    "packet_file": packet_files[tag][0],
                    "packet_sha256": packet_files[tag][1],
                    "session_id": f"session-{deck}-{rid}-{tag}",
                    "started_utc": times[tag][0], "ended_utc": times[tag][1]}
                labels[tag] = {(r.get("oracle_id") or r.get("task_id")): "PASS"
                               for r in rows}
            audit = {"reviewer": "independent-reviewer",
                     "bound_output_sha256": {t: o["sha256"]
                                             for t, o in outputs.items()},
                     "labels": labels}
            arel = f"audit/{deck}-{rid}.json"; write_json(run_dir / arel, audit)
            drec["raters"].append({
                "rater_id": rid, "slot": slot, "family": fam,
                "model_name": model, "family_evidence": "provider documentation",
                "outputs": outputs,
                "semantic_audit": {"file": arel,
                    "sha256": sha256_bytes((run_dir / arel).read_bytes())}})
        run["decks"][deck] = drec
    write_json(run_dir / "key.json", key)
    run["key"] = {"file": "key.json",
                  "sha256": sha256_bytes((run_dir / "key.json").read_bytes())}
    write_json(run_dir / "run.json", run)
    return run_dir

def refresh(run_dir):
    """Hashes/Bindings nach gezielter Mutation neu setzen (Isolation)."""
    run_dir = pathlib.Path(run_dir)
    run = json.loads((run_dir / "run.json").read_text())
    run["key"]["sha256"] = sha256_bytes((run_dir / run["key"]["file"]).read_bytes())
    for deck, drec in run["decks"].items():
        if "anchors" in drec:
            drec["anchors"]["sha256"] = sha256_bytes(
                (run_dir / drec["anchors"]["file"]).read_bytes())
        for rater in drec["raters"]:
            for entry in rater["outputs"].values():
                entry["sha256"] = sha256_bytes((run_dir / entry["file"]).read_bytes())
                entry["packet_sha256"] = sha256_bytes(
                    (run_dir / entry["packet_file"]).read_bytes())
            ap = run_dir / rater["semantic_audit"]["file"]
            audit = json.loads(ap.read_text())
            audit["bound_output_sha256"] = {t: o["sha256"]
                                            for t, o in rater["outputs"].items()}
            write_json(ap, audit)
            rater["semantic_audit"]["sha256"] = sha256_bytes(ap.read_bytes())
    write_json(run_dir / "run.json", run)
    return run

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)

def build_evidence(root, freeze_manifest_path, subject_map=None):
    """6 formal gültige Receipts + Subjektdateien (nur Temp-Tests).
    subject_map: blocker -> bytes der Subjektdatei (Default: eigener Text;
    für Komponenten-Bindung echte Komponenten-Bytes übergeben)."""
    root = pathlib.Path(root); root.mkdir(parents=True, exist_ok=True)
    freeze_sha = sha256_bytes(pathlib.Path(freeze_manifest_path).read_bytes())
    issuers = {"owner_pilot_fresh_acceptance": "owner-1",
               "tasks_attested": "attestor-1",
               "registry_recount_hashed": "registry-1",
               "anchor_criteria_hashed": "anchor-1",
               "external_audit_phase_a_pass": "auditor-1",
               "freeze_manifest_sha_recorded_externally": "recorder-1"}
    details_extra = {
        "owner_pilot_fresh_acceptance": {"scope": "pilot-fresh diagnostic only",
            "production_release": False, "calibration_claim": False},
        "tasks_attested": {"task_counts": {"mechanics": 36, "pairs": 64, "edges": 12}},
        "registry_recount_hashed": {"pool_counts": {"tam": 1601, "chulane": 6281}},
        "anchor_criteria_hashed": {},
        "external_audit_phase_a_pass": {"phase": "A", "auditor": "auditor-1"},
        "freeze_manifest_sha_recorded_externally": {
            "external_location": "external record 2026-12-12",
            "recorded_sha256": freeze_sha},
    }
    hash_key = {"tasks_attested": "tasks_sha256",
                "registry_recount_hashed": "registry_sha256",
                "anchor_criteria_hashed": "anchor_criteria_sha256",
                "external_audit_phase_a_pass": "report_sha256"}
    paths = {}
    for blocker in DRAW_BLOCKERS:
        subj_rel = f"subjects/{blocker}.bin"
        data = (subject_map or {}).get(blocker,
                                       f"subject-bytes-{blocker}".encode())
        (root / subj_rel).parent.mkdir(parents=True, exist_ok=True)
        (root / subj_rel).write_bytes(data)
        details = dict(details_extra[blocker])
        details["subject_path"] = subj_rel
        details["subject_sha256"] = sha256_bytes(data)
        if blocker in hash_key:
            details[hash_key[blocker]] = sha256_bytes(data)
        doc = {"schema": "DRAW_EVIDENCE_V1", "blocker": blocker,
               "verdict": EXPECTED_VERDICT[blocker],
               "freeze_manifest_sha256": freeze_sha,
               "issued_at": "2026-12-12T10:00:00Z",
               "issuer": issuers[blocker], "details": details}
        rel = f"evidence/{blocker}.json"; write_json(root / rel, doc)
        paths[blocker] = rel
    manifest = build_evidence_manifest(
        root, freeze_manifest_path, paths,
        created_at=datetime(2026, 12, 12, 11, 0, tzinfo=timezone.utc))
    mpath = root / "evidence-manifest.json"; write_json(mpath, manifest)
    return mpath

def synthetic_pool(per_stratum=30, anchors_per_label=10):
    rows = []
    for deck in ("tam", "chulane"):
        for stratum in ("land", "typical", "complex", "other"):
            for i in range(per_stratum):
                rows.append({"oracle_id": f"SYN-{deck}-{stratum}-{i:03d}",
                             "deck": deck, "stratum": stratum,
                             "eligible": True, "anchor_label": None})
        for label in ("weak", "strong"):
            for i in range(anchors_per_label):
                rows.append({"oracle_id": f"SYN-{deck}-x{label[0]}{i:03d}",
                             "deck": deck, "stratum": "other",
                             "eligible": True, "anchor_label": label})
    return {"synthetic": True, "rows": rows}

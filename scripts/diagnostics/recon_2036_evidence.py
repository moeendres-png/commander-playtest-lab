"""Recompute the #2036 report numbers from committed logs; standard library only.

Set RECON_2036_MEASUREMENT_REPO to a clean checkout of the measurement source
lock. RECON_2036_SUMMARY_OUT can direct the generated JSON outside the repo.
"""

from __future__ import annotations

import hashlib
import json
import os
import statistics
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROOT = Path(
    os.environ.get(
        "RECON_2036_ARTIFACTS",
        str(REPO_ROOT / "docs" / "analysis-reports" / "evidence" / "lookahead_2036_20261130"),
    )
)
REPO = Path(os.environ["RECON_2036_MEASUREMENT_REPO"])
EXPECTED_SOURCE_LOCK = "270df3300b19c9bd6c274b043436ef3d7819085a"


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def json_lines(name: str) -> list[dict]:
    return [
        json.loads(line)
        for line in read_text(ROOT / name).splitlines()
        if line.lstrip().startswith("{")
    ]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(REPO), *args], text=True).strip()


source_lock = git("rev-parse", "HEAD")
if source_lock != EXPECTED_SOURCE_LOCK:
    raise RuntimeError(f"unexpected measurement HEAD: {source_lock}")
tracked_status = git("status", "--porcelain=v1")
if tracked_status:
    raise RuntimeError("measurement worktree is dirty")

run_specs = (
    (
        "shared_base_four_turn_w1",
        "s1-diagnostic-v4.stdout.log",
        "s1-game-seed7-one-search-worker1-shared-base.json",
    ),
    (
        "all_private_four_turn_w1",
        "s1-all-private-worker1.stdout.log",
        "s1-game-seed7-one-search-worker1-all-private.json",
    ),
    (
        "all_private_one_ply_w1",
        "s1-one-ply-worker1.stdout.log",
        "s1-one-ply-seed7-one-search-worker1-all-private.json",
    ),
    (
        "all_private_one_ply_w3",
        "s1-one-ply-worker3.stdout.log",
        "s1-one-ply-seed7-one-search-worker3-all-private.json",
    ),
)

runs: dict[str, object] = {}
for name, log_name, result_name in run_specs:
    records = json_lines(log_name)
    plays = [row for row in records if "summary" in row]
    games = [row for row in plays if row["summary"].get("ended") == "game_over"]
    rollouts = [row for row in plays if row["summary"].get("ended") != "game_over"]
    result = json.loads(read_text(ROOT / result_name))[0]
    walls = [row["wall_s"] for row in rollouts]
    runs[name] = {
        "log": log_name,
        "result": result_name,
        "game_walls_s": [row["wall_s"] for row in games],
        "rollout_count": len(rollouts),
        "rollout_outcomes": {
            outcome: sum(row["summary"].get("ended") == outcome for row in rollouts)
            for outcome in sorted({row["summary"].get("ended") for row in rollouts})
        },
        "rollout_decisions": [row["summary"].get("decisions") for row in rollouts],
        "rollout_walls_s": walls,
        "rollout_wall_sum_s": round(sum(walls), 3),
        "rollout_wall_median_s": statistics.median(walls),
        "public_error_codes": sorted(
            {
                row.get("error_code")
                for row in records
                if row.get("diagnostic") == "runner_error" and row.get("error_code")
            }
        ),
        "stats": result["stats"],
        "rule": result["rule"],
        "search": result["search"],
    }
    if name == "all_private_one_ply_w3":
        base_wall = games[0]["wall_s"]
        search_wall = games[-1]["wall_s"]
        runs[name]["runtime_factor_one_search"] = search_wall / base_wall

bridge_jar_sha256 = sha256(REPO / "engine-bridge/target/xmage-engine-bridge-0.1.0-SNAPSHOT.jar")
recorded_bridge_sha256 = read_text(ROOT / "current-bridge-jar-sha256.txt").strip()
if bridge_jar_sha256 != recorded_bridge_sha256:
    raise RuntimeError("bridge JAR digest differs from the recorded measurement digest")

raw_source_names = sorted(
    {item for spec in run_specs for item in spec[1:]}
    | {
        "s1-determinism-seed7.json",
        "s1-search-seed7-sample1.json",
        "s1-private-isolation.log",
    }
)
source_sha256 = {name: sha256(ROOT / name) for name in raw_source_names}
source_sha256["recon_2036_diagnose_s1_game.py"] = sha256(ROOT / "recon_2036_diagnose_s1_game.py")
source_sha256["spike_s1_lookahead_at_1180.py"] = sha256(ROOT / "spike_s1_lookahead_at_1180.py")
portable_source_sha256 = {
    "scripts/spike_s1_lookahead.py": sha256(REPO_ROOT / "scripts" / "spike_s1_lookahead.py"),
    "scripts/diagnostics/recon_2036_diagnose_s1_game.py": sha256(
        REPO_ROOT / "scripts" / "diagnostics" / "recon_2036_diagnose_s1_game.py"
    ),
}
summary = {
    "source_lock": source_lock,
    "source_tree": git("rev-parse", "HEAD^{tree}"),
    "tracked_status": tracked_status,
    "engine_pin": json.loads(
        (REPO_ROOT / "config" / "rules_engines.json").read_text(encoding="utf-8")
    )["primary_engine"]["commit"],
    "bridge_jar_sha256": bridge_jar_sha256,
    "runs": runs,
    "determinism": json.loads(read_text(ROOT / "s1-determinism-seed7.json")),
    "serial_prefix_200": json.loads(read_text(ROOT / "s1-search-seed7-sample1.json")),
    "source_sha256": source_sha256,
    "portable_source_sha256": portable_source_sha256,
}
out = Path(os.environ.get("RECON_2036_SUMMARY_OUT", str(ROOT / "recomputed_summary.json")))
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(json.dumps(summary, indent=2, ensure_ascii=False))
print(f"evidence_summary={out}")
print(f"evidence_summary_sha256={sha256(out)}")

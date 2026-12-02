"""Recon-only wrapper for #2036: log each S1 rollout outcome, including errors.

The optional one-ply mode stops at the next published decision of any seat after
the candidate answer. It is not a four-round or four-ply search.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "spike_s1_lookahead.py"
spec = importlib.util.spec_from_file_location("s1_2036", SCRIPT)
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

if os.environ.get("RECON_2036_ONE_PLY") == "1":

    class ImmediatePolicy(module.SteeredPolicy):
        def decide(self, decision):
            if self.branch_index is not None and self.index > self.branch_index:
                self.last_state = decision.get("pilot_state")
                self.stopped = True
                raise module.StopRollout
            return super().decide(decision)

    module.SteeredPolicy = ImmediatePolicy

print(
    json.dumps(
        {
            "configuration": "recon_2036",
            "all_private": os.environ.get("RECON_2036_ALL_PRIVATE") == "1",
            "rollout_horizon": (
                "next_published_decision"
                if os.environ.get("RECON_2036_ONE_PLY") == "1"
                else "four_turns"
            ),
            "workers": int(os.environ.get("RECON_2036_WORKERS", "1")),
        },
        sort_keys=True,
    ),
    flush=True,
)

original_play = module.play
original_run = module._SteeredRunner.run


def logging_run(self, *args, **kwargs):
    try:
        return original_run(self, *args, **kwargs)
    except Exception as error:
        # runner.run() has already applied the repository's public error redactor.
        print(
            json.dumps(
                {
                    "diagnostic": "runner_error",
                    "error_type": type(error).__name__,
                    "public_error": str(error),
                    "error_code": getattr(error, "code", None),
                },
                sort_keys=True,
            ),
            flush=True,
        )
        raise


module._SteeredRunner.run = logging_run


def logging_play(*args, **kwargs):
    if os.environ.get("RECON_2036_ALL_PRIVATE") == "1":
        kwargs["private"] = True
    summary, wall = original_play(*args, **kwargs)
    print(
        json.dumps(
            {
                "private": bool(kwargs.get("private", False)),
                "summary": summary,
                "wall_s": round(wall, 3),
            },
            sort_keys=True,
        ),
        flush=True,
    )
    return summary, wall


module.play = logging_play
output = Path(
    os.environ.get(
        "RECON_2036_OUT",
        str(REPO_ROOT / "artifacts" / "lookahead_2036" / "s1-game-seed7-one-search-worker1.json"),
    )
)
output.parent.mkdir(parents=True, exist_ok=True)
sys.argv = [
    str(SCRIPT),
    "game",
    "--seeds",
    "7",
    "--max-searches",
    "1",
    "--margin",
    "0.5",
    "--workers",
    os.environ.get("RECON_2036_WORKERS", "1"),
    "--out",
    str(output),
]
module.main()

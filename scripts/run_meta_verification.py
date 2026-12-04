from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from commander_lab.meta_qualification import run_meta_verification, surefire_testcase_passed

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TAPE = Path("qualification/ws218-semantic-replay-tape-v1/tapes/ws218-tape-4p.json")
DEFAULT_SUREFIRE_REPORT = Path(
    "engine-bridge/target/surefire-reports/"
    "TEST-org.commanderlab.xmage.XmageFullGameHiddenInformationTest.xml"
)
HIDDEN_CLASS = "org.commanderlab.xmage.XmageFullGameHiddenInformationTest"
HIDDEN_TEST = "qualificationOracleKillsInjectedOpponentPrivateIdentity"
DEFAULT_OUTPUT = Path("artifacts/meta-verification/META_VERIFICATION_RESULT.json")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tape", type=Path, default=DEFAULT_TAPE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--runtime-hidden-killed",
        action="store_true",
        help=(
            "Credit MQ-HIDDEN-001 only when the Maven surefire report shows the live XMage "
            "detector test ran and passed; without that evidence the run fails closed."
        ),
    )
    parser.add_argument("--surefire-report", type=Path, default=DEFAULT_SUREFIRE_REPORT)
    args = parser.parse_args()

    tape_path = args.tape if args.tape.is_absolute() else ROOT / args.tape
    output_path = args.output if args.output.is_absolute() else ROOT / args.output
    tape = json.loads(tape_path.read_text())
    source_tape = str(tape_path.relative_to(ROOT))
    runtime_kills: set[str] = set()
    if args.runtime_hidden_killed:
        report_path = args.surefire_report
        report_path = report_path if report_path.is_absolute() else ROOT / report_path
        if not surefire_testcase_passed(report_path, classname=HIDDEN_CLASS, test_name=HIDDEN_TEST):
            print(
                f"MQ-HIDDEN-001 not credited: no passing {HIDDEN_TEST} in {report_path} (NOT_RUN)",
                file=sys.stderr,
            )
            return 4
        runtime_kills.add("MQ-HIDDEN-001")
    report = run_meta_verification(
        tape,
        source_tape=source_tape,
        runtime_kills=runtime_kills,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")

    if report["survived"] != 0:
        return 2
    if report["killed"] != report["attempted"]:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

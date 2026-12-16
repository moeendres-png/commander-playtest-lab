r"""Initialize XMage's card database before a Studio identity comparison.

Use a new directory outside the disposable --work folder. From the repository root:

    BASE=$(mktemp -d) &&
    RUNTIME="$BASE/engine" &&
    python scripts/prepare_studio_card_repository.py --jar "$JAR" --runtime "$RUNTIME" &&
    ENGINE_RUNTIME_DIRECTORY="$RUNTIME" python scripts/check_studio_series_identity.py \
        --jar "$JAR" --work "$BASE/comparison" --seeds 1 --workers 1 --games-per-jvm 1

Use the same verified bridge for both commands. Report preparation time separately.
PREPARED confirms database creation only. It grants no gameplay or qualification credit.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from commander_lab.engine.rules.full_game import (  # noqa: E402
    XMAGE_CARD_REPOSITORY_FILE,
    ensure_shared_card_repository,
)
from commander_lab.engine.rules.project import load_rules_deck_snapshot  # noqa: E402
from commander_lab.studio.play import _with_hash  # noqa: E402


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument(
        "--runtime", type=Path, required=True, help="new directory under an existing parent"
    )
    args = parser.parse_args(argv)
    if not args.jar.is_file():
        print("Bridge JAR missing. No preparation attempted.", file=sys.stderr)
        return 2
    started = time.monotonic()
    try:
        runtime = args.runtime.absolute()
        runtime.mkdir(mode=0o700)
        command = ("java", "-Xmx3g", "-jar", str(args.jar.resolve(strict=True)), "full-game")
        deck = load_rules_deck_snapshot(ROOT / "data/decks/deckbau/chulane_current.json")
        created = ensure_shared_card_repository(command, deck=_with_hash(deck), cwd=runtime)
        database = runtime / "db" / XMAGE_CARD_REPOSITORY_FILE
        if not created or not database.is_file() or not database.stat().st_size:
            print("No new card database. Stop before comparison.", file=sys.stderr)
            return 1
    except FileExistsError:
        print("Use a new runtime directory. Existing data cannot be reused.", file=sys.stderr)
        return 2
    except (OSError, RuntimeError, ValueError) as error:
        print(
            f"Preparation failed ({type(error).__name__}). Stop before comparison.", file=sys.stderr
        )
        return 1
    print(f"PREPARED in {time.monotonic() - started:.2f} seconds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

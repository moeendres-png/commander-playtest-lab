"""Playgroup Wave-1 Commander statistics validator & reference exporter (#1556)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

FORBIDDEN_FIELDS = frozenset(
    {
        "email",
        "username",
        "user_name",
        "user_id",
        "player_name",
        "price",
        "eur",
        "usd",
        "tix",
        "average_salt_rating",
        "average_fun_rating",
        "top_decks",
    }
)
COHORT_NAME = "playgroup_bewertete_sitze"
LICENSE_NAME = "CC BY 4.0"
MIN_USABLE_GAMES = 30


def _to_int(value: object) -> int:
    if value is None or value == "":
        return 0
    return int(str(value).strip())


def _to_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    return float(str(value).strip())


def validate_and_normalize_rows(
    raw_rows: Sequence[Mapping[str, object]],
    *,
    source_name: str,
) -> dict[str, object]:
    """Validate Playgroup Wave-1 rows and produce a cohort-tagged reference summary."""
    seen_ids: set[int] = set()
    usable: list[dict[str, object]] = []
    defective_ids: list[int] = []
    placeholder_ids: list[int] = []
    chulane_row: dict[str, object] | None = None

    for row in raw_rows:
        bad_keys = sorted(k for k in row if str(k).lower() in FORBIDDEN_FIELDS)
        if bad_keys:
            raise ValueError(f"forbidden personal/price fields present: {bad_keys}")

        cid = _to_int(row.get("commander_id") if "commander_id" in row else row.get("id"))
        if cid in seen_ids:
            raise ValueError(f"duplicate commander_id: {cid}")
        seen_ids.add(cid)

        url = str(row.get("playgroup_url") or "").strip()
        if not url:
            raise ValueError(f"missing CC BY 4.0 playgroup_url for commander_id={cid}")

        name = str(row.get("commander_name") or row.get("name") or "").strip()
        games = _to_int(
            row.get("games_count") if "games_count" in row else row.get("rated_seats_played")
        )
        wins = _to_int(row.get("games_won") if "games_won" in row else row.get("rated_seats_won"))
        is_placeholder = cid < 0
        wins_exceed_games = wins > games
        if is_placeholder:
            placeholder_ids.append(cid)
        elif wins_exceed_games:
            defective_ids.append(cid)

        normalized = {
            "commander_id": cid,
            "commander_name": name,
            "playgroup_url": url,
            "games_count": games,
            "games_won": wins,
            "win_rate_pct": _to_float(row.get("win_rate")),
            "average_wins_by_turn": _to_float(row.get("average_wins_by_turn")),
            "usable": (not is_placeholder)
            and (not wins_exceed_games)
            and games >= MIN_USABLE_GAMES,
        }
        if cid == 2143 or "chulane" in name.lower():
            chulane_row = normalized
        if normalized["usable"]:
            usable.append(normalized)

    return {
        "schema_version": "playgroup-wave1-ref-1",
        "source": source_name,
        "cohort": COHORT_NAME,
        "license": LICENSE_NAME,
        "total_rows": len(raw_rows),
        "usable_rows": len(usable),
        "defective_wins_gt_games": len(defective_ids),
        "placeholder_rows": len(placeholder_ids),
        "chulane": chulane_row,
        "commanders": usable,
    }


def load_rows(input_path: Path) -> list[dict[str, object]]:
    """Load Playgroup Wave-1 rows from CSV or JSONL."""
    if input_path.suffix.lower() == ".jsonl":
        rows: list[dict[str, object]] = []
        for line in input_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped:
                rows.append(dict(json.loads(stripped)))
        return rows
    with input_path.open("r", encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def export_reference(input_path: Path, output_path: Path) -> dict[str, object]:
    """Validate input_path and write deterministic JSON reference + SHA-256 to output_path."""
    rows = load_rows(input_path)
    summary = validate_and_normalize_rows(rows, source_name=input_path.name)
    encoded = json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(encoded, encoding="utf-8")
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return {
        "status": "PASS",
        "total_rows": summary["total_rows"],
        "usable_rows": summary["usable_rows"],
        "sha256": digest,
        "output_path": str(output_path),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for #1556 Playgroup Wave-1 validation/reference export."""
    parser = argparse.ArgumentParser(
        description="Validate & export Playgroup Wave-1 stats (#1556)."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/research/deckbuilder_1655/playgroup_commander_stats.csv"),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(list(argv) if argv is not None else None)
    result = export_reference(args.input, args.output)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

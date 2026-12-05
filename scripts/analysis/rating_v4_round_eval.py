#!/usr/bin/env python3
"""Evaluate an adjustment round of the v4 pilot with the unchanged evaluator (Nachtrag 2, Refs #2108).

``rating_v4_eval.py`` pins the manifests of the first pilot (round ``r0``) and is registered by its
SHA-256: it is not edited. An adjustment round has its own manifests (``"runde": "r1"``) and its own pins,
which the Freeze PR of that round writes into ``ROUND_PINNED_MANIFEST_SHA256`` below. This wrapper
checks that the manifests belong to the round named on the command line and then runs the evaluator
with exactly those pins; every gate, threshold and formula is the evaluator's. The evaluator's own SHA-256
stays in the result file (``skript_sha256``).

Usage: the commands and arguments of ``rating_v4_eval.py`` (hits, pilot, guard-arm, guard-check), with
``--round r1`` in front::

  python3 scripts/analysis/rating_v4_round_eval.py --round r1 pilot --manifest ... (as the evaluator)

Round ``r0`` runs the evaluator with its own pins, unchanged.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rating_v4_eval as ev

ROUNDS = ("r0", "r1", "r2")
# phase -> SHA-256 of the manifest, per adjustment round; written by the round's Freeze PR.
ROUND_PINNED_MANIFEST_SHA256: dict[str, dict[str, str]] = {
    "r1": {
        "pilot_a": "826fe2781defdcc04616d3a1119aa9fd4590f68eee31292567db4fd0e8c997b0",
        "pilot_b": "846d1cd233343cbfaa5b4bd9bb10f74f6604a732ef7351edc0857041b0e3697b",
    },
    "r2": {},
}
MANIFEST_OPTIONS = ("--manifest", "--manifest-b")


def manifest_round(path: Path) -> str:
    """The round a manifest declares (no ``runde`` key means the first pilot, ``r0``)."""
    try:
        man = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ev.RefusedError(f"manifest unreadable: {exc}") from exc
    return str(man.get("runde", "r0")) if isinstance(man, dict) else "r0"


def option_values(rest: Sequence[str], names: Sequence[str]) -> list[Path]:
    out: list[Path] = []
    for i, token in enumerate(rest):
        for name in names:
            if token == name and i + 1 < len(rest):
                out.append(Path(rest[i + 1]))
            elif token.startswith(name + "="):
                out.append(Path(token.split("=", 1)[1]))
    return out


def fm2_note(path: Path) -> str | None:
    """A reminder when a manifest holds no card of the failure-mode class FM2 (its class is used up in
    the first pilot): the evaluator's FM gate counts only the units that exist, so it cannot say so."""
    try:
        man = json.loads(path.read_text(encoding="utf-8"))
        used = {o for ch in man["chargen"] for o in ch["karten"]}
        n = sum(1 for o in used if man["karten"][o].get("schicht") == "FM2")
    except (OSError, KeyError, TypeError, json.JSONDecodeError):
        return None
    if n:
        return None
    return (
        f"Hinweis: das Manifest {path.name} enthaelt keine Karte der Schicht FM2: der Fehlermodus FM2 "
        "ist in dieser Runde nicht geprueft (UNBEKANNT); das FM-Gate des Auswerteskripts zaehlt nur die "
        "vorhandenen Einheiten und darf im Bericht nicht als FM2-Pruefung gelesen werden."
    )


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--round", dest="runde", default="r0", choices=ROUNDS)
    args, rest = ap.parse_known_args(list(argv) if argv is not None else None)
    manifests = option_values(rest, MANIFEST_OPTIONS)
    try:
        for path in manifests:
            found = manifest_round(path)
            if found != args.runde:
                raise ev.RefusedError(
                    f"manifest {path.name} belongs to round {found}, the command says {args.runde}"
                )
    except ev.RefusedError as exc:
        print(f"VERWEIGERT: {exc}", file=sys.stderr)
        return 2
    if args.runde == "r0":
        code = ev.main(rest)
    else:
        round_pins = dict(ROUND_PINNED_MANIFEST_SHA256.get(args.runde, {}))
        clash = sorted(set(round_pins.values()) & set(ev.PINNED_MANIFEST_SHA256.values()))
        if clash:
            print(
                f"VERWEIGERT: round {args.runde} pins {clash} are pins of the first pilot",
                file=sys.stderr,
            )
            return 2
        saved = dict(ev.PINNED_MANIFEST_SHA256)
        ev.PINNED_MANIFEST_SHA256.clear()
        ev.PINNED_MANIFEST_SHA256.update(round_pins)
        try:
            code = ev.main(rest)
        finally:
            ev.PINNED_MANIFEST_SHA256.clear()
            ev.PINNED_MANIFEST_SHA256.update(saved)
    for path in manifests:
        note = fm2_note(path)
        if note:
            print(note)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

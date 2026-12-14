"""Research-only snapshot hygiene (#2248, #2254); not a deck-plan or rating decision.

Each call receives every observation for ONE source/commander snapshot, including
mismatched and out-of-scope brackets. A resolved row is not a verified archetype.
No ledger, import, scrape, score or production dependency.

A date-only archived EDHREC observation is unverified, never zero usage. A future
separate frozen-cohort policy could allow a single immutable attested observation
under a reviewed source contract, never as latest UTC; conflicting observations
would quarantine that identity. No such exception is enabled here.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from itertools import combinations

from scripts.analysis.option_a_evidence import COMMANDER as CHULANE_NAME
from scripts.analysis.option_a_evidence import rows as extract_deck_rows

TAM_NAME = "Tam, the Possibility"
BRACKET_ORDER = ("B4", "B5", "B3")
MIN_LIFT_AB = 2
MIN_BELEGT_N = 20


def _validate_100_card_oracle_deck(
    cards: list[dict],
    commander_name: str,
    unique_name: dict[str, str],
    oracle_by_id: dict[str, dict],
) -> tuple[Counter[str] | None, set[str], str | None]:
    """Strictly require 100% Oracle-ID resolution, exact 100 cards, commander==1, and singleton rules."""
    if not cards:
        return None, set(), "rejected_incomplete"
    oid_counts: Counter[str] = Counter()
    names: set[str] = set()
    cmdr_qty = 0
    for c in cards:
        qty = c.get("quantity")
        name = c.get("name")
        if type(qty) is not int or qty <= 0 or not isinstance(name, str) or not name.strip():
            return None, set(), "rejected_malformed"
        oid = unique_name.get(name)
        if not oid or oid not in oracle_by_id:
            return None, set(), "rejected_unresolved_oracle"
        oid_counts[oid] += qty
        names.add(name)
        if name == commander_name:
            cmdr_qty += qty
    if sum(oid_counts.values()) != 100 or cmdr_qty != 1:
        return None, set(), "rejected_incomplete"
    for oid, qty in oid_counts.items():
        if qty > 1:
            card = oracle_by_id[oid]
            tline = card.get("type_line") or ""
            otext = card.get("oracle_text") or ""
            cname = card.get("name") or ""
            if not tline.startswith("Basic ") and (
                f"A deck can have any number of cards named {cname}." not in otext
            ):
                return None, set(), "rejected_singleton_violation"
    return oid_counts, names, None


def _parse_strict_tz_timestamp(val: object) -> datetime | None:
    """Conservative ISO subset: reject naive times, lossy precision and overflow."""
    if not isinstance(val, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",
        val.strip(),
    ):
        return None
    try:
        return datetime.fromisoformat(val.strip()).astimezone(UTC)
    except (ValueError, OverflowError):
        return None


def resolve_source_identities_across_snapshot(
    candidates: list[dict],
) -> tuple[dict[str, list[dict]], dict[str, int], list[dict]]:
    """One source, every bracket. Never discard an unusable observation before resolution.

    An unordered revision quarantines its entire ID. A dated rejection acts as a tombstone
    unless strictly superseded. Equal UTC latest rows must agree on every retained field,
    including screening metadata. Exact content clones are collapsed per bracket only.
    """
    dedup_stats: Counter[str] = Counter()
    conflicts: list[dict] = []
    by_source_id: dict[str, list[dict]] = defaultdict(list)
    for entry in candidates:
        sid = entry.get("source_id")
        if type(sid) not in (str, int) or not str(sid).strip():
            dedup_stats["rejected_missing_source_id"] += 1
            continue
        by_source_id[str(sid).strip()].append(entry)

    resolved_entries: list[dict] = []
    for sid in sorted(by_source_id):
        revs = by_source_id[sid]
        parsed = [(_parse_strict_tz_timestamp(r.get("revision_ts")), r) for r in revs]
        reason = None
        if any(dt is None for dt, _ in parsed):
            reason = "missing_or_ambiguous_timezone_timestamp"
        else:
            newest = max(dt for dt, _ in parsed if dt is not None)
            latest = [
                dict(r, source_id=sid, revision_ts=newest.isoformat())
                for dt, r in parsed
                if dt == newest
            ]
            winner = latest[0]
            if any(row != winner for row in latest[1:]):
                reason = "tied_latest_timestamp_conflicting_state"
            elif winner.get("rejection"):
                reason = winner["rejection"]
            elif winner.get("bracket") not in BRACKET_ORDER or not winner.get("content_hash"):
                reason = "invalid_latest_observation"
            else:
                resolved_entries.append(winner)
                if len(revs) > 1:
                    same = all(
                        dict(r, source_id=sid, revision_ts=newest.isoformat()) == winner
                        for r in revs
                    )
                    key = (
                        "duplicate_same_source_id_identical_state"
                        if same
                        else "superseded_revisions_removed"
                    )
                    dedup_stats[key] += len(revs) - 1
        if reason:
            dedup_stats["unresolvable_source_id_conflicts"] += 1
            conflicts.append({"source_id": sid, "reason": reason, "revision_count": len(revs)})

    by_bracket: dict[str, list[dict]] = {b: [] for b in BRACKET_ORDER}
    for b_label in BRACKET_ORDER:
        b_entries = sorted(
            (e for e in resolved_entries if e["bracket"] == b_label),
            key=lambda r: (str(r["source_id"]), r["content_hash"]),
        )
        seen_hashes: set[str] = set()
        for entry in b_entries:
            ch = entry["content_hash"]
            if ch in seen_hashes:
                dedup_stats["duplicates_removed"] += 1
                continue
            seen_hashes.add(ch)
            by_bracket[b_label].append(entry)

    return by_bracket, dict(sorted(dedup_stats.items())), conflicts


def resolve_snapshot(
    source: str,
    observations: list[tuple[str | None, dict]],
    unique_name: dict[str, str],
    oracle_by_id: dict[str, dict],
) -> tuple[dict[str, list[dict]], dict[str, int], list[dict]]:
    """Adapt raw (folder bracket, deck) pairs; TAM has no bracket folder.

    Use modification time only: a creation time cannot order revisions.
    A malformed observation with no stable ID cannot safely be associated by content.
    """
    adapter = {
        "tam_archidekt": "tam",
        "chulane_archidekt": "archidekt",
        "chulane_edhrec_corpus": "edhrec",
    }[source]
    candidates = []
    for folder, deck in observations:
        is_edh = adapter == "edhrec"
        sid = deck.get("urlhash" if is_edh else "id")
        ts = deck.get("savedate") if is_edh else deck.get("updated_at", deck.get("updatedAt"))
        if (
            not is_edh
            and "updated_at" in deck
            and "updatedAt" in deck
            and _parse_strict_tz_timestamp(ts) != _parse_strict_tz_timestamp(deck["updatedAt"])
        ):
            ts = None
        b = deck.get("bracket_reported" if adapter == "tam" else "bracket")
        label = f"B{b}" if type(b) is int else None
        entry = {"source_id": sid, "revision_ts": ts, "bracket": label}
        candidates.append(entry)
        if label not in BRACKET_ORDER or (adapter != "tam" and folder != label):
            entry["rejection"] = "scope_or_folder_mismatch"
            continue
        try:
            cards = extract_deck_rows(deck, adapter)
            counts, names, error = _validate_100_card_oracle_deck(
                cards or [],
                TAM_NAME if adapter == "tam" else CHULANE_NAME,
                unique_name,
                oracle_by_id,
            )
        except (KeyError, AttributeError, TypeError):
            entry["rejection"] = "rejected_malformed"
            continue
        if error or counts is None:
            entry["rejection"] = error or "rejected_incomplete"
            continue
        metadata = {
            k: v
            for k, v in deck.items()
            if k not in {"updated_at", "updatedAt", "savedate", "cards"}
        }
        entry.update(
            content_hash=hashlib.sha256(str(tuple(sorted(counts.items()))).encode()).hexdigest(),
            oracle_ids=set(counts),
            oid_counts=counts,
            names=names,
            metadata_sha256=hashlib.sha256(
                json.dumps(metadata, sort_keys=True).encode()
            ).hexdigest(),
            source=source,
            plan_status="unknown",
        )
    return resolve_source_identities_across_snapshot(candidates)


# Intentionally empty. Only independent review can pin a complete cohort manifest;
# the caller cannot supply a trust root. A digest is identity, not proof of quality.
_REVIEWED_COHORTS: frozenset[str] = frozenset()
_PLANS = {
    "tam_archidekt": (TAM_NAME, "planeswalker_superfriends"),
    "chulane_archidekt": (CHULANE_NAME, "ramp_landfall_card_advantage_non_combo"),
}


def _oracle_binding(oracle: dict[str, dict], used: set[str], cmd: str) -> str:
    """Bind the complete canonical mapping, not just its declared source digest.

    Check the cohort projection against the pinned paper Commander lookup contract.
    A raw JSONL snapshot reference and its normalized mapping are distinct evidence.
    """
    for oid in sorted(used):
        card = oracle[oid]
        if not isinstance(card, dict):
            raise ValueError("Invalid Oracle record")
        ci = card.get("color_identity")
        legal = card.get("legalities")
        games = card.get("games")
        if (
            card.get("oracle_id") != oid
            or any(
                not isinstance(card.get(key), str) or not card[key].strip()
                for key in ("oracle_id", "name", "type_line", "layout")
            )
            or card["layout"]
            in {"token", "emblem", "art_series", "reversible_card", "double_faced_token"}
            or not isinstance(ci, list)
            or any(not isinstance(c, str) or c not in set("WUBRG") for c in ci)
            or len(ci) != len(set(ci))
            or not isinstance(legal, dict)
            or legal.get("commander") != "legal"
            or not isinstance(games, list)
            or "paper" not in games
        ):
            raise ValueError("Invalid Oracle identity, format or eligibility")
    if any(
        not set(oracle[oid]["color_identity"]) <= set(oracle[cmd]["color_identity"]) for oid in used
    ):
        raise ValueError("Oracle color identity outside commander")
    payload = json.dumps(oracle, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _cohort_digest(decks: list[dict], commander_oid: str, oracle: dict[str, dict]) -> str:
    """Bind the full observation set, content, classification evidence and commander."""
    keys = ("source", "bracket", "snapshot_sha256", "plan", "commander_oid")
    keys += ("oracle_snapshot_sha256",)
    cohort = tuple(decks[0].get(k) for k in keys)
    if any(tuple(row.get(k) for k in keys) != cohort for row in decks):
        raise ValueError("Do not pool different cohorts")
    source, bracket, snapshot, plan, cmd, oracle_snapshot = cohort
    if (
        not isinstance(source, str)
        or source not in _PLANS
        or bracket not in BRACKET_ORDER
        or cmd != commander_oid
        or not isinstance(oracle.get(commander_oid), dict)
        or _PLANS[source] != (oracle.get(commander_oid, {}).get("name"), plan)
    ):
        raise ValueError("Require one externally verified in-scope Archidekt cohort")
    ids = set()
    contents = set()
    evidence = set()
    used: set[str] = set()
    manifest = []
    for row in decks:
        sid = row.get("source_id")
        if type(sid) not in (str, int) or not re.fullmatch(r"[0-9]+", str(sid).strip()):
            raise ValueError("Invalid Archidekt ID")
        normalized = str(sid).strip().lstrip("0")
        if not normalized or normalized in ids:
            raise ValueError("Invalid or duplicate Archidekt ID")
        ids.add(normalized)
        ref = row.get("evidence_sha256")
        content = row.get("content_hash")
        if row.get("plan_status") != "verified" or any(
            not isinstance(h, str) or not re.fullmatch("[0-9a-f]{64}", h)
            for h in (snapshot, ref, content, oracle_snapshot)
        ):
            raise ValueError("Missing or invalid verification references")
        if ref in evidence or content in contents:
            raise ValueError("Duplicate evidence or cloned deck")
        evidence.add(ref)
        contents.add(content)
        counts = row.get("oid_counts")
        if (
            not isinstance(counts, dict)
            or any(type(q) is not int or q <= 0 or oid not in oracle for oid, q in counts.items())
            or sum(counts.values()) != 100
            or counts.get(cmd) != 1
            or row.get("oracle_ids") != set(counts)
            or hashlib.sha256(str(tuple(sorted(counts.items()))).encode()).hexdigest() != content
        ):
            raise ValueError("Deck payload differs from verification reference")
        used.update(counts)
        manifest.append((normalized, content, ref))
    binding = _oracle_binding(oracle, used, commander_oid)
    return hashlib.sha256(
        json.dumps(
            ["scryfall-oracle-cards-paper-commander-v1", binding, cohort, sorted(manifest)],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def compute_archidekt_cooccurrence(
    verified_decks: list[dict],
    commander_oid: str,
    oracle_by_id: dict[str, dict],
    top_k: int = 20,
    min_lift_n: int = MIN_BELEGT_N,
    min_lift_ab: int = MIN_LIFT_AB,
) -> dict:
    """Compute N, A, B, AB, base rates, and lift (suppressed on thin, degenerate, weak-support, or small bases).

    Uses ONLY the exact same 100%-Oracle-resolved, deduplicated 100-card lists.
    Never treats raw AB count as lift. A pair observed together only once (``AB < min_lift_ab``)
    is withheld (``lift = None``, ``weak_support_AB_lt_2``). Reports ``lift_computable: True``
    ONLY when at least one pair actually has a non-null, reliable lift value.
    """
    if (
        type(min_lift_ab) is not int
        or type(min_lift_n) is not int
        or min_lift_ab < MIN_LIFT_AB
        or min_lift_n < MIN_BELEGT_N
    ):
        raise ValueError("Cannot relax lift gates")
    if (
        verified_decks
        and _cohort_digest(verified_decks, commander_oid, oracle_by_id) not in _REVIEWED_COHORTS
    ):
        raise ValueError("No independent cohort evidence pinned")
    n_lists = len(verified_decks)
    if n_lists == 0:
        return {
            "N": 0,
            "lift_computable": False,
            "evaluable_lift_pairs": 0,
            "suppressed_pairs": 0,
            "pairs": [],
        }
    card_counts: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    for deck in verified_decks:
        non_cmdr = sorted(set(deck["oracle_ids"]) - {commander_oid})
        for oid in non_cmdr:
            card_counts[oid] += 1
        for a, b in combinations(non_cmdr, 2):
            pair_counts[(a, b)] += 1

    def is_basic(oid: str) -> bool:
        return (oracle_by_id.get(oid, {}).get("type_line") or "").startswith("Basic ")

    candidates = []
    for (a, b), ab in pair_counts.items():
        if is_basic(a) or is_basic(b):
            continue
        ca = card_counts[a]
        cb = card_counts[b]
        base_a = ca / n_lists
        base_b = cb / n_lists
        base_ab = base_a * base_b
        obs_ab = ab / n_lists
        expected_ab = (ca * cb) / n_lists
        if n_lists < min_lift_n:
            lift_val = None
            suppressed_reason = f"thin_sample_N_lt_{min_lift_n}"
        elif ca == 0 or cb == 0:
            lift_val = None
            suppressed_reason = "degenerate_2x2_zero_marginal"
        elif ca == n_lists or cb == n_lists:
            lift_val = None
            suppressed_reason = "degenerate_2x2_constant_marginal"
        elif ab < min_lift_ab:
            lift_val = None
            suppressed_reason = f"weak_support_AB_lt_{min_lift_ab}"
        elif expected_ab < 1.0:
            lift_val = None
            suppressed_reason = "expected_ab_lt_1"
        else:
            lift_val = round(obs_ab / base_ab, 4)
            suppressed_reason = None
        candidates.append(
            {
                "card_a": oracle_by_id[a]["name"],
                "oracle_id_a": a,
                "card_b": oracle_by_id[b]["name"],
                "oracle_id_b": b,
                "N": n_lists,
                "A": ca,
                "B": cb,
                "AB": ab,
                "base_rate_a": round(base_a, 4),
                "base_rate_b": round(base_b, 4),
                "base_rate_ab": round(base_ab, 4),
                "observed_rate_ab": round(obs_ab, 4),
                "lift": lift_val,
                "lift_suppressed_reason": suppressed_reason,
            }
        )

    # Sort by lift (when computable) with AB tie-break; never present raw AB as lift
    candidates.sort(
        key=lambda r: (
            r["lift"] is not None,
            r["lift"] if r["lift"] is not None else -1.0,
            r["AB"],
            r["card_a"],
            r["card_b"],
            r["oracle_id_a"],
            r["oracle_id_b"],
        ),
        reverse=True,
    )
    evaluable_lift_pairs = sum(1 for r in candidates if r["lift"] is not None)
    return {
        "N": n_lists,
        "lift_computable": evaluable_lift_pairs > 0,
        "evaluable_lift_pairs": evaluable_lift_pairs,
        "suppressed_pairs": len(candidates) - evaluable_lift_pairs,
        "pairs": candidates[:top_k],
    }

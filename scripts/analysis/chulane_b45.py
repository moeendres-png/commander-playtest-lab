"""Offline Chulane B4/B5 discovery, not ratings or default Finder eligibility.

A candidate indicates a tag/title match only, never a proven primary strategy.
Use one pinned source snapshot per call. Hits are for local matching only;
do not publish per-card results for small cohorts. Missing hits are unknown.
"""

import re
from collections import Counter, defaultdict
from decimal import Decimal

from scripts.analysis.option_a_evidence import COMMANDER, rows

SOURCES = {
    ("edhrec", 4): "optimized",
    ("edhrec", 5): "cedh",
    ("archidekt", 4): "bracket4",
    ("archidekt", 5): "bracket5",
}
TAGS = {"Ramp", "Card Draw", "Card Advantage", "Landfall"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def select(d, source, b):
    check(
        type(b) is int
        and (source, b) in SOURCES
        and type(d.get("bracket")) is int
        and d["bracket"] == b,
        "scope",
    )
    if source == "edhrec":
        check(
            d.get("variante") == SOURCES[source, b]
            and isinstance(d.get("urlhash"), str)
            and re.fullmatch(r"[a-zA-Z0-9_-]{22}", d["urlhash"])
            and "id" not in d,
            "source",
        )
        raw = d.get("tags")
        check(
            raw is None or (isinstance(raw, list) and all(isinstance(t, str) for t in raw)), "tags"
        )
        tags = set(raw or [])
        plan = bool(tags & TAGS)
        combo = "Combo" in tags
    else:
        check(
            type(d.get("id")) is int and d["id"] > 0 and "variante" not in d and "urlhash" not in d,
            "source",
        )
        plan = bool(
            re.search(
                r"\b(land[ -]?fall|ramp|card draw|card advantage)\b",
                d["name"],
                re.IGNORECASE,
            )
        )
        combo = bool(re.search(r"\b(combo|infinite)\b", d["name"], re.IGNORECASE))
    if not plan:
        return None
    return "combo_review" if combo else "tag_candidate"


def index(cards, paper):
    lookup = defaultdict(set)
    for oid, c in cards.items():
        check(oid == c["oracle_id"], "wrong id")
        if c["layout"] in {
            "token",
            "emblem",
            "art_series",
            "reversible_card",
            "double_faced_token",
        }:
            continue
        if c["legalities"]["commander"] != "legal" or not set(c["color_identity"]) <= set("WUG"):
            continue
        if oid not in paper and "paper" not in c["games"]:
            continue
        lookup[c["name"]].add(oid)
        if c.get("card_faces"):
            lookup[c["card_faces"][0]["name"]].add(oid)
    return {name: next(iter(ids)) for name, ids in lookup.items() if len(ids) == 1}


def scan(decks, source, b, cards, paper):
    lookup = index(cards, paper)
    stats = Counter()
    hits = defaultdict(Counter)
    check(type(b) is int and (source, b) in SOURCES, "scope")
    groups = defaultdict(list)
    by_id = defaultdict(set)
    for d in decks:
        key = select(d, source, b)
        stats["raw"] += 1
        sid = d["urlhash"] if source == "edhrec" else d["id"]
        cs = rows(d, source)
        if (
            not cs
            or any(type(c["quantity"]) is not int or c["quantity"] <= 0 for c in cs)
            or sum(c["quantity"] for c in cs) != 100
            or sum(c["quantity"] for c in cs if c["name"] == COMMANDER) != 1
        ):
            by_id[sid].add(None)
            stats["structure_hold" if key else "plan_not_evidenced"] += 1
            continue
        q = Counter()
        for c in cs:
            oid = lookup.get(c["name"])
            if oid is None:
                break
            q[oid] += c["quantity"]
        if sum(q.values()) != 100 or any(
            n > 1
            and not cards[i]["type_line"].startswith("Basic")
            and "A deck can have any number of cards named " + cards[i]["name"] + "."
            not in cards[i].get("oracle_text", "")
            for i, n in q.items()
        ):
            by_id[sid].add(None)
            stats["identity_hold" if key else "plan_not_evidenced"] += 1
            continue
        fp = tuple(sorted(q.items()))
        groups[fp].append((sid, key))
        by_id[sid].add(fp)
    # A stable ID bridging two fingerprints taints both groups, including all
    # their copies. Every edge between distinct groups is such a bridge.
    for fp, entries in groups.items():
        labels = {key for _, key in entries}
        if len(labels) != 1 or any(len(by_id[sid]) != 1 for sid, _ in entries):
            stats["conflict_hold"] += len(entries)
            continue
        if labels == {None}:
            stats["plan_not_evidenced"] += len(entries)
            continue
        key = next(iter(labels))
        if len(entries) > 1:
            stats["duplicate"] += len(entries) - 1
        stats[key] += 1
        hits[key].update(i for i, _ in fp if cards[i]["name"] != COMMANDER)
    return {
        "source": source,
        "bracket": b,
        "counts": dict(sorted(stats.items())),
        "hits": {k: dict(sorted(hits[k].items())) for k in sorted(hits)},
    }


def budget(row):
    if not row or row.get("ownership") not in {"OWNED", "BUY"}:
        return "unknown_ownership"
    if row["ownership"] == "OWNED":
        return "owned"
    status = row["native_status"]
    if status not in {"at_or_below", "over"}:
        return "unknown_trend"
    price = Decimal(row["display_eur"])
    check(
        price.is_finite() and price > 0 and (price <= 5) == (status == "at_or_below"),
        "price disagreement",
    )
    return "buy_le_5" if price <= 5 else "buy_gt_5"

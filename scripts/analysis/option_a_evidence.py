"""Read-only, source-local exact-name sensitivity check; not the linked-ID cohort."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

EXPECTED = "152d355d6c53fc1f61d8f3e1c4a0ce55715f4bcda42935fef88e915367eb2501"
TAM = ("Ugin, Eye of the Storms", "Arid Mesa", "Scrubland")
CHU = ("Narset, Parter of Veils", "Glimpse of Nature", "Canopy Vista", "Rejuvenating Springs")
COMMANDER = "Chulane, Teller of Tales"


def rows(deck, source):
    if source == "tam":
        if deck["valid"] is not True or deck["commander_category_cards"] != [
            "Tam, the Possibility"
        ]:
            return None
        return deck["cards"]
    if source == "edhrec":
        return deck["cards"] if deck["commanders"] == [COMMANDER] else None
    if deck["_deleted_entries"] or deck["_name_missing"]:
        return None
    main = []
    commanders = []
    for c in deck["cards"]:
        cats = {x.lower() for x in c["categories"]}
        if c["companion"]:
            continue
        if "commander" in cats:
            commanders.append(c["name"])
        elif cats & {"maybeboard", "sideboard"}:
            continue
        main.append(c)
    return main if commanders == [COMMANDER] else None


def count(decks, source, bracket):
    if (
        source not in ("tam", "archidekt", "edhrec")
        or type(bracket) is not int
        or bracket not in (3, 4, 5)
    ):
        raise ValueError("Invalid source or bracket")
    names = TAM if source == "tam" else CHU
    commander = "Tam, the Possibility" if source == "tam" else COMMANDER
    seen = set()
    hits = Counter()
    rejected = duplicates = together = 0
    for deck in decks:
        label = deck["bracket_reported" if source == "tam" else "bracket"]
        if type(label) is not int or label != bracket:
            raise ValueError("Bracket disagrees with source")
        cards = rows(deck, source)
        if not cards:
            rejected += 1
            continue
        quantities = Counter()
        for c in cards:
            if (
                type(c["quantity"]) is not int
                or c["quantity"] <= 0
                or not isinstance(c["name"], str)
                or not c["name"].strip()
            ):
                raise ValueError("Malformed card")
            quantities[c["name"]] += c["quantity"]
        if sum(quantities.values()) != 100 or quantities[commander] != 1:
            rejected += 1
            continue
        fingerprint = tuple(sorted(quantities.items()))
        if fingerprint in seen:
            duplicates += 1
            continue
        seen.add(fingerprint)
        hits.update(k for k in names if k in quantities)
        together += int(all(k in quantities for k in names[-2:]))
    if not seen:
        raise ValueError("No denominator")
    return [
        source,
        bracket,
        len(decks),
        rejected,
        duplicates,
        len(seen),
        *[hits[k] for k in names],
        together,
    ]


def run(root):
    digest = hashlib.sha256()

    def load(p):
        blob = p.read_bytes()
        digest.update(
            (
                p.relative_to(root).as_posix() + ":" + hashlib.sha256(blob).hexdigest() + "\n"
            ).encode()
        )
        return json.loads(blob)

    refs = [
        d
        for i in range(1, 11)
        for d in load(root / f"tam_evidence_20261211/tam_archidekt_decks_{i}.json")["decks"]
    ]
    result = []
    for b in (3, 4, 5):
        result.append(
            count(
                [
                    d
                    for d in refs
                    if type(d["bracket_reported"]) is int and d["bracket_reported"] == b
                ],
                "tam",
                b,
            )
        )
    for src, dirs in (
        ("archidekt", ("bracket3", "bracket4", "bracket5")),
        ("edhrec", ("upgraded", "optimized", "cedh")),
    ):
        for b, sub in enumerate(dirs, 3):
            result.append(
                count(
                    [load(p) for p in sorted((root / "chulane_corpus" / src / sub).glob("*.json"))],
                    src,
                    b,
                )
            )
    return digest.hexdigest(), result


if __name__ == "__main__":
    checksum, table = run(
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else Path(__file__).resolve().parents[2] / "data/research"
    )
    if checksum != EXPECTED:
        raise ValueError("Source changed; re-audit before using counts")
    print(checksum)
    for row in table:
        print(*row)

"""Synthetic diagnostics only."""

from uuid import UUID

import pytest
from scripts.analysis.first_read_2108 import (
    CHECKS,
    CLASSES,
    COMMANDERS,
    PANELS,
    SCOPE,
    digest,
    evaluate,
)


def records():
    panels = []
    outputs = []
    for p, (deck, ordinal) in enumerate(PANELS):
        frame = []
        entries = []
        for i in range(12):
            oid = str(UUID(int=12 * p + i + 1, version=4))
            frame.append([oid, CLASSES[i // 4], i % 2 == 0, digest(oid)])
            entries.append([oid, 60, 60, True, False, True])
        pins = [digest([p, i]) for i in range(6)]
        panel = [COMMANDERS[deck], ordinal, *pins[:2], frame]
        panels.append(panel)
        outputs.append([digest(panel), *pins[2:], entries])
    return [SCOPE, digest(1), digest(2), digest(3), panels], outputs


def run(manifest, outputs, **changes):
    evidence = [digest(manifest), digest(4), outputs]
    kwargs = dict(
        manifest_pin=digest(manifest),
        evidence_pin=digest(evidence),
        attestations=dict.fromkeys(CHECKS, True),
    )
    kwargs.update(changes)
    return evaluate(manifest, evidence, **kwargs)


@pytest.mark.parametrize(
    "size,value,joint,hold",
    [(2, 70, 10, False), (3, 70, 9, True), (8, 65, 12, False), (9, 65, 12, True)],
)
def test_boundaries(size, value, joint, hold):
    m, o = records()
    for entry in o[0][-1][:size]:
        entry[1] = value
    result = run(m, o)
    assert result["tam"]["panels"][0]["joint"] == joint
    assert result["tam"]["withheld"] == (24 if hold else 12 - joint)
    assert result["chulane"]["review_candidates"] == 24
    assert all(r["nonqualified"] == 24 for r in result.values())


def test_crossing_and_manual_holds():
    m, o = records()
    rows = o[1][-1]
    rows[0][1:3] = [70, 75]
    rows[1][-1] = False
    assert run(m, o)["tam"]["withheld"] == 2
    rows[2][-1] = False
    assert run(m, o)["tam"]["withheld"] == 24


@pytest.mark.parametrize("index,flag", [(3, False), (4, True)])
def test_mechanics_or_reversal(index, flag):
    m, o = records()
    o[2][-1][1][index] = flag
    assert run(m, o)["chulane"]["route"] == "HOLD"


@pytest.mark.parametrize("key", sorted(CHECKS))
def test_requires_all_attestations(key):
    with pytest.raises(ValueError):
        run(*records(), attestations=dict.fromkeys(CHECKS, True) | {key: 1})


@pytest.mark.parametrize("key", ["manifest_pin", "evidence_pin"])
def test_cannot_reseal_mutated_record(key):
    with pytest.raises(ValueError):
        run(*records(), **{key: digest("wrong")})


@pytest.mark.parametrize(
    "bad",
    [
        "scope",
        "ordinal",
        "commander",
        "reuse",
        "control",
        "id",
        "packet",
        "size",
        "source",
        "score",
        "alias",
        "panel",
        "binding",
    ],
)
def test_reject_inconsistent_receipts_even_if_resealed(bad):
    m, o = records()
    panel = m[-1][0]
    row = panel[-1][0]
    entry = o[0][-1][0]
    match bad:
        case "scope":
            m[0] = "6P:B4"
        case "ordinal":
            panel[1] = True
        case "commander":
            panel[0] = COMMANDERS["chulane"]
        case "reuse":
            row[0] = entry[0] = m[-1][2][-1][0][0]
        case "control":
            row[2] = False
        case "id":
            row[0] = entry[0] = COMMANDERS["tam"]
        case "packet":
            o[0][1] = panel[3]
        case "size":
            o[0][-1].pop()
        case "source":
            row[3] = "unknown"
        case "score":
            entry[1] = False
        case "alias":
            entry[0] = o[0][-1][1][0]
        case "panel":
            o.pop()
        case "binding":
            pass
    o[0][0] = digest(panel) if bad != "binding" else digest("wrong")
    with pytest.raises(ValueError):
        run(m, o)

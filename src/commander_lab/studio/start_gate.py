"""Start gate of a SIMULATE experiment (#1926): pilot fingerprint, bridge JAR SHA-256 and the
deck hashes of every arm must still match the registered plan when the run starts.

Pure functions over plain values; no store, file or engine access. A value that is not known
(a JAR that cannot be found, a plan that never recorded one) is ``UNKNOWN`` and blocks exactly
like a mismatch (``UNKNOWN != PASS``). An override is possible only with an explicit flag and
leaves the permanent note ``Fingerabdruck-Abweichung: <field>`` on the experiment.

Field names: ``pilot_fingerprint``, ``bridge_jar_sha256``, ``deck_hash:<role>`` (one per arm)
and ``opponent_hash:<index>`` (one per opponent deck). The readiness view shows the three
groups ``pilot_fingerprint``, ``bridge_jar_sha256`` and ``deck_hashes``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

PASS = "PASS"
FAIL = "FAIL"
UNKNOWN = "UNKNOWN"
#: The start compared a value only with itself (no explicit or pinned expectation): it does not
#: block, and it is never shown as PASS.
NOT_COMPARED = "NOT_COMPARED"
THIS_REGISTRATION = "this_registration"
NOTE_PREFIX = "Fingerabdruck-Abweichung: "
PILOT = "pilot_fingerprint"
JAR = "bridge_jar_sha256"
DECKS = "deck_hashes"


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def values_from_resolved(
    resolved: Mapping[str, object], jar_sha256: str | None
) -> dict[str, str | None]:
    """The gate values of a resolved plan plus the bridge JAR SHA known at that moment."""
    values: dict[str, str | None] = {}
    table = resolved.get("table")
    table = table if isinstance(table, Mapping) else {}
    values[PILOT] = _text(table.get(PILOT))
    values[JAR] = _text(jar_sha256)
    arms = resolved.get("arms")
    for arm in arms if isinstance(arms, Sequence) and not isinstance(arms, str) else []:
        if isinstance(arm, Mapping):
            values[f"deck_hash:{arm.get('role')}"] = _text(arm.get("deck_hash"))
    opponents = table.get("opponent_hashes")
    for index, value in enumerate(
        opponents if isinstance(opponents, Sequence) and not isinstance(opponents, str) else []
    ):
        values[f"opponent_hash:{index}"] = _text(value)
    return values


def expected_from_record(record: Mapping[str, object]) -> dict[str, str | None]:
    """The values a plan record registered (``resolved`` plus ``provenance``)."""
    resolved = record.get("resolved")
    provenance = record.get("provenance")
    jar = provenance.get(JAR) if isinstance(provenance, Mapping) else None
    return values_from_resolved(resolved if isinstance(resolved, Mapping) else {}, _text(jar))


def start_gate(
    record: Mapping[str, object],
    current: Mapping[str, str | None],
    expected: Mapping[str, str | None] | None = None,
    expected_source: str | None = None,
) -> dict[str, object]:
    """Compare the registered values with the ones recomputed now.

    ``expected`` overrides the values read from ``record`` (values registered earlier than
    this record). Every expected field and every current field is judged: a field missing on
    one side, or without a value, is ``UNKNOWN``; unequal values are ``FAIL``. With
    ``expected_source == "this_registration"`` nothing independent was compared: a field that
    would be ``PASS`` is ``NOT_COMPARED`` (does not block); ``UNKNOWN`` still blocks."""
    wanted = dict(expected_from_record(record) if expected is None else expected)
    fields: list[dict[str, object]] = []
    for name in (*wanted, *(n for n in current if n not in wanted)):
        want, have = wanted.get(name), current.get(name)
        status = UNKNOWN if want is None or have is None else PASS if want == have else FAIL
        if status == PASS and expected_source == THIS_REGISTRATION:
            status = NOT_COMPARED
        fields.append({"field": name, "expected": want, "actual": have, "status": status})
    return {
        "fields": fields,
        "ok": all(f["status"] in (PASS, NOT_COMPARED) for f in fields),
        "expected_source": expected_source,
    }


def _blocking(field: object) -> bool:
    return isinstance(field, Mapping) and field.get("status") in (FAIL, UNKNOWN)


def deviation_notes(gate: Mapping[str, object]) -> list[str]:
    """One permanent note per field that is FAIL or UNKNOWN (NOT_COMPARED is no deviation)."""
    fields = gate.get("fields")
    return [
        f"{NOTE_PREFIX}{f['field']}"
        for f in (fields if isinstance(fields, list) else [])
        if _blocking(f)
    ]


def refusal_text(gate: Mapping[str, object]) -> str:
    """The German start refusal naming every field that is not PASS."""
    fields = gate.get("fields")
    parts = [
        f"{f['field']} ({f['status']}: registriert {f['expected'] or 'unbekannt'}, "
        f"jetzt {f['actual'] or 'unbekannt'})"
        for f in (fields if isinstance(fields, list) else [])
        if _blocking(f)
    ]
    return (
        "Start abgelehnt, Fingerabdruck weicht vom registrierten Plan ab oder ist unbekannt: "
        + "; ".join(parts)
        + ". Nur mit ausdrücklicher Bestätigung (confirm_fingerprint_deviation) startbar; "
        "der Lauf trägt dann dauerhaft die Notiz 'Fingerabdruck-Abweichung'."
    )


def readiness_rows(gate: Mapping[str, object]) -> list[dict[str, object]]:
    """The three rows of the readiness view; a group is as bad as its worst member."""
    groups: dict[str, list[dict[str, object]]] = {PILOT: [], JAR: [], DECKS: []}
    fields = gate.get("fields")
    for f in fields if isinstance(fields, list) else []:
        if not isinstance(f, Mapping):
            continue
        name = str(f["field"])
        groups[name if name in (PILOT, JAR) else DECKS].append(dict(f))
    rows: list[dict[str, object]] = []
    for name, members in groups.items():
        states = {str(m["status"]) for m in members}
        status = (
            FAIL
            if FAIL in states
            else UNKNOWN
            if UNKNOWN in states or not members
            else NOT_COMPARED
            if NOT_COMPARED in states
            else PASS
        )
        rows.append({"field": name, "status": status, "members": members})
    return rows

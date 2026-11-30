"""Serialized merge window: FIFO token protocol and submission readiness gate.

Implements the planning/checking half of EFF-05 (Refs #1971): the proposed
section-4 "merge window" formalized as a lock-enforced FIFO protocol.

This tool plans, checks and reports only. It never merges, pushes, opens a
pull request or writes any GitHub state. The actual submission steps (full
suite on the final head, push, PR, exact-head CI, merge) stay with the lane
that holds the token; this tool decides who may start them and whether the
collected evidence proves a lane is ready.

Token protocol (EFF-05):

- Exactly one merge-window token exists. Lanes join a FIFO queue; only the
  queue head may acquire a free token.
- The token lease has a strict 15-minute TTL. It can be renewed only by a
  heartbeat that reports active verification work (kind ``test`` or ``ci``);
  idle heartbeats do not extend the lease, so a crashed or waiting lane
  cannot starve the queue.
- The holder releases the token immediately on success or on any failure
  (test failure, red CI, HTTP 429, abort). A token whose TTL expired is
  reported EXPIRED and may be taken over by the queue head; a live token is
  never stolen (fail-closed).
- State lives in one JSON document written atomically (temp file +
  ``os.replace``) and serialized through an ``O_EXCL`` lock file, so the
  tool stands alone on current ``main``. Once the EFF-11/EFF-13 lease
  tooling lands, the same state document can be carried by that lease; the
  protocol functions below do not depend on the storage backend.

Readiness gate (EFF-05 submission evidence):

``evaluate_readiness`` is fail-closed: the verdict is READY only when every
gate of AGENTS.md section 10 / section 4 is proven on one identical final
head SHA -- token held and fresh, main-head guard (remote main equals the
prepared base, or exactly one three-way merge was performed), the single
authoritative full local suite (``pytest --no-testmon``) PASS, fresh-eye
review PASS, exact-head CI PASS for the required checks ``quality``,
``security`` and ``infrastructure``, and the diff guard PASS. Missing,
malformed or stale evidence yields NOT_READY with every reason listed;
``UNKNOWN`` is never treated as ``PASS``.

Usage (all output is JSON; exit 0 = granted/ready, 1 = denied/not ready,
2 = state or usage error)::

    python tools/merge_window.py --state-dir .merge-window request --lane L --issue 1971 --branch B
    python tools/merge_window.py --state-dir .merge-window acquire --lane L
    python tools/merge_window.py --state-dir .merge-window heartbeat --lane L --kind test
    python tools/merge_window.py --state-dir .merge-window release --lane L --reason done
    python tools/merge_window.py --state-dir .merge-window status
    python tools/merge_window.py readiness --evidence evidence.json --lane L
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

TOKEN_TTL_SECONDS = 900.0  # 15 minutes, EFF-05 lease TTL
HEARTBEAT_KINDS = ("test", "ci")  # renewal only during active verification
RELEASE_REASONS = ("done", "test_failure", "ci_red", "http_429", "aborted")
REQUIRED_CI_CHECKS = ("quality", "security", "infrastructure")
STATE_FILENAME = "merge_window_state.json"
LOCK_FILENAME = "merge_window_state.lock"
LOCK_TIMEOUT_SECONDS = 5.0
LOCK_STALE_SECONDS = 60.0
HISTORY_LIMIT = 200
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


class MergeWindowError(RuntimeError):
    """State is missing, corrupt or locked; the caller must fail closed."""


def empty_state() -> dict[str, Any]:
    return {"version": 1, "token": None, "queue": [], "history": []}


def load_state(state_dir: Path) -> dict[str, Any]:
    """Load the state document; a missing file means an empty window.

    A corrupt or malformed file raises MergeWindowError instead of being
    silently reset: fail-closed, never invent a free token.
    """
    path = state_dir / STATE_FILENAME
    if not path.is_file():
        return empty_state()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MergeWindowError(f"unreadable merge-window state {path}: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("version") != 1:
        raise MergeWindowError(f"malformed merge-window state {path}: bad root or version")
    if not isinstance(payload.get("queue"), list) or not isinstance(payload.get("history"), list):
        raise MergeWindowError(f"malformed merge-window state {path}: queue/history not lists")
    token = payload.get("token")
    if token is not None and not isinstance(token, dict):
        raise MergeWindowError(f"malformed merge-window state {path}: token not an object")
    return payload


def save_state(state_dir: Path, state: dict[str, Any]) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    state["history"] = state["history"][-HISTORY_LIMIT:]
    tmp = state_dir / f".{STATE_FILENAME}.tmp-{os.getpid()}"
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, state_dir / STATE_FILENAME)


class StateLock:
    """Serialize state mutations through an O_EXCL lock file (portable)."""

    def __init__(self, state_dir: Path, timeout: float = LOCK_TIMEOUT_SECONDS) -> None:
        self._path = state_dir / LOCK_FILENAME
        self._timeout = timeout
        self._fd: int | None = None

    def __enter__(self) -> StateLock:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self._timeout
        while True:
            try:
                self._fd = os.open(self._path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self._fd, f"{os.getpid()} {time.time():.3f}\n".encode())
                return self
            except FileExistsError:
                self._drop_stale_lock()
                if time.monotonic() >= deadline:
                    raise MergeWindowError(
                        f"merge-window state is locked by another process: {self._path}"
                    ) from None
                time.sleep(0.05)

    def _drop_stale_lock(self) -> None:
        try:
            age = time.time() - self._path.stat().st_mtime
        except OSError:
            return
        if age > LOCK_STALE_SECONDS:
            with contextlib.suppress(OSError):
                self._path.unlink()

    def __exit__(self, *exc_info: object) -> None:
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None
        with contextlib.suppress(OSError):
            self._path.unlink()


def _record(state: dict[str, Any], event: str, lane: str, now: float, **extra: Any) -> None:
    entry = {"event": event, "lane": lane, "at": now}
    entry.update(extra)
    state["history"].append(entry)


def _token_view(token: dict[str, Any] | None, now: float) -> dict[str, Any] | None:
    if token is None:
        return None
    view = dict(token)
    view["state"] = "HELD" if now < float(token["expires_at"]) else "EXPIRED"
    view["seconds_remaining"] = max(0.0, float(token["expires_at"]) - now)
    return view


def request_token(
    state: dict[str, Any], *, lane: str, issue: int, branch: str, now: float
) -> dict[str, Any]:
    """Join the FIFO queue (idempotent per lane). Returns the queue view."""
    for entry in state["queue"]:
        if entry["lane"] == lane:
            return queue_view(state, now)
    state["queue"].append({"lane": lane, "issue": issue, "branch": branch, "requested_at": now})
    _record(state, "request", lane, now, issue=issue, branch=branch)
    return queue_view(state, now)


def queue_view(state: dict[str, Any], now: float) -> dict[str, Any]:
    return {
        "token": _token_view(state.get("token"), now),
        "queue": [{"position": index + 1, **entry} for index, entry in enumerate(state["queue"])],
    }


def acquire(state: dict[str, Any], *, lane: str, now: float) -> dict[str, Any]:
    """Grant the token to the queue head when it is free or expired.

    Denials are data, not exceptions: a live token is never stolen and only
    the FIFO head may take over an expired one (fail-closed).
    """
    view = queue_view(state, now)
    if not state["queue"] or state["queue"][0]["lane"] != lane:
        return {"status": "DENIED", "reason": "not_queue_head", **view}
    token = state.get("token")
    if token is not None and now < float(token["expires_at"]):
        if token["lane"] == lane:
            return {"status": "GRANTED", "reason": "already_holder", **view}
        return {"status": "DENIED", "reason": "token_held", **view}
    if token is not None:
        _record(state, "expire", token["lane"], now, taken_over_by=lane)
    head = state["queue"].pop(0)
    state["token"] = {
        "lane": lane,
        "issue": head["issue"],
        "branch": head["branch"],
        "acquired_at": now,
        "expires_at": now + TOKEN_TTL_SECONDS,
        "last_heartbeat_at": now,
        "heartbeat_kind": "acquire",
    }
    _record(state, "acquire", lane, now, issue=head["issue"], branch=head["branch"])
    return {"status": "GRANTED", "reason": "granted", **queue_view(state, now)}


def heartbeat(state: dict[str, Any], *, lane: str, kind: str, now: float) -> dict[str, Any]:
    """Renew the lease; only active verification heartbeats count (EFF-05)."""
    token = state.get("token")
    if token is None or token["lane"] != lane:
        return {"status": "DENIED", "reason": "not_holder", **queue_view(state, now)}
    if now >= float(token["expires_at"]):
        return {"status": "DENIED", "reason": "token_expired", **queue_view(state, now)}
    if kind not in HEARTBEAT_KINDS:
        return {
            "status": "DENIED",
            "reason": f"heartbeat_kind_not_verification:{kind}",
            **queue_view(state, now),
        }
    token["last_heartbeat_at"] = now
    token["heartbeat_kind"] = kind
    token["expires_at"] = now + TOKEN_TTL_SECONDS
    _record(state, "heartbeat", lane, now, kind=kind)
    return {"status": "RENEWED", "reason": "renewed", **queue_view(state, now)}


def release(state: dict[str, Any], *, lane: str, reason: str, now: float) -> dict[str, Any]:
    """Release the token immediately; required on every failure (EFF-05)."""
    if reason not in RELEASE_REASONS:
        return {
            "status": "DENIED",
            "reason": f"unknown_release_reason:{reason}",
            **queue_view(state, now),
        }
    token = state.get("token")
    if token is None or token["lane"] != lane:
        return {"status": "DENIED", "reason": "not_holder", **queue_view(state, now)}
    state["token"] = None
    _record(state, "release", lane, now, reason=reason)
    return {"status": "RELEASED", "reason": reason, **queue_view(state, now)}


def _is_sha(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA_RE.match(value))


def evaluate_readiness(evidence: Any, *, lane: str, now: float) -> dict[str, Any]:
    """Fail-closed submission gate over collected evidence (EFF-05).

    READY requires every gate proven on one identical final head SHA.
    Anything missing, malformed or stale is NOT_READY with all reasons.
    """
    reasons: list[str] = []
    if not isinstance(evidence, dict):
        return {"verdict": "NOT_READY", "reasons": ["evidence_not_an_object"], "final_head": None}

    token = evidence.get("token")
    if not isinstance(token, dict):
        reasons.append("token_evidence_missing")
    else:
        if token.get("held_by") != lane:
            reasons.append("token_not_held_by_lane")
        expires_at = token.get("expires_at")
        if not isinstance(expires_at, (int, float)) or now >= float(expires_at):
            reasons.append("token_expired_or_expiry_unknown")
        last_hb = token.get("last_heartbeat_at")
        if not isinstance(last_hb, (int, float)) or now - float(last_hb) > TOKEN_TTL_SECONDS:
            reasons.append("token_heartbeat_stale_or_unknown")

    main_head = evidence.get("main_head")
    if not isinstance(main_head, dict):
        reasons.append("main_head_evidence_missing")
    else:
        prepared = main_head.get("prepared_against")
        remote = main_head.get("remote")
        merges = main_head.get("three_way_merges")
        if not _is_sha(prepared) or not _is_sha(remote):
            reasons.append("main_head_sha_missing_or_malformed")
        elif remote != prepared and merges != 1:
            reasons.append("main_moved_without_exactly_one_three_way_merge")
        if isinstance(merges, int) and merges > 1:
            reasons.append("more_than_one_three_way_merge")

    heads: dict[str, Any] = {}

    suite = evidence.get("full_suite")
    if not isinstance(suite, dict):
        reasons.append("full_suite_evidence_missing")
    else:
        heads["full_suite"] = suite.get("head_sha")
        if suite.get("ran") is not True:
            reasons.append("full_suite_not_run")
        if suite.get("result") != "PASS":
            reasons.append("full_suite_not_pass")
        if suite.get("used_testmon") is not False:
            reasons.append("full_suite_not_authoritative_testmon_state_unknown")

    review = evidence.get("fresh_eye_review")
    if not isinstance(review, dict):
        reasons.append("fresh_eye_review_evidence_missing")
    else:
        heads["fresh_eye_review"] = review.get("head_sha")
        if review.get("verdict") != "PASS":
            reasons.append("fresh_eye_review_not_pass")

    ci = evidence.get("ci")
    if not isinstance(ci, dict):
        reasons.append("ci_evidence_missing")
    else:
        heads["ci"] = ci.get("head_sha")
        checks = ci.get("checks")
        if not isinstance(checks, dict):
            reasons.append("ci_checks_missing")
        else:
            for name in REQUIRED_CI_CHECKS:
                if checks.get(name) != "PASS":
                    reasons.append(f"ci_check_not_pass:{name}")

    guard = evidence.get("diff_guard")
    if not isinstance(guard, dict):
        reasons.append("diff_guard_evidence_missing")
    else:
        heads["diff_guard"] = guard.get("head_sha")
        if guard.get("status") != "PASS":
            reasons.append("diff_guard_not_pass")

    final_head: str | None = None
    head_values = list(heads.values())
    if head_values:
        if any(not _is_sha(value) for value in head_values):
            reasons.append("gate_head_sha_missing_or_malformed")
        elif len(set(head_values)) != 1:
            reasons.append("gate_heads_disagree_stale_evidence")
        else:
            final_head = head_values[0]

    return {
        "verdict": "READY" if not reasons else "NOT_READY",
        "reasons": reasons,
        "final_head": final_head,
    }


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path(".merge-window"))
    parser.add_argument("--now", type=float, default=None, help="epoch seconds (testing)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_request = sub.add_parser("request")
    p_request.add_argument("--lane", required=True)
    p_request.add_argument("--issue", required=True, type=int)
    p_request.add_argument("--branch", required=True)

    p_acquire = sub.add_parser("acquire")
    p_acquire.add_argument("--lane", required=True)

    p_heartbeat = sub.add_parser("heartbeat")
    p_heartbeat.add_argument("--lane", required=True)
    p_heartbeat.add_argument("--kind", required=True)

    p_release = sub.add_parser("release")
    p_release.add_argument("--lane", required=True)
    p_release.add_argument("--reason", required=True)

    sub.add_parser("status")

    p_ready = sub.add_parser("readiness")
    p_ready.add_argument("--evidence", required=True, type=Path)
    p_ready.add_argument("--lane", required=True)

    args = parser.parse_args(argv)
    now = args.now if args.now is not None else time.time()

    try:
        if args.command == "readiness":
            try:
                evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                _emit({"verdict": "NOT_READY", "reasons": [f"evidence_unreadable:{exc}"]})
                return 1
            result = evaluate_readiness(evidence, lane=args.lane, now=now)
            _emit(result)
            return 0 if result["verdict"] == "READY" else 1

        with StateLock(args.state_dir):
            state = load_state(args.state_dir)
            if args.command == "request":
                result = request_token(
                    state, lane=args.lane, issue=args.issue, branch=args.branch, now=now
                )
                save_state(args.state_dir, state)
                _emit(result)
                return 0
            if args.command == "status":
                _emit(queue_view(state, now))
                return 0
            if args.command == "acquire":
                result = acquire(state, lane=args.lane, now=now)
            elif args.command == "heartbeat":
                result = heartbeat(state, lane=args.lane, kind=args.kind, now=now)
            elif args.command == "release":
                result = release(state, lane=args.lane, reason=args.reason, now=now)
            else:  # pragma: no cover - argparse enforces the set
                raise AssertionError(args.command)
            save_state(args.state_dir, state)
            _emit(result)
            return 0 if result["status"] in {"GRANTED", "RENEWED", "RELEASED"} else 1
    except MergeWindowError as exc:
        _emit({"status": "ERROR", "reason": str(exc)})
        return 2


if __name__ == "__main__":
    sys.exit(main())

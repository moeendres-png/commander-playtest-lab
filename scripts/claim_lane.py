"""EFF-11 — Main-head checks and lane claims without REST full-history dumps.

Head checks: ``git ls-remote origin refs/heads/main`` — zero REST/GraphQL quota.

Claim ledger, Option A (preferred, implemented here): the active claims live
in a compact ``claims.json`` on the dedicated non-branch ref
``refs/coordination/claims``. Lanes read the live state with
``git fetch`` + ``git show`` (zero REST quota) and acquire/release with a
strictly fast-forward ``git push`` — git's non-fast-forward rejection is the
atomic double-claim protection: the losing lane re-reads, sees the live claim
and picks another issue. No force-push, ever; ``main`` is never touched.

A local-file store remains for offline/tests use. Both stores are fail-closed:
a corrupt ledger raises instead of silently resetting every claim.

Mirroring: ``render_claims_table`` renders the compact table that the
orchestrator mirrors into the pinned coordination issue body at each state
transition (owner glanceability), and ``claim``/``release`` print it.

Interface ownership (Destefanis & Aste): a claim may name an ``interface``;
while such a claim is ACTIVE, no other lane may claim the same interface —
the two ends of an unstabilised interface are never split across lanes until
the interface contract lands.

Refs #1973
"""

import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

CLAIMS_REF = "refs/coordination/claims"
CLAIMS_FILE = "claims.json"


class ClaimLedgerError(RuntimeError):
    """Ledger unreadable or inconsistent — fail closed, never reset silently."""


class ClaimConflict(ClaimLedgerError):
    """A concurrent writer won the race (non-fast-forward); re-read and retry."""


def _default_runner(cmd: list, **kwargs: Any) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.setdefault("GIT_AUTHOR_NAME", "claim-lane")
    env.setdefault("GIT_AUTHOR_EMAIL", "claim-lane@localhost")
    env.setdefault("GIT_COMMITTER_NAME", env["GIT_AUTHOR_NAME"])
    env.setdefault("GIT_COMMITTER_EMAIL", env["GIT_AUTHOR_EMAIL"])
    return subprocess.run(cmd, capture_output=True, text=True, env=env, **kwargs)


Runner = Callable[..., subprocess.CompletedProcess]


def get_main_head_sha(remote: str = "origin", runner: Runner = _default_runner) -> str:
    """Latest main HEAD SHA via git ls-remote — zero REST calls."""
    res = runner(["git", "ls-remote", remote, "refs/heads/main"])
    if res.returncode != 0:
        raise RuntimeError(f"git ls-remote failed for remote '{remote}': {res.stderr.strip()}")
    lines = res.stdout.strip().splitlines()
    if not lines:
        raise RuntimeError(f"Could not resolve refs/heads/main on remote '{remote}'")
    return lines[0].split()[0]


def _empty_ledger() -> dict[str, Any]:
    return {"version": 1, "claims": {}}


def _parse_ledger(raw: str) -> dict[str, Any]:
    """Parse ledger JSON; corrupt content is an error, never an empty ledger."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ClaimLedgerError(f"Corrupt claim ledger (invalid JSON): {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("claims"), dict):
        raise ClaimLedgerError("Corrupt claim ledger (missing 'claims' object)")
    return data


class LocalClaimStore:
    """Ledger in a local JSON file; version = content hash (optimistic lock)."""

    def __init__(self, ledger_path: Path):
        self.ledger_path = ledger_path

    def read(self) -> tuple[dict[str, Any], str | None]:
        if not self.ledger_path.exists():
            return _empty_ledger(), None
        raw = self.ledger_path.read_text(encoding="utf-8")
        return _parse_ledger(raw), hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def write(self, data: dict[str, Any], expected_version: str | None) -> str:
        _, current = self.read()
        if current != expected_version:
            raise ClaimConflict("Local claim ledger changed concurrently")
        raw = json.dumps(data, indent=2, ensure_ascii=False)
        temp_path = self.ledger_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, self.ledger_path)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class GitRefClaimStore:
    """Option A: ledger as claims.json on refs/coordination/claims.

    Read: fetch the ref, ``git show <ref>:claims.json``.
    Write: build blob/tree/commit on top of the read commit and push with a
    strict fast-forward — a non-fast-forward rejection raises ClaimConflict,
    which is the atomic double-claim protection.
    """

    def __init__(
        self,
        repo_dir: Path,
        remote: str = "origin",
        ref: str = CLAIMS_REF,
        runner: Runner = _default_runner,
    ):
        self.repo_dir = Path(repo_dir)
        self.remote = remote
        self.ref = ref
        self.runner = runner

    def _git(self, *args: str, input_text: str | None = None) -> subprocess.CompletedProcess:
        res = self.runner(["git", "-C", str(self.repo_dir), *args], input=input_text)
        return res

    def _git_checked(self, *args: str, input_text: str | None = None) -> str:
        res = self._git(*args, input_text=input_text)
        if res.returncode != 0:
            raise ClaimLedgerError(f"git {' '.join(args[:1])} failed: {res.stderr.strip()}")
        return res.stdout.strip()

    def read(self) -> tuple[dict[str, Any], str | None]:
        fetch = self._git("fetch", self.remote, f"+{self.ref}:{self.ref}")
        if fetch.returncode != 0:
            # A missing remote ref is a legitimate empty ledger; other fetch
            # failures (network, auth) are errors, not an empty ledger.
            probe = self._git("ls-remote", self.remote, self.ref)
            if probe.returncode == 0 and not probe.stdout.strip():
                return _empty_ledger(), None
            raise ClaimLedgerError(f"git fetch of {self.ref} failed: {fetch.stderr.strip()}")
        base = self._git_checked("rev-parse", self.ref)
        raw = self._git_checked("show", f"{self.ref}:{CLAIMS_FILE}")
        return _parse_ledger(raw), base

    def write(self, data: dict[str, Any], expected_version: str | None) -> str:
        raw = json.dumps(data, indent=2, ensure_ascii=False)
        blob = self._git_checked("hash-object", "-w", "--stdin", input_text=raw)
        tree_input = f"100644 blob {blob}\t{CLAIMS_FILE}\n"
        tree = self._git_checked("mktree", input_text=tree_input)
        commit_args = ["commit-tree", tree, "-m", "claims: update ledger (EFF-11)"]
        if expected_version:
            commit_args += ["-p", expected_version]
        commit = self._git_checked(*commit_args)
        push = self._git("push", self.remote, f"{commit}:{self.ref}")
        if push.returncode != 0:
            raise ClaimConflict(
                f"Non-fast-forward or failed push to {self.ref}: {push.stderr.strip()}"
            )
        return commit


class ClaimLedger:
    """Claim operations on top of a store (local file or git ref)."""

    def __init__(self, store: LocalClaimStore | GitRefClaimStore):
        self.store = store

    def load_claims(self) -> dict[str, Any]:
        data, _ = self.store.read()
        return data

    def _mutate(self, fn: Callable[[dict[str, Any]], bool]) -> bool:
        """Read-modify-write with optimistic-concurrency retries."""
        last_conflict: ClaimConflict | None = None
        for _ in range(3):
            data, version = self.store.read()
            if not fn(data):
                return False
            try:
                self.store.write(data, version)
                return True
            except ClaimConflict as exc:
                last_conflict = exc
        raise ClaimLedgerError(f"Claim update kept losing races: {last_conflict}")

    def acquire_claim(
        self,
        issue_id: str,
        lane_id: str,
        branch: str,
        base_sha: str,
        interface: str | None = None,
    ) -> bool:
        """Acquire a claim; False when another lane holds the issue/interface."""
        result: dict[str, bool] = {}

        def _apply(data: dict[str, Any]) -> bool:
            claims = data.setdefault("claims", {})
            existing = claims.get(issue_id)
            if (
                existing
                and existing.get("state") == "ACTIVE"
                and existing.get("lane_id") != lane_id
            ):
                result["ok"] = False
                return False
            if interface:
                for other_id, other in claims.items():
                    if (
                        other_id != issue_id
                        and other.get("state") == "ACTIVE"
                        and other.get("interface") == interface
                        and other.get("lane_id") != lane_id
                    ):
                        result["ok"] = False
                        return False
            claims[issue_id] = {
                "lane_id": lane_id,
                "branch": branch,
                "base_sha": base_sha,
                "state": "ACTIVE",
                **({"interface": interface} if interface else {}),
            }
            result["ok"] = True
            return True

        self._mutate(_apply)
        return result.get("ok", False)

    def release_claim(self, issue_id: str, lane_id: str) -> bool:
        """Release a claim held by lane_id; False when not held by it."""
        result: dict[str, bool] = {}

        def _apply(data: dict[str, Any]) -> bool:
            claims = data.get("claims", {})
            existing = claims.get(issue_id)
            if (
                existing
                and existing.get("lane_id") == lane_id
                and existing.get("state") == "ACTIVE"
            ):
                existing["state"] = "RELEASED"
                result["ok"] = True
                return True
            result["ok"] = False
            return False

        self._mutate(_apply)
        return result.get("ok", False)


def render_claims_table(data: dict[str, Any]) -> str:
    """Compact markdown table of ACTIVE claims (coordination-issue mirror)."""
    lines = ["| Issue | Lane | Branch | Base | Interface |", "|---|---|---|---|---|"]
    active = [
        (issue_id, c)
        for issue_id, c in sorted(data.get("claims", {}).items())
        if c.get("state") == "ACTIVE"
    ]
    if not active:
        lines.append("| — | — | — | — | — |")
    for issue_id, c in active:
        lines.append(
            f"| #{issue_id} | {c.get('lane_id', '')} | {c.get('branch', '')} | "
            f"{c.get('base_sha', '')} | {c.get('interface', '')} |"
        )
    return "\n".join(lines)


def _default_store(args: list) -> LocalClaimStore | GitRefClaimStore:
    if "--local" in args:
        idx = args.index("--local")
        return LocalClaimStore(Path(args[idx + 1]))
    return GitRefClaimStore(Path.cwd())


def main(argv: list | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("Usage: claim_lane.py [head|acquire|release|list|table] ... [--local <path>]")
        return 1
    cmd = args[0]
    positional = [a for a in args[1:] if not a.startswith("--")]
    # Drop the value of --local from positionals.
    if "--local" in args:
        idx = args.index("--local")
        positional = [a for a in positional if a != args[idx + 1]]

    if cmd == "head":
        print(get_main_head_sha())
        return 0
    ledger = ClaimLedger(_default_store(args))
    if cmd == "acquire" and len(positional) >= 4:
        issue_id, lane_id, branch, base_sha = positional[:4]
        interface = positional[4] if len(positional) >= 5 else None
        ok = ledger.acquire_claim(issue_id, lane_id, branch, base_sha, interface=interface)
        print("ACQUIRED" if ok else "BLOCKED")
        if ok:
            print(render_claims_table(ledger.load_claims()))
        return 0 if ok else 1
    if cmd == "release" and len(positional) >= 2:
        issue_id, lane_id = positional[:2]
        ok = ledger.release_claim(issue_id, lane_id)
        print("RELEASED" if ok else "NOT_FOUND")
        if ok:
            print(render_claims_table(ledger.load_claims()))
        return 0 if ok else 1
    if cmd in ("list", "table"):
        print(render_claims_table(ledger.load_claims()))
        return 0
    print("Invalid arguments")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

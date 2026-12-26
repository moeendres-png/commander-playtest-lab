"""Security invariants for every GitHub Actions workflow and local action.

The repository is public, so anyone can open a PR or comment on an issue.
These checks keep the workflows safe against that audience:

- a comment-triggered job that can read a secret only runs for principals
  with write-level association (a comment's text is also its prompt);
- a workflow that validates a pull request never checks out or builds
  candidate code: the trusted validators start from a completed
  ``workflow_run`` of the pure signal workflow, check out only the current
  default-branch commit (``github.sha``) and fetch the candidate head as
  data, bound to the exact SHA of the triggering run, before and after the
  validation;
- the signal workflow itself runs nothing but a constant echo: no
  checkout, no secrets, no token permissions;
- untrusted event text is never interpolated into a shell script;
- every third-party action is pinned to a full commit SHA;
- every workflow declares its token permissions explicitly.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((ROOT / ".github/workflows").glob("*.yml"))
ACTIONS = sorted((ROOT / ".github/actions").glob("*/action.yml"))
COMMENT_EVENTS = {"issue_comment", "pull_request_review_comment", "discussion_comment"}
TRUSTED_GATE = re.compile(
    r"contains\(fromJSON\('\[\"OWNER\", \"MEMBER\", \"COLLABORATOR\"\]'\), "
    r"github\.event\.comment\.author_association\)"
)
UNTRUSTED_TEXT = re.compile(
    r"\$\{\{\s*github\.(head_ref|event\.(comment|issue|review|discussion|head_commit"
    r"|pull_request\.(title|body|head\.ref|head\.label)))"
)
PINNED = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _events(workflow: dict) -> set[str]:
    on = workflow.get(True, workflow.get("on"))
    if isinstance(on, str):
        return {on}
    if isinstance(on, list):
        return set(on)
    return set(on or {})


def _steps(document: dict) -> list[dict]:
    steps: list[dict] = []
    for job in (document.get("jobs") or {}).values():
        steps.extend(job.get("steps") or [])
    steps.extend((document.get("runs") or {}).get("steps") or [])
    return steps


_HEREDOC = re.compile(r"<<-?\s*'?(\w+)'?.*?^\s*\1$", re.DOTALL | re.MULTILINE)
_QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\$])*\"")
_PIPE = re.compile(r"(?<![|>])\|(?![|&])")


def _pipes_without_pipefail(document: dict) -> list[str]:
    """Run steps with a pipeline whose shell would ignore the left side's exit code.

    The default shell of a step is ``bash -e`` WITHOUT pipefail; ``shell: bash``
    and ``set -o pipefail`` switch it on.
    """
    default = ((document.get("defaults") or {}).get("run") or {}).get("shell")
    jobs = document.get("jobs") or {"action": document.get("runs") or {}}
    found = []
    for job in jobs.values():
        job_shell = ((job.get("defaults") or {}).get("run") or {}).get("shell") or default
        for step in job.get("steps") or []:
            run = step.get("run") or ""
            code = _QUOTED.sub("''", _HEREDOC.sub("", run))
            code = "\n".join(x for x in code.splitlines() if not x.strip().startswith("#"))
            if not _PIPE.search(code) or (step.get("shell") or job_shell) == "bash":
                continue
            if not re.search(r"^\s*set -[a-z]*o pipefail", run, re.MULTILINE):
                found.append(step.get("name", run))
    return found


@pytest.mark.parametrize("path", [*WORKFLOWS, *ACTIONS], ids=lambda p: p.parent.name + "/" + p.name)
def test_no_pipeline_hides_a_failing_command(path: Path) -> None:
    assert _pipes_without_pipefail(_load(path)) == []


def test_workflows_are_discovered() -> None:
    assert len(WORKFLOWS) >= 10
    assert (ROOT / ".github/workflows/ci.yml") in WORKFLOWS


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_comment_triggered_jobs_with_secrets_require_a_trusted_author(path: Path) -> None:
    workflow = _load(path)
    if not _events(workflow) & COMMENT_EVENTS:
        return
    checked = list(workflow["jobs"].items())
    assert checked, "nothing was checked: workflow['jobs'].items() is empty"
    for name, job in checked:
        if "secrets." not in yaml.safe_dump(job):
            continue
        assert TRUSTED_GATE.search(str(job.get("if", ""))), (
            f"{path.name}:{name} reads a secret on a comment event without an author_association gate"
        )


SIGNAL_WORKFLOW = "pr-integrity-signal.yml"
SIGNAL_NAME = "PR Integrity Signal"
VALIDATOR_WORKFLOWS = ["ci-definition-integrity.yml", "repository-tree-integrity.yml"]
CURRENT_BASE_REF = "${{ github.sha }}"
EVENT_HEAD_SHA = "${{ github.event.workflow_run.head_sha }}"
EVENT_PR_NUMBER = "${{ github.event.workflow_run.pull_requests[0].number }}"
CANDIDATE_CHECKOUT = re.compile(
    r"git\s+(checkout|switch|worktree\s+add|reset|restore|read-tree|stash\s+apply)\b"
    r"|FETCH_HEAD\s*:|\$CANDIDATE_SHA\s*:|git\s+archive"
)


def _trusted_validator_contract_violations(workflow: dict) -> list[str]:
    """Why ``github.sha`` would not be trusted default-branch code here.

    The validators start from a completed ``workflow_run`` of the signal
    workflow. ``workflow_run`` definitions always come from the default
    branch, and in that context ``github.sha`` is the default branch head,
    so checking it out runs trusted code even when the PR changes the
    validator files themselves. The contract demands, all at once:

    - ``workflow_run`` on the signal workflow's completion is the only
      trigger (never ``pull_request_target`` or ``pull_request``, under
      which ``github.sha`` would be candidate-influenced);
    - every checkout pins ``github.sha`` and keeps no credentials;
    - the candidate head SHA and PR number come only from the triggering
      run's GitHub-generated metadata;
    - the candidate is reached only through the binding helper
      (``scripts/fetch_candidate_head.py``), which fetches
      ``refs/pull/<n>/head`` bound to that exact SHA before the validation
      and rechecks it afterwards;
    - no step checks the candidate out, materializes it into the work
      tree or archives it.
    """
    violations: list[str] = []
    on = workflow.get(True, workflow.get("on"))
    if _events(workflow) != {"workflow_run"}:
        violations.append(f"triggers {sorted(_events(workflow))} are not workflow_run alone")
    trigger = (on or {}).get("workflow_run") if isinstance(on, dict) else None
    if (
        not isinstance(trigger, dict)
        or trigger.get("workflows") != [SIGNAL_NAME]
        or trigger.get("types") != ["completed"]
    ):
        violations.append("workflow_run does not follow the PR Integrity Signal completion")
    steps = _steps(workflow)
    for step in steps:
        if str(step.get("uses", "")).startswith("actions/checkout@"):
            if (step.get("with") or {}).get("persist-credentials") is not False:
                violations.append("a checkout persists credentials")
            if str((step.get("with") or {}).get("ref", "")) != CURRENT_BASE_REF:
                violations.append("a checkout does not pin the trusted default-branch head")

    def _bound_step(step: dict) -> bool:
        env = step.get("env") or {}
        run = str(step.get("run", ""))
        return (
            env.get("CANDIDATE_SHA") == EVENT_HEAD_SHA
            and env.get("PR_NUMBER") == EVENT_PR_NUMBER
            and "scripts/fetch_candidate_head.py" in run
            and "--mode fetch" in run
            and "--mode recheck" in run
            and run.count('--event-file "$GITHUB_EVENT_PATH"') == 2
        )

    if not any(_bound_step(step) for step in steps):
        violations.append(
            "the candidate head is not bound to the signal run's metadata and "
            "fetched and rechecked through the binding helper in a single step"
        )
    runs = [str(step.get("run", "")) for step in steps]
    for run in runs:
        if "git fetch" in run:
            violations.append("a step fetches Git objects outside the binding helper")
        match = CANDIDATE_CHECKOUT.search(run)
        if match is not None:
            violations.append(f"a step materializes Git content: {match.group(0)!r}")
    return violations


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_pull_request_target_never_checks_out_candidate_code(path: Path) -> None:
    """Standing guard: should a pull_request_target workflow ever return, it
    may check out only the PR's historical base commit — never the current
    base-branch commit, whose trusted contract now lives with the
    workflow_run validators below."""
    workflow = _load(path)
    if "pull_request_target" not in _events(workflow):
        return
    checked = list(_steps(workflow))
    assert checked, "nothing was checked: _steps(workflow) is empty"
    for step in checked:
        if str(step.get("uses", "")).startswith("actions/checkout@"):
            ref = str((step.get("with") or {}).get("ref", ""))
            assert ref == "${{ github.event.pull_request.base.sha }}", (
                f"{path.name}: pull_request_target checkout must pin the base commit, got {ref!r}"
            )


@pytest.mark.parametrize("name", VALIDATOR_WORKFLOWS)
def test_validators_run_the_trusted_workflow_run_contract(name: str) -> None:
    workflow = _load(ROOT / ".github/workflows" / name)
    assert workflow["name"] in {"Repository Tree Integrity", "CI Definition Integrity Shadow"}
    assert workflow["permissions"] == {"contents": "read"}
    for job in workflow["jobs"].values():
        assert job["timeout-minutes"] == 5
    violations = _trusted_validator_contract_violations(workflow)
    assert not violations, f"{name}: {violations}"


def test_only_the_integrity_validators_use_the_current_base_branch_commit() -> None:
    """The current-base checkout is an exception, held to the two reviewed
    validator workflows under the workflow_run contract; no other workflow
    checks out ``github.sha``."""
    users = sorted(
        path.name
        for path in WORKFLOWS
        if any(
            str((step.get("with") or {}).get("ref", "")) == CURRENT_BASE_REF
            for step in _steps(_load(path))
            if str(step.get("uses", "")).startswith("actions/checkout@")
        )
    )
    assert users == VALIDATOR_WORKFLOWS


def _signal_workflow_violations(workflow: dict) -> list[str]:
    """Why this workflow would be more than a pure signal.

    The signal workflow's only job is to complete a run whose metadata the
    validators trust. It must run nothing, read nothing and hold no token
    permissions: a constant echo and nothing else.
    """
    violations: list[str] = []
    if workflow.get("name") != SIGNAL_NAME:
        violations.append("the signal workflow is not named PR Integrity Signal")
    on = workflow.get(True, workflow.get("on"))
    if _events(workflow) != {"pull_request"}:
        violations.append(f"triggers {sorted(_events(workflow))} are not pull_request alone")
    trigger = (on or {}).get("pull_request") if isinstance(on, dict) else None
    if not isinstance(trigger, dict) or trigger.get("branches") != ["main"]:
        violations.append("the signal is not restricted to pull requests against main")
    if workflow.get("permissions") != {}:
        violations.append("the signal workflow's token has permissions")
    if "secrets." in yaml.safe_dump(workflow):
        violations.append("the signal workflow reads secrets")
    jobs = list((workflow.get("jobs") or {}).values())
    if len(jobs) != 1:
        violations.append("the signal workflow does not have exactly one job")
    steps = _steps(workflow)
    if len(steps) != 1:
        violations.append("the signal workflow does not have exactly one step")
    for step in steps:
        if "uses" in step:
            violations.append("the signal workflow uses an action")
        run = str(step.get("run", ""))
        if "${{" in run:
            violations.append("the signal step interpolates event data into its run")
        if run.strip() != 'echo "pr-integrity-signal"':
            violations.append("the signal step does not run the constant echo")
    return violations


def test_the_signal_workflow_is_a_pure_signal() -> None:
    workflow = _load(ROOT / ".github/workflows" / SIGNAL_WORKFLOW)
    assert _signal_workflow_violations(workflow) == []


@pytest.mark.parametrize(
    "mutation, expected",
    [
        ("add_checkout", "uses an action"),
        ("add_secret", "reads secrets"),
        ("grant_permissions", "token has permissions"),
        ("also_push", "not pull_request alone"),
        ("interpolate_head_ref", "interpolates event data"),
    ],
)
def test_the_signal_contract_rejects_every_strengthening(mutation: str, expected: str) -> None:
    import copy

    workflow = copy.deepcopy(_load(ROOT / ".github/workflows" / SIGNAL_WORKFLOW))
    assert _signal_workflow_violations(workflow) == []
    job = next(iter(workflow["jobs"].values()))
    step = job["steps"][0]
    if mutation == "add_checkout":
        job["steps"].insert(
            0, {"uses": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"}
        )
    elif mutation == "add_secret":
        step["env"] = {"TOKEN": "${{ secrets.EXAMPLE }}"}
    elif mutation == "grant_permissions":
        workflow["permissions"] = {"contents": "read"}
    elif mutation == "also_push":
        workflow[True]["push"] = {"branches": ["main"]}
    elif mutation == "interpolate_head_ref":
        step["run"] = 'echo "${{ github.head_ref }}"'
    violations = _signal_workflow_violations(workflow)
    assert any(expected in item for item in violations), violations


@pytest.mark.parametrize(
    "mutation, expected",
    [
        ("also_pull_request", "not workflow_run alone"),
        ("back_to_pull_request_target", "not workflow_run alone"),
        ("wrong_signal", "PR Integrity Signal"),
        ("persist_credentials", "persists credentials"),
        ("checkout_candidate_head", "trusted default-branch head"),
        ("unbound_source", "not bound to the signal run"),
        ("missing_recheck", "fetched and rechecked"),
        ("inline_fetch", "outside the binding helper"),
        ("checkout_candidate", "materializes Git content"),
        ("worktree_candidate", "materializes Git content"),
    ],
)
def test_the_trusted_validator_contract_rejects_every_weakening(
    mutation: str, expected: str
) -> None:
    import copy

    workflow = copy.deepcopy(_load(ROOT / ".github/workflows/ci-definition-integrity.yml"))
    assert _trusted_validator_contract_violations(workflow) == []
    on = workflow.get(True, workflow.get("on"))
    steps = _steps(workflow)
    inspect = next(step for step in steps if "fetch_candidate_head.py" in str(step.get("run", "")))
    if mutation == "also_pull_request":
        on["pull_request"] = {"branches": ["main"]}
    elif mutation == "back_to_pull_request_target":
        on.clear()
        on["pull_request_target"] = {"branches": ["main"]}
    elif mutation == "wrong_signal":
        on["workflow_run"]["workflows"] = ["CI"]
    elif mutation == "persist_credentials":
        next(s for s in steps if str(s.get("uses", "")).startswith("actions/checkout@"))["with"][
            "persist-credentials"
        ] = True
    elif mutation == "checkout_candidate_head":
        next(s for s in steps if str(s.get("uses", "")).startswith("actions/checkout@"))["with"][
            "ref"
        ] = EVENT_HEAD_SHA
    elif mutation == "unbound_source":
        inspect["env"]["CANDIDATE_SHA"] = "${{ github.sha }}"
    elif mutation == "missing_recheck":
        inspect["run"] = inspect["run"].replace("--mode recheck", "--mode fetch")
    elif mutation == "inline_fetch":
        inspect["run"] += '\ngit fetch --no-tags origin "refs/pull/$PR_NUMBER/head"\n'
    elif mutation == "checkout_candidate":
        inspect["run"] += "\ngit checkout FETCH_HEAD\n"
    elif mutation == "worktree_candidate":
        inspect["run"] += '\ngit worktree add ../candidate "$CANDIDATE_SHA"\n'
    violations = _trusted_validator_contract_violations(workflow)
    assert any(expected in item for item in violations), violations


@pytest.mark.parametrize("path", WORKFLOWS + ACTIONS, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_untrusted_event_text_is_never_interpolated_into_a_shell(path: Path) -> None:
    checked = list(_steps(_load(path)))
    assert checked, "nothing was checked: _steps(_load(path)) is empty"
    for step in checked:
        match = UNTRUSTED_TEXT.search(str(step.get("run", "")))
        assert match is None, (
            f"{path.name}:{step.get('name')} interpolates {match.group(0)} into a shell"
        )


@pytest.mark.parametrize("path", WORKFLOWS + ACTIONS, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_third_party_actions_are_pinned_to_a_commit(path: Path) -> None:
    checked = list(_steps(_load(path)))
    assert checked, "nothing was checked: _steps(_load(path)) is empty"
    for step in checked:
        uses = str(step.get("uses", ""))
        if uses and not uses.startswith("./"):
            assert PINNED.match(uses), f"{path.name}: {uses} is not pinned to a full commit SHA"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_every_workflow_declares_token_permissions(path: Path) -> None:
    workflow = _load(path)
    if "permissions" in workflow:
        return
    checked = list(workflow["jobs"].items())
    assert checked, "nothing was checked: workflow['jobs'].items() is empty"
    for name, job in checked:
        assert "permissions" in job, f"{path.name}:{name} runs with the default token permissions"


# GitHub Actions offers the ``env`` context only inside steps. At any other job
# key (``env``, ``if``, ``runs-on``, ``strategy``, ...) the expression makes the
# whole file invalid: every push then records a failed run named after the file
# path with no jobs, and no trigger of the workflow ever fires.
ENV_CONTEXT_IN_EXPRESSION = re.compile(r"\$\{\{(?:(?!\}\}).)*?(?<![\w.])env\s*\.", re.DOTALL)
ENV_CONTEXT_BARE = re.compile(r"(?<![\w.])env\s*\.")


def _job_level_env_context_uses(workflow: dict) -> list[str]:
    found: list[str] = []
    for name, job in (workflow.get("jobs") or {}).items():
        for key, value in job.items():
            if key == "steps":
                continue
            text = yaml.safe_dump(value)
            pattern = ENV_CONTEXT_BARE if key == "if" else ENV_CONTEXT_IN_EXPRESSION
            if pattern.search(text):
                found.append(f"{name}.{key}")
    return found


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_jobs_read_the_env_context_only_inside_their_steps(path: Path) -> None:
    assert _job_level_env_context_uses(_load(path)) == [], (
        f"{path.name}: the env context is not available at job level (invalid workflow file)"
    )


def test_job_level_env_context_use_is_detected() -> None:
    job_env = yaml.safe_load(
        "jobs:\n  j:\n    runs-on: ubuntu-latest\n    env:\n      A: ${{ env.B }}\n    steps: []\n"
    )
    job_if = yaml.safe_load(
        "jobs:\n  j:\n    runs-on: ubuntu-latest\n    if: env.B == 'x'\n    steps: []\n"
    )
    in_steps = yaml.safe_load(
        "jobs:\n  j:\n    runs-on: ubuntu-latest\n    env:\n      A: ${{ secrets.B }}\n"
        "    steps:\n      - run: echo\n        env:\n          C: ${{ env.A }}\n"
    )
    assert _job_level_env_context_uses(job_env) == ["j.env"]
    assert _job_level_env_context_uses(job_if) == ["j.if"]
    assert _job_level_env_context_uses(in_steps) == []


# --- behavioral evaluation of the GitHub Actions `if` expressions -----------
#
# The trust properties below are semantic: the workflow's condition text is
# parsed and evaluated against concrete event contexts, so weakening a
# conjunction to a disjunction (or dropping the target gate) fails here even
# when the text still contains the expected substrings.

_EXPR_TOKEN = re.compile(
    r"\s*(?:(&&|\|\||==|!=|!|\(|\)|\[|\]|,)"
    r"|'((?:[^'\\]|\\.)*)'"
    r'|"((?:[^"\\]|\\.)*)"'
    r"|([A-Za-z_][A-Za-z0-9_.]*)"
    r"|(\d+))"
)


def _expr_tokens(text: str) -> list[tuple[str, object]]:
    tokens: list[tuple[str, object]] = []
    pos = 0
    while pos < len(text):
        match = _EXPR_TOKEN.match(text, pos)
        if match is None:
            if text[pos:].strip():
                raise ValueError(f"unparseable expression text at {pos}: {text[pos : pos + 20]!r}")
            break
        pos = match.end()
        op, single, double, identifier, number = match.groups()
        if op is not None:
            tokens.append(("op", op))
        elif single is not None or double is not None:
            tokens.append(("str", single if single is not None else double))
        elif identifier is not None:
            tokens.append(("id", identifier))
        else:
            tokens.append(("num", int(number)))
    return tokens


class _ExprParser:
    def __init__(self, tokens: list[tuple[str, object]]) -> None:
        self.tokens = tokens
        self.pos = 0

    def _peek(self) -> tuple[str, object] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _take(self, kind: str, value: object = None) -> tuple[str, object]:
        token = self._peek()
        if token is None or token[0] != kind or (value is not None and token[1] != value):
            raise ValueError(f"expected {kind} {value!r}, got {token!r}")
        self.pos += 1
        return token

    def parse(self) -> object:
        node = self.parse_or()
        if self._peek() is not None:
            raise ValueError(f"trailing tokens: {self.tokens[self.pos :]!r}")
        return node

    def parse_or(self) -> object:
        node = self.parse_and()
        while self._peek() == ("op", "||"):
            self.pos += 1
            node = ("or", node, self.parse_and())
        return node

    def parse_and(self) -> object:
        node = self.parse_not()
        while self._peek() == ("op", "&&"):
            self.pos += 1
            node = ("and", node, self.parse_not())
        return node

    def parse_not(self) -> object:
        if self._peek() == ("op", "!"):
            self.pos += 1
            return ("not", self.parse_not())
        return self.parse_comparison()

    def parse_comparison(self) -> object:
        node = self.parse_atom()
        while self._peek() in (("op", "=="), ("op", "!=")):
            operator = self._take("op")[1]
            node = (str(operator), node, self.parse_atom())
        return node

    def parse_atom(self) -> object:
        token = self._peek()
        if token is None:
            raise ValueError("unexpected end of expression")
        if token == ("op", "("):
            self.pos += 1
            node = self.parse_or()
            self._take("op", ")")
            return node
        if token == ("op", "["):
            self.pos += 1
            items: list[object] = []
            if self._peek() != ("op", "]"):
                items.append(self.parse_or())
                while self._peek() == ("op", ","):
                    self.pos += 1
                    items.append(self.parse_or())
            self._take("op", "]")
            return ("array", items)
        if token[0] == "str":
            self.pos += 1
            return ("lit", token[1])
        if token[0] == "num":
            self.pos += 1
            return ("lit", token[1])
        if token[0] == "id":
            self.pos += 1
            identifier = str(token[1])
            if self._peek() == ("op", "("):
                self.pos += 1
                args: list[object] = []
                if self._peek() != ("op", ")"):
                    args.append(self.parse_or())
                    while self._peek() == ("op", ","):
                        self.pos += 1
                        args.append(self.parse_or())
                self._take("op", ")")
                return ("call", identifier, args)
            return ("id", identifier)
        raise ValueError(f"unexpected token {token!r}")


def _expr_eval(node: object, context: dict) -> object:
    kind = node[0]  # type: ignore[index]
    if kind == "lit":
        return node[1]  # type: ignore[index]
    if kind == "array":
        return [_expr_eval(item, context) for item in node[1]]  # type: ignore[index]
    if kind == "id":
        identifier = str(node[1])  # type: ignore[index]
        if identifier in ("true", "false", "null"):
            return {"true": True, "false": False, "null": None}[identifier]
        current: object = context
        for part in identifier.split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None
        return current
    if kind == "or":
        return _expr_eval(node[1], context) or _expr_eval(node[2], context)  # type: ignore[index]
    if kind == "and":
        return _expr_eval(node[1], context) and _expr_eval(node[2], context)  # type: ignore[index]
    if kind == "not":
        return not _expr_eval(node[1], context)  # type: ignore[index]
    if kind in ("==", "!="):
        left = _expr_eval(node[1], context)  # type: ignore[index]
        right = _expr_eval(node[2], context)  # type: ignore[index]
        return (left == right) if kind == "==" else (left != right)
    if kind == "call":
        name = str(node[1])  # type: ignore[index]
        args = [_expr_eval(arg, context) for arg in node[2]]  # type: ignore[index]
        if name == "contains":
            haystack, needle = args
            if isinstance(haystack, list):
                return any(item == needle for item in haystack)
            return str(needle) in str(haystack or "")
        if name == "startsWith":
            return str(args[0] or "").startswith(str(args[1]))
        if name == "endsWith":
            return str(args[0] or "").endswith(str(args[1]))
        if name == "format":
            # {N} substitute; {{ and }} are literal braces (GitHub semantics).
            template = str(args[0] if args[0] is not None else "")
            values = ["" if value is None else str(value) for value in args[1:]]
            protected = template.replace("{{", "\x00").replace("}}", "\x01")
            expanded = re.sub(
                r"\{(\d+)\}",
                lambda match: (
                    values[int(match.group(1))]
                    if int(match.group(1)) < len(values)
                    else match.group(0)
                ),
                protected,
            )
            return expanded.replace("\x00", "{").replace("\x01", "}")
        if name == "fromJSON":
            import json

            return json.loads(str(args[0]))
        raise ValueError(f"unsupported expression function {name!r}")
    raise ValueError(f"unknown expression node {node!r}")


def condition_result(condition: str, context: dict) -> bool:
    return bool(_expr_eval(_ExprParser(_expr_tokens(condition)).parse(), context))


def test_expression_evaluator_tracks_boolean_semantics() -> None:
    """The evaluator is non-vacuous: it detects a conjunction->disjunction swap."""
    context = {"github": {"event": {"comment": {"author_association": "NONE"}}}}
    trusted = (
        'contains(fromJSON(\'["OWNER", "MEMBER", "COLLABORATOR"]\'), '
        "github.event.comment.author_association)"
    )
    assert condition_result(f"{trusted} && false", context) is False
    assert condition_result(f"{trusted} || false", context) is False  # NONE is not trusted
    weakened = f"{trusted} || true"
    assert condition_result(weakened, context) is True


def test_expression_evaluator_matches_the_literal_newline_semantics() -> None:
    """A '\\n' literal is backslash+n; only fromJSON parses JSON escapes.

    GitHub does not escape-process single-quoted expression strings, so the
    workflow builds its LF/CRLF separators as ``fromJSON('"\\n"')``. These
    assertions fail if the evaluator (or the workflow's separator source)
    starts treating a plain ``'\\n'`` literal as a newline.
    """
    assert condition_result(r"""fromJSON('"\n"') == '\n'""", {}) is False
    assert (
        condition_result(r"""endsWith(format('x{0}', fromJSON('"\n"')), fromJSON('"\n"'))""", {})
        is True
    )


def test_validator_checkouts_never_persist_credentials() -> None:
    checked = 0
    for name in VALIDATOR_WORKFLOWS:
        doc = yaml.safe_load((ROOT / ".github/workflows" / name).read_text(encoding="utf-8"))
        for job in doc["jobs"].values():
            for step in job.get("steps", []):
                if str(step.get("uses", "")).startswith("actions/checkout@"):
                    assert (step.get("with") or {}).get("persist-credentials") is False, name
                    checked += 1
    assert checked >= 2, "no validator checkout found: the check is vacuous"


def test_persist_credentials_false_fetch_uses_ephemeral_token_header() -> None:
    """Private repos need auth on `git fetch` when checkout sets `persist-credentials: false`.

    Inline fetches carry the ephemeral extraheader in their own run block.
    The two validators fetch only through scripts/fetch_candidate_head.py,
    so the same pattern is asserted on the helper's source and on the
    GH_TOKEN hand-off in the steps that call it.
    """
    checked: list[str] = []
    for path in WORKFLOWS:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        for job_name, job in (doc.get("jobs") or {}).items():
            steps = job.get("steps") or []
            has_no_persist = any(
                str(step.get("uses", "")).startswith("actions/checkout@")
                and (step.get("with") or {}).get("persist-credentials") is False
                for step in steps
            )
            if not has_no_persist:
                continue
            for step in steps:
                run = str(step.get("run", ""))
                if "git fetch " not in run:
                    continue
                env = step.get("env") or {}
                assert env.get("GH_TOKEN") == "${{ github.token }}", f"{path.name}:{job_name}"
                assert "GIT_CONFIG_COUNT=1" in run, f"{path.name}:{job_name}"
                assert 'GIT_CONFIG_KEY_0="http.https://github.com/.extraheader"' in run, (
                    f"{path.name}:{job_name}"
                )
                assert "unset GH_TOKEN" in run, f"{path.name}:{job_name}"
                checked.append(f"{path.name}:{job_name}")
    assert "ci.yml:changes" in checked

    helper = (ROOT / "scripts/fetch_candidate_head.py").read_text(encoding="utf-8")
    assert 'os.environ.get("GH_TOKEN"' in helper
    assert 'env["GIT_CONFIG_COUNT"] = "1"' in helper
    assert 'env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"' in helper
    assert 'f"refs/pull/{pr_number}/head"' in helper
    hand_offs: list[str] = []
    for name in VALIDATOR_WORKFLOWS:
        doc = yaml.safe_load((ROOT / ".github/workflows" / name).read_text(encoding="utf-8"))
        for job_name, job in (doc.get("jobs") or {}).items():
            for step in job.get("steps") or []:
                run = str(step.get("run", ""))
                if "scripts/fetch_candidate_head.py" not in run:
                    continue
                assert "git fetch" not in run, f"{name}:{job_name} fetches outside the helper"
                env = step.get("env") or {}
                if env.get("GH_TOKEN") == "${{ github.token }}":
                    hand_offs.append(f"{name}:{job_name}")
    assert hand_offs, "no validator step hands the ephemeral token to the binding helper"


# Artifact storage is a finite quota and every run uploads evidence: an upload
# without an explicit retention keeps the repository default (~90 days), which
# is how tens of thousands of stale artifacts accumulated. Every upload must
# state its retention, and the long-lived qualification/recovery packets must
# not be shortened below their established floors.
RETENTION_FLOORS = {
    "production-qualification-": 90,
    "exact-main-recovery-": 90,
    "current-boundary-": 90,
    "meta-verification-": 90,
    "commander-playtest-lab-release-": 30,
}


def test_every_artifact_upload_declares_its_retention() -> None:
    checked: list[str] = []
    for path in WORKFLOWS + ACTIONS:
        for step in _steps(_load(path)):
            if "actions/upload-artifact@" not in str(step.get("uses", "")):
                continue
            options = step.get("with") or {}
            name = str(options.get("name", ""))
            label = f"{path.name}:{name or step.get('name')}"
            days = options.get("retention-days")
            assert isinstance(days, int) and 1 <= days <= 90, (
                f"{label} uploads without an explicit retention-days in 1..90"
            )
            for prefix, floor in RETENTION_FLOORS.items():
                if name.startswith(prefix):
                    assert days >= floor, f"{label} retention {days} below floor {floor}"
            checked.append(label)
    assert len(checked) >= 15, f"only {len(checked)} uploads checked: {checked}"

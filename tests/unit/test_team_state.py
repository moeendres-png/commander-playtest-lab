"""team.py: claims and the shared board are computed from comments, never from a stored table."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".claude" / "skills" / "lab-ops" / "scripts" / "team.py"
spec = importlib.util.spec_from_file_location("team_under_test", SCRIPT)
assert spec and spec.loader
team = importlib.util.module_from_spec(spec)
spec.loader.exec_module(team)

NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)


def comment(number, body, *, hour=10, trust="OWNER", issue=team.CLAIM_ISSUE):
    return {
        "id": number,
        "body": body,
        "created_at": f"2026-12-23T{hour:02}:00:00Z",
        "author_association": trust,
        "html_url": f"https://example.test/{number}",
        "issue_url": f"https://api.example.test/issues/{issue}",
    }


def claim(lane, **fields):
    return team.block({"claim": lane, "state": "active", **fields})


@pytest.fixture
def github(monkeypatch):
    """Serves comment lists, single comments and branch heads; records every write."""
    state = {"comments": {}, "pushes": {}, "writes": []}

    def api(path, *, method="GET", body=None):
        if method != "GET":
            state["writes"].append((method, path, body))
            return {"html_url": "https://example.test/new"}
        if "/commits/" in path:
            repo, _, branch = path.partition("/commits/")
            if (repo.split("/")[-1], branch) not in state["pushes"]:
                raise SystemExit(state.get("error", "HTTP 404"))
            date = state["pushes"][(repo.split("/")[-1], branch)]
            return {"commit": {"committer": {"date": date}}}
        if "/issues/comments/" in path:
            number = int(path.rsplit("/", 1)[1])
            every = [c for group in state["comments"].values() for c in group]
            return next(c for c in every if c["id"] == number)
        issue = int(path.split("/issues/")[1].split("/")[0])
        page = int(path.split("&page=")[1].split("&")[0])
        return state["comments"].get(issue, [])[(page - 1) * 100 : page * 100]

    monkeypatch.setattr(team, "api", api)
    monkeypatch.delenv("CLAUDECODE", raising=False)
    return state


def run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["team.py", *argv])
    return team.main()


def test_newest_block_per_lane_wins_and_a_release_ends_it():
    lanes = team.live_claims(
        [
            comment(1, claim("pilots", issues="1, 2", surface="a.py")),
            comment(2, "prose without a block claims nothing"),
            comment(3, claim("ci", issues="3", surface=".github/")),
            comment(4, claim("pilots", issues="2", surface="b.py")),
            comment(5, team.block({"claim": "ci", "state": "released"})),
        ]
    )
    assert list(lanes) == ["pilots"]
    assert lanes["pilots"]["issues"] == "2"


def test_a_takeover_ends_the_named_lane_only():
    lanes = team.live_claims(
        [
            comment(1, claim("old", issues="1")),
            comment(2, claim("other", issues="9")),
            comment(3, claim("new", issues="1", takeover="old", reason="handover")),
        ]
    )
    assert sorted(lanes) == ["new", "other"]


@pytest.mark.parametrize(
    ("left", "right", "meets"),
    [
        ("engine-bridge/**", "engine-bridge/src/Main.java", True),
        ("src/a/", "src/a", True),
        ("src/ab.py", "src/a", False),
        ("docs/", "tests/", False),
        ("src/foo*", "src/foobar.py", True),
        ("src/**/*.py", "src/x/a.py", True),
        ("static/runde.*", "static/runde.js", True),
        ("static/runde.*", "static/spielen.js", False),
        ("**", "a.py", True),
        (".", "a.py", True),
        ("./", "a.py", True),
        ("./src/x/", "src/x/a.py", True),
        ("src\\x", "src/x/a.py", True),
        ("src/x*", "src/", True),
    ],
)
def test_surfaces_meet_on_whole_path_parts(left, right, meets):
    assert team.surfaces_meet(left, right) is meets
    assert team.surfaces_meet(right, left) is meets


def test_comments_of_strangers_never_count(github):
    github["comments"][team.CLAIM_ISSUE] = [
        comment(1, claim("evil", issues="1", surface="AGENTS.md"), trust="NONE"),
        comment(2, claim("evil", issues="1", surface="AGENTS.md"), trust="CONTRIBUTOR"),
    ]
    assert team.claim_lines(NOW) == ["(no live claim)"]


def test_every_page_is_read(github):
    github["comments"][team.CLAIM_ISSUE] = [comment(n, "x") for n in range(1, 101)] + [
        comment(101, claim("late", issues="5", surface="a"), hour=11)
    ]
    assert team.claim_lines(NOW)[0].startswith("late [active] #5")


def test_claim_table_shows_age_missing_push_and_lapse(github):
    old = comment(1, claim("quiet", issues="1", branch="a", surface="x"))
    old["created_at"] = "2026-12-22T10:00:00Z"
    busy = comment(2, claim("busy", issues="2", branch="mage:b", surface="y"))
    busy["created_at"] = "2026-12-22T10:00:00Z"
    github["comments"][team.CLAIM_ISSUE] = [old, busy]
    github["pushes"][("mage", "b")] = "2026-12-23T11:00:00Z"
    first, second = team.claim_lines(NOW)
    assert "last sign 1h ago" in first and "LAPSED" not in first and "no such branch" not in first
    assert "(no such branch on GitHub)" in second and "last sign 26h ago MAY BE LAPSED" in second


def test_a_clash_between_live_claims_is_shown_on_both_lanes(github):
    github["comments"][team.CLAIM_ISSUE] = [
        comment(1, claim("a", issues="7", branch="p", surface="x.py")),
        comment(2, claim("b", issues="7", branch="q", surface="y.py")),
    ]
    clashes = [line for line in team.claim_lines(NOW) if "CONFLICT" in line]
    assert clashes == [
        "  CONFLICT: issue #7 is held by lane b",
        "  CONFLICT: issue #7 is held by lane a",
    ]


def test_claim_refuses_a_held_issue_or_surface_and_posts_nothing(github, monkeypatch):
    github["comments"][team.CLAIM_ISSUE] = [
        comment(1, claim("pilots", issues="7", branch="p", surface="src/pilot/"))
    ]
    args = ["claim", "mine", "--issues", "7,8", "--branch", "b", "--surface", "src/pilot/x.py"]
    with pytest.raises(SystemExit) as refused:
        run(monkeypatch, *args)
    assert "issue #7 is held by lane pilots" in str(refused.value)
    assert "src/pilot/x.py meets src/pilot/ of lane pilots" in str(refused.value)
    with pytest.raises(SystemExit, match="needs --reason"):
        run(monkeypatch, *args, "--takeover", "pilots")
    assert github["writes"] == []
    run(monkeypatch, *args, "--takeover", "pilots", "--reason", "handover in #7")
    ((method, path, body),) = github["writes"]
    assert method == "POST" and path.endswith(f"/issues/{team.CLAIM_ISSUE}/comments")
    assert team.blocks(body["body"])[0]["takeover"] == "pilots"


def test_release_keeps_what_was_held_and_needs_a_live_claim(github, monkeypatch):
    github["comments"][team.CLAIM_ISSUE] = [comment(1, claim("ci", issues="3", branch="b"))]
    run(monkeypatch, "release", "ci", "--next", "merged")
    fields = team.blocks(github["writes"][0][2]["body"])[0]
    assert fields == {
        "claim": "ci",
        "state": "released",
        "issues": "3",
        "branch": "b",
        "next": "merged",
    }
    with pytest.raises(SystemExit, match="no live claim"):
        run(monkeypatch, "pause", "unknown")


def test_a_live_lane_name_is_not_replaced_from_another_branch(github, monkeypatch):
    github["comments"][team.CLAIM_ISSUE] = [
        comment(1, claim("ci", issues="3", branch="a", surface="x"))
    ]
    args = ["claim", "ci", "--issues", "4", "--surface", "y", "--shared", "web.py", "--branch"]
    with pytest.raises(SystemExit, match="lane ci is live on branch a"):
        run(monkeypatch, *args, "b")
    assert github["writes"] == []
    run(monkeypatch, *args, "a")
    assert team.blocks(github["writes"][0][2]["body"])[0]["shared"] == "web.py"


def test_shared_files_are_shown_and_never_refused(github, monkeypatch):
    github["comments"][team.CLAIM_ISSUE] = [
        comment(1, claim("a", issues="1", branch="p", surface="x", shared="web.py"))
    ]
    run(
        monkeypatch,
        "claim",
        "b",
        "--issues",
        "2",
        "--branch",
        "q",
        "--surface",
        "y",
        "--shared",
        "web.py",
    )
    assert len(github["writes"]) == 1
    assert "+ shared web.py" in team.claim_lines(NOW)[0]


def test_a_quoted_example_is_no_claim_and_case_does_not_matter():
    quoted = "````\n" + claim("example", issues="1") + "\n````"
    released = team.block({"claim": "Pilots", "state": "Released"})
    assert team.live_claims([comment(1, quoted)]) == {}
    assert team.live_claims([comment(1, claim("pilots")), comment(2, released)]) == {}


def test_hand_written_remarks_and_braces_are_understood():
    assert team.issues_in("#2484, 2485 (engine part, engine-18)") == ["2484", "2485"]
    paths = team.paths_in("a/{b,c}.py, d/ (local only, for now), e*")
    assert paths == ["a/b.py", "a/c.py", "d/", "e*"]
    assert team.paths_in("x.py y.py; `z.py`") == ["x.py", "y.py", "z.py"]
    assert team.issues_in("2485 (see 1167)") == ["2485"]
    done = team.block({"claim": "x", "state": "done (merged #5)"})
    assert team.live_claims([comment(1, claim("x")), comment(2, done)]) == {}


def test_a_failed_branch_lookup_is_unknown_not_lapsed(github):
    old = comment(1, claim("x", branch="b"))
    old["created_at"] = "2026-12-20T10:00:00Z"
    github["comments"][team.CLAIM_ISSUE] = [old]
    github["error"] = "HTTP 503"
    assert "(push unknown)" in team.claim_lines(NOW)[0]
    assert "LAPSED" not in team.claim_lines(NOW)[0]


def test_state_prints_the_pin_first_and_caps_the_board(github, monkeypatch, capsys):
    github["comments"][team.BOARD_ISSUE] = [entry(n, "lesson", "open") for n in range(1, 24)]
    run(monkeypatch, "state")
    out = capsys.readouterr().out
    assert out.startswith("Engine:\n  engine pin ")
    assert "3 older entries" in out and " T23" in out and " T3\n" not in out


def test_marking_a_comment_with_windows_line_endings_keeps_one_footer():
    body = (team.block({"share": "idea", "status": "open"}) + "\n\nx" + team.FOOTER).replace(
        "\n", "\r\n"
    )
    text = team.marked(body, "done", "", "2026-12-23")
    assert "Generated by" not in text and "status: done" in text


def entry(number, kind, status, topic="pilots"):
    fields = {"share": kind, "topic": topic, "title": f"T{number}", "status": status}
    return comment(number, team.block(fields) + "\n\nbody", issue=team.BOARD_ISSUE)


def test_board_hides_finished_ideas_but_keeps_finished_knowledge(github):
    github["comments"][team.BOARD_ISSUE] = [
        entry(1, "idea", "open"),
        entry(2, "idea", "done"),
        entry(3, "lesson", "done"),
        entry(4, "result", "dropped"),
        entry(5, "nonsense", "open"),
        entry(6, "plan", "taken", topic="ci"),
    ]
    assert [line.split()[0] for line in team.board_lines()] == ["1", "3", "6"]
    assert [line.split()[0] for line in team.board_lines(every=True)] == ["1", "2", "3", "4", "6"]
    assert [line.split()[0] for line in team.board_lines(topic="ci")] == ["6"]
    assert team.board_lines(kind="research") == ["(no entry)"]


def test_share_then_mark_round_trip(github, monkeypatch):
    run(monkeypatch, "share", "idea", "--topic", "ci", "--title", "A: b", "--text", "Why")
    posted = github["writes"].pop()[2]["body"]
    assert team.blocks(posted)[0]["title"] == "A: b"
    github["comments"][team.BOARD_ISSUE] = [comment(9, posted, issue=team.BOARD_ISSUE)]
    run(monkeypatch, "mark", "9", "dropped", "--note", "no gain")
    method, path, body = github["writes"][0]
    assert method == "PATCH" and path.endswith("/issues/comments/9")
    assert team.blocks(body["body"])[0]["status"] == "dropped"
    assert "Why" in body["body"] and body["body"].endswith("dropped:** no gain")


def test_mark_and_show_touch_only_board_entries(github, monkeypatch):
    github["comments"][team.CLAIM_ISSUE] = [comment(1, claim("ci", issues="3"))]
    for argv in (("mark", "1", "done"), ("show", "1")):
        with pytest.raises(SystemExit, match="not a board entry"):
            run(monkeypatch, *argv)
    assert github["writes"] == []


@pytest.mark.parametrize(
    "text",
    [
        "ghp_" + "a" * 36,
        r"see C:\data\x",
        "see /mnt/project-files/x.md",
        "write to someone@example.org",
        "ghr_" + "a" * 36,
        "see file:///srv/x",
        "see ~/notes.md",
        "see `~/notes.md`",
        r"see \\host\share",
        "-----BEGIN " + "PRIVATE KEY-----",
    ],
)
def test_private_text_is_never_posted(github, monkeypatch, text):
    with pytest.raises(SystemExit, match="not posted"):
        run(monkeypatch, "share", "idea", "--topic", "x", "--title", "t", "--text", text)
    assert github["writes"] == []


def test_public_links_and_repository_paths_pass():
    public = "https://github.com/a/b/blob/main/home/x.md docs/tmp/a.md src/home/b.py"
    assert [what for pattern, what in team.PRIVATE if pattern.search(public)] == []
    team.refuse_private(public)


def write_pin_config(repo, *, pin, qualified):
    (repo / "config").mkdir()
    config = {
        "primary_engine": {"commit": pin},
        "architecture_freeze": {
            "current_qualification": {
                "engine_commit": qualified,
                "evidence_epoch": "qualification/current-boundary-epochs/abc-def",
                "lab_commit": "1" * 40,
                "freeze_eligible": True,
            }
        },
    }
    (repo / "config" / "rules_engines.json").write_text(json.dumps(config), encoding="utf-8")


def test_pin_is_read_from_the_pin_authority_and_flagged_when_ahead(tmp_path):
    write_pin_config(tmp_path, pin="a" * 40, qualified="b" * 40)
    lines = team.pin_lines(tmp_path)
    assert lines[0].startswith("engine pin aaaaaaaa; current_qualification epoch abc-def")
    assert any("PIN AHEAD OF QUALIFICATION" in line for line in lines)


def test_an_unreadable_pin_authority_is_reported_not_fatal(tmp_path):
    assert "unreadable" in team.pin_lines(tmp_path)[0]


def test_the_checked_in_pin_authority_renders():
    assert team.pin_lines(ROOT)[0].startswith("engine pin ")

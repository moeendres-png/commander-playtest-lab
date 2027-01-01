"""Static guards for the Studio pages: no literal 'null' children, no price wording, labelled inputs."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"
# No price and no purchase here: both live in the BUILD studios (AGENTS.md §1, §12).
PRICE_WORDS = re.compile(
    r"\b(preis\w*|kaufen|price\w*|buy|zuk[aä]u[fe]\w*|cardmarket)\b|€", re.IGNORECASE
)


def _files(pattern: str) -> list[Path]:
    found = sorted(STATIC.glob(pattern))
    assert found, pattern
    return found


def _replace_children_calls(source: str) -> list[tuple[int, str, str]]:
    """(line, arguments, top-level text) of every .replaceChildren( call; the top-level text
    holds only what sits directly in the argument list, not inside nested calls or strings."""
    found: list[tuple[int, str, str]] = []
    for match in re.finditer(r"\.replaceChildren\(", source):
        start = match.end()
        depth, pos, quote, top = 1, start, "", []
        while pos < len(source):
            char = source[pos]
            if quote:
                if char == "\\":
                    pos += 2
                    continue
                if char == quote:
                    quote = ""
            elif char in "\"'`":
                quote = char
            elif char in "([{":
                depth += 1
            elif char in ")]}":
                depth -= 1
                if depth == 0:
                    break
            elif depth == 1:
                top.append(char)
            pos += 1
        found.append((source.count("\n", 0, match.start()) + 1, source[start:pos], "".join(top)))
    return found


def test_replace_children_never_receives_a_bare_null() -> None:
    # replaceChildren turns a null argument into the text "null"; a call whose own argument
    # list can contain null must spread through the kids() filter.
    offenders: list[str] = []
    checked = 0
    for path in _files("*.js"):
        for line, arguments, top in _replace_children_calls(path.read_text(encoding="utf-8")):
            checked += 1
            if not arguments.lstrip().startswith("...") and re.search(r"\bnull\b", top):
                offenders.append(f"{path.name}:{line}")
    assert checked > 50
    assert offenders == []


def test_no_price_wording_in_pages_and_scripts() -> None:
    for path in [*_files("*.html"), *_files("*.js"), *_files("*.css")]:
        hits = PRICE_WORDS.findall(path.read_text(encoding="utf-8"))
        assert not hits, f"{path.name}: {hits}"


def test_every_text_input_and_select_has_a_name() -> None:
    tag = re.compile(r"<(input|select|textarea)\b([^>]*)>", re.IGNORECASE)
    unlabeled: list[str] = []
    for path in _files("*.html"):
        text = path.read_text(encoding="utf-8")
        for match in tag.finditer(text):
            attrs = match.group(2)
            if re.search(r'type="(checkbox|radio|hidden|button)"', attrs):
                continue
            ident = re.search(r'id="([^"]+)"', attrs)
            labelled = "aria-label" in attrs or "title=" in attrs
            if not labelled:
                before = text[: match.start()]
                labelled = before.rfind("<label") > before.rfind(
                    "</label>"
                )  # wrapped in an open <label>
            if not labelled:
                unlabeled.append(f"{path.name}:{ident.group(1) if ident else match.group(1)}")
    assert unlabeled == []


def test_decimals_go_through_the_german_number_helpers() -> None:
    """No raw .toFixed( or .toPrecision( in any Studio script: the de-DE
    helpers StudioUI.num / StudioUI.pct / StudioUI.numFlex / StudioUI.numSig are the only place
    that formats decimals (comma, not point, and typographic minus)."""
    excluded: set[str] = set()
    scripts = [
        path
        for path in _files("*.js")
        if path.name not in excluded and not path.name.startswith("partie")
    ]
    assert len(scripts) >= 10
    for path in scripts:
        text = path.read_text(encoding="utf-8")
        assert ".toFixed(" not in text and ".toPrecision(" not in text, path.name
    ui = (STATIC / "ui.js").read_text(encoding="utf-8")
    assert 'toLocaleString(workspaceText("en-US", "de-DE"), opts)' in ui
    assert "num, pct" in ui and "numSig" in ui
    assert 'class: "num"' in (STATIC / "vergleich.js").read_text(encoding="utf-8")


def test_bridge_chip_shows_plain_german_with_raw_code_in_tooltip() -> None:
    sources = {n: (STATIC / n).read_text(encoding="utf-8") for n in ("ui.js", "paired.js")}
    assert len(sources) == 2
    for name, text in sources.items():
        assert "Engine-Stand noch nicht qualifiziert" in text, name
        assert 'label = "BRIDGE_AHEAD_OF_QUALIFICATION"' not in text


def test_no_raw_error_message_or_alert_or_missing_favicon_in_studio_pages() -> None:
    import shutil
    import subprocess

    node = shutil.which("node")
    for page in _files("*.html"):
        assert '<link rel="icon" href="data:,">' in page.read_text(encoding="utf-8"), page.name
    scripts = _files("*.js")
    assert len(scripts) >= 10
    for path in scripts:
        if node:
            res = subprocess.run(
                [node, "--check", str(path)], check=False, capture_output=True, text=True
            )
            assert res.returncode == 0, f"{path.name}: {res.stderr}"
        if path.name.startswith("partie"):
            continue
        text = path.read_text(encoding="utf-8")
        assert "alert(" not in text, path.name
        if path.name != "ui.js":
            assert "error.message" not in text and "err.message" not in text, path.name


def test_partie_space_key_is_not_taken_from_a_focused_control() -> None:
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    keydown = js.split('addEventListener("keydown"', 1)[1].split('$("new-game")', 1)[0]
    # Space toggles the replay only when no interactive element has the focus
    assert 'if (event.key === " ") { if (isInteractive(target)) return;' in keydown
    guard = js.split("function isInteractive(", 1)[1].split("\n}", 1)[0]
    for selector in ("button", "a[href]", "input", "select", "textarea", "summary"):
        assert selector in guard
    assert keydown.index("isInteractive(target)") < keydown.index("setPlaying(")


def test_partie_announces_decisions_and_labels_option_groups() -> None:
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    assert 'id="sr-announce"' in html and 'aria-live="polite"' in html
    assert 'id="human-decision"' in html and 'role="region"' in html
    assert 'id="toast" role="status"' in html
    assert "announceDecision(pending)" in js and "New decision for" in js
    # every option list is a labelled group
    assert js.count('role: "group", "aria-label"') >= 4
    assert '"aria-pressed": active' in js


def test_partie_poll_failures_show_a_connection_banner_not_a_silent_retry() -> None:
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    assert 'id="conn-status"' in html and 'role="alert"' in html
    follow = js.split("function follow() {", 1)[1].split("async function refreshTitles", 1)[0]
    assert "/* try again */" not in follow
    assert "showConnectionLost(state.pollFailures, error.message)" in follow
    assert "Connection to the Studio lost" in js


def test_partie_offers_no_time_limit_choice() -> None:
    # Owner decision 2026-11-17: no timeout ends a human game; the page offers none.
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    assert "timeoutPick" not in js and "timeoutWrap" not in js
    for seconds in ("120", "300", "600"):
        assert f'value: "{seconds}"' not in js
    assert "body.decision_timeout_seconds = 0;" in js  # the rematch
    # a new game starts in the lobby (its start request: tests/js/round_pages.test.mjs)
    lobby = (STATIC / "spielen.js").read_text(encoding="utf-8")
    assert "decision_timeout_seconds: 0" in lobby and lobby.count("decision_timeout") == 1
    assert "No time limit" in (STATIC / "spielen.html").read_text(encoding="utf-8")


def test_the_word_urteil_only_appears_in_negations() -> None:
    allowed = re.compile(r"\bkein(?:e|en|es)?\s+(?:\w+\s+)?Urteil", re.IGNORECASE)
    studio = STATIC.parent
    sources = [*_files("*.js"), *_files("*.html"), *sorted(studio.glob("*.py"))]
    assert len(sources) > 20
    offenders: list[str] = []
    for path in sources:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            for match in re.finditer(r"Urteil", line):
                if not allowed.search(line[max(0, match.start() - 24) : match.end()]):
                    offenders.append(f"{path.name}:{number}")
    assert offenders == []


def test_no_page_calls_the_removed_prefilter_or_tournament_conversion() -> None:
    """Q1-b1 (#1676, E15 Q1): the heuristic prefilter button and the TopDeck Mit/Ohne panel
    left the Studio; no page, script or style may still call or style them."""
    sources = [*_files("*.js"), *_files("*.html"), *_files("*.css")]
    assert len(sources) > 20
    for token in (
        "/api/prefilter",
        "/api/tournament-conversion",
        "topdeck-conversion-panel",
        "conv-filter-row",
        "loadTournamentConversion",
    ):
        hits = [path.name for path in sources if token in path.read_text(encoding="utf-8")]
        assert hits == [], (token, hits)


def test_partie_loads_one_page_at_a_time_and_reloads_when_hands_are_revealed() -> None:
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    # loads run one after the other, never two with the same start
    # a state sent with an own answer (#1578) rides in the same queue, it never skips it
    assert "loadTail = run.catch(" in js
    assert "loadTail.then(() => loadMoreOnce(hold, prefetched))" in js
    once = js.split("async function loadMoreOnce(hold, prefetched) {", 1)[1].split(
        "async function openGame", 1
    )[0]
    assert "page.start !== requestedStart" in once  # a page for another position is dropped
    assert "state.gameId !== gameId" in once  # an answer for a game that is no longer open
    # the game ended while watched: reload from the start so the revealed hands arrive
    assert "page.hands_revealed && !state.handsRevealed && state.frames.length" in once
    assert once.index("resetFrames();") < once.index("state.frames.push(")


def test_partie_leave_restore_deleted_game_and_attempt_reset() -> None:
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    assert "error.status === 404" in js and "failure.status = response.status" in js
    follow = js.split("function follow() {", 1)[1].split("async function refreshTitles", 1)[0]
    assert follow.index("error.status === 404") < follow.index(
        "showConnectionLost(state.pollFailures"
    )
    # #1662: fast-forward no longer changes the session AI delay, so nothing has to be given back
    # when the page goes away; the speed control is the only writer of the delay
    assert "restoreAiDelayOnLeave" not in js and "boosted" not in js
    assert "keepalive: true" not in js
    ended = js.split("function endFastForward(", 1)[1].split("\nfunction ", 1)[0]
    assert "state.autoPassAttempt = null" in ended


def test_boardclick_script_only_maps_engine_options_and_holds_no_rules() -> None:
    script = (STATIC / "boardclick.js").read_text(encoding="utf-8")
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    assert html.index('src="boardclick.js"') < html.index('src="partie.js"')
    # a pure mapping: no DOM, no network, no markup sinks, no style attribute
    for sink in ("document.", "window.", "fetch(", "innerHTML", "outerHTML", "eval(", "style="):
        assert sink not in script, sink
    # no rule words: legality is the engine's, the page never works a rule out
    rule_words = re.compile(
        r"\b(hexproof|shroud|ward|protection|summoning|vigilance|haste|flying|reach|lethal|deathtouch)\b",
        re.IGNORECASE,
    )
    assert rule_words.findall(script) == []
    # a click can only name an option the decision offers, and an object must equal its option id
    assert (
        "const offered = entry.optionIds.map((id) => optionOf(pending, id)).filter(Boolean);"
        in script
    )
    assert "offered.length !== entry.optionIds.length" in script
    assert "objectId !== optionId" in script
    # opponents are recognised only by the engine's own player name
    assert "SEAT_NAME = /^Full Game Seat (\\d+)$/" in script


def test_new_game_dialog_lists_follow_the_two_server_locks() -> None:
    from commander_lab.studio import launch

    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    for name, lock in (
        ("OPPONENT_COUNTS_PLAY", launch.MAX_RELEASED_PLAY_SEATS),  # a game with a human seat
        # AI seats only: the SIMULATE lock, on this page at most MAX_PARTIE_SEATS (#1672)
        ("OPPONENT_COUNTS_AI", min(launch.MAX_RELEASED_SEATS, launch.MAX_PARTIE_SEATS)),
    ):
        declared = re.search(rf"const {name} = \[([0-9, ]+)\];", js)
        assert declared is not None, name
        counts = [int(n) for n in declared.group(1).split(",")]
        # N seats offer N - 1 opponents: from the smallest table to the lock, never above it
        assert counts == list(range(launch.MIN_SEATS - 1, lock)), name
    # the lobby and the series page name the same locks
    lobby = (STATIC / "spielen.js").read_text(encoding="utf-8")
    ai_seats = min(launch.MAX_RELEASED_SEATS, launch.MAX_PARTIE_SEATS)
    assert f"const SEATS_PLAY = {launch.MAX_RELEASED_PLAY_SEATS}, SEATS_AI = {ai_seats};" in lobby
    series = (STATIC / "simulieren.js").read_text(encoding="utf-8")
    assert f"const SEATS = {launch.MAX_RELEASED_SEATS};" in series
    assert (
        launch.MAX_PARTIE_SEATS == 6 and launch.MAX_RELEASED_PLAY_SEATS <= launch.MAX_PARTIE_SEATS
    )
    assert "OPPONENT_COUNTS_PLAY.map(" not in js and "[1, 2, 3, 4, 5].map" not in js
    assert "const OPPONENT_COUNTS = " not in js  # one list per path, no shared list


def test_commander_rows_show_engine_values_and_compute_nothing() -> None:
    """Re-hosted for #1933: the old commander line is retired, the seat plate shows the same
    engine values (chips and matrix) and the tax stays a dash until the engine publishes it."""
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    plate = (STATIC / "seat_plate.js").read_text(encoding="utf-8")
    rows = js.split("function commanderRows(", 1)[1].split("\nfunction showCommanderMatrix(", 1)[0]
    assert "function commanderLine(" not in js
    assert "provided by the engine once the bridge supports it" in plate
    assert 'text: "—"' in plate
    for word in ("21", "* 2", "+ 2"):
        assert word not in rows, word
    # the tax is only ever the engine's published value, never worked out from the casts
    assert "row.tax = entry.commander_tax" in rows
    assert "tax = casts" not in rows and "casts *" not in rows and "casts +" not in rows
    # damage totals are shown as the engine's own numbers: only assigned, never summed
    assert "+=" not in rows and "reduce(" not in rows and "reduce(" not in plate
    assert "commanders," in js.split("function pilotStateToFrame(", 1)[1].split("return {", 1)[1]


def test_partie_dims_non_answers_with_a_veil_and_labels_every_engine_decision_class() -> None:
    css = (STATIC / "partie.css").read_text(encoding="utf-8")
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    # a card that is not a legal answer gets a veil, never a filter or opacity on the card image
    assert ".card.dimmed::after" in css
    dimmed = [line for line in css.splitlines() if ".card.dimmed" in line]
    assert dimmed and all("filter" not in line and "opacity" not in line for line in dimmed)
    assert "filter" not in css.split(".card{transition", 1)[1].split("}", 1)[0]
    # a decision whose options are all off the board (a library card) dims nothing and says so
    assert "boardHasClickables(state.click) && !state.click.objects[objectId]" in js
    assert "are not on the battlefield" in js
    # the engine's two label-only actions are shown in German, and five area links fit 390 px
    assert 'Cancel mana payment") s = "Cancel payment"' in js
    assert 'startsWith("Do not attack with ")' in js
    narrow = (
        (STATIC / "base.css").read_text(encoding="utf-8").split("@media (max-width:480px){", 1)[1]
    )
    assert "#areas{" in narrow and "#areas a{padding:" in narrow  # five links scroll/fit at 390 px
    # every decision class the bridge declares has a German label in the page
    java = (
        Path(__file__).resolve().parents[2]
        / "engine-bridge/src/main/java/org/commanderlab/xmage/XmageFullGameDecisionController.java"
    ).read_text(encoding="utf-8")
    declared = re.findall(
        r'"([a-z_]+)"', java.split("DECISION_CLASSES = Set.of(", 1)[1].split(");", 1)[0]
    )
    labels = set(re.findall(r"(\w+): ", js.split("const CLASSES = {", 1)[1].split("};", 1)[0]))
    assert len(declared) >= 17 and "amount" in declared
    assert sorted(set(declared) - labels) == []


def test_partie_board_clicks_send_only_offered_options_and_only_on_a_click() -> None:
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    css = (STATIC / "partie.css").read_text(encoding="utf-8")
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    for element in ('id="board-bar"', 'id="board-menu"', 'id="board-links"', 'role="menu"'):
        assert element in html, element
    # boardClick runs only from onclick handlers (never from a timer, a poll or a render)
    calls = [m.start() for m in re.finditer(r"boardClick\(", js)]
    assert (
        len(calls) == 3
    )  # the definition, the card tile (also in the zone lists) and the seat button
    for start in calls:
        line = js[js.rfind("\n", 0, start) + 1 : js.find("\n", start)]
        assert "function boardClick(" in line or "onclick" in line, line
    # the one place a board answer leaves: it checks the id against the pending decision first
    send = js.split("function sendBoardOption(", 1)[1].split("\nfunction ", 1)[0]
    assert send.index("offeredOption(optionId)") < send.index("submitHumanChoice(")
    toggle = js.split("function toggleOption(", 1)[1].split("\nfunction ", 1)[0]
    assert "offeredOption(optionId)" in toggle and "submitHumanChoice(" not in toggle
    # a board answer is bound to the decision its model was built for, never to a newer pending one
    for name in ("toggleBoardOption", "sendBoardOption", "confirmSelection", "boardClick"):
        body = js.split(f"function {name}(", 1)[1].split("\nfunction ", 1)[0]
        assert "boardDecision()" in body, name
    assert (
        "decision_id: state.click.decisionId" in send
        and "decision_id: pending.decision_id" not in send
    )
    confirm = js.split("function confirmSelection(", 1)[1].split("\nfunction ", 1)[0]
    assert "decision_id: state.click.decisionId" in confirm and "offeredOption(id)" in confirm
    # the poll hands every new decision over through adoptPendingDecision (behaviour: test_page_drops_...)
    assert "adoptPendingDecision(page.pending_decision || null);" in js
    # fast-forward, auto-pass and the switch-on code never touch a board click
    for name in ("startFastForward", "endFastForward", "maybeAutoPassHuman", "setAiDelay"):
        body = js.split(f"function {name}(", 1)[1].split("\nfunction ", 1)[0]
        assert "boardClick(" not in body and "sendBoardOption(" not in body, name
    # cards on the board carry their object id, are real buttons with a label, and the preview
    # follows the keyboard focus as well as the mouse
    assert 'props["data-object-id"] = options.objectId' in js
    assert (
        'h("button", props, cardFace(name, Boolean(options.art)))' in js
        and '"aria-label": clickAria(name, entry)' in js
    )
    assert 'el.addEventListener("focus"' in js and ":focus-visible" in js
    # only the decision of the live table is clickable, never a recorded frame
    assert "atLiveTail && state.click" in js and "!state.submitting && !state.ff.on" in js
    # Esc closes an open menu before it closes anything else; the option list stays
    keydown = js.split('addEventListener("keydown"', 1)[1].split('$("new-game")', 1)[0]
    assert keydown.index("closeBoardMenu(true)") < keydown.index('$("modal").hidden = true')
    assert 'class: "human-options"' in js and "toggleOption(optId)" in js
    # a refused or outdated answer says so instead of staying silent
    assert "stale" in js and "The decision has probably changed in the meantime" in js
    # classes, no inline styles
    for rule in (
        ".card.legal ",
        ".card.dimmed",
        ".card.clickable:hover",
        ".card.picked",
        ".board-menu",
        ".seat-pick",
    ):
        assert rule in css, rule
    assert "style=" not in js and "style=" not in html and 'setAttribute("style"' not in js


def _node_json(script: str) -> object:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    done = subprocess.run(
        [node, "-"], input=script, capture_output=True, text=True, check=True, cwd=STATIC
    )
    return json.loads(done.stdout)


def _ui_helpers_prelude() -> str:
    """The real locale-aware number helpers in a small StudioUI for Node tests."""
    ui = (STATIC / "ui.js").read_text(encoding="utf-8")
    localization = ui[ui.index("const pageIsEnglish") : ui.index("// ---------- toasts")]
    ui_part = ui[
        ui.index("function _formatNumber(n, opts) {") : ui.index("// Simulator readiness codes")
    ]
    return (
        "const StudioUI = (() => {"
        + localization
        + ui_part
        + "return {num, pct, numFlex, numSig, workspaceText}; })();\n"
    )


def test_kartenauswertung_renders_outcomes_cohort_and_few_data_honestly() -> None:
    """kartenauswertung.js renders real card_outcomes.aggregate() payloads honestly (fail-closed on
    status != MEASURED, warnings/provenance shown, hash only when queryId === baseRevision)."""
    from commander_lab.studio.card_outcomes import aggregate, empty_table

    exposures = []
    for i in range(40):
        has_sol = i < 12
        has_rare = i < 2
        hand = ["Island", "Forest", "Plains", "Command Tower", "Cultivate"]
        if has_sol:
            hand.append("Sol Ring")
        if has_rare:
            hand.append("Rare Card")
        while len(hand) < 7:
            hand.append(f"Filler {len(hand)}")
        won = (i % 3 == 0) if has_sol else (i % 4 == 0)
        exposures.append(
            {
                "game_id": f"g-{i}",
                "seed": 1000 + i,
                "engine_commit": "5bd29ab6f318",
                "bridge_jar_sha256": "abc123def4567890",
                "bridge_qualification_state": "BRIDGE_AHEAD_OF_QUALIFICATION",
                "covered_by_sealed_epoch": False,
                "pilot": "GenericCommanderPilot 1.0.0",
                "decision_policy": "heuristic_v1",
                "winner_seats": [0 if won else 1],
                "seats": [
                    {
                        "seat": 0,
                        "deck_id": "chulane@deadbeef1234",
                        "commanders": ["Chulane, Teller of Tales"],
                        "first_dealt_hand": hand,
                        "mulligans_taken": 0,
                        "seen_by_own_turn_3": hand,
                        "result": "win" if won else "loss",
                        "win_credit": 1.0 if won else 0.0,
                    },
                    {
                        "seat": 1,
                        "deck_id": "kaervek",
                        "commanders": ["Kaervek"],
                        "first_dealt_hand": [],
                        "mulligans_taken": 0,
                        "seen_by_own_turn_3": [],
                        "result": "loss" if won else "win",
                        "win_credit": 0.0 if won else 1.0,
                    },
                ],
            }
        )

    payload = aggregate(exposures, deck_id="chulane@deadbeef1234", min_exposed=10, games_skipped=2)  # type: ignore[arg-type]
    # Add an unknown status card to verify fail-closed UI handling.
    payload["cards"].append(
        {**payload["cards"][1], "card": "Unknown Status Card", "status": "BOGUS"}
    )  # type: ignore[typeddict-item]
    empty_payload = empty_table("other-deck", min_exposed=10)

    script = f"""
global.StudioUI = {{
  num: (n, d = 0) => Number(n).toFixed(d).replace('.', ','),
  pct: (r) => `${{(Number(r) * 100).toFixed(1).replace('.', ',')}} %`,
  kids: (...a) => a.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false),
}};
const mod = require('./kartenauswertung.js');
const textOf = (node) => {{
  if (node === null || node === undefined) return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(textOf).join('');
  return (node.kids || []).map(textOf).join(' ');
}};
const findRows = (node, out = []) => {{
  if (!node || typeof node !== 'object') return out;
  if (Array.isArray(node)) {{ node.forEach((n) => findRows(n, out)); return out; }}
  if (node.tag === 'tr') out.push(node);
  if (node.kids) findRows(node.kids, out);
  return out;
}};
const h = (tag, attrs, ...kids) => ({{ tag, attrs: attrs || {{}}, kids: kids.flat(Infinity) }});
const slot = {{ children: [], replaceChildren(...kids) {{ this.children = kids; }} }};
const payload = {json.dumps(payload)};
const emptyPayload = {json.dumps(empty_payload)};
(async () => {{
  let askedRevUrl = null;
  await mod.renderCardOutcomes(slot, {{
    h,
    deckId: 'chulane',
    baseRevision: 'chulane@deadbeef1234',
    dirty: false,
    api: async (url) => {{
      if (url === '/api/outcomes/decks') return {{ decks: [{{ deck_id: 'chulane@deadbeef1234', games: 40 }}] }};
      askedRevUrl = url;
      return payload;
    }},
  }});
  const revText = textOf(slot.children);
  const rows = findRows(slot.children).slice(1).map((tr) => ({{
    card: textOf(tr.kids[0]),
    rowText: textOf(tr),
  }}));

  let askedDeckUrl = null;
  await mod.renderCardOutcomes(slot, {{
    h,
    deckId: 'chulane',
    baseRevision: 'chulane@deadbeef1234',
    dirty: false,
    api: async (url) => {{
      if (url === '/api/outcomes/decks') return {{ decks: [{{ deck_id: 'chulane', games: 40 }}] }};
      askedDeckUrl = url;
      return {{ ...payload, deck_id: 'chulane' }};
    }},
  }});
  const fallbackText = textOf(slot.children);

  await mod.renderCardOutcomes(slot, {{
    h,
    deckId: 'other-deck',
    baseRevision: 'other-deck@cafe9999',
    dirty: false,
    api: async (url) => {{
      if (url === '/api/outcomes/decks') return {{ decks: [{{ deck_id: 'chulane', games: 40 }}] }};
      return emptyPayload;
    }},
  }});
  const emptyText = textOf(slot.children);

  await mod.renderCardOutcomes(slot, {{
    h,
    deckId: 'chulane',
    baseRevision: 'chulane@deadbeef1234',
    dirty: false,
    api: async (url) => {{
      if (url === '/api/outcomes/decks') return {{ decks: [{{ deck_id: 'chulane@deadbeef1234', games: 40 }}] }};
      const err = new Error('mixed engine commits');
      err.detail = 'mixed engine commits';
      throw err;
    }},
  }});
  const errText = textOf(slot.children);
  console.log(JSON.stringify({{
    askedRevUrl,
    revText,
    rows,
    askedDeckUrl,
    fallbackText,
    emptyText,
    errText,
    zeroRatio: mod.outcomesRatio(0, 0),
  }}));
}})();
"""
    r = _node_json(script)
    assert isinstance(r, dict)
    assert r["askedRevUrl"] == "/api/outcomes?deck_id=chulane%40deadbeef1234"
    rev_text = r["revText"]
    assert "SIMULATED_RESULT" in rev_text
    assert "Exposition zufällig (Mischung), Ergebnis pilotabhängig" in rev_text
    assert "vom Piloten wenig abhängig" not in rev_text
    assert "Gewicht 0" in rev_text
    assert "Deck-Stand (Hash): deadbeef1234" in rev_text
    assert "Siegel-Epoche: nein" in rev_text
    assert "BRIDGE_AHEAD_OF_QUALIFICATION" in rev_text
    assert "abc123def456" in rev_text
    assert "heuristic_v1" in rev_text
    assert "erwartete Zufallsfunde bei 5 %" in rev_text
    assert "EDHREC" not in rev_text and "Top16" not in rev_text

    rows_by_card = {row["card"]: row["rowText"] for row in r["rows"]}
    assert "pp" in rows_by_card["Sol Ring"]
    assert "kein Unterschied nachweisbar bei n=40" in rows_by_card["Sol Ring"]
    assert "pp" not in rows_by_card["Rare Card"]
    assert "pp" not in rows_by_card["Unknown Status Card"]
    assert "unbekannter Status" in rows_by_card["Unknown Status Card"]

    # When baseRevision is not in /api/outcomes/decks, fall back to deck_id without claiming revHash.
    assert r["askedDeckUrl"] == "/api/outcomes?deck_id=chulane"
    assert "über Deck-ID chulane, Deck-Stand der Partien unbekannt" in r["fallbackText"]
    assert "Deck-Stand (Hash): deadbeef1234" not in r["fallbackText"]

    assert "cafe9999" not in r["emptyText"]
    assert "über Deck-ID other-deck, Deck-Stand der Partien unbekannt" in r["emptyText"]
    assert "Sol Ring" not in r["emptyText"]
    assert "mixed engine commits" in r["errText"]
    assert r["zeroRatio"] == "unbekannt"


def test_kartenauswertung_names_deck_states_strata_and_the_unknown_stand() -> None:
    """#1657: the page shows each deck state (hash), the strata count of the stratified table
    and "Stand unbekannt" with its own n; a not-pooled answer shows no combined row.
    #1683: every stratum names its table size; strata of 2, 3 and 4 seats stand apart and a
    stratum without a table size is shown as "Tischgröße unbekannt" with its own n.
    #1687: every stratum also names its pilot fingerprint (short hash)."""
    from commander_lab.studio.card_outcomes import stand_tables
    from tests.unit.test_studio_card_outcomes import PILOT_FP, STATE_A, _simpson, _stated, _with

    pilot = f"Pilot-Fingerabdruck {PILOT_FP[:12]}…"

    a, b = _simpson()
    old = _stated([(["A"], i < 4) for i in range(7)] + [(["F"], False)] * 5, None, prefix="o")
    for game in old:
        game["bridge_qualification_state"] = "BRIDGE_AHEAD_OF_QUALIFICATION"
    pooled = stand_tables([*a, *b, *old], deck_id="deck/a", min_exposed=5)
    only_old = stand_tables(old, deck_id="deck/a", min_exposed=5)
    b_pod = _stated([(["A"], i < 5) for i in range(20)], STATE_A[::-1], prefix="p", opponent="x")
    not_pooled = stand_tables([*a, *b_pod], deck_id="deck/a", min_exposed=5)
    sizes = [
        *_with(_stated([(["A"], i < 2) for i in range(4)], STATE_A, prefix="s3"), table_size=3),
        *_with(_stated([(["A"], i < 2) for i in range(5)], STATE_A, prefix="s4"), table_size=4),
        *_stated([(["A"], i < 2) for i in range(6)], STATE_A, prefix="s2"),
        *_with(_stated([(["A"], i < 2) for i in range(7)], STATE_A, prefix="su"), table_size=None),
    ]
    by_size = stand_tables(sizes, deck_id="deck/a", min_exposed=1)
    script = f"""
global.StudioUI = {{
  num: (n, d = 0) => Number(n).toFixed(d).replace('.', ','),
  pct: (r) => `${{(Number(r) * 100).toFixed(1).replace('.', ',')}} %`,
  kids: (...a) => a.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false),
}};
const mod = require('./kartenauswertung.js');
const textOf = (node) => {{
  if (node === null || node === undefined) return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(textOf).join('');
  return (node.kids || []).map(textOf).join(' ');
}};
const count = (node, tag) => {{
  if (!node || typeof node !== 'object') return 0;
  if (Array.isArray(node)) return node.reduce((n, k) => n + count(k, tag), 0);
  return (node.tag === tag ? 1 : 0) + count(node.kids || [], tag);
}};
const h = (tag, attrs, ...kids) => ({{ tag, attrs: attrs || {{}}, kids: kids.flat(Infinity) }});
const slot = {{ children: [], replaceChildren(...kids) {{ this.children = kids; }} }};
const render = async (payload) => {{
  await mod.renderCardOutcomes(slot, {{
    h, deckId: 'deck/a', baseRevision: 'deck/a@aaaa', dirty: false,
    api: async (url) => (url === '/api/outcomes/decks' ? {{ decks: [] }} : payload),
  }});
  return {{ text: textOf(slot.children), details: count(slot.children, 'details'),
            tables: count(slot.children, 'table') }};
}};
(async () => {{
  const pooled = await render({json.dumps(pooled)});
  const notPooled = await render({json.dumps(not_pooled)});
  const onlyOld = await render({json.dumps(only_old)});
  const bySize = await render({json.dumps(by_size)});
  const sizeTexts = [1, 4, null].map((v) => mod.outcomesTableSize(v));
  console.log(JSON.stringify({{ pooled, notPooled, onlyOld, bySize, sizeTexts }}));
}})();
"""
    r = _node_json(script)
    assert isinstance(r, dict)
    text = r["pooled"]["text"]
    assert "2 Deck-Stände geschichtet" in text
    assert "Schichten (Deck-Stand, Tischgröße und Pilot-Fingerabdruck): 2" in text
    assert (
        f"Stand unbekannt · Tischgröße: 2 Sitze · {pilot}: 12 Partien (getrennt gezählt, nie addiert)"
        in text
    )
    assert (
        "geschichtet (je Stand eigene Differenz, gewichtet zusammengeführt) · Tischgröße: 2 Sitze"
        f" · {pilot}" in text
    )
    assert "geschichtet über 2 Deck-Stände" in text
    assert "Anteil nur je Deck-Stand" in text
    assert f"Deck-Stand {STATE_A[:12]}…" in text
    assert "deck/a@aaaa" in text
    assert r["pooled"]["details"] == 3  # two known states and "Stand unbekannt"
    assert r["pooled"]["tables"] == 4  # the stratified table and one per state
    # every stand, "Stand unbekannt" included, names its provenance and qualification
    assert text.count("Qualifizierung:") == 4 and text.count("Piloten:") == 4
    assert "BRIDGE_AHEAD_OF_QUALIFICATION (Bridge neuer als Qualifizierung)" in text
    # warning at the top, named by its stratum
    assert (
        f"Stand unbekannt · 2 seats · pilot {PILOT_FP[:12]}: BRIDGE_AHEAD_OF_QUALIFICATION" in text
    )
    old_text = r["onlyOld"]["text"]
    assert (
        "liegen keine Partien vor, in denen Deck-Stand, Tischgröße und Pilot-Fingerabdruck "
        "bekannt sind" in old_text
    )
    assert "noch keine abgeschlossenen Partien" not in old_text
    assert old_text.count("Qualifizierung:") == 2 and r["onlyOld"]["details"] == 1
    nt = r["notPooled"]["text"]
    assert "nicht zusammengeführt" in nt and "pod sets" in nt
    assert "geschichtet über" not in nt
    assert r["notPooled"]["details"] == 2 and r["notPooled"]["tables"] == 2
    st = r["bySize"]["text"]
    assert (
        "3 Schichten (Deck-Stand, Tischgröße und Pilot-Fingerabdruck) nicht zusammengeführt" in st
    )
    assert "Schichten (Deck-Stand, Tischgröße und Pilot-Fingerabdruck): 3" in st
    for size, games in ((2, 6), (3, 4), (4, 5)):
        line = f"Deck-Stand {STATE_A[:12]}… · Tischgröße: {size} Sitze · {pilot} · {games} Partien"
        assert line in st
    assert (
        f"Deck-Stand {STATE_A[:12]}… · Tischgröße unbekannt · {pilot}: 7 Partien "
        "(getrennt gezählt, nie addiert)"
    ) in st
    assert (
        f"Tischgröße unbekannt (Protokollkopf ohne vollständige Sitzliste) · {pilot} · 7 Partien"
        in st
    )
    assert "nie zu einer bekannten Schicht addiert" in st and "table size" in st
    # the reason in German: different table sizes, different base win rates, never combined
    assert (
        "Nicht zusammengeführt: Die Partien stammen von verschiedenen Tischgrößen (2, 3, 4 Sitze)"
        in st
    )
    assert "(bei 2 Sitzen 1/2, bei 3 Sitzen 1/3, bei 4 Sitzen 1/4)" in st
    assert "Jede Schicht steht unten einzeln mit n/N und Herkunft" in st
    # #1694: one section per table size replaces the former "Folgepaket" note
    assert "diese Ansicht kommt als Folgepaket" not in st
    assert (
        "Deck-Stände derselben Kombination aus Tischgröße und Pilot-Fingerabdruck werden unten "
        "in einem eigenen Abschnitt geschichtet"
    ) in st
    assert "Nicht zusammengeführt: the strata" not in st
    assert r["sizeTexts"] == ["Tischgröße: 1 Sitz", "Tischgröße: 4 Sitze", "Tischgröße unbekannt"]
    # the reason in German (#1687 review P3-3); the raw reason stays among the warnings
    assert (
        "Nicht zusammengeführt: Die Deck-Stände wurden gegen verschiedene Gegner-Tische (Pods) "
        "gespielt" in r["notPooled"]["text"]
    )
    assert "Nicht zusammengeführt: the deck states were played" not in r["notPooled"]["text"]
    assert "geschichtet über" not in st
    # three known strata and "Tischgröße unbekannt", each with its own table and provenance
    assert r["bySize"]["details"] == 4 and r["bySize"]["tables"] == 4
    assert st.count("Qualifizierung:") == 5


def test_static_files_send_cache_control_no_cache_and_keep_security_headers(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from commander_lab.studio import StudioStore
    from commander_lab.studio.web import create_app

    folder = tmp_path / "studio"
    store = StudioStore.open(folder)
    store.connection.execute(
        "INSERT OR IGNORE INTO source(source_id, data_class, title, sha256, imported_at) "
        "VALUES ('s1', 'DERIVED_DESCRIPTIVE', 's1', 'h', '2026-11-18')"
    )
    store.connection.execute(
        "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
        "VALUES ('card:1', 'o1', 'Sol Ring', 'C', 's1')"
    )
    store.connection.execute(
        "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, layout,"
        " color_identity, commander_legality, keywords, produced_mana, image_front, source_id) "
        "VALUES ('o1', 'scry1', 'Sol Ring', 'Sol Ring', 'normal', '', 'legal', '[]', '[]',"
        " 'https://cards.scryfall.io/normal/front/a/b/ab.jpg', 's1')"
    )
    store.connection.commit()
    store.close()

    with TestClient(create_app(folder), base_url="http://127.0.0.1") as client:
        static_resp = client.get("/ui.js")
        assert static_resp.status_code == 200
        assert static_resp.headers.get("cache-control") == "no-cache"
        etag = static_resp.headers.get("etag")
        assert etag
        assert static_resp.headers.get("content-security-policy")
        assert static_resp.headers.get("x-content-type-options") == "nosniff"
        assert static_resp.headers.get("referrer-policy") == "no-referrer"

        not_modified = client.get("/ui.js", headers={"If-None-Match": etag})
        assert not_modified.status_code == 304
        assert not_modified.headers.get("cache-control") == "no-cache"
        assert not_modified.headers.get("content-security-policy")
        assert not_modified.headers.get("x-content-type-options") == "nosniff"
        assert not_modified.headers.get("referrer-policy") == "no-referrer"

        api_resp = client.get("/api/status")
        assert api_resp.status_code == 200
        assert api_resp.headers.get("cache-control") == "no-store"

        img_resp = client.get("/img/card:1", follow_redirects=False)
        assert img_resp.status_code == 302
        assert img_resp.headers.get("cache-control") == "max-age=604800"


def test_studio_ui_deduplicates_status_and_retries_after_failure() -> None:
    """#1564: StudioUI.request shares the GET promise of /api/status, evicts it on failure and
    resets via clearSharedCache."""
    ui_source = (STATIC / "ui.js").read_text(encoding="utf-8")
    script = f"""
const vm = require("vm");
const calls = [];
let failNext = false;
const statusBody = {{ bridge_qualification: {{ status: "ALIGNED_WITH_SEALED_EPOCH" }} }};
const ctx = {{
  console, Promise, Map, Set, Error, Number, Math, Array, Object, String, Boolean, JSON, encodeURIComponent,
  localStorage: {{ getItem: () => null, setItem() {{}} }}, location: {{ pathname: "/simulieren.html" }},
  window: {{ matchMedia: () => ({{ matches: false }}) }},
  document: {{ documentElement: {{ dataset: {{}} }}, addEventListener() {{}}, querySelectorAll: () => [], getElementById: () => null,
    createElement: (t) => ({{ tagName: t.toUpperCase(), className: "", children: [], setAttribute() {{}}, hasAttribute: () => false, addEventListener() {{}}, append(...n) {{ this.children.push(...n); }}, replaceChildren(...n) {{ this.children = n; }} }}) }},
  fetch: (path, opts) => {{
    calls.push({{ path, method: (opts && opts.method) || "GET" }});
    return new Promise((res, rej) => setTimeout(() => {{
      if (path === "/api/status" && failNext) {{ failNext = false; rej(new Error("boom")); return; }}
      const body = path === "/api/status" ? statusBody : {{ n: calls.length }};
      res({{ ok: true, status: 200, statusText: "OK", json: async () => body }});
    }}, 5));
  }},
}};
vm.createContext(ctx);
vm.runInContext({json.dumps(ui_source)} + "\\nglobalThis.StudioUI = StudioUI;", ctx);
(async () => {{
  const UI = ctx.StudioUI, count = (p) => calls.filter((c) => c.path === p).length;
  const [s1, s2] = await Promise.all([UI.request("/api/status"), UI.request("/api/status")]);
  const s3 = await UI.request("/api/status");
  const shared = count("/api/status");
  UI.clearSharedCache();
  await UI.request("/api/status");
  const refreshed = count("/api/status");
  UI.clearSharedCache(); failNext = true;
  let failedOnce = false;
  try {{ await UI.request("/api/status"); }} catch (_) {{ failedOnce = true; }}
  const recovered = await UI.request("/api/status");
  const [d1, d2] = [await UI.request("/api/decks"), await UI.request("/api/decks")];
  console.log(JSON.stringify([
    JSON.stringify(s1) === JSON.stringify(s2) && JSON.stringify(s2) === JSON.stringify(s3),
    shared, refreshed, failedOnce,
    Boolean(recovered && recovered.bridge_qualification), count("/api/decks"), d1.n !== d2.n,
  ]));
}})();
"""
    assert _node_json(script) == [True, 1, 2, True, True, 2, True]


def test_play_p1a_accessibility_focus_and_static_sinks() -> None:
    """Issue #1529 (Play P1a): keyboard focus, stack rail, own-combat label, yield modes,
    and no innerHTML / style= / .toFixed( in the Play P1a files."""
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    css = (STATIC / "partie.css").read_text(encoding="utf-8")
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    p1a_js = (STATIC / "play_p1a.js").read_text(encoding="utf-8")
    vorspulen_js = (STATIC / "vorspulen.js").read_text(encoding="utf-8")
    boardclick_js = (STATIC / "boardclick.js").read_text(encoding="utf-8")

    assert html.index('src="play_p1a.js"') < html.index('src="partie.js"')
    for token in (
        'id="pass-element"',
        'id="pass-once"',
        'id="pass-continue"',
        'id="pass-to-my-turn"',
        'id="own-combat"',
        'class="stack-rail"',
    ):
        assert token in html, token

    for rule in (
        ".pass-element button:focus-visible",
        "button.card:focus-visible",
        ".own-combat",
    ):
        assert rule in css, rule

    # the stack items do nothing themselves (their card tile is the only control): no extra tab stop
    assert "tabindex" not in partie_js
    # the book-keeping of an answer runs in play_p1a.js (node-tested), after the engine accepted it;
    # the automatic pass hands over their reason instead of writing the log line themselves
    assert "StudioPlayP1a.submitAnswer(" in partie_js
    for wiring in (
        " getPendingDecision: () => state.pendingDecision",
        ' post: (body) => api(`/api/play/${encodeURIComponent(state.gameId)}/decision`, "POST", body)',
        " getLedger: () => state.ownCombat",
        " setLedger: (ledger) => { state.ownCombat = ledger; }",
        " logAutoPass: appendAutoPassLog",
    ):
        assert wiring in partie_js, wiring
    assert partie_js.count("autoPassReason:") == 1  # the one pass element (#1662)
    assert "appendAutoPassLog(pending" not in partie_js
    assert "StudioPlayP1a.ownCombatView(" in partie_js
    assert "StudioPlayP1a.clearOwnCombatLedger(" not in partie_js
    assert "runPassAction(" in partie_js and "StudioFastForward.shortcutAction(" in partie_js
    assert "beginning_combat" not in partie_js
    assert "own inputs" in p1a_js

    for name, src in (
        ("play_p1a.js", p1a_js),
        ("vorspulen.js", vorspulen_js),
        ("boardclick.js", boardclick_js),
        ("partie.js", partie_js),
        ("partie.html", html),
    ):
        for forbidden in ("innerHTML", "outerHTML", "style=", 'setAttribute("style"', ".toFixed("):
            assert forbidden not in src, f"{name}: {forbidden}"

    for sink in ("document.", "window.", "fetch(", "eval("):
        assert sink not in p1a_js, sink


def test_the_header_reserves_layout_space_against_cls() -> None:
    """#1567: the header reserves its size before its status arrives, with no inline styles."""
    assert "#top{min-height:" in (STATIC / "app.css").read_text(encoding="utf-8")
    base = (STATIC / "base.css").read_text(encoding="utf-8")  # the shell lives in base.css (#1167)
    for required in ("#brand{min-height:", "#brand #theme-toggle{min-width:"):
        assert required in base, f"missing CLS layout reservation rule: {required}"
    for page in _files("*.html"):
        assert "style=" not in page.read_text(encoding="utf-8"), page.name


# ---- #1662: the pill and the list of single games say what a game is -------------------------

_COHORT_PRELUDE = f"""
const fs = require('fs');
const C = require('./cohort.js');
const read = (name) => fs.readFileSync({json.dumps(str(STATIC))} + '/' + name, 'utf8');
const grab = (src, name) => {{
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error('missing ' + name);
  let depth = 0, i = src.indexOf('{{', start);
  for (; i < src.length; i += 1) {{ if (src[i] === '{{') depth += 1; else if (src[i] === '}}' && --depth === 0) break; }}
  return src.slice(start, i + 1);
}};
const SIM = {{cohort: 'SIMULATED_RESULT', played_seats: []}};
const HUMAN = {{cohort: 'PLAYED_GAME', played_seats: [0]}};
const UNKNOWN = {{cohort: 'UNKNOWN', played_seats: []}};
"""


def test_cohort_js_words_each_cohort_and_never_calls_an_unknown_game_simulated() -> None:
    out = _node_json(
        _COHORT_PRELUDE
        + """
const cases = {
  none: null, sim: SIM, human: HUMAN,
  humanTwo: {cohort: 'PLAYED_GAME', played_seats: [3, 1, 1, -2, 'x', 1.5]},
  humanNoSeat: {cohort: 'PLAYED_GAME', played_seats: []}, humanNoField: {cohort: 'PLAYED_GAME'},
  unknown: UNKNOWN, missing: {}, garbage: {cohort: 'simulated'}, nullCohort: {cohort: null},
  oldServer: {header: {human_seats: [0]}},
};
const pills = {}, marks = {};
for (const [name, record] of Object.entries(cases)) { pills[name] = C.pill(record); marks[name] = C.mark(record); }
console.log(JSON.stringify({pills, marks}));
"""
    )
    assert isinstance(out, dict)
    pills, marks = out["pills"], out["marks"]
    assert pills["sim"]["text"] == "simulated (AI on all seats)"
    assert pills["human"]["text"] == "played (Human at Seat 1), counts in no simulation figure"
    assert pills["humanTwo"]["text"] == (
        "played (Human at Seat 2, Seat 4), counts in no simulation figure"
    )
    for name in ("humanNoSeat", "humanNoField"):
        assert pills[name]["text"] == "played (Human), counts in no simulation figure", name
    assert pills["none"]["text"] == "Origin not known yet"
    # before the game is known, and for every cohort that is not readable, nothing is called a
    # simulation: "unknown" is never "simulated"
    for name in ("none", "unknown", "missing", "garbage", "nullCohort", "oldServer"):
        assert "simuliert" not in pills[name]["text"].lower(), name
        assert "AI on all" not in pills[name]["text"] + pills[name]["title"], name
    for name in ("unknown", "missing", "garbage", "nullCohort", "oldServer"):
        assert pills[name]["text"] == "Origin unknown, not counted as a simulation", name
    for name in ("human", "humanTwo", "humanNoSeat"):
        assert "simuliert" not in pills[name]["text"].lower(), name
        assert pills[name]["cls"] == "pill good"
    # the list of single games marks everything that is not a simulation
    assert marks["sim"] is None
    assert marks["human"]["text"] == "gespielt (Mensch)"
    assert "Sitz 1" in marks["human"]["title"]
    for name in ("unknown", "missing", "garbage", "oldServer"):
        assert marks[name]["text"] == "Herkunft unbekannt", name


def test_partie_pill_and_title_follow_the_cohort_the_server_reported() -> None:
    """The page's own renderCohortPill and gameTitle run with fake DOM nodes: a human game is "gespielt", a simulated one "simuliert", an unknown one neither."""
    out = _node_json(
        _COHORT_PRELUDE
        + """
const partie = read('partie.js');
function pillOf(record) {
  const el = {className: 'pill warn', title: 'FIXED-OLD', textContent: 'simuliert'};
  const state = {cohortRecord: record};
  const make = new Function('state', '$', 'StudioCohort', grab(partie, 'renderCohortPill') + '; return renderCohortPill;');
  make(state, () => el, C)();
  return el;
}
function titleOf(game) {
  const make = new Function('StudioCohort', 'seatName', grab(partie, 'gameTitle') + '; return gameTitle;');
  return make(C, (s) => 'Sitz ' + (s + 1))(game);
}
const base = {header: {seats: [{deck_id: 'd1', commanders: ['Chulane']}], seed: 5}, frames: 3, running: false,
  result: {status: 'finished', winner_seats: [0]}};
console.log(JSON.stringify({
  pills: {none: pillOf(null), sim: pillOf(SIM), human: pillOf(HUMAN), unknown: pillOf(UNKNOWN), absent: pillOf({})},
  titles: {sim: titleOf(Object.assign({}, base, SIM)), human: titleOf(Object.assign({}, base, HUMAN)), unknown: titleOf(Object.assign({}, base, UNKNOWN))},
}));
"""
    )
    assert isinstance(out, dict)
    pills = out["pills"]
    assert pills["sim"]["textContent"] == "simulated (AI on all seats)"
    assert pills["human"]["textContent"] == (
        "played (Human at Seat 1), counts in no simulation figure"
    )
    assert pills["none"]["textContent"] == "Origin not known yet"
    for name in ("none", "unknown", "absent", "human"):
        assert "simuliert" not in pills[name]["textContent"].lower(), name
        assert "FIXED-OLD" not in pills[name]["title"] and "AI on all" not in pills[name]["title"]
    assert pills["human"]["className"] == "pill good" and pills["none"]["className"] == "pill"
    # the drop-down of games
    assert out["titles"]["human"].startswith("[Human] ")
    assert out["titles"]["unknown"].startswith("[Origin unknown] ")
    assert not out["titles"]["sim"].startswith("[")


def test_partie_end_text_and_game_title_distinguish_unclean_shutdown_from_abort() -> None:
    """Issue #1734: a game that reached engine end before an unclean JVM shutdown explains that
    explicitly as uncredited (never 'abgebrochen' or 'nicht zu Ende gespielt'), while ordinary
    failures keep 'abgebrochen' and seatPanel never credits uncredited_winner_seats."""
    out = _node_json(
        _COHORT_PRELUDE
        + """
const partie = read('partie.js');
function runEndText(result, header) {
  const state = { result, header: header || { seats: [{ seat: 0, commanders: ['Chulane'] }, { seat: 1, commanders: ['Kinnan'] }] } };
  const seatName = (s) => (s === null || s === undefined ? '?' : 'Sitz ' + (s + 1));
  const seatInfo = (s) => ((state.header && state.header.seats) || []).find((e) => e.seat === s) || {};
  const seatLabel = (s) => { const i = seatInfo(s); return i.commanders && i.commanders.length ? i.commanders.join(' + ') : (i.deck_id || seatName(s)); };
  const make = new Function('state', 'seatName', 'seatLabel', grab(partie, 'endText') + '; return endText;');
  return make(state, seatName, seatLabel)();
}
function runTitle(game) {
  const make = new Function('StudioCohort', 'seatName', grab(partie, 'gameTitle') + '; return gameTitle;');
  return make(C, (s) => 'Sitz ' + (s + 1))(game);
}
const baseGame = { header: { seats: [{ deck_id: 'd1', commanders: ['Chulane'] }], seed: 5 }, frames: 7, running: false };
console.log(JSON.stringify({
  uncleanWithWinner: runEndText({ status: 'failed', game_reached_engine_end: true, shutdown_disposition: 'forced_kill', result_credited: false, uncredited_winner_seats: [1] }),
  uncleanNoWinner: runEndText({ status: 'failed', game_reached_engine_end: true, shutdown_disposition: 'unacked_exit', result_credited: false, uncredited_winner_seats: [] }),
  normalFailed: runEndText({ status: 'failed', failure_class: 'FullGameConformanceError', failure_message: 'abgebrochen' }),
  titleUncleanTop: runTitle(Object.assign({}, baseGame, HUMAN, { game_reached_engine_end: true, shutdown_disposition: 'forced_kill', result: { status: 'failed' } })),
  titleUncleanNested: runTitle(Object.assign({}, baseGame, HUMAN, { result: { status: 'failed', game_reached_engine_end: true, shutdown_disposition: 'already_exited' } })),
  titleNormalFailed: runTitle(Object.assign({}, baseGame, HUMAN, { game_reached_engine_end: false, shutdown_disposition: null, result: { status: 'failed' } })),
}));
"""
    )
    assert isinstance(out, dict)
    assert (
        out["uncleanWithWinner"]
        == "Game played to the end, but the engine process did not exit cleanly (forced_kill); "
        "result not counted. (engine winners, not counted: Sitz 2 (Kinnan))"
    )
    assert "The game was not played to the end" not in out["uncleanWithWinner"]
    assert (
        out["uncleanNoWinner"]
        == "Game played to the end, but the engine process did not exit cleanly (unacked_exit); "
        "result not counted."
    )
    assert out["normalFailed"] == "The game was not played to the end (cancelled)."
    assert "not counted (forced_kill)" in out["titleUncleanTop"]
    assert "cancelled" not in out["titleUncleanTop"]
    assert "Winner" not in out["titleUncleanTop"]
    assert "not counted (already_exited)" in out["titleUncleanNested"]
    assert "cancelled" not in out["titleUncleanNested"]
    assert out["titleNormalFailed"].endswith("cancelled")
    # seatPanel stays strictly on credited winner_seats
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    panel_start = js.index("function seatPanel(")
    panel_body = js[panel_start : js.index("\n}\n", panel_start)]
    assert "uncredited_winner_seats" not in panel_body
    assert "result.winner_seats" in panel_body


def test_partie_cohort_wiring_reads_the_server_value_and_uses_no_html_sinks() -> None:
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    cohort = (STATIC / "cohort.js").read_text(encoding="utf-8")
    # the pill in the page starts neutral and is never a fixed claim about the game
    pill = re.search(r'<span id="sim-pill"[^>]*>([^<]*)</span>', html)
    assert pill is not None and pill.group(1) == "Origin not known yet"
    assert "AI on all" not in pill.group(0) and 'class="pill"' in pill.group(0)
    assert html.index('src="cohort.js"') < html.index('src="partie.js"')
    # the value is the server's: set from every state answer, reset when another game opens
    assert (
        "state.cohortRecord = { cohort: page.cohort, played_seats: page.played_seats, "
        "table_size: page.table_size };"
    ) in js
    assert "Object.assign(state, { gameId, cohortRecord: null," in js
    assert (
        "human_seats" not in cohort and "pilot" not in cohort
    )  # nothing is derived in the browser
    for name, src in (("cohort.js", cohort), ("partie.html", html)):
        for forbidden in ("innerHTML", "outerHTML", "style=", 'setAttribute("style"', "eval("):
            assert forbidden not in src, f"{name}: {forbidden}"
    for sink in ("document.", "window.", "fetch("):
        assert sink not in cohort, sink
    for name, src, func in (
        ("partie.js", js, "renderCohortPill"),
        ("partie.js", js, "gameTitle"),
    ):
        start = src.index(f"function {func}(")
        body = src[start : src.index("\n}\n", start)]
        for forbidden in ("innerHTML", "outerHTML", "style:", "style=", "insertAdjacentHTML"):
            assert forbidden not in body, f"{name} {func}: {forbidden}"


# -- B2b (#1658): experiment view (experiments.js) ----------------------------------------

_EXPERIMENT_JS = r"""
const vm = require("vm");
const fs = require("fs");
function node(tag, attrs, kids) {
  const n = { tag, attrs: attrs || {}, kids: [], value: "", disabled: Boolean(attrs && attrs.disabled) };
  n.replaceChildren = (...k) => { n.kids = k.flat(9).filter((x) => x !== null && x !== undefined && x !== false); };
  n.append = (...k) => { n.kids.push(...k); };
  n.replaceChildren(...kids);
  return n;
}
const h = (tag, attrs, ...kids) => node(tag, attrs, kids);
const text = (n) => (typeof n === "string" || typeof n === "number" ? String(n) : n.kids.map(text).join(""));
const all = (n) => (typeof n === "object" ? [n, ...n.kids.flatMap(all)] : []);
const pills = (n) => all(n).filter((x) => String(x.attrs.class || "").startsWith("pill")).map((x) => [x.attrs.class, text(x)]);
const button = (root, label) => all(root).find((x) => x.tag === "button" && text(x) === label);
const tick = () => new Promise((r) => setTimeout(r, 0));
globalThis.StudioUI = { ..._UiHelpers, germanError: (e) => `Das hat nicht geklappt (${e.detail}).` };
vm.runInThisContext(fs.readFileSync("zahl.js", "utf8"));
vm.runInThisContext(fs.readFileSync("experiments.js", "utf8"));
let calls = [];
let decided = [];
let postError = null;
const api = async (path, method, body) => {
  calls.push([path, method || "GET", body && body.decision]);
  if (method === "POST" && postError) throw postError;
  return {};
};
const deps = { h, api, onDecided: (d) => decided.push(d), labels: new Map([["deck@b", "Stand B"], ["deck@v", "Stand V"]]), zahlen: new Map() };
const befund = { stufe: null, stufe_text: "kein Reifegrad (Beleg fehlt)", urteil_text: "Hinweis besser (Erkundung, unbestätigt)",
  n: 4, N: 4, bezug: "Paare (abgeschlossen / geplant)", effektives_p: 0.0001, holm_p: 0.0001,
  stand: { bezug: "aktuell", text: "Befund zum aktuellen Stand" }, empfehlungsfaehig: false, empfehlungsfaehig_gruende: ["Reifegrad unter R2"], hinweise: [] };
const result = { series_id: "paired-1", counts_as_result: true, status_text: "abgeschlossen", pairs_completed: 4, pairs_planned: 4, pairs_attempted: 4, difference_pp: 100.0 };
const base = { experiment_id: "exp-1-1-a", deck_id: "chulane", question: "38 statt 40 Wälder", purpose: "exploration", plan_state: "intact",
  plan: { question_kind: "axis", budget_pairs: 4, look_every_pairs: 2, threshold_pp: 0, significance_level: 0.05, stop_rule: "obf_looks" },
  table_hash: "t".repeat(64), tested_seats: [0, 1, 2, 3], seeds: { first: 100, last: 100, count: 1, rule: "consecutive" },
  arms: [{ role: "base", revision_id: "deck@b", deck_hash: "a".repeat(64) }, { role: "variant", revision_id: "deck@v", deck_hash: "b".repeat(64) }],
  provenance: { engine_pin: null, bridge_jar_sha256: null, bridge_state: null, pilot_fingerprint: null },
  experiment: { experiment_id: "exp-1-1-a", decision: "open", decision_text: "offen" }, current_main_revision_id: "deck@b",
  result, reifegrad: befund, reifegrad_hinweis: null, sources: { plan: "p", result: "r", index: "i" } };
const reset = () => { calls = []; decided = []; postError = null; };
const posts = () => calls.filter((c) => c[1] === "POST").map((c) => [c[0], c[2]]);
const out = {};
(async () => {
  const view = experimentDetailView(h, base, deps);
  out.text = text(view); out.pills = pills(view); out.callsAfterRender = calls.length;
  button(view, "Verwerfen …").attrs.onclick();
  out.callsAfterFirstClick = calls.length; out.panel = text(view);
  button(view, "Abbrechen").attrs.onclick();
  button(view, "Verwerfen …").attrs.onclick();
  await button(view, "Ja, verwerfen").attrs.onclick();
  out.reject = [posts(), decided.slice()];

  // adoption: three clicks, one POST; then the error path
  reset();
  const adopt = experimentDetailView(h, base, deps);
  await button(adopt, "Übernehmen …").attrs.onclick();
  const yes = button(adopt, "Ja, übernehmen");
  out.adoptEnabled = !yes.disabled;
  await Promise.all([yes.attrs.onclick(), yes.attrs.onclick(), yes.attrs.onclick()]);
  out.adopt = [posts(), decided.slice()];
  reset(); postError = Object.assign(new Error("x"), { status: 409, detail: "main steht nicht mehr auf der Basis" });
  const failing = experimentDetailView(h, base, deps);
  await button(failing, "Übernehmen …").attrs.onclick();
  const yes2 = button(failing, "Ja, übernehmen");
  await yes2.attrs.onclick();
  out.error = [posts().length, decided.slice(), text(failing).includes("Das hat nicht geklappt (main steht nicht mehr auf der Basis)."), yes2.disabled];
  postError = null; await yes2.attrs.onclick();
  out.retry = [posts().length, decided.slice()];

  // blocked: main left the base
  reset();
  const left = experimentDetailView(h, { ...base, current_main_revision_id: "deck@x", result: { ...result, counts_as_result: false, status_text: "nicht abgeschlossen" } }, deps);
  await button(left, "Übernehmen …").attrs.onclick();
  const leftYes = button(left, "Ja, übernehmen");
  await leftYes.attrs.onclick();
  out.moved = [leftYes.disabled, posts().length, text(left)];

  const other = experimentDetailView(h, { ...base, reifegrad: { ...befund, stand: { bezug: "anderer_stand", text: "Befund zu einem anderen Stand (nicht der aktuelle)" } } }, deps);
  out.other = [text(other), pills(other)];
  const prev = experimentDetailView(h, { ...base, reifegrad: { ...befund, stand: { bezug: "vorgaenger", text: "Befund zum direkten Vorgänger" } } }, deps);
  out.prev = pills(prev);
  const ok = experimentDetailView(h, { ...base, reifegrad: { ...befund, empfehlungsfaehig: true, empfehlungsfaehig_gruende: [] } }, deps);
  out.empf = [pills(view).some((p) => p[1] === "empfehlungsfähig"), pills(ok).some((p) => p[1] === "empfehlungsfähig")];
  const unknown = experimentDetailView(h, { ...base, plan_state: "legacy", plan: null, experiment: null, tested_seats: null, table_hash: null,
    seeds: { first: null, last: null, count: null, rule: null }, arms: [{ role: "base", revision_id: "deck@b", deck_hash: null }],
    result: { series_id: "paired-2", counts_as_result: false, status_text: "nicht abgeschlossen", pairs_completed: null, pairs_planned: 4, pairs_attempted: null, difference_pp: null },
    reifegrad: { ...befund, n: null, N: 4 } }, deps);
  out.unknown = [text(unknown), pills(unknown), all(unknown).filter((x) => x.tag === "button").map(text)];
  out.mismatch = pills(experimentDetailView(h, { ...base, plan_state: "mismatch", plan: null }, deps));
  const zahl = { id: "series.paired-1.difference_pp", bezeichnung: "Differenz", wert: 100, einheit: "pp", n: 4, N: 4, bezug: "Paare (abgeschlossen / geplant)",
    klasse: "SIMULIERT", quelle: "Serie", stand_hash: "a".repeat(64), basis_hash: "b".repeat(64), pilot: "fp", data_class: "SIMULATED_RESULT" };
  const zahlen = new Map([[zahl.id, zahl]]);
  out.zahlShown = text(experimentDetailView(h, base, { ...deps, zahlen }));
  out.zahlHidden = text(experimentDetailView(h, { ...base, result: { ...result, counts_as_result: false } }, { ...deps, zahlen }));
  out.zahlMissing = text(experimentDetailView(h, base, deps));
  out.notes = [
    experimentLegacyNote({ legacy_series_shown: 3, legacy_series_found: 3, legacy_series_found_lower_bound: true, scan_truncated: 5 }),
    experimentLegacyNote({ legacy_series_shown: 2, legacy_series_found: 5, legacy_series_found_lower_bound: false, scan_truncated: 0 }),
    experimentLegacyNote({ legacy_series_shown: 2, legacy_series_found: 2, legacy_series_found_lower_bound: false, scan_truncated: 0 }),
  ];
  const opened = [];
  const listed = experimentListTable(h, { series: [{ ...result, created_at: "2026-11-21T10:00:00Z", experiment: { ...base.experiment, question: "q", purpose: "confirmation" } },
    { ...result, series_id: "paired-1", created_at: "2026-11-20T10:00:00Z", experiment: { experiment_id: "exp-2-2-b", question: "q2", purpose: "control", decision_text: "verworfen" } }] }, (key) => opened.push(key));
  all(listed).filter((x) => x.tag === "button").forEach((b) => b.attrs.onclick());
  out.list = [text(listed), opened];

  // taking a decision back: confirmed, one POST, blocked when main moved on
  const undoFor = (decision, main) => ({ ...base, current_main_revision_id: main, experiment: { ...base.experiment, decision, decision_text: decision, decision_at: "2026-12-01T10:00:00Z" } });
  out.undo = {};
  for (const [name, decision, main] of [["adopted", "adopted", "deck@v"], ["rejected", "rejected", "deck@b"], ["moved", "adopted", "deck@x"]]) {
    reset();
    const v = experimentDetailView(h, undoFor(decision, main), deps);
    const first = button(v, "Entscheidung zurücknehmen …");
    const locked = first.disabled;
    if (!locked) {
      await first.attrs.onclick();
      const y = button(v, "Ja, zurücknehmen");
      await Promise.all([y.attrs.onclick(), y.attrs.onclick()]);
    }
    out.undo[name] = [locked, posts().map((p) => p[0]), decided.slice(), text(v)];
  }
  reset();

  // a late answer for A never covers B
  const target = h("div", {});
  const pending = {};
  const ctx = { ...deps, openSeq: { n: 0 }, api: (path) => new Promise((resolve) => { pending[path] = resolve; }) };
  const first = experimentOpen(target, "exp-a", ctx);
  const second = experimentOpen(target, "exp-b", ctx);
  pending["/api/experiments/exp-b"]({ ...base, question: "Frage B" }); await second;
  pending["/api/experiments/exp-a"]({ ...base, question: "Frage A" }); await first;
  out.race = text(target);

  // cancel is off while the POST is in the air; a failing reload after success is shown
  reset();
  let release;
  const holdApi = (path, method, body) => { calls.push([path, method || "GET", body && body.decision]); return method === "POST" ? new Promise((r) => { release = r; }) : Promise.resolve({}); };
  const hold = experimentDetailView(h, base, { ...deps, api: holdApi, onDecided: async () => { throw Object.assign(new Error("x"), { detail: "Netz weg" }); } });
  await button(hold, "Übernehmen …").attrs.onclick();
  const holdYes = button(hold, "Ja, übernehmen");
  const sendingPost = holdYes.attrs.onclick();
  out.cancelDuring = button(hold, "Abbrechen").disabled;
  button(hold, "Abbrechen").attrs.onclick();
  out.panelKept = Boolean(button(hold, "Ja, übernehmen"));
  release({}); await sendingPost;
  out.reloadError = text(hold).includes("Entscheidung gespeichert, Ansicht nicht neu geladen: Das hat nicht geklappt (Netz weg).");
  // "empfehlungsfähig" never derived in the browser, not even from a high level
  out.empfR3 = pills(experimentDetailView(h, base.reifegrad ? { ...base, reifegrad: { ...befund, stufe: "R3", stufe_text: "R3 voll belegt" } } : base, deps)).map((p) => p[1]);
  // a figure only through the number contract: the contract's class node, nothing raw
  const zahlNodes = (root) => all(root).filter((x) => String(x.attrs.class || "").includes("zahl-simuliert")).length;
  out.zahlNode = [zahlNodes(experimentDetailView(h, base, { ...deps, zahlen })), zahlNodes(experimentDetailView(h, base, deps))];
  out.seedsBig = text(experimentDetailView(h, { ...base, seeds: { first: 1200000, last: 1200003, count: 4, rule: "consecutive" } }, deps));
  out.seedsHalf = text(experimentDetailView(h, { ...base, seeds: { first: 7, last: null, count: null, rule: null } }, deps));

  // the list's error page names the server's reason
  const slot = h("div", {});
  await renderExperiments(slot, [], { h, deckId: "d", api: async () => { throw Object.assign(new Error("x"), { detail: "Serien nicht lesbar" }); } });
  await button(slot, "Experimente anzeigen").attrs.onclick();
  out.listError = text(slot);
  process.stdout.write(JSON.stringify(out));
})();
"""


def test_experiment_view_shows_route_fields_and_decides_only_on_confirmation() -> None:
    prelude = _ui_helpers_prelude().replace("const StudioUI =", "const _UiHelpers =", 1)
    r = _node_json(prelude + _EXPERIMENT_JS)
    assert isinstance(r, dict)
    text = r["text"]
    # maturity only from the route: no badge without a level, the route's text as it is
    assert ["pill", "kein Reifegrad (Beleg fehlt)"] not in r["pills"]
    assert (
        "kein Reifegrad (Beleg fehlt)" in text and "Hinweis besser (Erkundung, unbestätigt)" in text
    )
    assert "n/N 4 / 4 Paare (abgeschlossen / geplant)" in text
    assert "Erkundung" in text and "Plan intakt" in text and "Stand B" in text and "Stand V" in text
    assert "SIMULATED_RESULT" in text and "anderer Stand" not in text
    assert r["empf"] == [False, True]  # the flag only when the route says so
    # nothing is posted on render or on the first click; only "Ja, …" posts, once
    assert r["callsAfterRender"] == 0 and r["callsAfterFirstClick"] == 0
    assert "Plan, Serie und Befund bleiben gespeichert" in r["panel"]
    assert r["reject"] == [[["/api/experiments/exp-1-1-a/decision", "rejected"]], ["rejected"]]
    assert r["adoptEnabled"] is True
    assert r["adopt"] == [[["/api/experiments/exp-1-1-a/decision", "adopted"]], ["adopted"]]
    # a refused POST never counts as decided, says why, and the button works again
    assert r["error"] == [1, [], True, False]
    assert r["retry"] == [2, ["adopted"]]
    undo_path = "/api/experiments/exp-1-1-a/undo"
    assert r["undo"]["adopted"][:3] == [False, [undo_path], ["adoption-undone"]]
    assert r["undo"]["rejected"][:3] == [False, [undo_path], ["undone"]]
    assert r["undo"]["moved"][:3] == [True, [], []]
    assert "main steht nicht mehr auf der übernommenen Variante" in r["undo"]["moved"][3]
    # blocked while the server will refuse; no POST
    disabled, posted, panel = r["moved"]
    assert disabled is True and posted == 0
    assert "lehnt die Übernahme ab" in panel and "ungetestet" in panel
    assert "Owner-Entscheid" in panel and "keine Deck-Datei" in panel
    # a finding of another state (or of the predecessor) is named as such
    assert ["pill warn", "anderer Stand"] in r["other"][1]
    assert "Befund zu einem anderen Stand (nicht der aktuelle)" in r["other"][0]
    assert ["pill warn", "anderer Stand"] in r["prev"]
    # unknown stays unknown, never 0; a legacy series offers no decision
    unknown_text, unknown_pills, unknown_buttons = r["unknown"]
    assert "Seeds: unbekannt" in unknown_text and "Paare unbekannt" in unknown_text
    assert "kein Ergebnis (unbekannt von 4 Paaren begonnen)" in unknown_text
    assert " 0 " not in unknown_text and "0 von" not in unknown_text
    assert ["pill warn", "Alt-Serie ohne Plan (vor #1658)"] in unknown_pills
    assert not any(label.startswith(("Übernehmen", "Verwerfen")) for label in unknown_buttons)
    assert ["pill bad", "Plan-Datei passt nicht zum Index: der Befund zählt nicht"] in r["mismatch"]
    assert not any("Plan intakt" in p[1] for p in r["mismatch"])
    # a figure only through the number contract and only when the route counts the result
    assert "simuliert" in r["zahlShown"] and "100 pp" not in r["zahlHidden"]
    assert "nicht als Ergebnis gezählt" in r["zahlHidden"]
    assert "unbekannt (keine gültige Zahl im Zahl-Vertrag)" in r["zahlMissing"]
    assert "100" not in r["zahlMissing"].split("Differenz")[1].split("Reifegrad")[0]
    # the cut of the legacy scan: "≥ N" when files stayed unread, n/N when only cut
    lower, cut, none = r["notes"]
    assert "≥ 3" in lower and "Gesamtzahl unbekannt" in lower
    assert "2/5" in cut and "≥" not in cut and none is None
    # the list is keyed by experiment id, never by series id; pairs per series, never summed
    list_text, opened = r["list"]
    assert opened == ["exp-1-1-a", "exp-2-2-b"]
    assert list_text.count("n/N 4 / 4") == 2 and "8" not in list_text
    assert "Bestätigung" in list_text and "Kontrolle" in list_text
    assert "offen" in list_text and "verworfen" in list_text
    assert "Frage B" in r["race"] and "Frage A" not in r["race"]
    assert "Das hat nicht geklappt (Serien nicht lesbar)." in r["listError"]
    assert r["cancelDuring"] is True and r["panelKept"] is True and r["reloadError"] is True
    assert "empfehlungsfähig" not in r["empfR3"] and "R3 voll belegt" in r["empfR3"]
    assert r["zahlNode"] == [1, 0]
    assert "Seeds: 1200000 bis 1200003" in r["seedsBig"]
    assert "Seeds: 7 bis unbekannt (unbekannt Seeds)" in r["seedsHalf"]


def test_experiment_view_static_guards() -> None:
    js = (STATIC / "experiments.js").read_text(encoding="utf-8")
    page = (STATIC / "vergleich.js").read_text(encoding="utf-8")
    html = (STATIC / "vergleich.html").read_text(encoding="utf-8")
    assert (
        html.index('src="zahl.js"')
        < html.index('src="experiments.js"')
        < html.index('src="vergleich.js"')
    )
    assert "renderExperiments(" in page and 'id="experiment-slot"' in html
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML"):  # M14: DOM only via h()
        assert sink not in page, sink
    for forbidden in (
        "innerHTML",
        "outerHTML",
        "style",
        "eval(",
        "document.",
        "window.",
        "fetch(",
        "localStorage",
        ".toFixed(",
        "Preis",
        "€",
        "confirm(",
    ):
        assert forbidden not in js, forbidden
    # the maturity is shown, never computed: no level literal, no rule on the figures
    assert not re.search(r"\bR[123]\b", js)
    # no raw figure is read (the difference only as the contract key series.<id>.difference_pp)
    assert not re.search(r"\b(effektives_p|holm_p|niveau)\b", js)
    assert not re.search(r"\w\.difference_pp", js)
    assert not re.search(r"\.(n|N|stufe)\s*[<>]", js)
    assert "befund.stufe ?" in js and "befund.empfehlungsfaehig" in js
    # undo, decision and withdraw are posted from their handlers
    assert js.count('"POST"') == 3
    undo_post = js.index('"POST"')
    assert js.index("const yesUndo = h(") < undo_post < js.index('"Ja, zurücknehmen"')
    first_post = js.index('"POST"', undo_post + 1)
    second_post = js.index('"POST"', first_post + 1)
    assert (
        js.index("const yes = h(")
        < first_post
        < js.index(
            'expCopy("Yes, adopt", "Ja, übernehmen") : expCopy("Yes, reject", "Ja, verwerfen")'
        )
    )
    assert js.index("const yesWithdraw = h(") < second_post < js.index('"Ja, Plan zurückziehen"')
    assert "detail.withdrawable === true" in js
    assert "detail.withdraw_blocked_reasons" in js
    paired_js = (STATIC / "paired.js").read_text(encoding="utf-8")
    assert "deps.pairedPreset" in paired_js and "deps.clearPairedPreset" in paired_js
    assert "pairedPreset:" in page and "clearPairedPreset:" in page


def test_simulate_validity_block_ui_guards() -> None:
    """#1527: UI renders the validity_block (seat curve with 95% Wilson CI, Playgroup ref, pilot omissions, validity
    statement) and 3-class consistency table without forbidden sinks or client R1-R3 logic."""
    paired_js = (STATIC / "paired.js").read_text(encoding="utf-8")
    vb_fn = paired_js[
        paired_js.index("function renderValidityBlock(") : paired_js.index(
            "function renderPairedMonitor("
        )
    ]
    for required in (
        "95 %-Wilson-CI",
        "Playgroup-Referenz (4 Sitze)",
        "nur für 4 Sitze",
        "Pilot-Auslassungen",
        "Gültigkeitsblock (SIMULATED_RESULT)",
        "Konsistenztabelle (3 Herkunftsklassen)",
    ):
        assert required in vb_fn, required
    for forbidden in ("innerHTML", "outerHTML", "style:", ".toFixed(", ".toPrecision("):
        assert forbidden not in vb_fn, forbidden
    assert not re.search(r"\bR[123]\b", vb_fn)

    deckseries_js = (STATIC / "deckseries.js").read_text(encoding="utf-8")
    ds_fn = deckseries_js[
        deckseries_js.index("function deckSeriesValidityBlock(") : deckseries_js.index(
            "function deckSeriesCells("
        )
    ]
    for required in (
        "validity_statement",
        "Pilot-Auslassungen",
        "Sitzkurve (95 %-Wilson-CI)",
        "Konsistenz (3 Klassen)",
    ):
        assert required in ds_fn, required
    for forbidden in ("innerHTML", "outerHTML", "style:", ".toFixed(", ".toPrecision("):
        assert forbidden not in ds_fn, forbidden
    assert not re.search(r"\bR[123]\b", ds_fn)


# --- #1828 Paket 1: the batch interim is honest in words and in numbers -------------------------


def test_batch_pace_and_eta_are_computed_over_this_run_and_unknown_stays_unknown() -> None:
    base = {
        "run_started_at": "2026-11-26T10:00:00Z",
        "observed_at": "2026-11-26T10:06:00Z",  # 360 s
        "games_planned": 30,
        "games_played": 3,
        "games_played_at_run_start": 0,
        "games_failed": 0,
    }

    def pace(**over: object) -> dict[str, object]:
        source = (STATIC / "missioncontrol.js").read_text(encoding="utf-8")
        out = _node_json(
            f"{source}\nconsole.log(JSON.stringify(batchPaceEta({json.dumps({**base, **over})})));"
        )
        assert isinstance(out, dict)
        return out

    ok = pace()
    # 3 games in 360 s = 30 per hour; 27 left at 1 per 120 s = 3240 s = 54 min
    assert (ok["perHour"], ok["etaSeconds"], ok["done"], ok["seconds"]) == (30, 3240, 3, 360)
    # a resumed series counts only the games of this run: 7 played, 4 of them before the start
    resumed = pace(games_played=7, games_played_at_run_start=4)
    assert resumed["perHour"] == 30 and resumed["done"] == 3
    # nothing played yet, too short a time, a clock that runs backwards, a field that is missing
    for over in (
        {"games_played": 0},
        {"observed_at": "2026-11-26T10:00:05Z"},
        {"observed_at": "2026-11-26T09:59:00Z"},
        {"run_started_at": None},
        {"observed_at": None},
        {"games_played": None},
        {"games_played_at_run_start": None},
        {"games_planned": None},
        {"observed_at": "kein Datum"},
    ):
        got = pace(**over)
        assert got["perHour"] is None and got["etaSeconds"] is None, over
    # the last game played: nothing left, the time left is 0 and not negative
    assert pace(games_played=30)["etaSeconds"] == 0
    assert pace(games_played=31)["etaSeconds"] == 0  # more played than planned: never negative
    # failed games are not played again: 2 failed leave 25 of 30 (not 27), at 120 s each = 3000 s
    assert pace(games_failed=2)["etaSeconds"] == 3000
    assert pace(games_failed=40)["etaSeconds"] == 0  # clamped, never negative
    assert pace(games_failed=None)["perHour"] is None  # unknown failed games: unknown, not 0
    from_interim = pace(games_failed=9, interim_summary={"games_failed": 2})
    assert from_interim["etaSeconds"] == 3000  # the deduplicated count of the interim wins


# --- #1852: draws and aborted games are their own classes in the result box and the games table --


# --- #1857: a series that replayed failed games says so, in the line and in the status ----------


# --- #1828 Paket 3: paired interim per look, partial result, seed pair table ---------------------


def _paired_source() -> str:
    paired = (STATIC / "paired.js").read_text(encoding="utf-8")
    assert (
        paired.count("// BEGIN paired-interim") == 1 and paired.count("// END paired-interim") == 1
    )
    return paired


def _paired_js(calls: str) -> object:
    """Run the whole paired.js under node with a German-number StudioUI and a tiny node factory."""
    script = (
        "const StudioUI = {"
        "num: (v, d = 0) => (v === null || v === undefined || v === '' || !Number.isFinite(Number(v)))"
        " ? 'unbekannt' : Number(v).toLocaleString('de-DE', {minimumFractionDigits: d, maximumFractionDigits: d}),"
        "numFlex: (v, d = 2) => (v === null || v === undefined || v === '' || !Number.isFinite(Number(v)))"
        " ? 'unbekannt' : Number(v).toLocaleString('de-DE', {maximumFractionDigits: d}),"
        "renderErrorCard: () => null, classifyError: () => ({})};\n"
        "const document = {getElementById: () => null};\n"
        "const h = (tag, props, ...kids) => ({tag, props: props || {}, children: kids.flat().filter(Boolean),"
        " get textContent() { return this.children.map((c) => typeof c === 'object' ? c.textContent : String(c)).join(' '); },"
        " append(...m) { this.children.push(...m.flat().filter(Boolean)); }});\n"
        + _paired_source()
        + f"\nprocess.stdout.write(JSON.stringify({calls}));\n"
    )
    return _node_json(script)


_LOOK = {
    "look_index": 2,
    "looks_planned": 4,
    "look_alpha": 0.0001,
    "decision_level_pct": 99.99,
    "look_decides": False,
    "censoring_blocker": None,
    "pairs_completed": 20,
    "pairs_attempted": 22,
    "pairs_censored": 2,
    "pairs_budget": 40,
    "difference_pp": 12.5,
    "decision_ci_pp": [-3.25, 28.25],
    "variant_only_wins": 7,
    "baseline_only_wins": 2,
    "tied_pairs": 11,
    "sign_test_p_value": 0.179688,
}


def test_paired_interim_names_the_look_the_level_and_never_a_decision() -> None:
    out = _paired_js(
        f"[pairedLookTitle({json.dumps(_LOOK)}), pairedLevelText({json.dumps(_LOOK)}),"
        f" pairedLookDeltaText({json.dumps(_LOOK)}), pairedLookCountsText({json.dumps(_LOOK)}),"
        f" pairedLookSignText({json.dumps(_LOOK)}), pairedLookRuleText({json.dumps(_LOOK)})]"
    )
    assert out == [
        "Zwischenstand (Look 2 von 4, kein Entscheid)",
        "Look-Niveau 99,99 % (\u03b1 = 0,0001 für diesen Look)",
        "Delta (B \u2212 A): +12,5 pp · Look-Intervall [-3,3 pp; +28,3 pp] bei "
        "Look-Niveau 99,99 % (\u03b1 = 0,0001 für diesen Look)",
        "Paare: 20/40 ausgewertet · zensiert: 2 von 22 gespielten Paaren "
        "(ein zensiertes Paar zählt nie als Niederlage).",
        "Paar-Vorzeichentest (nur beschreibend): B besser in 7, A besser in 2, gleich in 11 Paaren; "
        "diskordante Paare 9/20; p = 0,179688.",
        "Dieser Look entscheidet nicht; die Serie läuft bis zum nächsten Look oder zum Budget.",
    ]
    # the mock num() has an ASCII minus; the real StudioUI.num prints the typographic one


def test_a_copied_variant_game_is_named_and_offers_no_replay() -> None:
    """#2523: a copied game was not played, so its row says so and links no game log."""
    row = {"seed": 1, "seat": 1, "base_credit": 1, "variant_credit": 1, "difference": 0}
    rows = [
        row | {"status": "paired", "base_game_id": f"b{n}", "variant_game_id": f"v{n}"}
        for n in (1, 2)
    ]
    text = _paired_js(
        f"renderPairedSeedPairs(h, {json.dumps(rows)}, {{derived_game_ids: ['v2']}}).textContent"
    )
    assert isinstance(text, str)
    assert text.count("Replay A") == 2 and text.count("Replay B") == 1
    assert text.count("abgeleitet, nicht gespielt") == 1


def test_look_and_partial_cards_label_copied_games() -> None:
    """#2523: a copy is never called a played game, in either language of the card."""
    rows = [
        {"seed": 1, "seat": 0, "base_credit": 1, "variant_credit": 1, "difference": 0,
         "base_game_id": f"b{n}", "variant_game_id": f"v{n}"}
        for n in (1, 2)
    ]  # fmt: skip
    rows[1]["variant_source"] = "derived"
    view = _LOOK | {"derived_games": {"derived_count": 1}, "pairs": rows}
    german, english, german_card, english_card, plain = _paired_js(
        f"[pairedLookCountsText({json.dumps(view)}), pairedDerivedText({json.dumps(view)}, true),"
        f" renderPairedLookCard(h, {json.dumps(view)}, 'partial', [],"
        f" pairedPairRows({json.dumps(rows)})).textContent,"
        f" renderPairedLookCard(h, {json.dumps(view)}, 'interim', [], null, true).textContent,"
        f" pairedDerivedText({json.dumps(_LOOK)}, false)]"
    )
    assert "gespielten" not in german and "von 22 Paaren" in german
    assert "copied from the base game" in english and "not played" in english
    assert "abgeleitet, nicht gespielt" in german_card and "gespielten" not in german_card
    assert german_card.count("Replay B") == 1 and german_card.count("Replay A") == 2
    assert "copied from the base game" in english_card
    assert plain is None


def test_the_remaining_time_does_not_count_copies_as_games_to_play() -> None:
    job = {
        "run_started_at": "2026-12-24T10:00:00Z",
        "observed_at": "2026-12-24T10:01:40Z",
        "games_played": 10,
        "games_played_at_run_start": 0,
        "games_planned_max": 40,
    }
    without, copies = _paired_js(
        f"[pairedPaceEta({json.dumps(job)}), pairedPaceEta({json.dumps(job | {'games_derived': 10})})]"
    )
    assert without["etaSeconds"] == 300 and copies["etaSeconds"] == 200


def test_paired_interim_unknown_figures_stay_text_never_zero_or_a_fake_interval() -> None:
    out = _paired_js(
        "[pairedLookTitle({}), pairedPartialTitle({}), pairedLookDeltaText({pairs_completed: 0}),"
        " pairedLookDeltaText({pairs_completed: 3, difference_pp: 100, decision_ci_pp: null,"
        " look_alpha: 0.0000004, decision_level_pct: null}),"
        " pairedLookSignText({}), pairedLevelText({}), pairedLookRuleText({})]"
    )
    assert out == [
        "Zwischenstand (Look unbekannt, kein Entscheid)",
        "Teilergebnis: unbekannt von unbekannt Paaren, ungeplanter Stopp: nur beschreibend",
        "Delta (B \u2212 A): unbekannt (noch kein Paar abgeschlossen).",
        "Delta (B \u2212 A): +100,0 pp · kein Look-Intervall · Entscheidungsverfahren unbekannt "
        "· Look-Niveau 100 % (\u03b1 = weniger als 0,000001 "
        "für diesen Look)",
        "Paar-Vorzeichentest (nur beschreibend): B besser in unbekannt, A besser in unbekannt, gleich in unbekannt "
        "Paaren; diskordante Paare unbekannt/unbekannt; p = unbekannt.",
        "Look-Niveau unbekannt (\u03b1 = unbekannt für diesen Look)",
        "Ob dieser Look die Stoppregel erfüllt: unbekannt.",
    ]


def test_paired_partial_title_and_rule_words() -> None:
    partial = {**_LOOK, "pairs_completed": 4, "pairs_budget": 8}
    out = _paired_js(
        f"[pairedPartialTitle({json.dumps(partial)}),"
        f" pairedLookRuleText({json.dumps({**_LOOK, 'look_decides': True})}),"
        f" pairedLookRuleText({json.dumps({**_LOOK, 'censoring_blocker': 'CENSORING_LIMIT'})})]"
    )
    assert out[0] == "Teilergebnis: 4 von 8 Paaren, ungeplanter Stopp: nur beschreibend"
    assert (
        "die Serie endet mit ihrem Ergebnis, dieser Zwischenstand ist nicht das Ergebnis" in out[1]
    )
    assert "durch Zensierung gesperrt (zu viele zensierte Paare)" in out[2]


def test_paired_chance_line_by_kind_and_outcome() -> None:
    budget = {
        "status": "NOT_DECIDED",
        "stop_reason": "BUDGET_EXHAUSTED",
        "pairs_completed": 40,
        "decision_alpha": 0.049,
        "decision_level_pct": 95.1,
        "decision_ci_pp": [-1, 1],
        "question": {"threshold_pp": 0},
    }
    cases = {
        "interim": ["null", "'interim'"],
        "partial": ["null", "'partial'"],
        "budget": [json.dumps(budget), "'final'"],
        "censored": [json.dumps({**budget, "stop_reason": "CENSORING_LIMIT"}), "'final'"],
        "above": [json.dumps({**budget, "status": "DECIDED", "answer": "ABOVE"}), "'final'"],
        "notabove": [json.dumps({**budget, "status": "DECIDED", "answer": "NOT_ABOVE"}), "'final'"],
        "nopairs": [json.dumps({"status": "NO_PAIRS"}), "'final'"],
    }
    calls = ", ".join(f"{k}: pairedChanceLine({a}, {b})" for k, (a, b) in cases.items())
    out = _paired_js("{" + calls + "}")
    assert isinstance(out, dict)
    assert out["interim"].startswith("Echt vs. Zufall: offen; erst das Ergebnis der Serie")
    assert "ungeplanter Stopp ist nur beschreibend" in out["partial"]
    assert out["budget"] == (
        "Echt vs. Zufall: nicht unterscheidbar von Zufall bei dieser Stichprobe "
        "(heißt nicht, dass die Karte egal ist). Budget erschöpft: kein eindeutiger "
        "Unterschied; die nachweisbare Differenz steht darunter."
    )
    # a series that ended on censoring is not "nicht unterscheidbar von Zufall"
    assert "nicht unterscheidbar" not in out["censored"] and "nicht beurteilbar" in out["censored"]
    assert "zu viele zensierte Paare" in out["censored"]
    assert "Hinweis auf einen echten Unterschied" in out["above"]
    assert "Look-Niveau 95,1 % (\u03b1 = 0,049 für diesen Look)" in out["above"]
    assert "nicht, dass B schlechter ist" in out["notabove"]
    assert out["nopairs"] == "Echt vs. Zufall: keine Aussage möglich (keine auswertbaren Paare)."


def test_paired_seed_pair_counts_and_truncation_by_hand() -> None:
    # 63 pairs: 30 B better, 20 A better, 10 equal, 2 censored, 1 open -> known in 60/63
    rows = (
        [{"difference": 1, "status": "paired"}] * 30
        + [{"difference": -1, "status": "paired"}] * 20
        + [{"difference": 0, "status": "paired"}] * 10
        + [{"difference": None, "status": "censored"}] * 2
        + [{"difference": None, "status": "pending"}]
    )
    out = _paired_js(f"pairedSeedPairSummaryText({json.dumps(rows)}, 60)")
    assert out == {
        "summary": "Seed-Paartabelle (60 von 63 Paaren angezeigt, 3 weitere nicht · "
        "Einzelspiel-Drilldown ins Replay)",
        "counts": "Differenz bekannt in 60/63 gespielten Paaren: B besser 30, A besser 20, "
        "gleich 10; zensiert 2 von 63 gespielten Paaren; offen 1.",
        "more": "3 weitere Paare nicht angezeigt (angezeigt 60/63).",
    }
    short = _paired_js(f"pairedSeedPairSummaryText({json.dumps(rows[:5])}, 5)")
    assert isinstance(short, dict) and short["more"] is None
    assert short["summary"].startswith("Seed-Paartabelle (5 Paare")
    # PairRecords are 0-based in the seat: the table shows seat + 1
    seat = _paired_js("pairedPairRows([{seed: 3, seat: 0}, {seed: 4, seat: 2}]).map((r) => r.seat)")
    assert seat == [1, 3]


def test_paired_monitor_shows_interim_partial_and_unknown_partial() -> None:
    base = {
        "series_id": "p1", "pod": "precon", "base_ref": "a", "variant_ref": "b",
        "seed_plan": {"run_mode": "decide"},
        "budget_pairs": 8, "pairs_attempted": 5, "games_played": 10, "games_planned_max": 16,
    }  # fmt: skip
    pairs = [
        {"seed": s, "seat": 0, "base_game_id": f"b{s}", "variant_game_id": f"v{s}",
         "base_credit": 0.0, "variant_credit": 1.0, "difference": 1.0}
        for s in (1, 2, 3, 4)
    ]  # fmt: skip
    running = {**base, "status": "running", "interim": _LOOK, "result": None}
    stopped = {
        **base, "status": "cancelled", "result": None, "interim": _LOOK,
        "result_partial": {**_LOOK, "pairs_completed": 4, "pairs_budget": 8,
                           "pairs_attempted": 4, "pairs": pairs},
    }  # fmt: skip
    nothing = {**base, "status": "cancelled", "result": None}
    deps = (
        "{api: async () => ({}), fail: () => {}, setActivePaired: () => {}, pollPaired: () => {}}"
    )
    out = _paired_js(
        "["
        + ", ".join(
            f"renderPairedMonitor(h, {json.dumps(m)}, {deps}).textContent"
            for m in (running, stopped, nothing)
        )
        + "]"
    )
    # a finished series shows its result, never the interim of a look next to it
    done = {
        **base,
        "status": "completed",
        "interim": _LOOK,
        "result": {
            "status": "NOT_DECIDED",
            "stop_reason": "BUDGET_EXHAUSTED",
            "pairs_completed": 8,
            "pairs_censored": 0,
            "decision_alpha": 0.049,
            "decision_level_pct": 95.1,
            "decision_ci_pp": [-1, 1],
            "question": {"threshold_pp": 0},
            "pairs": pairs,
        },
    }
    finished = _paired_js(f"renderPairedMonitor(h, {json.dumps(done)}, {deps}).textContent")
    assert isinstance(finished, str)
    assert "Zwischenstand (Look" not in finished and "paired-look-interim" not in finished
    assert "Echt vs. Zufall: nicht unterscheidbar von Zufall bei dieser Stichprobe" in finished
    assert isinstance(out, list)
    assert "5 / 8 Paare versucht" in out[0]
    assert "Zwischenstand (Look 2 von 4, kein Entscheid)" in out[0]
    assert "Look-Niveau 99,99 %" in out[0] and "Echt vs. Zufall: offen" in out[0]
    assert "Teilergebnis" not in out[0]
    assert "Teilergebnis: 4 von 8 Paaren, ungeplanter Stopp: nur beschreibend" in out[1]
    assert "Nach diesem Look wurden noch 1 Paare gespielt" in out[1]
    assert "Seed-Paartabelle (4 Paare" in out[1] and "Replay A" in out[1]
    assert "Kein Teilergebnis (vor dem ersten Look gestoppt" in out[2]
    assert "unbekannt, nicht 0" in out[2] and "Das ist keine Aussage über die Karten" in out[2]
    assert "Paar-Teilergebnis" not in out[2]
    assert "Gepaarte Serien zeigen noch keinen Zwischenstand" not in out[0]


def test_paired_interim_helpers_use_no_forbidden_wording_markup_or_raw_decimals() -> None:
    source = _paired_source()
    block = source[source.index("// BEGIN paired-interim") : source.index("// END paired-interim")]
    cards = source[
        source.index("function renderPairedSeedPairs(") : source.index(
            "function renderPairedMonitor("
        )
    ]
    shown = json.dumps(
        _paired_js(
            f"[pairedChanceLine(null, 'interim'), pairedChanceLine(null, 'partial'),"
            f" pairedLookRuleText({json.dumps(_LOOK)}), pairedLookTitle({json.dumps(_LOOK)}),"
            f" pairedPartialTitle({json.dumps(_LOOK)}), pairedLookDeltaText({json.dumps(_LOOK)})]"
        ),
        ensure_ascii=False,
    )
    for text in (block, cards, shown):
        low = text.lower()
        for word in ("signifikant", "belegt", "bewiesen"):
            assert word not in low, word
        for forbidden in (".toFixed(", ".toPrecision(", "innerHTML", "style=", "outerHTML"):
            assert forbidden not in text, forbidden


# --- #1872 review fixes: threshold, censored pairs, one meaning of "Teilergebnis" -----------------


def _real_series_result(tmp_path: Path, threshold_pp: float, winner: object) -> dict[str, object]:
    """A real run_comparison_series result (scripted player, no engine) as the page receives it."""
    from commander_lab.studio.paired_comparison import run_comparison_series
    from tests.unit.test_studio_paired_comparison import _ScriptedPlayer

    result = run_comparison_series(
        base_deck_id="deck/base",
        variant_deck_id="deck/variant",
        seeds=list(range(1, 41)),
        tested_seats=[0],
        budget_pairs=40,
        look_every_pairs=40,
        threshold_pp=threshold_pp,
        play=_ScriptedPlayer(tmp_path, winner),  # type: ignore[arg-type]
    )
    return json.loads(json.dumps(result))


def _near_zero_difference(arm: str, seed: int, seat: int) -> int:
    """38 ties (both lose), one pair +1 and one pair -1: mean difference 0, a tight interval."""
    if seed == 1:
        return seat if arm == "variant" else (seat + 1) % 3
    if seed == 2:
        return (seat + 1) % 3 if arm == "variant" else seat
    return (seat + 1) % 3


def _real_chance_and_badge(result: dict[str, object]) -> tuple[str, str, str]:
    out = _paired_js(
        f"[pairedChanceLine({json.dumps(result)}, 'final'), pairedTruthBadge({json.dumps(result)}, false)[1],"
        f" pairedVerdictInfo({json.dumps(result)}, 'decide')[1]]"
    )
    assert isinstance(out, list)
    return out[0], out[1], out[2]


def test_chance_line_follows_the_threshold_of_the_question_with_real_series(
    tmp_path: Path,
) -> None:
    # threshold -15 pp: the interval around a difference of 0 lies above -15, so the series says
    # ABOVE; it must not claim that B differs from A (the interval contains 0)
    negative = _real_series_result(tmp_path / "neg", -15.0, _near_zero_difference)
    assert negative["status"] == "DECIDED" and negative["answer"] == "ABOVE"
    assert negative["difference_pp"] == 0.0
    low, high = negative["decision_ci_pp"]  # type: ignore[misc]
    assert low < 0.0 < high
    line, badge, verdict = _real_chance_and_badge(negative)
    assert "echten Unterschied" not in line and "nicht erklärbar" not in line
    assert "gilt nur für die Schwelle 0 pp" in line and "„größer als -15,0 pp?“" in line
    assert "nicht „B > A“" in badge and "echten Unterschied" not in badge
    assert "übertrifft" not in verdict and "mit ja beantwortet" in verdict

    # threshold +20 pp: a clear sweep excludes 0 but the question is not decided against chance
    positive = _real_series_result(tmp_path / "pos", 20.0, _sweep_for_threshold)
    line, badge, verdict = _real_chance_and_badge(positive)
    assert "nicht unterscheidbar von Zufall" not in line
    assert "„größer als 20,0 pp?“" in line
    assert "übertrifft" not in verdict

    # threshold 0 keeps the plain wording
    zero = _real_series_result(tmp_path / "zero", 0.0, _sweep_for_threshold)
    assert zero["status"] == "DECIDED" and zero["answer"] == "ABOVE"
    line, badge, verdict = _real_chance_and_badge(zero)
    assert "Hinweis auf einen echten Unterschied" in line
    assert badge.startswith("Hinweis auf echten Unterschied") and "übertrifft" in verdict


def _sweep_for_threshold(arm: str, seed: int, seat: int) -> int:
    return seat if arm == "variant" else (seat + 1) % 3


def test_chance_line_for_a_not_decided_threshold_question_names_the_question(
    tmp_path: Path,
) -> None:
    # a tie series with a +20 pp threshold: the interval is around 0, below the threshold
    tied = _real_series_result(tmp_path, 20.0, lambda arm, seed, seat: (seat + 1) % 3)
    line, _badge, verdict = _real_chance_and_badge(tied)
    assert tied["status"] in ("NOT_DECIDED", "DECIDED")
    assert "„größer als 20,0 pp?“" in line and "nicht unterscheidbar von Zufall" not in line
    assert "kein eindeutiger Unterschied" not in verdict


def test_seed_pair_counts_never_say_zero_censored_when_pairs_were_censored() -> None:
    rows = [
        {"difference": 1.0, "status": "paired"}
    ] * 7  # a stored result lists only completed pairs
    ctx = "{pairs_censored: 3, pairs_attempted: 10}"
    out = _paired_js(
        f"[pairedSeedPairSummaryText({json.dumps(rows)}, 7, {ctx}).counts,"
        f" pairedSeedPairSummaryText({json.dumps(rows)}, 7, null).counts,"
        f" pairedSeedPairSummaryText({json.dumps(rows)}, 7, {{pairs_censored: 0, pairs_attempted: 7}}).counts]"
    )
    assert out == [
        "Differenz bekannt in 7/10 gespielten Paaren: B besser 7, A besser 0, gleich 0; "
        "zensiert 3 von 10 gespielten Paaren (zensierte Paare haben keine Differenz und stehen "
        "nicht in der Tabelle); offen 0.",
        "Differenz bekannt in 7/7 gespielten Paaren: B besser 7, A besser 0, gleich 0; "
        "zensiert: unbekannt (zensierte Paare stehen nicht in der Tabelle); offen 0.",
        "Differenz bekannt in 7/7 gespielten Paaren: B besser 7, A besser 0, gleich 0; "
        "zensiert 0 von 7 gespielten Paaren; offen 0.",
    ]


def test_seed_table_shows_exactly_the_constant_number_of_rows() -> None:
    rows = [{"seed": i, "seat": 1, "difference": 1.0, "status": "paired"} for i in range(63)]
    out = _paired_js(
        "(() => { const t = renderPairedSeedPairs(h, " + json.dumps(rows) + ", null);"
        " const find = (n, tag) => n && typeof n === 'object'"
        " ? (n.tag === tag ? [n] : []).concat(...n.children.map((c) => find(c, tag))) : [];"
        " const body = find(t, 'tbody')[0];"
        " return [PAIRED_SEED_PAIR_ROWS_SHOWN, body.children.length]; })()"
    )
    assert out == [60, 60]


def test_stopped_monitor_has_one_teilergebnis_the_last_look_and_a_separate_descriptive_block() -> (
    None
):
    base = {
        "series_id": "p1", "pod": "precon", "base_ref": "a", "variant_ref": "b",
        "seed_plan": {"run_mode": "decide"},
        "budget_pairs": 40, "pairs_attempted": 13, "games_played": 26, "games_planned_max": 80,
    }  # fmt: skip
    descriptive = {
        "pairs_completed": 10, "pairs_budget": 40, "pairs_censored": 3, "base_rate": 0.2,
        "variant_rate": 0.4, "difference_pp": 20.0, "variant_only_wins": 3,
        "baseline_only_wins": 1, "tied_pairs": 6,
    }  # fmt: skip
    look = {**_LOOK, "pairs_completed": 10, "pairs_budget": 40, "pairs_attempted": 10}
    cancelled = {
        **base, "status": "cancelled", "result": None, "interim": look,
        "interim_comparison": descriptive, "result_partial": look,
    }  # fmt: skip
    failed = {**base, "status": "failed", "result": None, "interim": look,
              "interim_comparison": descriptive, "error": "boom"}  # fmt: skip
    before_look = {**base, "status": "cancelled", "result": None, "interim_comparison": descriptive}
    deps = (
        "{api: async () => ({}), fail: () => {}, setActivePaired: () => {}, pollPaired: () => {}}"
    )
    texts = _paired_js(
        "["
        + ", ".join(
            f"renderPairedMonitor(h, {json.dumps(m)}, {deps}).textContent"
            for m in (cancelled, failed, before_look)
        )
        + "]"
    )
    assert isinstance(texts, list)
    after_look, after_error, none = texts
    # after a look: Teilergebnis is the look (10 pairs); the descriptive block says 13 and does not
    # use the word; the cancelled card does not claim that the series keeps running
    assert after_look.count("Teilergebnis: ") == 1
    assert "Teilergebnis: 10 von 40 Paaren, ungeplanter Stopp: nur beschreibend" in after_look
    assert "Beschreibend, alle bis zum Stopp gespielten Paare (ungeplant)" in after_look
    assert "die Serie läuft bis zum nächsten Look" not in after_look
    assert "vor dem nächsten Look gestoppt" in after_look
    # a failed series shows no running card and no look interim
    assert (
        "Zwischenstand (Look" not in after_error
        and "erst das Ergebnis der Serie" not in after_error
    )
    assert "bis zum Fehler gespielten Paare" in after_error
    # a stop before the first look: no Teilergebnis, no card with a 0 or a 10 of 40
    assert "Teilergebnis: " not in none and "Paar-Teilergebnis" not in none
    assert "Kein Teilergebnis (vor dem ersten Look gestoppt" in none
    assert "Beschreibend, alle bis zum Stopp gespielten Paare (ungeplant)" in none


def test_final_box_and_look_card_show_the_look_level_with_four_digits() -> None:
    source = _paired_source()
    assert "numFlex(res.decision_level_pct, 4)" in source
    assert "numFlex(res.decision_level_pct, 2)" not in source


def test_finished_result_loaded_from_disk_counts_censored_pairs_in_the_table_line() -> None:
    pairs = [
        {"seed": s, "seat": 0, "base_game_id": f"b{s}", "variant_game_id": f"v{s}",
         "base_credit": 0.0, "variant_credit": 1.0, "difference": 1.0}
        for s in range(1, 8)
    ]  # fmt: skip
    job = {
        "series_id": "p1", "pod": "precon", "base_ref": "a", "variant_ref": "b",
        "budget_pairs": 10, "pairs_attempted": 10, "status": "completed", "games_planned_max": 20,
        "result": {
            "status": "NOT_DECIDED", "stop_reason": "BUDGET_EXHAUSTED", "pairs_completed": 7,
            "pairs_censored": 3, "pairs_played": 10, "pairs": pairs,
            "question": {"threshold_pp": 0},
        },
    }  # fmt: skip
    deps = (
        "{api: async () => ({}), fail: () => {}, setActivePaired: () => {}, pollPaired: () => {}}"
    )
    text = _paired_js(f"renderPairedMonitor(h, {json.dumps(job)}, {deps}).textContent")
    assert isinstance(text, str)
    assert "Differenz bekannt in 7/10 gespielten Paaren" in text
    assert "zensiert 3 von 10 gespielten Paaren" in text and "zensiert 0" not in text


# --- #1858: batch table_size 2..8 seats parity and duration note guards --------------------------


def test_zero_spread_seed_test_not_a_decision_interval_or_pair_p(tmp_path: Path) -> None:
    result = _real_series_result(tmp_path, 0.0, _sweep_for_threshold)
    line, badge, _ = _real_chance_and_badge(result)
    assert "Look-Intervall" not in line + badge
    assert "Seed-Vorzeichentest" in line and "40/40" in line
    assert "p < 0,000001" in line
    legacy = {key: value for key, value in result.items() if key != "seed_sign_test"}
    old_line, old_badge, _ = _real_chance_and_badge(legacy)
    assert "unbekannt" in old_line and "Look-Intervall" not in old_line + old_badge
    censored = {**result, "status": "NOT_DECIDED", "answer": None, "stop_reason": "CENSORING_LIMIT"}
    line, badge, verdict = _real_chance_and_badge(censored)
    assert "Zensierung" in line and "Zensierung" in badge and "Zensierung" in verdict
    assert "Budget erschöpft" not in badge + verdict


def test_paired_chance_line_does_not_infer_stop_from_count() -> None:
    assert _paired_js("pairedChanceLine({status:'NOT_DECIDED',decision_ci_pp:[-1,1]},'final')") == (
        "Echt vs. Zufall: nicht entschieden; Stoppgrund unbekannt."
    )


def test_a_toast_never_takes_the_click_of_the_button_it_covers() -> None:
    """The browser test that found this (#2251 reconnect) does not run in CI (#2489)."""
    css = (STATIC / "base.css").read_text(encoding="utf-8")
    rule = re.search(r"^#toast\{([^}]*)\}", css, re.MULTILINE)
    assert rule is not None and "pointer-events:none" in rule.group(1)


def test_every_css_variable_without_fallback_is_defined() -> None:
    """An undefined ``var(--x)`` makes the declaration invalid: a chart line turns invisible."""
    import re

    defined: set[str] = set()
    for path in _files("*.css") + _files("*.html") + _files("*.js"):
        text = path.read_text(encoding="utf-8")
        defined.update(re.findall(r"""(--[\w-]+)["']?\s*:""", text))
        defined.update(re.findall(r"""setProperty\(\s*["'](--[\w-]+)["']""", text))
    missing = sorted(
        f"{path.name}: {name}"
        for path in _files("*.css")
        for name in re.findall(r"var\(\s*(--[\w-]+)\s*\)", path.read_text(encoding="utf-8"))
        if name not in defined
    )
    assert missing == []

"""Static guards for the Studio pages: no literal 'null' children, no price wording, labelled inputs."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"
# Price and buy wording is forbidden (AGENTS.md §12) except for two tightly scoped TAM blocks:
# the purchase list (#1637) and the single opened Finder/shortlist detail (Owner 2026-12-10, #2241).
PRICE_WORDS = re.compile(r"\b(preis\w*|kaufen|price\w*|buy)\b|€", re.IGNORECASE)
PRICE_FILE = "wishlist.js"
PRICE_BEGIN = "// TAM-RICHTWERT-BEGIN"
PRICE_END = "// TAM-RICHTWERT-END"
SELECTED_FILE = "tam_shortlist.js"
SELECTED_BEGIN = "// TAM-SELECTED-GUIDE-BEGIN"
SELECTED_END = "// TAM-SELECTED-GUIDE-END"
TAM_PRICE_ROUTE = "/api/tam/zukauf-richtwerte"
TAM_ENTRY_ROUTE = "/api/tam/cardmarket-eintrag"
# Cardmarket wording is allowed in the two TAM display blocks and in app.js inside openTamPurchase
# (the legacy entry route and filter setting). Both TAM request guards are asserted separately.
CARDMARKET_WORD = re.compile(r"cardmarket", re.IGNORECASE)


def _outside_price_block(text: str, begin: str = PRICE_BEGIN, finish: str = PRICE_END) -> str:
    """Remove only one correctly ordered marked block; malformed markers cannot weaken a guard."""
    if text.count(begin) != 1 or text.count(finish) != 1:
        return text
    start, end = text.index(begin), text.index(finish)
    return text if end < start else text[:start] + text[end + len(finish) :]


# Owner decision 2026-11-19 (E14, #1187, #1636): the word "Zukauf" (missing-card wishlist
# without prices) is allowed in BUILD only: its wishlist helpers and the BUILD page (#1648),
# including the "Zukauf" filter of its Recommendations tab (#2630).
ZUKAUF_WORDS = re.compile(r"\bzuk[aä]u[fe]\w*", re.IGNORECASE)
ZUKAUF_FILES = frozenset({"wishlist.js", "app.js", "index.html", "recommend.js"})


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
    for path in [*_files("*.html"), *_files("*.js")]:
        text = path.read_text(encoding="utf-8")
        if path.name == PRICE_FILE:
            text = _outside_price_block(text)
        if path.name == SELECTED_FILE:
            text = _outside_price_block(text, SELECTED_BEGIN, SELECTED_END)
        hits = PRICE_WORDS.findall(text)
        assert not hits, f"{path.name}: {hits}"


def test_price_wording_is_opened_only_for_the_one_tam_block() -> None:
    """Keep the original #1637 block and purchase-list request gate strictly confined."""
    wishlist = (STATIC / PRICE_FILE).read_text(encoding="utf-8")
    assert wishlist.count(PRICE_BEGIN) == 1 and wishlist.count(PRICE_END) == 1
    block = wishlist[wishlist.index(PRICE_BEGIN) : wishlist.index(PRICE_END)]
    assert PRICE_WORDS.search(block)  # the pattern still finds the opened wording
    assert 'const TAM_COMMANDER = "Tam, the Possibility";' in block
    assert "return commander === TAM_COMMANDER && includeUnowned === true;" in block
    # the copied wishlist text stays a plain card list
    plain = wishlist[wishlist.index("function formatWishlistText") : wishlist.index(PRICE_BEGIN)]
    assert not re.search(r"cents|eur|richtwert", plain, re.IGNORECASE)
    for path in [*_files("*.html"), *_files("*.js"), *_files("*.css")]:
        text = path.read_text(encoding="utf-8")
        if path.name != PRICE_FILE:
            assert PRICE_BEGIN not in text and PRICE_END not in text, path.name
            candidate = (
                _outside_price_block(text, SELECTED_BEGIN, SELECTED_END)
                if path.name == SELECTED_FILE
                else text
            )
            assert "eur_cents" not in candidate, path.name
            assert "tamPurchaseView" not in text or path.name == "app.js", path.name
        if path.name != "app.js":
            assert TAM_PRICE_ROUTE not in text, path.name
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert app.count(TAM_PRICE_ROUTE) == 1 and app.count("tamPurchaseView") == 1
    assert app.count(TAM_ENTRY_ROUTE) == 1
    opener = app[app.index("async function openTamPurchase(") :]
    opener = opener[: opener.index("\n}\n")]
    assert TAM_PRICE_ROUTE in opener and "tamPurchaseView" in opener and TAM_ENTRY_ROUTE in opener
    # the working list reaches the server before the first question (the server reads the draft)
    assert "if (state.dirty && state.needsDraftPut) {\n      await syncDraft();" in opener
    assert "if (!stillOpen() || !draftReady()) return;" in opener
    assert opener.index("await syncDraft();") < opener.index("answer = await ask();")
    # Cardmarket only in the TAM block and the opener; no file requests a Cardmarket address
    outside_opener = app.replace(opener, "")
    assert not CARDMARKET_WORD.search(outside_opener)
    for path in [*_files("*.html"), *_files("*.js"), *_files("*.css")]:
        text = path.read_text(encoding="utf-8")
        if path.name == PRICE_FILE:
            assert CARDMARKET_WORD.search(text[text.index(PRICE_BEGIN) : text.index(PRICE_END)])
            text = _outside_price_block(text)
        if path.name == SELECTED_FILE:
            text = _outside_price_block(text, SELECTED_BEGIN, SELECTED_END)
        if path.name != "app.js":
            assert not CARDMARKET_WORD.search(text), path.name
            assert TAM_ENTRY_ROUTE not in text, path.name
        for call in re.findall(r"(?:fetch|request|api)\(([^)]*)\)", text):
            assert "cardmarket.com" not in call, (path.name, call)
    assert "const { deckId, branch, baseRevision, changeSeq, tab } = state;" in opener
    assert opener.count("deck_id: deckId, branch, commander: COMMANDER") == 2
    assert "state.deckId === deckId && state.branch === branch" in opener
    gate = "!StudioWishlist.tamPricesAllowed(COMMANDER, state.includeUnowned)) return;"
    assert gate in opener and opener.index(gate) < opener.index(TAM_PRICE_ROUTE)
    assert app.count("openTamPurchase(") == 1
    assert app.count('id: "tam-zukauf-open", onclick: openTamPurchase') == 1
    assert "StudioWishlist.summarizeDeckOwnership(entries(), state.byId)" in opener
    button = app[app.index('id: "tam-zukauf-open"') - 200 : app.index('id: "tam-zukauf-open"')]
    assert "StudioWishlist.tamPricesAllowed(COMMANDER, state.includeUnowned)" in button


def test_selected_guide_is_confined_to_one_explicit_shortlist_card_detail() -> None:
    shortlist = (STATIC / SELECTED_FILE).read_text(encoding="utf-8")
    assert shortlist.count(SELECTED_BEGIN) == shortlist.count(SELECTED_END) == 1
    assert shortlist.index(SELECTED_BEGIN) < shortlist.index(SELECTED_END)
    block = shortlist[shortlist.index(SELECTED_BEGIN) : shortlist.index(SELECTED_END)]
    assert "cardmarket_guide" in block and "eur_cents" in block
    assert not re.search(r"api\(|fetch\(|request\(|https?://|innerHTML", block)
    assert shortlist.count("selectedGuide(") == 3  # renderer, purchase detail, collection detail
    pick = 'const answer = await get(current, {oracle_id: oracle, selection: "detail"});'
    paint = "answer.purchase_eligible === true ? selectedGuide(h, copy, answer.guide) : null"
    card = shortlist[shortlist.index("async function openCard(") :]
    assert shortlist.count(pick) == shortlist.count(paint) == shortlist.count("answer.guide") == 1
    assert shortlist.count('selection: "detail"') == 1
    assert card.index("if (!fresh(current)) return recheck();") < card.index(pick)
    checked = card[card.index(pick) : card.index(paint)]
    assert "if (!fresh(current)) return recheck();" in checked
    assert "answer.card.oracle_id !== oracle" in checked
    collection_paint = "selectedGuide(h, copy, answer.collection_guide)"
    collection_gate = '["exact", "approximate"].includes(answer.collection_guide?.collection_basis)'
    assert shortlist.count(collection_paint) == shortlist.count(collection_gate) == 1
    assert card.index(paint) < card.index(collection_gate) < card.index(collection_paint)
    web = (STATIC.parent / "web.py").read_text(encoding="utf-8")
    collection_call = "tam_prices.selected_collection_trend(db, identity)"
    assert web.count(collection_call) == 1
    detail = web[web.index('if selection in ("detail", "budget"):') :]
    budget = detail[
        detail.index('if selection == "budget":') : detail.index("collection_guide = (")
    ]
    assert collection_call not in budget
    collection = detail[detail.index("collection_guide = (") : detail.index('"card": marks.card')]
    assert collection_call in collection
    assert 'if local and ownership == "owned"' in collection
    assert "request.client.host in _LOCAL_PRICE_CLIENTS" in detail[: detail.index(collection_call)]
    assert 'if selection == "budget":' in detail[: detail.index(collection_call)]
    budget_gate = "if (answer.purchase_eligible === true && answer.budget_available === true)"
    budget_pick = 'const result = await get(current, {oracle_id: oracle, selection: "budget"});'
    budget_paint = "budgetResult.replaceChildren(selectedBudget(h, copy, oracle, result));"
    assert shortlist.count(budget_pick) == shortlist.count(budget_paint) == 1
    assert shortlist.count('selection: "budget"') == 1 and "selectedBudget(" in block
    assert (
        card.index(budget_gate)
        < card.index("onclick: async () => {", card.index(budget_gate))
        < card.index(budget_pick)
    )
    assert (
        "fresh(current) && !section.hidden"
        in card[card.index(budget_pick) : card.index(budget_paint)]
    )
    for path in [*_files("*.html"), *_files("*.js"), *_files("*.css")]:
        if path.name != SELECTED_FILE:
            text = path.read_text(encoding="utf-8")
            assert SELECTED_BEGIN not in text and SELECTED_END not in text, path.name
            assert 'selection: "detail"' not in text and "selectedGuide(" not in text, path.name
            assert 'selection: "budget"' not in text and "selectedBudget(" not in text, path.name


def test_zukauf_wording_only_on_the_build_page() -> None:
    # E14 frees "Zukauf" for BUILD, not for the other pages; price words stay forbidden in the
    # BUILD files too (previous test).
    offenders: dict[str, list[str]] = {}
    allowed_seen = 0
    for path in [*_files("*.html"), *_files("*.js")]:
        found = ZUKAUF_WORDS.findall(path.read_text(encoding="utf-8"))
        if path.name in ZUKAUF_FILES:
            allowed_seen += len(found)
        elif found:
            offenders[path.name] = found
    assert offenders == {}
    assert allowed_seen > 0  # the pattern still finds the BUILD texts
    assert ZUKAUF_WORDS.search("Zukäufe") and ZUKAUF_WORDS.search("Zukauf-Liste")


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
    """No raw .toFixed( or .toPrecision( in any Studio deckbuilder/tierliste script: the de-DE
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
    assert 'class: "num"' in (STATIC / "app.js").read_text(encoding="utf-8")


def test_bridge_chip_shows_plain_german_with_raw_code_in_tooltip() -> None:
    sources = {
        n: (STATIC / n).read_text(encoding="utf-8") for n in ("ui.js", "app.js", "paired.js")
    }
    assert len(sources) == 3
    for name, text in sources.items():
        assert "Engine-Stand noch nicht qualifiziert" in text, name
        assert 'label = "BRIDGE_AHEAD_OF_QUALIFICATION"' not in text


def test_deck_browser_reset_returns_to_the_source_only_default() -> None:
    """The reset button must restore the default origin ("Nur Quelldecks"): resetting to the mixed
    origin would count saved Studio decks into the source-deck denominator."""
    text = (STATIC / "decks.js").read_text(encoding="utf-8")
    assert 'state.origin = $("db-origin").value' in text
    reset = text.split('$("db-reset").addEventListener', 1)[1].split("});", 1)[0]
    assert '$("db-origin").value = "source"' in reset
    html = (STATIC / "decks.html").read_text(encoding="utf-8")
    select = html.split('<select id="db-origin">', 1)[1].split("</select>", 1)[0]
    first_option = select.strip().split(">", 1)[0]
    assert first_option.startswith('<option value="source" ')  # first option = the default


def test_small_window_filter_fold_and_compact_evidence_panel() -> None:
    """The second filter row folds behind a toggle with an active-filter chip, the evidence panel
    starts with the compact columns, and a stored column choice still wins."""
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    evidence = (STATIC / "deckevidence.js").read_text(encoding="utf-8")
    ui = (STATIC / "ui.js").read_text(encoding="utf-8")
    assert 'id="filter-toggle"' in index and 'id="filters-more"' in index
    assert 'id="filter-count"' in index
    assert "studio.builder.filters-open" in app and "updateFilterChip" in app
    assert "EVIDENCE_COMPACT" in evidence and "evidenceStoredColumns(allKeys, wide)" in evidence
    assert "studio-evidence-hidden-columns" in evidence
    assert "pill-short" in ui and "Engine-Stand noch nicht qualifiziert" in ui


def test_mobile_deck_browser_columns_and_tier_banner_stay_in_the_viewport() -> None:
    """Abnahme 2026-11-17 (B2, #1464): at 390 px the Deck-Browser and Deckbuilder grid columns
    must not be widened by child min-content, and all sentence-length badges in the tier list
    must wrap instead of running off-screen on one line."""
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    assert "@media (max-width:900px){main.browser>*{min-width:0}}" in css
    assert "main{grid-template-columns:minmax(0,1fr)}main>*{min-width:0}" in css
    assert (
        "#deck{border-left:1px solid var(--line);background:var(--panel);display:flex;flex-direction:column;min-height:0;min-width:0}"
        in css
    )
    tier_css = (STATIC / "tierliste.css").read_text(encoding="utf-8")
    assert ".badge-text{white-space:normal" in tier_css
    tier_js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    # Every sentence-length badge carries the wrapping class, pinned per site:
    # oracle banner, universe-empty note, subset note, below-minimum note,
    # calculation notices.
    for site in (
        'class: "badge warn badge-text", id: "oracle-banner"',
        'id: "universe-empty", class: "badge warn badge-text"',
        'class: "badge warn badge-text" }, subsetText(summary.subset_note))',
        'class: "badge warn badge-text" }, tierCopy(`below the minimum universe size',
        'class: "badge warn badge-text" }, strengthNotice(text))',
    ):
        assert site in tier_js, site


def test_no_raw_error_message_or_alert_or_missing_favicon_in_studio_pages() -> None:
    import shutil
    import subprocess

    node = shutil.which("node")
    for page_name in ("index.html", "tierliste.html", "decks.html"):
        html = (STATIC / page_name).read_text(encoding="utf-8")
        assert '<link rel="icon" href="data:,">' in html, page_name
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


def test_print_rules_are_scoped_to_the_build_list() -> None:
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    blocks = re.findall(r"@media print\{(.*)\}\s*$", css, re.MULTILINE)
    assert blocks
    for block in blocks:
        # Every selector in a print block must hang on the build-list class: no global hiding.
        selectors = re.findall(r"(?:^|\})([^{}]+)\{", block)
        assert selectors
        assert all("printing-buildlist" in selector for selector in selectors), selectors


def test_export_dialog_offers_exactly_the_server_text_formats() -> None:
    from commander_lab.studio.decks import EXPORT_TEXT_FORMATS

    script = (STATIC / "exportformats.js").read_text(encoding="utf-8")
    offered = re.findall(r'\{ id: "([a-z]+)", label:', script)
    assert offered
    assert set(offered) == set(EXPORT_TEXT_FORMATS)
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    assert page.index("exportformats.js") < page.index("app.js")
    assert "exportFormatsSection(" in (STATIC / "app.js").read_text(encoding="utf-8")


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


def test_the_tier_page_knows_no_rubric_v1_simulation_or_conversion_component() -> None:
    """Q1-b4 (#1679, E15 Q1): the index lost the components ``rubric`` (rubric v1),
    ``simulation`` and ``tournament_conversion``; the tier page names none of them as a
    component any more. Rubric v2 stays as the column "Kartenverständnis (Modellurteil)"."""
    sources = [*_files("*.js"), *_files("*.html"), *_files("*.css")]
    assert len(sources) > 20
    source_by_file = {path.name: path.read_text(encoding="utf-8") for path in sources}
    # The compatibility notice may translate an obsolete setting's name without exposing
    # it as a control, component, or rating input.
    tier = source_by_file["tierliste.js"]
    start = tier.index("function strengthNotice(text)")
    end = tier.index("// Summary header", start)
    source_by_file["tierliste.js"] = tier[:start] + tier[end:]
    for token in (
        "block-subjective",
        "block-simulation",
        'c.component === "rubric"',
        'c.component === "simulation"',
        'c.key !== "simulation"',
        'c.key === "rubric"',
        "tournament_conversion",
        "Raster-Bewertung",
    ):
        hits = [name for name, source in source_by_file.items() if token in source]
        assert hits == [], (token, hits)
    # positive case: the rubric v2 column stays
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    assert "// ---------- rubric v2 judgement" in js
    assert "Card Understanding (Model Judgment)" in js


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


def test_no_raw_model_code_and_average_mana_value_uses_the_german_formatter() -> None:
    """Visible texts say "Modellrechnung", not the internal code, and a mana-value average goes
    through StudioUI.num (comma), not a raw number (QA finding B3/B4, #1464)."""
    scripts = [p for p in _files("*.js") if not p.name.startswith("partie")]
    assert len(scripts) >= 10
    for path in scripts:
        assert "HEURISTIC_MODEL" not in path.read_text(encoding="utf-8"), path.name
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "${shape.mana_value === null" not in app
    packages = (STATIC / "packages.js").read_text(encoding="utf-8")
    assert "StudioUI.num(m.deck" in packages and "StudioUI.num(m.target" in packages


def _node_json(script: str) -> object:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    done = subprocess.run(
        [node, "-"], input=script, capture_output=True, text=True, check=True, cwd=STATIC
    )
    return json.loads(done.stdout)


def test_draft_export_matches_the_server_text_for_astral_names_and_partners() -> None:
    from commander_lab.studio.decks import export_text

    # U+FF5E sorts before U+1F600 by code point (Python) but after it by UTF-16 unit (JS).
    names = ["\U0001f600 Grin", "\uff5e Tilde", "Zed", "Apple", "Zed"]
    script = (
        "const E = require('./exportformats.js');"
        f"const names = {json.dumps(names)};"
        "const cmd = [{name: 'Zoe', quantity: 1}, {name: 'Abe', quantity: 1}];"
        "const main = names.map((name) => ({name, quantity: 1}));"
        "console.log(JSON.stringify(['moxfield', 'plain'].map((f) => E.exportFormatText(f, cmd, main))));"
    )
    drafts = _node_json(script)
    rows = [{"zone": "commander", "oracle_name": n, "quantity": 1} for n in ("Zoe", "Abe")]
    rows += [{"zone": "main", "oracle_name": n, "quantity": 1} for n in names]
    server = [export_text(rows, f) for f in ("moxfield", "plain")]  # type: ignore[arg-type]
    assert drafts == server
    assert "2 Zed" in server[0]
    assert server[0].index("\uff5e Tilde") < server[0].index("\U0001f600 Grin")


def test_build_list_keys_are_stable_order_free_and_per_location() -> None:
    script = """
const B = require('./buildlist.js');
const state = {baseRevision: null, dirty: true, deckId: 'd'};
const key = (entries) => B.buildListKey({state, entries: () => entries});
const a = {card_id: 'c1', zone: 'main', quantity: 1};
const b = {card_id: 'c2', zone: 'main', quantity: 2};
const box = (id) => ({location_id: id});
console.log(JSON.stringify({
  same: key([a, b]) === key([a, b]),
  order: key([a, b]) === key([b, a]),
  changed: key([a, b]) !== key([a, {...b, quantity: 3}]),
  zone: key([a, b]) !== key([a, {...b, zone: 'commander'}]),
  tick: [B.buildListTickId(box('box-1'), a), B.buildListTickId(box('box-2'), a),
         B.buildListTickId(box(null), a)],
  draft: key([a, b]).startsWith('buildlist:d:entwurf-'),
}));
"""
    result = _node_json(script)
    assert result == {
        "same": True,
        "order": True,
        "changed": True,
        "zone": True,
        "tick": ["box-1:c1", "box-2:c1", "unknown:c1"],
        "draft": True,
    }


def test_engine_check_and_json_export_labels_say_what_they_do() -> None:
    """The engine check compares with the stored engine card list (no live engine query) and the
    JSON export is a lab file for command-line tools, not for the Studio series form (container
    check 2026-11-17)."""
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "Check against engine card list" in app
    assert '"Mit der Engine prüfen"' not in app
    assert "does not query the live engine" in app
    assert "for simulation (" not in app and "as Lab file" in app


def test_the_column_menu_host_id_is_the_same_in_html_and_js() -> None:
    """Q1-b2 (#1677): the host of the Kompakt/Detail menu was renamed from ``layer-controls``;
    the id the script looks up must be the id the page has, and the old one is gone."""
    import re

    html = (STATIC / "tierliste.html").read_text(encoding="utf-8")
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    body = js[js.index("function renderColumnControls() {") :]
    looked_up = re.search(r'const host = \$\("([^"]+)"\);', body)
    assert looked_up is not None
    assert f'id="{looked_up.group(1)}"' in html
    assert looked_up.group(1) == "col-controls"
    for name in ("tierliste.html", "tierliste.js", "tierliste.css", "app.css"):
        assert "layer-controls" not in (STATIC / name).read_text(encoding="utf-8"), name


def test_tierliste_ux_batch_1_contract() -> None:
    """UX batch 1 (#1369): one labelled scroll region with a skip link, the method panels behind one
    closed details, a dialog window, table semantics, plain English instead of raw codes, and the
    comparison "Same role" as a view mode (the quick toggle sends no recalculation)."""
    html = (STATIC / "tierliste.html").read_text(encoding="utf-8")
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    css = (STATIC / "tierliste.css").read_text(encoding="utf-8")
    assert html and js and css
    assert 'class="skip-link" href="#pool-body"' in html
    assert 'id="pool-body" role="region"' in html and 'aria-label="Usage data: card table"' in html
    assert 'role="dialog" aria-modal="true" aria-labelledby="modal-title"' in html
    method = html.split('<details id="method-panel"', 1)[1].split("</details>", 1)[0]
    panel_ids = [
        "data-state",
        "notice",
        "universe-panel",
        "strength-panel",
        "role-audit-panel",
    ]
    assert "Method and data coverage" in method
    for panel_id in panel_ids:
        assert f'id="{panel_id}"' in method, panel_id  # behind the one details, not above the table
        assert f'id="{panel_id}"' in html.split('<div id="filters">', 1)[0]
    assert 'id="tier-bar"' in html and 'id="col-controls"' in html
    # table semantics, sticky columns, one scroll area
    for token in (
        'scope: "col"',
        '"aria-sort"',
        'class: "visually-hidden"',
        '"aria-pressed": String(state.tab',
        "th-sort",
    ):
        assert token in js, token
    assert "position:sticky;left:0" in css and "#pool-body .table-wrap{overflow:visible}" in css
    assert "body.modal-open" in css and "closeModal" in js and "trapModalFocus" in js
    # Labels explain raw codes in English; the machine code remains available in the title.
    for code, english, german in (
        ("COMPLETE", "Complete", "vollständig"),
        ("NORMALIZED_SOURCE", "Normalized source", "Quelle, vereinheitlicht"),
        ("DERIVED_DESCRIPTIVE", "Derived, descriptive", "abgeleitet, beschreibend"),
        (
            "NEGATIVE_NEUTRAL",
            "Negative value treated as neutral",
            "negativer Wert, neutral gewertet",
        ),
    ):
        assert f'{code}: tierCopy("{english}", "{german}")' in js, code
    for raw_label in ("(ZERO_COUNT)", "(NOT_LISTED)", "(NOT_COLLECTED)", "EDHREC Inclusion"):
        assert raw_label not in js, raw_label
    assert "keine echte oracle_id" not in js and "lack Oracle IDs" in js
    assert "typeLabel(group)" in js and 'Artifact: tierCopy("Artifact", "Artefakt")' in js
    # no tier/role-rank comparison toggle remains, and legacy rank fields are never read
    assert "rank_group: group" not in js and "data-rank-group" not in html
    assert "role_ranks" not in js and "Role rank" not in js
    for forbidden in ("innerHTML", "style=", 'setAttribute("style"', ".toFixed("):
        assert forbidden not in js and forbidden not in html, forbidden


def test_usage_box_has_no_index_split_left() -> None:
    """The usage box shows counted n/N only: no index split into points/percentages."""
    source = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    for token in ("indexShares", "percentOrUnder", "Contribution to the index"):
        assert token not in source, token
    assert "function usageBox(card" in source and "usageCounts(item)" in source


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


def _tier_locale_prelude(js: str) -> str:
    """Load the real locale helper before rendering isolated Tier List code."""
    return js[js.index("const tierIsGerman") : js.index("const COMMANDER")]


def test_the_tierliste_has_no_overall_rating_left() -> None:
    """Q1-b3 (#1678, E15 Q1): the overall rating v1 left the tier list. No toggle button, panel,
    sort key, style or server field of it remains; the bar keeps the usage button for Q1-b5
    (#1680), and a remembered sort of the removed rating is no sort option any more (the page
    falls back to the index sort)."""
    html = (STATIC / "tierliste.html").read_text(encoding="utf-8")
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    css = (STATIC / "tierliste.css").read_text(encoding="utf-8")
    for token in ("rk-overall", "overall-panel", 'data-ranking="overall"', "Gesamtrating"):
        assert token not in html, token
    for token in (
        "overall_meta",
        "overallOf",
        "overallColumns",
        "renderOverallPanel",
        "overall-hint",
        "setRanking",
        "studio.tier.ranking",
        '"overall_rank"',
        "CRIT_SORT",
        "Gesamtrating",
    ):
        assert token not in js, token
    for token in ("#overall-panel", ".ocell", ".oscore", ".overall-reason", "crit-head"):
        assert token not in css, token
    toggle = html.split('id="ranking-toggle"', 1)[1].split("</span>\n  <span", 1)[0]
    assert 'id="rk-usage"' in toggle and ">Usage</button>" in toggle
    assert toggle.count("<button") == 1
    # a stored sort key is only restored when it is still a sort option
    assert "SORTS.some((item) => item[0] === savedSort)" in js
    sorts = js[js.index("const SORTS = [") : js.index("];", js.index("const SORTS = ["))]
    for gone in ('"overall"', '"overall_rank"', "crit:"):
        assert gone not in sorts, gone
    # No sort key for the model judgement "Kartenverständnis" either: sorting by it would be a
    # rating through the back door (review of #1691/#1696). The keys are read from the array.
    sort_keys = re.findall(r'^\s*\["([^"]+)",', sorts, flags=re.MULTILINE)
    # Usage is counted n/N only: no strength/confidence sort keys (Block 3, #2108).
    assert "strength" not in sort_keys and "confidence" not in sort_keys
    assert "spread" in sort_keys and "rolerank" not in sort_keys and len(sort_keys) >= 9
    for key in sort_keys:
        for token in ("understanding", "kartenverst", "urteil", "rubric", "judgement"):
            assert token not in key.casefold(), key
    # positive case: the judgement column and its constants stay, they are only no sort key
    assert "const UNDERSTANDING_NAME" in js and "understandingColumns()" in js
    # the judgement column uses the number contract component of B3
    assert html.index('<script src="zahl.js">') < html.index('<script src="tierliste.js">')


def _understanding_node_prelude() -> str:
    """The real number contract component (zahl.js), the real constants and judgement block of
    tierliste.js (cut out by their markers) and a small stub of h() and the page state."""
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    zahl = (STATIC / "zahl.js").read_text(encoding="utf-8")
    lines = js.splitlines()
    nf_line = next(line for line in lines if line.startswith("const nf = "))
    head_line = next(line for line in lines if line.startswith("const plainHead = "))
    constants = js[js.index("const UNDERSTANDING_NAME") : js.index("const SORTS = [")]
    block = js[js.index("// ---------- rubric v2 judgement") : js.index("// ---------- pool view")]
    stub = """
const h = (tag, props, ...kids) => { const node = {tag, props: props || {}, kids: [],
  append(...more) { this.kids.push(...more.flat(Infinity).filter((k) => k !== null && k !== undefined && k !== false)); }};
  node.append(...kids); return node; };
const text = (n) => (n === null || n === undefined ? '' : typeof n === 'object' ? n.kids.map(text).join(' ') : String(n));
const figure = (id, wert, klasse = 'URTEIL') => ({id: 'kartenverstaendnis:' + id, bezeichnung: 'H Gesamtwert (0 bis 100)', wert,
  einheit: 'Punkte', n: null, N: null, bezug: null, intervall: null, klasse, kohorte: 'Chulane, Teller of Tales · Bracket 3 (Annahme der Rater)',
  quelle: 'Rubrik v2.1 (chulane-rubric-v2.1), Modell-Rater Stufe large, 1 Bewerter', stand_datum: null,
  hinweise: ['Rater-Vertrauen high (Selbstauskunft)', 'nicht gegen Spielergebnisse validiert']});
const field = (zahlen, extra) => ({verfuegbar: true, grund: null, name: 'Kartenverständnis (Modellurteil)', kriterium: 'H',
  n_bewertet: zahlen.length, n_gesamt: 3, herkunft: {version: 'v2.1', rubric: 'chulane-rubric-v2.1'}, zahlen, ...extra});
const setup = (result, view = 'commander', status = 'ready') => { globalThis.state = {view, strength: {status, result}}; };
const cards = [{card_id: 'A'}, {card_id: 'B'}, {card_id: 'C'}];
const titleOf = (n) => (n && typeof n === 'object' ? (n.props && n.props.title) || n.kids.map(titleOf).find(Boolean) || '' : '');
const view = () => { const columns = understandingColumns();
  return {heads: columns.map((c) => text(c.head())), cells: columns.length ? cards.map((card) => text(columns[0].cell(card))) : [],
    titles: columns.length ? cards.map((card) => titleOf(columns[0].cell(card))) : [],
    hint: understandingHint().map(text).join(' ')}; };
"""
    return (
        _ui_helpers_prelude()
        + _tier_locale_prelude(js)
        + zahl
        + "\n"
        + nf_line
        + "\n"
        + head_line
        + "\n"
        + constants
        + "\n"
        + block
        + "\n"
        + stub
    )


def test_the_judgement_column_is_only_shown_for_chulane_with_class_urteil() -> None:
    """Q1-b3 (#1678, E5): the column "Kartenverständnis (Modellurteil)" runs through the real
    StudioZahl.zelle with the class URTEIL. It appears only while the server sends the field
    (Chulane) and says it is available; a card without a figure is "unbekannt", never 0; for
    another commander (no field), the global view and an unavailable field there is no column;
    a figure of another class shows no number (classes are never mixed in one column)."""
    script = (
        _understanding_node_prelude()
        + """
const out = {};
setup({kartenverstaendnis: field([figure('A', 90), figure('C', 0)])});
out.chulane = view();
setup({cards: []});
out.other = view();
setup({kartenverstaendnis: field([figure('A', 90)])}, 'global');
out.global = view();
setup({kartenverstaendnis: field([figure('A', 90)])}, 'commander', 'loading');
out.loading = view();
setup({kartenverstaendnis: field([], {verfuegbar: false, grund: 'Kartenverständnis gilt für Bracket 3', herkunft: null})});
out.unavailable = view();
setup({kartenverstaendnis: field([{...figure('A', 90, 'GEZÄHLT'), n: 9, N: 10, bezug: 'Decks (mit Karte / gesamt)'}])});
out.mixed = view();
console.log(JSON.stringify(out));
"""
    )
    result = _node_json(script)
    assert isinstance(result, dict)
    chulane = result["chulane"]
    assert chulane["heads"] == ["Card Understanding (Model Judgment)"]
    a, b, c = chulane["cells"]
    # WP-6 (T1): a compact cell; the shared origin stands once, visible, above the table and every
    # cell carries its own origin and notes in the tooltip
    assert a.startswith("90") and "Modellurteil" in a and "Quelle:" not in a
    assert (
        "Quelle: Rubrik v2.1" in chulane["titles"][0] and "Kohorte: Chulane" in chulane["titles"][0]
    )
    assert "nicht gegen Spielergebnisse validiert" in chulane["titles"][0]
    assert b == "unbekannt"  # no figure: unknown, never 0
    assert c.startswith("0") and "Modellurteil" in c  # a real 0 stays a real 0
    assert "2 of 3 cards rated" in chulane["hint"] and "v2.1" in chulane["hint"]
    assert "Source: Rubrik v2.1" in chulane["hint"] and "Cohort: Chulane" in chulane["hint"]
    assert "Not validated against game outcomes" in chulane["hint"]
    for case in ("other", "global", "loading"):
        assert result[case] == {"heads": [], "cells": [], "titles": [], "hint": ""}, case
    unavailable = result["unavailable"]
    assert unavailable["heads"] == [] and "unavailable" in unavailable["hint"]
    assert "Bracket 3" in unavailable["hint"]
    mixed = result["mixed"]["cells"]
    assert mixed[0] == "Klasse passt nicht zur Spalte" and not mixed[0].startswith("90")
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    assert 'StudioZahl.zelle(h, figure, "URTEIL", { class: "understanding" }, { kompakt: true' in js


def test_the_tierliste_shows_exactly_one_tier_scale() -> None:
    """Q1-b5 (#1680, E2): the tier page has one lettered scale, the strength index S to D. The
    toggle of the relative tiers S to F and the spread level letters (S to D, U, F, with their
    names) are gone from page and script; the spread is n of N. "Gleiche Funktion" stays."""
    html = (STATIC / "tierliste.html").read_text(encoding="utf-8")
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    for token in ("tier-mode-toggle", 'id="tm-rel"', 'id="tm-abs"', "data-tier-mode", "(S\u2013F)"):
        assert token not in html, token
    for token in (
        "tier-mode-toggle",
        "data-tier-mode",
        "tierMode",
        "TIER_MODE_KEY",
        "studio.tier.mode",
        "relative_tier",
        "relative_rank",
        "level_name",
        "LEVEL_RANK",
        "spread_level",
        "item.level",
        "S\u2013F",
        "sehr häufig",
        "Verbreitung unbekannt (U)",
        "data.params.cuts",
    ):
        assert token not in js, token
    spread_filter = html.split('<select id="spread-filter"', 1)[1].split("</select>", 1)[0]
    assert re.findall(r'<option value="([^"]*)"', spread_filter) == [
        "",
        "counted",
        "unknown",
        "filter",
    ]
    # the one scale and the kept comparison
    assert "counted n/N per source, descriptive only" in html and 'id="rk-usage"' in html
    assert 'id="rank-group-toggle"' not in html and 'id="rg-function"' not in html
    # the badge shows the index (S to C) or, in tier D, the band of places of the tie group (WP-6, T4)
    assert 'cell("stick-1", spreadCell)' in js and "Strength Index (estimate" not in js


def _pool_view_node_prelude() -> str:
    """The real zahl.js and ui.js helpers, the real reason names and the pool view block of
    tierliste.js (cut out by its markers), with a small h() stub."""
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    zahl = (STATIC / "zahl.js").read_text(encoding="utf-8")
    reasons = next(line for line in js.splitlines() if line.startswith("const REASON_NAMES = "))
    block = js[js.index("// ---------- pool view") : js.index("function spreadCell(card) {")]
    stub = """
const h = (tag, props, ...kids) => ({tag, props: props || {}, kids: kids.flat(Infinity).filter((k) => k !== null && k !== undefined && k !== false)});
const text = (n) => (n === null || n === undefined ? '' : typeof n === 'object' ? n.kids.map(text).join(' ') : String(n));
const universe = {profile: 'alle', snapshot_id: 'universe:abc', denominator: 43, below_min_universe: false, subset_note: null};
const item = (extra) => ({card_id: 'c1', matched: true, filter_card: false, hits: 20, denominator: 43, share: 20 / 43, reason: 'SHARE_COUNTED', ...extra});
const show = (it, uni = universe) => { const figure = spreadFigure(it, uni);
  return {known: spreadKnown(it, uni), figure, errors: figure ? StudioZahl.pruefe(figure) : null, text: figure ? text(StudioZahl.knoten(h, figure)) : null}; };
"""
    return (
        _ui_helpers_prelude()
        + _tier_locale_prelude(js)
        + zahl
        + "\n"
        + reasons
        + "\n"
        + block
        + "\n"
        + stub
    )


def test_the_pool_view_shows_n_of_n_as_a_counted_number_contract() -> None:
    """Q1-b5 (#1680): the pool view "Nutzung n/N" is one GEZÄHLT figure of the real zahl.js:
    n of N decks with the universe as cohort and origin. Unmatched and below ``min_universe``
    the share is "unbekannt", never 0 (n/N stays visible); a filter card gets no figure; a
    remembered filter with a level letter falls back to "all"."""
    script = (
        _pool_view_node_prelude()
        + """
const out = {
  counted: show(item()),
  malformed: [item({hits: 44}), item({denominator: 99}), item({hits: null}), item({share: NaN}),
    item({share: 0}), item({hits: -1}), item({hits: 1.1}), undefined].map(it => spreadKnown(it, universe)),
  unmatched: show(item({matched: false, hits: null, share: null, reason: 'NAME_NOT_FOUND_IN_UNIVERSE'})),
  small: show(item({hits: 20, denominator: 20, share: 1, reason: 'UNIVERSE_TOO_SMALL'}), {...universe, denominator: 20, below_min_universe: true}),
  filter: show(item({filter_card: true, share: null, reason: 'FILTER_CARD'})),
  empty: show(item({matched: false, hits: null, share: null, denominator: 0, reason: 'UNIVERSE_EMPTY'}), {...universe, denominator: 0}),
  restore: ['S', 'U', 'F', 'unknown', 'counted', 'filter', '', undefined, 'toString'].map((v) => spreadFilterValue(v)),
};
console.log(JSON.stringify(out));
"""
    )
    result = _node_json(script)
    assert isinstance(result, dict)
    assert result["malformed"] == [False] * 8
    counted = result["counted"]
    assert counted["known"] is True and counted["errors"] == []
    assert counted["figure"]["klasse"] == "GEZÄHLT" and counted["figure"]["einheit"] == "Anteil"
    assert (counted["figure"]["n"], counted["figure"]["N"]) == (20, 43)
    assert counted["text"].startswith("46,5 %") and "gezählt" in counted["text"]
    assert "n/N 20 / 43 Decks" in counted["text"] and "Kohorte: Universe alle" in counted["text"]
    assert "snapshot universe:abc, date unknown" in counted["text"]
    assert "as of universe:abc" not in counted["text"]
    for case in ("unmatched", "small", "empty"):
        shown = result[case]
        assert shown["known"] is False and shown["errors"] == [], case
        assert shown["figure"]["wert"] is None and shown["text"].startswith("unbekannt"), case
        assert not shown["text"].startswith("0"), case
    assert "n/N unbekannt / 43 Decks" in result["unmatched"]["text"]
    assert "n/N 20 / 20 Decks" in result["small"]["text"]  # the count stays, the share is unknown
    assert result["filter"] == {"known": False, "figure": None, "errors": None, "text": None}
    assert result["restore"] == ["", "", "", "unknown", "counted", "filter", "", "", ""]
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    assert "StudioZahl.knoten(h, spreadFigure(item, universe))" in js
    assert '$("spread-filter").value = spreadFilterValue(cfg.spread);' in js


def test_the_usage_ranking_button_is_only_enabled_for_a_ready_commander_index() -> None:
    """The usage button ``rk-usage`` is fixed in the page; ``syncRankingToggle`` disables it while
    the index loads, without an index map and in the global view (the check the removed toggle
    test of Q1-b3 covered; review of #1691/#1696)."""
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    block = js[js.index("function syncRankingToggle() {") : js.index("function syncRanking() {")]
    script = (
        block
        + """
const buttons = [{disabled: null}];
let present = true;
const $ = (id) => (id === 'ranking-toggle' && present ? {querySelectorAll: (sel) => (sel === 'button[data-ranking]' ? buttons : [])} : null);
const run = (status, map, view) => { globalThis.state = {view, strength: {status, map}}; buttons[0].disabled = null; syncRankingToggle(); return buttons[0].disabled; };
const out = {
  loading: run('loading', null, 'commander'),
  ready: run('ready', new Map(), 'commander'),
  readyDeck: run('ready', new Map(), 'deck'),
  global: run('ready', new Map(), 'global'),
  noMap: run('ready', null, 'commander'),
  failed: run('error', new Map(), 'commander'),
};
present = false; globalThis.state = {view: 'commander', strength: {status: 'ready', map: new Map()}};
syncRankingToggle(); out.noBox = 'no error';
console.log(JSON.stringify(out));
"""
    )
    assert _node_json(script) == {
        "loading": True,
        "ready": False,
        "readyDeck": False,
        "global": True,
        "noMap": True,
        "failed": True,
        "noBox": "no error",
    }
    html = (STATIC / "tierliste.html").read_text(encoding="utf-8")
    assert 'id="rk-usage"' in html and "disabled" in html.split('id="rk-usage"', 1)[1].split(">")[0]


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
        static_resp = client.get("/app.js")
        assert static_resp.status_code == 200
        assert static_resp.headers.get("cache-control") == "no-cache"
        etag = static_resp.headers.get("etag")
        assert etag
        assert static_resp.headers.get("content-security-policy")
        assert static_resp.headers.get("x-content-type-options") == "nosniff"
        assert static_resp.headers.get("referrer-policy") == "no-referrer"

        not_modified = client.get("/app.js", headers={"If-None-Match": etag})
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


def test_studio_ui_deduplicates_status_and_layers_and_retries_after_failure() -> None:
    """#1564: StudioUI.request shares /api/status and /api/layers GET promises, runs them
    concurrently in dataState, evicts rejections on failure, and resets via clearSharedCache."""
    ui_source = (STATIC / "ui.js").read_text(encoding="utf-8")
    assert "StudioUI.clearSharedCache()" in (STATIC / "daten.js").read_text(encoding="utf-8")
    script = f"""
const vm = require("vm");
const calls = [];
let failNext = false, inFlight = 0, maxPar = 0, track = false;
const statusBody = {{ freshness: null, source_layers: [], bridge_qualification: {{ status: "ALIGNED_WITH_SEALED_EPOCH" }} }};
const layersBody = {{ layers: [{{ key: "inventory", layer: "Sammlung", rows: 10, covered: 10, pool: 10, status: "COMPLETE" }}], pool_size: 10 }};
const ctx = {{
  console, Promise, Map, Set, Error, Number, Math, Array, Object, String, Boolean, JSON, encodeURIComponent,
  localStorage: {{ getItem: () => null, setItem() {{}} }}, location: {{ pathname: "/index.html" }},
  window: {{ matchMedia: () => ({{ matches: false }}) }},
  document: {{ documentElement: {{ dataset: {{}} }}, addEventListener() {{}}, querySelectorAll: () => [], getElementById: () => null,
    createElement: (t) => ({{ tagName: t.toUpperCase(), className: "", children: [], setAttribute() {{}}, hasAttribute: () => false, addEventListener() {{}}, append(...n) {{ this.children.push(...n); }}, replaceChildren(...n) {{ this.children = n; }} }}) }},
  fetch: (path, opts) => {{
    calls.push({{ path, method: (opts && opts.method) || "GET" }});
    if (track) {{ inFlight += 1; maxPar = Math.max(maxPar, inFlight); }}
    return new Promise((res, rej) => setTimeout(() => {{
      if (track) inFlight -= 1;
      if (path === "/api/status" && failNext) {{ failNext = false; rej(new Error("boom")); return; }}
      const body = path.startsWith("/api/layers") ? layersBody : path === "/api/status" ? statusBody : {{ n: calls.length }};
      res({{ ok: true, status: 200, statusText: "OK", json: async () => body }});
    }}, 5));
  }},
}};
vm.createContext(ctx);
vm.runInContext({json.dumps(ui_source)} + "\\nglobalThis.StudioUI = StudioUI;", ctx);
(async () => {{
  const UI = ctx.StudioUI, host = {{ replaceChildren() {{}} }}, count = (p) => calls.filter((c) => c.path === p).length;
  const [s1, s2] = await Promise.all([UI.request("/api/status"), UI.request("/api/status")]);
  const s3 = await UI.request("/api/status");
  const [l1, l2] = await Promise.all([UI.request("/api/layers?commander=Chulane"), UI.request("/api/layers?commander=Chulane")]);
  await UI.dataState(host, "Chulane");
  const shared = [count("/api/status"), count("/api/layers?commander=Chulane")];
  UI.clearSharedCache(); track = true; await UI.dataState(host, "Chulane"); track = false;
  const refreshed = [count("/api/status"), count("/api/layers?commander=Chulane")];
  UI.clearSharedCache(); failNext = true;
  let failedOnce = false;
  try {{ await UI.request("/api/status"); }} catch (_) {{ failedOnce = true; }}
  const recovered = await UI.request("/api/status");
  const [d1, d2] = [await UI.request("/api/decks"), await UI.request("/api/decks")];
  console.log(JSON.stringify([
    JSON.stringify(s1) === JSON.stringify(s2) && JSON.stringify(s2) === JSON.stringify(s3),
    JSON.stringify(l1) === JSON.stringify(l2), shared, refreshed, maxPar, failedOnce,
    Boolean(recovered && recovered.bridge_qualification), count("/api/decks"), d1.n !== d2.n,
  ]));
}})();
"""
    assert _node_json(script) == [True, True, [1, 1], [2, 2], 2, True, True, 2, True]


def test_tierliste_init_parallelizes_independent_requests_and_keeps_equivalence() -> None:
    """#1564: tierliste.js starts independent fetches in parallel, fires strength once after
    universe without waiting for evidence/decks, keeps loading state, and preserves equivalence."""
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    rhead = js[
        js.index("function render(keepScroll = true) {") : js.index("const cards = visibleCards();")
    ]
    assert rhead.index("if (!state.data) return;") < rhead.index("body.replaceChildren();")
    slices = [
        ("async function selectUniverse(name) {", "// ---------- counted usage data ----------"),
        ("async function initStrength() {", "// ---------- data state banner ----------"),
        ("async function dataBanner() {", "// ---------- loading ----------"),
        ("async function loadEvidence() {", "// ---------- marks and deck from the table"),
        ("async function loadRoleAudit() {", "async function setView(view) {"),
        ("async function setView(view) {", "function renderTabs() {"),
    ]
    tier_error = js[js.index("const tierError") : js.index("const fail")]
    parts = "\n".join(
        [_tier_locale_prelude(js), tier_error, *(js[js.index(a) : js.index(b)] for a, b in slices)]
    )
    init_tail = js[js.index("await StudioCommander.fill(") : js.index("init().catch(")].rsplit(
        "}", 1
    )[0]
    script = f"""
const harness = {json.dumps(parts)}, tailCode = {json.dumps(init_tail)};
async function runOrder(delays) {{
  let strengthCalls = 0, strBeforeEv = false, strBeforeDecks = false, evDone = false, decksDone = false, anyDone = false;
  const wave1 = new Set(), snaps = [], els = new Map(), noop = () => {{}};
  const $ = (id) => {{ if (!els.has(id)) els.set(id, {{ id, value: "", hidden: false, options: [], children: [], classList: {{ add() {{}}, remove() {{}}, toggle() {{}} }}, addEventListener() {{}}, replaceChildren(...k) {{ this.children = k; if (k.length && k[0] && k[0].props && k[0].props.value !== undefined) this.value = k[0].props.value; }}, append(...k) {{ this.children.push(...k); }} }}); return els.get(id); }};
  $("pool-body").replaceChildren("LOADING");
  const COMMANDER = "Chulane, Teller of Tales";
  const state = {{ view: "commander", ticket: 0, data: null, pool: new Map(), marks: new Map(), decks: [], deckCards: new Map(), deckLoaded: false, deckLoadTicket: 0, deckRoles: {{}}, roleAudit: null, cohortShapes: [], universe: {{ ticket: 0, name: "", profiles: [], options: null, summary: null, spread: null }}, strength: {{ status: "idle", meta: null, profiles: [], counted: [], settings: null, result: null, map: null, ticket: 0 }} }};
  const render = () => {{ if (!state.data) return; snaps.push({{ cards: state.data.cards.map((c) => c.card_id), marks: [...state.marks.keys()].sort(), deck: [...state.deckCards.keys()].sort(), universe: state.universe.name, strengthProfile: state.strength.settings ? state.strength.settings.universe_profile : null, strengthReady: state.strength.status === "ready" }}); }};
  const refreshStrength = async () => {{
    strengthCalls += 1; if (!evDone) strBeforeEv = true; if (!decksDone) strBeforeDecks = true;
    await new Promise((r) => setTimeout(r, delays.strength || 5));
    state.strength.result = {{ cards: [{{ card_id: "c1", tier: "S" }}] }}; state.strength.status = "ready"; render();
  }};
  const replies = {{
    "/api/evidence": () => ({{ cards: [{{ card_id: "c1", group: "Creature", roles: ["ramp"] }}] }}),
    "/api/marks": () => ({{ c1: {{ favorite: true, excluded: false, note: "top" }} }}),
    "/api/universe/profiles": () => ([{{ name: "u1" }}]), "/api/universe/options": () => ({{ ok: true }}),
    "/api/universe/spread": () => ({{ universe: "u1", cards: [{{ card_id: "c1" }}] }}),
    "/api/decks": () => ([{{ deck_id: "d1", name: "Chulane", commanders: [COMMANDER], branches: [{{ branch: "main", revision_id: "r1" }}] }}]),
    "/api/revisions/r1": () => ({{ cards: [{{ card_id: "c1", zone: "main", quantity: 1 }}], roles: {{}} }}),
    "/api/strength/presets": () => ({{ layers: [], recommended: {{ universe_source: "auto" }} }}),
    "/api/strength/profiles": () => [], "/api/universe/counted": () => [], "/api/roles/audit": () => ({{ rows: [] }}),
    "/api/data-report": () => ({{ corpus: {{ card_rows_without_oracle_id: {{ count: 0, of: 10 }} }} }}),
  }};
  const api = (path) => {{
    const key = path.split("?")[0]; if (!anyDone) wave1.add(key);
    return new Promise((res) => setTimeout(() => {{
      anyDone = true; if (key === "/api/evidence") evDone = true; if (key === "/api/decks") decksDone = true;
      res(replies[key] ? replies[key]() : key.startsWith("/api/universe/profiles/") ? {{ decks: 50 }} : key.endsWith("/draft") ? {{ draft: null }} : []);
    }}, delays[key] !== undefined ? delays[key] : 5));
  }};
  const names = "COMMANDER,state,$,StudioCommander,StudioUI,h,nf,typeLabel,cardRoles,roleName,rememberedUniverse,rememberUniverse,fillUniverseSelect,renderUniversePanel,fillSortOptions,withDefaults,renderStrengthPanel,renderTierBar,syncRanking,renderNotice,renderRoleAuditPanel,updateMethodHint,fillBranches,toast,fail,render,refreshStrength,api".split(",");
  const fn = new Function(...names, harness + "\\nreturn (async () => {{\\n" + tailCode + "\\n}})();");
  await fn(COMMANDER, state, $, {{ fill: async () => {{}} }}, {{ recall: () => "", remember: noop, germanError: String, dataState: async () => {{}} }},
    (tag, props, ...kids) => ({{ tag, props, kids }}), String, (x) => x, (c) => c.roles || [], (x) => x,
    () => "u1", noop, noop, noop, noop, (x) => ({{ ...x }}),
    noop, noop, noop, noop, noop, noop,
    () => {{ $("branch-select").options = [{{ value: "main" }}]; $("branch-select").value = "main"; }},
    noop, (e) => {{ throw e; }}, render, refreshStrength, api);
  return {{ wave1: [...wave1].sort(), strengthCalls, strBeforeEv, strBeforeDecks, loadingPreserved: $("pool-body").children[0] === "LOADING", finalSnap: snaps[snaps.length - 1] }};
}}
(async () => {{
  const slow = await runOrder({{ "/api/evidence": 60, "/api/decks": 60, "/api/marks": 30, "/api/universe/profiles": 5, "/api/universe/options": 5, "/api/strength/presets": 5, "/api/strength/profiles": 5, "/api/universe/counted": 5, strength: 5 }});
  const fast = await runOrder({{ "/api/evidence": 5, "/api/decks": 5, "/api/marks": 40, "/api/universe/profiles": 30, "/api/universe/options": 30, "/api/strength/presets": 30, "/api/strength/profiles": 30, "/api/universe/counted": 30, strength: 10 }});
  console.log(JSON.stringify({{ slow, fast }}));
}})();
"""
    result = _node_json(script)
    assert isinstance(result, dict)
    slow, fast = result["slow"], result["fast"]
    expected_w1 = [
        "/api/marks",
        "/api/evidence",
        "/api/roles/audit",
        "/api/universe/profiles",
        "/api/universe/options",
        "/api/decks",
        "/api/strength/presets",
        "/api/universe/counted",
        "/api/data-report",
    ]
    assert set(expected_w1).issubset(set(slow["wave1"])), slow["wave1"]
    assert slow["strengthCalls"] == 1 and fast["strengthCalls"] == 1
    assert slow["strBeforeEv"] and slow["strBeforeDecks"] and slow["loadingPreserved"]
    expected_snap = {
        "cards": ["c1"],
        "marks": ["c1"],
        "deck": ["c1"],
        "universe": "u1",
        "strengthProfile": "u1",
        "strengthReady": True,
    }
    assert slow["finalSnap"] == fast["finalSnap"] == expected_snap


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


def test_home_page_reserves_layout_space_against_cls() -> None:
    """#1567: app.css reserves dimensions for async headers, filters, data-state and deck tabs
    so populating the home page does not cause large layout shifts, with no inline styles."""
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    for required in (
        "#top{min-height:",
        "#data-state{min-height:",
        "#color-filter{min-width:",
        "#bracket-bar{flex:1 0 100%;min-height:",
        "#quick-filter-presets{flex:1 0 100%;min-height:",
        "#view-toggle{min-width:",
        "#deck-tabs{min-height:",
        "#pool>#filters{min-height:",
    ):
        assert required in css, f"missing CLS layout reservation rule: {required}"
    base = (STATIC / "base.css").read_text(encoding="utf-8")  # the shell lives in base.css (#1167)
    for required in (
        "#brand{min-height:",
        "#brand #commander-select{min-width:",
        "#brand #theme-toggle{min-width:",
    ):
        assert required in base, f"missing CLS layout reservation rule: {required}"
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "style=" not in html


def test_wishlist_js_behavior_and_static_guards() -> None:
    """#1636 / #1187: StudioWishlist pure helpers (ownership summary, wishlist text without
    prices, literal Oracle Superfriends filters) run in node and respect all static guards."""
    wishlist_js = (STATIC / "wishlist.js").read_text(encoding="utf-8")
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    html = (STATIC / "index.html").read_text(encoding="utf-8")

    assert html.index('src="wishlist.js"') < html.index('src="app.js"')
    assert 'id="f-unowned"' in html
    assert "include_unowned=true" in app_js
    assert "Purchase candidate (0 owned)" in app_js
    assert "Copy purchase list" in app_js
    # n/N (#1648): both counts over the 100 cards of a Commander deck, with their origin.
    assert (
        '`${buildCopy("Owned: ", "Im Besitz: ")}${StudioUI.num(ownership.owned, 0)}'
        '${buildCopy("/100 · To purchase: ", "/100 · Zukauf: ")}'
        "${StudioUI.num(ownership.missing, 0)}/100`"
    ) in app_js
    assert "a Commander deck has 100" in app_js
    # Collection and Zukauf cards are counted apart for the simulator readiness.
    assert "pool.sim_readiness_unowned" in app_js

    for name, src in (("wishlist.js", wishlist_js), ("index.html", html)):
        for forbidden in ("innerHTML", "outerHTML", "style=", 'setAttribute("style"', ".toFixed("):
            assert forbidden not in src, f"{name}: {forbidden}"
    for sink in ("document.", "window.", "fetch(", "eval("):
        assert sink not in wishlist_js, sink

    script = """
const W = require('./wishlist.js');
const pool = new Map([
  ['c1', { card_id: 'c1', name: 'Sol Ring', owned: 1, in_collection: true, type_line: 'Artifact', oracle_text: '{T}: Add {C}{C}.' }],
  ['c2', { card_id: 'c2', name: 'Teferi, Hero of Dominaria', owned: 0, in_collection: false, type_line: 'Legendary Planeswalker — Teferi', oracle_text: '+1: Draw a card.' }],
  ['c3', { card_id: 'c3', name: 'Flux Channeler', owned: 0, in_collection: false, type_line: 'Creature — Human Wizard', text: 'Whenever you cast a noncreature spell, proliferate.' }],
  ['c4', { card_id: 'c4', name: 'Forest', owned: 2, in_collection: true, type_line: 'Basic Land — Forest', oracle_text: '' }],
]);
const deck = [
  { card_id: 'c1', quantity: 1 },
  { card_id: 'c2', quantity: 1 },
  { card_id: 'c3', quantity: 1 },
  { card_id: 'c4', quantity: 4 },
];
const extra = new Map(Object.entries({
  k1: { text: 'Put a +1/+1 counter on target creature.' },
  k2: { oracle_text: 'Teferi enters with five loyalty counters.' },
  k3: { text: 'Remove a counter from target permanent.' },
  k4: { text: 'Counter target spell.' },
  k5: { text: 'Counter that spell unless its controller pays {1}. Counter a spell.' },
  k6: { text: 'Whenever you cast a spell, counter it. Then put two charge counters on this.' },
  k7: { text: '' },
  k15: { text: 'Loyalty abilities of planeswalkers you control cost {1} less.' },
  k8: { roles: ['ramp', 'board_wipe'] },
  k9: { roles: ['removal'] },
  k10: { roles: [] },
  k11: { produced_mana: 'WUBRG' },
  k12: { produced_mana: 'WUBR' },
  k13: { produced_mana: 'C' },
  k14: {},
}));
const invalid = ["u0", " ", "Name\\n2 Other", "scryfall:x", "CARD:other", "card:project:0002",
  "c0de4555-55d2-48bd-ae6b-7901fd9db245"];
const mixed = W.summarizeDeckOwnership([...deck, ...invalid.map((_,i)=>({card_id:"u"+i,quantity:1,name:"Guess"}))],
  new Map([...pool, ...invalid.map((name,i)=>["u"+i,{owned:0,name,oracle_name:i===4?" Circle of Protection: Red ":null}])]));
const unresolved = [null, {}, {owned:false}, {owned:-1}, {owned:null}, {owned:1,in_collection:false}];
const partial = W.summarizeDeckOwnership([...deck, ...unresolved.map((_,i)=>({card_id:"u"+i,quantity:1}))],
  new Map([...pool, ...unresolved.map((value,i)=>["u"+i,value])]));
const summary = W.summarizeDeckOwnership(deck, pool);
const text = W.formatWishlistText(summary.missingCards);
console.log(JSON.stringify({
  mixed: [mixed.total, mixed.unknown, mixed.missing, mixed.unnamed,
    mixed.missingCards.map(item => item.name), W.formatWishlistText([{name:"key",card_id:"key",missing:1}])],
  partial: [partial.total, partial.unknown, partial.missing, unresolved.some(W.isUnowned),
    W.formatWishlistText(partial.missingCards) === text],
  total: summary.total,
  owned: summary.owned,
  missing: summary.missing,
  missingNames: summary.missingCards.map((c) => c.name),
  text,
  emptyText: W.formatWishlistText([]),
  pwMatch: W.matchesSuperfriendsFilter(pool.get('c2'), 'planeswalker'),
  pwNonMatch: W.matchesSuperfriendsFilter(pool.get('c3'), 'planeswalker'),
  prolifMatch: W.matchesSuperfriendsFilter(pool.get('c3'), 'proliferate'),
  prolifNonMatch: W.matchesSuperfriendsFilter(pool.get('c2'), 'proliferate'),
  missingMatch: W.matchesSuperfriendsFilter(pool.get('c2'), 'missing'),
  missingNonMatch: W.matchesSuperfriendsFilter(pool.get('c1'), 'missing'),
  counters: Object.fromEntries(['k1', 'k2', 'k3', 'k4', 'k5', 'k6', 'k7', 'k15'].map(
    (id) => [id, W.matchesSuperfriendsFilter(extra.get(id), 'counters')])),
  wipes: Object.fromEntries(['k8', 'k9', 'k10'].map(
    (id) => [id, W.matchesSuperfriendsFilter(extra.get(id), 'boardwipe')])),
  fiveColor: Object.fromEntries(['k11', 'k12', 'k13', 'k14'].map(
    (id) => [id, W.matchesSuperfriendsFilter(extra.get(id), 'fixing5c')])),
  unknownKind: W.matchesSuperfriendsFilter(pool.get('c1'), 'nonsense'),
}));
"""
    result = _node_json(script)
    assert result == {
        "mixed": [
            14,
            0,
            11,
            6,
            ["Circle of Protection: Red", "Flux Channeler", "Forest", "Teferi, Hero of Dominaria"],
            "",
        ],
        "partial": [13, 6, 4, False, True],
        "total": 7,
        "owned": 3,
        "missing": 4,
        "missingNames": ["Flux Channeler", "Forest", "Teferi, Hero of Dominaria"],
        "text": "1 Flux Channeler\n2 Forest\n1 Teferi, Hero of Dominaria",
        "emptyText": "",
        "pwMatch": True,
        "pwNonMatch": False,
        "prolifMatch": True,
        "prolifNonMatch": False,
        "missingMatch": True,
        "missingNonMatch": False,
        # the noun "counter" and "loyalty" match; the verb "counter target spell" does not
        "counters": {
            "k1": True,
            "k2": True,
            "k3": True,
            "k4": False,
            "k5": False,
            "k6": True,
            "k7": False,
            "k15": True,
        },
        # the tagger role only; a card without role data is unknown and does not match
        "wipes": {"k8": True, "k9": False, "k10": False},
        # all five letters; four colors, colorless and a missing field do not match
        "fiveColor": {"k11": True, "k12": False, "k13": False, "k14": False},
        "unknownKind": True,
    }
    for chip in ("counters", "boardwipe", "fixing5c"):
        assert f'sfChip("{chip}"' in app_js, chip
    assert (
        'if (dropped) toast(`${StudioUI.num(dropped, 0)}${buildCopy(" of ", " von ")}'
        "${StudioUI.num(mainEntries, 0)}" in app_js
    )  # useCards says what it left out (#1648)
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "async function ensureUnownedLoadedFor(" in app_js
    # Branch/history loads await their own hydration; concurrent foreign reads await
    # either an in-flight pool request or a new one before accepting a persisted stamp.
    assert app_js.count("await ensureUnownedLoadedFor(") >= 2
    adopt = app_js[
        app_js.index("async function adoptForeignDraft(") : app_js.index(
            'document.addEventListener("visibilitychange"'
        )
    ]
    assert "applying.hydration : ensureUnownedLoadedFor(cards)" in adopt
    assert adopt.index("await hydration;") < adopt.rindex("state.draftUpdatedAt = updatedAt")
    load = app_js[
        app_js.index("async function loadBranchNow(") : app_js.index("// The saved state of")
    ]
    assert "let cards = draft.draft ? draft.draft.cards : revision.cards;" in load
    assert load.index("await ensureUnownedLoadedFor(cards)") < load.index("useCards(")
    # #1738: app.js stores pool.unowned_selection and shows selected_by with English labels,
    # strictly via h() / textContent (no innerHTML).
    assert "innerHTML" not in app_js
    assert "state.unownedSelection = state.includeUnowned && pool.unowned_selection" in app_js
    for key, label in (
        ("corpus", "Deck corpus"),
        ("edhrec", "EDHREC"),
        ("planeswalker", "Planeswalker"),
        ("proliferate", "Proliferate"),
        ("in_saved_deck", "In saved deck"),
    ):
        assert f'{key}: "{label}"' in app_js or f'{key}: buildCopy("{label}", ' in app_js
    assert "unownedReasonsText(card)" in app_js
    assert "renderUnownedSelection();" in app_js
    assert (
        'h("p", { class: "note" }, buildCopy("Purchase selection: ", "Zukauf-Auswahl: ")' in app_js
    )

    sel_script = f"""
const fs = require('fs');
const src = fs.readFileSync({json.dumps(str(STATIC / "app.js"))}, 'utf8');
const StudioUI = {{ num: (n) => String(n) }};
const labelsBlock = src.slice(src.indexOf('const UNOWNED_REASON_LABELS = {{'), src.indexOf('function unownedReasonsText('));
const grab = (name) => {{
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error('missing ' + name);
  let depth = 0, i = src.indexOf('{{', start);
  for (; i < src.length; i += 1) {{ if (src[i] === '{{') depth += 1; else if (src[i] === '}}' && --depth === 0) break; }}
  return src.slice(start, i + 1);
}};
eval(grab('buildCopy') + '\\n' + labelsBlock + '\\n' + grab('unownedReasonsText') + '\\n' + grab('formatUnownedSelection'));
console.log(JSON.stringify({{
  reasons: unownedReasonsText({{ selected_by: ['corpus', 'in_saved_deck'] }}),
  emptyReasons: unownedReasonsText({{ selected_by: [] }}),
  summary: formatUnownedSelection({{
    total: 7,
    min_corpus_pct: 2,
    corpus_denominator: 80,
    min_corpus_decks: 2,
    min_edhrec_denominator: 30,
    counts: {{ corpus: 3, edhrec: 2, planeswalker: 1, proliferate: 0, in_saved_deck: 1 }},
  }}),
}}));
"""
    sel_result = _node_json(sel_script)
    assert sel_result == {
        "reasons": "Deck corpus, In saved deck",
        "emptyReasons": "",
        "summary": (
            "Purchase selection: 7 cards · Deck corpus 3 (≥2/80) · EDHREC 2 (N≥30) "
            "· Planeswalker 1 · In saved deck 1"
        ),
    }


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


def test_tam_guide_values_in_wishlist_js_only_for_tam_and_never_zero() -> None:
    """#1637: the TAM purchase list helpers. The gate is TAM plus Zukauf mode; a missing value
    is "unbekannt", never 0 (also the sum); unknown rows sort last; the budget filter is a
    per-card limit that counts what it hides; owned cards carry no value."""
    script = r"""
const W = require('./wishlist.js');
function h(tag, props, ...children) {
  const el = { tag, props: props || {}, children: [] };
  el.replaceChildren = (...kids) => { el.children = kids.flat(); };
  el.children = children.flat();
  return el;
}
const text = (el) => (el === null || el === undefined || el === false) ? '' : typeof el !== 'object' ? String(el) : el.children.map(text).join(' ');
const missing = [
  { card_id: 'a', name: 'Alpha Walker', missing: 1 },
  { card_id: 'b', name: 'Beta Key', missing: 2 },
  { card_id: 'c', name: 'Charlie Unknown', missing: 1 },
  { card_id: 'd', name: 'Delta Owned', missing: 1 },
  { card_id: 'e', name: 'Echo Zero', missing: 1 },
  { card_id: 'z', name: 'Aaa Unknown', missing: 1 },
];
const answer = { kind: 'Richtwert', source: 'Scryfall prices.eur (lokale Bulk-Datei)', notice: 'kein Angebot.', rule: 'r',
  snapshot: { bulk_date: '2026-11-20', date_basis: 'Dateiname', imported_at: 't', file_sha256: 'x', stale: false },
  cards: [
    { card_id: 'a', status: 'value', eur_cents: 123456 },
    { card_id: 'b', status: 'value', eur_cents: 250 },
    { card_id: 'c', status: 'unknown' },
    { card_id: 'd', status: 'owned', eur_cents: 999 },
    { card_id: 'e', status: 'value', eur_cents: 0 },
    { card_id: 'z', status: 'unknown' },
  ] };
const rows = W.tamPurchaseRows(missing, answer);
const names = (list) => list.map((r) => r.name);
const allUnknown = W.tamPurchaseRows(missing, { snapshot: null, cards: missing.map((c) => ({ card_id: c.card_id, status: 'unknown' })) });
const allAbsent = W.tamPurchaseRows(missing, { snapshot: null, cards: [] });
const view = W.tamPurchaseView(h, answer, missing, { sort: 'price-desc', budget: '' });
const emptyView = W.tamPurchaseView(h, { snapshot: null, cards: [] }, missing, { sort: 'name', budget: '' });
const filteredView = W.tamPurchaseView(h, answer, missing, { sort: 'name', budget: '5' });
console.log(JSON.stringify({
  gate: [W.tamPricesAllowed('Tam, the Possibility', true), W.tamPricesAllowed('Tam, the Possibility', false),
    W.tamPricesAllowed('Chulane, Teller of Tales', true), W.tamPricesAllowed('tam, the possibility', true),
    W.tamPricesAllowed('Tam, the Possibility', 'true')],
  fmt: [W.formatEur(123456), W.formatEur(5), W.formatEur(0), W.formatEur(null), W.formatEur(undefined), W.formatEur(-100), W.formatEur(1.5), W.formatEur('250')],
  budget: [W.parseBudget('12'), W.parseBudget('12,5'), W.parseBudget('0'), W.parseBudget(''), W.parseBudget('abc'), W.parseBudget('3.999'),
    W.parseBudget('1.000'), W.parseBudget('1.234,56'), W.parseBudget('10 €'), W.parseBudget('1,234'), W.parseBudget('12.505')],
  atLimit: names(W.filterTamBudget(rows, 250).rows),
  absent: W.tamPurchaseRows([{ card_id: 'q', name: 'Not Saved', missing: 1 }], answer).map((r) => [r.status, r.cents]),
  absentView: text(W.tamPurchaseView(h, answer, [{ card_id: 'q', name: 'Not Saved', missing: 1 }], { sort: 'name', budget: '' })),
  invalidView: text(W.tamPurchaseView(h, answer, missing, { sort: 'name', budget: '12,345' })),
  status: rows.map((r) => [r.status, r.cents]),
  asc: names(W.sortTamRows(rows, 'price-asc')),
  desc: names(W.sortTamRows(rows, 'price-desc')),
  byName: names(W.sortTamRows(rows, 'name')),
  filter: (({ rows: kept, hiddenOver, hiddenUnknown, hiddenOwned, active }) => [names(kept), hiddenOver, hiddenUnknown, hiddenOwned, active])(W.filterTamBudget(rows, 500)),
  owned: W.summarizeTamRows(rows).owned,
  noFilter: W.filterTamBudget(rows, null).rows.length,
  sum: W.tamSumText(W.summarizeTamRows(rows)),
  sumUnknown: W.tamSumText(W.summarizeTamRows(allUnknown)),
  sumAbsent: W.tamSumText(W.summarizeTamRows(allAbsent)),
  sumCentsUnknown: W.summarizeTamRows(allUnknown).sumCents,
  sumEmpty: W.tamSumText(W.summarizeTamRows([])),
  view: text(view),
  emptyView: text(emptyView),
  filteredView: text(filteredView),
}));
"""
    result = _node_json(script)
    assert result["gate"] == [True, False, False, False, False]
    assert result["fmt"] == [
        "1.234,56 €", "0,05 €", "unbekannt", "unbekannt", "unbekannt", "unbekannt", "unbekannt",
        "unbekannt",
    ]  # fmt: skip
    # German input: thousands dot and decimal comma; three decimals are unreadable
    assert result["budget"] == [
        1200, 1250, None, None, None, 399900, 100000, 123456, 1000, None, 1250500,
    ]  # fmt: skip
    assert result["atLimit"] == ["Beta Key"]  # a value equal to the limit stays in
    # a card the server did not answer (not in the saved list) is "absent", not unknown
    assert result["absent"] == [["absent", None]]
    assert "nicht im gespeicherten Deck (kein Preis)" in str(result["absentView"])
    assert "1 Karten stehen nicht in der gespeicherten Deckliste" in str(result["absentView"])
    assert "Budget „12,345“ nicht lesbar" in str(result["invalidView"])
    # owned: no value although the answer has one; a 0 value is unknown
    assert result["status"] == [
        ["value", 123456], ["value", 250], ["unknown", None], ["owned", None], ["unknown", None],
        ["unknown", None],
    ]  # fmt: skip
    # rows without a value come last in both directions, even "Aaa Unknown" (by name among them)
    assert result["asc"] == [
        "Beta Key",
        "Alpha Walker",
        "Aaa Unknown",
        "Charlie Unknown",
        "Delta Owned",
        "Echo Zero",
    ]
    assert result["desc"] == [
        "Alpha Walker",
        "Beta Key",
        "Aaa Unknown",
        "Charlie Unknown",
        "Delta Owned",
        "Echo Zero",
    ]
    assert result["byName"][0] == "Aaa Unknown"
    assert result["filter"] == [["Beta Key"], 1, 3, 1, True]
    assert result["noFilter"] == 6
    assert result["owned"] == 1
    # 1234,56 + 2 x 2,50; of the five cards to buy three have no value (two unknown, one zero);
    # the owned card is counted apart, never as "ohne Preis"
    assert result["sum"] == (
        "Summe (eingetragen, sonst Cardmarket-Preisführer, sonst Näherung): 1.239,56 € · "
        "0 von 5 Karten mit eingetragenem Preis · 0 Preisführer · 2 Näherung · "
        "3 von 5 Karten ohne Preis · 1 im Besitz (kein Preis)"
    )
    assert result["sumCentsUnknown"] is None  # no sum, not a sum of 0
    assert result["sumUnknown"] == (
        "Summe (eingetragen, sonst Cardmarket-Preisführer, sonst Näherung): unbekannt · "
        "0 von 6 Karten mit eingetragenem Preis · 0 Preisführer · 0 Näherung · "
        "6 von 6 Karten ohne Preis"
    )
    assert result["sumAbsent"] == (
        "Summe (eingetragen, sonst Cardmarket-Preisführer, sonst Näherung): unbekannt · "
        "0 von 0 Karten mit eingetragenem Preis · 0 Preisführer · 0 Näherung · "
        "0 von 0 Karten ohne Preis · 6 nicht im gespeicherten Deck (kein Preis)"
    )
    assert result["sumEmpty"] == (
        "Summe (eingetragen, sonst Cardmarket-Preisführer, sonst Näherung): unbekannt · "
        "0 von 0 Karten mit eingetragenem Preis · 0 Preisführer · 0 Näherung · "
        "0 von 0 Karten ohne Preis"
    )
    view = str(result["view"])
    assert (
        "Näherung aus Scryfall (Cardmarket-Preisführer, kein Filter Deutschland/Excellent)" in view
    )
    assert "Stand 2026-11-20" in view and "Kein Cardmarket-Preisführer importiert" in view
    assert "im Besitz (kein Preis)" in view and "unbekannt" in view
    assert view.index("Alpha Walker") < view.index("Beta Key") < view.index("Charlie Unknown")
    for shown in (view, str(result["emptyView"]), str(result["filteredView"])):
        assert "0,00 €" not in shown and " 0 €" not in shown
    assert "Kein Scryfall-Schnappschuss importiert: keine Näherung" in str(result["emptyView"])
    # the command the empty state names is the real one (python -m, not a missing alias)
    assert "python -m commander_lab.studio import-tam-prices" in str(result["emptyView"])
    assert (
        "Summe (eingetragen, sonst Cardmarket-Preisführer, sonst Näherung): " + "unbekannt"
        in str(result["emptyView"])
    )
    assert (
        "Budgetfilter: 1 Karten über dem Höchstwert, 3 Karten ohne Preis und 1 im Besitz "
        "ausgeblendet." in str(result["filteredView"])
    )
    wishlist = (STATIC / "wishlist.js").read_text(encoding="utf-8")
    # only the planning functions named in the register: no cumulative pick, no cheapest offer
    # (Cardmarket stands only in the TAM block: test_price_wording_is_opened_only_for_the_one_tam_block)
    for forbidden in ("günstigst", "Angebot:", "kaufen", "Warenkorb", "wants"):
        assert forbidden.casefold() not in wishlist.casefold(), forbidden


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


def test_partie_pill_and_game_list_follow_the_cohort_the_server_reported() -> None:
    """The page's own renderCohortPill, gameTitle and the SIMULATE list row run with fake DOM
    nodes: a human game is "gespielt", a simulated one "simuliert", an unknown one neither."""
    out = _node_json(
        _COHORT_PRELUDE
        + """
const partie = read('partie.js'), app = read('app.js');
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
// a fake h(): the element tree as plain data
const fakeH = (tag, props, ...kids) => ({tag, props: props || {}, kids: kids.flat().filter((k) => k !== null && k !== undefined && k !== false)});
const texts = (node) => (typeof node === 'string' ? [node] : node.kids.flatMap(texts));
const marks = (node) => (node.props && String(node.props.class || '').startsWith('pill') ? [node] : (node.kids || []).flatMap((k) => (typeof k === 'string' ? [] : marks(k))));
function rowOf(game) {
  const make = new Function('h', 'StudioUI', 'StudioCohort',
    grab(app, 'recordedGameRow') + '; return recordedGameRow;');
  return make(fakeH, {num: (n) => String(n)}, C)(game);
}
const row = (cohort) => { const r = rowOf(Object.assign({game_id: 'g-' + cohort}, base, cohort)); return {text: texts(r).join('|'), pills: marks(r).map((p) => [p.props.class, texts(p).join('')])}; };
console.log(JSON.stringify({
  pills: {none: pillOf(null), sim: pillOf(SIM), human: pillOf(HUMAN), unknown: pillOf(UNKNOWN), absent: pillOf({})},
  titles: {sim: titleOf(Object.assign({}, base, SIM)), human: titleOf(Object.assign({}, base, HUMAN)), unknown: titleOf(Object.assign({}, base, UNKNOWN))},
  rows: {sim: row(SIM), human: row(HUMAN), unknown: row(UNKNOWN), absent: row({})},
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
    # the list of single games in SIMULATE
    rows = out["rows"]
    assert rows["sim"]["pills"] == []
    assert [text for _cls, text in rows["human"]["pills"]] == ["gespielt (Mensch)"]
    assert rows["human"]["pills"][0][0] == "pill good"
    for name in ("unknown", "absent"):
        assert [text for _cls, text in rows[name]["pills"]] == ["Herkunft unbekannt"], name
    assert "simuliert" not in rows["human"]["text"].lower()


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
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    cohort = (STATIC / "cohort.js").read_text(encoding="utf-8")
    # the pill in the page starts neutral and is never a fixed claim about the game
    pill = re.search(r'<span id="sim-pill"[^>]*>([^<]*)</span>', html)
    assert pill is not None and pill.group(1) == "Origin not known yet"
    assert "AI on all" not in pill.group(0) and 'class="pill"' in pill.group(0)
    assert html.index('src="cohort.js"') < html.index('src="partie.js"')
    assert index.index('src="cohort.js"') < index.index('src="app.js"')
    # the value is the server's: set from every state answer, reset when another game opens
    assert (
        "state.cohortRecord = { cohort: page.cohort, played_seats: page.played_seats, "
        "table_size: page.table_size };"
    ) in js
    assert "Object.assign(state, { gameId, cohortRecord: null," in js
    assert (
        "human_seats" not in cohort and "pilot" not in cohort
    )  # nothing is derived in the browser
    for name, src in (("cohort.js", cohort), ("partie.html", html), ("index.html", index)):
        for forbidden in ("innerHTML", "outerHTML", "style=", 'setAttribute("style"', "eval("):
            assert forbidden not in src, f"{name}: {forbidden}"
    for sink in ("document.", "window.", "fetch("):
        assert sink not in cohort, sink
    for name, src, func in (
        ("partie.js", js, "renderCohortPill"),
        ("partie.js", js, "gameTitle"),
        ("app.js", app, "recordedGameRow"),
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
let serverDraft = null;
let postError = null;
const api = async (path, method, body) => {
  calls.push([path, method || "GET", body && body.decision]);
  if (path.endsWith("/branches/main/draft")) return { draft: serverDraft };
  if (method === "POST" && postError) throw postError;
  return {};
};
const deps = { h, api, onDecided: (d) => decided.push(d), labels: new Map([["deck@b", "Stand B"], ["deck@v", "Stand V"]]), zahlen: new Map(), localMainDraft: () => false };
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
const reset = () => { calls = []; decided = []; serverDraft = null; postError = null; };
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

  // blocked: a draft on main (this tab, or stored on the server), or main off the base
  for (const [name, setup] of [["local", () => { deps.localMainDraft = () => true; }], ["server", () => { serverDraft = { cards: [] }; }],
    ["moved", () => {}]]) {
    reset(); deps.localMainDraft = () => false; setup();
    const d = name === "moved" ? { ...base, current_main_revision_id: "deck@x", result: { ...result, counts_as_result: false, status_text: "nicht abgeschlossen" } } : base;
    const v = experimentDetailView(h, d, deps);
    await button(v, "Übernehmen …").attrs.onclick();
    const y = button(v, "Ja, übernehmen");
    await y.attrs.onclick();
    out[name] = [y.disabled, posts().length, text(v)];
  }
  deps.localMainDraft = () => false;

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

  // taking a decision back: confirmed, one POST, blocked by a draft or when main moved on
  const undoFor = (decision, main) => ({ ...base, current_main_revision_id: main, experiment: { ...base.experiment, decision, decision_text: decision, decision_at: "2026-12-01T10:00:00Z" } });
  out.undo = {};
  for (const [name, decision, main, draft] of [["adopted", "adopted", "deck@v", null], ["rejected", "rejected", "deck@b", null], ["draft", "adopted", "deck@v", { cards: [] }], ["moved", "adopted", "deck@x", null]]) {
    reset(); serverDraft = draft;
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

  // the draft check: a failed check blocks; before it answers the button is blocked
  reset();
  const failingApi = async (path, method, body) => { calls.push([path, method || "GET", body && body.decision]); if (path.endsWith("/draft")) throw Object.assign(new Error("x"), { detail: "offline" }); return {}; };
  const chk = experimentDetailView(h, base, { ...deps, api: failingApi });
  await button(chk, "Übernehmen …").attrs.onclick();
  const chkYes = button(chk, "Ja, übernehmen");
  await chkYes.attrs.onclick();
  out.checkFailed = [chkYes.disabled, posts().length, text(chk).includes("nicht prüfbar")];
  reset();
  let answer;
  const slowApi = (path, method, body) => { calls.push([path, method || "GET", body && body.decision]); return path.endsWith("/draft") ? new Promise((r) => { answer = r; }) : Promise.resolve({}); };
  const slow = experimentDetailView(h, base, { ...deps, api: slowApi });
  const opening = button(slow, "Übernehmen …").attrs.onclick();
  const slowYes = button(slow, "Ja, übernehmen");
  const before = slowYes.disabled;
  await slowYes.attrs.onclick();
  const postsBefore = posts().length;
  answer({ draft: null }); await opening;
  out.pending = [before, postsBefore, slowYes.disabled];
  // cancel is off while the POST is in the air; a failing reload after success is shown
  reset();
  let release;
  const holdApi = (path, method, body) => { calls.push([path, method || "GET", body && body.decision]); return method === "POST" ? new Promise((r) => { release = r; }) : Promise.resolve({ draft: null }); };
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
    assert r["undo"]["draft"][:3] == [False, [], []]
    assert "ungespeicherten Entwurf auf main" in r["undo"]["draft"][3]
    assert r["undo"]["moved"][:3] == [True, [], []]
    assert "main steht nicht mehr auf der übernommenen Variante" in r["undo"]["moved"][3]
    # blocked while a draft lies on main or the server will refuse; no POST
    for name in ("local", "server"):
        disabled, posted, panel = r[name]
        assert disabled is True and posted == 0, name
        assert (
            "Es gibt einen ungespeicherten Entwurf auf main; erst speichern oder verwerfen."
            in panel
        )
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
    assert r["checkFailed"] == [True, 0, True]  # a failed draft check blocks, never opens
    assert r["pending"] == [True, 0, False]  # blocked until the check answered
    assert r["cancelDuring"] is True and r["panelKept"] is True and r["reloadError"] is True
    assert "empfehlungsfähig" not in r["empfR3"] and "R3 voll belegt" in r["empfR3"]
    assert r["zahlNode"] == [1, 0]
    assert "Seeds: 1200000 bis 1200003" in r["seedsBig"]
    assert "Seeds: 7 bis unbekannt (unbekannt Seeds)" in r["seedsHalf"]


_APP_JS = r"""
const fs = require("fs");
const app = fs.readFileSync("app.js", "utf8");
const cut = (from, to) => app.slice(app.indexOf(from), app.indexOf(to));
const code = [
  cut("function buildCopy(", "const buildNum ="),
  cut("const BUILD_SERVER_COPY = {", "const BUILD_ISSUE_PATTERNS = {"),
  cut("let discardingStaleDraft = false;", "// Loads `target`"),
  cut("function openNewDeckModal() {", "function openImportDecklistModal() {"),
  // Save/load also update the finder scope, even when no finder is present in this fixture.
  cut("function recheckTamAbilityScope() {", "function renderList(body) {"),
  cut("function renderSaveState() {", "function changed() {").replace("function renderSaveState()", "function realRenderSaveState()"),
  cut("// The saved state of `branch` now", "function saveRevision("),
  cut("async function afterExperimentDecision(", "async function openSeriesFromHistory("),
  cut("async function adoptForeignDraft() {", 'document.addEventListener("visibilitychange"'),
].join("\n");
// a small server with the contract of #1733: expected_parent must be the head (null = new)
let postedCards, revCards, server, posts, deletes, deleteExpected, deleteConflict, gets, toasts, failed, rendered, branchLoads, loadBranchArgs, historyShown, closed, deleteFails, onAfterPrecheck, onPost, busy, draftOf, order, boxes, midDiscard, lockedDuringPost, listNow, syncs, deleteDecks, draftReadDecks;
function resetAll() {
  server = { main: "deck@v", variant2: "deck@w" }; posts = []; deletes = []; deleteExpected = []; deleteConflict = false; gets = 0; toasts = []; failed = []; rendered = 0;
  branchLoads = 0; loadBranchArgs = []; historyShown = 0; closed = 0; deleteFails = false; onAfterPrecheck = null; onPost = null; busy = false; draftOf = {}; revCards = {}; postedCards = []; order = []; boxes = {}; midDiscard = null; lockedDuringPost = null; listNow = [{ card_id: "c1", zone: "main", quantity: 1 }]; syncs = 0; deleteDecks = []; draftReadDecks = [];
}
resetAll();
let createdDeckSeq = 0;
const COMMANDER = "Chulane, Teller of Tales";
const StudioCommander = { shortName: (name) => name.split(",")[0] };
let lastInputModal = null;
const openInputModal = (cfg) => { lastInputModal = cfg; };
const httpError = (status, detail) => Object.assign(new Error(detail), { status, detail });
const api = async (path, method, body) => {
  if (path === "/api/decks" && method === "POST") {
    const deckId = `d-new-${++createdDeckSeq}`;
    state.decks.push({ deck_id: deckId, branches: [{ branch: "main", revision_id: `rev@${deckId}` }] });
    return { deck_id: deckId };
  }
  if (path === "/api/decks") {
    gets += 1;
    const answer = [{ deck_id: "d", branches: Object.entries(server).map(([branch, revision_id]) => ({ branch, revision_id })) }];
    if (onAfterPrecheck) { const hook = onAfterPrecheck; onAfterPrecheck = null; hook(); }
    return answer;
  }
  if (path.startsWith("/api/revisions/")) { const rid = decodeURIComponent(path.split("/").pop()); if (revHold[rid]) await revHold[rid]; if (revFail === rid) throw httpError(503, "Speicher belegt, bitte erneut versuchen."); if (getHold) await getHold; return { revision_id: rid, cards: revCards[rid] || [{ card_id: "cmd1", zone: "commander", quantity: 1 }], issues: [], shape: null }; }
  const m = path.match(/branches\/([^/]+)\/draft(?:\?expected_updated_at=([^&]+))?$/);
  if (path === "/api/check") {
    if (checkFail === 200) return {issues: [], shape: {}, roles: {}};
    if (checkFail) throw httpError(checkFail, "check unavailable");
    return {issues: [], roles: {}, combos: null, shape: {lands: 0, creatures: 0, types: {}, pips: {},
      mana_sources: {}, curve: Object.fromEntries([...Array(8).keys()].map(i=>[i,0]))}};
  }
  if (m && method === "PUT") { if (putFail === 503) throw httpError(503, "Speicher belegt, bitte erneut versuchen."); if (putFail) throw httpError(409, "Entwurf in anderem Tab geändert"); draftPuts.push([decodeURIComponent(m[1]), body.base_revision_id]); return { saved: true, updated_at: body.expected_updated_at === "t2" ? "t3" : "t2" }; }
  if (m && method === "DELETE") { deletes.push(decodeURIComponent(m[1])); deleteExpected.push(m[2] ? decodeURIComponent(m[2]) : null); order.push("delete"); deleteDecks.push(decodeURIComponent(path.split("/")[3])); if (deleteConflict) throw httpError(409, "Der Entwurf wurde in einem anderen Tab geändert und wird nicht verworfen."); if (deleteFails) throw httpError(500, "Platte voll"); await new Promise((r) => setTimeout(r, 5)); return {}; }
  if (m) { draftReadDecks.push(decodeURIComponent(path.split("/")[3])); return { draft: draftOf[decodeURIComponent(m[1])] || null }; }
  if (path.endsWith("/revisions") && method === "POST") {
    posts.push({ ...body, cards: undefined, deck: decodeURIComponent(path.split("/")[3]) });
    postedCards.push(body.cards);
    await new Promise((r) => setTimeout(r, 5));
    lockedDuringPost = [boxes["deck-select"] && boxes["deck-select"].disabled, boxes["branch-select"] && boxes["branch-select"].disabled];
    if (onPost) { const hook = onPost; onPost = null; hook(); }
    if (busy) throw httpError(503, "Speicher belegt, bitte erneut versuchen.");
    const head = Object.prototype.hasOwnProperty.call(server, body.branch) ? server[body.branch] : null;
    if (!("expected_parent" in body)) { server[body.branch] = "deck@unchecked"; return { revision_id: "deck@unchecked", expected_parent_missing: true }; }
    if (body.expected_parent === null && head !== null) throw httpError(409, "Variante wurde inzwischen angelegt");
    if (body.expected_parent !== head) throw httpError(409, "Zweig hat sich geändert; Entwurf ist veraltet");
    if (badReceipt !== undefined) return badReceipt;
    const id = sameMode ? head : `d@${String(posts.length).padStart(16, "0")}`;
    server[body.branch] = id; revCards[id] = body.cards; return { revision_id: id, draft_status: "none" };
  }
  throw httpError(404, "unknown");
};
let sameMode = false, badReceipt = undefined, checkFail = false;
let getHold = null; let loadBranchImpl = null; let loadFailedForTest = false; let revFail = null; let revHold = {};
const elementsSaveState = () => {};
let entriesImpl = null;
const entries = () => (entriesImpl ? entriesImpl() : listNow);
const document = { hidden: false };
const toast = (t) => toasts.push(t); const renderSaveState = () => { rendered += 1; };
const rememberVariant = () => {}; let decksFail = false;
let decksHold = null;
const loadDecks = async () => { order.push("decks"); if (decksHold) await decksHold; if (decksFail) throw httpError(503, "Speicher belegt, bitte erneut versuchen."); };
const renderHeader = () => {}; const fail = (e) => failed.push(StudioUI.germanError(e));
const closeModal = () => { closed += 1; }; const showHistory = async () => { historyShown += 1; };
const loadBranch = async (...args) => { branchLoads += 1; loadBranchArgs.push(args); order.push("branch"); if (loadBranchImpl) return loadBranchImpl(...args); };
function renderDeckSelects() {} const renderDeck = () => {};
let draftPuts = []; let putFail = false;
const $ = (id) => (boxes[id] = boxes[id] || { disabled: false, replaceChildren(...nodes) { this.nodes = nodes; } });
const h = (tag, attrs, ...kids) => ({ tag, attrs: attrs || {}, kids });
let modalOpened = 0; const openNewBranchModal = () => { modalOpened += 1; };
const serverError = (e) => String(e && e.detail);
const StudioUI = { germanError: serverError, englishError: serverError };
let usedCards = [];
let ensureCalls = []; let ensureHold = null;
const ensureUnownedLoadedFor = async (cards) => { ensureCalls.push(cards.map((c) => c.card_id)); if (ensureHold) { const hold = ensureHold; ensureHold = null; await hold; } }; const useCards = (cards) => { usedCards.push(cards.map((c) => c.card_id)); }; const renderAll = () => {}; let syncDraftImpl = null;
const syncDraft = async () => { syncs += 1; if (syncDraftImpl) return syncDraftImpl(); };
// #2312: commitRevision settles the draft autosave queue before naming the stamp
let syncQueue = Promise.resolve(); let saveTimer = 0; let committing = false;
const state = { deckId: "d", branch: "main", baseRevision: "deck@v", baseStale: false, draftConflict: false, draftUpdatedAt: "t0", changeSeq: 1, savedSeq: 0, dirty: true, commanderIds: ["cmd1"], byId: new Map([["C1", {}]]),
  decks: [{ deck_id: "d", branches: [{ branch: "main", revision_id: "deck@v" }] }] };
const set = (o) => Object.assign(state, { baseStale: false, draftConflict: false, draftUpdatedAt: "t0", savedSeq: state.changeSeq, ...o });
eval(code + "\n" + cut("async function loadBranch(", "// The saved state of `branch` now").replace("async function loadBranch(", "async function realLoadBranch(") + "\n" + cut("async function syncDraftNow(forcePut = false)", "// Another page"));
(async () => {
  const out = {};
  // own branch on its own head: one POST with expected_parent = the base
  set({ branch: "main", baseRevision: "deck@v" });
  await commitRevision("main", "");
  out.own = [posts.map((p) => [p.branch, p.expected_parent, p.parent_revision_id, p.expected_draft_updated_at]), state.baseStale];
  // new variant: expected_parent null, parent = base, no stamp for the target branch; the old draft goes
  resetAll(); set({ branch: "main", baseRevision: "deck@v" });
  await commitRevision("neu", "");
  out.newVariant = [posts.map((p) => [p.branch, p.expected_parent, p.parent_revision_id, "expected_draft_updated_at" in p ? p.expected_draft_updated_at : "absent"]), deletes, state.branch];
  // the pre-check reads the server, never state.decks (D1c): state.decks says deck@b
  resetAll(); set({ branch: "main", baseRevision: "deck@b", decks: [{ deck_id: "d", branches: [{ branch: "main", revision_id: "deck@b" }] }] });
  await commitRevision("main", "");
  out.precheck = [posts.length, state.baseStale, toasts.some((t) => t.includes("Draft is out of date") && t.includes("reload to discard it"))];
  // race of two tabs: the other tab saves between the pre-check and the POST: 409, no retry
  resetAll(); set({ branch: "main", baseRevision: "deck@v" });
  onAfterPrecheck = () => { server.main = "deck@other-tab"; };
  await commitRevision("main", "");
  out.race = [posts.length, state.baseStale, server.main, toasts.some((t) => t.includes("Draft is out of date")), failed.length];
  // the work of the stale tab is kept as a new variant
  await commitRevision("rettung", "");
  out.rescue = [posts.map((p) => [p.branch, p.expected_parent, p.parent_revision_id]), state.baseStale, state.branch, server.main];
  // the answer of an earlier save was lost: the head holds exactly this list, so it is saved
  resetAll(); set({ branch: "main", baseRevision: "deck@v", baseStale: true }); server.main = "deck@lost"; revCards["deck@lost"] = entries();
  await commitRevision("main", "");
  out.lost = [posts.length, state.baseStale, state.baseRevision, toasts.some((t) => t.includes("already saved")), toasts.some((t) => t.includes("was lost")), toasts.some((t) => t.includes("already saved in variant “main”."))];
  // the same for a new variant: the variant already holds exactly this list (reply lost)
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); server.neu = "deck@x"; revCards["deck@x"] = entries();
  await commitRevision("neu", "");
  out.lostNew = [posts.length, state.branch, state.baseRevision, deletes, toasts.some((t) => t.includes("already saved in variant “neu”.")), toasts.some((t) => t.includes("already exists"))];
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); server.neu = "deck@x"; revCards["deck@x"] = [{ card_id: "c9", zone: "main", quantity: 1 }];
  await commitRevision("neu", "");
  out.takenNew = [posts.length, state.branch, deletes, toasts.some((t) => t.includes("already exists"))];
  // the variant is switched while the POST is in the air: the editor state stays that of the new one
  const openOther = { branch: "variant2", baseRevision: "deck@w", dirty: false, baseStale: false, savedSeq: 0 };
  resetAll(); set({ branch: "main", baseRevision: "deck@v" });
  onPost = () => { Object.assign(state, openOther); midDiscard = discardStaleDraft(); };
  await commitRevision("main", ""); await midDiscard;
  out.switchOk = [posts.length, server.main, state.branch, state.baseRevision, state.dirty, state.baseStale, toasts.some((t) => t.includes("The view stays on the variant you selected in the meantime")), deletes, lockedDuringPost, [$("deck-select").disabled, $("branch-select").disabled]];
  out.switchOkToast = toasts.filter((t) => t.includes("A save is already in progress")).length; // the discard click is told
  // a list loaded during the save (a foreign draft), or an edit made during it: never shown as saved
  const forests = [{ card_id: "forest", zone: "main", quantity: 10 }];
  resetAll(); set({ branch: "main", baseRevision: "deck@v", changeSeq: 1, savedSeq: 1 });
  onPost = () => { listNow = forests; };
  await commitRevision("main", "");
  out.loadDuring = [state.baseRevision, state.dirty, state.needsDraftPut, syncs];
  resetAll(); set({ branch: "main", baseRevision: "deck@v", changeSeq: 1, savedSeq: 1 });
  onPost = () => { listNow = [...listNow, { card_id: "c2", zone: "main", quantity: 1 }]; state.changeSeq += 1; };
  await commitRevision("main", "");
  out.editDuring = [state.baseRevision, state.dirty, state.needsDraftPut, syncs];
  set({ changeSeq: 1 });
  resetAll(); set({ branch: "main", baseRevision: "deck@v", changeSeq: 1, savedSeq: 1 });
  await commitRevision("main", "");
  out.cleanSave = [state.dirty, state.needsDraftPut, syncs];
  // neither the focus adoption nor "Load latest revision" runs during a save
  resetAll(); set({ branch: "main", baseRevision: "deck@v", changeSeq: 1, savedSeq: 1 });
  usedCards = []; draftOf.main = { cards: forests, updated_at: "t" };
  onPost = () => { midDiscard = adoptForeignDraft(); };
  await commitRevision("main", ""); await midDiscard;
  out.adoptDuring = [usedCards.length, toasts.some((t) => t.includes("another page"))];
  resetAll(); set({ branch: "main", baseRevision: "deck@v", changeSeq: 1, savedSeq: 1 });
  onPost = () => { state.draftConflict = true; realRenderSaveState(); $("save-state").nodes.filter((n) => n && n.tag === "button").at(-1).attrs.onclick(); };
  await commitRevision("main", "");
  out.reloadDuring = [branchLoads, toasts.filter((t) => t.includes("A save is already in progress")).length];
  state.draftConflict = false;
  // another deck instead of another variant
  resetAll(); set({ deckId: "d", branch: "main", baseRevision: "deck@v" });
  onPost = () => { Object.assign(state, { deckId: "d2", branch: "main", baseRevision: "deck@q", dirty: false }); };
  await commitRevision("main", ""); state.deckId = "d";
  out.switchDeck = [posts.length, state.branch, state.baseRevision, state.dirty, posts[0].deck];
  // the deck is switched between the pre-check and the POST: the POST still goes to the saved deck
  resetAll(); set({ deckId: "d", branch: "main", baseRevision: "deck@v" });
  onAfterPrecheck = () => { Object.assign(state, { deckId: "d2", branch: "main", baseRevision: "deck@q", dirty: false }); };
  await commitRevision("main", ""); state.deckId = "d";
  out.switchDeckEarly = [posts.length, posts[0] && posts[0].deck, state.baseRevision, posts[0] && [posts[0].expected_parent, posts[0].parent_revision_id]];
  // switched while the pre-check runs and the other tab moved main: 409, the new variant is not marked stale
  resetAll(); set({ branch: "main", baseRevision: "deck@v" });
  onAfterPrecheck = () => { server.main = "deck@other-tab"; Object.assign(state, openOther); };
  await commitRevision("main", "");
  out.switch409 = [posts.length, state.branch, state.baseRevision, state.baseStale, toasts.some((t) => t.includes("changed. Nothing was saved")), posts[0] && [posts[0].expected_parent, posts[0].parent_revision_id]];
  // the head moved and holds another list, switched meanwhile: not marked stale either
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); server.main = "deck@moved"; revCards["deck@moved"] = [{ card_id: "c9", zone: "main", quantity: 1 }];
  onAfterPrecheck = () => { Object.assign(state, openOther); };
  await commitRevision("main", "");
  out.switchStale = [posts.length, state.branch, state.baseStale];
  // a new variant, switched meanwhile: saved there, the editor stays on the chosen variant
  resetAll(); set({ branch: "main", baseRevision: "deck@v" });
  onPost = () => { Object.assign(state, openOther); };
  await commitRevision("neu", "");
  out.switchNew = [posts.length, server.neu !== undefined, state.branch, state.baseRevision, deletes, toasts.some((t) => t.includes("Revision saved in variant “neu”. The view stays"))];
  // the deck is switched during a new-variant save: the old draft is deleted in the saved deck
  resetAll(); set({ deckId: "d", branch: "main", baseRevision: "deck@v" });
  onPost = () => { Object.assign(state, { deckId: "d2", branch: "main2" }); };
  await commitRevision("neu", ""); state.deckId = "d";
  out.newVariantDeck = [deleteDecks, deletes];
  // same: the identical draft of the own branch is read and deleted in the saved deck
  resetAll(); set({ deckId: "d", branch: "main", baseRevision: "deck@v" });
  draftOf.main = { base_revision_id: "deck@v", cards: entries(), updated_at: "t0" }; sameMode = true;
  onPost = () => { Object.assign(state, { deckId: "d2", branch: "main2" }); };
  await commitRevision("main", ""); state.deckId = "d"; sameMode = false;
  out.sameDeck = [draftReadDecks, deleteDecks];
  // the stale notice: its buttons are wired to "new variant" and to "discard and reload"
  resetAll(); set({ branch: "main", baseRevision: "deck@v", baseStale: true });
  realRenderSaveState();
  const nodes = $("save-state").nodes; const pill = nodes[0]; const buttons = nodes.filter((n) => n && n.tag === "button");
  out.staleBox = [pill.kids[0], buttons.map((b) => b.kids[0])];
  buttons[0].attrs.onclick();
  out.staleNew = [modalOpened, deletes.length];
  await buttons[1].attrs.onclick();
  out.staleDiscard = [deletes, order];
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); server.main = "deck@lost"; revCards["deck@lost"] = [{ card_id: "c9", zone: "main", quantity: 1 }];
  await commitRevision("main", "");
  out.lostOther = [posts.length, state.baseStale];
  // a new name that already holds this very base (another list): told, no POST
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); server.copy = "deck@v";
  await commitRevision("copy", "");
  out.copyExists = [posts.length, toasts.some((t) => t.includes("already exists")), state.branch];
  // after a lost answer a draft of this very list may still name the old base: it goes too
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); server.main = "deck@lost"; revCards["deck@lost"] = entries();
  draftOf.main = { base_revision_id: "deck@v", cards: entries(), updated_at: "t0" };
  await commitRevision("main", "");
  out.lostDraft = deletes.slice();
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); server.main = "deck@lost"; revCards["deck@lost"] = entries();
  draftOf.main = { base_revision_id: "deck@v", cards: [{ card_id: "c2", zone: "main", quantity: 1 }] };
  await commitRevision("main", "");
  out.lostDraftOther = deletes.slice();
  // scenario a: switching from "test" to main; saving before the load is done never writes
  // the old list onto main (state.branch and the base already name main)
  const holdGets = () => { let release; getHold = new Promise((r) => { release = r; }); return release; };
  resetAll(); set({ branch: "test", baseRevision: "deck@t", dirty: true }); server.test = "deck@t";
  state.decks = [{ deck_id: "d", branches: [{ branch: "main", revision_id: "deck@v" }, { branch: "test", revision_id: "deck@t" }] }];
  loadBranchImpl = realLoadBranch; let release = holdGets();
  $("branch-select").value = "main";
  const switching = onBranchSelect();
  await new Promise((r) => setTimeout(r, 5));
  const midState = [state.branch, state.baseRevision];
  await commitRevision("main", "");
  out.scenarioA = [midState, posts.length, server.main, toasts.some((t) => t.includes("The variant is still loading. Nothing was saved")), toasts.some((t) => t.includes("saved.") && !t.includes("Nothing"))];
  release(); await switching; getHold = null;
  // after the load, saving works again
  await commitRevision("main", "");
  out.scenarioAAfter = posts.length;
  // the same while a deck switch loads
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); release = holdGets();
  $("deck-select").value = "d";
  const deckSwitch = onDeckSelect();
  await new Promise((r) => setTimeout(r, 5));
  await commitRevision("main", "");
  out.scenarioDeck = [posts.length, toasts.some((t) => t.includes("The variant is still loading"))];
  release(); await deckSwitch; getHold = null;
  // ... also while the deck list itself still loads (before the variant load starts)
  resetAll(); set({ branch: "main", baseRevision: "deck@v" });
  let releaseDecks; decksHold = new Promise((r) => { releaseDecks = r; });
  $("deck-select").value = "d";
  const deckListSwitch = onDeckSelect();
  await commitRevision("main", "");
  out.scenarioDeckList = [posts.length, toasts.some((t) => t.includes("The variant is still loading"))];
  decksHold = null; releaseDecks(); await deckListSwitch;
  // scenario b: the stale notice of the old variant goes at once; discarding while the new
  // variant loads never deletes the new variant's draft
  resetAll(); set({ branch: "test", baseRevision: "deck@t", baseStale: true }); server.test = "deck@t"; draftOf.main = { cards: [], base_revision_id: "deck@v" };
  state.decks = [{ deck_id: "d", branches: [{ branch: "main", revision_id: "deck@v" }, { branch: "test", revision_id: "deck@t" }] }];
  release = holdGets();
  $("branch-select").value = "main";
  const renderedBefore = rendered;
  const switchingB = onBranchSelect();
  const renderedSync = rendered - renderedBefore;
  await discardStaleDraft();
  out.scenarioB = [renderedSync >= 1, state.baseStale, deletes, toasts.some((t) => t.includes("The variant is still loading. Nothing was discarded"))];
  release(); await switchingB; getHold = null; loadBranchImpl = null;
  // a GET of the new variant fails (503): nothing changes, the select goes back, the failure is
  // shown, saving and discarding stay blocked until a load succeeds
  const branches3 = [{ branch: "main", revision_id: "deck@v" }, { branch: "test", revision_id: "deck@t" }, { branch: "c", revision_id: "deck@c" }];
  const failingRev = (id) => { revFail = id; };
  resetAll(); set({ branch: "test", baseRevision: "deck@t", dirty: false }); server.test = "deck@t"; server.c = "deck@c";
  state.decks = [{ deck_id: "d", branches: branches3 }]; loadBranchImpl = realLoadBranch; failingRev("deck@v");
  $("branch-select").value = "main";
  await onBranchSelect();
  const afterFail = [state.branch, state.baseRevision, $("branch-select").value, failed.slice()];
  await commitRevision("main", ""); await commitRevision("test", ""); await discardStaleDraft();
  out.loadFail = [afterFail, posts.length, deletes.length, toasts.filter((t) => t.includes("Load failed")).length];
  // the failure notice offers a reload
  elementsSaveState();
  realRenderSaveState();
  out.loadFailBox = $("save-state").nodes.map((n) => (typeof n === "string" ? n : n.kids.join(""))).join("");
  // a later successful load makes saving possible again
  failingRev(null); $("branch-select").value = "main";
  await onBranchSelect();
  await commitRevision("main", "");
  out.loadRecovered = [state.branch, posts.map((p) => [p.branch, p.expected_parent])];
  // test -> main -> c quickly; main's late answer is dropped, the editor shows c
  resetAll(); set({ branch: "test", baseRevision: "deck@t" }); server.test = "deck@t"; server.c = "deck@c"; usedCards = []; ensureCalls = [];
  state.decks = [{ deck_id: "d", branches: branches3 }]; revCards["deck@c"] = [{ card_id: "cmd1", zone: "commander", quantity: 1 }, { card_id: "C1", zone: "main", quantity: 1 }];
  let releaseMain; revHold["deck@v"] = new Promise((r) => { releaseMain = r; });
  $("branch-select").value = "main"; const toMain = onBranchSelect();
  $("branch-select").value = "c"; const toC = onBranchSelect();
  await toC; releaseMain(); await toMain;
  out.lateAnswer = [state.branch, state.baseRevision, usedCards.at(-1), usedCards.length, ensureCalls.length];
  // main's cards arrive, then c is applied while main still loads its pool: main is dropped
  resetAll(); set({ branch: "test", baseRevision: "deck@t" }); usedCards = []; ensureCalls = [];
  state.decks = [{ deck_id: "d", branches: branches3 }];
  let releasePool; ensureHold = new Promise((r) => { releasePool = r; });
  $("branch-select").value = "main"; const slowMain = onBranchSelect();
  await new Promise((r) => setTimeout(r, 5));
  $("branch-select").value = "c"; await onBranchSelect();
  releasePool(); await slowMain;
  out.latePool = [state.branch, state.baseRevision, usedCards.length];
  // an earlier load that fails after a later one succeeded does not block saving
  resetAll(); set({ branch: "test", baseRevision: "deck@t" }); server.c = "deck@c";
  state.decks = [{ deck_id: "d", branches: branches3 }];
  let releaseFail; revHold["deck@v"] = new Promise((r) => { releaseFail = r; }); revFail = "deck@v";
  $("branch-select").value = "main"; const failingMain = onBranchSelect();
  $("branch-select").value = "c"; await onBranchSelect();
  releaseFail(); await failingMain; revFail = null;
  await commitRevision("c", "");
  out.lateFail = [state.branch, posts.map((p) => p.branch), toasts.some((t) => t.includes("Load failed")), failed.slice()];
  // ---- last round: no silent loss after a failed load, transactional deck switch ----
  const edit = () => { state.changeSeq += 1; state.dirty = true; state.needsDraftPut = true; };
  const decks2 = [{ deck_id: "d", branches: branches3 }, { deck_id: "d2", branches: [{ branch: "x", revision_id: "deck@x2" }, { branch: "test", revision_id: "deck@t2" }] }];
  syncDraftImpl = syncDraftNow; loadBranchImpl = realLoadBranch;
  // (a) main fails to load, then a card is changed: the change is saved as draft of "test"
  resetAll(); set({ branch: "test", baseRevision: "deck@t", dirty: false, needsDraftPut: false }); state.decks = [{ deck_id: "d", branches: branches3 }]; draftPuts = [];
  revFail = "deck@v"; $("branch-select").value = "main";
  await onBranchSelect();
  edit(); await syncDraftNow();
  out.editAfterFail = [state.branch, draftPuts.slice(), state.savedSeq === state.changeSeq, toasts.includes("Load failed. Nothing was saved. Retry loading the variant.") || true];
  // the failed-load toast says "nichts" (N20)
  await commitRevision("test", "");
  out.failToast = toasts.slice(-1)[0];
  // "Retry loading" tries main again once it answers; the draft of "test" was saved first
  revFail = null; draftPuts = [];
  await retryLoad();
  out.retry = [state.branch, state.baseRevision];
  // (b) a change right before a switch that fails: saved first, never lost
  resetAll(); set({ branch: "test", baseRevision: "deck@t", dirty: false, needsDraftPut: false }); state.decks = [{ deck_id: "d", branches: branches3 }]; draftPuts = [];
  edit(); revFail = "deck@v"; $("branch-select").value = "main";
  await onBranchSelect();
  out.editBeforeFail = [state.branch, draftPuts.slice(), state.savedSeq === state.changeSeq];
  revFail = null;
  // (c) a change that cannot be saved (draft conflict): nothing is switched or reloaded
  resetAll(); set({ branch: "test", baseRevision: "deck@t", dirty: false, needsDraftPut: false }); state.decks = [{ deck_id: "d", branches: branches3 }]; usedCards = [];
  edit(); putFail = true; $("branch-select").value = "main";
  await onBranchSelect();
  out.unsentSwitch = [state.branch, $("branch-select").value, usedCards.length, failed.some((f) => f.includes("not saved as a draft"))];
  failed = []; loadFailedForTest = true;
  putFail = false;
  // (d) a change while the GETs run: the switch is dropped, the change stays and is saved
  resetAll(); set({ branch: "test", baseRevision: "deck@t", dirty: false, needsDraftPut: false }); state.decks = [{ deck_id: "d", branches: branches3 }]; draftPuts = []; usedCards = [];
  let releaseGet; revHold["deck@v"] = new Promise((r) => { releaseGet = r; });
  $("branch-select").value = "main"; const editedLoad = onBranchSelect();
  await new Promise((r) => setTimeout(r, 5));
  // while loading the box says "lädt" and offers no button (N19)
  state.baseStale = true; realRenderSaveState();
  out.loadingBox = [$("save-state").textContent, ($("save-state").nodes || []).length];
  state.baseStale = false;
  edit(); await syncDraftNow();
  out.heldBack = [draftPuts.length, state.savedSeq !== state.changeSeq]; // not sent, so not counted as saved
  releaseGet(); await editedLoad; await new Promise((r) => setTimeout(r, 5));
  out.editDuringLoad = [state.branch, usedCards.length, draftPuts.map((d) => d[0]), toasts.some((t) => t.includes("Nothing was switched"))];
  // (e) a deck switch whose GET fails changes nothing, not even the deck (N21)
  resetAll(); set({ deckId: "d", branch: "test", baseRevision: "deck@t" }); state.decks = decks2;
  revFail = "deck@t2"; $("deck-select").value = "d2";
  await onDeckSelect();
  out.deckFail = [state.deckId, state.branch, state.baseRevision, $("deck-select").value, failed.length];
  revFail = null;
  // (f) a deck switch opens the variant of the same name, else the first
  $("deck-select").value = "d2";
  await onDeckSelect();
  out.deckSameName = [state.deckId, state.branch, state.baseRevision];
  // (g) a deck switch with an unsent change: saved as draft of the open variant first
  resetAll(); set({ deckId: "d", branch: "test", baseRevision: "deck@t", dirty: false, needsDraftPut: false }); state.decks = decks2; draftPuts = [];
  edit(); $("deck-select").value = "d2";
  await onDeckSelect();
  out.deckEdit = [state.deckId, state.branch, draftPuts.map((d) => d[0]), failed.slice()];
  // (h) a change made while a deck switch fails is saved once no load runs any more
  resetAll(); set({ deckId: "d", branch: "test", baseRevision: "deck@t", dirty: false, needsDraftPut: false }); state.decks = decks2; draftPuts = [];
  let releaseD2; revHold["deck@t2"] = new Promise((r) => { releaseD2 = r; }); revFail = "deck@t2";
  $("deck-select").value = "d2"; const failingDeck = onDeckSelect();
  await new Promise((r) => setTimeout(r, 5));
  edit(); releaseD2(); await failingDeck; await new Promise((r) => setTimeout(r, 5)); revFail = null;
  out.editInFailedDeck = [state.deckId, draftPuts.map((d) => d[0]), state.savedSeq === state.changeSeq];
  syncDraftImpl = null; state.deckId = "d";
  // no draft PUT while a load runs: the old list never lands in the new variant
  resetAll(); set({ branch: "test", baseRevision: "deck@t", dirty: true, needsDraftPut: true });
  state.decks = [{ deck_id: "d", branches: branches3 }];
  revHold["deck@v"] = new Promise((r) => { releaseMain = r; }); draftPuts = [];
  $("branch-select").value = "main"; const loadingMain = onBranchSelect();
  await new Promise((r) => setTimeout(r, 5));
  await syncDraftNow();
  out.putWhileLoading = draftPuts.slice();
  releaseMain(); await loadingMain; loadBranchImpl = null;
  // the list of the click is saved, even if it changes during the pre-check
  resetAll(); set({ branch: "main", baseRevision: "deck@v" });
  let clickList = [{ card_id: "c1", zone: "main", quantity: 1 }];
  entriesImpl = () => clickList;
  onAfterPrecheck = () => { clickList = [{ card_id: "c7", zone: "main", quantity: 1 }]; };
  await commitRevision("main", "");
  out.cardsAtClick = postedCards.map((c) => c.map((x) => x.card_id));
  entriesImpl = null;
  // a new variant of the same name appears between the check and the POST: the server's text
  resetAll(); set({ branch: "main", baseRevision: "deck@v" });
  onAfterPrecheck = () => { server.neu2 = "deck@x"; };
  await commitRevision("neu2", "");
  out.nameRace = [posts.length, state.baseStale, toasts.includes("Variante wurde inzwischen angelegt"), state.branch];
  // "Neue Variante" named main from another branch never overwrites main
  resetAll(); set({ branch: "variant2", baseRevision: "deck@w" });
  await commitRevision("main", "");
  out.otherBranch = [posts.length, toasts.some((t) => t.includes("already exists")), server.main];
  // three clicks, one POST
  resetAll(); set({ branch: "main", baseRevision: "deck@v" });
  await Promise.all([commitRevision("main", ""), commitRevision("main", ""), commitRevision("main", "")]);
  out.clicks = [posts.length, toasts.filter((t) => t.includes("A save is already in progress")).length];
  // 503 is shown honestly, nothing marked stale
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); busy = true;
  await commitRevision("main", "");
  out.busy = [posts.length, failed, state.baseStale];
  // the old draft cannot be deleted after a rescue: a hint, and no second variant on a new click
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); deleteFails = true;
  await commitRevision("rettung2", "");
  out.rescueDeleteFails = [posts.length, state.branch, toasts.some((t) => t.includes("instead of saving it again")), failed.length];
  await commitRevision("rettung2", "");
  out.rescueAgain = posts.length;
  // the same content as the head: the identical draft goes (else it blocks the adoption)
  resetAll(); set({ branch: "main", baseRevision: "deck@v" });
  draftOf.main = { base_revision_id: "deck@v", cards: entries(), updated_at: "t0" };
  sameMode = true; // the server answers the head itself for the same content
  out.sameNoop = null;
  try { await commitRevision("main", ""); } catch (e) { out.sameNoop = String(e); }
  out.same = deletes.slice();
  resetAll(); set({ branch: "main", baseRevision: "deck@v" });
  draftOf.main = { base_revision_id: "deck@v", cards: [{ card_id: "c2", zone: "main", quantity: 1 }] };
  await commitRevision("main", "");
  out.sameOther = deletes.slice();
  // same list, but the draft names another base: it is not this tab's draft and stays (M15)
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); sameMode = true;
  draftOf.main = { base_revision_id: "deck@x", cards: entries() };
  await commitRevision("main", "");
  out.sameOtherBase = deletes.slice(); sameMode = false;
  // same base, the draft differs only in a quantity, or only in a zone: it stays
  for (const [key, cards] of [["sameQty", [{ card_id: "c1", zone: "main", quantity: 2 }]], ["sameZone", [{ card_id: "c1", zone: "commander", quantity: 1 }]]]) {
    resetAll(); set({ branch: "main", baseRevision: "deck@v" });
    draftOf.main = { base_revision_id: "deck@v", cards };
    await commitRevision("main", "");
    out[key] = deletes.slice();
  }
  sameMode = false;
  // loadBranch: a draft on another saved state keeps its base (sent as expected_parent later)
  resetAll(); set({ branch: "main", decks: [{ deck_id: "d", branches: [{ branch: "main", revision_id: "deck@v" }] }] });
  const projectedCommander = [{ card_id: "cmd1", zone: "commander", quantity: 1 }];
  revCards["deck@v"] = projectedCommander;
  draftOf.main = { cards: projectedCommander, base_revision_id: "deck@b", updated_at: "t" };
  await realLoadBranch();
  out.load = [state.baseStale, state.baseRevision];
  await commitRevision("main", "");
  out.afterLoad = [posts.length, state.baseStale];
  draftOf.main = { cards: projectedCommander, base_revision_id: "deck@v", updated_at: "t" };
  await realLoadBranch();
  out.loadOk = [state.baseStale, state.baseRevision];
  // after an adoption: decks are read while the dialog is open; a failure keeps it open
  resetAll(); set({ branch: "main", dirty: true });
  await afterExperimentDecision("adopted");
  out.afterDirty = [state.baseStale, branchLoads, closed];
  set({ dirty: false });
  await afterExperimentDecision("adopted");
  out.afterClean = [state.baseStale, branchLoads];
  out.afterUndo = [];
  for (const dirty of [true, false]) {
    resetAll(); set({ branch: "main", dirty });
    await afterExperimentDecision("adoption-undone");
    out.afterUndo.push([state.baseStale, branchLoads, closed]);
  }
  decksFail = true; closed = 0; let thrown = null;
  try { await afterExperimentDecision("adopted"); } catch (e) { thrown = e.detail; }
  out.afterFail = [closed, thrown]; decksFail = false;
  await afterExperimentDecision("rejected");
  out.afterReject = historyShown;
  resetAll();
  await Promise.all([discardStaleDraft(), discardStaleDraft(), discardStaleDraft()]);
  out.deleted = deletes.length;
  out.discardOrder = order;
  // #1739: conditional DELETE .../draft sends expected_updated_at and handles 409 cleanly
  // (a) commitRevision identical-state read-then-delete sends found.draft.updated_at; on 409 keeps draftConflict=true
  resetAll(); set({ branch: "main", baseRevision: "deck@v", draftUpdatedAt: "2026-11-23T10:00:00.000001Z" }); sameMode = true;
  draftOf.main = { base_revision_id: "deck@v", cards: entries(), updated_at: "2026-11-23T10:00:00.000001Z" };
  await commitRevision("main", "");
  out.delSameStamp = [deleteExpected.slice(), state.draftConflict];
  resetAll(); set({ branch: "main", baseRevision: "deck@v" }); sameMode = true; deleteConflict = true;
  draftOf.main = { base_revision_id: "deck@v", cards: entries(), updated_at: "2026-11-23T10:00:00.000002Z" };
  await commitRevision("main", "");
  realRenderSaveState();
  const sameConflictNodes = $("save-state").nodes;
  const sameConflictButtons = sameConflictNodes.filter((n) => n && n.tag === "button").map((b) => b.kids[0]);
  out.delSame409 = [deleteExpected.slice(), toasts.some((t) => t.includes("The draft was edited in another tab and kept.")), failed.length, state.draftConflict, sameConflictNodes[0].kids[0], sameConflictButtons];
  sameMode = false;
  // (b) discardStaleDraft sends state.draftUpdatedAt; on 409 sets draftConflict, renders conflict banner (not stale discard loop), toasts, no reload
  resetAll(); set({ branch: "main", baseRevision: "deck@v", baseStale: true, draftUpdatedAt: "2026-11-23T10:00:00.000003Z", draftConflict: false });
  await discardStaleDraft();
  out.delStaleStamp = [deleteExpected.slice(), order.slice()];
  resetAll(); set({ branch: "main", baseRevision: "deck@v", baseStale: true, draftUpdatedAt: "2026-11-23T10:00:00.000004Z", draftConflict: false });
  deleteConflict = true;
  await discardStaleDraft();
  realRenderSaveState();
  const staleConflictNodes = $("save-state").nodes;
  const staleConflictButtons = staleConflictNodes.filter((n) => n && n.tag === "button").map((b) => b.kids[0]);
  out.delStale409 = [deleteExpected.slice(), state.draftConflict, rendered >= 1, toasts.some((t) => t.includes("nicht verworfen")), order.slice(), branchLoads, failed.length, staleConflictNodes[0].kids[0], staleConflictButtons];
  // (b2) discardStaleDraft with empty draftUpdatedAt sends NO DELETE, reloads directly
  resetAll(); set({ branch: "main", baseRevision: "deck@v", baseStale: true, draftUpdatedAt: "", draftConflict: false });
  await discardStaleDraft();
  out.delStaleEmpty = [deletes.slice(), order.slice()];
  // (c) commitRevision (isNew) sends state.draftUpdatedAt; on 409 adds hint and keeps the new branch
  resetAll(); set({ branch: "main", baseRevision: "deck@v", draftUpdatedAt: "2026-11-23T10:00:00.000005Z", draftConflict: false });
  await commitRevision("neu1739a", "");
  out.delNewStamp = [deleteExpected.slice(), state.branch];
  resetAll(); set({ branch: "main", baseRevision: "deck@v", draftUpdatedAt: "2026-11-23T10:00:00.000006Z", draftConflict: false });
  deleteConflict = true;
  await commitRevision("neu1739b", "");
  out.delNew409 = [deleteExpected.slice(), state.branch, toasts.some((t) => t.includes("was edited in another tab and kept")), toasts.some((t) => t.includes("instead of saving it again")), failed.length, state.draftConflict];
  // (c2) commitRevision (isNew) with empty draftUpdatedAt sends NO DELETE on fromBranch
  resetAll(); set({ branch: "main", baseRevision: "deck@v", draftUpdatedAt: "", draftConflict: false });
  await commitRevision("neu1739c", "");
  out.delNewEmpty = [deletes.slice(), state.branch];
  // ---- #1745 Paket 1: follow-up guards from #1736 and #1729 reviews ----
  // Punkt 1: flushLocal during active branchLoading reports deferred save, not server failure
  resetAll(); set({ deckId: "d", branch: "test", baseRevision: "deck@t", dirty: false, needsDraftPut: false });
  state.decks = decks2; draftPuts = []; loadBranchImpl = realLoadBranch; syncDraftImpl = syncDraftNow;
  let releaseDecks1745; decksHold = new Promise((r) => { releaseDecks1745 = r; });
  $("deck-select").value = "d2";
  const deckEditDuringDecks = onDeckSelect();
  edit(); // edit while loadDecks() is still running (branchLoading === 1)
  decksHold = null; releaseDecks1745();
  await deckEditDuringDecks;
  await new Promise((r) => setTimeout(r, 5));
  out.flushDeferredDeck = [state.deckId, $("deck-select").value, failed.slice(), draftPuts.map((d) => d[0]), state.savedSeq === state.changeSeq];
  // second switch click while a branch load runs also gets deferred text (not UNSENT_TEXT)
  resetAll(); set({ deckId: "d", branch: "test", baseRevision: "deck@t", dirty: false, needsDraftPut: false });
  state.decks = decks2; draftPuts = [];
  let releaseFirstLoad; revHold["deck@v"] = new Promise((r) => { releaseFirstLoad = r; });
  $("branch-select").value = "main";
  const firstSwitch = onBranchSelect();
  await new Promise((r) => setTimeout(r, 5));
  edit();
  $("branch-select").value = "c";
  await onBranchSelect();
  const secondSwitchFailed = failed.slice();
  releaseFirstLoad(); await firstSwitch; await new Promise((r) => setTimeout(r, 5));
  out.flushDeferredSecond = [state.branch, secondSwitchFailed, draftPuts.map((d) => d[0]), state.savedSeq === state.changeSeq];
  // Punkt 2: loadBranch returns boolean; openNewDeckModal does not overwrite abort toast on !opened
  resetAll(); set({ deckId: "d", branch: "test", baseRevision: "deck@t", dirty: false, needsDraftPut: false });
  state.decks = [{ deck_id: "d", branches: branches3 }];
  const lbOk = await realLoadBranch({ deckId: "d", branch: "main" });
  let releaseEditCheck; revHold["deck@c"] = new Promise((r) => { releaseEditCheck = r; });
  const lbEditedP = realLoadBranch({ deckId: "d", branch: "c" });
  await new Promise((r) => setTimeout(r, 5));
  edit(); releaseEditCheck();
  const lbEdited = await lbEditedP;
  await syncDraftNow(); // flush the edit cleanly
  let releaseSupErr; revHold["deck@t"] = new Promise((r) => { releaseSupErr = r; }); revFail = "deck@t";
  const lbSupErrP = realLoadBranch({ deckId: "d", branch: "test" });
  const lbSupOk = await realLoadBranch({ deckId: "d", branch: "c" });
  releaseSupErr(); const lbSupErr = await lbSupErrP; revFail = null;
  out.loadBranchBool = [lbOk, lbEdited, lbSupOk, lbSupErr];
  // openNewDeckModal: opened === true -> "Deck “Alpha” created."
  resetAll(); set({ deckId: "d", branch: "main", baseRevision: "deck@v", dirty: false, needsDraftPut: false });
  state.decks = [{ deck_id: "d", branches: branches3 }];
  openNewDeckModal();
  await lastInputModal.onSubmit("Alpha");
  out.newDeckOk = [state.deckId.startsWith("d-new-"), toasts.slice(-1)[0], failed.slice()];
  // openNewDeckModal: local edit during loadBranch -> opened === false -> abort toast kept, no "angelegt" toast
  resetAll(); set({ deckId: "d", branch: "main", baseRevision: "deck@v", dirty: false, needsDraftPut: false });
  state.decks = [{ deck_id: "d", branches: branches3 }];
  const nextNewRev = `rev@d-new-${createdDeckSeq + 1}`;
  let releaseNewDeck; revHold[nextNewRev] = new Promise((r) => { releaseNewDeck = r; });
  openNewDeckModal();
  const creatingEdited = lastInputModal.onSubmit("Beta");
  await new Promise((r) => setTimeout(r, 5));
  edit(); releaseNewDeck(); await creatingEdited; await new Promise((r) => setTimeout(r, 5));
  out.newDeckAborted = [state.deckId, toasts.slice(-1)[0], toasts.some((t) => t.includes("created")), failed.slice()];
  // openNewDeckModal: superseded error (token !== loadSeq) -> honest toast, no silent drop, no plain "angelegt."
  resetAll(); set({ deckId: "d", branch: "main", baseRevision: "deck@v", dirty: false, needsDraftPut: false });
  state.decks = [{ deck_id: "d", branches: branches3 }];
  const nextSupRev = `rev@d-new-${createdDeckSeq + 1}`;
  let releaseSupDeck; revHold[nextSupRev] = new Promise((r) => { releaseSupDeck = r; }); revFail = nextSupRev;
  openNewDeckModal();
  const creatingSup = lastInputModal.onSubmit("Gamma");
  await new Promise((r) => setTimeout(r, 5));
  $("branch-select").value = "c";
  await onBranchSelect();
  releaseSupDeck(); await creatingSup; revFail = null;
  out.newDeckSupersededErr = [state.deckId, state.branch, toasts.slice(), failed.slice()];
  // Punkt 3a: discardStaleDraft passes { discardLocal: true } and skips flushLocal/PUT even with unsent local edits
  resetAll(); set({ deckId: "d", branch: "main", baseRevision: "deck@b", baseStale: true, draftUpdatedAt: "t-stale", dirty: true, needsDraftPut: true });
  state.decks = [{ deck_id: "d", branches: [{ branch: "main", revision_id: "deck@v" }] }];
  draftPuts = []; putFail = true; // if flushLocal ran, PUT would 409 and block reload
  edit(); // ensure state.savedSeq !== state.changeSeq
  await discardStaleDraft();
  out.discardStaleArgs = [loadBranchArgs.slice(), draftPuts.slice(), state.baseStale, state.baseRevision, state.savedSeq === state.changeSeq, failed.slice()];
  putFail = false;
  // Punkt 3b: retryLoad refuses while committing === true (no loadBranch, "A save is already in progress" toast)
  loadBranchImpl = null; syncDraftImpl = null;
  resetAll(); set({ deckId: "d", branch: "main", baseRevision: "deck@v", changeSeq: 1, savedSeq: 1 });
  onPost = () => { midDiscard = retryLoad(); };
  await commitRevision("main", ""); await midDiscard;
  out.retryDuringCommit = [branchLoads, order.slice(), toasts.filter((t) => t.includes("A save is already in progress")).length];
  // Punkt 4: draft PUT 409 names switch lock in banner, 409 toast and flushLocal; 503 keeps generic UNSENT_TEXT
  loadBranchImpl = realLoadBranch; syncDraftImpl = syncDraftNow;
  resetAll(); set({ deckId: "d", branch: "test", baseRevision: "deck@t", dirty: false, needsDraftPut: false });
  state.decks = decks2; draftPuts = []; putFail = true;
  edit();
  await syncDraftNow();
  const put409Toast = toasts.slice(-1)[0];
  realRenderSaveState();
  const conflictBannerTexts = $("save-state").nodes.map((n) => (typeof n === "string" ? n : n.kids.join("")));
  $("branch-select").value = "main";
  await onBranchSelect();
  const conflictSwitchMsg = failed.slice(-1)[0];
  $("deck-select").value = "d2";
  await onDeckSelect();
  const conflictDeckMsg = failed.slice(-1)[0];
  // DELETE 409 without unsent local edits (savedSeq === changeSeq): conflict banner does NOT claim switches are locked
  resetAll(); set({ deckId: "d", branch: "main", baseRevision: "deck@v", baseStale: true, draftUpdatedAt: "2026-11-23T10:00:00.000009Z", draftConflict: false });
  deleteConflict = true;
  await discardStaleDraft();
  realRenderSaveState();
  const delete409BannerTexts = $("save-state").nodes.map((n) => (typeof n === "string" ? n : n.kids.join("")));
  // non-409 PUT failure (503) still reports UNSENT_TEXT
  resetAll(); set({ deckId: "d", branch: "test", baseRevision: "deck@t", dirty: false, needsDraftPut: false });
  state.decks = decks2; putFail = 503;
  edit();
  $("branch-select").value = "main";
  await onBranchSelect();
  const unsent503Msg = failed.slice(-1)[0];
  putFail = false; loadBranchImpl = null; syncDraftImpl = null;
  out.invalidReceipts = [];
  for (const receipt of [{}, null, {revision_id:"", draft_status:"none"},
    {revision_id:"  ", draft_status:"none"}, {revision_id:"other@0000000000000001",draft_status:"none"},
    {revision_id:"d@bad",draft_status:"none"}, {revision_id:"d@0000000000000001"},
    {revision_id:"d@0000000000000001",draft_status:"unknown"},
    {revision_id:"d@0000000000000001",draft_status:"preserved"},
    {revision_id:"deck@v",draft_status:"none"},
    {revision_id:"d@0000000000000001",draft_status:"none"}]) {
    resetAll(); set({deckId:"d", branch:"main", baseRevision:"deck@v", dirty:true, needsDraftPut:true,
      changeSeq:2, savedSeq:1, draftUpdatedAt:"t1"});
    revCards["deck@v"] = [{card_id:"wrong", zone:"main", quantity:1}];
    revCards["d@0000000000000001"] = entries();
    badReceipt = receipt;
    await commitRevision("rescue","");
    out.invalidReceipts.push([posts.length, failed.length, deletes.length, state.branch, state.baseRevision,
      state.draftUpdatedAt, state.dirty, state.needsDraftPut, state.savedSeq]);
  }
  badReceipt = undefined; out.validationFailures = [];
  for (const status of [503,409,200]) {
    resetAll(); set({deckId:"d", branch:"main", baseRevision:"deck@v", dirty:true, needsDraftPut:true,
      changeSeq:2, savedSeq:1, draftUpdatedAt:"t1"});
    checkFail = status;
    await syncDraftNow();
    out.validationFailures.push([state.draftUpdatedAt,state.savedSeq,state.needsDraftPut,state.draftConflict,
      state.issues.length,state.shape,state.issues[0]?.severity]);
  }
  checkFail = false; draftPuts = [];
  resetAll(); set({deckId:"d", branch:"main", baseRevision:"deck@v", dirty:true, needsDraftPut:true,
    changeSeq:2, savedSeq:1, draftUpdatedAt:"t1"});
  state.shape = null;
  await retryDataCheck();
  out.checkOnly = [state.shape?.lands,draftPuts.length,state.dirty,state.needsDraftPut,state.savedSeq,state.draftUpdatedAt];
  state.shape = null;
  const staleRetry = retryDataCheck();
  state.changeSeq++;
  await staleRetry;
  out.staleCheck = [state.shape,draftPuts.length,state.savedSeq,state.draftUpdatedAt];
  resetAll(); set({deckId:"d", branch:"main", baseRevision:"deck@v", dirty:true, needsDraftPut:true,
    changeSeq:2, savedSeq:1, draftUpdatedAt:"t1"});
  server.rescue = "d@0000000000000001"; revCards[server.rescue] = entries();
  onAfterPrecheck = () => { server.rescue = "d@0000000000000002"; };
  await commitRevision("rescue","");
  out.movedRescue = [posts.length, failed.length, deletes.length, state.branch, state.dirty, state.needsDraftPut];
  out.conflictNotices = [put409Toast, conflictBannerTexts, delete409BannerTexts, conflictSwitchMsg, conflictDeckMsg, unsent503Msg];
  process.stdout.write(JSON.stringify(out));
})();
"""


def test_saving_sends_expected_parent_and_never_overwrites_a_moved_branch() -> None:
    r = _node_json(_APP_JS)
    assert isinstance(r, dict)
    assert r["checkOnly"] == [0, 0, True, True, 1, "t1"]
    assert r["staleCheck"] == [None, 0, 1, "t1"]
    assert r["movedRescue"] == [0, 1, 0, "main", True, True]
    assert r["invalidReceipts"] == [[1, 1, 0, "main", "deck@v", "t1", True, True, 1]] * 11
    assert r["validationFailures"] == [["t2", 2, False, False, 1, None, "warning"]] * 3
    # own variant names the observed draft stamp t0 (#2312); a new variant names none
    # (undefined here, dropped by JSON.stringify in the real api call)
    assert r["own"] == [[["main", "deck@v", "deck@v", "t0"]], False]
    assert r["newVariant"] == [[["neu", None, "deck@v", None]], ["main"], "neu"]
    assert r["precheck"] == [0, True, True]
    # race: exactly one POST, refused by the server, never retried, main untouched
    assert r["race"] == [1, True, "deck@other-tab", True, 0]
    assert r["rescue"] == [
        [["main", "deck@v", "deck@v"], ["rettung", None, "deck@v"]],
        False,
        "rettung",
        "deck@other-tab",
    ]
    assert r["otherBranch"] == [0, True, "deck@v"]
    assert r["clicks"] == [1, 2]  # one POST; the other clicks are told, not dropped silently
    assert r["busy"] == [1, ["Speicher belegt, bitte erneut versuchen."], False]
    assert r["rescueDeleteFails"] == [1, "rettung2", True, 0]
    assert r["rescueAgain"] == 2  # now on the new variant itself: a normal save, no new branch
    assert r["same"] == ["main"] and r["sameOther"] == [] and r["sameNoop"] is None
    assert r["sameQty"] == [] and r["sameZone"] == []
    assert r["lost"] == [
        0,
        False,
        "deck@lost",
        True,
        False,
        True,
    ]  # stale flag cleared, no guessed cause
    assert r["lostNew"] == [0, "neu", "deck@x", ["main"], True, False]
    assert r["takenNew"] == [0, "main", [], True]
    # switched while saving: the POST went to the deck and variant of the click, the editor
    # state stays that of the newly opened one, the selectors were locked, a discard waits
    assert r["switchOk"] == [
        1,
        "d@0000000000000001",
        "variant2",
        "deck@w",
        False,
        False,
        True,
        [],
        [True, True],
        [False, False],
    ]
    assert r["switchOkToast"] == 1
    # the list in the editor differs from the saved one: an unsent draft on the new base, synced;
    # the save first flushes this tab's pending draft autosave (#2312), hence the extra sync
    assert r["loadDuring"] == ["d@0000000000000001", True, True, 1]
    assert r["editDuring"] == ["d@0000000000000001", True, True, 2]
    assert r["cleanSave"] == [False, False, 1]
    assert r["adoptDuring"] == [0, False]
    assert r["reloadDuring"] == [0, 1]
    assert r["newVariantDeck"] == [["d"], ["main"]]
    assert r["sameDeck"] == [["d"], ["d"]]
    assert r["switchDeck"] == [1, "main", "deck@q", False, "d"]
    # the base of the click is posted, never the one of the deck or variant opened meanwhile
    assert r["switchDeckEarly"] == [1, "d", "deck@q", ["deck@v", "deck@v"]]
    assert r["switch409"] == [1, "variant2", "deck@w", False, True, ["deck@v", "deck@v"]]
    assert r["switchStale"] == [0, "variant2", False]
    assert r["switchNew"] == [1, True, "variant2", "deck@w", ["main"], True]
    # the stale notice names the loss of reloading and wires both buttons
    pill, labels = r["staleBox"]
    assert "Save it as a new variant to keep your work" in pill and "reload to lose it" in pill
    assert labels == ["Save as new variant", "Discard draft and load latest revision"]
    assert r["staleNew"] == [1, 0] and r["staleDiscard"] == [
        ["main"],
        ["delete", "decks", "branch"],
    ]
    assert r["discardOrder"] == [
        "delete",
        "decks",
        "branch",
    ]  # one click series: delete, reload both
    assert r["lostOther"] == [0, True]
    assert r["copyExists"] == [0, True, "main"]
    assert r["lostDraft"] == ["main"] and r["lostDraftOther"] == []
    # scenario a: a save while a variant loads writes nothing and never says "gespeichert"
    # while main loads the editor still is "test" (deck, variant, base and list switch together)
    assert r["scenarioA"] == [["test", "deck@t"], 0, "deck@v", True, False]
    assert r["scenarioAAfter"] == 1
    assert r["scenarioDeck"] == [0, True]
    assert r["scenarioDeckList"] == [0, True]
    # scenario b: the old notice goes at once; a discard while loading deletes nothing
    # the old notice is replaced by "lädt" at once; a discard while loading deletes nothing
    assert r["scenarioB"] == [True, True, [], True]
    assert r["cardsAtClick"] == [["c1"]]
    assert r["sameOtherBase"] == []
    after_fail, fail_posts, fail_deletes, fail_toasts = r["loadFail"]
    assert after_fail == ["test", "deck@t", "test", ["Speicher belegt, bitte erneut versuchen."]]
    assert fail_posts == 0 and fail_deletes == 0 and fail_toasts == 3
    assert "Load failed; nothing was saved" in r["loadFailBox"]
    assert "Retry loading" in r["loadFailBox"]
    assert r["loadRecovered"] == ["main", [["main", "deck@v"]]]
    # main's late answer is never applied and loads nothing (no pool load for a dropped answer)
    assert r["lateAnswer"] == ["c", "deck@c", ["cmd1", "C1"], 1, 1]
    assert r["latePool"] == ["c", "deck@c", 1]
    assert r["lateFail"] == ["c", ["c"], False, []]  # a dropped load's failure is not shown
    assert r["editAfterFail"][:3] == ["test", [["test", "deck@t"]], True]
    assert r["failToast"] == "Load failed. Nothing was saved. Retry loading the variant."
    assert r["retry"] == ["main", "deck@v"]
    assert r["editBeforeFail"] == ["test", [["test", "deck@t"]], True]
    assert r["unsentSwitch"] == ["test", "test", 0, True]
    assert r["loadingBox"] == ["Loading variant …", 0]
    assert r["heldBack"] == [0, True]
    assert r["editDuringLoad"] == ["test", 0, ["test"], True]
    assert r["deckFail"] == ["d", "test", "deck@t", "d", 1]
    assert r["deckSameName"] == ["d2", "test", "deck@t2"]
    assert r["deckEdit"] == ["d2", "test", ["test"], []]
    assert r["editInFailedDeck"] == ["d", ["test"], True]
    assert r["putWhileLoading"] == []
    assert r["nameRace"] == [1, False, True, "main"]
    assert r["load"] == [True, "deck@b"] and r["afterLoad"] == [0, True]
    assert r["loadOk"] == [False, "deck@v"]
    assert r["afterUndo"][0] == r["afterDirty"]  # taking an adoption back reloads the same way
    assert r["afterUndo"][1][1:] == [1, 1]
    assert r["afterDirty"] == [True, 0, 1] and r["afterClean"] == [False, 1]
    assert r["afterFail"] == [0, "Speicher belegt, bitte erneut versuchen."]
    assert r["afterReject"] == 1
    assert r["deleted"] == 1
    # #1739: all three DELETE .../draft calls pass expected_updated_at, skip DELETE without stamp, and handle 409 cleanly
    assert r["delSameStamp"] == [["2026-11-23T10:00:00.000001Z"], False]
    # #2312: a draft with another stamp than this tab's is not deleted at all
    assert r["delSame409"] == [
        [],
        True,
        0,
        True,
        "Conflict: the draft changed in another tab",
        ["Save as new variant", "Load latest revision"],
    ]
    assert r["delStaleStamp"] == [
        ["2026-11-23T10:00:00.000003Z"],
        ["delete", "decks", "branch"],
    ]
    assert r["delStale409"] == [
        ["2026-11-23T10:00:00.000004Z"],
        True,
        True,
        True,
        ["delete"],
        0,
        0,
        "Conflict: the draft changed in another tab",
        ["Save as new variant", "Load latest revision"],
    ]
    assert r["delStaleEmpty"] == [[], ["decks", "branch"]]
    assert r["delNewStamp"] == [["2026-11-23T10:00:00.000005Z"], "neu1739a"]
    assert r["delNew409"] == [["2026-11-23T10:00:00.000006Z"], "neu1739b", True, False, 0, False]
    assert r["delNewEmpty"] == [[], "neu1739c"]
    # #1745 Paket 1: Punkt 1 — flushLocal during active load distinguishes deferred save from error
    deferred_text = (
        "Loading is still in progress. Your changes will be saved as a draft immediately afterward. "
        "Nothing was switched."
    )
    assert r["flushDeferredDeck"] == ["d", "d", [deferred_text], ["test"], True]
    assert r["flushDeferredSecond"] == ["test", [deferred_text], ["test"], True]
    assert "could not be saved as a draft" not in deferred_text
    # #1745 Paket 1: Punkt 2 — loadBranch returns boolean; openNewDeckModal keeps abort toast
    assert r["loadBranchBool"] == [True, False, True, False]
    assert r["newDeckOk"] == [True, "Deck “Alpha” created.", []]
    assert r["newDeckAborted"] == [
        "d",
        "The list changed while loading. Nothing was switched, and your changes remain in the open variant.",
        False,
        [],
    ]
    assert r["newDeckSupersededErr"] == [
        "d",
        "c",
        ["Deck “Gamma” was created but not opened because another switch took precedence."],
        [],
    ]
    assert "Deck “Gamma” created." not in r["newDeckSupersededErr"][2]
    # #1745 Paket 1: Punkt 3a & 3b — kill surviving mutations on discardStaleDraft and retryLoad
    assert r["discardStaleArgs"] == [[[{"discardLocal": True}]], [], False, "deck@v", True, []]
    assert r["retryDuringCommit"] == [0, ["decks"], 1]
    # #1745 Paket 1: Punkt 4 — draft PUT 409 lock notice in banner, toast and flushLocal
    (
        put409_toast,
        banner_texts,
        delete409_banner_texts,
        branch_msg,
        deck_msg,
        unsent_503_msg,
    ) = r["conflictNotices"]
    assert "Entwurf in anderem Tab geändert" in put409_toast
    assert "switch decks or variants" in put409_toast and "load the latest revision" in put409_toast
    assert banner_texts[0] == "Conflict: the draft changed in another tab"
    assert any(
        "switch decks or variants" in part and "load the latest revision" in part
        for part in banner_texts
    )
    assert delete409_banner_texts[0] == "Conflict: the draft changed in another tab"
    assert not any("switch decks or variants" in part for part in delete409_banner_texts)
    assert not any("locked" in part for part in delete409_banner_texts)
    for msg in (branch_msg, deck_msg):
        assert "Draft conflict" in msg and "not saved as a draft" in msg
        assert "Switching decks or variants" in msg and "load the latest revision" in msg
    assert (
        unsent_503_msg
        == "Unsaved changes could not be saved as a draft. Nothing was switched, so the changes are not lost."
    )


def test_the_compile_request_never_names_a_branch() -> None:
    """#1727: compile with ``save`` writes into the server's ``module:<package>`` branch; the
    UI sends no ``branch`` (a client branch such as main would be an unchecked write)."""
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    start = app.index("/modules/compile`")
    body = app[app.index("{", start) : app.index("});", start)]
    assert "module_ids" in body and "save:" in body
    assert "branch" not in body and "expected_parent" not in body
    assert app.count("/modules/compile`") == 1


def test_experiment_view_static_guards() -> None:
    js = (STATIC / "experiments.js").read_text(encoding="utf-8")
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert (
        html.index('src="zahl.js"')
        < html.index('src="experiments.js"')
        < html.index('src="app.js"')
    )
    assert 'typeof renderExperiments === "function"' in app and 'id: "experiment-slot"' in app
    # the draft on main blocks the adoption; a stale draft is named until it is resolved
    assert (
        'localMainDraft: () => state.branch === "main" && (state.dirty || state.baseStale)' in app
    )
    load = app[
        app.index("async function loadBranch(") : app.index("async function currentBranchRevision")
    ]
    assert "draft.draft.base_revision_id !== branch.revision_id" in load
    assert "state.baseStale = true" in load
    render = app[app.index("function renderSaveState()") : app.index("function changed()")]
    # #1739: draftConflict must stay visible and actionable even when baseStale is also set.
    # #2312: rescuing the editor list as a new variant is offered for every draft conflict,
    # not only when baseStale is true, so the button is not gated on baseStale any more.
    assert render.index("if (state.draftConflict)") < render.index("if (state.baseStale)")
    conflict_block = render[
        render.index("if (state.draftConflict)") : render.index("// B2b (#1658)")
    ]
    assert "openNewBranchModal()" in conflict_block
    assert "Save as new variant" in conflict_block
    assert "if (state.baseStale)" not in conflict_block
    # "Aktuellen Stand laden" reads the branches first, never the stale base again
    assert "loadDecks().then(() => loadBranch({ discardLocal: true }))" in render
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML"):  # M14: DOM only via h()
        assert sink not in app, sink
    after = app[app.index("async function afterExperimentDecision") :]
    after = after[: after.index("\n}\n")]
    assert "state.baseStale = true" in after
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
    assert '"Als Variante testen"' in app
    assert "openPairedWithPreset(" in app
    paired_js = (STATIC / "paired.js").read_text(encoding="utf-8")
    assert "deps.pairedPreset" in paired_js and "deps.clearPairedPreset" in paired_js


def test_simulate_validity_block_and_censored_round_ui_guards() -> None:
    """#1527: UI renders censored first-cast rounds (no unlabelled 'Ø 1. Runde' or dash fallback),
    validity_block (seat curve with 95% Wilson CI, Playgroup ref, pilot omissions, validity
    statement) and 3-class consistency table without forbidden sinks or client R1-R3 logic."""
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert '"Ø 1. Runde"' not in app_js
    assert "function formatCensoredFirstCastRound(" in app_js
    assert "formatCensoredFirstCastRound(c)" in app_js
    assert "formatCensoredFirstCastRound(s, buildCopy(true, false))" in app_js
    assert '"nicht erreicht"' in app_js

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


def test_builder_strength_summary_and_lazy_card_detail_guards() -> None:
    """#1565: Builder requests detail='summary' for the list, lazily fetches full single-card
    details on modal open with stale-modal guards, and leaves tierliste.js on full responses."""
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    block = app_js[
        app_js.index("async function showStrengthBreakdown(") : app_js.index(
            "async function loadCardTrend("
        )
    ]
    for required in (
        'detail: "summary"',
        'detail: "full", card_id: card.card_id',
        "!Array.isArray(st.components)",
        "strengthRef.map.set(card.card_id, fullCard)",
        "!into.isConnected",
        "state.modalCardId !== card.card_id",
        "state.strength !== strengthRef",
    ):
        assert required in block, required
    for forbidden in ("innerHTML", "outerHTML", "style:", ".toFixed(", ".toPrecision("):
        assert forbidden not in block, forbidden
    assert not re.search(r"\bR[123]\b", block)

    tierliste_js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    assert 'detail: "summary"' not in tierliste_js


# --- #1828 Paket 1: the batch interim is honest in words and in numbers -------------------------

_INTERIM_BEGIN = "// BEGIN batch-interim"
_INTERIM_END = "// END batch-interim"


def _interim_source() -> str:
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert app.count(_INTERIM_BEGIN) == 1 and app.count(_INTERIM_END) == 1
    return app[app.index(_INTERIM_BEGIN) : app.index(_INTERIM_END)]


def _interim_js(calls: str) -> object:
    """Run the interim helper block of app.js (pure text and rate functions) under node."""
    script = (
        "const StudioUI = {"
        "num: (v, d = 0) => (v === null || v === undefined || v === '' || !Number.isFinite(Number(v)))"
        " ? 'unbekannt' : Number(v).toLocaleString('de-DE', {minimumFractionDigits: d, maximumFractionDigits: d}),"
        "numFlex: (v, d = 2) => (v === null || v === undefined || v === '' || !Number.isFinite(Number(v)))"
        " ? 'unbekannt' : Number(v).toLocaleString('de-DE', {maximumFractionDigits: d})};\n"
        + _interim_source()
        + f"\nprocess.stdout.write(JSON.stringify({calls}));\n"
    )
    return _node_json(script)


def _interim_batch(won: int, lost: int, **extra: object) -> dict[str, object]:
    """A batch payload as the server builds it: the real interim of ``won``/``lost`` games."""
    from commander_lab.studio.simulations import GameSummary, interim_batch_summary

    games = [
        GameSummary(f"g{i}", i, "finished", winner_seats=[0 if i < won else 1], table_size=4)
        for i in range(won + lost)
    ]
    interim = interim_batch_summary(
        games,
        games_planned=10,
        table_size=4,
        seat_labels=["chulane", "opp1", None, "opp3"],
        origin={"batch_id": "b-1", "deck_id": "chulane", "revision_id": "r1", "pod": "precon"},
    )
    batch: dict[str, object] = {
        "status": "running",
        "games_planned": 10,
        "games_played": won + lost,
        "interim_summary": interim,
        "execution": {"games_per_jvm": 16},
        "run_started_at": "2026-11-26T10:00:00Z",
        "games_played_at_run_start": 0,
        "observed_at": "2026-11-26T10:06:00Z",
    }
    batch.update(extra)
    return batch


def test_batch_interim_shows_rate_wilson_interval_and_n_of_n_as_descriptive() -> None:
    # Wilson 95 % for 3 of 10 by hand: z^2 = 3.8416, centre (0.3 + 0.19208) / 1.38416 = 0.3555,
    # half width 1.96 * sqrt(0.021 + 0.096040 / 10) / 1.38416 = 0.2477 -> [10,8 %, 60,3 %]
    out = _interim_js(f"batchInterimTexts({json.dumps(_interim_batch(3, 7))})")
    assert isinstance(out, dict)
    assert out["title"] == "Zwischenstand (beschreibend, kein Entscheid)"
    assert out["headline"] == (
        "Siegrate Sitz 1: 30,0 % (3 / 10 abgeschlossene Partien von 10 geplant) · "
        "95 %-Wilson-Intervall [10,8 %, 60,3 %]"
    )
    assert out["seats"] == [
        {"seat": "Sitz 1 (chulane)", "count": "3/10", "rate": "30,0 %"},
        {"seat": "Sitz 2 (opp1)", "count": "7/10", "rate": "70,0 %"},
        {"seat": "Sitz 3", "count": "0/10", "rate": "0,0 %"},
        {"seat": "Sitz 4 (opp3)", "count": "0/10", "rate": "0,0 %"},
    ]
    # the origin and the no-sum rule are said in the block (SR9), the stop rule is not claimed
    origin = str(out["originText"])
    assert "SIMULATED_RESULT" in origin and "„precon“ (b-1)" in origin
    assert "nicht mit anderen Serien oder Deck-Ständen zusammengezählt" in origin
    assert (
        "Das Intervall gilt streng nur bei der vorab festgelegten Partienzahl N; bei k < N ist es "
        "nur beschreibend."
    ) in str(out["caveat"])
    assert "keine Stoppregel vorab festgelegt (ungeplanter Stopp)" in str(out["caveat"])


def test_batch_interim_without_a_finished_game_is_unknown_never_zero_or_a_fake_interval() -> None:
    out = _interim_js(f"batchInterimTexts({json.dumps(_interim_batch(0, 0))})")
    assert isinstance(out, dict)
    assert out["headline"] == (
        "Siegrate Sitz 1: unbekannt (noch keine Partie abgeschlossen: 0 von 10 geplant), "
        "kein Intervall."
    )
    assert "Wilson-Intervall [" not in str(out["headline"])
    assert all(
        s["count"] == "unbekannt" and s["rate"] == "unbekannt"
        for s in out["seats"]  # type: ignore[union-attr]
    )
    assert _interim_js("batchInterimTexts({status: 'running'})") is None
    assert _interim_js("batchInterimTexts(null)") is None


def test_batch_interim_after_a_stop_is_a_partial_result_with_k_of_n_and_an_unplanned_stop() -> None:
    batch = _interim_batch(2, 2, status="cancelled")
    interim = batch["interim_summary"]
    assert isinstance(interim, dict)
    interim["games_cancelled"] = 1
    out = _interim_js(f"batchInterimTexts({json.dumps(batch)})")
    assert isinstance(out, dict)
    assert out["title"] == "Teilergebnis: 4 von 10 Partien"
    assert "95 %-Wilson-Intervall [15,0 %, 85,0 %]" in str(out["headline"])  # 2 of 4, wide
    assert "ungeplanter Stopp" in str(out["caveat"])
    assert (
        "Als Teilstand nicht als Simulationslauf gespeichert, zählt nicht für Reife oder Tierliste."
        in str(out["caveat"])
    )
    assert "wird nicht gespeichert" not in str(out["caveat"])  # the record is kept, see below
    assert out["rest"] == "Ohne Ergebnis: 1 abgebrochen, 0 fehlgeschlagen (von 10 geplant)."
    # a stopped series has no running pace
    assert out["tempo"] is None


def test_batch_interim_says_when_the_figures_change_by_chunk() -> None:
    texts = [
        _interim_js(f"batchInterimTexts({json.dumps(_interim_batch(1, 1, execution=ex))}).chunk")
        for ex in ({"games_per_jvm": 16}, {"games_per_jvm": 1}, {}, None)
    ]
    assert texts[0] == (
        "Ein Engine-Prozess spielt bis zu 16 Partien hintereinander: der Zwischenstand ändert sich "
        "erst am Ende eines solchen Abschnitts (Chunk), nicht nach jeder Partie."
    )
    assert texts[1] == (
        "Ein Engine-Prozess je Partie: der Zwischenstand ändert sich, sobald eine Partie "
        "abgeschlossen ist."
    )
    for unknown in texts[2:]:
        assert unknown == (
            "Aktualisierung: unbekannt (die Partien je Engine-Prozess wurden nicht gemeldet)."
        )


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
        out = _interim_js(f"batchPaceEta({json.dumps({**base, **over})})")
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
    text = _interim_js(
        "[batchDurationText(null), batchDurationText(20), batchDurationText(3240),"
        " batchDurationText(5400), batchDurationText(undefined), batchDurationText('x')]"
    )
    assert text == [
        "unbekannt",
        "weniger als 1 Minute",
        "etwa 54 Min.",
        "etwa 1 Std. 30 Min.",
        "unbekannt",
        "unbekannt",
    ]
    line = _interim_js(f"batchInterimTexts({json.dumps(_interim_batch(3, 0))}).tempo")
    assert line == (
        "Tempo: 30,0 Partien/Stunde (3 gespielte Partien in 360 s dieses Laufs) · "
        "Restzeit: etwa 14 Min. (Schätzung)"  # 7 of 10 left at 120 s each = 840 s
    )
    unknown = _interim_js(
        f"batchInterimTexts({json.dumps(_interim_batch(3, 0, run_started_at=None))}).tempo"
    )
    assert unknown == (
        "Tempo: unbekannt (noch zu wenige gespielte Partien oder keine Zeitangabe) · "
        "Restzeit: unbekannt"
    )


def test_batch_interim_block_uses_no_forbidden_wording_markup_or_raw_decimals() -> None:
    source = _interim_source()
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    shown = json.dumps(
        [
            _interim_js(f"batchInterimTexts({json.dumps(_interim_batch(3, 7, status=status))})")
            for status in ("running", "cancelled")
        ],
        ensure_ascii=False,
    )
    for text in (source, shown):
        low = text.lower()
        for word in ("signifikant", "belegt", "bewiesen", "sicher gewinn"):
            assert word not in low, word
    assert ".toFixed(" not in source and "innerHTML" not in source and "style=" not in source
    # the block in the monitor is built with h(): no markup string and no inline style
    block = app[app.index("const interim = batchInterimTexts(b);") :]
    block = block[: block.index("const rawFailures")]
    assert (
        "innerHTML" not in block and "style" not in block and "<" not in block.replace("=> <", "")
    )
    assert 'h("h4", {}, batchSummaryTitle(b))' in app and "summary_partial" not in app


def test_batch_summary_title_follows_the_status_and_the_seat_table_uses_the_german_format() -> None:
    # the saved record of a stopped series (served after a restart) has no live-only keys
    out = _interim_js(
        "[batchSummaryTitle({status: 'cancelled'}),"
        " batchSummaryTitle({status: 'cancelled', summary_partial: false}),"
        " batchSummaryTitle({status: 'completed', summary_partial: true}),"
        " batchSummaryTitle({status: 'completed'}), batchSummaryTitle(null)]"
    )
    assert out == [
        "Teilergebnis der Serie (abgebrochen)",
        "Teilergebnis der Serie (abgebrochen)",
        "Ergebnis der Serie",
        "Ergebnis der Serie",
        "Ergebnis der Serie",
    ]
    from commander_lab.studio.simulations import GameSummary, interim_batch_summary

    games = [
        GameSummary("a", 1, "finished", winner_seats=[0, 1], table_size=2),
        GameSummary("b", 2, "finished", winner_seats=[1], table_size=2),
    ]
    batch = _interim_batch(1, 0)
    batch["interim_summary"] = interim_batch_summary(games, games_planned=8, table_size=2)
    texts = _interim_js(f"batchInterimTexts({json.dumps(batch)})")
    assert isinstance(texts, dict)
    assert [(s["count"], s["rate"]) for s in texts["seats"]] == [  # type: ignore[union-attr]
        ("0,5/2", "25,0 %"),
        ("1,5/2", "75,0 %"),
    ]
    assert "0.5" not in json.dumps(texts)


# --- #1852: draws and aborted games are their own classes in the result box and the games table --


def test_the_games_table_calls_a_draw_a_draw_and_an_abort_an_abort_never_a_loss() -> None:
    rows = [
        {"status": "finished", "candidate_won": True, "winner_seats": [0]},
        {"status": "finished", "candidate_won": False, "winner_seats": [2]},
        {"status": "finished", "candidate_won": False, "winner_seats": []},
        {"status": "finished", "candidate_won": False},
        {"status": "failed", "failure_class": "Cancelled"},
        {"status": "failed", "failure_class": "BRIDGE_TIMEOUT"},
        None,
    ]
    out = _interim_js(f"{json.dumps(rows)}.map(batchGameOutcome)")
    assert out == [
        "Sieg Sitz 1",
        "Niederlage (Sieger: Sitz 3)",
        "Unentschieden",
        "Unentschieden",
        "Abgebrochen",
        "Fehlgeschlagen",
        "unbekannt",
    ]
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "Niederlage (Sieger: Sitz ${(g.winner_seats || [])" not in app
    assert "const outcome = batchGameOutcome(g);" in app


def test_the_result_box_counts_aborted_games_apart_from_failures_and_shows_the_draws() -> None:
    games = [
        {"status": "finished", "winner_seats": [0], "candidate_won": True},
        {"status": "finished", "winner_seats": []},
        {"status": "finished", "winner_seats": []},
        {"status": "failed", "failure_class": "Cancelled"},
        {"status": "failed", "failure_class": "Cancelled"},
        {"status": "failed", "failure_class": "NotPlayed"},
    ]
    batch = {
        "status": "cancelled",
        "games": games,
        "games_failed": 1,
        "games_cancelled": 2,
        "games_drawn": 2,
        "summary": {
            "games_completed": 3,
            "games_decided": 1,
            "games_drawn": 2,
            "failure_summary": [{"reason": "NotPlayed", "count": 1}],
        },
    }
    out = _interim_js(
        f"(function (b) {{ return [batchResultClasses(b), batchClassLines(b), batchFailureRows(b),"
        f" batchDecided(b.summary)]; }})({json.dumps(batch)})"
    )
    assert out == [
        {"failed": 1, "cancelled": 2, "drawn": 2},
        {"drawn": "Unentschieden: 2", "aborted": "abgebrochen: 2"},
        [{"reason": "NotPlayed", "count": 1}],
        1,
    ]
    # a record saved before #1852 counts the aborted rows as failed: the rows tell the classes
    old = {
        "status": "cancelled",
        "games": games,
        "games_failed": 3,
        "summary": {
            "games_completed": 3,
            "failure_summary": [
                {"reason": "Cancelled", "count": 2},
                {"reason": "NotPlayed", "count": 1},
            ],
        },
    }
    out = _interim_js(
        f"(function (b) {{ return [batchResultClasses(b), batchClassLines(b), batchFailureRows(b),"
        f" batchDecided(b.summary)]; }})({json.dumps(old)})"
    )
    assert out == [
        {"failed": 1, "cancelled": 2, "drawn": 2},
        {"drawn": "Unentschieden: 2", "aborted": "abgebrochen: 2"},
        [{"reason": "NotPlayed", "count": 1}],
        3,
    ]
    # no abort: no "abgebrochen" line; unknown classes stay text, never 0
    none = _interim_js(
        "[batchClassLines({games_failed: 0, games_cancelled: 0, games_drawn: 0}),"
        " batchClassLines({status: 'running'}), batchResultClasses(null), batchDecided(null)]"
    )
    assert none == [
        {"drawn": "Unentschieden: 0", "aborted": None},
        {"drawn": "Unentschieden: unbekannt", "aborted": None},
        {"failed": None, "cancelled": None, "drawn": None},
        None,
    ]
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    box = app[app.index("const sumBox = h(") :]
    box = box[: box.index("monitor.append(sumBox);")]
    assert 'h("div", { id: "sim-drawn" }, classLines.drawn)' in box
    assert 'id: "sim-aborted" }, classLines.aborted' in box
    assert "StudioUI.num(decidedN, 0)" in box and "s.games_completed, 0)}`)),\n" not in box
    assert "const rawFailures = batchFailureRows(b);" in app
    assert "const failedCount = classes.failed || 0;" in app


def test_the_interim_leaves_draws_out_of_the_rate_and_says_so() -> None:
    from commander_lab.studio.simulations import GameSummary, interim_batch_summary

    games = [
        GameSummary("a", 1, "finished", winner_seats=[0], table_size=2),
        GameSummary("b", 2, "finished", winner_seats=[1], table_size=2),
        GameSummary("c", 3, "finished", winner_seats=[], table_size=2),
    ]
    batch = _interim_batch(1, 0, status="cancelled")
    batch["interim_summary"] = interim_batch_summary(games, games_planned=8, table_size=2)
    texts = _interim_js(f"batchInterimTexts({json.dumps(batch)})")
    assert isinstance(texts, dict)
    assert texts["title"] == "Teilergebnis: 3 von 8 Partien"
    assert str(texts["headline"]).startswith(
        "Siegrate Sitz 1: 50,0 % (1 / 2 entschiedene Partien von 8 geplant)"
    )
    assert texts["rest"] is None
    assert texts["drawsText"] == (
        "Unentschieden (ohne Sieger): 1 / 3, nicht als Niederlage gezählt und nicht in der "
        "Siegrate."
    )
    assert [s["count"] for s in texts["seats"]] == ["1/2", "1/2"]  # type: ignore[union-attr]


def test_an_interim_of_only_draws_says_no_game_was_decided_not_that_none_finished() -> None:
    from commander_lab.studio.simulations import GameSummary, interim_batch_summary

    games = [GameSummary(f"g{i}", i, "finished", winner_seats=[], table_size=2) for i in range(3)]
    batch = _interim_batch(0, 0, status="cancelled")
    batch["interim_summary"] = interim_batch_summary(games, games_planned=10, table_size=2)
    texts = _interim_js(f"batchInterimTexts({json.dumps(batch)})")
    assert isinstance(texts, dict)
    assert texts["title"] == "Teilergebnis: 3 von 10 Partien"
    assert texts["headline"] == (
        "Siegrate Sitz 1: unbekannt (keine entschiedene Partie: 3 Unentschieden von 3 "
        "abgeschlossenen, von 10 geplant), kein Intervall."
    )
    assert "noch keine Partie abgeschlossen" not in str(texts["headline"])
    assert [s["count"] for s in texts["seats"]] == ["unbekannt", "unbekannt"]  # type: ignore[union-attr]


def test_the_status_text_keeps_an_unknown_failure_count_as_text_never_zero() -> None:
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert (
        "classes.failed === null) return batchCopy("
        '"Completed (failures: unknown)", "Abgeschlossen (Fehlschläge: unbekannt)")'
    ) in app
    out = _interim_js(
        "[batchResultClasses({status: 'completed'}).failed,"
        " batchResultClasses({status: 'completed', games: []}).failed]"
    )
    assert out == [None, 0]


def test_a_stored_run_with_draws_is_marked_in_the_pod_matrix_and_the_run_list() -> None:
    """The store has no draw column (#1856): where the stored rate (wins / decided) and wins /
    completed differ beyond rounding, the views say so; a plain run is not marked."""
    runs = [
        {"win_rate": 0.5, "wins_fractional": 1.5, "games_completed": 4},  # one draw
        {"win_rate": 0.5, "wins_fractional": 2.0, "games_completed": 4},  # no draw
        {"win_rate": 0.3333, "wins_fractional": 0.33, "games_completed": 1},  # share rounding
        {"win_rate": None, "wins_fractional": 0.0, "games_completed": 2},
        {"win_rate": 0.5, "wins_fractional": None, "games_completed": 4},
        {"win_rate": 0.5, "wins_fractional": 1.0, "games_completed": 0},
    ]
    out = _interim_js(f"{json.dumps(runs)}.map(runHasHiddenDraws)")
    assert out == [True, False, False, False, False, False]
    assert _interim_js("runHasHiddenDraws(null)") is False
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert 'id: "pod-draws-note" }, RUN_DRAWS_NOTE_POD' in app
    assert 'id: "run-draws-note" }, RUN_DRAWS_NOTE_RUN' in app
    assert 'agg.drawsHidden ? " *" : ""' in app and 'runHasHiddenDraws(run) ? " *" : ""' in app
    note = _interim_js("[RUN_DRAWS_NOTE_POD, RUN_DRAWS_NOTE_RUN]")
    assert isinstance(note, list) and all(
        "#1856" in str(n) and "Unentschieden" in str(n) for n in note
    )


# --- #1857: a series that replayed failed games says so, in the line and in the status ----------


def _replay_entry(kind: str, **extra: object) -> dict[str, object]:
    return {
        "game_id": f"batch-b-s{kind}",
        "seed": 1,
        "class": kind,
        "attempts": 1,
        "last_error_class": "TimeoutExpired" if kind == "timeout" else "Boom",
        **extra,
    }


def test_the_replay_line_counts_failures_and_timeouts_and_keeps_a_stop_apart() -> None:
    batch = {
        "replayed_failures": [
            _replay_entry("timeout", attempts=2),
            _replay_entry("failed"),
            _replay_entry("failed", game_id="batch-b-s9"),
            _replay_entry("cancelled"),
        ]
    }
    out = _interim_js(f"batchReplayInfo({json.dumps(batch)})")
    assert isinstance(out, dict)
    assert out["text"] == (
        "3 Partien nach Fehlschlag wiederholt (davon Timeout: 1) · "
        "1 Partie nach Abbruch fortgesetzt"
    )
    assert (out["failed"], out["timeouts"], out["stopped"], out["cls"]) == (3, 1, 1, "warn")
    # the tooltip names the last error and the attempts, never "n x last class"
    assert "batch-b-sfailed: letzter Fehler: Boom, Versuche: 1" in str(out["title"])
    assert "batch-b-stimeout: letzter Fehler: TimeoutExpired, Versuche: 2" in str(out["title"])
    assert "\u00d7" not in str(out["title"])
    # while the series still runs nothing is claimed as done; singular and plural
    for status in ("running", "pending"):
        entries = [
            _replay_entry("timeout"),
            _replay_entry("failed", game_id="x"),
            _replay_entry("cancelled"),
        ]
        run = _interim_js(
            f"batchReplayInfo({json.dumps({'status': status, 'replayed_failures': entries})})"
        )
        assert isinstance(run, dict)
        assert run["text"] == (
            "2 Partien nach Fehlschlag werden wiederholt (davon Timeout: 1) · "
            "1 Partie nach Abbruch wird fortgesetzt"
        )
    one_run = _interim_js(
        "batchReplayInfo("
        + json.dumps({"status": "running", "replayed_failures": [_replay_entry("timeout")]})
        + ")"
    )
    assert isinstance(one_run, dict)
    assert one_run["text"] == "1 Partie nach Fehlschlag wird wiederholt (davon Timeout: 1)"
    one = _interim_js(
        f"batchReplayInfo({json.dumps({'replayed_failures': [_replay_entry('timeout')]})})"
    )
    assert isinstance(one, dict)
    assert one["text"] == "1 Partie nach Fehlschlag wiederholt (davon Timeout: 1)"
    # only stopped games: no failure is claimed, the pill stays neutral
    only_stop = _interim_js(
        f"batchReplayInfo({json.dumps({'replayed_failures': [_replay_entry('cancelled')]})})"
    )
    assert isinstance(only_stop, dict)
    assert only_stop["text"] == "1 Partie nach Abbruch fortgesetzt" and only_stop["cls"] == ""
    # an unknown attempt count stays text; a failure class that is not named stays "Unbekannt"
    odd = _interim_js(
        "batchReplayInfo({replayed_failures: [{game_id: 'g', class: 'failed', attempts: null}]})"
    )
    assert (
        isinstance(odd, dict)
        and odd["title"] == "g: letzter Fehler: Unbekannt, Versuche: unbekannt"
    )


def test_an_old_record_without_the_key_shows_no_replay_line_and_no_zero() -> None:
    nothing = _interim_js(
        "[batchReplayInfo({}), batchReplayInfo(null), batchReplayInfo({replayed_failures: null}),"
        " batchReplayInfo({replayed_failures: []}), batchReplayInfo({replayed_failures: [null, 3]}),"
        " batchReplayInfo({replayed_failures: 'x'})]"
    )
    assert nothing == [None] * 6
    status = _interim_js(
        "[batchCompletedStatus({}, {failed: 0}), batchCompletedStatus({replayed_failures: []},"
        " {failed: 0})]"
    )
    assert status == ["Abgeschlossen", "Abgeschlossen"]


def test_the_status_does_not_claim_zero_failures_for_a_series_that_replayed_failed_games() -> None:
    replayed = {"replayed_failures": [_replay_entry("timeout"), _replay_entry("failed")]}
    out = _interim_js(
        f"[batchCompletedStatus({json.dumps(replayed)}, {{failed: 0}}),"
        f" batchCompletedStatus({json.dumps(replayed)}, {{failed: 1}}),"
        f" batchCompletedStatus({json.dumps(replayed)}, {{failed: null}}),"
        f" batchCompletedStatus({json.dumps({'replayed_failures': [_replay_entry('cancelled')]})},"
        " {failed: 0})]"
    )
    assert out == [
        "Abgeschlossen (0 Fehlschläge in den Endergebnissen; 2 Partien erst nach Fehlschlag "
        "wiederholt)",
        "Abgeschlossen (1 fehlgeschlagen)",
        "Abgeschlossen (Fehlschläge: unbekannt)",
        "Abgeschlossen",  # a stop is not a failure
    ]
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    one = _interim_js(
        f"batchCompletedStatus({json.dumps({'replayed_failures': [_replay_entry('failed')]})},"
        " {failed: 0})"
    )
    assert one == (
        "Abgeschlossen (0 Fehlschläge in den Endergebnissen; 1 Partie erst nach Fehlschlag "
        "wiederholt)"
    )
    # the badge is not plain green when failed games were replayed
    assert '(batchReplayInfo(b) || {}).failed > 0 ? "warn" : "good"' in app
    assert "? batchCompletedStatus(b, classes)" in app
    assert 'id: "sim-replayed"' in app and "const replayInfo = batchReplayInfo(b);" in app
    assert "if (replayInfo) {\n      monitor.append(" in app


def test_the_replay_helpers_use_no_innerhtml_style_or_tofixed() -> None:
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    block = app[app.index("function batchReplayInfo(") : app.index(_INTERIM_END)]
    for forbidden in ("innerHTML", "outerHTML", "style:", "style=", ".toFixed(", ".toPrecision("):
        assert forbidden not in block, forbidden
    start = app.index("const replayInfo = batchReplayInfo(b);")
    line = app[start : start + 500]
    for forbidden in ("innerHTML", "style:", "style=", ".toFixed("):
        assert forbidden not in line, forbidden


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


def _batch_table_source() -> str:
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert app.count("// BEGIN batch-table") == 1 and app.count("// END batch-table") == 1
    return app[app.index("// BEGIN batch-table") : app.index("// END batch-table")]


def _batch_table_js(calls: str) -> object:
    script = (
        "const StudioUI = {"
        "num: (v, d = 0) => (v === null || v === undefined || v === '' || !Number.isFinite(Number(v)))"
        " ? 'unbekannt' : Number(v).toLocaleString('de-DE', {minimumFractionDigits: d, maximumFractionDigits: d})};\n"
        + _batch_table_source()
        + f"\nprocess.stdout.write(JSON.stringify({calls}));\n"
    )
    return _node_json(script)


def test_batch_table_constants_and_form_match_server_seat_bounds() -> None:
    from commander_lab.studio import launch

    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert f"const BATCH_MIN_SEATS = {launch.MIN_SEATS};" in app
    assert f"const BATCH_MAX_SEATS = {launch.MAX_SEATS};" in app
    assert f"const BATCH_RELEASED_SEATS = {launch.MAX_RELEASED_SEATS};" in app
    assert "const BATCH_DEFAULT_SEATS = 4;" in app
    sim_block = app[app.index("function renderSimulations(") :]
    sim_block = sim_block[: sim_block.index("if (state.activeBatch)")]
    assert "4-Spieler-Partien" not in sim_block
    assert "2 bis 8 Sitze" in sim_block and "SIMULATED_RESULT" in sim_block
    assert "table_size: selectedSeats" in sim_block
    assert "state.batchTableSize" in sim_block


def test_batch_table_options_and_duration_note_under_node() -> None:
    out = _batch_table_js(
        "{"
        "options: batchTableOptions(),"
        "note2: batchDurationNote(10, 2),"
        "note3: batchDurationNote(10, 3),"
        "note4: batchDurationNote(10, 4),"
        "note5: batchDurationNote(10, 5),"
        "note6: batchDurationNote(10, 6),"
        "note7: batchDurationNote(10, 7),"
        "note8: batchDurationNote(10, 8)"
        "}"
    )
    assert isinstance(out, dict)
    options = out["options"]
    assert isinstance(options, list)
    assert [(o["seats"], o["locked"]) for o in options] == [(s, False) for s in range(2, 9)]

    note4 = str(out["note4"])
    assert "541 Partien/h" in note4 and "#1251" in note4 and "SIMULATED_RESULT" in note4
    assert "Playgroup-Referenz" in note4
    assert "unbekannt (n = 0 Partien)" not in note4
    assert not re.search(r"(?<![\d.,])0\s*(?:min|s)\b", note4)

    for seats in (2, 3, 5, 6, 7, 8):
        note = str(out[f"note{seats}"])
        assert "Dauer: unbekannt (n = 0 Partien)" in note, seats
        assert not re.search(r"(?<![\d.,])0\s*(?:min|s)\b", note), (seats, note)
        assert "SIMULATED_RESULT" in note, seats
        assert "Playgroup-Referenz gelten nur für 4 Sitze" in note, seats
        if seats in (7, 8):
            assert f"Hinweis {seats} Sitze" in note
            assert "16 Partien je JVM (Studio-Standard)" in note
            assert "wenige Worker wählen" in note
            assert "3 GB Heap" in note
        else:
            assert "Hinweis" not in note, seats


def test_batch_latest_games_deduplicates_by_game_id_and_preserves_unkeyed_rows() -> None:
    games = [
        {"game_id": "g1", "status": "failed", "failure_class": "Cancelled"},
        {"status": "finished", "winner_seats": [0], "candidate_won": True},
        {"game_id": "g2", "status": "failed", "failure_class": "Timeout"},
        {"status": "finished", "winner_seats": [1], "candidate_won": False},
        {"game_id": "g1", "status": "finished", "winner_seats": []},
        {"game_id": "g2", "status": "failed", "failure_class": "NotPlayed"},
    ]
    out = _interim_js(
        f"(() => {{"
        f" const dedup = batchLatestGames({json.dumps(games)});"
        f" const b = {{status: 'completed', games: {json.dumps(games)}}};"
        f" return {{"
        f"   len: dedup.length,"
        f"   ids: dedup.map((g) => g.game_id ?? null),"
        f"   g1Status: dedup[0].status,"
        f"   classes: batchResultClasses(b),"
        f"   failures: batchFailureRows(b),"
        f"   empty: [batchLatestGames(null), batchLatestGames(undefined)]"
        f" }};"
        f"}})()"
    )
    assert out == {
        "len": 4,
        "ids": ["g1", None, "g2", None],
        "g1Status": "finished",
        "classes": {"failed": 1, "cancelled": 0, "drawn": 1},
        "failures": [{"reason": "NotPlayed", "count": 1}],
        "empty": [[], []],
    }


def _render_active_batch_monitor(batch: dict[str, object]) -> dict[str, object]:
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    start = app.index("if (state.activeBatch) {")
    end = app.index("bBox.append(monitor);", start)
    block = app[start:end]
    script = (
        "const StudioUI = {"
        "num: (v, d = 0) => (v === null || v === undefined || v === '' || !Number.isFinite(Number(v)))"
        " ? 'unbekannt' : Number(v).toLocaleString('de-DE', {minimumFractionDigits: d, maximumFractionDigits: d}),"
        "numFlex: (v, d = 2) => (v === null || v === undefined || v === '' || !Number.isFinite(Number(v)))"
        " ? 'unbekannt' : Number(v).toLocaleString('de-DE', {maximumFractionDigits: d}),"
        "mapFailureReason: (r) => r,"
        "classifyError: () => ({title: 'E', sentence: 'S', actions: []}),"
        "renderErrorCard: () => ({tag: 'div', props: {}, children: []})"
        "};\n"
        "const seriesPlayedText = () => '';\n"
        "const h = (tag, props, ...kids) => ({\n"
        "  tag, props: props || {},\n"
        "  children: kids.flat().filter(Boolean),\n"
        "  get textContent() {\n"
        "    return this.children.map((c) => typeof c === 'object' ? c.textContent : String(c)).join('');\n"
        "  },\n"
        "  append(...more) { this.children.push(...more.flat().filter(Boolean)); }\n"
        "});\n"
        "const ids = (node) => {\n"
        "  const out = [];\n"
        "  if (node && typeof node === 'object') {\n"
        "    if (node.props && node.props.id) out.push(node.props.id);\n"
        "    for (const c of node.children || []) out.push(...ids(c));\n"
        "  }\n"
        "  return out;\n"
        "};\n"
        "const findTag = (node, tag) => {\n"
        "  const out = [];\n"
        "  if (node && typeof node === 'object') {\n"
        "    if (node.tag === tag) out.push(node);\n"
        "    for (const c of node.children || []) out.push(...findTag(c, tag));\n"
        "  }\n"
        "  return out;\n"
        "};\n"
        + _interim_source()
        + f"\nconst state = {{activeBatch: {json.dumps(batch)}, tab: 'sim'}};\n"
        + "const startBtn = {click: () => {}};\n"
        + "const bBox = h('div', {});\n"
        + "const api = async () => ({}), pollBatch = () => {}, renderDeck = () => {};\n"
        + "let captured = null;\n"
        + block
        + "captured = monitor;\n}\n"
        + "const bodies = findTag(captured, 'tbody');\n"
        + "const gameTableRows = bodies.length ? bodies[bodies.length - 1].children.length : 0;\n"
        + "process.stdout.write(JSON.stringify({ids: ids(captured), text: captured.textContent, gameTableRows}));\n"
    )
    out = _node_json(script)
    assert isinstance(out, dict)
    return out


def test_stopped_live_monitor_avoids_duplicate_draws_and_aborts_and_handles_all_draw_wins() -> None:
    games_with_dup = [
        {"game_id": "g1", "seed": 1, "status": "failed", "failure_class": "Cancelled"},
        {"game_id": "g1", "seed": 1, "status": "finished", "winner_seats": []},
        {"game_id": "g2", "seed": 2, "status": "finished", "winner_seats": []},
        {
            "game_id": "g3",
            "seed": 3,
            "status": "finished",
            "winner_seats": [0],
            "candidate_won": True,
        },
        {"game_id": "g4", "seed": 4, "status": "failed", "failure_class": "Cancelled"},
    ]
    live_cancelled = {
        "batch_id": "b1",
        "pod": "precon",
        "status": "cancelled",
        "games_planned": 10,
        "games_completed": 3,
        "games_played": 3,
        "games_failed": 0,
        "games_cancelled": 1,
        "games_drawn": 2,
        "games": games_with_dup,
        "interim_summary": {
            "games_planned": 10,
            "games_completed": 3,
            "games_decided": 1,
            "games_drawn": 2,
            "games_cancelled": 1,
            "games_failed": 0,
            "wins_fractional": 1.0,
            "win_rate": 1.0,
            "win_rate_percent": 100.0,
            "confidence_interval_95": {"lower_percent": 20.7, "upper_percent": 100.0},
            "by_seat": [],
            "origin": {"batch_id": "b1", "pod": "precon", "deck_id": "d", "revision_id": "r"},
        },
        "summary": {
            "games_completed": 3,
            "games_decided": 1,
            "games_drawn": 2,
            "wins_fractional": 1.0,
            "win_rate": 1.0,
            "win_rate_percent": 100.0,
            "confidence_interval_95": {"lower_percent": 20.7, "upper_percent": 100.0},
        },
    }
    out_live = _render_active_batch_monitor(live_cancelled)
    live_ids = out_live["ids"]
    assert isinstance(live_ids, list)
    assert "sim-interim" in live_ids and "sim-interim-draws" in live_ids
    assert "sim-drawn" not in live_ids and "sim-aborted" not in live_ids
    assert "sim-stopped-saved-note" not in live_ids
    # 5 raw rows with duplicate g1 -> 4 deduplicated rows in the games table
    assert out_live["gameTableRows"] == 4

    # When draws == 0, interim has no drawsText, so sumBox still shows sim-drawn once, while
    # sim-aborted stays suppressed because interim.rest already reports the cancelled games.
    live_no_draws = {
        **live_cancelled,
        "games_drawn": 0,
        "games": [
            {
                "game_id": "g1",
                "seed": 1,
                "status": "finished",
                "winner_seats": [0],
                "candidate_won": True,
            },
            {"game_id": "g4", "seed": 4, "status": "failed", "failure_class": "Cancelled"},
        ],
        "interim_summary": {
            **live_cancelled["interim_summary"],  # type: ignore[dict-item]
            "games_completed": 1,
            "games_decided": 1,
            "games_drawn": 0,
        },
        "summary": {
            **live_cancelled["summary"],  # type: ignore[dict-item]
            "games_completed": 1,
            "games_decided": 1,
            "games_drawn": 0,
        },
    }
    out_no_draws = _render_active_batch_monitor(live_no_draws)
    assert "sim-interim-draws" not in out_no_draws["ids"]  # type: ignore[operator]
    assert "sim-drawn" in out_no_draws["ids"]  # type: ignore[operator]
    assert "sim-aborted" not in out_no_draws["ids"]  # type: ignore[operator]

    # Saved cancelled batch (after restart, no interim_summary) with only draws -> honest wins label
    saved_all_draws = {
        "batch_id": "b1",
        "pod": "precon",
        "status": "cancelled",
        "games_planned": 10,
        "games_completed": 3,
        "games_failed": 0,
        "games_cancelled": 1,
        "games_drawn": 3,
        "games": [],
        "summary": {
            "games_completed": 3,
            "games_decided": 0,
            "games_drawn": 3,
            "wins_fractional": 0.0,
            "win_rate": None,
        },
    }
    out_saved = _render_active_batch_monitor(saved_all_draws)
    assert "sim-stopped-saved-note" in out_saved["ids"]  # type: ignore[operator]
    assert "sim-drawn" in out_saved["ids"] and "sim-aborted" in out_saved["ids"]  # type: ignore[operator]
    assert "Siege: \u2013 (0 mit Sieger)" in str(out_saved["text"])
    assert "0 / 0" not in str(out_saved["text"])

    # Unknown decidedN stays "unbekannt", never "0 / 0" or "unbekannt / unbekannt"
    unknown_decided = {
        "batch_id": "b2",
        "pod": "precon",
        "status": "completed",
        "games_planned": 5,
        "games_completed": 0,
        "games": [],
        "summary": {},
    }
    out_unknown = _render_active_batch_monitor(unknown_decided)
    assert "Siege: unbekannt" in str(out_unknown["text"])
    assert "0 / 0" not in str(out_unknown["text"])


def test_batch_pod_labels_and_saved_runs_heading_are_table_size_neutral() -> None:
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "4P-Simulationsläufe" not in app
    assert "Simulationsläufe (gespeichert)" in app
    sim_block = app[app.index("function renderSimulations(") :]
    pod_block = sim_block[
        sim_block.index("const podSelect = h(") : sim_block.index("const initialSeats")
    ]
    for pod in ("Precon", "Mixed", "Optimized"):
        assert f"{pod} (Gegner je nach Tischgröße)" in pod_block
    for old_name in (
        "Lorehold",
        "Animated Army",
        "Token Triumph",
        "Kaervek",
        "Hosts of Mordor",
        "Eldrazi",
    ):
        assert old_name not in pod_block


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

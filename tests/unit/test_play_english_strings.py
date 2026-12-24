"""Guard: the Studio PLAY table (Partie page) shows English text only (Refs #1933, #1167).

Owner decision 2026-11-27: the PLAY language is English, with no language toggle. The other
Studio pages (BUILD, SIMULATE, tier list, app.html/app.js) stay German and are not scanned here.

What is scanned (a literal is flagged when it holds an umlaut/eszett or a clearly German word):

* the JavaScript string literals (comments and regular expressions stripped) of the files that only
  the PLAY page loads: ``partie.js``, ``prompts.js``, ``turn_bar.js``, ``combat_preview_ux.js``,
  ``hand_ux.js``, ``board_ux.js``, ``drag_target_ux.js``, ``play_p1a.js``, ``vorspulen.js``,
  ``boardclick.js``, ``replay.js``, ``follow.js`` and the table scripts ``table_layout.js``,
  ``stack_rail.js``, ``seat_plate.js``, ``permanent_state.js``, ``precommit_ux.js``,
  ``snapshot_store.js``, ``audio_ux.js``, ``motion.js`` (``PLAY_JS_FILES``);
* the PLAY-only parts of ``cohort.js``: the pill in the page header (``seatsText`` and ``pill``) and
  its own English seat name; the rest of the file is the list mark of the SIMULATE page (German);
* the markup of ``partie.html`` (without the shared ``<header id="brand">`` navigation);
* every string constant (docstrings excluded) of the server modules ``play.py`` and ``postgame.py``,
  whose error texts reach only the PLAY page, and of ``games.py``, apart from the exact literals in
  ``PY_ALLOWED_LITERALS`` (data sentinels and texts shared with a German page, each with a reason);
* ``StudioUI.englishError`` (the PLAY error sentences) is exercised by running ``ui.js`` in node;
* the English string tables of the shared scripts, between the markers ``// ---- English texts
  (lang="en") ----`` and ``// ---- end English texts ----``: ``ui.js`` (error card, failure reasons,
  busy view, theme toggle, bridge status chip), ``shell.js`` (header navigation, status popover) and
  ``cohort.js`` (list mark, chosen by the caller: ``mark(record, "en")``). ``ui.js`` and ``shell.js`` pick the table by ``<html lang>``: ``partie.html`` says
  ``en``, every other page keeps German, byte-identical to before (golden files in
  ``tests/fixtures``, produced by the code before the switch existed).

What is NOT scanned, because a German page shows it too (listed for the Lead, #1167):
the German tables of ``ui.js``, ``shell.js`` and ``cohort.js``; the rest of ``ui.js`` that the PLAY
page never calls (data-state box, validation sentences of ``germanError``, number formatting,
``loading``, ``limitNumber``); ``commander.js`` (never rendered on the PLAY page: its header sets
``data-select="none"``); ``app.js`` and the other BUILD, SIMULATE, tier list and data scripts;
``partie.css`` and ``base.css``; the German start-failure texts of ``games.py`` that the German
pages match (``PY_ALLOWED_LITERALS``).

Code identifiers, CSS classes, DOM ids and API keys are English and are not affected; a literal that
is genuinely German on purpose goes into an allowlist with a reason.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC = REPO_ROOT / "src" / "commander_lab" / "studio" / "static"

PLAY_JS_FILES = (
    "partie.js",
    "prompts.js",
    "turn_bar.js",
    "combat_preview_ux.js",
    "hand_ux.js",
    "board_ux.js",
    "drag_target_ux.js",
    "play_p1a.js",
    "vorspulen.js",
    "boardclick.js",
    "replay.js",
    "follow.js",
    # PLAY-only scripts added with the table rework, the snapshot store, the animation pipeline,
    # the audio engine, the pre-commit guards and the scale theatre (#2003-#2005 follow-up)
    "table_layout.js",
    "stack_rail.js",
    "seat_plate.js",
    "permanent_state.js",
    "precommit_ux.js",
    "snapshot_store.js",
    "audio_ux.js",
    "motion.js",
)

# Exact literal -> reason it may stay German.
ALLOWED_LITERALS: dict[str, str] = {
    "Mensch": (
        "data: the pilot label the server writes for a human seat (games.py HUMAN_PILOT_LABEL) and "
        "recorded game logs contain; compared against, shown as Human"
    ),
    "abgebrochen": (
        "data: failure message the server writes for a cancelled game (games.py); compared against, "
        "shown as cancelled"
    ),
    "partie": "URL query parameter of the links from the other pages (partie.html?partie=ID)",
    "studio.partie.logPinned": (
        "data: localStorage key for the pinned-log preference (#1904); an identifier, never shown as text"
    ),
    "(verdeckt)": (
        "data sentinel: the server (games.py, postgame.py) writes it for a hidden card and recorded "
        "game logs contain it; the page compares against it and never shows it as text"
    ),
    "Sitz ${p.seat + 1}": (
        "data: seat reference form in the event text of games recorded before the English switch; "
        "the ticker target resolver (board_ux.js, #1943) compares against it and never shows it as text"
    ),
}

# Exact Python string constants of games.py / play.py / postgame.py that may stay German.
PY_ALLOWED_LITERALS: dict[str, str] = {
    "abgebrochen: ": "data: failure message of a cancelled game log (games.py); compared against in the pages",
    "Start fehlgeschlagen: ": (
        "SHARED: ui.js (classifyError, mapFailureReason; German pages too) matches this prefix"
    ),
    "Der Engine-Prozess konnte vor Spielbeginn nicht gestartet werden.": (
        "SHARED: start-failure detail of games.py, shown in the technical details of the German "
        "pages too and used as a fixture of test_studio_error_surfaces_1818"
    ),
    "Spiel durch Benutzer beendet": (
        "input of a SHA-256 diagnostics digest in the recorded failure message; the text itself is "
        "redacted and never shown, a changed text would change the recorded digest"
    ),
}

UMLAUT_RE = re.compile(r"[äöüÄÖÜß]")

_GERMAN_WORD_TEXT = (
    # articles, pronouns, prepositions, conjunctions, verbs (none is also an English word)
    "der das dem des ein eine einen einem einer eines kein keine keinen keiner "
    "und oder nicht noch nur auch aber wenn dann weil wer wen wem "
    "ist sind wird werden wurde wurden haben kann können muss müssen soll sollen "
    "du dein deine deinen deinem deiner dich dir ihr ihre wir ihn "
    "mit von vom für fuer auf aus bei nach zum zur im über ueber "
    "jetzt hier bitte alle alles jede jeder jedes mehr sich wie "
    "wähle wählen waehle waehlen lege legen wirf ziehe "
    # game vocabulary
    "zug züge spieler leben friedhof exil bibliothek handkarten karte karten ziel ziele "
    "stapel verlauf partie partien sitz sitze gegner schaden fähigkeit zauber zauberspruch "
    "kreatur kreaturen angreifer kampf hauptphase aktion aktionen priorität "
    "entscheidung auswahl vorschau kommandozone schließen fertig nein weiß schwarz "
    "grün farblos aufgeben passen abgeben bestätigen abbrechen zurück überspringen "
    "abspielen anhalten wiedergabe nochmal löschen runde runden sieger gewinner "
    "verloren gewonnen aufgedeckt verdeckt tisch anzahl menge kosten bezahlen bezahlt "
    "offen sekunden minuten zeigen anzeigen ausblenden einblenden öffnen schliessen "
    "warten wartet gesperrt fehler fehlgeschlagen erfolgreich laden geladen speichern "
    "gespeichert beendet laufend unbekannt herkunft simuliert gespielt mensch"
    " abgebrochen stil aggressiv ausgeglichen defensiv kontrollierend druckvoll beginn ende"
    " enttappen versorgung ziehen kampfbeginn kampfende kampfschaden erstschlagschaden endsegment"
    " aufräumen wahl reihenfolge verteilung modus stapelwahl zielmenge ersatzeffekt sonderaktion"
    " spiele wirke aktiviere greift blockt geblockt gift gewinn motoren antworten summe teil wert"
    " notiz ergebnis dauer epoche eigene klicks gezogen gewirkt fokus raster angriffsziel"
    " spielbar gesperrt vorgemerkt sieger leer keiner allgemein ansicht bedingung"
    " zeitleiste anhalten erneut versuchen technische versiegelt läuft gewertet"
    " ausgeschieden zuschauer-modus entscheidungen verbindung unterbrochen"
    " gedauert lange derzeit liegt offene bereits illegale veraltet stimmt gelesen darf listen"
    " antwort benutzer unbegrenzt zeitlimit gibt aufgeben möglich platz diesen diesem herkunft"
    " bekannt simulationszahl simulationszahl plätzen sitzen kohorte menschen spielprotokoll"
    " lesbar protokoll weder noch einzelne simulierte simulierten gespielte"
    " tastatur taste"
)
GERMAN_WORDS = frozenset(_GERMAN_WORD_TEXT.split())

_REGEX_LITERAL_RE = re.compile(r"/(?:[^/\\\n\[]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/[a-z]*")
_WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüß]+")
_JS_LITERAL_START = "'\"`"


def _strip_js_comments(src: str) -> str:
    """Remove ``//`` and ``/* */`` comments while leaving string literals untouched."""
    out: list[str] = []
    i, n = 0, len(src)
    quote = ""
    while i < n:
        c = src[i]
        if quote:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(src[i + 1])
                i += 2
                continue
            if c == quote:
                quote = ""
            i += 1
            continue
        if c in _JS_LITERAL_START:
            quote = c
            out.append(c)
            i += 1
            continue
        if src.startswith("//", i) and (i == 0 or src[i - 1] != ":"):
            end = src.find("\n", i)
            i = n if end < 0 else end
            continue
        if c == "/" and not src.startswith(("//", "/*"), i):
            match = _REGEX_LITERAL_RE.match(src, i)
            before = "".join(out).rstrip()[-1:]
            if match and (
                before == "" or before in "(,=:[!&|?{};" or "".join(out).rstrip().endswith("return")
            ):
                # A regular expression is matching data (it may hold German words on purpose) and
                # may contain quote characters: drop it so it is neither scanned nor mis-parsed.
                out.append("/regex/")
                i = match.end()
                continue
        if src.startswith("/*", i):
            end = src.find("*/", i)
            end = n if end < 0 else end + 2
            out.append("\n" * src.count("\n", i, end))
            i = end
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _js_literals(src: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c in _JS_LITERAL_START:
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            found.append((src.count("\n", 0, i) + 1, src[i + 1 : j]))
            i = j + 1
        else:
            i += 1
    return found


def _german_markers(text: str) -> list[str]:
    hits = UMLAUT_RE.findall(text)
    hits += [w for w in _WORD_RE.findall(text) if w.lower() in GERMAN_WORDS]
    return sorted(set(hits))


def _scan_js(name: str) -> list[str]:
    src = _strip_js_comments((STATIC / name).read_text(encoding="utf-8"))
    problems = []
    for line, literal in _js_literals(src):
        if literal in ALLOWED_LITERALS:
            continue
        hits = _german_markers(literal)
        if hits:
            problems.append(f"{name}:{line}: {hits}: {literal[:100]}")
    return problems


def _partie_html_visible_markup() -> str:
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    html = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    html = re.sub(r"<script\b.*?</script>", "", html, flags=re.S)
    # The shared area navigation is owned by the shared-header work, not by PLAY.
    html = re.sub(r'<header id="brand">.*?</header>', "", html, flags=re.S)
    return html


def test_play_js_files_have_no_german_string_literals() -> None:
    problems: list[str] = []
    for name in PLAY_JS_FILES:
        problems.extend(_scan_js(name))
    assert not problems, f"{len(problems)} German literal(s) in PLAY static files:\n" + "\n".join(
        problems[:60]
    )


_DISPLAY_ATTRS = ("title", "aria-label", "placeholder", "alt", "value", "aria-description")


def _partie_html_display_text() -> list[str]:
    """Text nodes and display attributes of partie.html (not hrefs, ids or classes)."""
    markup = _partie_html_visible_markup()
    texts: list[str] = []
    for attr in _DISPLAY_ATTRS:
        texts += re.findall(rf'\b{attr}="([^"]*)"', markup)
    no_tags = re.sub(r"<[^>]*>", "\n", markup)
    texts += [t.strip() for t in no_tags.splitlines() if t.strip()]
    return texts


def test_partie_html_is_english() -> None:
    problems = [
        f"{_german_markers(t)}: {t[:100]}"
        for t in _partie_html_display_text()
        if _german_markers(t)
    ]
    assert not problems, "German text in partie.html:\n" + "\n".join(problems)


def test_partie_html_declares_english_language() -> None:
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    assert '<html lang="en">' in html
    assert 'lang="de"' not in html


def test_the_four_workspace_pages_also_default_to_english() -> None:
    # Refs #2124; the SIMULATE pane stays independently scoped inside index.html.
    for name in ("index.html", "tierliste.html", "bewertungen.html", "decks.html", "daten.html"):
        html = (STATIC / name).read_text(encoding="utf-8")
        assert '<html lang="en">' in html, f"{name} must default to English"


# ---- cohort.js: the PLAY-only part (header pill) -------------------------------------------------

# (start marker, end marker) of the PLAY-only parts of cohort.js. The rest (`mark` and its string tables) is
# shared with the SIMULATE game list (app.js) and stays German.
COHORT_PLAY_SEGMENTS = (
    ("const seatsText", "// The cohort the server reported"),
    ("// The pill in the header", "// The mark in a list"),
)


def test_cohort_pill_is_english() -> None:
    src = (STATIC / "cohort.js").read_text(encoding="utf-8")
    problems: list[str] = []
    for start_marker, end_marker in COHORT_PLAY_SEGMENTS:
        start = src.index(start_marker)
        end = src.index(end_marker, start)
        segment = _strip_js_comments(src[start:end])
        for _line, literal in _js_literals(segment):
            hits = _german_markers(literal)
            if hits:
                problems.append(f"{hits}: {literal[:100]}")
    assert not problems, "German text in the cohort pill:\n" + "\n".join(problems)


def test_cohort_list_mark_keeps_a_german_table_for_the_simulate_page() -> None:
    # `mark()` feeds the SIMULATE game list (app.js): its German table stays; the English one is
    # used only on lang="en" pages (see test_cohort_list_mark_is_english_on_english_pages).
    src = (STATIC / "cohort.js").read_text(encoding="utf-8")
    german = src[src.index("const GERMAN_MARK") : src.index(EN_TABLE_START)]
    assert "Herkunft unbekannt" in german and "gespielt (Mensch)" in german


# ---- server texts of PLAY (play.py, postgame.py) and games.py ------------------------------------

STUDIO = REPO_ROOT / "src" / "commander_lab" / "studio"
PY_FILES = ("play.py", "postgame.py", "games.py")


def _python_string_constants(path: Path) -> list[tuple[int, str]]:
    import ast

    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docstrings.add(id(first.value))
    return [
        (node.lineno, node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    ]


def test_play_server_texts_are_english() -> None:
    problems: list[str] = []
    for name in PY_FILES:
        for line, text in _python_string_constants(STUDIO / name):
            if text in ALLOWED_LITERALS or text in PY_ALLOWED_LITERALS:
                continue
            hits = _german_markers(text)
            if hits:
                problems.append(f"{name}:{line}: {hits}: {text[:100]}")
    assert not problems, "German text in PLAY server modules:\n" + "\n".join(problems)


# ---- StudioUI.englishError and the PLAY error toast (partie.js formatPlayError) -----------------

_UI_PRELUDE = """
const fs = require('fs'), path = require('path');
const staticDir = process.cwd();
const windowObj = { matchMedia: () => ({ matches: false }) };
const documentObj = { documentElement: { dataset: {} }, addEventListener: () => {}, readyState: 'loading' };
const storage = { getItem: () => null, setItem: () => {} };
const uiCode = fs.readFileSync(path.join(staticDir, 'ui.js'), 'utf8');
const StudioUI = new Function('window', 'document', 'localStorage', uiCode + '; return StudioUI;')(windowObj, documentObj, storage);
const partieCode = fs.readFileSync(path.join(staticDir, 'partie.js'), 'utf8');
function grab(src, name) {
  const start = src.indexOf('function ' + name + '(');
  let i = src.indexOf('{', start), depth = 0;
  for (; i < src.length; i++) {
    if (src[i] === '{') depth++;
    else if (src[i] === '}') { depth--; if (depth === 0) return src.slice(start, i + 1); }
  }
  throw new Error(name);
}
const formatPlayError = new Function('StudioUI', grab(partieCode, 'formatPlayError') + '; return formatPlayError;')(StudioUI);
"""


def _node_ui(body: str) -> dict[str, object]:
    import json
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    done = subprocess.run(
        [node, "-e", _UI_PRELUDE + body], capture_output=True, text=True, check=False, cwd=STATIC
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_play_validation_errors_reach_the_toast_as_english_sentences() -> None:
    out = _node_ui(
        """
const validation = Object.assign(new Error('[{"type":"missing"}]'), {
  status: 422,
  detail: [
    { loc: ['body', 'seed'], type: 'missing' },
    { loc: ['body', 'human_seats'], type: 'less_than_equal', ctx: { le: 5 } },
    { loc: ['body', 'game_id'], type: 'string_too_short' },
    { loc: ['body', 'name'], type: 'int_parsing' },
  ],
});
const known = Object.assign(new Error('unknown deck'), { status: 404, detail: 'unknown deck 42' });
const plain = new Error('Decision is out of date');
console.log(JSON.stringify({
  validation: formatPlayError(validation),
  known: formatPlayError(known),
  plain: formatPlayError(plain),
  network: formatPlayError(new Error('Failed to fetch')),
  direct: StudioUI.englishError({ detail: 'commander not in the collection' }),
}));
"""
    )
    validation = str(out["validation"])
    assert not validation.lstrip().startswith("[") and "{" not in validation
    assert "seed: This field is missing." in validation
    assert "human_seats: The value must be at most 5." in validation
    assert "game_id: The text is too short." in validation
    assert "Name: A number is needed here." in validation
    assert out["known"] == "This deck does not exist."
    assert out["plain"] == "Decision is out of date"
    assert out["network"] == "Server not reachable."
    assert out["direct"] == "The commander is not in the collection."
    for text in out.values():
        assert not _german_markers(str(text)), text


def test_german_pages_keep_their_german_error_sentences() -> None:
    out = _node_ui(
        """
console.log(JSON.stringify({
  de: StudioUI.germanError({ detail: [{ loc: ['body', 'seed'], type: 'missing' }] }),
  known: StudioUI.germanError({ detail: 'unknown deck 42' }),
}));
"""
    )
    assert out["de"] == "seed: Dieses Feld fehlt."
    assert out["known"] == "Dieses Deck gibt es nicht."


# ---- language switch (lang="en"): ui.js error cards, shell header, cohort list mark ---------------
# One string table per language; the English table sits between the markers below and is scanned.
# A page whose <html lang> is not "en" gets the German table, byte-identical to before (golden
# files in tests/fixtures, produced by the code before the switch existed; the harness probes only
# functions that existed then, englishError is tested in the PLAY toast tests above).

FIXTURES = REPO_ROOT / "tests" / "fixtures"
EN_TABLE_START = '// ---- English texts (lang="en") ----'
EN_TABLE_END = "// ---- end English texts ----"


def _run_node_file(script: str, *args: str) -> str:
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    done = subprocess.run(
        [node, str(FIXTURES / script), *args],
        capture_output=True,
        text=True,
        check=False,
        cwd=STATIC,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_english_tables_are_english() -> None:
    problems: list[str] = []
    for name in ("ui.js", "shell.js", "cohort.js"):
        src = (STATIC / name).read_text(encoding="utf-8")
        assert src.count(EN_TABLE_START) == 1 and src.count(EN_TABLE_END) == 1, name
        segment = src[src.index(EN_TABLE_START) : src.index(EN_TABLE_END)]
        for line, literal in _js_literals(_strip_js_comments(segment)):
            hits = _german_markers(literal)
            if hits:
                problems.append(f"{name} (English table +{line}): {hits}: {literal[:100]}")
    assert not problems, "German text in an English table:\n" + "\n".join(problems)


def test_ui_js_is_byte_identical_for_german_pages() -> None:
    assert _run_node_file("studio_ui_error_card_harness.js", "de") == (
        FIXTURES / "studio_ui_german_golden.json"
    ).read_text(encoding="utf-8")


def test_shell_js_is_byte_identical_for_german_pages() -> None:
    for select, golden in (
        ("none", "studio_shell_german_golden_none.json"),
        ("", "studio_shell_german_golden_select.json"),
    ):
        assert _run_node_file("studio_shell_harness.js", "de", select) == (
            FIXTURES / golden
        ).read_text(encoding="utf-8"), select


# Inputs whose German text comes from the server: the card may repeat it in the sentence.
_SERVER_GERMAN_SENTENCE = {"validation", "validationEmpty", "germanText"}


def _strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [s for item in value for s in _strings(item)]
    if isinstance(value, dict):
        return [s for item in value.values() for s in _strings(item)]
    return []


def test_english_error_cards_match_the_german_ones_and_are_english() -> None:
    import json

    english = json.loads(_run_node_file("studio_ui_error_card_harness.js", "en"))
    german = json.loads((FIXTURES / "studio_ui_german_golden.json").read_text(encoding="utf-8"))
    assert english["cards"].keys() == german["cards"].keys()
    problems: list[str] = []
    for key, card in english["cards"].items():
        spec, de_spec = card["spec"], german["cards"][key]["spec"]
        # the same matchers fire: same code, same next-step actions, same technical details
        assert spec["code"] == de_spec["code"], key
        assert [(s["action"], s.get("primary")) for s in spec["nextSteps"]] == [
            (s["action"], s.get("primary")) for s in de_spec["nextSteps"]
        ], key
        assert spec["details"] == de_spec["details"], key
        parts: list[object] = [spec["title"], spec["consequence"], spec["nextSteps"]]
        if key.split("/")[0] not in _SERVER_GERMAN_SENTENCE:
            parts.append(spec["sentence"])
        rendered = card["rendered"]
        # pill, title, sentence, consequence, actions, details: the fixed labels of the card
        head = rendered["kids"][0]["kids"][0]
        parts.append(head)
        for text in _strings(parts):
            if _german_markers(text):
                problems.append(f"{key}: {text[:90]}")
    assert not problems, "German text in the English error cards:\n" + "\n".join(
        sorted(set(problems))
    )
    summaries = {
        s
        for card in english["cards"].values()
        for s in _strings(card["rendered"])
        if s in ("Technical details", "Technische Details")
    }
    assert summaries == {"Technical details"}


def test_english_failure_reasons_busy_view_theme_and_bridge_texts() -> None:
    import json

    english = json.loads(_run_node_file("studio_ui_error_card_harness.js", "en"))
    german = json.loads((FIXTURES / "studio_ui_german_golden.json").read_text(encoding="utf-8"))
    for text, label in english["reasons"].items():
        if text.startswith(("weird", "xxxx")):
            assert label == german["reasons"][text]  # server text passes through
            continue
        assert not _german_markers(label), (text, label)
    assert english["reasons"]["DECISION_TIMEOUT"] == "decision time limit"
    assert english["reasons"]["abgebrochen"] == "cancelled"
    assert english["reasons"][""] == "unknown reason"
    timer = english["busy"]["afterTick"]["kids"][0]["kids"][2]["kids"][0]
    assert timer == "Running for 1 s"
    assert english["busy"]["before"]["kids"][0]["kids"][1]["kids"] == ["Loading …"]
    assert english["theme"] == {"text": "☾ Dark", "title": "Switch to the dark color scheme"}
    for name, shown in english["bridge"].items():
        for text in _strings(shown):
            assert not _german_markers(text), (name, text)
    assert "Bridge: sealed (E1)" in _strings(english["bridge"]["sealed"])


def test_shell_header_is_english_only_on_english_pages() -> None:
    import json

    for select in ("none", ""):
        header = json.loads(_run_node_file("studio_shell_harness.js", "en", select))
        texts = _display_texts(header)
        # 18 display texts without the commander select, 20 with it
        assert len(texts) == (18 if select == "none" else 20), texts
        for text in texts:
            assert not _german_markers(text), text
        assert "Areas" in texts and "Build" in texts and "Play" in texts and "Simulate" in texts
        german = json.loads(
            (
                FIXTURES
                / f"studio_shell_german_golden_{'none' if select == 'none' else 'select'}.json"
            ).read_text(encoding="utf-8")
        )
        # same structure and attributes except the texts: ids, hrefs and classes never change
        assert _skeleton(header) == _skeleton(german)


def _display_texts(node: object) -> list[str]:
    """Text nodes and the title / aria-label attributes of a serialized node (not hrefs or ids)."""
    if isinstance(node, str):
        return [node]
    assert isinstance(node, dict)
    texts = [v for k, v in node["attrs"].items() if k in ("title", "aria-label")]
    for kid in node["kids"]:
        texts += _display_texts(kid)
    return texts


def _skeleton(node: object) -> object:
    if isinstance(node, str):
        return "text"
    assert isinstance(node, dict)
    attrs = {k: v for k, v in node["attrs"].items() if k not in ("title", "aria-label")}
    return [node["tag"], attrs, [_skeleton(kid) for kid in node["kids"]]]


def test_cohort_list_mark_is_english_when_the_caller_asks_for_english() -> None:
    import json
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    script = (
        "const fs = require('fs');"
        "const C = new Function(fs.readFileSync('cohort.js', 'utf8') + '; return StudioCohort;')();"
        "const rec = { cohort: 'PLAYED_GAME', played_seats: [0, 2] };"
        "const unk = { cohort: 'UNKNOWN' };"
        "const out = {};"
        "for (const [name, lang] of [['en', 'en'], ['de', 'de'], ['none', undefined]]) {"
        " out[name] = { human: C.mark(rec, lang), unknown: C.mark(unk, lang), sim: C.mark({ cohort: 'SIMULATED_RESULT' }, lang) }; }"
        "console.log(JSON.stringify(out));"
    )
    done = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, check=True, cwd=STATIC
    )
    out = json.loads(done.stdout)
    assert out["en"]["human"]["text"] == "played (Human)"
    assert out["en"]["human"]["title"].startswith("Human at Seat 1, Seat 3. ")
    assert out["en"]["unknown"]["text"] == "Origin unknown"
    assert out["en"]["sim"] is None
    for key in ("de", "none"):
        assert out[key]["human"]["text"] == "gespielt (Mensch)"
        assert out[key]["human"]["title"].startswith("Mensch an Sitz 1, Sitz 3. ")
        assert out[key]["unknown"]["text"] == "Herkunft unbekannt"
    assert out["de"] == out["none"]
    for item in (out["en"]["human"], out["en"]["unknown"]):
        for text in _strings(item):
            assert not _german_markers(text), text

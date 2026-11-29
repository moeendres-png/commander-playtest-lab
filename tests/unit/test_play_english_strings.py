"""Guard: the Studio PLAY table (Partie page) shows English text only (Refs #1933).

Owner decision 2026-11-27: the PLAY language is English, with no language toggle. The other
Studio pages (BUILD, SIMULATE, tier list, app.html/app.js) stay German and are not scanned here.

The scan looks at the JavaScript string literals (comments stripped) of the PLAY static files and
at the markup of ``partie.html`` (without the shared ``<header id="brand">`` navigation, which is
owned by the shared-header work). A literal is flagged when it contains an umlaut/eszett or one of
the clearly German words below. Code identifiers, CSS classes, DOM ids and API keys are English
and are not affected; a literal that is genuinely German on purpose goes into
``ALLOWED_LITERALS`` with a reason.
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
    "(verdeckt)": (
        "data sentinel: the server (games.py, postgame.py) writes it for a hidden card and recorded "
        "game logs contain it; the page compares against it and never shows it as text"
    ),
    "Sitz ${p.seat + 1}": (
        "data: seat reference form in the event text of games recorded before the English switch; "
        "the ticker target resolver (board_ux.js, #1943) compares against it and never shows it as text"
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


def test_non_play_pages_stay_german() -> None:
    # Scope guard: this change must not translate BUILD/SIMULATE/tier list pages.
    for name in ("index.html", "tierliste.html", "decks.html", "daten.html"):
        html = (STATIC / name).read_text(encoding="utf-8")
        assert 'lang="de"' in html, f"{name} must remain German"

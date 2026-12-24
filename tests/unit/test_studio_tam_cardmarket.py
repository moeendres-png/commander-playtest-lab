"""Cardmarket link and price guide download for the TAM purchase list (#1637, WP-10b).

Synthetic values only. The link is built for the Owner's browser and never requested; a name
whose Cardmarket address is not certain gets the search page. The download asks only the two
published files, once per file, with an honest User-Agent, and stops at the first answer that
is not HTTP 200; a copy younger than 24 hours is reused.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

import pytest

from commander_lab.studio import tam_cardmarket
from commander_lab.studio.tam_cardmarket import Filters

STATIC = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"
OWNER_EXAMPLE = (
    "https://www.cardmarket.com/de/Magic/Cards/Rograkh-Son-of-Rohgahh"
    "?sellerCountry=7&language=1,3&minCondition=3"
)

# Real card name patterns; None: the address is not certain, the search page is used.
NAMES: tuple[tuple[str, str | None], ...] = (
    ("Rograkh, Son of Rohgahh", "Rograkh-Son-of-Rohgahh"),
    ("Tam, the Possibility", "Tam-the-Possibility"),
    ("Urza's Saga", "Urzas-Saga"),
    ("Jace, the Mind Sculptor", "Jace-the-Mind-Sculptor"),
    ("Sol Ring", "Sol-Ring"),
    ("Aetherize", "Aetherize"),
    ("Mishra's Factory", "Mishras-Factory"),
    ("Teferi, Hero of Dominaria", "Teferi-Hero-of-Dominaria"),
    ("Smothering Tithe", "Smothering-Tithe"),
    ("Counterspell", "Counterspell"),
    ("Gideon's Sacrifice", "Gideons-Sacrifice"),
    ("Circle of Protection: Red", None),  # colon
    ("Fire // Ice", None),  # split card
    ("Delver of Secrets // Insectile Aberration", None),  # double-faced
    ("Jötun Grunt", None),  # umlaut
    ("Æther Vial", None),  # ligature
    ("Lim-Dûl's Vault", None),  # hyphen and circumflex
    ("Kiki-Jiki, Mirror Breaker", None),  # hyphen
    ("Will-o'-the-Wisp", None),  # hyphen and apostrophe
    ("Borrowing 100,000 Arrows", None),  # digits
    ("Ach! Hans, Run!", None),  # exclamation marks
    ("Mr. Orfeo, the Boulder", None),  # dot
    ("Urza" + chr(0x2019) + "s Saga", None),  # curly apostrophe
    ("Sol  Ring", None),  # double space
    (" Sol Ring", None),  # leading space
    ("Rograkh,Son of Rohgahh", None),  # comma without space
    ("", None),
)


def test_card_slug_follows_the_cardmarket_convention_or_falls_back() -> None:
    assert len(NAMES) >= 20
    for name, slug in NAMES:
        assert tam_cardmarket.card_slug(name) == slug, name


def test_the_owner_example_link_and_the_search_fallback() -> None:
    url, kind = tam_cardmarket.card_link("Rograkh, Son of Rohgahh", Filters())
    assert (url, kind) == (OWNER_EXAMPLE, "karte")
    url, kind = tam_cardmarket.card_link("Fire // Ice", Filters())
    assert kind == "suche"
    assert url == (
        "https://www.cardmarket.com/de/Magic/Products/Search?searchString=Fire%20%2F%2F%20Ice"
    )
    url, _kind = tam_cardmarket.card_link("Jötun Grunt", Filters())
    assert url.endswith("searchString=J%C3%B6tun%20Grunt")
    url, _kind = tam_cardmarket.card_link("Lim-Dûl's Vault", Filters())
    assert url.endswith("searchString=Lim-D%C3%BBl%27s%20Vault")


def test_filters_only_take_known_values_and_name_their_code() -> None:
    assert Filters().code == "DE/EX/EN+DE"
    assert Filters().query == "sellerCountry=7&language=1,3&minCondition=3"
    other = Filters(country="alle", languages=("DE",), condition="NM")
    assert other.code == "alle/NM/DE" and other.query == "language=3&minCondition=2"
    none = Filters(languages=())
    assert none.code == "DE/EX/alle" and none.query == "sellerCountry=7&minCondition=3"
    # the order of the languages never changes the code
    assert Filters(languages=("DE", "EN")).code == "DE/EX/EN+DE"
    for code in ("DE/EX/EN+DE", "alle/NM/DE", "DE/PL/alle", "alle/MT/EN"):
        assert tam_cardmarket.filters_from_code(code).code == code
    for bad in ("DE/PO/EN", "FR/EX/EN", "DE/EX/FR", "DE/EX", "de/ex/en", "DE/EX/EN+DE "):
        with pytest.raises(ValueError):
            tam_cardmarket.filters_from_code(bad)
    with pytest.raises(ValueError):
        Filters(languages=("EN", "EN"))
    with pytest.raises(ValueError):
        Filters(country="7")


def _node(script: str) -> object:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    done = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, check=True, cwd=STATIC
    )
    return json.loads(done.stdout)


def test_the_page_builds_the_same_links_as_the_server() -> None:
    names = [name for name, _slug in NAMES]
    filters = [
        {"country": "DE", "languages": ["EN", "DE"], "condition": "EX"},
        {"country": "alle", "languages": ["DE"], "condition": "NM"},
        {"country": "DE", "languages": [], "condition": "PL"},
    ]
    script = f"""
const W = require('./wishlist.js');
const names = {json.dumps(names)};
const filters = {json.dumps(filters)};
console.log(JSON.stringify({{
  slugs: names.map((n) => W.cmSlug(n)),
  links: filters.map((f) => names.map((n) => W.cmLink(n, f))),
  codes: filters.map((f) => W.cmFilterCode(f)),
  text: W.cmFilterText(undefined),
  textOther: W.cmFilterText(filters[1]),
  garbage: W.cmFilters({{ country: '7', languages: ['FR', 'DE', 'EN', 'EN'], condition: 'PO' }}),
  notArray: W.cmFilters({{ languages: 'EN' }}),
}}));
"""
    result = _node(script)
    assert isinstance(result, dict)
    assert result["slugs"] == [slug for _name, slug in NAMES]
    for raw, links in zip(filters, result["links"], strict=True):
        chosen = Filters(
            country=str(raw["country"]),
            languages=tuple(raw["languages"]),  # type: ignore[arg-type]
            condition=str(raw["condition"]),
        )
        assert [[link["url"], link["kind"]] for link in links] == [
            list(tam_cardmarket.card_link(name, chosen)) for name in names
        ]
    assert result["links"][0][0]["url"] == OWNER_EXAMPLE
    assert result["codes"] == ["DE/EX/EN+DE", "alle/NM/DE", "DE/PL/alle"]
    assert (
        result["text"]
        == "Land: Deutschland · Sprache: Englisch, Deutsch · Mindestzustand: Excellent"
    )
    assert result["textOther"] == (
        "Land: alle Länder · Sprache: Deutsch · Mindestzustand: Near Mint (Nummer unbelegt)"
    )
    # unknown values fall back to the Owner's default, languages keep only known codes once
    assert result["garbage"] == {"country": "DE", "languages": ["EN", "DE"], "condition": "EX"}
    assert result["notArray"] == {"country": "DE", "languages": ["EN", "DE"], "condition": "EX"}


_VIEW_DOM = r"""
const W = require('./wishlist.js');
function h(tag, props, ...children) {
  const el = { tag, props: props || {}, children: [] };
  el.replaceChildren = (...kids) => { el.children = kids.flat(); };
  el.children = children.flat();
  return el;
}
const text = (el) => (el === null || el === undefined || el === false) ? '' : typeof el !== 'object' ? String(el) : el.children.map(text).join(' ');
const all = (el, out = []) => { if (el && typeof el === 'object') { out.push(el); el.children.forEach((c) => all(c, out)); } return out; };
"""

_VIEW_SCRIPT = (
    _VIEW_DOM
    + r"""
const missing = [
  { card_id: 'e', name: 'Entered Walker', missing: 1 },
  { card_id: 's', name: 'Stale Key', missing: 1 },
  { card_id: 't', name: 'Trend Only', missing: 2 },
  { card_id: 'n', name: 'Near Scryfall', missing: 1 },
  { card_id: 'u', name: 'Unknown Card', missing: 1 },
  { card_id: 'o', name: 'Owned Card', missing: 1 },
  { card_id: 'f', name: 'Fire // Ice', missing: 1 },
];
const answer = { kind: 'Näherung', notice: 'Richtwert, kein Angebot.', rule: 'r', cardmarket_notice: 'Eingetragen: abgelesen.',
  guide_notice: 'ohne Filter.',
  snapshot: { bulk_date: '2026-11-20', date_basis: 'Dateiname', imported_at: 't', stale: false },
  guide_snapshot: { guide_date: '2026-11-20', date_basis: 'createdAt', imported_at: 't', printings_known: 10, printings_matched: 8, name_mismatches: 1, name_check: true, age_days: 2, stale: false },
  cards: [
    { card_id: 'e', name: 'Entered Walker', status: 'value', eur_cents: 999, finish: 'nonfoil', printing: 'ABC 1',
      guide: { low_cents: 45, low_finish: 'nonfoil', low_printing: 'CMM 464', trend_cents: 94 },
      entered: { eur_cents: 1250, price_date: '2026-11-22', filter_code: 'DE/EX/EN+DE', age_days: 0, stale: false } },
    { card_id: 's', name: 'Stale Key', status: 'unknown',
      guide: { low_cents: 200, low_finish: 'foil', low_printing: 'XYZ 7', trend_cents: 300 },
      entered: { eur_cents: 5, price_date: '2026-10-01', filter_code: 'DE/EX/EN+DE', age_days: 52, stale: true } },
    { card_id: 't', name: 'Trend Only', status: 'unknown', guide: { low_cents: null, low_finish: '', low_printing: '', trend_cents: 700 } },
    { card_id: 'n', name: 'Near Scryfall', status: 'value', eur_cents: 150, finish: 'foil', printing: 'MH2 12' },
    { card_id: 'u', name: 'Unknown Card', status: 'unknown', entered: { eur_cents: 0, price_date: '2026-11-22', filter_code: 'DE/EX/EN+DE', age_days: 0, stale: false } },
    { card_id: 'o', status: 'owned' },
    { card_id: 'f', name: 'Fire // Ice', status: 'unknown' },
  ] };
const rows = W.tamPurchaseRows(missing, answer);
const saved = [];
const view = W.tamPurchaseView(h, answer, missing, { sort: 'price-asc', budget: '', onSave: (...args) => { saved.push(args); return Promise.resolve(answer); } });
const links = all(view).filter((el) => el.tag === 'a').map((el) => el.props);
const noGuide = W.tamPurchaseRows(missing, { ...answer, guide_snapshot: null });
const staleAnswer = { ...answer, guide_snapshot: { ...answer.guide_snapshot, stale: true, age_days: 20, name_check: false } };
const staleGuide = W.tamPurchaseRows(missing, staleAnswer);
const staleView = text(W.tamPurchaseView(h, staleAnswer, missing, { sort: 'name', budget: '' }));
const noFlag = W.tamPurchaseRows(missing, { ...answer, guide_snapshot: { ...answer.guide_snapshot, stale: undefined } });
const options = all(view).filter((el) => el.tag === 'option' && ['MT', 'NM', 'EX', 'GD', 'LP', 'PL'].includes(el.props.value)).map((el) => [el.props.value, text(el)]);
const budgetInput = all(view).find((el) => el.props.id === 'tam-zukauf-budget');
const subtotalAtBudget = (value) => {
  budgetInput.props.oninput({ target: { value } });
  return text(all(view).find((el) => el.props.id === 'tam-zukauf-sum'));
};
const subtotals = ['2', '1', ''].map(subtotalAtBudget);
const button = all(view).find((el) => el.tag === 'button' && el.props.class === 'small tam-cm-save');
button.props.onclick();
console.log(JSON.stringify({
  subtotals,
  rows: rows.map((r) => [r.card_id, r.status, r.basis, r.cents]),
  noGuide: noGuide.map((r) => [r.card_id, r.basis, r.cents]),
  staleGuide: staleGuide.map((r) => [r.card_id, r.basis, r.cents]),
  staleView,
  noFlag: noFlag.map((r) => r.basis),
  options,
  asc: W.sortTamRows(rows, 'price-asc').map((r) => r.card_id),
  budget: W.filterTamBudget(rows, 200).rows.map((r) => r.card_id),
  sum: W.tamSumText(W.summarizeTamRows(rows)),
  view: text(view),
  links,
  saved,
}));
"""
)


def test_the_view_uses_entered_then_guide_then_approximation_and_never_a_stale_entry() -> None:
    result = _node(_VIEW_SCRIPT)
    assert isinstance(result, dict)
    assert result["rows"] == [
        ["e", "value", "eingetragen", 1250],  # entered beats the guide (45) and Scryfall (999)
        ["s", "unknown", "preisfuehrer", 200],  # the stale entry (5) is never used
        ["t", "unknown", "preisfuehrer-trend", 700],  # guide without low: its trend
        ["n", "value", "naeherung", 150],  # no guide row: the Scryfall approximation
        ["u", "unknown", None, None],  # an entry of 0 is no value
        ["o", "owned", None, None],
        ["f", "unknown", None, None],
    ]
    # without a loaded price guide its rows are not used
    assert result["noGuide"][:3] == [
        ["e", "eingetragen", 1250],
        ["s", None, None],
        ["t", None, None],
    ]
    assert result["asc"] == ["n", "s", "t", "e", "f", "o", "u"]
    assert result["budget"] == ["s", "n"]
    assert result["sum"] == (
        "Summe (eingetragen, sonst Cardmarket-Preisführer, sonst Näherung): 30,00 € · "
        "1 von 6 Karten mit eingetragenem Preis · 2 Preisführer · 1 Näherung · "
        "2 von 6 Karten ohne Preis · 1 veraltete Einträge (älter als 14 Tage) nicht gezählt · "
        "1 im Besitz (kein Preis)"
    )
    view = str(result["view"])
    assert "Cardmarket DE/EX/EN+DE: 12,50 € (eingetragen am 22.11.2026)" in view
    assert (
        "Cardmarket ab 0,45 € (Trend 0,94 €) · ohne Filter Land/Sprache/Zustand · Stand 20.11.2026 · "
        "CMM 464, Nicht-Foil" in view
    )
    assert (
        "veraltet: Cardmarket DE/EX/EN+DE: 0,05 € (eingetragen am 01.10.2026), älter als 14 Tage, "
        "zählt nicht" in view
    )
    assert "Cardmarket ab unbekannt (Trend 7,00 €)" in view
    assert (
        "Näherung aus Scryfall (Cardmarket-Preisführer, kein Filter Deutschland/Excellent), "
        "Stand 2026-11-20: 1,50 € · MH2 12, Foil" in view
    )
    assert (
        "8 von 10 Drucken zugeordnet, Namen mit der Produktliste geprüft, 1 wegen abweichendem "
        "Namen ausgelassen" in view
    )
    # a price guide older than 14 days: shown and marked, never used; Scryfall steps in
    assert result["staleGuide"][:4] == [
        ["e", "eingetragen", 1250], ["s", None, None], ["t", None, None], ["n", "naeherung", 150],
    ]  # fmt: skip
    stale_view = str(result["staleView"])
    assert "veraltet (älter als 14 Tage), zählt nicht" in stale_view
    assert "veraltet: Cardmarket ab 2,00 € (Trend 3,00 €)" in stale_view
    assert "Namen nicht geprüft (ohne Produktliste)" in stale_view
    # a server without the stale flag is read as stale (fail closed)
    assert result["noFlag"][:3] == ["eingetragen", None, None]
    # only Excellent (from the Owner's link) is a confirmed condition number
    assert result["options"] == [
        ["MT", "Mint (Nummer unbelegt)"], ["NM", "Near Mint (Nummer unbelegt)"],
        ["EX", "Excellent"], ["GD", "Good (Nummer unbelegt)"],
        ["LP", "Light Played (Nummer unbelegt)"], ["PL", "Played (Nummer unbelegt)"],
    ]  # fmt: skip
    assert "Land: Deutschland · Sprache: Englisch, Deutsch · Mindestzustand: Excellent" in view
    assert not re.search(r"(?<![\d.])0,00 €", view)
    links = result["links"]
    assert isinstance(links, list) and len(links) == 6  # every card to buy, none for owned
    for link in links:
        assert link["target"] == "_blank"
        assert link["rel"] == "noopener noreferrer"
        assert link["referrerpolicy"] == "no-referrer"
        assert str(link["href"]).startswith("https://www.cardmarket.com/de/Magic/")
    fire = next(link for link in links if "Search" in str(link["href"]))
    assert fire["href"].endswith("searchString=Fire%20%2F%2F%20Ice")
    assert fire["dataset"] == {"kind": "suche"}
    # saving sends the card, the typed text, the date and the chosen filter code
    assert result["saved"][0][0] == "n" and result["saved"][0][3] == "DE/EX/EN+DE"


_ENTRY_SCRIPT = r"""
const W = require('./wishlist.js');
function h(tag, props, ...children) {
  const el = { tag, props: props || {}, children: [] };
  el.replaceChildren = (...kids) => { el.children = kids.flat(); };
  el.children = children.flat();
  return el;
}
const text = (el) => (el === null || el === undefined || el === false) ? '' : typeof el !== 'object' ? String(el) : el.children.map(text).join(' ');
const entry = (code, extra) => ({ eur_cents: 500, price_date: '2026-11-22', filter_code: code, age_days: 0, stale: false, ...extra });
const missing = ['a', 'b', 'c', 'd'].map((id) => ({ card_id: id, name: 'Card ' + id, missing: 1 }));
const answer = { cards: [
  { card_id: 'a', name: 'Card a', status: 'unknown', entered: entry('DE/EX/alle') },
  { card_id: 'b', name: 'Card b', status: 'unknown', entered: entry('alle/NM/DE', { eur_cents: 700 }) },
  { card_id: 'c', name: 'Card c', status: 'unknown', entered: entry('DE/PL/EN+DE', { eur_cents: 800 }) },
  // a server answer without the stale flag
  { card_id: 'd', name: 'Card d', status: 'unknown', entered: { eur_cents: 900, price_date: '2026-11-22', filter_code: 'DE/EX/EN+DE', age_days: 0 } },
] };
const rows = W.tamPurchaseRows(missing, answer);
console.log(JSON.stringify({
  codes: ['DE/EX/EN+DE', 'DE/EX/alle', 'alle/NM/DE', 'DE/GD/EN', ''].map(W.cmShortCode),
  rows: rows.map((r) => [r.card_id, r.basis, r.cents, Boolean(r.stale)]),
  sum: W.summarizeTamRows(rows),
  view: text(W.tamPurchaseView(h, answer, missing, { sort: 'name', budget: '' })),
}));
"""


def test_an_entry_names_all_its_filters_and_counts_only_with_a_fresh_flag() -> None:
    """Review P3-4 and P3-5(a): the label of an entry names country, condition and language
    (``DE/EX/alle`` never looks like ``DE/EX/EN+DE``), every condition but EX carries "Nummer
    unbelegt"; an entry without the stale flag is not counted (fail closed)."""
    result = _node(_ENTRY_SCRIPT)
    assert isinstance(result, dict)
    assert result["codes"] == [
        "DE/EX/EN+DE",
        "DE/EX/alle Sprachen",
        "alle Länder/NM/DE (Nummer unbelegt)",
        "DE/GD/EN (Nummer unbelegt)",
        "?/?/Sprache ? (Nummer unbelegt)",
    ]
    view = str(result["view"])
    assert "Cardmarket DE/EX/alle Sprachen: 5,00 € (eingetragen am 22.11.2026)" in view
    assert "Cardmarket alle Länder/NM/DE (Nummer unbelegt): 7,00 € (eingetragen am" in view
    assert "Cardmarket DE/PL/EN+DE (Nummer unbelegt): 8,00 € (eingetragen am" in view
    assert "Cardmarket DE/EX: " not in view
    assert result["rows"] == [
        ["a", "eingetragen", 500, False],
        ["b", "eingetragen", 700, False],
        ["c", "eingetragen", 800, False],
        ["d", None, None, True],  # no flag: shown as stale, never counted
    ]
    assert result["sum"]["stale"] == 1 and result["sum"]["sumCents"] == 2000
    assert "veraltet: Cardmarket DE/EX/EN+DE: 9,00 €" in view


_ABSENT_SCRIPT = r"""
const W = require('./wishlist.js');
function h(tag, props, ...children) {
  const el = { tag, props: props || {}, children: [] };
  el.replaceChildren = (...kids) => { el.children = kids.flat(); };
  el.children = children.flat();
  return el;
}
const text = (el) => (el === null || el === undefined || el === false) ? '' : typeof el !== 'object' ? String(el) : el.children.map(text).join(' ');
const missing = [
  { card_id: 'p', name: 'Priced Card', missing: 1 },
  { card_id: 'u', name: 'Unknown Card', missing: 1 },
  { card_id: 'o', name: 'Owned Card', missing: 1 },
  { card_id: 'a1', name: 'Unsaved Alpha', missing: 1 },
  { card_id: 'a2', name: 'Unsaved Beta', missing: 1 },
];
const answer = {
  snapshot: { bulk_date: '2026-12-10', stale: false },
  cards: [
    { card_id: 'p', name: 'Priced Card', status: 'value', eur_cents: 400, finish: 'nonfoil', printing: 'SYN 1' },
    { card_id: 'u', name: 'Unknown Card', status: 'unknown' },
    { card_id: 'o', status: 'owned' },
  ],
};
const rows = W.tamPurchaseRows(missing, answer);
const summary = W.summarizeTamRows(rows);
const budget = W.filterTamBudget(rows, 500);
const noBudget = W.filterTamBudget(rows, null);
const view = text(W.tamPurchaseView(h, answer, missing, { sort: 'name', budget: '5' }));
console.log(JSON.stringify({
  statuses: rows.map((r) => [r.card_id, r.status]),
  summary,
  sumText: W.tamSumText(summary),
  budget: {
    ids: budget.rows.map((r) => r.card_id),
    hiddenOver: budget.hiddenOver,
    hiddenUnknown: budget.hiddenUnknown,
    hiddenOwned: budget.hiddenOwned,
    hiddenAbsent: budget.hiddenAbsent,
    active: budget.active,
  },
  noBudgetHiddenAbsent: noBudget.hiddenAbsent,
  view,
}));
"""


def test_absent_cards_are_counted_apart_from_unknown_in_summary_and_budget() -> None:
    """#1747(d): cards not in the saved deck (status 'absent') are never counted as 'ohne Preis'
    in summarizeTamRows, tamSumText or filterTamBudget."""
    result = _node(_ABSENT_SCRIPT)
    assert isinstance(result, dict)
    assert result["statuses"] == [
        ["p", "value"],
        ["u", "unknown"],
        ["o", "owned"],
        ["a1", "absent"],
        ["a2", "absent"],
    ]
    summary = result["summary"]
    assert summary["total"] == 2  # only p and u; owned and absent excluded
    assert summary["priced"] == 1
    assert summary["without"] == 1  # only u, NOT a1/a2
    assert summary["owned"] == 1
    assert summary["absent"] == 2
    assert summary["sumCents"] == 400
    sum_text = str(result["sumText"])
    assert "1 von 2 Karten ohne Preis" in sum_text
    assert "1 im Besitz (kein Preis)" in sum_text
    assert "2 nicht im gespeicherten Deck (kein Preis)" in sum_text
    assert result["budget"] == {
        "ids": ["p"],
        "hiddenOver": 0,
        "hiddenUnknown": 1,
        "hiddenOwned": 1,
        "hiddenAbsent": 2,
        "active": True,
    }
    assert result["noBudgetHiddenAbsent"] == 0
    view = str(result["view"])
    assert (
        "Budgetfilter: 0 Karten über dem Höchstwert, 1 Karten ohne Preis, "
        "2 nicht im gespeicherten Deck und 1 im Besitz ausgeblendet." in view
    )


# --- download --------------------------------------------------------------------------------


class _Handler(BaseHTTPRequestHandler):
    answers: ClassVar[dict[str, tuple[int, bytes]]] = {}
    seen: ClassVar[list[tuple[str, str]]] = []
    raw: ClassVar[dict[str, bytes]] = {}  # bytes sent instead of an HTTP answer
    lengths: ClassVar[dict[str, str]] = {}  # a Content-Length that differs from the body

    def do_GET(self) -> None:
        _Handler.seen.append((self.path, str(self.headers.get("User-Agent"))))
        if self.path in _Handler.raw:
            self.wfile.write(_Handler.raw[self.path])
            return
        status, body = _Handler.answers.get(self.path, (404, b""))
        self.send_response(status)
        if status in (301, 302):
            self.send_header("Location", "/elsewhere")
        self.send_header("Content-Length", _Handler.lengths.get(self.path, str(len(body))))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        return


@pytest.fixture
def server() -> Iterator[str]:
    _Handler.answers = {}
    _Handler.seen = []
    _Handler.raw = {}
    _Handler.lengths = {}
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _local(base: str) -> object:
    """http_get against the local test server instead of the Cardmarket host."""

    def get(url: str) -> bytes:
        return tam_cardmarket.http_get(url.replace(tam_cardmarket.DOWNLOAD_BASE, base + "/"))

    return get


def test_download_asks_once_per_file_with_an_honest_agent_and_reuses_a_fresh_copy(
    server: str, tmp_path: Path
) -> None:
    _Handler.answers = {
        "/priceGuide/price_guide_1.json": (200, b'{"priceGuides": []}'),
        "/productList/products_singles_1.json": (200, b'{"products": []}'),
    }
    report = tam_cardmarket.download(tmp_path, get=_local(server))  # type: ignore[arg-type]
    assert [r["from"] for r in report.values()] == ["download", "download"]
    assert [path for path, _agent in _Handler.seen] == [
        "/priceGuide/price_guide_1.json",
        "/productList/products_singles_1.json",
    ]
    assert {agent for _path, agent in _Handler.seen} == {tam_cardmarket.USER_AGENT}
    assert "privat" in tam_cardmarket.USER_AGENT and "Mozilla" not in tam_cardmarket.USER_AGENT
    assert (tmp_path / "price_guide_1.json").read_bytes() == b'{"priceGuides": []}'
    # a copy younger than 24 hours: no request
    again = tam_cardmarket.download(tmp_path, get=_local(server))  # type: ignore[arg-type]
    assert [r["from"] for r in again.values()] == ["cache", "cache"]
    assert len(_Handler.seen) == 2
    # one copy older than 24 hours: only that file is asked again
    old = time.time() - tam_cardmarket.CACHE_SECONDS - 60
    os.utime(tmp_path / "products_singles_1.json", (old, old))
    third = tam_cardmarket.download(tmp_path, get=_local(server))  # type: ignore[arg-type]
    assert [r["from"] for r in third.values()] == ["cache", "download"]
    assert len(_Handler.seen) == 3


@pytest.mark.parametrize("status", [403, 429, 503, 404, 302, 204])
def test_any_answer_but_200_stops_before_the_next_file(
    server: str, tmp_path: Path, status: int
) -> None:
    _Handler.answers = {
        "/priceGuide/price_guide_1.json": (
            status,
            b"<html>Attention Required! | Cloudflare</html>",
        ),
        "/productList/products_singles_1.json": (200, b'{"products": []}'),
    }
    with pytest.raises(tam_cardmarket.DownloadFailed, match="gestoppt"):
        tam_cardmarket.download(tmp_path, get=_local(server))  # type: ignore[arg-type]
    # the redirect is not followed and the second file is never asked
    assert [path for path, _agent in _Handler.seen] == ["/priceGuide/price_guide_1.json"]
    assert not (tmp_path / "price_guide_1.json").exists()


def test_the_download_asks_no_other_address(tmp_path: Path) -> None:
    with pytest.raises(tam_cardmarket.DownloadFailed, match="nur die Cardmarket-Downloads"):
        tam_cardmarket.download(
            tmp_path, urls={"x.json": "https://www.cardmarket.com/de/Magic/Cards/Sol-Ring"}
        )
    assert list(tmp_path.iterdir()) == []
    assert set(tam_cardmarket.DOWNLOADS.values()) == {
        "https://downloads.s3.cardmarket.com/productCatalog/priceGuide/price_guide_1.json",
        "https://downloads.s3.cardmarket.com/productCatalog/productList/products_singles_1.json",
    }


def test_a_refusal_is_noted_and_no_request_follows_for_a_day(server: str, tmp_path: Path) -> None:
    _Handler.answers = {
        "/priceGuide/price_guide_1.json": (429, b""),
        "/productList/products_singles_1.json": (200, b'{"products": []}'),
    }
    start = time.time()
    with pytest.raises(tam_cardmarket.DownloadFailed, match="HTTP 429"):
        tam_cardmarket.download(tmp_path, get=_local(server), now=start)  # type: ignore[arg-type]
    assert (tmp_path / tam_cardmarket.FAILURE_FILE).is_file()
    _Handler.answers["/priceGuide/price_guide_1.json"] = (200, b'{"priceGuides": []}')
    later = start + tam_cardmarket.CACHE_SECONDS - 60
    with pytest.raises(tam_cardmarket.DownloadFailed, match="kein neuer Abruf"):
        tam_cardmarket.download(tmp_path, get=_local(server), now=later)  # type: ignore[arg-type]
    assert len(_Handler.seen) == 1  # the second call asked nothing
    # a day later both files are asked again and the note is gone
    day_after = start + tam_cardmarket.CACHE_SECONDS + 60
    report = tam_cardmarket.download(tmp_path, get=_local(server), now=day_after)  # type: ignore[arg-type]
    assert [r["from"] for r in report.values()] == ["download", "download"]
    assert not (tmp_path / tam_cardmarket.FAILURE_FILE).exists()


def test_the_download_folder_never_lies_in_the_repository() -> None:
    inside = Path(__file__).resolve().parents[2] / "data" / "cardmarket-guard"
    assert not inside.exists()  # never delete a folder this test did not create
    try:
        with pytest.raises(tam_cardmarket.DownloadFailed, match="nicht im Repository"):
            tam_cardmarket.download(inside, get=lambda url: b"{}")
        assert not inside.exists()
    finally:
        # review P3-6: a broken guard must not leave the folder in the repository tree
        shutil.rmtree(inside, ignore_errors=True)


_BOTH_OK = {
    "/priceGuide/price_guide_1.json": (200, b'{"priceGuides": []}'),
    "/productList/products_singles_1.json": (200, b'{"products": []}'),
}


def test_a_broken_status_line_is_a_noted_failure(server: str, tmp_path: Path) -> None:
    """Review P2-1: an answer without a valid status line stops like a refusal: noted, and the
    next run asks nothing for 24 hours."""
    _Handler.answers = dict(_BOTH_OK)
    _Handler.raw = {"/priceGuide/price_guide_1.json": b"XYZ 200 OK\r\n\r\n{}"}
    with pytest.raises(tam_cardmarket.DownloadFailed, match="BadStatusLine"):
        tam_cardmarket.download(tmp_path, get=_local(server))  # type: ignore[arg-type]
    assert (tmp_path / tam_cardmarket.FAILURE_FILE).is_file()
    with pytest.raises(tam_cardmarket.DownloadFailed, match="kein neuer Abruf"):
        tam_cardmarket.download(tmp_path, get=_local(server))  # type: ignore[arg-type]
    assert [path for path, _agent in _Handler.seen] == ["/priceGuide/price_guide_1.json"]
    assert not (tmp_path / "price_guide_1.json").exists()


@pytest.mark.parametrize("declared", ["11", "1000", "abc", "\u00b2"])
def test_a_cut_off_transfer_is_a_noted_failure_not_a_copy(
    server: str, tmp_path: Path, declared: str
) -> None:
    """Review P3-2 & #1759: a body shorter than its Content-Length (even by 1 byte) or an
    unreadable / non-ASCII Content-Length is no copy to keep for 24 hours."""
    _Handler.answers = dict(_BOTH_OK)
    _Handler.answers["/priceGuide/price_guide_1.json"] = (200, b"0123456789")
    _Handler.lengths = {"/priceGuide/price_guide_1.json": declared}
    with pytest.raises(tam_cardmarket.DownloadFailed, match="unvollständige Übertragung"):
        tam_cardmarket.download(tmp_path, get=_local(server))  # type: ignore[arg-type]
    assert not (tmp_path / "price_guide_1.json").exists()
    with pytest.raises(tam_cardmarket.DownloadFailed, match="kein neuer Abruf"):
        tam_cardmarket.download(tmp_path, get=_local(server))  # type: ignore[arg-type]
    assert len(_Handler.seen) == 1


@pytest.mark.parametrize("declared", ["\u00b2", "\u0661\u0660", "11"])
def test_http_get_rejects_non_ascii_and_off_by_one_content_length_as_download_failed(
    monkeypatch: pytest.MonkeyPatch, declared: str
) -> None:
    """#1759: non-ASCII digits (superscript 2, Arabic-Indic digits) and off-by-one Content-Length
    raise DownloadFailed, never ValueError or silent acceptance."""

    class _FakeResponse:
        status = 200

        def __init__(self) -> None:
            self.headers = {"Content-Length": declared}

        def read(self, _limit: int) -> bytes:
            return b"0123456789"

        def __enter__(self) -> _FakeResponse:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    class _FakeOpener:
        def open(self, _request: object, *, timeout: float) -> _FakeResponse:
            assert timeout > 0
            return _FakeResponse()

    monkeypatch.setattr(tam_cardmarket, "_OPENER", _FakeOpener())
    with pytest.raises(tam_cardmarket.DownloadFailed, match="unvollständige Übertragung"):
        tam_cardmarket.http_get("https://example.invalid/price_guide_1.json")


@pytest.mark.parametrize("note", ["{kaputt", '{"at": "%s", "reason": "x"}', "[1, 2]"])
def test_an_unreadable_note_blocks_only_for_a_day_from_its_file_time(
    server: str, tmp_path: Path, note: str
) -> None:
    """Review P3-7: an unreadable note (or one dated in the future) still blocks (fail closed),
    says so honestly and lapses 24 hours after the file was written, never for good."""
    _Handler.answers = dict(_BOTH_OK)
    start = time.time()
    failure = tmp_path / tam_cardmarket.FAILURE_FILE
    failure.write_text(note.replace("%s", str(start + 1e9)), encoding="utf-8")
    with pytest.raises(tam_cardmarket.DownloadFailed, match="unlesbar") as refused:
        tam_cardmarket.download(tmp_path, get=_local(server), now=start)  # type: ignore[arg-type]
    hours = re.search(r"noch etwa (\d+) h", str(refused.value))
    assert hours is not None and 1 <= int(hours.group(1)) <= 24
    assert _Handler.seen == []
    old = start - tam_cardmarket.CACHE_SECONDS - 60
    os.utime(failure, (old, old))
    report = tam_cardmarket.download(tmp_path, get=_local(server), now=start)  # type: ignore[arg-type]
    assert [r["from"] for r in report.values()] == ["download", "download"]
    assert not failure.exists()


def test_budgeted_purchase_subtotal_counts_visible_rows_out_of_all_rows() -> None:
    result = _node(_VIEW_SCRIPT)
    assert isinstance(result, dict)
    matched, empty, unfiltered = result["subtotals"]
    assert "Showing 2 of 7 card rows" in matched and "3,50 €" in matched
    assert "Showing 0 of 7 card rows" in empty and "unbekannt" in empty
    assert "Showing" not in unfiltered and "30,00 €" in unfiltered


def test_budget_edits_update_one_persistent_polite_status() -> None:
    result = _node(
        _VIEW_DOM
        + r"""
const missing = ['A', 'B', 'C'].map((name) => ({card_id: name, name, missing: 1}));
const cards = [
  {card_id: 'A', status: 'value', eur_cents: 200},
  {card_id: 'B', status: 'value', eur_cents: 1200},
  {card_id: 'C', status: 'unknown'},
];
const view = W.tamPurchaseView(h, {snapshot: {bulk_date: '2026-12-10', stale: false}, cards}, missing, {});
const status = () => all(view).find((node) => node.props.role === 'status');
const input = () => all(view).find((node) => node.props.id === 'tam-zukauf-budget');
const live = status();
const budget = input();
const edits = ['5', '1', 'invalid', ''].map((value) => {
  budget.props.oninput({target: {value}});
  return {message: text(status()), stable: live === status() && budget === input()};
});
console.log(JSON.stringify({kind: live?.props.role, edits}));
"""
    )
    assert result.get("kind") == "status"
    assert all(edit["stable"] for edit in result["edits"])
    assert [edit["message"] for edit in result["edits"]] == [
        "Showing 1 of 3 card rows. Known subtotal: 2,00 €.",
        "Showing 0 of 3 card rows. Known subtotal: unknown.",
        "Invalid budget. Filter off. Showing 3 of 3 card rows. Known subtotal: 14,00 €.",
        "Filter off. Showing 3 of 3 card rows. Known subtotal: 14,00 €.",
    ]


def test_manual_purchase_saves_keep_submission_order_and_survive_redraw() -> None:
    result = _node(
        _VIEW_DOM
        + r"""
const missing = ['A', 'B'].map((name) => ({card_id: name, name, missing: 1}));
const snapshot = (a, b) => ({snapshot: {bulk_date: '2026-12-10', stale: false}, cards: [a, b].map((cents, i) => ({
  card_id: ['A', 'B'][i], status: cents ? 'value' : 'unknown', eur_cents: cents,
}))});
const requests = [];
const view = W.tamPurchaseView(h, snapshot(null, null), missing, {
  onSave: (id, price, date, filters) => new Promise((resolve, reject) =>
    requests.push({id, price, date, filters, resolve, reject})),
});
const byId = (id) => all(view).find((node) => node.props.id === id);
const subtotal = () => text(byId('tam-zukauf-sum'));
const edit = (name, value) => {
  const row = all(view).find((node) => node.props.dataset?.cardId === name);
  const items = all(row);
  const input = items.find((node) => node.props.class === 'tam-cm-price');
  input.value = value;
  items.find((node) => node.props.class === 'small tam-cm-save').props.onclick();
  return input;
};
const tick = () => new Promise((resolve) => setImmediate(resolve));
(async () => {
  const first = edit('A', '2');
  edit('A', '3');
  edit('B', '4');
  await tick();
  const ordered = requests.length === 1;
  if (!ordered) {
    requests[2].resolve(snapshot(3_00, 4_00));
    await tick();
    requests[0].resolve(snapshot(2_00, null));
    await tick();
    console.log(JSON.stringify({ordered, staleSubtotal: subtotal()}));
    return;
  }
  requests[0].resolve(snapshot(2_00, null));
  await tick();
  const stableInput = all(view).includes(first) && first.value === '3';
  const budget = byId('tam-zukauf-budget');
  budget.props.oninput({target: {value: '1'}});
  const duringSave = subtotal();
  requests[1].resolve(snapshot(3_00, null));
  await tick();
  requests[2].reject(new Error('offline'));
  await tick();
  const failureShown = text(all(view).find((node) => node.props.class === 'note tam-save-errors')).includes('offline');
  budget.props.oninput({target: {value: ''}});
  edit('B', '4');
  await tick();
  requests[3].resolve(snapshot(3_00, 4_00));
  await tick();
  console.log(JSON.stringify({
    ordered, stableInput, duringSave, failureShown, subtotal: subtotal(),
    calls: requests.map(({id, price}) => [id, price]),
  }));
})().catch((error) => { console.error(error); process.exitCode = 1; });
"""
    )
    assert result["ordered"] is True, result
    assert result["stableInput"] is True
    assert "Showing 0 of 2 card rows" in result["duringSave"]
    assert result["failureShown"] is True
    assert "7,00 €" in result["subtotal"]
    assert result["calls"] == [["A", "2"], ["A", "3"], ["B", "4"], ["B", "4"]]


def test_modal_reopen_observes_every_queued_save_before_reading_prices() -> None:
    result = _node(
        _VIEW_DOM
        + r"""
const missing = [{card_id: 'A', name: 'A', missing: 1}];
let persisted = 0;
const snapshot = () => ({snapshot: {bulk_date: '2026-12-10', stale: false}, cards: [{
  card_id: 'A', status: persisted ? 'value' : 'unknown', eur_cents: persisted,
}]});
const requests = [];
const onSave = (_id, price) => new Promise((resolve) => requests.push(() => {
  persisted = Number(price) * 100;
  resolve(snapshot());
}));
const save = (view, value) => {
  all(view).find((node) => node.props.class === 'tam-cm-price').value = value;
  all(view).find((node) => node.props.class === 'small tam-cm-save').props.onclick();
};
const tick = () => new Promise((resolve) => setImmediate(resolve));
(async () => {
  const firstView = W.tamPurchaseView(h, snapshot(), missing, {onSave});
  save(firstView, '1');
  save(firstView, '2');
  let reopened = null;
  void W.settleTamSaves().then(() => { reopened = W.tamPurchaseView(h, snapshot(), missing, {onSave}); });
  await tick();
  const before = !reopened && requests.length === 1;
  requests[0]();
  await tick();
  const during = !reopened && requests.length === 2;
  requests[1]();
  await tick();
  const openingSubtotal = text(all(reopened).find((node) => node.props.id === 'tam-zukauf-sum'));
  save(reopened, '3');
  await tick();
  requests[2]();
  await W.settleTamSaves();
  console.log(JSON.stringify({before, during, openingSubtotal, persisted}));
})().catch((error) => { console.error(error); process.exitCode = 1; });
"""
    )
    assert result["before"] is True
    assert result["during"] is True
    assert "2,00 €" in result["openingSubtotal"]
    assert result["persisted"] == 300


def test_stale_purchase_open_and_queued_write_keep_their_deck_scope() -> None:
    result = _node(
        _VIEW_DOM
        + r"""
const source = require('node:fs').readFileSync('./app.js', 'utf8');
const open = source.slice(source.indexOf('async function openTamPurchase('),
  source.indexOf('function findCardByNameOrId'));
const close = source.slice(source.indexOf('function closeModal() {'), source.indexOf('async function openCard('));
const box = {firstElementChild: null, replaceChildren(first) {this.firstElementChild = first;}};
const shell = {hidden: true};
const $ = (id) => id === 'modal-box' ? box : shell;
const COMMANDER = 'Tam, the Possibility';
const state = {deckId: 'tam', branch: 'main', baseRevision: 'one', changeSeq: 0, tab: 'list', includeUnowned: true,
  byId: new Map([['A',{card_id:'A', name:'Card A', owned:0, in_collection:false}]])};
let branchLoading = 0, loadSeq = 0;
const entries = () => [{card_id: 'A', quantity: 1, zone: 'main'}];
const reads = [], writes = [];
const api = (path, method, body) => new Promise((resolve, reject) =>
  (path.endsWith('cardmarket-eintrag') ? writes : reads).push({body, resolve, reject}));
const fail = (error) => { throw error; };
const localStorage = {getItem: () => null};
const buildCopy = (en) => en;
let finderCloses = 0;
const StudioTamAbilities = {closed: () => {finderCloses += 1;}};
const StudioWishlist = {...W, tamPurchaseView: (_h, answer, _rows, view) => ({answer, view})};
const [show, hide] = eval(open + '\n' + close + '\n[openTamPurchase, closeModal]');
const ownership = {missingCards: [{card_id: 'A'}]};
const tick = () => new Promise((resolve) => setImmediate(resolve));
(async () => {
  const oldest = show(ownership);
  await tick();
  const newer = show(ownership);
  await tick();
  reads[1].resolve('newest');
  await newer;
  reads[0].resolve('stale');
  await oldest;
  const kept = box.firstElementChild.answer;
  const {view} = box.firstElementChild;

  hide();
  const dismissed = show(ownership);
  await tick();
  hide();
  reads[2].resolve('dismissed');
  await dismissed;
  const afterDismiss = box.firstElementChild.answer;
  const hidden = shell.hidden;

  const oldRevision = show(ownership);
  await tick();
  state.baseRevision = 'two';
  reads[3].resolve('old revision');
  await oldRevision;
  const afterRevision = box.firstElementChild.answer;

  state.deckId = 'different-tam';
  state.branch = 'other';
  const submitted = view.onSave('A', '3', '2026-11-25', 'DE/EX/alle');
  writes[0].resolve({});
  await tick();
  reads[4].reject(new Error('offline'));
  const missedRead = await submitted.catch((error) => error.tamRefreshFailed === true);
  console.log(JSON.stringify({kept, hidden, afterDismiss, afterRevision, finderCloses,
    write: writes[0].body, refreshed: reads[4].body, missedRead}));
})().catch((error) => { console.error(error); process.exitCode = 1; });
"""
    )
    assert result == {
        "kept": "newest",
        "hidden": True,
        "afterDismiss": "newest",
        "afterRevision": "newest",
        "finderCloses": 2,
        "write": {
            "deck_id": "tam",
            "branch": "main",
            "commander": "Tam, the Possibility",
            "card_id": "A",
            "eur_text": "3",
            "entered_on": "2026-11-25",
            "filter_code": "DE/EX/alle",
        },
        "refreshed": {
            "deck_id": "tam",
            "branch": "main",
            "commander": "Tam, the Possibility",
            "card_ids": ["A"],
        },
        "missedRead": True,
    }


def test_purchase_open_rejects_reloaded_or_adopted_draft_but_accepts_its_own_sync() -> None:
    result = _node(
        _VIEW_DOM
        + r"""
const source = require('node:fs').readFileSync('./app.js', 'utf8');
const read = (a, b) => source.slice(source.indexOf(a), source.indexOf(b, source.indexOf(a)));
const code = [
  read('async function openTamPurchase(', 'function findCardByNameOrId('),
  read('let syncQueue = Promise.resolve();', 'document.addEventListener("visibilitychange"'),
  read('function loadEnded() {', 'function loadRefused('),
  read('const cardsKey =', 'const DRAFT_CHANGED_TEXT ='),
  read('async function loadBranch(target', '// The saved state of `branch` now'),
].join('\n');
const COMMANDER = 'Tam, the Possibility';
const testCards = id => [{zone: 'commander', card_id: 'tam', quantity: 1}, {zone: 'main', card_id: id, quantity: 1}];
function session(options = {}) {
  let deckCards = testCards('card-A'), draft = null;
  let loadSeq = 0, branchLoading = 0, loadFailed = false, failedTarget = null, committing = false;
  const state = {
    deckId: 'tam', baseRevision: 'same-main', branch: 'main', changeSeq: 11, commanderIds: ['tam'],
    byId: new Map([['tam', {card_id: 'tam', owned: 1}], ['card-A', {card_id:'card-A', name:'Card A', owned:0, in_collection:false}]]),
    savedSeq: options.write ? 10 : 11, tab: 'list', includeUnowned: true,
    draftUpdatedAt: '', dirty: Boolean(options.write), needsDraftPut: Boolean(options.write),
    decks: [{deck_id: 'tam', branches: [{branch: 'main', revision_id: 'same-main'}, {branch: 'other', revision_id: 'different'}]}],
  };
  const box = {firstElementChild: null, replaceChildren(first) {this.firstElementChild = first;}};
  const shell = {hidden: true};
  const $ = id => id === 'modal-box' ? box : shell;
  const document = {hidden: false};
  const StudioUI = {englishError: () => 'draft conflict'};
  const StudioWishlist = {...W, tamPurchaseView: (_h, answer, rows) => ({answer, ids: rows.map(r => r.card_id)})};
  const localStorage = {getItem: () => null};
  const notice = [], reads = [];
  const fail = error => {throw error;};
  const toast = line => {notice.push(line);};
  const buildCopy = en => en;
  const noop = () => {};
  const closeModal = noop;
  // A successful pool load makes each projected card addressable by ID.
  let ensure = async (rows) => {
    for (const {card_id} of rows) if (!state.byId.has(card_id)) state.byId.set(card_id, {card_id, name:"Test "+card_id, owned:0, in_collection:false});
  };
  const ensureUnownedLoadedFor = rows => ensure(rows);
  const loadPool = () => ensureUnownedLoadedFor(testCards('card-X'));
  const renderSaveState = noop, renderHeader = noop, renderDeck = noop, renderDeckSelects = noop;
  const renderAll = noop, rememberVariant = noop, bindTamAbilityDeck = noop;
  const activeTamAbilityDeck = () => true;
  const entries = () => deckCards;
  const useCards = cards => {deckCards = cards;};
  const api = async (path, method, data) => {
    if (path === '/api/tam/zukauf-richtwerte') return new Promise(resolve => reads.push({resolve, ids: data.card_ids}));
    if (path === '/api/check') return {issues: [], roles: {}, shape: {lands: 0, creatures: 0,
      types: {}, pips: {}, mana_sources: {}, curve: Object.fromEntries([...Array(8).keys()].map(i=>[i,0]))}};
    if (path.endsWith('/branches/main/draft') && method === 'PUT') {
      if (options.write === 'conflict') throw Object.assign(new Error('conflict'), {status: 409});
      draft = {updated_at: 'own-stamp', base_revision_id: data.base_revision_id, cards: data.cards};
      return {saved: true, updated_at: draft.updated_at};
    }
    if (path.endsWith('/branches/main/draft')) return {draft};
    if (path.endsWith('/branches/other/draft')) return {draft: null};
    if (path.startsWith('/api/revisions/')) return {cards: testCards(path.endsWith('same-main') ? 'card-A' : 'card-X')};
    if (path.includes('/play-notes?')) return [];
    throw Error(`unhandled ${method} ${path}`);
  };
  const [open, load, adopt] = eval(code + '\n[openTamPurchase, loadBranch, adoptForeignDraft]');
  return {
    state, box, shell, notice, reads, load, adopt,
    open: () => open({missingCards: deckCards.slice(1).map(row => ({...row, missing: row.quantity}))}),
    currentCard: () => deckCards[1].card_id,
    bought: () => {
      state.byId.set('card-A', {card_id: 'card-A', oracle_id: 'oA', owned: 1});
      draft = {updated_at: 'bought', base_revision_id: 'same-main', cards: testCards('scryfall:oA')};
    },
    brokenDraft: () => {draft = {updated_at: 'broken', base_revision_id: 'same-main', cards: testCards('card-B').slice(1)};},
    noPool: () => {state.includeUnowned = false; ensure = async () => {};},
    target: () => failedTarget,
    foreignDraft: () => {draft = {updated_at: 'foreign-stamp', base_revision_id: 'same-main', cards: testCards('card-B')};},
  };
}
const tick = () => new Promise(resolve => setImmediate(resolve));
(async () => {
  const away = session();
  const old = away.open(); await tick();
  await away.load({branch: 'other'});
  const switched = [away.state.branch, away.currentCard()];
  await away.load({branch: 'main'});
  away.reads[0].resolve('old'); await old;
  const epoch = [away.shell.hidden, away.state.baseRevision, away.state.changeSeq, away.state.draftUpdatedAt];

  const adoption = session();
  const stale = adoption.open(); await tick();
  adoption.foreignDraft(); await adoption.adopt();
  adoption.reads[0].resolve('stale'); await stale;
  const staleHidden = adoption.shell.hidden;
  const next = adoption.open(); await tick();
  adoption.reads[1].resolve('new'); await next;
  const adopted = [adoption.reads[0].ids, adoption.reads[1].ids, adoption.currentCard(),
    adoption.box.firstElementChild.ids, adoption.state.changeSeq];
  const own = session({write: 'success'});
  const synced = own.open(); await tick();
  own.reads[0]?.resolve('fresh'); await synced;

  const conflicted = session({write: 'conflict'});
  const unsaved = conflicted.open(); await tick();
  conflicted.reads[0]?.resolve('not persisted'); await unsaved;
  // a planned purchase that is owned by now: opening it and coming back to the tab is no conflict
  const bought = session(); bought.bought();
  await bought.load(); await bought.adopt();
  const purchase = [bought.currentCard(), Boolean(bought.state.draftConflict)];
  // only a draft that can never load is offered for discarding, not one missing from the pool
  const refusal = async page => { try { await page.load(); return 'loaded'; } catch { return Boolean(page.target().brokenDraft); } };
  const broken = session(); broken.brokenDraft();
  const missing = session(); missing.noPool(); missing.foreignDraft();
  const discardable = [await refusal(broken), await refusal(missing)];
  console.log(JSON.stringify({purchase, discardable, switched, epoch, adopted, staleHidden,
    own: [own.reads.length, own.box.firstElementChild?.answer, own.state.draftUpdatedAt, own.state.needsDraftPut],
    blocked: [conflicted.reads.length, conflicted.shell.hidden, conflicted.state.draftConflict, conflicted.notice.length],
  }));
})().catch(error => {console.error(error); process.exitCode = 1;});
"""
    )
    assert result == {
        "purchase": ["card-A", False],
        "discardable": [True, False],
        "switched": ["other", "card-X"],
        "epoch": [True, "same-main", 11, ""],
        "adopted": [["card-A"], ["card-B"], "card-B", ["card-B"], 11],
        "staleHidden": True,
        "own": [1, "fresh", "own-stamp", False],
        "blocked": [0, True, True, 1],
    }


def test_later_full_purchase_read_resolves_only_refreshed_save_warnings() -> None:
    result = _node(
        _VIEW_DOM
        + r"""
globalThis.StudioUI = {workspaceText: en => en, englishError: error => error.detail};
const missing = ['A', 'B', 'C'].map(name => ({card_id: name, name, missing: 1}));
const snapshot = values => ({snapshot: {bulk_date: '2026-12-10', stale: false}, cards: Object.entries(values).map(([card_id, eur_cents]) => ({card_id, status: 'value', eur_cents}))});
const requests = [];
const view = W.tamPurchaseView(h, snapshot({A: 100, B: 100, C: 100}), missing, {
  onSave: id => new Promise((resolve, reject) => requests.push({id, resolve, reject})),
});
const message = id => text(all(all(view).find(node => node.props.dataset?.cardId === id))
  .find(node => node.props.class === 'note tam-cm-message'));
const summary = () => text(all(view).find(node => node.props.class === 'note tam-save-errors'));
const save = id => all(all(view).find(node => node.props.dataset?.cardId === id))
  .find(node => node.props.class === 'small tam-cm-save').props.onclick();
const tick = () => new Promise(resolve => setImmediate(resolve));
(async () => {
  save('A'); requests[0].reject({tamRefreshFailed: true}); await tick();
  save('C'); requests[1].reject({detail: 'Write refused'}); await tick();
  const first = [message('A').includes('Reopen'), summary().includes('C: Not saved: Write refused')];
  save('B'); requests[2].resolve(snapshot({B: 200, C: 100})); await tick();
  const incomplete = summary().includes('A: The price was saved');
  save('B'); requests[3].resolve(snapshot({A: 300, B: 300, C: 100})); await tick();
  console.log(JSON.stringify({first, incomplete, final: [message('A'), message('C'),
    summary().includes('A:'), summary().includes('C: Not saved: Write refused'),
    text(all(view).find(node => node.props.id === 'tam-zukauf-sum')).includes('7,00 €')]}));
})().catch(error => {console.error(error); process.exitCode = 1;});
"""
    )
    assert result == {
        "first": [True, True],
        "incomplete": True,
        "final": ["Saved.", "Not saved: Write refused", False, True, True],
    }


@pytest.mark.parametrize("scenario", ["late", "early", "failed", "overlap", "different-load"])
def test_purchase_launcher_waits_for_the_applied_foreign_draft(scenario: str) -> None:
    result = _node(
        f"const scenario = {json.dumps(scenario)};\n"
        + r"""
const fs = require('node:fs');
const assert = require('node:assert/strict');
const source = fs.readFileSync('./app.js', 'utf8');
const read = (a, b) => source.slice(source.indexOf(a), source.indexOf(b, source.indexOf(a)));
const COMMANDER = 'Tam, the Possibility';
const StudioWishlist = require('./wishlist.js');
const tick = () => new Promise(resolve => setImmediate(resolve));
const entry = (id, zone = 'main') => ({card_id: id, quantity: 1, zone});
const deck = id => [entry('tam', 'commander'), entry(id)];
const unowned = id => [id, {card_id: id, name: "Test " + id, owned: 0, in_collection: false}];
let deckCards = deck('card-A'), draftEntries = deck('card-B'), stamp = 'stamp-1';
const state = {
  deckId: 'tam', branch: 'main', baseRevision: 'same-rev', savedSeq: 11, changeSeq: 11,
  tab: 'list', includeUnowned: false, needsDraftPut: false, draftUpdatedAt: 'stamp-0',
  tamPurchaseIntent: 3, byId: new Map([unowned('card-A'), ['tam', {card_id:'tam', owned:1}]]),
  issues: [], commanderIds: [],
};
let loadSeq = 0, branchLoading = 0, committing = false;
const requests = [], poolLoads = [];
const document = {hidden: false, activeElement: null}, localStorage = {getItem: () => null};
const StudioUI = {num: String};
const modal = {hidden: true};
const h = (tag, attrs, ...kids) => ({tag, attrs: attrs || {}, children: kids.flat(Infinity),
  replaceChildren(...nodes) {this.children = nodes.flat(Infinity);}});
const box = {firstElementChild: null, replaceChildren(first) {this.firstElementChild = first;}};
const $ = id => id === 'modal-box' ? box : id === 'modal' ? modal : null;
const loadPool = () => new Promise((resolve, reject) => {
  const id = draftEntries[1].card_id;
  poolLoads.push({resolve: () => {state.byId.set(...unowned(id)); resolve();}, reject});
});
const api = async (path, method, data) => {
  if (path.endsWith('/branches/main/draft')) return {
    draft: {cards: draftEntries, base_revision_id: 'same-rev', updated_at: stamp},
  };
  if (path.endsWith('zukauf-richtwerte')) return new Promise(resolve => requests.push({resolve, data}));
  throw Error(path);
};
const fail = error => {throw error;};
const closeModal = () => {}, toast = () => {}, buildCopy = en => en;
const entries = () => deckCards, useCards = cards => {deckCards = cards;};
const syncDraft = async () => {}, bindTamAbilityDeck = () => {}, activeTamAbilityDeck = () => true;
const renderAll = () => {}, image = () => {}, mana = () => {};
const renderCode = read('function renderList(body) {', '  const replaceHintBox = renderReplaceCardHint();') + '\n}';
const code = [
  read('async function openTamPurchase(', 'function findCardByNameOrId('),
  read('async function adoptForeignDraft() {', 'document.addEventListener("visibilitychange"'),
  read('async function ensureUnownedLoadedFor(cards)', 'function useCards(cards) {'),
  renderCode,
].join('\n');
const [adopt, render] = eval(code + '\n[adoptForeignDraft, renderList]');
function launcher() {
  const cell = {nodes: [], append(value) {this.nodes.push(value);}};
  render(cell);
  return cell.nodes.flatMap(v => v.children).find(v => v?.attrs?.id === 'tam-zukauf-open');
}
async function resolveOpening(button) {
  const first = requests.length;
  const opening = button.attrs.onclick();
  await tick();
  const ids = requests[first]?.data.card_ids ?? [];
  if (ids.length) requests[first].resolve({cards: ids.map(card_id => ({card_id, status:'unknown'}))});
  await opening;
  return ids;
}
(async () => {
  const first = adopt(); await tick();
  assert.equal(poolLoads.length, 1);
  assert.equal(entries()[1].card_id, 'card-A');
  const staleButton = launcher();
  assert.ok(staleButton);
  let during = [], after = [], current, staleVisible = false;
  if (scenario === 'different-load') {
    state.branch = 'other'; loadSeq += 1; state.draftUpdatedAt = 'other-draft';
    deckCards = deck('card-C'); state.byId.set(...unowned('card-C'));
    after = await resolveOpening(launcher());
    poolLoads[0].resolve(); await first;
  } else if (scenario === 'overlap') {
    // A second pool load can be started if the purchase pool was toggled off before the first finished.
    state.includeUnowned = false; draftEntries = deck('card-C'); stamp = 'stamp-2';
    const second = adopt(); await tick(); assert.equal(poolLoads.length, 2);
    poolLoads[1].resolve(); await second;
    during = await resolveOpening(launcher());
    staleVisible = !modal.hidden;
    poolLoads[0].resolve(); await first;
    after = await resolveOpening(launcher());
  } else if (scenario === 'failed') {
    poolLoads[0].reject(new Error('pool not loaded')); await first;
    during = await resolveOpening(staleButton);
    staleVisible = !modal.hidden;
    // A new load epoch clears the draft conflict just as loadBranchNow does.
    state.branch = 'other'; loadSeq += 1; state.draftUpdatedAt = 'other-draft';
    state.draftConflict = false;
    deckCards = deck('card-C'); state.byId.set(...unowned('card-C'));
    after = await resolveOpening(launcher());
  } else {
    const opening = staleButton.attrs.onclick();
    await tick();
    during = requests[0]?.data.card_ids ?? [];
    if (scenario === 'early' && during.length) {
      requests[0].resolve({cards: []}); await opening;
    }
    poolLoads[0].resolve(); await first;
    if (scenario === 'late' && during.length) requests[0].resolve({cards: []});
    await opening;
    staleVisible = !modal.hidden;
    // Even the old launcher reference must derive the now-current row set.
    after = await resolveOpening(staleButton);
  }
  current = entries()[1].card_id;
  console.log(JSON.stringify({during, after, current, staleVisible, opened: !modal.hidden}));
})().catch(error => {console.error(error); process.exitCode = 1;});
"""
    )
    final_card = "card-B" if scenario in {"late", "early"} else "card-C"
    assert result == {
        "during": [],
        "after": [final_card],
        "current": final_card,
        "staleVisible": False,
        "opened": True,
    }


def test_local_guide_never_truncates_fractional_cents(tmp_path: Path) -> None:
    from commander_lab.studio import StudioStore, tam_prices

    guide = tmp_path / "guide.json"
    guide.write_text(
        '{"createdAt":"2026-11-20T02:43:21+0100","priceGuides":['
        '{"idProduct":101,"trend":5.009,"low":0.019},'
        '{"idProduct":102,"trend":5.00000000000000001,"low":1.2300},'
        '{"idProduct":103,"trend":1.25e1,"low-foil":0.01},'
        '{"idProduct":104,"trend":1e-999999,"trend-foil":5.01},'
        '{"idProduct":105,"trend":5,"low":true}]}',
        encoding="utf-8",
    )
    store = StudioStore.in_memory()
    try:
        db = store.connection
        db.executemany(
            "INSERT INTO tam_price_print(cardmarket_id, oracle_id) VALUES (?, ?)",
            [(i, f"card-{i}") for i in range(101, 106)],
        )
        tam_prices.import_cardmarket_priceguide(store, guide)
        rows = db.execute(
            "SELECT oracle_id, low_cents, trend_cents FROM tam_cardmarket_guide ORDER BY oracle_id"
        )
        assert [tuple(row) for row in rows] == [
            ("card-102", 123, None),
            ("card-103", 1, 1250),
            ("card-104", None, 501),
            ("card-105", None, 500),
        ]
    finally:
        store.close()

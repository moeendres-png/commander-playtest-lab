"""Public-only TAM ability finder against a disposable Studio store."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import StudioStore, catalog, tam_abilities
from commander_lab.studio.store import DATABASE_NAME
from commander_lab.studio.tam_import import TAM_COMMANDER_NAME
from commander_lab.studio.web import create_app

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"
ROUTE = "/api/tam/planeswalker-abilities"
TAM = {"commander": TAM_COMMANDER_NAME}
WALKER = "Legendary Planeswalker"
CREATURE = "Legendary Creature"
MINUS = "\N{MINUS SIGN}"


def _card(name: str, kind: str, text: str, **fields: object) -> dict[str, object]:
    return {
        "object": "card",
        "name": name,
        "type_line": kind,
        "oracle_text": text,
        "oracle_id": name,
        "id": name,
        "legalities": {"commander": "legal"},
        **fields,
    }


def _import(folder: Path, cards: list[dict[str, object]]) -> Path:
    path = folder.with_suffix(".jsonl")
    path.write_text("\n".join(json.dumps(card) for card in cards), encoding="utf-8")
    store = StudioStore.open(folder)
    try:
        catalog.import_scryfall_oracle(store, path)
    finally:
        store.close()
    return folder / DATABASE_NAME


def _client(folder: Path) -> TestClient:
    return TestClient(create_app(folder))


def test_only_legal_planeswalker_faces_from_the_public_catalog_appear(tmp_path: Path) -> None:
    folder = tmp_path / "store"
    db = _import(
        folder,
        [
            _card(
                "Alpha", WALKER, f"Passive.\n+1: Draw <card>.\n0: Draw a card.\n{MINUS}X: Exile."
            ),
            _card(
                "Creature Face // Beta",
                f"{CREATURE} // {WALKER}",
                "",
                layout="transform",
                card_faces=[
                    _card("Creature Face", CREATURE, "-1: Not a Planeswalker."),
                    _card("Beta", WALKER, "-2: Draw a card."),
                ],
            ),
            _card("Subtype", "Artifact — Planeswalker", "+1: Not a Planeswalker."),
            _card(TAM_COMMANDER_NAME, CREATURE, "+1: Not a Planeswalker."),
            _card("Banned", WALKER, "-1: Not eligible.", legalities={"commander": "banned"}),
            _card("Unknown", WALKER, "-1: Not eligible.", legalities={}),
            _card("No Oracle", WALKER, ""),
            _card(
                "Broken // Ambiguous",
                f"{WALKER} // {WALKER}",
                "+1: Never guess.",
                layout="transform",
            ),
            _card("Flattened", WALKER, "+1: Never guess.", layout="modal_dfc"),
        ],
    )
    before = hashlib.sha256(db.read_bytes()).digest()
    with _client(folder) as client:
        response = client.get(ROUTE, params=TAM)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        answer = response.json()
        assert answer["status"] == "available"
        assert answer["coverage"] == {
            "candidate_cards": 7,
            "excluded_legality": 2,
            "omitted_facts": 3,
            "indexed_faces": 2,
            "indexed_lines": 4,
            "scan_limited": False,
        }
        assert answer["rows"] == [
            {"face": "Alpha", "prefix": "plus", "text": "+1: Draw <card>."},
            {"face": "Alpha", "prefix": "zero", "text": "0: Draw a card."},
            {"face": "Alpha", "prefix": "minus", "text": f"{MINUS}X: Exile."},
            {"face": "Beta", "prefix": "minus", "text": "-2: Draw a card."},
        ]
        q = client.get(ROUTE, params={**TAM, "q": " DRAW A CARD ", "prefix": "zero"})
        assert q.json()["rows"] == answer["rows"][1:2]
        q = client.get(ROUTE, params={**TAM, "q": "bEtA"})
        assert q.json()["rows"] == answer["rows"][3:]
        q = client.get(ROUTE, params={**TAM, "q": "creature face"})
        assert q.json()["status"] == "available"
        assert q.json()["match_count"] == 0
    assert hashlib.sha256(db.read_bytes()).digest() == before


def test_route_is_bounded_and_pages_without_repeating_lines(tmp_path: Path) -> None:
    folder = tmp_path / "store"
    abilities = [f"+1: Line {index:02}." for index in range(60)]
    _import(folder, [_card("Many", WALKER, "\n".join(abilities))])
    with _client(folder) as client:
        first = client.get(ROUTE, params=TAM).json()
        assert first["match_count"] == 60
        assert len(first["rows"]) == 40
        assert first["previous_offset"] is None
        assert first["next_offset"] == 40
        second = client.get(ROUTE, params={**TAM, "offset": first["next_offset"]}).json()
        assert second["match_count"] == 60
        assert second["previous_offset"] == 0
        assert second["next_offset"] is None
        assert [row["text"] for row in first["rows"] + second["rows"]] == abilities


def test_missing_store_is_unavailable_without_creating_any_files(tmp_path: Path) -> None:
    folder = tmp_path / "missing"
    with _client(folder) as client:
        response = client.get(ROUTE, params=TAM)
        assert response.status_code == 200
        assert response.json()["status"] == "unavailable"
        assert response.json()["coverage"] is None
        assert response.json()["rows"] == []
    assert not folder.exists()


@pytest.mark.parametrize(
    ("params", "status"),
    [
        ({"commander": "Chulane, Teller of Tales"}, 403),
        ([("commander", TAM_COMMANDER_NAME), ("commander", "Another")], 403),
        ({**TAM, "q": "q" * 121}, 422),
        ({**TAM, "prefix": "invalid"}, 422),
        ({**TAM, "offset": "-1"}, 422),
    ],
)
def test_route_rejects_out_of_scope_requests(
    tmp_path: Path, params: dict[str, str] | list[tuple[str, str]], status: int
) -> None:
    folder = tmp_path / "missing"
    with _client(folder) as client:
        assert client.get(ROUTE, params=params).status_code == status
    assert not folder.exists()


def test_scan_cutoff_is_disclosed_and_does_not_invent_complete_coverage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "store"
    _import(folder, [_card(label, WALKER, "0: Draw.") for label in ("Alpha", "Beta")])
    monkeypatch.setattr(tam_abilities, "_SCAN_LIMIT", 1)
    with _client(folder) as client:
        answer = client.get(ROUTE, params=TAM).json()
    assert answer["coverage"]["scan_limited"] is True
    assert answer["coverage"]["candidate_cards"] == 1
    assert [row["face"] for row in answer["rows"]] == ["Alpha"]


def test_two_walker_faces_keep_their_own_loyalty_text(tmp_path: Path) -> None:
    folder = tmp_path / "store"
    _import(
        folder,
        [
            _card(
                "First // Second",
                f"{WALKER} // {WALKER}",
                "",
                layout="transform",
                card_faces=[
                    _card("First", WALKER, "0: Zero."),
                    _card("Second", WALKER, f"{MINUS}X: Variable."),
                ],
            )
        ],
    )
    with _client(folder) as client:
        answer = client.get(ROUTE, params=TAM).json()
    assert answer["coverage"]["indexed_faces"] == 2
    assert [(row["face"], row["prefix"]) for row in answer["rows"]] == [
        ("First", "zero"),
        ("Second", "minus"),
    ]


def test_build_script_gates_on_the_loaded_deck_not_just_the_workspace() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is not available")
    # Test the shipped module, with no DOM, prices, or API fallback.
    script = """
        const assert = require("node:assert/strict");
        const vm = require("node:vm");
        const fs = require("node:fs");
        const code = fs.readFileSync(process.argv[1], "utf8");
        const e = vm.runInNewContext(code + "; StudioTamAbilities.eligible");
        const tam = "Tam, the Possibility", other = "Chulane, Teller of Tales";
        assert.equal(e(tam, [tam]), true);
        assert.equal(e(other, [tam]), false);
        assert.equal(e(tam, [other]), false);
        assert.equal(e(tam, [tam, other]), false);
        assert.equal(e(tam, undefined), false);
    """
    subprocess.run([node, "-e", script, str(STATIC / "tam_abilities.js")], check=True, timeout=5)
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert html.index('src="tam_abilities.js"') < html.index('src="app.js"')


def test_terminal_paging_keeps_focus_when_disabled_buttons_blur() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is not available")
    # Model the synchronous focus loss observed in Chromium when disabling a focused button.
    # Run the actual finder code rather than copying the pager focus logic into the fixture.
    script = """
        const assert = require("node:assert/strict");
        const vm = require("node:vm");
        const fs = require("node:fs");
        const nodes = [];
        const body = {};
        const document = { body, activeElement: body };
        function h(tag, props, ...children) {
          const events = {};
          const el = {tag, props, children, isConnected: true, value: "", handlers: events,
            addEventListener(name, fn) { events[name] = fn; },
            replaceChildren(...items) { this.children = items; },
            focus() { document.activeElement = this; }
          };
          let disabled = Boolean(props.disabled);
          Object.defineProperty(el, "disabled", {
            get() { return disabled; },
            set(next) {
              disabled = next;
              if (next && document.activeElement === el) document.activeElement = body;
            }
          });
          nodes.push(el);
          return el;
        }
        const code = fs.readFileSync(process.argv[1], "utf8");
        const finder = vm.runInNewContext(code + "; StudioTamAbilities", {document, URLSearchParams});
        let answer;
        const api = () => Promise.resolve().then(() => answer());
        const modal = {hidden:true};
        const box = h("div", {});
        const closeModal = () => { modal.hidden = true; finder.closed(); };
        finder.control({h, api, modal, box, closeModal});
        const trigger = nodes.find(n => n.props.id === "tam-ability-finder-open");
        const flush = () => new Promise(resolve => setImmediate(resolve));
        const first = {status:"available",coverage:{indexed_lines:41},
          match_count:41,offset:0,previous_offset:null,next_offset:40,
          rows:[{face:"Test face",text:"0: Draw a card."}]};
        const last = {...first,offset:40,previous_offset:0,next_offset:null};
        const unavailable = {...first,status:"unavailable",coverage:null,
          previous_offset:null,next_offset:null};
        const failure = () => { throw new Error("local request failed"); };
        const states = [];
        function assertFocus(expected, label) {
          assert.equal(document.activeElement, expected, label);
          states.push(label);
        }
        async function main() {
          answer = () => first;
          trigger.props.onclick({currentTarget:trigger});
          await flush();
          const prev = nodes.find(n => n.children[0] === "Previous");
          const next = nodes.find(n => n.children[0] === "Next");
          const search = nodes.find(n => n.tag === "input");
          const status = nodes.find(n => n.props.role === "status");
          const form = nodes.find(n => n.tag === "form");
          const submit = async () => {
            answer = () => first;
            form.handlers.submit({preventDefault(){}});
            await flush();
          };
          async function navigate(button, response, moveFocusTo) {
            answer = response;
            button.focus();
            button.handlers.click();
            moveFocusTo?.focus();
            await flush();
          }
          await navigate(next, () => last);
          assertFocus(status, "terminal Next");
          await navigate(prev, () => first);
          assertFocus(status, "terminal Previous");
          await navigate(next, () => unavailable);
          assertFocus(search, "unavailable response");
          await submit();
          await navigate(next, failure);
          assertFocus(search, "transport error");
          await submit();
          await navigate(next, () => last, search);
          assertFocus(search, "in-dialog focus moved");
          await submit();
          const outside = h("button", {});
          await navigate(next, () => last, outside);
          assertFocus(outside, "outside focus moved");
          console.log(JSON.stringify(states));
        }
        main().catch(error => { console.error(error); process.exitCode = 1; });
    """
    result = subprocess.run(
        [node, "-e", script, str(STATIC / "tam_abilities.js")],
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    assert json.loads(result.stdout) == [
        "terminal Next",
        "terminal Previous",
        "unavailable response",
        "transport error",
        "in-dialog focus moved",
        "outside focus moved",
    ]

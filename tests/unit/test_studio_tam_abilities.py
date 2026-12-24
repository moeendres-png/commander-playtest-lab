"""Public-only TAM ability finder against a disposable Studio store."""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import subprocess
from contextlib import closing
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
            {"oracle_id": "Alpha", "face": "Alpha", "prefix": "plus", "text": "+1: Draw <card>."},
            {"oracle_id": "Alpha", "face": "Alpha", "prefix": "zero", "text": "0: Draw a card."},
            {"oracle_id": "Alpha", "face": "Alpha", "prefix": "minus", "text": f"{MINUS}X: Exile."},
            {
                "oracle_id": "Creature Face // Beta",
                "face": "Beta",
                "prefix": "minus",
                "text": "-2: Draw a card.",
            },
        ]
        q = client.get(ROUTE, params={**TAM, "q": " DRAW A CARD ", "prefix": "zero"})
        assert q.json()["rows"] == answer["rows"][1:2]
        q = client.get(ROUTE, params={**TAM, "q": "bEtA"})
        assert q.json()["rows"] == answer["rows"][3:]
        q = client.get(ROUTE, params={**TAM, "q": "creature face"})
        assert q.json()["status"] == "available"
        assert q.json()["match_count"] == 0
    assert hashlib.sha256(db.read_bytes()).digest() == before


def test_imported_urza_meld_result_does_not_change_provider_legality(tmp_path: Path) -> None:
    folder = tmp_path / "store"
    urza = "759406d7-44ae-4260-9ef5-3bb2c92f751a"
    result_printing = "00000000-0000-0000-0000-000000000101"
    front_printing = "00000000-0000-0000-0000-000000000102"
    parts = [
        {"id": front_printing, "component": "meld_part"},
        {"id": result_printing, "component": "meld_result"},
    ]
    db = _import(
        folder,
        [
            _card(
                "Urza, Planeswalker",
                WALKER + " — Urza",
                "+2: Draw a card.",
                oracle_id=urza,
                id=result_printing,
                layout="meld",
                mana_cost="",
                all_parts=parts,
            ),
            _card(
                "Urza, Lord Protector",
                CREATURE,
                "Meld them into Urza, Planeswalker.",
                id=front_printing,
                layout="meld",
                mana_cost="{1}{W}{U}",
                all_parts=parts,
            ),
            _card(
                "Related Front // Actual Walker",
                f"{CREATURE} // {WALKER}",
                "",
                layout="transform",
                card_faces=[
                    _card("Related Front", CREATURE, "Creature text."),
                    _card("Actual Walker", WALKER, "+1: Draw."),
                ],
            ),
        ],
    )
    with closing(sqlite3.connect(db)) as read:
        assert read.execute(
            "SELECT scryfall_id, layout, mana_cost, commander_legality FROM scryfall_card WHERE oracle_id = ?",
            (urza,),
        ).fetchone() == (result_printing, "meld", None, "legal")
        assert read.execute(
            "SELECT layout, mana_cost, commander_legality FROM scryfall_card WHERE scryfall_id = ?",
            (front_printing,),
        ).fetchone() == ("meld", "{1}{W}{U}", "legal")
    before = hashlib.sha256(db.read_bytes()).digest()
    with _client(folder) as client:
        result = client.get(ROUTE, params=TAM)
        assert result.status_code == 200
        assert [row["face"] for row in result.json()["rows"]] == ["Actual Walker"]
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
            setAttribute() {},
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


def test_launcher_uses_loaded_variant_and_working_draft(tmp_path: Path) -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is not available")

    folder = tmp_path / "store"
    other = "Chulane, Teller of Tales"
    names = {TAM_COMMANDER_NAME: "tam-fixture", other: "other-fixture"}
    store = StudioStore.open(folder)
    try:
        db = store.connection
        db.execute(
            "INSERT INTO source(source_id, data_class, title, sha256, imported_at) "
            "VALUES ('synthetic', 'NORMALIZED_SOURCE', 'synthetic', 'x', '2026-01-01')"
        )
        for name, card_id in names.items():
            db.execute(
                "INSERT INTO card(card_id, oracle_name, color_identity, type_line, "
                "commander_legal, source_id) VALUES (?, ?, 'WUBRG', ?, 1, 'synthetic')",
                (card_id, name, CREATURE),
            )
            db.execute(
                "INSERT INTO inventory(card_id, observed, owned_lower_bound, reserved, "
                "available_lower_bound, quantity_exact, source_id) "
                "VALUES (?, 1, 1, 0, 1, 1, 'synthetic')",
                (card_id,),
            )
        db.commit()
    finally:
        store.close()

    tam = {"card_id": names[TAM_COMMANDER_NAME], "quantity": 1, "zone": "commander"}
    non_tam = {"card_id": names[other], "quantity": 1, "zone": "commander"}
    scenarios = []
    with _client(folder) as client:
        client.headers.update({"X-Studio": "1"})
        created = client.post(
            "/api/decks",
            json={"name": "Synthetic branches", "commander_card_ids": [tam["card_id"]]},
        )
        assert created.status_code == 200
        deck_id, main = (created.json()[field] for field in ("deck_id", "revision_id"))
        deck_path = f"/api/decks/{deck_id}"
        main_draft = f"{deck_path}/branches/main/draft"
        revisions = {}

        def capture(label, branch, revision_id):
            decks = client.get("/api/decks").json()
            deck = next(row for row in decks if row["deck_id"] == deck_id)
            if revision_id not in revisions:
                revisions[revision_id] = client.get(f"/api/revisions/{revision_id}").json()
            draft = client.get(f"{deck_path}/branches/{branch}/draft").json()
            scenarios.append(
                dict(
                    label=label,
                    deck=deck,
                    branch=branch,
                    revision=revisions[revision_id],
                    draft=draft,
                )
            )

        capture("main only", "main", main)
        created_variant = client.post(
            f"{deck_path}/revisions",
            json={
                "cards": [non_tam],
                "branch": "other-commander",
                "parent_revision_id": main,
                "expected_parent": None,
            },
        )
        assert created_variant.status_code == 200
        variant = created_variant.json()["revision_id"]
        capture("main with other branch", "main", main)
        capture("non-Tam branch", "other-commander", variant)
        assert scenarios[1]["deck"]["commanders"] == [other, TAM_COMMANDER_NAME]
        assert scenarios[1]["revision"]["cards"] == [tam]
        assert scenarios[1]["draft"] == {"draft": None}

        for label, cards, base in (
            ("Tam working draft", [tam], main),
            ("non-Tam draft", [non_tam], main),
            ("mixed draft", [tam, non_tam], main),
            ("no commander in draft", [], main),
            ("two copies of Tam", [tam | {"quantity": 2}], main),
            ("stale Tam draft", [tam], variant),
        ):
            response = client.put(main_draft, json={"cards": cards, "base_revision_id": base})
            assert response.status_code == 200
            capture(label, "main", main)
            assert scenarios[-1]["draft"]["draft"]["cards"] == cards

    # Load real API payloads through BUILD's production loader and list renderer.
    # Only unrelated view callbacks and the DOM are stubbed; click the actual launcher.
    script = r"""
        const fs = require("node:fs"), vm = require("node:vm");
        const [dir, data] = process.argv.slice(1);
        const {scenarios, names, tam} = JSON.parse(data);
        const app = fs.readFileSync(dir + "/app.js", "utf8").replace(/\nstart\(\);\s*$/, "");
        const finder = fs.readFileSync(dir + "/tam_abilities.js", "utf8");
        const results = [];
        async function run(s, workspace = tam) {
          let requests = 0, draft = s.draft, held = null;
          const modal = {hidden:true};
          const box = {children:[], replaceChildren(...children){this.children=children}};
          const element = tag => ({nodeType:1,tag,children:[],
            append(...children){this.children.push(...children)},
            setAttribute(key, value){this[key]=value}, replaceChildren(...children){this.children=children},
            addEventListener(key, fn){this[key]=fn}, focus(){document.activeElement=this},
            contains(other){return this===other || this.children.some(n=>n.contains?.(other))},
            isConnected:true});
          const branchControl = element("select");
          const external = element("input");
          const document = { body:element("body"), createElement:element,
            createTextNode(value){return {nodeType:3, value}}, addEventListener(){},
            getElementById(id){return id === "modal" ? modal : id === "branch-select" ? branchControl : box} };
          const api = async path => {
            if (path === "/api/revisions/" + encodeURIComponent(s.revision.revision_id)) return s.revision;
            if (path === "/api/decks/" + s.deck.deck_id + "/branches/" + s.branch + "/draft") return draft;
            if (path.includes("/play-notes?")) return [];
            if (path.startsWith("/api/tam/planeswalker-abilities?")) {
              requests++;
              if (requests===1 && s.label.includes("held")) return new Promise(resolve=>{held=resolve});
              const offset = Number(new URLSearchParams(path.split("?")[1]).get("offset"));
              return answer(offset);
            }
            throw Error("unexpected request: " + path);
          };
          const answer = (offset, face="Public ability face") => ({
            status:"available", match_count:41, offset, previous_offset:offset ? 0 : null,
            next_offset:offset ? null : 40, coverage:{indexed_lines:41},
            rows:[{face, text:"0: Synthetic text."}],
          });
          const releaseHeld = () => held?.(answer(0,"Held response sentinel"));
          const fetchForeignDraft = label => { draft = scenarios.find(x=>x.label===label).draft; };
          const flush = () => new Promise(resolve=>setImmediate(resolve));
          const ctx = {StudioCommander:{current:workspace}, StudioUI:{request:api, recall:()=>""},
            document, window:{addEventListener(){}}, URLSearchParams, s, names, workspace,
            fetchForeignDraft, flush, releaseHeld, branchControl, external, box, modal};
          const view = vm.runInNewContext(finder + "\n" + app + `
            async () => {
              renderSaveState = rememberVariant = renderDeckSelects = renderAll = renderDeck = () => {};
              renderReplaceCardHint = renderPlayNotesBox = () => null;
              ensureUnownedLoadedFor = async () => {};
              syncDraft = async () => {};
              state.decks = [s.deck];
              // Exactly how applyPool derives the commander IDs from the workspace.
              state.commanderIds = [names[workspace]];
              state.byId = new Map(Object.entries(names).map(([name,id])=>[id,{name}]));
              state.byId.set("same", {name:"Exact pool card"});
              function launcher() {
                const list = document.createElement("section");
                renderList(list);
                return list.children.flatMap(n=>n.children)
                  .find(n=>n?.id === "tam-ability-finder-open");
              }
              if (s.label === "unloaded") {
                state.deckId = s.deck.deck_id;
                return Boolean(launcher());
              }
              const refusesRevision = ["non-Tam branch", "other workspace", "missing saved main",
                "duplicate saved main", "zero saved main"].includes(s.label);
              const refusesDraft = ["non-Tam draft", "mixed draft", "no commander in draft",
                "two copies of Tam"].includes(s.label);
              try {
                await loadBranch({deckId:s.deck.deck_id, branch:s.branch});
              } catch (error) {
                if (!(refusesDraft || refusesRevision) || !error.message.includes("without losing cards")) throw error;
                if (!loadFailed || state.baseRevision || state.list.size || failedTarget.deckId !== s.deck.deck_id)
                  throw Error("unsafe load changed the editor or failed to remember retry target");
                if (state.draftUpdatedAt || launcher()) throw Error("unsafe draft acquired a stamp or launcher");
                return false;
              }
              if (refusesDraft || refusesRevision) throw Error("unsafe load was not refused: " + s.label);
              const button = launcher();
              if (s.label === "stale after render") state.baseStale = true;
              if (s.label === "loading after render") branchLoading++;
              if (s.label === "foreign mixed draft") {
                fetchForeignDraft("mixed draft");
                await adoptForeignDraft();
              }
              if (s.label.startsWith("open then")) {
                button.click({currentTarget:button});
                await flush();
                const [panel] = box.children;
                const nodes = n => [n, ...(n.children || []).flatMap(nodes)];
                const all = nodes(panel);
                const form = all.find(n=>n.tag==="form");
                const status = all.find(n=>n.role==="status");
                const query = all.find(n=>n.id==="tam-ability-query");
                const next = all.find(n=>n.tag==="button" && n.children[0]?.value==="Next");
                const close = all.find(n=>n.tag==="button" && n.children[0]?.value==="Close");
                const stillTam = s.label.includes("still Tam");
                if (s.label.includes("outside")) external.focus();
                fetchForeignDraft(stillTam ? "Tam working draft" : "mixed draft");
                await adoptForeignDraft();
                if (s.label.includes("held")) releaseHeld();
                await flush();
                const lateRendered = nodes(panel).some(n=>n.value==="Held response sentinel");
                const postRevocationStatus = status.textContent;
                const focus = document.activeElement===branchControl ? "branch" :
                  document.activeElement===external ? "outside" :
                  document.activeElement===query ? "query" : "unexpected";
                const hiddenBeforeActions = modal.hidden;
                if (next.click && !next.disabled) next.click();
                form.submit({preventDefault(){}});
                await flush();
                let focusRestored = null;
                if (stillTam) {
                  close.click();
                  focusRestored = modal.hidden && document.activeElement===button;
                }
                return {launcher:Boolean(launcher()),hiddenBeforeActions,focus,lateRendered,
                  statusUnchanged:status.textContent===postRevocationStatus,focusRestored};
              }
              if (button) button.click({currentTarget:button});
              return s.label === "foreign mixed draft" ? Boolean(launcher()) : Boolean(button);
            }
          `, ctx);
          const visible = await view();
          results.push([s.label, visible, requests]);
        }
        (async () => {
          for (const s of scenarios) await run(s);
          for (const [label, ids, quantity] of [
            ["missing saved main", ["foreign-id"], 1],
            ["duplicate saved main", ["same", "same"], 1],
            ["zero saved main", ["same"], 0],
          ]) {
            const s = scenarios[0];
            const cards = [...s.revision.cards, ...ids.map(card_id => ({ card_id, quantity, zone:"main" }))];
            await run({...s, label, revision:{...s.revision, cards}});
          }
          for (const label of ["unloaded","stale after render","loading after render"]) {
            await run({...scenarios[0],label});
          }
          await run({...scenarios[1],label:"foreign mixed draft"});
          await run({...scenarios[0],label:"other workspace"}, "Chulane, Teller of Tales");
          for (const label of ["open then mixed", "open then mixed outside", "open then mixed held",
              "open then still Tam held"]) await run({...scenarios[1],label});
          console.log(JSON.stringify(results));
        })().catch(error => {console.error(error);process.exitCode=1;});
    """
    result = subprocess.run(
        [
            node,
            "-e",
            script,
            str(STATIC),
            json.dumps({"scenarios": scenarios, "names": names, "tam": TAM_COMMANDER_NAME}),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [
        ["main only", True, 1],
        ["main with other branch", True, 1],
        ["non-Tam branch", False, 0],
        ["Tam working draft", True, 1],
        ["non-Tam draft", False, 0],
        ["mixed draft", False, 0],
        ["no commander in draft", False, 0],
        ["two copies of Tam", False, 0],
        ["stale Tam draft", False, 0],
        ["missing saved main", False, 0],
        ["duplicate saved main", False, 0],
        ["zero saved main", False, 0],
        ["unloaded", False, 0],
        ["stale after render", True, 0],
        ["loading after render", True, 0],
        ["foreign mixed draft", False, 0],
        ["other workspace", False, 0],
        [
            "open then mixed",
            dict(
                launcher=False,
                hiddenBeforeActions=True,
                focus="branch",
                lateRendered=False,
                statusUnchanged=True,
                focusRestored=None,
            ),
            1,
        ],
        [
            "open then mixed outside",
            dict(
                launcher=False,
                hiddenBeforeActions=True,
                focus="outside",
                lateRendered=False,
                statusUnchanged=True,
                focusRestored=None,
            ),
            1,
        ],
        [
            "open then mixed held",
            dict(
                launcher=False,
                hiddenBeforeActions=True,
                focus="branch",
                lateRendered=False,
                statusUnchanged=True,
                focusRestored=None,
            ),
            1,
        ],
        [
            "open then still Tam held",
            dict(
                launcher=True,
                hiddenBeforeActions=False,
                focus="query",
                lateRendered=True,
                statusUnchanged=True,
                focusRestored=True,
            ),
            3,
        ],
    ]


@pytest.mark.parametrize("typed", ["-3", f"{MINUS}3", "-X: exile", "one-eyed"])
def test_a_typed_hyphen_finds_the_printed_minus_sign(tmp_path: Path, typed: str) -> None:
    folder = tmp_path / "store"
    _import(
        folder,
        [
            _card("One-Eyed", WALKER, "+1: Draw a card."),
            _card("Other", WALKER, f"{MINUS}3: Draw a card.\n{MINUS}X: Exile."),
        ],
    )
    answer = tam_abilities.search(folder, typed, "", 0)
    assert answer["match_count"] == 1
    # the printed text is returned as it is
    assert answer["rows"][0]["text"][:1] in {"+", MINUS}

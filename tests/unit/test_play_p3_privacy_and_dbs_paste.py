"""FAIL-before / regression tests for P3 PLAY:
- Privacy leaks 1, 2, 3 + CR 723.4 controlled-turn hand (games.py, play.py, partie.js, hand_ux.js)
- Seamless DBS export formats -> CPL WLAN table paste workflow (play_decks.py, friends_web.py)
- Mobile 412 px ergonomics CSS invariants (partie*.css, runde.css, freunde.css)
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import friends_web, games, launch, play, play_decks
from commander_lab.studio.store import StudioStore
from commander_lab.studio.web import create_app
from tests.unit.test_human_seat_play_1169 import _FakeInteractiveClient, _make_deck
from tests.unit.test_studio_play_decks import CHULANE, card_store

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC = REPO_ROOT / "src" / "commander_lab" / "studio" / "static"
MARK = {"x-studio": "1"}


def _node_json(script: str) -> dict[str, object]:
    preamble = f"const STATIC = {json.dumps(str(STATIC))};\n"
    proc = subprocess.run(
        ["node", "-e", preamble + script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"node failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    return json.loads(proc.stdout.strip().splitlines()[-1])


# ---------------------------------------------------------------------------------------------
# Part 1: Privacy Leaks 1, 2, 3 + CR 723.4 Controlled-Turn Hand
# ---------------------------------------------------------------------------------------------


def test_leak1_face_down_and_absent_stack_objects_are_private_on_target_and_choose_object() -> None:
    """Leak 1: face-down or unpublished stack spells on target/choose_object never leak names."""
    ps = {
        "turn_number": 4,
        "phase": "precombat_main",
        "step": "precombat_main",
        "active_player_id": "p1",
        "stack": [
            {"object_id": "st-fd", "name": "Secret Morph Spell", "face_down": True},
            {"object_id": "st-bad", "name": "Malformed Stack Spell", "face_down": "true"},
            {"object_id": "st-q", "name": "?", "face_down": False},
            {"object_id": "st-up", "name": "Lightning Bolt", "face_down": False},
        ],
        "players": [{"seat": 0, "player_id": "p0"}, {"seat": 1, "player_id": "p1"}],
    }
    for decision_class in ("target", "choose_object"):
        for oid, secret_name in (
            ("st-fd", "Secret Morph Spell"),
            ("st-bad", "Malformed Stack Spell"),
            ("st-q", "Hidden Unnamed Spell"),
            ("st-missing", "Absent Stack Spell"),
        ):
            decision = {
                "seat": 1,
                "decision_class": decision_class,
                "prompt": "Choose target spell",
                "legal_options": [
                    {
                        "option_id": oid,
                        "label": secret_name,
                        # Bridge objectMetadata omits metadata.face_down on options
                        "metadata": {"zone": "stack", "object_id": oid, "name": secret_name},
                    }
                ],
                "pilot_state": ps,
            }
            frame = games.frame_of(1, decision, {"selected_option_ids": [oid]}, ids=True)
            assert frame.get("private_selection") is True, (decision_class, oid)
            shown = games.redact_frame_for_human_seats(frame, {0})
            assert shown["chosen"] == []
            assert "targets" not in shown
            assert "target_ids" not in shown
            assert secret_name not in json.dumps(shown)

        # Control: a genuinely face-up stack spell stays public.
        pub_decision = {
            "seat": 1,
            "decision_class": decision_class,
            "prompt": "Choose target spell",
            "legal_options": [
                {
                    "option_id": "st-up",
                    "label": "Lightning Bolt",
                    "metadata": {"zone": "stack", "object_id": "st-up", "name": "Lightning Bolt"},
                }
            ],
            "pilot_state": ps,
        }
        pub_frame = games.frame_of(2, pub_decision, {"selected_option_ids": ["st-up"]}, ids=True)
        assert pub_frame.get("private_selection") is not True
        pub_shown = games.redact_frame_for_human_seats(pub_frame, {0})
        assert pub_shown["chosen"] == ["Lightning Bolt"]
        assert pub_shown["targets"] == ["Lightning Bolt"]


@pytest.mark.parametrize(
    "label",
    [
        "Exalted Angel — cast using morph",
        "Exalted Angel — MEGAMORPH",
        "Exalted Angel — Cast with disguise",
        "Exalted Angel — foretell from hand",
        "Exalted Angel — Cloak top card",
        "Exalted Angel — Manifest dread",
        "Exalted Angel — Cast face down",
        "Exalted Angel — Cast face-down",
        "Exalted Angel — Cast facedown",
    ],
)
def test_leak2_face_down_action_regex_is_case_insensitive_and_broad(label: str) -> None:
    """Leak 2a: case-insensitive detection for morph/megamorph/disguise/foretell/cloak/manifest/face-down."""
    frame: dict[str, object] = {
        "seat": 1,
        "decision_class": "priority",
        "prompt": "Choose how to cast Exalted Angel",
        "source": "Exalted Angel",
        "chosen": [label],
        "players": [{"seat": 1, "battlefield": [], "graveyard": ["Exalted Angel"], "exile": []}],
        "stack": [],
    }
    shown = games.redact_frame_for_human_seats(frame, {0})
    assert shown["chosen"] == []
    assert shown["private_selection"] is True
    assert "source" not in shown
    assert "Exalted Angel" not in str(shown["prompt"])
    assert "Exalted Angel" not in json.dumps({k: v for k, v in shown.items() if k != "players"})


def test_p2_choice_private_selection_redacts_cast_mode_prompt_even_with_public_copy() -> None:
    """PR #2662 P2-1: choice frame marked private_selection redacts _NAMING_PROMPT even when
    another copy of the card is in a public zone (e.g. graveyard)."""
    frame: dict[str, object] = {
        "seat": 1,
        "decision_class": "choice",
        "prompt": "Choose how to cast Exalted Angel",
        "source": "Exalted Angel",
        "chosen": ["Alternative cast mode"],
        "private_selection": True,
        "players": [{"seat": 1, "battlefield": [], "graveyard": ["Exalted Angel"], "exile": []}],
        "stack": [],
    }
    shown = games.redact_frame_for_human_seats(frame, {0})
    assert shown["chosen"] == []
    assert shown["private_selection"] is True
    assert "source" not in shown
    assert "Exalted Angel" not in str(shown["prompt"])
    assert "Exalted Angel" not in json.dumps({k: v for k, v in shown.items() if k != "players"})


def test_p2_declare_attacker_private_selection_pops_combat_payload() -> None:
    """PR #2662 P2-2: redacting chosen on a combat frame also removes frame['combat']."""
    frame: dict[str, object] = {
        "seat": 1,
        "decision_class": "declare_attacker",
        "prompt": "Declare attackers",
        "chosen": ["Secret Morph"],
        "private_selection": True,
        "combat": {"attacks": [{"attacker": "Secret Morph", "defender": "Player 0"}]},
        "players": [{"seat": 1, "battlefield": [], "graveyard": [], "exile": []}],
        "stack": [],
    }
    shown = games.redact_frame_for_human_seats(frame, {0})
    assert shown["chosen"] == []
    assert "combat" not in shown
    assert "Secret Morph" not in json.dumps(shown)


@pytest.mark.parametrize(
    ("opt_type", "metadata"),
    [
        ("cast_spell", {"face_down": True}),
        ("cast_spell", {"cast_face_down": True}),
        ("cast_spell", {"hidden_cast": True}),
        ("cast_spell", {"casting_method": "cloak"}),
        ("cast_face_down", {"zone": "hand"}),
    ],
)
def test_leak2_face_down_option_metadata_redacts_priority_choice(
    opt_type: str, metadata: dict[str, object]
) -> None:
    """Leak 2b: priority option whose metadata marks face-down/hidden cast is redacted."""
    decision = {
        "seat": 1,
        "decision_class": "priority",
        "prompt": "Choose how to cast Exalted Angel",
        "source_object": {"source_object_id": "hand-1", "source_name": "Exalted Angel"},
        "legal_options": [
            {
                "option_id": "cast-1",
                "option_type": opt_type,
                "label": "Exalted Angel — Cast Exalted Angel",
                "metadata": metadata,
            }
        ],
        "pilot_state": {
            "players": [{"seat": 1, "graveyard": [{"object_id": "gy-1", "name": "Exalted Angel"}]}],
            "stack": [],
        },
    }
    frame = games.frame_of(1, decision, {"selected_option_ids": ["cast-1"]})
    assert frame.get("private_selection") is True
    shown = games.redact_frame_for_human_seats(frame, {0})
    assert shown["chosen"] == []
    assert shown["private_selection"] is True
    assert "source" not in shown
    assert "Exalted Angel" not in str(shown["prompt"])
    assert "Exalted Angel" not in json.dumps({k: v for k, v in shown.items() if k != "players"})


def test_leak2_normal_spell_names_containing_morph_substring_not_false_positive() -> None:
    """Control: Polymorph and Morphling are ordinary face-up spells, not Morph casts."""
    for card_name in ("Polymorph", "Morphling"):
        frame: dict[str, object] = {
            "seat": 1,
            "decision_class": "priority",
            "prompt": "Take an action",
            "chosen": [f"{card_name} — Cast {card_name}"],
            "players": [{"seat": 1, "battlefield": [], "graveyard": [], "exile": []}],
            "stack": [],
        }
        shown = games.redact_frame_for_human_seats(frame, {0})
        assert shown["chosen"] == [f"{card_name} — Cast {card_name}"]
        assert shown.get("private_selection") is not True


def test_leak3_numeric_choice_and_choices_redacted_for_non_viewer_seats() -> None:
    """Leak 3: secret numeric choices (e.g. Wheel of Misfortune / Goblin Game) stay hidden from other seats."""
    scalar_frame: dict[str, object] = {
        "seat": 1,
        "decision_class": "amount",
        "prompt": "Choose a secret number",
        "chosen": [],
        "numeric_choice": 17,
        "players": [{"seat": 0}, {"seat": 1}],
        "stack": [],
    }
    other_scalar = games.redact_frame_for_human_seats(scalar_frame, {0})
    assert "numeric_choice" not in other_scalar
    assert other_scalar.get("private_selection") is True
    assert games.redact_frame_for_human_seats(other_scalar, {0}) == other_scalar
    own_scalar = games.redact_frame_for_human_seats(scalar_frame, {1})
    assert own_scalar["numeric_choice"] == 17

    multi_frame: dict[str, object] = {
        "seat": 1,
        "decision_class": "multi_amount",
        "prompt": "Divide secretly",
        "chosen": [],
        "numeric_choices": [3, 5],
        "players": [{"seat": 0}, {"seat": 1}],
        "stack": [],
    }
    other_multi = games.redact_frame_for_human_seats(multi_frame, {0})
    assert "numeric_choices" not in other_multi
    assert other_multi.get("private_selection") is True
    own_multi = games.redact_frame_for_human_seats(multi_frame, {1})
    assert own_multi["numeric_choices"] == [3, 5]


def test_cr_723_4_controlled_turn_preserves_controlled_hand_only_for_controller(
    tmp_path: Path,
) -> None:
    """CR 723.4: when seat 0 controls seat 1's turn, seat 0 sees seat 1's engine-authorized hand;
    seat 2 never sees it, and seat 0 stops seeing it once control ends."""

    class _ControlledTurnClient(_FakeInteractiveClient):
        CONTROLLED_SECRET = "Controlled Seat Secret Card"

        def _status(self) -> dict[str, object]:
            base_outcomes = [
                {"seat": s, "player_id": f"p{s}", "can_concede": True} for s in (0, 1, 2)
            ]
            players_with_controlled = [
                {
                    "seat": 0,
                    "player_id": "p0",
                    "life": 40,
                    "hand": [{"object_id": "h0-1", "name": "Forest"}],
                    "hand_count": 1,
                    "battlefield": [],
                    "graveyard": [],
                    "command": [],
                    "exile": [],
                },
                {
                    "seat": 1,
                    "player_id": "p1",
                    "life": 40,
                    "hand": [{"object_id": "h1-1", "name": self.CONTROLLED_SECRET}],
                    "hand_count": 1,
                    "battlefield": [],
                    "graveyard": [],
                    "command": [],
                    "exile": [],
                },
                {
                    "seat": 2,
                    "player_id": "p2",
                    "life": 40,
                    "hand_count": 7,
                    "battlefield": [],
                    "graveyard": [],
                    "command": [],
                    "exile": [],
                },
            ]
            if self.phase == 0:
                # Seat 0 controls seat 1's turn (CR 723.4): XMage redactor authorizes seat 1's hand.
                return {
                    "terminal": False,
                    "outcomes": base_outcomes,
                    "decision": {
                        "decision_id": "dec-ctrl-1",
                        "actor_id": "p0",
                        "seat": 0,
                        "acting_for_seat": 1,
                        "decision_class": "priority",
                        "prompt": "Take an action",
                        "minimum_selections": 1,
                        "maximum_selections": 1,
                        "legal_options": [
                            {
                                "option_id": "p-pass",
                                "option_type": "pass_priority",
                                "label": "Pass priority",
                            }
                        ],
                        "pilot_state": {
                            "turn_number": 5,
                            "phase": "precombat_main",
                            "step": "precombat_main",
                            "active_player_id": "p1",
                            "stack": [],
                            "players": players_with_controlled,
                        },
                    },
                }
            # Phase 1: back to seat 0's own turn (acting_for_seat == 0) — even if raw state had seat 1's hand,
            # redactor must strip seat 1's hand now.
            return {
                "terminal": False,
                "outcomes": base_outcomes,
                "decision": {
                    "decision_id": "dec-own-2",
                    "actor_id": "p0",
                    "seat": 0,
                    "acting_for_seat": 0,
                    "decision_class": "priority",
                    "prompt": "Take an action",
                    "minimum_selections": 1,
                    "maximum_selections": 1,
                    "legal_options": [
                        {
                            "option_id": "p-pass-2",
                            "option_type": "pass_priority",
                            "label": "Pass priority",
                        }
                    ],
                    "pilot_state": {
                        "turn_number": 6,
                        "phase": "precombat_main",
                        "step": "precombat_main",
                        "active_player_id": "p0",
                        "stack": [],
                        "players": players_with_controlled,
                    },
                },
            }

    decks = (
        _make_deck("d0", "Chulane, Teller of Tales"),
        _make_deck("d1", "Kinnan, Bonder Prodigy"),
        _make_deck("d2", "Atraxa, Praetors' Voice"),
    )
    prepared = play.prepare_game(
        decks,
        seed=7,
        game_id="g-cr723",
        human_seats=[0, 2],
        decision_timeout_seconds=0,
        friends=play.FriendsTable(host_seat=0, names={0: "Alice", 1: "AI", 2: "Bob"}),
    )
    session = play.InteractiveGameSession(
        tmp_path,
        prepared,
        human_seats=[0, 2],
        decision_timeout_seconds=0,
        ai_delay_ms=0,
        client_factory=lambda *a, **k: _ControlledTurnClient(),
    )
    session.start()
    try:
        # Wait until seat 0 gets dec-ctrl-1
        for _ in range(100):
            s0 = session.snapshot(seat=0)
            p = s0.get("pending_decision")
            if isinstance(p, dict) and p.get("decision_id") == "dec-ctrl-1":
                break
            import time

            time.sleep(0.02)
        s0 = session.snapshot(seat=0)
        p0 = s0["pending_decision"]
        assert isinstance(p0, dict) and p0["acting_for_seat"] == 1
        ps_players = {pl["seat"]: pl for pl in p0["pilot_state"]["players"]}  # type: ignore[index]
        # Controller (seat 0) sees seat 1's hand during controlled turn
        assert [c["name"] for c in ps_players[1].get("hand", [])] == [
            _ControlledTurnClient.CONTROLLED_SECRET
        ]
        # Non-controller (seat 2) NEVER sees seat 1's hand or seat 0's hand
        s2 = session.snapshot(seat=2)
        assert _ControlledTurnClient.CONTROLLED_SECRET not in json.dumps(s2)

        # Submit pass to move to seat 0's own turn (dec-own-2)
        session.submit_decision(
            {"decision_id": "dec-ctrl-1", "selected_option_ids": ["p-pass"], "ordering": []},
            seat=0,
        )
        for _ in range(100):
            s0_next = session.snapshot(seat=0)
            p = s0_next.get("pending_decision")
            if isinstance(p, dict) and p.get("decision_id") == "dec-own-2":
                break
            import time

            time.sleep(0.02)
        s0_next = session.snapshot(seat=0)
        assert _ControlledTurnClient.CONTROLLED_SECRET not in json.dumps(s0_next)
    finally:
        session.shutdown(discard=True)


def test_cr_723_4_partie_displays_controlled_seat_hand_and_playability() -> None:
    """In partie.js & hand_ux.js, controlling seat B displays seat B's hand with label & playability."""
    script = r"""
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const StudioHandUX = require(path.join(STATIC, "hand_ux.js"));
const partieSrc = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");

// 1. hand_ux.classifyHandCards must classify controlled seat's hand cards as playable when engine offers them
const pending = {
  decision_id: "d-ctrl",
  seat: 0,
  acting_for_seat: 1,
  decision_class: "priority",
  legal_options: [
    { option_id: "opt-bolt", option_type: "cast_spell", label: "Cast Lightning Bolt", metadata: { source_object_id: "h1-bolt", zone: "HAND" } },
    { option_id: "opt-pass", option_type: "pass_priority", label: "Pass priority" }
  ]
};
const frame = {
  turn: 5, phase: "precombat_main", step: "precombat_main", active_seat: 1, seat: 0, acting_for_seat: 1, stack: [],
  players: [
    { seat: 0, hand: ["Forest"], hand_ids: ["h0-1"], battlefield: [] },
    { seat: 1, hand: ["Lightning Bolt"], hand_ids: ["h1-bolt"], battlefield: [{ object_id: "m1", name: "Mountain", tapped: false }] }
  ]
};
const facts = {
  "Lightning Bolt": { name: "Lightning Bolt", type_line: "Instant", mana_cost: "{R}", oracle_text: "" },
  "Mountain": { name: "Mountain", type_line: "Basic Land — Mountain", mana_cost: "", oracle_text: "" }
};
const classified = StudioHandUX.classifyHandCards(["Lightning Bolt"], ["h1-bolt"], {
  pendingDecision: pending, frame, handSeat: 1, humanSeats: [0], facts
});
assert.strictEqual(classified[0].status, "playable", "controlled seat hand card must be playable");
assert.strictEqual(classified[0].primaryOptionId, "opt-bolt");

// 2. partie.js must check acting_for_seat when selecting handOwner in render()
assert.ok(partieSrc.includes("acting_for_seat"), "partie.js must handle acting_for_seat for controlled-turn hand");
console.log(JSON.stringify({ ok: true }));
"""
    assert _node_json(script)["ok"] is True


# ---------------------------------------------------------------------------------------------
# Part 3: Seamless DBS export formats -> CPL WLAN table paste workflow
# ---------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def play_deck_home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("dbs_paste_cards") / "studio"
    card_store(folder).close()
    return folder


@pytest.fixture(scope="module")
def play_deck_index(play_deck_home: Path) -> play_decks.CardIndex:
    store = StudioStore.open(play_deck_home)
    try:
        return play_decks.card_index(store)
    finally:
        store.close()


DBS_EXPORTS = {
    "dbs_text_default": (f"1 {CHULANE} (Commander)\n97 Forest\n1 Rhystic Study\n1 Sol Ring\n"),
    "dbs_text_with_headers": (
        "# ENTWURF / DRAFT — unverbindlicher Arbeitsstand\n"
        "# Status: draft\n"
        "# Konfiguration: Basis + Ramp\n"
        "# Labels: Casual, Lieblingsdeck\n"
        f"1 {CHULANE} (Commander)\n"
        "97 Forest\n"
        "1 Rhystic Study\n"
        "1 Sol Ring\n"
    ),
    "dbs_csv_plain": (
        "quantity,name,set_code,collector_number,is_commander\r\n"
        f'1,"{CHULANE}",eld,326,true\r\n'
        "97,Forest,znr,280,false\r\n"
        "1,Rhystic Study,jmp,169,false\r\n"
        "1,Sol Ring,c21,263,false\r\n"
    ),
    "dbs_csv_with_preamble_and_labels": (
        "# Konfiguration: Basis\r\n"
        "# Labels: Casual\r\n"
        "quantity,name,set_code,collector_number,is_commander,labels\r\n"
        f'1,"{CHULANE}",eld,326,true,\r\n'
        "97,Forest,znr,280,false,\r\n"
        "1,Rhystic Study,jmp,169,false,Draw\r\n"
        "1,Sol Ring,c21,263,false,Ramp\r\n"
    ),
    "dbs_archidekt": (
        f"1x {CHULANE} (eld) 326 [Commander]\n"
        "97x Forest (znr) 280\n"
        "1x Rhystic Study (jmp) 169\n"
        "1x Sol Ring (c21) 263\n"
    ),
    "dbs_moxfield": (
        f"1 {CHULANE} (ELD) 326 *CMDR*\n"
        "97 Forest (ZNR) 280\n"
        "1 Rhystic Study (JMP) 169\n"
        "1 Sol Ring (C21) 263\n"
    ),
}


@pytest.mark.parametrize("fmt", DBS_EXPORTS)
def test_dbs_export_formats_parse_cleanly_on_first_paste(
    play_deck_index: play_decks.CardIndex, fmt: str
) -> None:
    check = play_decks.check_text(play_deck_index, DBS_EXPORTS[fmt])
    assert check["ok"] is True, (fmt, check["problems"])
    assert check["commanders"] == [CHULANE]
    assert check["count"] == 100
    assert check["name"] == CHULANE


def test_dbs_partner_export_and_guest_wlan_roundtrip_outside_cpl_collection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Guest pastes DBS text export containing cards NOT in CPL's collection (supported by XMage),
    saves with empty name (auto-named from commander), chooses it at WLAN table, readies up."""
    folder = tmp_path / "studio"
    store = card_store(folder)
    # Verify CPL inventory is completely empty (none of these cards are in CPL's collection!)
    assert store.connection.execute("SELECT COUNT(*) FROM inventory").fetchone()[0] == 0
    store.close()

    monkeypatch.setattr(friends_web.GuestServer, "start", lambda self: setattr(self, "port", 8766))
    monkeypatch.setattr(friends_web, "home_addresses", lambda: ["192.168.0.5"])
    app = create_app(folder)
    with TestClient(app, base_url="http://127.0.0.1") as host:
        opened = host.post(
            "/api/friends/open", json={"name": "Host", "seats": 2}, headers=MARK
        ).json()
        guest = TestClient(app.state.guest_server._make_app(), base_url="http://192.168.0.5:8766")
        joined = guest.post(
            "/api/friends/join",
            json={"code": opened["code"], "name": "Kumpel"},
            headers=MARK,
        )
        assert joined.status_code == 200

        # Partner deck in DBS text export format with zero cards in CPL's inventory
        dbs_text = (
            "# Labels: Kumpel-Deck\n"
            "1 Tymna the Weaver (Commander)\n"
            "1 Thrasios, Triton Hero (Commander)\n"
            "1 Sol Ring\n"
            "1 Rhystic Study\n"
            "96 Forest\n"
        )
        checked = guest.post("/api/play-decks/check", json={"text": dbs_text}, headers=MARK)
        assert checked.status_code == 200
        cdata = checked.json()
        assert cdata["ok"] is True, cdata["problems"]
        assert set(cdata["commanders"]) == {"Tymna the Weaver", "Thrasios, Triton Hero"}
        assert cdata["count"] == 100

        # Save with empty name -> auto-named from commanders!
        saved = guest.post("/api/play-decks", json={"name": "", "text": dbs_text}, headers=MARK)
        assert saved.status_code == 200
        sdata = saved.json()
        assert sdata["ok"] is True
        assert "Tymna" in sdata["name"]

        # Choose deck and ready up at the WLAN table
        picked = guest.post("/api/friends/deck", json={"ref": f"play:{sdata['id']}"}, headers=MARK)
        assert picked.status_code == 200, picked.text
        ready = guest.post("/api/friends/ready", json={"ready": True}, headers=MARK)
        assert ready.status_code == 200
        my_seat = next(s for s in ready.json()["seats"] if s["you"])
        assert my_seat["ready"] is True
        assert set(my_seat["commanders"]) == {"Tymna the Weaver", "Thrasios, Triton Hero"}

        # Snapshot passes engine_check + launch checks
        snap = play_decks.load_snapshot(folder, sdata["id"])
        assert launch.cards_unsupported_by_engine(snap) == []
        assert launch.cards_unknown_to_pilots(snap) == []


def test_freunde_page_has_inline_paste_workflow_with_bilingual_copy() -> None:
    """freunde.js offers inline deck paste with clipboard button and live validation (EN + DE)."""
    js = (STATIC / "freunde.js").read_text(encoding="utf-8")
    assert "/api/play-decks/check" in js
    assert "clipboard.readText" in js
    assert "Paste from clipboard" in js
    assert "Aus Zwischenablage" in js


# ---------------------------------------------------------------------------------------------
# Part 4: Mobile 412 px Ergonomics CSS Invariants
# ---------------------------------------------------------------------------------------------


def test_mobile_412px_css_invariants() -> None:
    """Mobile touch targets >= 44px, stack/log tabs reachable, command tax visible,
    5-6 seat non-overlap, chat 16px, and sticky lobby-actions height cap."""
    partie_karten = (STATIC / "partie_karten.css").read_text(encoding="utf-8")
    partie_tisch = (STATIC / "partie_tisch.css").read_text(encoding="utf-8")
    partie_css = (STATIC / "partie.css").read_text(encoding="utf-8")
    runde_css = (STATIC / "runde.css").read_text(encoding="utf-8")
    freunde_css = (STATIC / "freunde.css").read_text(encoding="utf-8")

    # 1. partie_karten.css: do NOT hide #controls or .side-tabs / #side-pane-stack / #side-pane-log
    #    during target/mode/use decisions!
    assert ":is(#controls,#cmd-radar" not in partie_karten, (
        "#controls must stay visible during target/mode/use decisions on mobile"
    )
    assert "#side-body>:not(#human-decision,#combat-preview){display:none}" not in partie_karten, (
        "Stack and Log tabs/panes must stay reachable during target/mode/use decisions on mobile"
    )
    assert (
        ".side-tabs" in partie_karten
        and "#side-pane-stack" in partie_karten
        and "#side-pane-log" in partie_karten
    )

    # 2. partie_karten.css & partie.css: >= 44px mobile touch targets (after desktop rules)
    assert re.search(
        r"\.seat-plate\s+:is\(\.cmd-matrix-btn,\.seat-focus-btn\)\{[^}]*min-height:\s*44px",
        partie_karten,
    )
    assert re.search(
        r"\.zone-stats\s+button\{[^}]*min-height:\s*44px",
        partie_karten,
    )
    mobile_tail = partie_css[partie_css.rindex("@media (max-width:1000px)") :]
    for sel in (r"\.row-pill", r"\.seat-pick", r"\.side-tab", r"\.human-opt"):
        assert re.search(sel + r"\{[^}]*min-height:\s*44px", mobile_tail), sel

    # 3. partie_tisch.css: .near-command-tax must remain visible compactly on mobile
    assert ".near-command-tax{display:none}" not in partie_tisch
    assert ".near-command>:not(.cards){display:none}" not in partie_tisch

    # 4. runde.css: 5-6 seat mobile non-overlap and >= 44px touch targets
    mobile_runde = runde_css[runde_css.index("@media (max-width:900px)") :]
    assert re.search(r"\.mode\s+button\{[^}]*min-height:\s*44px", mobile_runde)
    assert re.search(r"#table-rules\s+summary\{[^}]*min-height:\s*44px", mobile_runde)
    assert re.search(r"\.rules-grid\s+:is\(select,input\)\{[^}]*min-height:\s*44px", mobile_runde)
    assert re.search(
        r'\[data-seats="5"\].*\[data-seats="6"\][^\n]*\.round-start\{[^}]*width:\s*(?:8\d|9\d)px',
        mobile_runde,
    )

    # 5. freunde.css: explicit 16px on #chat-text and max-height cap on sticky .lobby-actions
    assert re.search(r"#chat-text\{[^}]*font-size:\s*16px", freunde_css)
    mobile_freunde = freunde_css[freunde_css.index("@media(max-width:899px)") :]
    assert re.search(r"\.lobby-actions\{[^}]*max-height:", mobile_freunde)


@pytest.mark.external
def test_real_engine_dbs_text_export_wlan_guest_paste_with_finder_cards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real-engine end-to-end test: DBS default text export (including partner commanders & MDFC
    cards outside CPL's inventory) -> WLAN guest paste -> live XMage game + seat hand privacy.
    """
    import itertools
    import time

    command = launch.engine_command(tmp_path)
    if command is None:
        pytest.skip("NOT RUN (not a pass): no XMage bridge command available")
    jar = next((Path(a) for prev, a in itertools.pairwise(command) if prev == "-jar"), None)
    if jar is None or not jar.is_file():
        pytest.skip(f"NOT RUN (not a pass): missing bridge jar in {command!r}")

    folder = tmp_path / "studio"
    store = card_store(folder)
    assert store.connection.execute("SELECT COUNT(*) FROM inventory").fetchone()[0] == 0
    store.close()

    monkeypatch.setattr(friends_web.GuestServer, "start", lambda self: setattr(self, "port", 8766))
    monkeypatch.setattr(friends_web, "home_addresses", lambda: ["192.168.0.5"])
    app = create_app(folder)

    dbs_guest_text = (
        "# ENTWURF / DRAFT — unverbindlicher Arbeitsstand\n"
        "# Status: draft\n"
        "# Labels: Partner, Kartenfinder\n"
        "1 Tymna the Weaver (Commander)\n"
        "1 Thrasios, Triton Hero (Commander)\n"
        "1 Bala Ged Recovery // Bala Ged Sanctuary\n"
        "1 Swords to Plowshares\n"
        "1 Rhystic Study\n"
        "1 Sol Ring\n"
        "1 Command Tower\n"
        "1 Opt\n"
        "1 Llanowar Elves\n"
        "91 Forest\n"
    )
    host_text = f"1 {CHULANE} (Commander)\n1 Sol Ring\n1 Rhystic Study\n97 Forest\n"

    game_id: str | None = None
    with TestClient(app, base_url="http://127.0.0.1") as host:
        opened = host.post(
            "/api/friends/open", json={"name": "Host", "seats": 2}, headers=MARK
        ).json()
        guest = TestClient(app.state.guest_server._make_app(), base_url="http://192.168.0.5:8766")
        try:
            joined = guest.post(
                "/api/friends/join",
                json={"code": opened["code"], "name": "Kumpel"},
                headers=MARK,
            )
            assert joined.status_code == 200, joined.text

            # Guest checks & saves DBS text export with empty name (auto-named from commanders)
            checked = guest.post(
                "/api/play-decks/check", json={"text": dbs_guest_text}, headers=MARK
            )
            assert checked.status_code == 200, checked.text
            assert checked.json()["ok"] is True
            assert checked.json()["count"] == 100

            saved_guest = guest.post(
                "/api/play-decks", json={"name": "", "text": dbs_guest_text}, headers=MARK
            )
            assert saved_guest.status_code == 200, saved_guest.text
            guest_deck = saved_guest.json()
            assert guest_deck["ok"] is True
            assert "Tymna" in guest_deck["name"]

            saved_host = host.post(
                "/api/play-decks", json={"name": "", "text": host_text}, headers=MARK
            )
            assert saved_host.status_code == 200, saved_host.text
            host_deck = saved_host.json()
            assert host_deck["ok"] is True

            assert (
                guest.post(
                    "/api/friends/deck", json={"ref": f"play:{guest_deck['id']}"}, headers=MARK
                ).status_code
                == 200
            )
            assert (
                host.post(
                    "/api/friends/deck", json={"ref": f"play:{host_deck['id']}"}, headers=MARK
                ).status_code
                == 200
            )
            assert (
                guest.post("/api/friends/ready", json={"ready": True}, headers=MARK).status_code
                == 200
            )
            assert (
                host.post("/api/friends/ready", json={"ready": True}, headers=MARK).status_code
                == 200
            )

            started = host.post("/api/friends/start", json={"seed": 17}, headers=MARK)
            assert started.status_code == 200, started.text
            game_id = started.json()["game_id"]

            # Poll real XMage engine until both host and guest receive and keep opening hands
            answered_ids: set[str] = set()
            kept_seats: set[int] = set()
            saw_guest_commanders = False
            saw_priority = False
            deadline = time.monotonic() + 90.0
            while time.monotonic() < deadline:
                host_view = host.get(f"/api/play/{game_id}").json()
                guest_view = guest.get(f"/api/play/{game_id}").json()
                assert not host_view.get("error"), host_view
                assert not guest_view.get("error"), guest_view

                for seat_idx, client, view in ((0, host, host_view), (1, guest, guest_view)):
                    pending = view.get("pending_decision")
                    if not isinstance(pending, dict):
                        continue
                    d_id = str(pending["decision_id"])
                    d_cls = str(pending.get("decision_class") or "")
                    # Strict seat hand isolation on real XMage state
                    players = (pending.get("pilot_state") or {}).get("players") or []
                    for p in players:
                        p_seat = p.get("seat")
                        if p_seat == 1:
                            cmd_names = {c.get("name") for c in (p.get("command") or [])}
                            if {"Tymna the Weaver", "Thrasios, Triton Hero"} <= cmd_names:
                                saw_guest_commanders = True
                        if p_seat == seat_idx:
                            if d_cls == "mulligan":
                                assert len(p.get("hand") or []) == 7
                        else:
                            assert not p.get("hand"), f"seat {seat_idx} saw opponent hand: {p}"

                    if d_id in answered_ids:
                        continue
                    if d_cls == "mulligan":
                        keep = next(
                            o for o in pending["legal_options"] if o.get("option_type") == "keep"
                        )
                        ans = client.post(
                            f"/api/play/{game_id}/decision",
                            json={"decision_id": d_id, "selected_option_ids": [keep["option_id"]]},
                            headers=MARK,
                        )
                        assert ans.status_code == 200, ans.text
                        answered_ids.add(d_id)
                        kept_seats.add(seat_idx)
                    elif d_cls == "priority" and kept_seats == {0, 1}:
                        saw_priority = True
                    elif pending.get("legal_options"):
                        first = pending["legal_options"][0]
                        ans = client.post(
                            f"/api/play/{game_id}/decision",
                            json={"decision_id": d_id, "selected_option_ids": [first["option_id"]]},
                            headers=MARK,
                        )
                        assert ans.status_code == 200, ans.text
                        answered_ids.add(d_id)
                if saw_priority:
                    break
                time.sleep(0.15)

            assert kept_seats == {0, 1}, f"both seats must keep real opening hands: {kept_seats}"
            assert saw_guest_commanders, "XMage must place both DBS partner commanders in command"
            assert saw_priority, "XMage should reach turn 1 priority after both seats keep"
        finally:
            if game_id is not None:
                host.post(f"/api/play/{game_id}/concede", headers=MARK)
                guest.post(f"/api/play/{game_id}/concede", headers=MARK)
            host.post("/api/friends/close", headers=MARK)


@pytest.mark.external
def test_real_engine_dbs_moxfield_finder_deck_full_game_to_completion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real-engine E30 full-game test: exact Moxfield text produced by
    ``deckbuild_studio.decks.export_revision(..., require_legal=True, export_format="moxfield")``
    containing cards added solely through DBS's card finder (``finder.add`` / ``table_cards.json``,
    outside both DBS's and CPL's collections) -> WLAN guest paste -> full XMage game played to
    its natural end (``status == "finished"``, winner declared, zero concedes, zero hand leaks).
    """
    import itertools
    import time

    from tests.unit.test_human_seat_play_1169 import _ActiveScript

    command = launch.engine_command(tmp_path)
    if command is None:
        pytest.skip("NOT RUN (not a pass): no XMage bridge command available")
    jar = next((Path(a) for prev, a in itertools.pairwise(command) if prev == "-jar"), None)
    if jar is None or not jar.is_file():
        pytest.skip(f"NOT RUN (not a pass): missing bridge jar in {command!r}")

    folder = tmp_path / "studio"
    store = card_store(folder)
    assert store.connection.execute("SELECT COUNT(*) FROM inventory").fetchone()[0] == 0
    store.close()

    # Exact output of deckbuild_studio.decks.export_revision(..., require_legal=True,
    # export_format="moxfield") where only the commander + basic lands were in DBS's collection
    # and all 22 non-basic cards were added solely through deckbuild_studio.finder.add().
    dbs_moxfield_export = (
        "1 Atraxa, Praetors' Voice *CMDR*\n"
        "1 Bala Ged Recovery // Bala Ged Sanctuary\n"
        "1 Command Tower\n"
        "1 Emrakul, the Promised End\n"
        "24 Forest\n"
        "20 Island\n"
        "1 Ley Weaver\n"
        "1 Llanowar Elves\n"
        "1 Lore Weaver\n"
        "1 Opt\n"
        "1 Othelm, Sigardian Outcast\n"
        "1 Parhelion II\n"
        "1 Pir, Imaginative Rascal\n"
        "18 Plains\n"
        "1 Raised by Giants\n"
        "1 Rhystic Study\n"
        "1 Rose Tyler\n"
        "1 Shorikai, Genesis Engine\n"
        "1 Snow-Covered Forest\n"
        "1 Sol Ring\n"
        "15 Swamp\n"
        "1 Swords to Plowshares\n"
        "1 Teferi, Temporal Archmage\n"
        "1 Thrasios, Triton Hero\n"
        "1 Toothy, Imaginary Friend\n"
        "1 Tymna the Weaver\n"
        "1 Wilson, Refined Grizzly\n"
    )
    finder_cards_outside_both_collections = frozenset(
        {
            "Bala Ged Recovery // Bala Ged Sanctuary",
            "Bala Ged Recovery",
            "Bala Ged Sanctuary",
            "Emrakul, the Promised End",
            "Ley Weaver",
            "Lore Weaver",
            "Othelm, Sigardian Outcast",
            "Parhelion II",
            "Pir, Imaginative Rascal",
            "Raised by Giants",
            "Rhystic Study",
            "Rose Tyler",
            "Shorikai, Genesis Engine",
            "Snow-Covered Forest",
            "Teferi, Temporal Archmage",
            "Thrasios, Triton Hero",
            "Toothy, Imaginary Friend",
            "Tymna the Weaver",
            "Wilson, Refined Grizzly",
        }
    )

    monkeypatch.setattr(friends_web.GuestServer, "start", lambda self: setattr(self, "port", 8766))
    monkeypatch.setattr(friends_web, "home_addresses", lambda: ["192.168.0.5"])
    app = create_app(folder)

    with TestClient(app, base_url="http://127.0.0.1") as host:
        opened = host.post(
            "/api/friends/open",
            json={"name": "Host", "seats": 2, "host_plays": False},
            headers=MARK,
        )
        assert opened.status_code == 200, opened.text
        code = opened.json()["code"]
        guest = TestClient(app.state.guest_server._make_app(), base_url="http://192.168.0.5:8766")

        try:
            joined = guest.post(
                "/api/friends/join",
                json={"code": code, "name": "Kumpel"},
                headers=MARK,
            )
            assert joined.status_code == 200, joined.text

            # Guest validates & saves the exact DBS Moxfield export via WLAN play-decks routes
            checked = guest.post(
                "/api/play-decks/check", json={"text": dbs_moxfield_export}, headers=MARK
            )
            assert checked.status_code == 200, checked.text
            cdata = checked.json()
            assert cdata["ok"] is True, cdata["problems"]
            assert cdata["count"] == 100
            assert cdata["commanders"] == ["Atraxa, Praetors' Voice"]

            saved = guest.post(
                "/api/play-decks",
                json={"name": "", "text": dbs_moxfield_export},
                headers=MARK,
            )
            assert saved.status_code == 200, saved.text
            sdata = saved.json()
            assert sdata["ok"] is True
            assert sdata["name"] == "Atraxa, Praetors' Voice"

            snap = play_decks.load_snapshot(folder, sdata["id"])
            assert launch.cards_unsupported_by_engine(snap) == []
            assert launch.cards_unknown_to_pilots(snap) == []

            assert (
                guest.post(
                    "/api/friends/deck", json={"ref": f"play:{sdata['id']}"}, headers=MARK
                ).status_code
                == 200
            )
            assert (
                guest.post("/api/friends/ready", json={"ready": True}, headers=MARK).status_code
                == 200
            )
            assert (
                host.post("/api/friends/seat/1", json={"kind": "ai"}, headers=MARK).status_code
                == 200
            )
            assert (
                host.post(
                    "/api/friends/seat/1/deck",
                    json={"ref": "precon:precon/2024/animated_army"},
                    headers=MARK,
                ).status_code
                == 200
            )

            started = host.post(
                "/api/friends/start", json={"seed": 42, "ai_delay_ms": 0}, headers=MARK
            )
            assert started.status_code == 200, started.text
            game_id = started.json()["game_id"]

            script = _ActiveScript(mulligans=0)
            answered: dict[str, int] = {}
            answered_ids: set[str] = set()
            finder_drawn: set[str] = set()
            finder_battlefield: set[str] = set()
            privacy_checks = 0
            frame_cursor = 0
            max_turn = 0
            state: dict[str, object] = {}
            deadline = time.monotonic() + 600.0
            while time.monotonic() < deadline:
                resp = guest.get(f"/api/play/{game_id}?after={frame_cursor}")
                assert resp.status_code == 200, resp.text
                state = resp.json()
                assert not state.get("error"), state

                frames = state.get("frames") or []
                if isinstance(frames, list) and frames:
                    for frame in frames:
                        if not state.get("hands_revealed") and isinstance(frame, dict):
                            for pl in frame.get("players") or []:
                                if isinstance(pl, dict) and pl.get("seat") == 1:
                                    assert not pl.get("hand"), f"AI hand leaked in frame: {pl}"
                                    privacy_checks += 1
                    raw_fc = state.get("frame_count")
                    if isinstance(raw_fc, int):
                        frame_cursor = raw_fc

                if not state.get("hands_revealed"):
                    tv = state.get("table_view")
                    if isinstance(tv, dict):
                        for pl in tv.get("players") or []:
                            if isinstance(pl, dict) and pl.get("seat") == 1:
                                assert not pl.get("hand"), f"AI hand leaked in table_view: {pl}"
                                privacy_checks += 1

                pending = state.get("pending_decision")
                if not isinstance(pending, dict):
                    if not state.get("running"):
                        break
                    time.sleep(0.1)
                    continue

                ps = pending.get("pilot_state") or {}
                if isinstance(ps, dict):
                    turn = ps.get("turn_number")
                    if isinstance(turn, int) and turn > max_turn:
                        max_turn = turn
                    for pl in ps.get("players") or []:
                        if not isinstance(pl, dict):
                            continue
                        if pl.get("seat") == 1 and not state.get("hands_revealed"):
                            assert not pl.get("hand"), f"AI hand leaked in pilot_state: {pl}"
                            privacy_checks += 1
                        elif pl.get("seat") == 0:
                            for c in pl.get("hand") or []:
                                name = str(c.get("name") or "")
                                if name in finder_cards_outside_both_collections:
                                    finder_drawn.add(name)
                            for c in pl.get("battlefield") or []:
                                name = str(c.get("name") or "")
                                if name in finder_cards_outside_both_collections:
                                    finder_battlefield.add(name)

                d_id = str(pending["decision_id"])
                if d_id in answered_ids:
                    time.sleep(0.05)
                    continue
                cls = str(pending["decision_class"])
                body = script.answer(pending)
                reply = guest.post(f"/api/play/{game_id}/decision", json=body, headers=MARK)
                assert reply.status_code == 200, (cls, body, reply.text)
                answered_ids.add(d_id)
                answered[cls] = answered.get(cls, 0) + 1
            else:
                pytest.fail(f"full game did not finish within time box; answered={answered}")

            result = state.get("result") or {}
            assert isinstance(result, dict)
            assert state.get("running") is False
            assert result.get("status") == "finished", result
            assert result.get("winner_seats"), result
            assert state.get("hands_revealed") is True
            assert isinstance(result.get("forced_decisions_skipped"), int)
            assert result["forced_decisions_skipped"] > 0
            assert max_turn >= 10, max_turn
            assert privacy_checks > 0
            assert finder_drawn, "expected DBS finder cards to be drawn during full game"
            assert finder_battlefield, (
                "expected at least one DBS finder card to resolve onto the battlefield"
            )
            print(
                "E30 DBS Moxfield finder full game:",
                "result=",
                result,
                "max_turn=",
                max_turn,
                "human_decisions=",
                sum(answered.values()),
                answered,
                "privacy_checks=",
                privacy_checks,
                "finder_drawn=",
                sorted(finder_drawn),
                "finder_battlefield=",
                sorted(finder_battlefield),
            )
        finally:
            host.post("/api/friends/close", headers=MARK)
            app.state.play_manager.shutdown_all()

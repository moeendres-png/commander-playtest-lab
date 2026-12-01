"""PLAY (#1941, MP-16): Web-Audio-Engine — asymmetrisches 6-Sitz-Murmur-Gate.

The engine is pure frontend synthesis (no sound files). Tests drive it in
node with a fake AudioContext/document/storage and assert the mixing matrix
(AI routine silent, AI triggers -12 dB bundled, AI casts/combat -6 dB
seat-panned, foreground 0 dB with ducking), the 8-voice pool with
oldest-first stealing, the retrigger policies, the FEEL slider defaults,
one-click mute persistence and the [!] tab-title second channel.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = ROOT / "src" / "commander_lab" / "studio" / "static"

FAKES = r"""
class P { constructor(v){ this.value=v; this.calls=[]; }
  setValueAtTime(v,t){ this.calls.push(['set',v,t]); this.value=v; }
  linearRampToValueAtTime(v,t){ this.calls.push(['lin',v,t]); this.value=v; }
  exponentialRampToValueAtTime(v,t){ this.calls.push(['exp',v,t]); this.value=v; }
  setTargetAtTime(v,t,c){ this.calls.push(['target',v,t,c]); this.value=v; }
  cancelScheduledValues(t){ this.calls.push(['cancel',t]); } }
class N { constructor(k){ this.kind=k; this.out=[]; } connect(d){ this.out.push(d); } disconnect(){} }
class G extends N { constructor(){ super('gain'); this.gain=new P(1); } }
class O extends N { constructor(){ super('osc'); this.type='sine'; this.frequency=new P(440);
  this.started=[]; this.stopped=[]; this.onended=null; }
  start(t){ this.started.push(t); } stop(t){ this.stopped.push(t); } }
class B extends N { constructor(){ super('buf'); this.buffer=null; this.playbackRate=new P(1);
  this.started=[]; this.stopped=[]; this.onended=null; }
  start(t,o){ this.started.push(t); } stop(t){ this.stopped.push(t); } }
class F extends N { constructor(){ super('filter'); this.type='bandpass'; this.frequency=new P(350); this.Q=new P(1); } }
class C extends N { constructor(){ super('comp'); this.threshold=new P(-24); this.knee=new P(30);
  this.ratio=new P(12); this.attack=new P(0.003); this.release=new P(0.25); } }
class SP extends N { constructor(){ super('panner'); this.pan=new P(0); } }
class FakeCtx { constructor(){ this.currentTime=0; this.state='suspended'; this.sampleRate=44100;
    this.destination=new N('dest'); this.gains=[]; this.oscs=[]; this.bufs=[]; this.comps=[]; this.panners=[]; this.resumeCalls=0; }
  resume(){ this.resumeCalls++; this.state='running'; return Promise.resolve(); }
  createGain(){ const g=new G(); this.gains.push(g); return g; }
  createOscillator(){ const o=new O(); this.oscs.push(o); return o; }
  createBufferSource(){ const b=new B(); this.bufs.push(b); return b; }
  createBiquadFilter(){ return new F(); }
  createDynamicsCompressor(){ const c=new C(); this.comps.push(c); return c; }
  createStereoPanner(){ const p=new SP(); this.panners.push(p); return p; }
  createBuffer(ch,len,sr){ return { getChannelData(){ return new Float32Array(len); } }; } }
class FakeDoc { constructor(){ this.hidden=false; this.title='Commander Studio: Partie'; this.listeners={}; }
  addEventListener(t,f){ (this.listeners[t]=this.listeners[t]||[]).push(f); }
  dispatch(t){ for (const f of this.listeners[t]||[]) f(); } }
class FakeStorage { constructor(){ this.map={}; }
  getItem(k){ return k in this.map ? this.map[k] : null; } setItem(k,v){ this.map[k]=String(v); } }
const A = require('./audio_ux.js');
function makeEngine() {
  const doc = new FakeDoc(); const storage = new FakeStorage(); const ctxs = [];
  class Ctx extends FakeCtx { constructor(){ super(); ctxs.push(this); } }
  const engine = A.createEngine({ AudioContext: Ctx, document: doc, storage, random: () => 0.5 });
  return { engine, doc, storage, ctxs };
}
"""


def _node_json(script: str) -> object:
    proc = subprocess.run(
        ["node", "-e", FAKES + script],
        cwd=STATIC_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def test_classification_matrix_and_pan() -> None:
    out = _node_json(
        """
        const view = { humanSeats: [0], humanSeat: 0, seatCount: 6 };
        const c = (evt) => A.classifyEvent(evt, view);
        console.log(JSON.stringify({
          aiDraw: c({ kind: 'draw', actorSeat: 2 }),
          aiTap: c({ kind: 'tap', actorSeat: 2 }),
          aiLand: c({ kind: 'land', actorSeat: 2 }),
          aiMana: c({ kind: 'mana', actorSeat: 2 }),
          aiTrigger: c({ kind: 'trigger', actorSeat: 2 }),
          aiCast: c({ kind: 'cast', actorSeat: 1 }),
          aiCommander: c({ kind: 'commander_cast', actorSeat: 3 }),
          aiAttackOnHuman: c({ kind: 'attack', actorSeat: 2, targetSeat: 0 }),
          aiAttackElsewhere: c({ kind: 'attack', actorSeat: 2, targetSeat: 3 }),
          aiBlock: c({ kind: 'block', actorSeat: 4 }),
          humanCast: c({ kind: 'cast', actorSeat: 0 }),
          humanDraw: c({ kind: 'draw', actorSeat: 0 }),
          priority: c({ kind: 'priority', actorSeat: 0 }),
          wipe: c({ kind: 'wipe', actorSeat: 5 }),
          elimination: c({ kind: 'elimination', actorSeat: 5 }),
          unknown: c({ kind: 'scry', actorSeat: 1 }),
          panOwn: A.seatPan(0, 0, 6),
          panAcross: A.seatPan(3, 0, 6),
          panLeft4: A.seatPan(1, 0, 4),
          panRight4: A.seatPan(3, 0, 4),
          panDuel: A.seatPan(1, 0, 2),
          panBad: A.seatPan(1, 0, 1),
          gainMurmur: A.dbToGain(A.BUS_DB.murmur),
          gainSeat: A.dbToGain(A.BUS_DB.seat),
          gainSilent: A.dbToGain(A.BUS_DB.silent),
          defaults: A.DEFAULT_SETTINGS,
          maxVoices: A.MAX_VOICES,
          panLimit: A.PAN_LIMIT
        }));
        """
    )
    # KI-Routine ist stumm (Silent-Bus, kein Sound).
    for key in ("aiDraw", "aiTap", "aiLand", "aiMana"):
        assert out[key]["bus"] == "silent", key
        assert out[key]["sound"] is None, key
    # KI-Trigger: Murmur-Bus, gebuendelt per ignore-Fenster.
    assert out["aiTrigger"]["bus"] == "murmur"
    assert out["aiTrigger"]["sound"] == "trigger_ping"
    assert out["aiTrigger"]["retrigger"] == "ignore"
    assert out["aiTrigger"]["ignoreMs"] == 300
    # KI-Cast: Sitz-Bus, gepannt (Sitz 1 von 6: sin(60°)*0,65).
    assert out["aiCast"]["bus"] == "seat"
    assert abs(out["aiCast"]["pan"] - 0.5629) < 0.001
    # Commander-Cast ist immer Vordergrund, Angriffe auf den Menschen auch.
    assert out["aiCommander"]["bus"] == "foreground"
    assert out["aiCommander"]["sound"] == "commander_stinger"
    assert out["aiAttackOnHuman"]["bus"] == "foreground"
    assert out["aiAttackOnHuman"]["sound"] == "attack_incoming"
    assert out["aiAttackElsewhere"]["bus"] == "seat"
    assert out["aiBlock"]["bus"] == "seat"
    # Eigene Aktionen: Vordergrund 0 dB, Pan 0.
    assert out["humanCast"]["bus"] == "foreground"
    assert out["humanCast"]["pan"] == 0
    assert out["humanDraw"]["bus"] == "foreground"
    # Prioritaet laeuft ueber den Alerts-Kanal.
    assert out["priority"]["bus"] == "foreground"
    assert out["priority"]["channel"] == "alerts"
    assert out["priority"]["sound"] == "priority_chime"
    assert out["wipe"]["bus"] == "foreground"
    assert out["elimination"]["bus"] == "foreground"
    # Unbekannte Ereignisarten werden nie vertont (kein erfundener Zustand).
    assert out["unknown"] is None
    # Pan-Geometrie: eigener Sitz 0, gegenueber 0, hart auf ±0,65 begrenzt.
    assert out["panOwn"] == 0
    assert abs(out["panAcross"]) < 1e-9
    assert out["panLeft4"] == 0.65
    assert out["panRight4"] == -0.65
    assert abs(out["panDuel"]) < 1e-9
    assert out["panBad"] == 0
    # Mischmatrix in Gain-Werten.
    assert abs(out["gainMurmur"] - 0.2512) < 0.001
    assert abs(out["gainSeat"] - 0.5012) < 0.001
    assert out["gainSilent"] == 0
    # FEEL-Defaults: Master 50 %, SFX 80 %, Alerts 90 %, Ambience 0 % (Opt-in).
    assert out["defaults"] == {
        "master": 0.5,
        "sfx": 0.8,
        "alerts": 0.9,
        "ambience": 0,
        "muted": False,
    }
    assert out["maxVoices"] == 8
    assert out["panLimit"] == 0.65


def test_unlock_lifecycle_and_master_chain() -> None:
    out = _node_json(
        """
        const { engine, doc, ctxs } = makeEngine();
        const view = { humanSeats: [0], humanSeat: 0, seatCount: 4 };
        const before = engine.play({ kind: 'cast', actorSeat: 0 }, view);
        engine.attach();
        const afterAttach = engine.play({ kind: 'cast', actorSeat: 0 }, view);
        doc.dispatch('pointerdown');
        const ctx = ctxs[0];
        const gainsBefore = ctx.gains.length;
        doc.dispatch('pointerdown');
        const gainsStable = ctx.gains.length === gainsBefore;
        const inn = engine._internals();
        const murmurBusBase = inn.busGain.murmur.gain.value;
        const seatBusBase = inn.busGain.seat.gain.value;
        const after = engine.play({ kind: 'cast', actorSeat: 0 }, view);
        console.log(JSON.stringify({
          before, afterAttach, after,
          ctxCount: ctxs.length,
          gainsStable,
          resumeCalls: ctx.resumeCalls,
          unlocked: engine.isUnlocked(),
          masterValue: inn.master.gain.value,
          masterToComp: inn.master.out[0].kind,
          compToDest: inn.channelGain ? (ctx.comps[0].out[0] === ctx.destination) : false,
          sfxValue: inn.channelGain.sfx.gain.value,
          alertsValue: inn.channelGain.alerts.gain.value,
          ambienceValue: inn.channelGain.ambience.gain.value,
          murmurBusBase, seatBusBase,
          murmurBusDucked: inn.busGain.murmur.gain.value,
          fgBus: inn.busGain.foreground.gain.value
        }));
        """
    )
    # Vor der ersten Geste: kein Kontext, kein Sound, kein Fehler.
    assert out["before"] == {"played": False, "reason": "locked"}
    assert out["afterAttach"]["played"] is False
    # Die Geste erzeugt den Kontext genau einmal, synchron, mit Resume.
    assert out["ctxCount"] == 1
    assert out["gainsStable"] is True
    assert out["resumeCalls"] >= 1
    assert out["unlocked"] is True
    assert out["after"]["played"] is True
    # Master-Kette: Master (0,5) -> Kompressor -> Destination; Kanal-Defaults.
    assert out["masterValue"] == 0.5
    assert out["masterToComp"] == "comp"
    assert out["compToDest"] is True
    assert out["sfxValue"] == 0.8
    assert out["alertsValue"] == 0.9
    assert out["ambienceValue"] == 0
    assert abs(out["murmurBusBase"] - 0.2512) < 0.001
    assert abs(out["seatBusBase"] - 0.5012) < 0.001
    # Der eigene Cast (Vordergrund) duckt den Murmur-Bus sofort um 8 dB.
    assert abs(out["murmurBusDucked"] - 0.1) < 0.001
    assert out["fgBus"] == 1


def test_voice_pool_cap_stealing_and_silence() -> None:
    out = _node_json(
        """
        const { engine, doc, ctxs } = makeEngine();
        engine.attach(); doc.dispatch('pointerdown');
        const ctx = ctxs[0];
        const view = { humanSeats: [0], humanSeat: 0, seatCount: 6 };
        let played = 0;
        for (let i = 0; i < 12; i += 1) {
          const r = engine.play({ kind: 'cast', actorSeat: 2 }, view);
          if (r.played) played += 1;
        }
        const activeAfterBurst = engine.activeVoices();
        const stolen = ctx.oscs.filter((o) => o.stopped.length >= 2).length;
        const silent = engine.play({ kind: 'draw', actorSeat: 3 }, view);
        const tapSilent = engine.play({ kind: 'tap', actorSeat: 3 }, view);
        console.log(JSON.stringify({
          played, activeAfterBurst, stolen,
          silent, tapSilent,
          activeAfterSilent: engine.activeVoices(),
          oscCount: ctx.oscs.length
        }));
        """
    )
    assert out["played"] == 12
    # Pool-Cap: nie mehr als 8 Stimmen, die 4 aeltesten wurden gestohlen.
    assert out["activeAfterBurst"] == 8
    assert out["stolen"] == 4
    # KI-Draws/Taps bleiben stumm und erzeugen keine Stimme.
    assert out["silent"] == {"played": False, "reason": "silent-bus", "bus": "silent"}
    assert out["tapSilent"]["played"] is False
    assert out["activeAfterSilent"] == 8
    assert out["oscCount"] == 12


def test_retrigger_policies() -> None:
    out = _node_json(
        """
        const { engine, doc, ctxs } = makeEngine();
        engine.attach(); doc.dispatch('keydown');
        const ctx = ctxs[0];
        const view = { humanSeats: [0], humanSeat: 0, seatCount: 6 };
        const t0 = engine.play({ kind: 'trigger', actorSeat: 2 }, view);
        ctx.currentTime = 0.1;
        const t1 = engine.play({ kind: 'trigger', actorSeat: 3 }, view);
        ctx.currentTime = 0.35;
        const t2 = engine.play({ kind: 'trigger', actorSeat: 2 }, view);
        ctx.currentTime = 1;
        const s0 = engine.play({ kind: 'commander_cast', actorSeat: 2 }, view);
        const oscsBefore = ctx.oscs.length;
        ctx.currentTime = 1.1;
        const s1 = engine.play({ kind: 'commander_cast', actorSeat: 2 }, view);
        const firstStingerStopped = ctx.oscs.slice(0, oscsBefore).some((o) => o.stopped.length >= 2);
        console.log(JSON.stringify({ t0, t1, t2, s0, s1, firstStingerStopped }));
        """
    )
    # ignore: Trigger-Buendel innerhalb von 300 ms kollabiert auf eine Stimme.
    assert out["t0"]["played"] is True
    assert out["t1"] == {
        "played": False,
        "reason": "retrigger-ignore",
        "bus": "murmur",
        "sound": "trigger_ping",
    }
    assert out["t2"]["played"] is True
    # restart: der zweite Stinger stoppt den ersten (klickfrei) und spielt neu.
    assert out["s0"]["played"] is True
    assert out["s1"]["played"] is True
    assert out["firstStingerStopped"] is True


def test_ducking_foreground_ducks_murmur_and_seat() -> None:
    out = _node_json(
        """
        const { engine, doc, ctxs } = makeEngine();
        engine.attach(); doc.dispatch('pointerdown');
        const ctx = ctxs[0];
        const view = { humanSeats: [0], humanSeat: 0, seatCount: 6 };
        const murmur = () => engine._internals().busGain.murmur.gain.calls.filter((c) => c[0] === 'target').map((c) => c[1]);
        engine.play({ kind: 'trigger', actorSeat: 2 }, view);
        const afterMurmurOnly = murmur().slice(-1)[0];
        engine.play({ kind: 'cast', actorSeat: 0 }, view);
        const whileForeground = murmur().slice(-1)[0];
        ctx.currentTime = 5;
        engine.play({ kind: 'trigger', actorSeat: 2 }, view);
        const afterForegroundEnded = murmur().slice(-1)[0];
        console.log(JSON.stringify({ afterMurmurOnly, whileForeground, afterForegroundEnded }));
        """
    )
    base = 0.2512  # -12 dB
    ducked = base * 0.3981  # weitere -8 dB Ducking
    assert abs(out["afterMurmurOnly"] - base) < 0.002
    assert abs(out["whileForeground"] - ducked) < 0.002
    assert abs(out["afterForegroundEnded"] - base) < 0.002


def test_settings_mute_persistence_and_title_alert() -> None:
    out = _node_json(
        """
        const { engine, doc, storage, ctxs } = makeEngine();
        engine.attach(); doc.dispatch('pointerdown');
        const inn = engine._internals();
        engine.setSettings({ master: 0.25 });
        const masterAfterSet = inn.master.gain.value;
        const mutedNow = engine.toggleMute();
        const masterMuted = inn.master.gain.value;
        const stored = JSON.parse(storage.map[A.STORAGE_KEY]);
        const view = { humanSeats: [0], humanSeat: 0, seatCount: 6 };
        doc.hidden = true;
        const alert = engine.alertPriority(view);
        const titleFlagged = doc.title;
        engine.alertPriority(view);
        const titleTwice = doc.title;
        doc.hidden = false;
        doc.dispatch('visibilitychange');
        console.log(JSON.stringify({
          masterAfterSet, mutedNow, masterMuted, stored,
          alertPlayed: alert.played, alertChannel: alert.channel,
          titleFlagged, titleTwice, titleRestored: doc.title
        }));
        """
    )
    assert out["masterAfterSet"] == 0.25
    assert out["mutedNow"] is True
    assert out["masterMuted"] == 0
    assert out["stored"]["master"] == 0.25
    assert out["stored"]["muted"] is True
    # Zweikanal: Alert spielt ueber den Alerts-Kanal und markiert den Titel.
    assert out["alertPlayed"] is True
    assert out["alertChannel"] == "alerts"
    assert out["titleFlagged"] == "[!] Commander Studio: Partie"
    assert out["titleTwice"] == "[!] Commander Studio: Partie"
    assert out["titleRestored"] == "Commander Studio: Partie"


# ---------------------------------------------------------------------------
# Glue behaviour (partie.js): the derivation between frames and the engine
# is exercised verbatim — the audio block and resetFrames are extracted from
# partie.js and run in node against a recording engine stub. These tests pin
# the #1941 review findings: history/catch-up stays silent (live gate), a
# hands-revealed reset disarms the gate so the reload cannot burst, the
# frame-diff derivations (draw/wipe/elimination/commander cast) fire exactly
# on their published thresholds, and a malformed frame can never throw into
# the load path (FEEL-35).
# ---------------------------------------------------------------------------

GLUE_STUBS = r"""
const plays = [];
const fakeEngine = {
  attach() {},
  play(event, view) {
    plays.push({ kind: event.kind, actorSeat: event.actorSeat });
    return { played: true };
  },
  alertPriority() { return { played: true }; }
};
var StudioAudioUX = { createEngine: () => fakeEngine };
var StudioBoardUX = { classifyLogEntry: (frame) => frame.__cls || { kind: "none", cardName: null } };
var state = { frames: [], humanSeats: [0], facts: {} };
function resetSnapshotStore() {}
function isMinor(frame) { return Boolean(frame && frame.__minor); }
function answer(frame) { return ""; }
function seatName(seat) { return "Sitz " + (seat + 1); }
function seatLabel(seat) { return "Seat " + (seat + 1); }
function $(id) { return { textContent: "", dataset: {} }; }
function mkPlayer(seat, hand, battlefieldCount, lost) {
  return {
    seat, hand_count: hand, lost: Boolean(lost),
    battlefield: Array.from({ length: battlefieldCount }, (_, i) => ({ object_id: seat + "-" + i }))
  };
}
function mkFrame(seat, players, cls, extra) {
  return Object.assign({ seat, players, __cls: cls || null, commanders: {} }, extra || {});
}
"""


def _node_glue(scenario: str) -> object:
    partie = (STATIC_DIR / "partie.js").read_text(encoding="utf-8")
    audio_block = partie[
        partie.index("// ---- PLAY audio (MP-16") : partie.index("function appendLog(")
    ]
    reset_fn = partie[
        partie.index("function resetFrames()") : partie.index("async function loadMoreOnce(")
    ]
    proc = subprocess.run(
        ["node", "-e", GLUE_STUBS + audio_block + reset_fn + scenario],
        cwd=STATIC_DIR,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr[-1500:]
    return json.loads(proc.stdout)


def test_glue_live_gate_history_silent_live_frame_sounds() -> None:
    out = _node_glue(
        """
        const f0 = mkFrame(0, [mkPlayer(0, 7, 2), mkPlayer(1, 7, 3)], { kind: "cast", cardName: "Sol Ring" });
        const f1 = mkFrame(1, [mkPlayer(0, 7, 2), mkPlayer(1, 7, 3)], { kind: "cast", cardName: "Mana Crypt" });
        state.frames = [f0, f1];
        emitAudioForFrames(0);
        const historyPlays = plays.length;
        armAudioLive();
        const f2 = mkFrame(1, [mkPlayer(0, 7, 2), mkPlayer(1, 8, 3)], { kind: "cast", cardName: "Brainstorm" });
        state.frames.push(f2);
        emitAudioForFrames(2);
        console.log(JSON.stringify({
          historyPlays,
          livePlays: plays.slice(historyPlays).map((p) => p.kind + "@" + p.actorSeat)
        }));
        """
    )
    # Catch-up nach dem initialen Laden ist stumm (Live-Gate zu).
    assert out["historyPlays"] == 0
    # Ein live eintreffender Frame vertont seine bestaetigten Fakten:
    # Draw (Sitz 1, Hand 7 -> 8) und der klassifizierte Cast.
    assert out["livePlays"] == ["draw@1", "cast@1"]


def test_glue_reset_disarms_and_reload_cannot_burst() -> None:
    """Reviewer-Szenario (#1941, P2-1): Partie endet live, Hands-Revealed-Reset
    laedt die komplette Historie neu — kein Sound fuer die History-Frames."""
    out = _node_glue(
        """
        const mk = (seat, cls) => mkFrame(seat, [mkPlayer(0, 7, 2), mkPlayer(1, 7, 3)], cls);
        const history = [
          mk(0, { kind: "cast", cardName: "A" }),
          mk(1, { kind: "cast", cardName: "B" }),
          mk(0, { kind: "land", cardName: "C" })
        ];
        state.frames = history.slice();
        emitAudioForFrames(0);
        armAudioLive();
        const live = mk(1, { kind: "cast", cardName: "D" });
        state.frames.push(live);
        emitAudioForFrames(3);
        const liveCount = plays.length;
        resetFrames();
        const armedAfterReset = audioLiveArmed;
        state.frames.push(history[0], history[1]);
        emitAudioForFrames(0);
        state.frames.push(history[2], live);
        emitAudioForFrames(2);
        const afterReload = plays.length;
        armAudioLive();
        const next = mk(0, { kind: "cast", cardName: "E" });
        state.frames.push(next);
        emitAudioForFrames(4);
        console.log(JSON.stringify({
          liveCount, armedAfterReset, afterReload,
          finalCount: plays.length, kinds: plays.map((p) => p.kind)
        }));
        """
    )
    # Der eine Live-Frame vor dem Reset hat genau einen Sound erzeugt.
    assert out["liveCount"] == 1
    # Der Reset selbst disarmiert das Gate.
    assert out["armedAfterReset"] is False
    # Der Reload der gesamten Historie (zwei Seiten) bleibt stumm.
    assert out["afterReload"] == 1
    # Nach dem Reload (loadMoreOnce armiert wieder) toent der naechste
    # Live-Frame normal weiter.
    assert out["finalCount"] == 2
    assert out["kinds"] == ["cast", "cast"]


def test_glue_derivations_fire_on_their_thresholds_only() -> None:
    out = _node_glue(
        """
        armAudioLive();
        const run = (frames) => {
          plays.length = 0;
          state.frames = frames;
          emitAudioForFrames(1);
          return plays.map((p) => p.kind);
        };
        const two = (a, b) => [mkPlayer(0, 7, a), mkPlayer(1, 7, b)];
        console.log(JSON.stringify({
          drawPos: run([mkFrame(0, two(2, 5)), mkFrame(0, [mkPlayer(0, 7, 2), mkPlayer(1, 8, 5)])]),
          drawNeg: run([mkFrame(0, [mkPlayer(0, 7, 2), mkPlayer(1, 8, 5)]), mkFrame(0, [mkPlayer(0, 7, 2), mkPlayer(1, 6, 5)])]),
          wipePos: run([mkFrame(0, two(4, 3)), mkFrame(1, two(2, 1))]),
          wipeNeg: run([mkFrame(0, two(4, 3)), mkFrame(1, two(3, 1))]),
          elimPos: run([mkFrame(0, two(2, 2)), mkFrame(0, [mkPlayer(0, 7, 2), mkPlayer(1, 7, 2, true)])]),
          elimNeg: run([mkFrame(0, [mkPlayer(0, 7, 2), mkPlayer(1, 7, 2, true)]), mkFrame(0, [mkPlayer(0, 7, 2), mkPlayer(1, 7, 2, true)])]),
          ccPos: run([mkFrame(1, two(2, 2)), mkFrame(1, two(2, 2), { kind: "cast", cardName: "Chulane, Teller of Tales" }, { commanders: { 1: { commanders: [{ name: "Chulane, Teller of Tales" }] } } })]),
          ccNeg: run([mkFrame(1, two(2, 2)), mkFrame(1, two(2, 2), { kind: "cast", cardName: "Sol Ring" }, { commanders: { 1: { commanders: [{ name: "Chulane, Teller of Tales" }] } } })])
        }));
        """
    )
    # Draw: nur ein wachsender Handbestand des Sitzes.
    assert out["drawPos"] == ["draw"]
    assert out["drawNeg"] == []
    # Wipe: Battlefield schrumpft um >= 4 (3 reicht nicht).
    assert out["wipePos"] == ["wipe"]
    assert out["wipeNeg"] == []
    # Elimination: nur der Uebergang lost false -> true.
    assert out["elimPos"] == ["elimination"]
    assert out["elimNeg"] == []
    # Commander-Cast: nur wenn die geworfene Karte der Commander des Sitzes ist.
    assert out["ccPos"] == ["commander_cast"]
    assert out["ccNeg"] == ["cast"]


def test_glue_malformed_frame_never_throws_into_the_load() -> None:
    """P2-2 / FEEL-35: ein Frame ohne players-Array (und ein Vorgaenger ohne
    players) darf den Ladevorgang nie mit einem TypeError abbrechen."""
    out = _node_glue(
        """
        armAudioLive();
        const good0 = mkFrame(0, [mkPlayer(0, 7, 2), mkPlayer(1, 7, 2)]);
        const noPlayers = { seat: 1, __cls: { kind: "cast", cardName: "X" }, commanders: {} };
        const good2 = mkFrame(1, [mkPlayer(0, 7, 2), mkPlayer(1, 8, 2)], { kind: "cast", cardName: "Y" });
        let threw = false;
        state.frames = [good0, noPlayers, good2];
        try { emitAudioForFrames(1); } catch (error) { threw = true; }
        const kinds = plays.map((p) => p.kind);
        let threw2 = false;
        plays.length = 0;
        state.frames = [noPlayers, good2];
        try { emitAudioForFrames(0); } catch (error) { threw2 = true; }
        console.log(JSON.stringify({ threw, kinds, threw2, kinds2: plays.map((p) => p.kind) }));
        """
    )
    assert out["threw"] is False
    # Der Batch laeuft trotz des defekten Frames bis zum guten Frame weiter.
    assert "cast" in out["kinds"]
    assert out["threw2"] is False
    assert out["kinds2"] == ["cast", "cast"]


def test_glue_fixes_are_wired_statically() -> None:
    partie = (STATIC_DIR / "partie.js").read_text(encoding="utf-8")
    reset_body = partie.split("function resetFrames(", 1)[1].split("\nasync function ", 1)[0]
    assert "disarmAudioLive" in reset_body
    emit_body = partie.split("function emitAudioForFrames(", 1)[1].split(
        "\nfunction appendLog(", 1
    )[0]
    assert "try {" in emit_body and "catch (error)" in emit_body
    assert "frame.players || []" in emit_body
    assert "before.players || []" in emit_body


def test_partie_wiring_is_live_only_and_complete() -> None:
    html = (STATIC_DIR / "partie.html").read_text(encoding="utf-8")
    partie = (STATIC_DIR / "partie.js").read_text(encoding="utf-8")
    # Modul wird vor partie.js geladen, Mute-Knopf existiert im HUD.
    assert html.index("audio_ux.js") < html.index("partie.js")
    assert 'id="audio-mute"' in html
    assert '$("audio-mute")' in partie
    # Verdrahtung: Live-Frames, Prioritaets-Alert, Armierung erst nach Ladeende.
    assert "emitAudioForFrames(from)" in partie
    assert "audioLiveArmed = true" in partie
    assert "audioLiveArmed = false" in partie
    assert "alertPriority" in partie
    # Die Glue leitet nur bestaetigte Frame-Fakten ab (keine erfundenen Events).
    for needle in ('kind: "elimination"', 'kind: "draw"', 'kind: "wipe"', "commander_cast"):
        assert needle in partie, needle


def test_mute_button_aria_pressed_matches_its_label() -> None:
    """The label says what is on (Sound on / Sound off); aria-pressed follows the same meaning:
    pressed = sound on. It used to carry the muted state, contradicting the label."""
    out = _node_glue(
        """
        console.log(JSON.stringify({
          on: audioButtonState(false),
          off: audioButtonState(true),
        }));
        """
    )
    assert out["on"] == {"pressed": "true", "label": "🔊 Sound on"}
    assert out["off"] == {"pressed": "false", "label": "🔇 Sound off"}
    partie = (STATIC_DIR / "partie.js").read_text(encoding="utf-8")
    sync = partie.split("const syncAudioBtn = () => {", 1)[1].split("};", 1)[0]
    assert "audioButtonState(muted)" in sync
    assert 'setAttribute("aria-pressed", String(muted))' not in partie

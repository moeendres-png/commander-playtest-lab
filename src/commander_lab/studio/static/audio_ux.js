(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.StudioAudioUX = api;
})(typeof globalThis !== "undefined" ? globalThis : window, function () {
  "use strict";

  // PLAY Web-Audio-Engine (MP-16, #1941) — asymmetrisches 6-Sitz-Murmur-Gate.
  //
  // Wahrhaftigkeit: Diese Engine erfindet keine Ereignisse. Sie vertont nur
  // normalisierte Ereignisse, die die Partie-Glue aus engine-bestaetigten
  // Frames ableitet (Zonenwechsel, Leben, Handgroesse, Log-Klassifikation).
  // Kein Sound feuert vor dem Engine-Commit, keiner stellt Spielzustand dar,
  // den der Frame nicht zeigt. Alles wird per Web Audio API synthetisiert —
  // keine Sound-Dateien, keine externen Assets.
  //
  // Mischmatrix (4 Busse): KI-Routine (Draw/Tap/Land/Mana) laeuft auf den
  // Silent-Bus (nie hoerbar), KI-Trigger gebuendelt auf Murmur (-12 dB),
  // KI-Casts/Kaempfe auf den Sitz-Bus (-6 dB, sitzgepannt), Vordergrund
  // (eigene Aktionen, Prioritaet, Angriffe auf den Menschen, Commander-
  // Casts, Wipes, Eliminierungen) auf 0 dB mit Ducking der anderen Busse.

  const MAX_VOICES = 8;
  const PAN_LIMIT = 0.65;
  const DUCK_DB = -8;
  const STORAGE_KEY = "studio.play.audio";

  const BUS_DB = { silent: -Infinity, murmur: -12, seat: -6, foreground: 0 };

  const DEFAULT_SETTINGS = { master: 0.5, sfx: 0.8, alerts: 0.9, ambience: 0, muted: false };

  // Retrigger-Politiken nach FEEL-Spec: overlap (kurze Sounds <0,5 s),
  // restart (Stinger/Ticks 1–3 s), ignore (lange Alerts / Buendel-Fenster).
  const SOUNDS = {
    card_draw: { dur: 0.18, retrigger: "overlap" },
    tap_click: { dur: 0.07, retrigger: "overlap" },
    land_drop: { dur: 0.22, retrigger: "overlap" },
    mana_chime: { dur: 0.16, retrigger: "overlap" },
    trigger_ping: { dur: 0.14, retrigger: "ignore", ignoreMs: 300 },
    cast: { dur: 0.32, retrigger: "overlap" },
    combat_hit: { dur: 0.28, retrigger: "overlap" },
    attack_incoming: { dur: 0.4, retrigger: "restart" },
    commander_stinger: { dur: 0.6, retrigger: "restart" },
    wipe: { dur: 0.7, retrigger: "restart" },
    elimination: { dur: 0.8, retrigger: "restart" },
    priority_chime: { dur: 0.45, retrigger: "ignore", ignoreMs: 1000 }
  };

  function dbToGain(db) {
    if (db === -Infinity || db === null || db === undefined) return 0;
    return Math.pow(10, db / 20);
  }

  function clampPan(value) {
    if (!Number.isFinite(value)) return 0;
    return Math.max(-PAN_LIMIT, Math.min(PAN_LIMIT, value));
  }

  // Sitzposition am runden Tisch: eigener Sitz Mitte vorn (0), Gegner nach
  // Zugfolge-Abstand ueber den Bogen verteilt (Sinus), hart auf ±0,65 begrenzt.
  function seatPan(actorSeat, humanSeat, seatCount) {
    if (!Number.isInteger(actorSeat) || !Number.isInteger(seatCount) || seatCount < 2) return 0;
    const home = Number.isInteger(humanSeat) ? humanSeat : 0;
    const rel = (((actorSeat - home) % seatCount) + seatCount) % seatCount;
    if (rel === 0) return 0;
    return clampPan(Math.sin((2 * Math.PI * rel) / seatCount) * PAN_LIMIT);
  }

  // Reine Klassifikation: normalisiertes Ereignis -> Bus/Sound/Kanal/Pan.
  // evt: { kind, actorSeat, targetSeat } · view: { humanSeats, humanSeat, seatCount }
  function classifyEvent(evt, view) {
    if (!evt || typeof evt.kind !== "string") return null;
    const v = view || {};
    const humanSeats = Array.isArray(v.humanSeats) ? v.humanSeats : [];
    const seatCount = Number.isInteger(v.seatCount) ? v.seatCount : 0;
    const actorSeat = Number.isInteger(evt.actorSeat) ? evt.actorSeat : null;
    const isHuman = actorSeat !== null && humanSeats.includes(actorSeat);
    const pan = seatPan(actorSeat, v.humanSeat, seatCount);
    const out = (bus, sound, channel) => ({
      bus,
      sound,
      channel: channel || "sfx",
      pan: bus === "seat" || bus === "foreground" ? pan : 0,
      retrigger: sound && SOUNDS[sound] ? SOUNDS[sound].retrigger : "overlap",
      ignoreMs: sound && SOUNDS[sound] ? SOUNDS[sound].ignoreMs || 0 : 0
    });
    switch (evt.kind) {
      case "draw":
        return isHuman ? out("foreground", "card_draw") : out("silent", null);
      case "tap":
        return isHuman ? out("foreground", "tap_click") : out("silent", null);
      case "land":
        return isHuman ? out("foreground", "land_drop") : out("silent", null);
      case "mana":
        return isHuman ? out("foreground", "mana_chime") : out("silent", null);
      case "trigger":
        return isHuman ? out("foreground", "trigger_ping") : out("murmur", "trigger_ping");
      case "cast":
        return isHuman ? out("foreground", "cast") : out("seat", "cast");
      case "commander_cast":
        return out("foreground", "commander_stinger");
      case "attack": {
        const targetHuman = Number.isInteger(evt.targetSeat) && humanSeats.includes(evt.targetSeat);
        if (targetHuman && !isHuman) return out("foreground", "attack_incoming");
        return isHuman ? out("foreground", "combat_hit") : out("seat", "combat_hit");
      }
      case "block":
        return isHuman ? out("foreground", "combat_hit") : out("seat", "combat_hit");
      case "wipe":
        return out("foreground", "wipe");
      case "elimination":
        return out("foreground", "elimination");
      case "priority":
        return out("foreground", "priority_chime", "alerts");
      default:
        return null;
    }
  }

  // ---- Synthese-Rezepte (nur Web Audio, keine Dateien) -------------------
  // Jede Stimme laeuft ueber ihren eigenen Gain-Knoten mit klickfreier
  // Huellkurve (5-ms-Einblendung, exponentielles Ausklingen auf 0,0001).

  function tone(voice, opts) {
    const ctx = voice.ctx;
    const osc = ctx.createOscillator();
    osc.type = opts.type || "sine";
    const g = ctx.createGain();
    const start = ctx.currentTime + (opts.at || 0);
    const dur = opts.dur || 0.15;
    const rate = voice.rate || 1;
    osc.frequency.setValueAtTime(Math.max(1, (opts.f0 || 440) * rate), start);
    if (opts.f1) osc.frequency.exponentialRampToValueAtTime(Math.max(1, opts.f1 * rate), start + dur);
    g.gain.setValueAtTime(0.0001, start);
    g.gain.exponentialRampToValueAtTime(opts.gain || 0.2, start + 0.005);
    g.gain.exponentialRampToValueAtTime(0.0001, start + dur);
    osc.connect(g);
    g.connect(voice.gain);
    osc.start(start);
    osc.stop(start + dur + 0.05);
    voice.track(osc, start + dur);
  }

  function noise(voice, opts) {
    const ctx = voice.ctx;
    const src = ctx.createBufferSource();
    src.buffer = voice.noiseBuffer;
    src.playbackRate.value = voice.rate || 1;
    const filter = ctx.createBiquadFilter();
    filter.type = opts.filterType || "bandpass";
    filter.frequency.value = opts.freq || 1800;
    filter.Q.value = opts.q || 0.8;
    const g = ctx.createGain();
    const start = ctx.currentTime + (opts.at || 0);
    const dur = opts.dur || 0.12;
    g.gain.setValueAtTime(0.0001, start);
    g.gain.exponentialRampToValueAtTime(opts.gain || 0.15, start + 0.005);
    g.gain.exponentialRampToValueAtTime(0.0001, start + dur);
    src.connect(filter);
    filter.connect(g);
    g.connect(voice.gain);
    src.start(start, voice.random() * 0.5);
    src.stop(start + dur + 0.05);
    voice.track(src, start + dur);
  }

  const RECIPES = {
    card_draw(v) { noise(v, { freq: 2400, dur: 0.16, gain: 0.16 }); },
    tap_click(v) { tone(v, { type: "square", f0: 190, f1: 120, dur: 0.06, gain: 0.1 }); noise(v, { freq: 3200, dur: 0.04, gain: 0.08 }); },
    land_drop(v) { tone(v, { f0: 130, f1: 70, dur: 0.2, gain: 0.22 }); noise(v, { freq: 500, filterType: "lowpass", dur: 0.1, gain: 0.1 }); },
    mana_chime(v) { tone(v, { f0: 1320, dur: 0.14, gain: 0.08 }); tone(v, { f0: 1980, dur: 0.1, gain: 0.05, at: 0.03 }); },
    trigger_ping(v) { tone(v, { f0: 880, f1: 1174, dur: 0.12, gain: 0.1 }); },
    cast(v) { noise(v, { freq: 900, dur: 0.3, gain: 0.12 }); tone(v, { type: "triangle", f0: 330, f1: 495, dur: 0.28, gain: 0.1 }); },
    combat_hit(v) { noise(v, { freq: 700, filterType: "lowpass", dur: 0.2, gain: 0.2 }); tone(v, { f0: 160, f1: 60, dur: 0.24, gain: 0.22 }); },
    attack_incoming(v) { tone(v, { type: "triangle", f0: 392, dur: 0.16, gain: 0.16 }); tone(v, { type: "triangle", f0: 392, dur: 0.16, gain: 0.16, at: 0.2 }); },
    commander_stinger(v) { tone(v, { type: "triangle", f0: 262, dur: 0.55, gain: 0.14 }); tone(v, { type: "triangle", f0: 330, dur: 0.55, gain: 0.12, at: 0.02 }); tone(v, { type: "triangle", f0: 392, dur: 0.55, gain: 0.12, at: 0.04 }); tone(v, { f0: 65, dur: 0.5, gain: 0.1 }); },
    wipe(v) { tone(v, { type: "sawtooth", f0: 320, f1: 55, dur: 0.65, gain: 0.1 }); noise(v, { freq: 600, dur: 0.6, gain: 0.14 }); },
    elimination(v) { tone(v, { type: "triangle", f0: 494, dur: 0.22, gain: 0.14 }); tone(v, { type: "triangle", f0: 370, dur: 0.24, gain: 0.14, at: 0.2 }); tone(v, { type: "triangle", f0: 262, dur: 0.34, gain: 0.14, at: 0.42 }); },
    priority_chime(v) { tone(v, { f0: 1046, dur: 0.14, gain: 0.12 }); tone(v, { f0: 1568, dur: 0.2, gain: 0.1, at: 0.16 }); }
  };

  // ---- Engine --------------------------------------------------------------

  function createEngine(env) {
    const e = env || {};
    const AC = e.AudioContext || (typeof globalThis !== "undefined" ? globalThis.AudioContext || globalThis.webkitAudioContext : null);
    const doc = e.document || (typeof document !== "undefined" ? document : null);
    const storage = e.storage || (typeof localStorage !== "undefined" ? localStorage : null);
    const random = typeof e.random === "function" ? e.random : Math.random;

    let settings = { ...DEFAULT_SETTINGS };
    try {
      const raw = storage && storage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        for (const key of Object.keys(DEFAULT_SETTINGS)) {
          if (typeof parsed[key] === typeof DEFAULT_SETTINGS[key]) settings[key] = parsed[key];
        }
      }
    } catch (err) { /* privater Modus / kaputtes JSON: Defaults gelten */ }

    let ctx = null;
    let broken = false;
    let master = null;
    let channelGain = null; // { sfx, alerts, ambience }
    let busGain = null; // { murmur, seat, foreground } (silent braucht keinen Knoten: Gain 0)
    let noiseBuffer = null;
    let voices = [];
    let lastPlayedAt = {}; // soundId -> ctx.currentTime (ignore-Fenster)
    let attached = false;
    let titleFlashed = false;
    let savedTitle = null;
    let docHidden = false;

    function persist() {
      try { if (storage) storage.setItem(STORAGE_KEY, JSON.stringify(settings)); } catch (err) { /* egal */ }
    }

    function applySettings() {
      if (!ctx) return;
      master.gain.value = settings.muted ? 0 : settings.master;
      channelGain.sfx.gain.value = settings.sfx;
      channelGain.alerts.gain.value = settings.alerts;
      channelGain.ambience.gain.value = docHidden ? 0 : settings.ambience;
      updateDucking();
    }

    function buildGraph() {
      ctx = new AC();
      const comp = ctx.createDynamicsCompressor();
      comp.threshold.value = -20;
      comp.knee.value = 18;
      comp.ratio.value = 5;
      comp.attack.value = 0.003;
      comp.release.value = 0.24;
      comp.connect(ctx.destination);
      master = ctx.createGain();
      master.connect(comp);
      channelGain = { sfx: ctx.createGain(), alerts: ctx.createGain(), ambience: ctx.createGain() };
      channelGain.sfx.connect(master);
      channelGain.alerts.connect(master);
      channelGain.ambience.connect(master);
      busGain = {};
      for (const bus of ["murmur", "seat", "foreground"]) {
        busGain[bus] = ctx.createGain();
        busGain[bus].gain.value = dbToGain(BUS_DB[bus]);
        busGain[bus].connect(channelGain.sfx);
      }
      const len = Math.max(1, Math.floor(ctx.sampleRate || 44100));
      noiseBuffer = ctx.createBuffer(1, len, ctx.sampleRate || 44100);
      const data = noiseBuffer.getChannelData(0);
      for (let i = 0; i < len; i += 1) data[i] = random() * 2 - 1;
      applySettings();
    }

    // Einmalig + synchron im ersten Gesten-Handler (nie nach einem await).
    function unlock() {
      if (broken) return false;
      try {
        if (!ctx) {
          if (!AC) { broken = true; return false; }
          buildGraph();
        }
        if (ctx.state === "suspended" && typeof ctx.resume === "function") ctx.resume();
        return true;
      } catch (err) {
        broken = true;
        return false;
      }
    }

    function attach() {
      if (attached || !doc || typeof doc.addEventListener !== "function") return;
      attached = true;
      docHidden = Boolean(doc.hidden);
      const onGesture = () => { unlock(); };
      doc.addEventListener("pointerdown", onGesture, { once: true });
      doc.addEventListener("keydown", onGesture, { once: true });
      doc.addEventListener("visibilitychange", () => {
        docHidden = Boolean(doc.hidden);
        if (!docHidden) restoreTitle();
        applySettings(); // Ambience geht bei verstecktem Tab stumm (Etikette)
      });
    }

    function restoreTitle() {
      if (titleFlashed && doc) {
        doc.title = savedTitle;
        titleFlashed = false;
        savedTitle = null;
      }
    }

    // Zweikanal-Alert: [!] im Tab-Titel, solange der Tab versteckt ist.
    function flashTitle() {
      if (!doc || !doc.hidden || titleFlashed) return false;
      savedTitle = doc.title;
      doc.title = `[!] ${savedTitle}`;
      titleFlashed = true;
      return true;
    }

    function foregroundActive() {
      return voices.some((v) => v.active && v.bus === "foreground");
    }

    function updateDucking() {
      if (!ctx || !busGain) return;
      const duck = foregroundActive() ? dbToGain(DUCK_DB) : 1;
      const now = ctx.currentTime;
      for (const bus of ["murmur", "seat"]) {
        const target = dbToGain(BUS_DB[bus]) * duck;
        busGain[bus].gain.setTargetAtTime(target, now, foregroundActive() ? 0.03 : 0.15);
      }
    }

    function endVoice(voice) {
      if (!voice.active) return;
      voice.active = false;
      voices = voices.filter((v) => v !== voice);
      updateDucking();
    }

    // Klickfreies Stoppen: onended loesen, ~5 ms ausblenden, dann stoppen.
    function stopVoice(voice, now) {
      if (!voice.active) return;
      try {
        voice.gain.gain.cancelScheduledValues(now);
        voice.gain.gain.setValueAtTime(voice.gain.gain.value, now);
        voice.gain.gain.linearRampToValueAtTime(0.0001, now + 0.005);
        for (const src of voice.sources) {
          src.onended = null;
          try { src.stop(now + 0.006); } catch (err) { /* bereits gestoppt */ }
        }
      } catch (err) { /* Audio darf nie werfen */ }
      endVoice(voice);
    }

    function sweep(now) {
      for (const voice of [...voices]) {
        if (voice.active && voice.endsAt <= now) endVoice(voice);
      }
    }

    function play(evt, view) {
      const plan = classifyEvent(evt, view);
      if (!plan) return { played: false, reason: "unclassified" };
      if (plan.bus === "silent" || !plan.sound) return { played: false, reason: "silent-bus", bus: plan.bus };
      if (broken || !ctx) return { played: false, reason: "locked" };
      try {
        if (ctx.state === "suspended" && typeof ctx.resume === "function") ctx.resume();
        const now = ctx.currentTime;
        sweep(now);
        const spec = SOUNDS[plan.sound];
        if (plan.retrigger === "ignore" && plan.ignoreMs > 0) {
          const last = lastPlayedAt[plan.sound];
          if (typeof last === "number" && (now - last) * 1000 < plan.ignoreMs) {
            return { played: false, reason: "retrigger-ignore", bus: plan.bus, sound: plan.sound };
          }
        }
        if (plan.retrigger === "restart") {
          for (const voice of [...voices]) {
            if (voice.active && voice.sound === plan.sound) stopVoice(voice, now);
          }
        }
        if (voices.filter((v) => v.active).length >= MAX_VOICES) {
          const oldest = voices.filter((v) => v.active).sort((a, b) => a.startedAt - b.startedAt)[0];
          if (oldest) stopVoice(oldest, now); // Oldest-First-Stealing
        }
        const voiceGain = ctx.createGain();
        voiceGain.gain.value = 1;
        let dest = voiceGain;
        if (plan.pan && typeof ctx.createStereoPanner === "function") {
          const panner = ctx.createStereoPanner();
          panner.pan.value = plan.pan;
          voiceGain.connect(panner);
          dest = panner;
        }
        if (plan.channel === "alerts") dest.connect(channelGain.alerts);
        else dest.connect(busGain[plan.bus]);
        const voice = {
          ctx,
          gain: voiceGain,
          noiseBuffer,
          random,
          rate: 1 + (random() * 2 - 1) * 0.06, // ±6 % Pitch-Varianz (Ermuedungsschutz)
          sound: plan.sound,
          bus: plan.bus,
          startedAt: now,
          endsAt: now + (spec ? spec.dur : 0.2),
          sources: [],
          active: true,
          track(src, endsAt) {
            this.sources.push(src);
            if (endsAt > this.endsAt) this.endsAt = endsAt;
            src.onended = () => endVoice(this);
          }
        };
        voices.push(voice);
        lastPlayedAt[plan.sound] = now;
        RECIPES[plan.sound](voice);
        updateDucking();
        return { played: true, bus: plan.bus, sound: plan.sound, pan: plan.pan, channel: plan.channel };
      } catch (err) {
        return { played: false, reason: "audio-error" };
      }
    }

    function alertPriority(view) {
      const result = play({ kind: "priority", actorSeat: view && view.humanSeat }, view);
      flashTitle();
      return result;
    }

    return {
      play,
      alertPriority,
      unlock,
      attach,
      flashTitle,
      restoreTitle,
      isUnlocked: () => Boolean(ctx) && !broken,
      activeVoices: () => voices.filter((v) => v.active).length,
      getSettings: () => ({ ...settings }),
      setSettings(partial) {
        if (partial && typeof partial === "object") {
          for (const key of Object.keys(DEFAULT_SETTINGS)) {
            if (typeof partial[key] === typeof DEFAULT_SETTINGS[key]) settings[key] = partial[key];
          }
          persist();
          applySettings();
        }
        return { ...settings };
      },
      toggleMute() {
        settings.muted = !settings.muted;
        persist();
        applySettings();
        return settings.muted;
      },
      _internals: () => ({ ctx, master, channelGain, busGain, voices })
    };
  }

  function colorIdentityTimbre(colors) {
    const list = Array.isArray(colors) ? colors.map((c) => String(c).toUpperCase()) : [];
    const key = [...new Set(list)].filter((c) => "WUBRGC".includes(c)).sort().join("") || "C";
    const table = {
      W: { waveform: "sine", baseHz: 523.25 },
      U: { waveform: "triangle", baseHz: 440.0 },
      B: { waveform: "sawtooth", baseHz: 196.0 },
      R: { waveform: "square", baseHz: 329.63 },
      G: { waveform: "triangle", baseHz: 261.63 },
      C: { waveform: "sine", baseHz: 293.66 },
    };
    const primary = table[key[0]] || table.C;
    return { identity: key, waveform: primary.waveform, baseHz: primary.baseHz };
  }

  return {
    MAX_VOICES,
    PAN_LIMIT,
    BUS_DB,
    DEFAULT_SETTINGS,
    STORAGE_KEY,
    SOUNDS,
    dbToGain,
    seatPan,
    classifyEvent,
    colorIdentityTimbre,
    createEngine
  };
});

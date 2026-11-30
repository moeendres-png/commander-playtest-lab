"use strict";
// Pre-commitment protection for PLAY (#1946, MP-21). Two shapes, both presentation-only:
//
// 1. Mana-payment cancel on the Z key: every mana_payment decision carries the engine's own
//    "Cancel mana payment" option (bridge-schema audit #1933, question 5: option_type
//    "cancel_mana_payment", a regular decision option, no rollback dialog). This module only
//    finds that offered option; partie.js sends it through the same path as the stage-bar
//    button (triggerCancelManaPayment). XMage unwinds the cast natively — lands tapped for
//    this payment are untapped by the engine, never by the page. There is no undo of an
//    already submitted decision anywhere here, and none is faked.
//
// 2. A compact press-again confirmation for two lossy misclick shapes, evaluated on the
//    not-yet-submitted answer only: confirming an attacker declaration with an empty
//    selection while an attack is offered, and choosing your own creature as the target of
//    a damage-dealing source. The guard never removes or alters an engine option: the
//    identical second send goes through with exactly the same payload. Detection reads only
//    what the engine published (legal_options, pilot_state) plus public card facts
//    (type line / oracle text of the source card); where those do not prove the shape
//    (no source named, no facts cached, target not certainly your creature), no guard fires.
//    The arm/confirm state machine for that confirmation is createArmMachine below — pure
//    logic, so the wiring in partie.js only calls it and the transitions are testable here.

const StudioPreCommitUX = (() => {
  // Canonical damage phrasing on oracle text ("deals 3 damage to any target",
  // "deals damage equal to its power ..."). Deliberately narrow: a source whose text does
  // not say this never triggers the guard.
  const DAMAGE_RE = /\bdeals?\b[^.\n]*\bdamage\b/i;

  const text = (value) => (typeof value === "string" && value ? value : null);
  const optionsOf = (pending) =>
    pending && Array.isArray(pending.legal_options) ? pending.legal_options : [];

  // The option_id of the engine-offered payment cancel for this decision, or null when the
  // pending decision is not a mana payment or offers no cancel.
  function cancelOptionId(pending) {
    if (!pending || typeof pending !== "object" || pending.decision_class !== "mana_payment") {
      return null;
    }
    const found = optionsOf(pending).find((o) => o && o.option_type === "cancel_mana_payment");
    return found ? text(found.option_id) : null;
  }

  // The card the pending decision belongs to, as published on the decision itself
  // (source_object carries "name" in frame-shaped data and "source_name" in pilot-shaped
  // data; a plain "source" string is the recorded-frame fallback).
  function sourceName(pending) {
    const src =
      pending && pending.source_object && typeof pending.source_object === "object"
        ? pending.source_object
        : null;
    if (src) return text(src.name) || text(src.source_name);
    return text(pending && pending.source);
  }

  function battlefieldRow(pending, objectId) {
    const players =
      pending && pending.pilot_state && Array.isArray(pending.pilot_state.players)
        ? pending.pilot_state.players
        : [];
    for (const player of players) {
      if (!player || !Array.isArray(player.battlefield)) continue;
      const row = player.battlefield.find((c) => c && c.object_id === objectId);
      if (row) return { row, seat: Number.isInteger(player.seat) ? player.seat : null };
    }
    return null;
  }

  // Creature test from published data only: the public fact's type line, or a face-down
  // battlefield permanent (published nameless; on the battlefield it is a 2/2 creature).
  // Power/toughness cannot testify — the bridge publishes 0/0 for lands too.
  function isCreatureRow(row, facts) {
    if (!row || typeof row !== "object") return false;
    if (row.face_down) return true;
    const name = text(row.name);
    const fact = name && facts && typeof facts === "object" ? facts[name] : null;
    const typeLine =
      fact && typeof fact.type_line === "string" ? fact.type_line.split("//")[0] : "";
    return /\bCreature\b/.test(typeLine);
  }

  // null, or { kind, message, confirmLabel } for the answer that is about to be submitted.
  function evaluateGuard(pending, selectedOptionIds, facts) {
    if (!pending || typeof pending !== "object") return null;
    const selected = (Array.isArray(selectedOptionIds) ? selectedOptionIds : []).filter(Boolean);
    const dc = pending.decision_class;

    if (dc === "declare_attacker" && selected.length === 0) {
      // An empty confirmation is only a slip when a real attack is on offer; the explicit
      // "hold attacker" option is a labelled choice of its own and is never guarded (it
      // arrives as a non-empty selection).
      const attackOffered = optionsOf(pending).some(
        (o) =>
          o &&
          (o.option_type === "declare_attacker" ||
            (o.metadata && typeof o.metadata === "object" && Boolean(o.metadata.defender_id)))
      );
      if (!attackOffered) return null;
      return {
        kind: "zero_attackers",
        message:
          "Du bestätigst 0 Angreifer, obwohl ein Angriff möglich ist. Erneut ausführen, um wirklich nicht anzugreifen.",
        confirmLabel: "Trotzdem nicht angreifen",
      };
    }

    if (dc === "target" && selected.length === 1) {
      const option = optionsOf(pending).find(
        (o) => o && String(o.option_id) === String(selected[0])
      );
      if (!option) return null;
      const meta = option.metadata && typeof option.metadata === "object" ? option.metadata : {};
      const targetId = text(meta.object_id);
      // Board-click contract for target decisions: option_id is the target object itself.
      if (!targetId || targetId !== String(option.option_id)) return null;
      const found = battlefieldRow(pending, targetId);
      if (!found || found.seat === null || found.seat !== pending.seat) return null;
      if (!isCreatureRow(found.row, facts)) return null;
      const name = sourceName(pending);
      const fact = name && facts && typeof facts === "object" ? facts[name] : null;
      const oracle = fact && typeof fact.oracle_text === "string" ? fact.oracle_text : "";
      if (!name || !DAMAGE_RE.test(oracle)) return null;
      const targetName = text(found.row.name) || "deine verdeckte Kreatur";
      return {
        kind: "own_creature_damage",
        message: `${name} fügt deiner eigenen Kreatur ${targetName} Schaden zu. Erneut ausführen, um dieses Ziel zu bestätigen.`,
        confirmLabel: "Trotzdem dieses Ziel wählen",
      };
    }

    return null;
  }

  // The signature of one guarded send attempt: the decision, the guard shape and the
  // exact answer. The selection is a set (sorted — its order carries no meaning), the
  // ordering is a sequence (kept as given — reordering the same cards is a different
  // answer and must re-arm, never confirm the arm of the previous order).
  function signatureFor(pending, payload, kind) {
    const ids = (payload && Array.isArray(payload.selected_option_ids)
      ? payload.selected_option_ids
      : []
    )
      .map(String)
      .sort()
      .join(",");
    const ordering = (payload && Array.isArray(payload.ordering) ? payload.ordering : [])
      .map(String)
      .join(",");
    return `${pending.decision_id}|${kind}|${ids}|${ordering}`;
  }

  // The press-again state machine: one arm at a time.
  // - arm(signature, record) parks the guarded answer that was NOT sent (the record is
  //   what the page shows and re-sends on confirmation: kind, message, confirmLabel,
  //   payload).
  // - confirmSend(signature) is the identical second attempt: on a signature match it
  //   CONSUMES the arm and returns "send" — afterwards the arm is gone, so a third
  //   identical attempt arms again instead of sending; no arm can survive its own
  //   confirmation and no confirmation can be replayed. On any other signature (or no
  //   arm) it returns "rearm" and leaves the arm untouched; the caller then arms anew.
  // - clear() drops the arm without sending (selection changed, decision changed, a
  //   send resolved, the player backed out).
  function createArmMachine() {
    let arm = null;
    return {
      arm(signature, record) {
        arm = { signature, ...(record || {}) };
        return arm;
      },
      confirmSend(signature) {
        if (arm && arm.signature === signature) {
          arm = null;
          return "send";
        }
        return "rearm";
      },
      current() {
        return arm;
      },
      clear() {
        arm = null;
      },
    };
  }

  return { cancelOptionId, evaluateGuard, signatureFor, createArmMachine };
})();
if (typeof globalThis !== "undefined") globalThis.StudioPreCommitUX = StudioPreCommitUX;
if (typeof module !== "undefined") module.exports = StudioPreCommitUX;

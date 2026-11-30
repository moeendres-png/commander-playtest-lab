"use strict";
// Badge interaction grammar for groups of identical permanents (#1938, MP-13, the Forge model):
// a click on the group tile addresses one copy, a click on the count badge addresses all copies,
// a right-click chooses an exact number K, and at multi-target or distribution prompts the group
// opens into a temporary fan of single copies. This file only maps gestures onto object ids and
// option ids the rules engine already published for the pending decision (the board-click model
// of boardclick.js). It decides no rule, invents no option and never answers a decision by
// itself. The one plan it can describe — attack with exactly K copies of a group — is executed
// by the page only with the option id the current decision actually offers for the creature the
// engine asks about, and it ends fail-closed the moment a decision does not match it, the same
// shape as the staged auto-pay plan in partie.js.
//
// Group shape the page hands in (plain data):
//   { name, count, firstId, memberIds }
//   memberIds  one slot per member in encounter order (a string id or null where the frame
//              publishes no id), or null when the page build does not publish membership — the
//              member list arrives with the aggregation package #1935 (grouped() objectIds).
//              The gestures that need the whole group (all / exact K / fan / attack plan) are
//              available only when membership is complete: an array of `count` non-empty string
//              ids. With partial or absent membership only the tile click works, addressing the
//              first member the decision offers — never a guessed id.
const StudioBadgeUX = (() => {
  const text = (value) => (typeof value === "string" && value ? value : null);
  const list = (value) => (Array.isArray(value) ? value : []);

  // Ids of the members this build knows, in encounter order (never invented, never reordered).
  function knownIds(group) {
    if (!group || typeof group !== "object") return [];
    if (Array.isArray(group.memberIds)) return group.memberIds.map(text).filter(Boolean);
    const first = text(group.firstId);
    return first ? [first] : [];
  }

  // True only when the member list covers every copy with a real id.
  function fullMembership(group) {
    if (!group || typeof group !== "object" || !Array.isArray(group.memberIds)) return false;
    if (!Number.isInteger(group.count) || group.count < 2) return false;
    return group.memberIds.length === group.count && group.memberIds.every((id) => Boolean(text(id)));
  }

  const memberEntry = (model, id) => (model && model.objects ? model.objects[id] || null : null);

  // Members the pending decision offers (a board-click entry exists), in member order.
  function offeredIds(group, model) {
    return knownIds(group).filter((id) => Boolean(memberEntry(model, id)));
  }

  // The copy a tile click addresses, only when that is not a choice between copies: the creature
  // the engine asks about now, or the one copy the decision offers. When the decision offers
  // several copies and names none, the tile does not pick (null): the copies can differ in state
  // the frame does not publish, so the human picks one in the fan. Never the first offered copy.
  function primaryId(group, model) {
    const offered = offeredIds(group, model);
    if (!offered.length) return null;
    if (model && model.asked && offered.includes(model.asked)) return model.asked;
    return offered.length === 1 ? offered[0] : null;
  }

  // Everything the page needs to draw and wire one group tile for the pending decision.
  //   badgeAction  "all"    badge click selects/deselects every offered copy (staged choices)
  //                "choose" badge click / right-click opens the exact-K attack flow
  //                "fan"    badge click / right-click opens the fan of single copies
  //                "none"   the badge stays a plain count, the tile click still works
  //   fanAuto      a staged prompt that asks for several targets (maxSel > 1) fans the group out
  //   ambiguous    the decision offers several copies and names none: a tile click opens the fan
  //   disabledReason  why the badge gestures are unavailable although the engine offers copies
  function describeGroup(group, model, selectedOptionIds, maxSel) {
    const none = {
      known: false, offeredIds: [], offeredCount: 0, primaryId: null, ambiguous: false,
      pickedCount: 0, badgeAction: "none", menu: false, fanAuto: false, disabledReason: null,
    };
    if (!group || !model || model.kind === "none" || model.mode === "info") return none;
    const known = fullMembership(group);
    const offered = offeredIds(group, model);
    const selected = new Set(list(selectedOptionIds).map(String));
    let pickedCount = 0;
    for (const id of offered) {
      const entry = memberEntry(model, id);
      if (entry && entry.optionIds.length === 1 && selected.has(String(entry.optionIds[0]))) pickedCount += 1;
    }
    const askedInGroup = Boolean(model.asked) && knownIds(group).includes(model.asked);
    let badgeAction = "none";
    if (model.kind === "attacker") {
      if (known && askedInGroup) badgeAction = "choose";
    } else if (model.kind === "blocker") {
      if (known && askedInGroup) badgeAction = "fan";
    } else if (model.mode === "staged") {
      if (known && offered.length >= 2) {
        const singleOptions = offered.every((id) => memberEntry(model, id).optionIds.length === 1);
        badgeAction = singleOptions && Number(maxSel) > 1 ? "all" : "fan";
      }
    } else if (model.mode === "immediate") {
      if (known && offered.length >= 2) badgeAction = "fan";
    }
    const primary = primaryId(group, model);
    let disabledReason = null;
    if (offered.length && badgeAction === "none") {
      disabledReason = !known
        ? "The frame does not publish an id for every copy, so only the copy the engine offers can be addressed."
        : `The engine offers only ${offered.length} of these ${group.count} copies for this decision.`;
    }
    return {
      known,
      offeredIds: offered,
      offeredCount: offered.length,
      primaryId: primary,
      ambiguous: offered.length >= 2 && primary === null,
      pickedCount,
      badgeAction,
      menu: Boolean(known && badgeAction !== "none"),
      fanAuto: Boolean(model.mode === "staged" && known && offered.length >= 2 && Number(maxSel) > 1),
      disabledReason,
    };
  }

  // Stable identity of one rendered group, for the per-decision fan bookkeeping of the page.
  function groupKey(group) {
    if (fullMembership(group)) return `m:${group.memberIds.join(",")}`;
    const first = text(group && group.firstId) || text(group && group.name) || "?";
    return `f:${first}:${group && Number.isInteger(group.count) ? group.count : 0}`;
  }

  // Whether the group renders as a fan of single copies for this decision: a manually collapsed
  // group stays a tile, a manually opened one stays a fan, otherwise a staged multi-target
  // prompt fans it out on its own (and it collapses back with the decision).
  function fanState(group, model, ui, selectedOptionIds, maxSel) {
    const key = groupKey(group);
    if (!fullMembership(group)) return { key, fan: false };
    if (ui && list(ui.collapsed).includes(key)) return { key, fan: false };
    if (ui && list(ui.open).includes(key)) return { key, fan: true };
    return { key, fan: describeGroup(group, model, selectedOptionIds, maxSel).fanAuto };
  }

  // The single option id a member contributes to a staged selection, or null when the member's
  // entry does not map to exactly one offered option (then only the fan can address it safely).
  function singleOptionOf(model, id) {
    const entry = memberEntry(model, id);
    return entry && entry.optionIds.length === 1 ? String(entry.optionIds[0]) : null;
  }

  // Badge click in a staged choice: select every offered copy, or take the whole group back out
  // when all of them are already selected. The decision's selection limit is honoured in member
  // order; what does not fit is reported as shortfall instead of being silently dropped.
  function badgeSelection(group, model, selectedOptionIds, maxSel) {
    const view = describeGroup(group, model, selectedOptionIds, maxSel);
    const result = { add: [], remove: [], shortfall: 0, offeredCount: view.offeredCount };
    if (view.badgeAction !== "all") return result;
    const selected = new Set(list(selectedOptionIds).map(String));
    const unpicked = view.offeredIds.filter((id) => !selected.has(singleOptionOf(model, id)));
    if (!unpicked.length) {
      result.remove = view.offeredIds.map((id) => singleOptionOf(model, id));
      return result;
    }
    const cap = Number(maxSel) >= 1 ? Number(maxSel) : 0;
    const room = cap > 0 ? Math.max(0, cap - selected.size) : unpicked.length;
    const take = unpicked.slice(0, room);
    result.add = take.map((id) => singleOptionOf(model, id));
    result.shortfall = unpicked.length - take.length;
    return result;
  }

  // Right-click "exactly K" in a staged choice: afterwards exactly the first K offered copies
  // of the group are selected. "First K in member order" is the human's explicit choice among
  // copies that look identical in the frame; the copies may still differ in state the frame does
  // not publish (summoning sickness, attachments), and a human who cares picks single copies in
  // the fan. Nothing here ever chooses for the human without that gesture. (copies of the group beyond K are taken back out; selections
  // outside the group are untouched). K is capped by the copies on offer and by the room the
  // decision's selection limit leaves next to the selections outside the group.
  function exactKSelection(group, model, selectedOptionIds, maxSel, k) {
    const view = describeGroup(group, model, selectedOptionIds, maxSel);
    const result = { add: [], remove: [], chosen: 0, shortfall: 0, offeredCount: view.offeredCount };
    if (!view.known || !model || model.mode !== "staged") return result;
    const selected = new Set(list(selectedOptionIds).map(String));
    const usable = view.offeredIds.filter((id) => singleOptionOf(model, id) !== null);
    const groupOptions = new Set(usable.map((id) => singleOptionOf(model, id)));
    const wanted = Math.max(0, Math.min(Math.trunc(Number(k) || 0), usable.length));
    let chosen = wanted;
    const cap = Number(maxSel) >= 1 ? Number(maxSel) : 0; // a published limit of 1 is a limit too
    if (cap > 0) {
      const outsidePicked = [...selected].filter((id) => !groupOptions.has(id)).length;
      chosen = Math.min(chosen, Math.max(0, cap - outsidePicked));
      result.shortfall = wanted - chosen;
    }
    const desired = new Set(usable.slice(0, chosen).map((id) => singleOptionOf(model, id)));
    for (const id of usable) {
      const optionId = singleOptionOf(model, id);
      if (desired.has(optionId) && !selected.has(optionId)) result.add.push(optionId);
      if (!desired.has(optionId) && selected.has(optionId)) result.remove.push(optionId);
    }
    result.chosen = chosen;
    return result;
  }

  // The counts a right-click menu can offer for this group and decision.
  function countChoices(group, model, selectedOptionIds, maxSel) {
    const view = describeGroup(group, model, selectedOptionIds, maxSel);
    if (model && model.kind === "attacker" && view.badgeAction === "choose") {
      return { kind: "attack", counts: range(1, group.count), offeredCount: view.offeredCount };
    }
    if (model && model.mode === "staged" && view.known && view.offeredCount >= 2) {
      // The menu never offers a count the decision's selection limit forbids: a published
      // limit (maxSel >= 1) caps the counts, so the display matches what exactKSelection can
      // execute; maxSel 0 means the decision publishes no limit, so every offered count goes.
      const cap = Number(maxSel) >= 1 ? Math.min(view.offeredCount, Number(maxSel)) : view.offeredCount;
      return { kind: "select", counts: range(1, cap), offeredCount: view.offeredCount };
    }
    return { kind: "none", counts: [], offeredCount: view.offeredCount };
  }

  function range(from, to) {
    const out = [];
    for (let n = from; n <= to; n += 1) out.push(n);
    return out;
  }

  // The defender choices the engine offers for the creature it asks about now, one per defender.
  function attackDefenderOptions(pending) {
    const out = [];
    const seen = new Set();
    for (const option of list(pending && pending.legal_options)) {
      if (!option || option.option_type !== "declare_attacker") continue;
      const data = option.metadata && typeof option.metadata === "object" ? option.metadata : {};
      const defenderId = text(data.defender_id);
      const optionId = text(option.option_id);
      if (!defenderId || !optionId || seen.has(defenderId)) continue;
      seen.add(defenderId);
      out.push({ optionId, defenderId, label: text(option.label) || optionId, attackerName: text(data.name) });
    }
    return out;
  }

  // One step of an attack plan (attack with exactly K copies of one group against one defender).
  // The page stores the plan; for every new decision this says whether the plan answers it —
  // only with the option the decision itself offers for the asked creature against the planned
  // defender — or whether the plan ends. Anything unexpected ends the plan (fail-closed): a
  // different decision class, another seat, a creature outside the group, a defender the engine
  // no longer offers for this creature, or an ambiguous offer.
  function attackPlanStep(plan, pending) {
    const end = (reason) => ({ action: "end", reason });
    if (!plan || typeof plan !== "object") return end("no-plan");
    if (!pending || typeof pending !== "object") return end("no-decision");
    if (pending.decision_class !== "declare_attacker") return end("decision-class");
    if (plan.seat !== null && plan.seat !== undefined && pending.seat !== plan.seat) return end("seat");
    if (!(plan.remaining > 0)) return end("complete");
    const options = list(pending.legal_options);
    const askedIds = new Set(
      options.map((option) => text(option && option.metadata && option.metadata.object_id)).filter(Boolean)
    );
    if (askedIds.size !== 1) return end("asked-unknown");
    const asked = [...askedIds][0];
    if (!list(plan.memberIds).includes(asked)) return end("asked-not-in-group");
    const matches = options.filter(
      (option) =>
        option &&
        option.option_type === "declare_attacker" &&
        text(option.metadata && option.metadata.defender_id) === plan.defenderId &&
        text(option.metadata && option.metadata.object_id) === asked
    );
    if (matches.length !== 1) return end("defender-not-offered");
    return { action: "send", optionId: text(matches[0].option_id), asked, remainingAfter: plan.remaining - 1 };
  }

  return {
    knownIds,
    fullMembership,
    offeredIds,
    primaryId,
    describeGroup,
    groupKey,
    fanState,
    badgeSelection,
    exactKSelection,
    countChoices,
    attackDefenderOptions,
    attackPlanStep,
  };
})();
if (typeof module !== "undefined") module.exports = StudioBadgeUX;

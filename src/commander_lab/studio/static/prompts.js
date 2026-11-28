"use strict";
// English game-sentence prompts, safe HTML stripping, and MTG mana-pip DOM rendering (#1826).
// Presentation-only layer over XMage bridge prompts and seat mana pools; computes no MTG rules.

const StudioPrompts = (() => {
  const POOL_ORDER = [
    { key: "white", symbol: "W", label: "White" },
    { key: "blue", symbol: "U", label: "Blue" },
    { key: "black", symbol: "B", label: "Black" },
    { key: "red", symbol: "R", label: "Red" },
    { key: "green", symbol: "G", label: "Green" },
    { key: "colorless", symbol: "C", label: "Colorless" },
  ];

  const ENTITIES = {
    "&nbsp;": " ",
    "&amp;": "&",
    "&lt;": "<",
    "&gt;": ">",
    "&quot;": '"',
    "&#39;": "'",
    "&#x27;": "'",
  };

  function stripHtmlAndNormalize(raw) {
    if (raw === null || raw === undefined) return "";
    let text = String(raw);
    // XMage mana/ability hints embed Swing/HTML div and font markup.
    text = text.replace(/&(nbsp|amp|lt|gt|quot|#39|#x27);/gi, (match) => ENTITIES[match.toLowerCase()] || " ");
    text = text.replace(/<+\s*br\s*\/?\s*>+/gi, " ");
    for (let pass = 0; pass < 8 && /<+\s*\/?[a-zA-Z!][^<>]*>+/.test(text); pass += 1) {
      text = text.replace(/<+\s*\/?[a-zA-Z!][^<>]*>+/g, " ");
    }
    text = text.replace(/<+\s*\/?[a-zA-Z!][^<>]*$/g, " ");
    text = text.replace(/Full Game Seat (\d+)/g, "Seat $1");
    return text.replace(/\s+/g, " ").trim();
  }

  function trimTrailingPunctuation(text) {
    return String(text || "").replace(/[.:!?]+$/, "").trim();
  }

  function cleanSubject(raw) {
    let s = stripHtmlAndNormalize(raw);
    // XMage puts redundant wrapper text inside cast/payment HTML blocks; drop pure noise fragments
    s = s.replace(/\(\s*\)/g, "").replace(/\s+/g, " ").trim();
    return trimTrailingPunctuation(s);
  }

  function isOwnActiveTurn(pending) {
    if (!pending || typeof pending !== "object") return false;
    const ps = pending.pilot_state;
    if (!ps || typeof ps !== "object") return false;
    if (pending.actor_id && ps.active_player_id) {
      return pending.actor_id === ps.active_player_id;
    }
    const players = Array.isArray(ps.players) ? ps.players : [];
    const active = players.find((p) => p && p.player_id === ps.active_player_id);
    return Boolean(active && Number.isInteger(pending.seat) && active.seat === pending.seat);
  }

  function translateSentenceBody(clean, decisionClass, ctx) {
    const lower = clean.toLowerCase();
    const minSel = ctx && ctx.minimum_selections !== undefined ? Number(ctx.minimum_selections) : null;
    const maxSel = ctx && ctx.maximum_selections !== undefined ? Number(ctx.maximum_selections) : null;

    if (lower === "choose priority action" || lower === "choose action") {
      return "You have priority — choose an action or pass.";
    }
    if (/^play spells and abilities/.test(lower)) {
      return "You can now cast spells, play a land or pass priority.";
    }

    const mulliganMatch = /^mulligan(?:\s*\((\d+)\))?/i.exec(clean);
    if (decisionClass === "mulligan" || mulliganMatch || /^keep hand\b/i.test(lower)) {
      return "Keep your opening hand or take a mulligan?";
    }

    if (decisionClass === "mana_payment") {
      const unpaidRaw = ctx && typeof ctx.unpaid_mana === "string" ? stripHtmlAndNormalize(ctx.unpaid_mana) : "";
      const sym = "\\d+|[WUBRGCSX]|[WUBRGC2]\\/[WUBRGCP](?:\\/P)?";
      const singlePat = new RegExp(`\\{(${sym})\\}`, "gi");
      const leadingPat = new RegExp(`^\\s*((?:\\{(${sym})\\})+)`, "i");
      const groupPat = new RegExp(`((?:\\{(${sym})\\})+)`, "i");
      let tokenText = "";
      if (unpaidRaw) {
        const fromCtx = unpaidRaw.match(singlePat);
        tokenText = fromCtx ? fromCtx.join("") : "";
      } else {
        const leadingMatch = leadingPat.exec(clean);
        if (leadingMatch) {
          tokenText = leadingMatch[1];
        } else {
          const firstGroupMatch = groupPat.exec(clean);
          tokenText = firstGroupMatch ? firstGroupMatch[1] : "";
        }
      }
      if (tokenText) {
        return `Pay mana — outstanding: ${tokenText}. Choose a mana source or pool mana.`;
      }
      if (/^pay\b|^choose mana\b|^select mana\b/i.test(lower)) {
        const rest = clean.replace(/^(?:choose mana to pay|choose mana|select mana|pay)\s*:?\s*/i, "");
        return rest
          ? `Pay mana (${rest}) — choose a mana source or pool mana.`
          : "Pay mana — choose a mana source or cancel the payment.";
      }
      return clean ? `Pay mana: ${clean}` : "Pay mana — choose a mana source.";
    }

    if (/^select attackers?\b|^declare attackers?\b/i.test(lower)) {
      const attackerMatch = /(?:attack with|for)\s+(.+)$/i.exec(clean);
      return attackerMatch
        ? `Declare attackers — choose the attack target for ${trimTrailingPunctuation(attackerMatch[1])}.`
        : "Declare attackers — choose your attackers and their targets.";
    }

    if (/^select blockers?\b|^declare blockers?\b/i.test(lower)) {
      const blockerMatch = /(?:block with|for)\s+(.+)$/i.exec(clean);
      return blockerMatch
        ? `Declare blockers — choose the attackers that ${trimTrailingPunctuation(blockerMatch[1])} blocks.`
        : "Declare blockers — choose which attackers are blocked.";
    }

    const targetMatch = /^(?:select|choose)\s+target(?:\s+(.+))?$/i.exec(clean);
    if (targetMatch || decisionClass === "target") {
      const what = targetMatch && targetMatch[1] ? cleanSubject(targetMatch[1]) : cleanSubject(clean);
      if (!what || /^(?:select|choose)\s+target$/i.test(what)) return "Choose a legal target for this spell or ability.";
      return `Choose a target: ${what}`;
    }

    if (decisionClass === "target_amount") {
      return clean
        ? `Distribute the amount among the targets (${clean}).`
        : "Distribute damage or counters among the chosen targets.";
    }

    const discardMatch = /^discard\s+(?:a|an|(\d+))?\s*cards?\b(.*)$/i.exec(clean);
    if (discardMatch) {
      const countText = discardMatch[1] ? `${discardMatch[1]} cards` : "a card";
      const suffix = cleanSubject(discardMatch[2]);
      return suffix ? `Discard ${countText} (${suffix}).` : `Choose ${countText} to discard.`;
    }

    const searchMatch = /^search (?:your )?library\b(.*)$/i.exec(clean);
    if (searchMatch) {
      const suffix = cleanSubject(searchMatch[1]);
      return suffix ? `Search your library${suffix.startsWith("for ") ? ` for ${suffix.slice(4)}` : ` (${suffix})`}.` : "Search your library.";
    }

    const chooseColorMatch = /^choose a color\b(.*)$/i.exec(clean);
    if (chooseColorMatch) {
      return "Choose a color for this effect.";
    }

    const chooseModeMatch = /^choose (?:a )?modes?\b(.*)$/i.exec(clean);
    if (chooseModeMatch || decisionClass === "mode") {
      return "Choose the mode this spell or ability is carried out with.";
    }

    if (decisionClass === "announce_x" || /^choose (?:value for )?x\b/i.test(lower)) {
      return "Set the value for {X}.";
    }

    if (decisionClass === "amount" || decisionClass === "multi_amount" || /^choose (?:a )?number\b/i.test(lower)) {
      return "Set the number you want.";
    }

    if (decisionClass === "trigger_order" || decisionClass === "order" || /^order\b/i.test(lower)) {
      return "Set the order (the top entry is carried out first).";
    }

    if (decisionClass === "replacement_effect" || /^choose replacement/i.test(lower)) {
      return "Choose which replacement effect is applied first.";
    }

    if (decisionClass === "pile") {
      return "Choose one of the offered piles.";
    }

    if (decisionClass === "choose_use" || /^(?:do you want to|would you like to|use|may)\b/i.test(lower)) {
      if (lower.startsWith("put commander") || lower.includes("command zone")) {
        return "Should your commander return to the command zone instead?";
      }
      if (/^pay\s+(\{[^}]+\}|\d+)/i.test(lower)) {
        return `Would you like to pay the cost (${cleanSubject(clean)})?`;
      }
      return clean
        ? `Would you like to use this effect? (${cleanSubject(clean)})`
        : "Would you like to use this ability or option?";
    }

    const selectCardMatch = /^(?:select|choose)\s+(?:a|an|up to (\d+)|(\d+))?\s*(cards?|permanents?|creatures?|lands?|spells?|artifacts?|enchantments?|objects?)\b(.*)$/i.exec(clean);
    if (selectCardMatch) {
      const nounMap = {
        card: "card", cards: "cards",
        permanent: "permanent", permanents: "permanents",
        creature: "creature", creatures: "creatures",
        land: "land", lands: "lands",
        spell: "spell", spells: "spells",
        artifact: "artifact", artifacts: "artifacts",
        enchantment: "enchantment", enchantments: "enchantments",
        object: "object", objects: "objects",
      };
      const noun = nounMap[selectCardMatch[3].toLowerCase()] || "option";
      const upTo = selectCardMatch[1];
      const exactN = selectCardMatch[2];
      const countPrefix = upTo ? `up to ${upTo}× ` : exactN ? `${exactN}× ` : "";
      const tail = cleanSubject(selectCardMatch[4]);
      return tail ? `Choose ${countPrefix}${noun} (${tail}).` : `Choose ${countPrefix}${noun}.`;
    }

    if (decisionClass === "choose_object") {
      return clean ? `Choose a matching card or option (${cleanSubject(clean)}).` : "Choose one of the offered objects.";
    }

    if (minSel !== null && maxSel !== null && minSel === maxSel && minSel > 0) {
      return clean ? `Make a selection (${cleanSubject(clean)}).` : `Choose exactly ${minSel} option(s).`;
    }

    return clean ? `Selection required: ${clean}` : "Make a decision.";
  }

  function localizePrompt(pendingOrText, decisionClass, context) {
    const isObj = pendingOrText && typeof pendingOrText === "object";
    const pending = isObj ? pendingOrText : null;
    const dc = decisionClass || (pending && pending.decision_class) || "";
    const ctx = context || (pending && pending.context) || {};
    const rawPrompt = pending ? pending.prompt : pendingOrText;
    const clean = stripHtmlAndNormalize(rawPrompt);

    if (dc === "priority") {
      const ps = pending && pending.pilot_state;
      const stackLen = ps && Array.isArray(ps.stack) ? ps.stack.length : 0;
      if (isOwnActiveTurn(pending)) {
        return stackLen > 0
          ? "It is your turn and an effect is on the stack — respond or pass?"
          : "It is your turn — what do you want to do?";
      }
      if (pending) {
        return stackLen > 0
          ? "You have priority with a spell or ability on the stack — do you want to respond?"
          : "You have priority during an opponent's turn — respond or pass?";
      }
    }

    const mergedCtx = pending
      ? Object.assign({}, ctx, {
          minimum_selections: pending.minimum_selections,
          maximum_selections: pending.maximum_selections,
        })
      : ctx;
    return translateSentenceBody(clean, dc, mergedCtx);
  }

  function localizeOptionLabel(text) {
    const clean = stripHtmlAndNormalize(text);
    if (!clean) return "";
    const lower = clean.toLowerCase();
    if (lower === "keep opening hand" || lower === "keep hand" || lower === "keep") return "Keep opening hand";
    if (lower === "take mulligan" || lower === "mulligan") return "Take mulligan";
    if (lower === "yes") return "Yes";
    if (lower === "no") return "No";
    if (lower === "cancel" || lower === "cancel mana payment") return "Cancel payment";
    if (lower === "pass priority" || lower === "pass") return "Pass priority";
    if (lower === "hold attacker" || lower === "no attackers") return "Do not attack";
    if (lower === "done" || lower === "confirm") return "Confirm";
    if (lower === "skip") return "Skip";
    if (/^put on top$/i.test(lower)) return "Put on top of library";
    if (/^put on bottom$/i.test(lower)) return "Put on bottom of library";
    if (/^move to command zone$/i.test(lower)) return "Move to command zone";
    if (/^leave in (?:graveyard|exile)$/i.test(lower)) {
      return lower.includes("graveyard") ? "Leave in graveyard" : "Leave in exile";
    }
    return clean;
  }

  function pipMeta(rawToken) {
    const token = String(rawToken || "").trim().toUpperCase();
    const colorMap = {
      W: { cls: "mana-w", text: "W", title: "White mana" },
      U: { cls: "mana-u", text: "U", title: "Blue mana" },
      B: { cls: "mana-b", text: "B", title: "Black mana" },
      R: { cls: "mana-r", text: "R", title: "Red mana" },
      G: { cls: "mana-g", text: "G", title: "Green mana" },
      C: { cls: "mana-c", text: "C", title: "Colorless mana" },
      S: { cls: "mana-c", text: "S", title: "Snow mana" },
      X: { cls: "mana-generic", text: "X", title: "Variable mana X" },
      T: { cls: "mana-tap", text: "⟳", title: "Tap" },
      Q: { cls: "mana-tap", text: "↺", title: "Untap" },
    };
    if (colorMap[token]) return colorMap[token];
    if (/^\d+$/.test(token)) return { cls: "mana-generic", text: token, title: `${token} generic mana` };
    if (token.includes("/")) {
      const compact = token.replace(/\s+/g, "");
      const firstColor = compact.split("/")[0];
      const base = colorMap[firstColor];
      return {
        cls: base ? `${base.cls} mana-hybrid` : "mana-generic mana-hybrid",
        text: compact,
        title: `Hybrid/Phyrexian mana (${compact})`,
      };
    }
    return { cls: "mana-generic", text: token, title: `Symbol ${token}` };
  }

  // Builds pure DOM nodes (text + styled .mana-pip spans) without innerHTML.
  function renderRichGameText(h, rawText) {
    const clean = stripHtmlAndNormalize(rawText);
    if (!clean) return [];
    const nodes = [];
    const pattern = /\{(\d+|[WUBRGCSXPTQ]|[WUBRGC2]\/[WUBRGCP](?:\/P)?)\}/gi;
    let cursor = 0;
    let match;
    while ((match = pattern.exec(clean)) !== null) {
      if (match.index > cursor) {
        nodes.push(clean.slice(cursor, match.index));
      }
      const meta = pipMeta(match[1]);
      nodes.push(h("span", {
        class: `mana-pip ${meta.cls}`,
        title: meta.title,
        "aria-label": meta.title,
      }, meta.text));
      cursor = pattern.lastIndex;
    }
    if (cursor < clean.length) {
      nodes.push(clean.slice(cursor));
    }
    return nodes;
  }

  function renderManaPoolPips(h, manaPool) {
    if (!manaPool || typeof manaPool !== "object") return null;
    const entries = POOL_ORDER.map((spec) => {
      const count = Number(manaPool[spec.key] ?? 0);
      return { ...spec, count: Number.isFinite(count) ? count : 0 };
    });
    const total = entries.reduce((sum, item) => sum + item.count, 0);
    return h("span", {
      class: `mana-pool-pips${total > 0 ? " has-mana" : ""}`,
      role: "group",
      "aria-label": total > 0
        ? `Mana pool: ${entries.filter((e) => e.count > 0).map((e) => `${e.count} ${e.label}`).join(", ")}`
        : "Mana pool empty",
    },
    entries.map((item) => h("span", {
      class: `mana-pool-chip${item.count > 0 ? " active" : " empty"}`,
      "data-mana-color": item.key,
      "data-mana-symbol": item.symbol,
      "data-mana-count": String(item.count),
      title: `${item.label}: ${item.count}`,
    },
    h("span", { class: `mana-pip mana-${item.symbol.toLowerCase()}`, "aria-hidden": "true" }, item.symbol),
    h("span", { class: "mana-pool-count" }, String(item.count)))));
  }

  return {
    POOL_ORDER,
    stripHtmlAndNormalize,
    localizePrompt,
    localizeOptionLabel,
    renderRichGameText,
    renderManaPoolPips,
  };
})();

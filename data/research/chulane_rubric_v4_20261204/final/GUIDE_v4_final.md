# Card Rating Guide: Chulane, Teller of Tales (Version 4 Final — K1–K5 + N_risk, Uncompressed 0–100)

You rate Magic: The Gathering cards for ONE purpose: how much a card improves a tuned Commander deck led by
**Chulane, Teller of Tales** in a **4-player pod at Bracket 3** (upgraded decks with strong synergy and good cards,
no fast infinite combos on turn 3, at most three "Game Changer" cards). You rate the card's function in that deck:
not its price, not its popularity, not how fun it is.

## The Commander (exact Oracle text)

> Chulane, Teller of Tales {2}{G}{W}{U}, Legendary Creature — Human Druid, 2/4.
> Vigilance. Whenever you cast a creature spell, draw a card, then you may put a land card from
> your hand onto the battlefield. {3}, {T}: Return target creature you control to its owner's hand.

## The Three-Phase Gameplan (4 Players, 120 Total Opposing Life, Bracket 3)

1. **Turns 1–3 (Acceleration & 3-Colour Stability):** Reach 5 mana across green, white, and blue reliably (cheap mana
   creatures, cheap fixing rocks/ramp, untapped multi-colour lands) so Chulane lands on turn 3–4 without stumbling.
2. **Turns 4–6 (Chulane Engine, Protection & Tempo):** Chulane costs 5 mana and is a prime removal/sweeper target.
   Casting creature spells draws cards and puts lands from hand onto the battlefield untapped (bypassing the normal
   one-land-per-turn limit). Cheap self-bouncing creatures, useful ETB creatures, bounce lands, landfall triggers, and
   efficient interaction/protection (instant removal, spell-counters, flash protection) keep the engine running and stop
   opponents' threats.
3. **Turns 6+ (Redundant Engines & 4P Finishers):** Win through disruption even if Chulane is removed once or twice.
   Effects must scale against three opponents; small 1-for-1 tempo plays or vanilla bodies without card/board scaling
   fall off sharply.

## The Reference Deck Around the Card (counts only)

A tuned list has 99 cards besides the commander: 36 lands and 63 nonland cards (41 creatures, 22 non-creature spells:
6 artifacts, 4 enchantments, 7 instants, 1 planeswalker, 4 sorceries). Mana value distribution of nonlands: 12 at MV ≤ 1,
18 at MV 2, 11 at MV 3, 10 at MV 4, 7 at MV 5, 5 at MV ≥ 6. Approximate role slots among the 63 nonlands: 19 mana/ramp,
16 card advantage/draw/engines, 9 removal/bounce, 3 spell-counters, 2 board wipes, 5 protection, 6 token/board payoffs,
3 other. Mana base: 20 basics and 16 nonbasics (15 white, 17 blue, 18 green sources; 3 fetch-style lands making no mana
themselves). Double-coloured costs (`{U}{U}`, `{G}{G}`, `{W}{W}`) are manageable with real strain; triple-coloured costs
(`{U}{U}{U}`, `{G}{G}{G}`, `{W}{W}{W}`) are a heavy strain.

## Hard Rater Rules

1. **Strict Blindness:** Use only the card block, this guide, and Magic gameplay knowledge. Never use, guess, or mention
   popularity, play rates, prices, tier lists, or any earlier rating. Never write the word "staple" or "popular" —
   describe the card's concrete function instead.
2. **One Card at a Time:** Rate every card strictly on its own merits against this guide and its card block's peer lines.
   Never compare a card to other cards in your input file or spread values artificially across the batch.
3. **Literal Rules Claims:** The rules authority is the rules engine, not you. Every rules interaction your rating relies
   on goes into `rule_claims` with a **literal verbatim quote** from the card block, from Chulane's text above, or from
   the timing/counting rules C1–C2 below. Never state an unquoted rules claim as fact.
4. **Honest Uncertainty:** If a rating depends on unseen deck choices or a rules corner, set `confidence` to `medium` or
   `low` and explain concisely in `uncertainty`. Unknown is never 0 and never a default 50.
5. **Facts and Patterns Are Hints:** The card block gives deterministic facts (cost, types, castability, peers, rulings)
   and heuristic pattern hits. Evaluate every pattern hit honestly in `pattern_check` (`correct`, `wrong`, or `irrelevant`).
6. **Use the Full Scale in Steps of 5:** All scores are integer multiples of 5 (`0, 5, 10, ..., 100`; for `K3`: `-40, -35,
   ..., 0, ..., +40`). Do NOT collapse values onto `25, 50, 75` — use intermediate values (`15, 20, 30, 35, 40, 45, 55, 60,
   65, 70, 80, 85, 90, 95`) whenever the card sits between descriptors. Top ratings (`90–100`) and bottom ratings (`0–10`)
   are real, expected ratings for format-defining cards and dead/anti-synergy cards respectively.
7. **Think Before Scoring:** Follow the fixed order below; write concise `notes` (at most 18 words per criterion) BEFORE
   assigning numbers, score each criterion strictly on its own definition, and write `G_hol` LAST without trying to reverse-
   engineer a weighted formula.
8. **Write Plain English:** Keep `reason`, `notes`, and `uncertainty` clear, factual, and concise.

## Fixed Evaluation Order for Every Card

1. **Exact Function:** Read every face, Oracle text, and ruling. Strip away dead text this deck cannot use (Rule A2).
2. **Role & 4P Impact (`K1`):** What job does it fill in a 4-player Chulane pod, and how strongly does it move the game?
3. **Actual Cost & Efficiency (`K2`):** What mana, card, timing, and additional costs does THIS deck actually pay (Rule P1)?
4. **Chulane Synergy (`K3`):** Does it genuinely multiply Chulane's plan (`+`), stay neutral (`0`), or fight the plan (`−`)?
5. **Floor & Reliability (`K4`):** How often is it useful early and late WITHOUT Chulane and without niche sub-packages?
6. **Peer Standing (`K5`):** How does it compare against realistic Bracket-3 Bant alternatives for the same functional slot?
7. **Active Costs & Risk (`N_risk`):** What real downside does it carry (sweeper loss, colour strain, symmetry, tapped entry)?
8. **Holistic Band Check (`G_hol`):** Only after all six criteria, assign the band-grounded overall deck-improvement judgement.

---

## The Six Orthogonal Criteria + Holistic Check

### K1 — Role & 4P Gameplan Impact (`0` to `100`, step 5)
Real game impact in the card's strongest legitimate role in a 4-player Bracket-3 Chulane pod (including 4-player scaling
across three opponents).
- **Spells:**
  - **0:** Functionless, dead in this deck, or actively harmful to your own gameplan.
  - **10–20:** Minimal impact; a vanilla or keyword-only body without a gameplan function, or a narrow trivial effect.
  - **25–40:** Below replacement level; small 1-for-1 combat/tempo effect or weak role contribution at a 4P table.
  - **45–60:** Solid replacement-level role player (fair single-target interaction, decent ramp, modest card draw/value).
  - **65–80:** High-impact role card (strong scalable 4P engine, efficient board protection, flexible broad answer, major ramp/draw).
  - **85–95:** Premier role anchor (1-mana unconditional exile removal, 2-mana unconditional hard spell-counter, explosive multi-card/land engine, premier 4P finisher).
  - **100:** Format-defining impact in its role (net-positive fast mana from turn 1, unmatched unconditional 1-mana answer or premier format engine).
  - *Crucial:* Non-creature spells are NOT penalized in `K1` for lacking a creature type. Conversely, bare creature stats or combat keywords without a Chulane/4P gameplan role NEVER push `K1` above 20 (Rule A3).
- **Lands (judge a land strictly as a land in a 3-colour Bant mana base):**
  - **0:** Unplayable or off-colour dead land that cannot produce Bant mana or fetch Bant basics.
  - **20–35:** Colourless utility land with weak/niche effect, or heavily restricted single-colour land with poor payoff.
  - **45–55:** Basic tapped two-colour fixing land with trivial bonus (e.g. 1 life) or slow basic-only fetch.
  - **65–80:** Strong two-colour land entering untapped early (check/tango/pain/shock-style) OR bounce land generating card/landfall value OR strong tri-colour tapped fixing.
  - **85–95:** Untapped dual with basic land types/fetchability or flexible 3-colour mana fixing with minor condition.
  - **100:** Unconditional untapped land producing all three deck colours with zero drawback.

### K2 — Mana & Tempo Efficiency (`0` to `100`, step 5)
Ratio of functional gameplan effect to the **actual total cost paid by this deck** (mana value, mandatory additional costs
such as discard/sacrifice/behold/tap, activation/equip costs, and speed: instant/flash/ETB vs waiting a full turn cycle).
- **Spells:**
  - **0–15:** Severely overcosted for its functional output in 4P Commander.
  - **20–35:** Below fair rate; slow, clunky, or requires steep extra/activation costs.
  - **45–55:** Fair market rate for its functional role against Bant peers.
  - **65–80:** Above-rate efficiency (cheap mana dork, strong instant-speed interaction, high effect-to-mana engine).
  - **85–95:** Exceptional efficiency (1-mana mana dork, 2-mana unconditional spell-counter, 1–2 mana self-bounce engine, 1-mana broad exile).
  - **100:** Unmatched format efficiency (mana-positive 1-mana rock producing 2 mana, 1-mana unconditional instant exile).
  - *Crucial (No Body-Line Inflation):* Do NOT score a functionless creature high on `K2` merely because its power/toughness exceeds the mana-value body median. Rate `K2` on **functional gameplan effect per mana**: a creature with no useful text for this deck gets `K2` at most **40** (typically 15–35), regardless of large P/T.
- **Lands:**
  - **0–20:** Always tapped colourless or costly filter requiring extra mana to tap for colours.
  - **30–40:** Always enters tapped two-colour land with no engine/ramp payoff.
  - **50–65:** Tapped three-colour land, slow fetch entering tapped, or untapped land with meaningful life/activation cost.
  - **70–85:** Two-colour land entering untapped on turns 1–4 under easy conditions (two basics, basic land types, small condition) OR bounce land trading 1 tempo for +1 land drop.
  - **90–100:** Always enters untapped producing 2–3 deck colours with no mana or life cost (`100` for unconditional untapped 3-colour).

### K3 — Signed Chulane Synergy (`-40` to `+40`, step 5; `0` = NEUTRAL)
Measures ONLY how the card interacts specifically with Chulane's mechanics (creature cast trigger, putting lands from hand
onto the battlefield untapped, `{3},{T}` creature bounce, extra land drops, landfall, protecting the creature engine).
- **`0` (EXACT NEUTRAL — NO PENALTY, NO FAKE BONUS):**
  - Universal non-creature cards that work equally well in any Bant deck (fast mana rocks, unconditional removal, spell-counters, pure untapped colour-fixing lands) get **`K3 = 0`**, NEVER negative!
  - Bare creature bodies without any useful ETB, ramp, protection, landfall, or bounce function ALSO get **`K3 = 0`** (merely triggering Chulane's cast trigger while providing no useful card function is NOT positive synergy — Rule A3!).
- **`+5` to `+15` (Modest Real Synergy):**
  - Useful creature with a real ETB or cast utility that Chulane can replay for `{3},{T}`; land-to-hand ramp (puts a land into hand for Chulane's land drop); one-shot non-creature hand-bounce of own creature (**hard cap `K3 ≤ +10`**, Rule B3); `"whenever you draw your second card each turn"` payoff (**hard cap `K3 ≤ +15`**, Rule C3).
  - One-shot non-creature blink/flicker does NOT cast the creature and triggers Chulane 0 times → **`K3 ≤ 0`** (Rule B3).
- **`+20` to `+30` (Strong Synergy):**
  - MV 1–2 mana creatures (cheap cast trigger + turn-3 Chulane ramp + bounceable); bounce lands (return a land to hand to feed Chulane's land-drop trigger and double landfall); repeatable landfall payoffs or extra-land-drop effects; flash creature protection/disruption; `"whenever you draw a card"` per-draw payoffs (Rule C4).
- **`+35` to `+40` (Core Chulane Engine Multiplier):**
  - Cheap (MV 1–2) repeatable self-bounce creature that returns itself or another creature on ETB to chain Chulane cast triggers; premier landfall/extra-land engine multiplying every single creature cast.
- **`-5` to `-20` (Off-Plan / Mild Friction):**
  - Requires a non-creature spell density, empty board, graveyard, artifact, or tribal density this deck lacks; hurts own creatures mildly.
- **`-25` to `-40` (Active Anti-Synergy / Dead Slot):**
  - **`-30` to `-40`:** Prevents casting multiple spells per turn, destroys/exiles all own creatures (symmetric board wipe killing your own creature engine), symmetric ramp/draw feeding three opponents equally, or mechanically dead/off-colour lands that cannot function in Bant.

### K4 — Floor & Reliability (`0` to `100`, step 5)
How reliably the card is useful when drawn early or late **without Chulane on the battlefield** and **without niche
sub-packages**.
- **0–15:** Frequently dead or actively unwanted when drawn.
- **20–40:** Highly situational (requires a narrow setup, combat step + own creature, specific opposing colour, or an unsupported sub-theme).
- **45–65:** Usually useful in normal game states, though slow late, colour-strained, or somewhat dependent on board state.
- **70–85:** Consistently useful across early and late game states with few dead draws.
- **90–100:** Virtually never a bad draw (unconditional mana sources, unconditional 1-mana permanent removal, unconditional untapped 3-colour lands).
- **4P Target & Condition Calibration (apply consistently to ALL card types — spells AND creatures):**
  - **Opponent-side targets (3 opponents = 3 boards):** Permanent removal (destroy/exile) targeting any creature or any nonland permanent almost always has a live target from turn 3 onward → **`K4 = 85–100`** (cheap unconditional creature/permanent removal = `95–100`). Temporary one-shot bounce (returns a permanent to hand without removing it permanently) → **`K4 = 65–75`** (up to `75` if it hits any nonland permanent or cantrips). An unconditional spell-counter for any spell → **`K4 = 75–85`**. Narrow-type removal (artifact/enchantment/flier/tapped/specific colour) → **`K4 = 55–75`**. An effect that only taps one opponent's creatures for one turn is NOT broad removal → **`K4 = 25–40`**.
  - **Own-creature requirement:** With 41 creatures in the deck, needing a creature of your own lowers `K4` by only ~10–15 points relative to an unconditional effect (not to dead); requiring BOTH an own creature AND combat remains situational (`25–45`).
  - **Reactive protection waiting for opponents to act:** Single-target/board protection against removal or sweepers → **`K4 = 35–55`** (up to `60–70` if modal or attached to a useful flash creature).
  - **Castability:** Use the on-time castability in the card block for double/triple-pip costs.
  - **Lands:** Always-untapped 3-colour = `100`; conditionally untapped turn 2–3 dual = `85–95`; tapped dual = `65–75`; colourless/filter land straining 3-colour costs = `35–55`; dead off-colour land = `0–10`.

### K5 — Peer Superiority & Slot Scarcity (`0` to `100`, step 5)
How the card ranks against realistic Bracket-3 Bant alternatives competing for the same functional slot in a 99-card deck
(use the card block's peer counts and median mana value).
- **0–20:** Strictly or clearly outclassed by many easily available Bant cards in the same slot.
- **25–40:** Playable budget/filler substitute, noticeably behind standard Bracket-3 peers.
- **45–55:** Replacement level — interchangeable with several comparable Bant cards.
- **65–80:** Clearly above replacement; among the stronger options for its slot in Bracket-3 Bant.
- **85–95:** Top-tier slot leader; very few peers match its combination of rate and function.
- **100:** Unmatched gold standard in its slot (best fast mana rock, best 1-mana creature exile, best unconditional 3-colour land, premier 1-mana self-bounce loop creature).
- *For strictly-better relationships:* A card that performs the exact same job with strictly worse mana cost, colour output, tapped-entry drawback, or narrower targeting MUST score lower on `K5` (and `K2`) than its strictly better peer.

### N_risk — Active Deck Costs & Risk (`0` to `100`, step 5; `0` = no notable cost; SUBTRACTS ONLY)
Counts ONLY real costs and vulnerabilities beyond printed mana value. **Doing nothing NEVER reduces `N_risk`!**
- **0–5:** Virtually zero extra cost or risk (untapped multi-colour land with no condition, 1–2 mana artifact/instant with 0–1 colour pip and no drawback).
- **10–25:** One minor cost (1–2 mana replaceable creature exposed to sweepers; single colour pip; conditionally untapped dual with slight turn-1–2 tap risk; 1-mana instant giving an opponent small life/land; Game Changer slot if relevant).
- **30–45:** One clear cost or two minor costs (double colour pips `{U}{U}`/`{G}{G}`/`{W}{W}` in 3 colours; MV 3–5 permanent with sweeper exposure and little immediate value; always-tapped dual land = `35–45`; aura/equipment 2-for-1 risk).
- **50–65:** Heavy cost (MV ≥ 6 board threat with double pips and high sweeper loss; triple colour pips `{U}{U}{U}`; bounce land entering tapped + bounce tempo cost = `40–50`; colourless land hurting 3-colour mana = `40–50`; Game Changer slot + extra drawback).
- **70–100:** Severe self-harm or strong symmetry (symmetric draw/ramp feeding all three opponents equally = `70–85`; symmetric board wipe destroying your own creature engine = `85–100`; self-lock preventing you from casting multiple creature spells = `80–100`).
- *Symmetry rule (P5):* An effect is symmetric ONLY when it helps or hits every player regardless of your choice. A spell where YOU choose targets is NOT symmetric (count only what you are forced to target on your own side).

### G_hol — Free Holistic Band Check (`0` to `100`, step 5; scored LAST)
After scoring all six criteria independently, ask: *"If this card takes a slot in a tuned 4P Bracket-3 Chulane deck,
which concrete deck-building band does it belong in?"* Do NOT try to compute a weighted sum; judge directly by band:
- **S (`90–100`):** Premier universal card or premier Chulane core engine (unconditional 3-colour untapped land, net-positive fast mana, 1-mana unconditional exile, premier 1-mana self-bounce engine).
- **A (`75–89`):** Strong regular inclusion in tuned Bracket-3 lists (top mana dorks, 2-mana unconditional spell-counter, premier landfall/draw engines, strong untapped duals).
- **B (`60–74`):** Solid playable / strong flex slot (good bounce lands, solid ETB value creatures, flexible instant interaction, solid ramp).
- **C (`45–59`):** Borderline / replacement-level card competing for the last few slots.
- **D (`25–44`):** Weak / outclassed / narrow; cut from tuned lists.
- **F (`0–24`):** Unplayable, vanilla/functionless filler, dead off-colour land, or active anti-synergy.

---

## Working Rules & Named Failure Modes (FM1–FM11)

- **A1 / A3 (Function Test — FM1):** A card has a Chulane function ONLY if it provides real ramp/fixing, card draw/engine,
  repeatable bounce, interaction/protection, landfall/extra lands, or a real 4P board/finisher payoff. Bare P/T stats,
  combat keywords, minor scry/surveil 1, or small life gain are NOT functions → `K1 ≤ 20`, `K2 ≤ 40`, `K3 = 0`, `K5 ≤ 25`,
  `G_hol ≤ 25` (MV ≤ 2) or `≤ 30` (MV ≥ 3).
- **A2 (Dead Text — FM5):** Text requiring artifacts, auras, a tribe, graveyard density, or life-gain engines that this
  deck does not supply counts as blank. Rate strictly what remains.
- **B1–B3 (Bounce/Blink — FM2 & FM4):**
  - Chulane's `{3},{T}` return credit belongs ONLY to creatures with their own useful ETB (`K3` up to `+15`), NEVER to
    vanilla creatures (`FM4`) and NEVER to one-shot spells.
  - **One-shot non-creature bounce/blink (`FM2`):** Costs a card, does not trigger Chulane on cast. One-shot hand-bounce
    `K3 ≤ +10`, `K5 ≤ 50`, `G_hol ≤ 50`; one-shot blink/flicker `K3 ≤ 0`, `G_hol ≤ 45`.
  - **Multi-face / Adventure / Prepare / DFC exception (Anti-Overcorrection):** If a card has BOTH a one-shot bounce
    spell side AND an independent creature side (e.g., an Adventure flash flier), evaluate the WHOLE card for both faces'
    flexibility — do NOT cap the whole card as a pure one-shot bounce spell!
- **B4 (Text Twins):** Identical mana cost and rules text MUST receive identical scores regardless of card name.
- **C1–C4 (Draw-Count Payoffs — FM3):**
  - **C1 (Counting rule, quotable as `guide_rule`):** Your draw step is card 1 on your own turn; with Chulane out, your
    first creature spell draws card 2 and each further creature spell draws cards 3, 4, ... On an opponent's turn you have
    no draw step, so two draws are needed to reach card 2.
  - **C2 (Timing rule, quotable as `guide_rule`):** Chulane's cast trigger resolves BEFORE the creature spell enters; the
    entering creature does not see that cast draw, and a land fetched by its ETB arrives too late for that trigger's land drop.
  - **C3 (`"second card each turn"` — FM3):** Fires at most once per own turn (only with Chulane or extra draw); NOT a
    per-spell engine → **`K3 ≤ +15`**, `K1 ≤ 60`, `G_hol ≤ 60`.
  - **C4 (`"whenever you draw a card"` / `"each card except the first"`):** Fires per draw (per creature spell) → may reach
    `K3 = +25..+35` (if each trigger costs mana, cap `K3 ≤ +20`).
- **P1 (Actual Price Paid — FM11):** Rate `K2` and `K4` on the cheapest cost THIS deck can actually pay from its normal
  resources (an additional cost requiring an unsupported tribe/artifact/graveyard cannot be met; use the fallback cost!).
- **FM6 (No Popularity Language):** Never write "staple", "popular", "well-known", "played in most decks", or reference
  any prior rating.
- **FM7 (No Squeezed Top):** Do not artificially cap format-defining mana sources, unconditional 1-mana removal,
  unconditional untapped 3-colour lands, or premier 1-mana self-bounce engines below `90–100`.
- **FM10 (No 25/50/75 Clumping):** Use the full 5-point grid (`10, 15, 20, 30, 35, 40, 45, 55, 60, 65, 70, 80, 85, 90, 95`).
- **Bracket-3 Combo Cap:** Do not boost `K1`/`K3`/`K5` merely because a card is half of a turn-3 two-card infinite combo;
  reward fair repeatable value engines and multi-piece/resource-bound loops.

## Special Cases
- **Double-faced, modal, Adventure, and Prepare cards:** The card block lists every face. Rate the primary castable face
  plus the real modal flexibility added by the other face. Front face determines creature-spell cast trigger unless a
  spell face is explicitly cast instead.
- **Vanilla creatures (`has_oracle_text: false`):** Known fact, not missing data; apply Rule A3 (`K1 ≤ 20`, `K3 = 0`).
- **New/unfamiliar cards:** Use strictly the Oracle text, rulings, and facts in the card block; mark `uncertainty` if needed.

## Output Format (JSON Lines — ONE JSON object per card, in input order)

Write `<C>` lines total (one JSON object per line, no array, no markdown fences, no blank lines). Each line MUST match
`output_schema_v4_final.json`, with `notes` written BEFORE `scores`:

```json
{"oracle_id":"00000000-0000-0000-0000-000000000000","reason":"Two to three concise sentences explaining what this card actually does in a 4P Bracket 3 Chulane deck.","confidence":"medium","uncertainty":"Depends on spare mana for replay loops.","rule_claims":[{"quote":"When this creature enters, draw a card.","interaction":"etb_replay","claim":"recasting after bounce draws again","basis":"card_text"}],"pattern_check":[{"rule_id":"etb_own","verdict":"correct","why":"creature has its own draw ETB"}],"notes":{"K1":"modest card draw role in 4P","K2":"fair two-mana rate for body plus card","K3":"cast trigger plus replayable draw ETB","K4":"always replaces itself without commander","K5":"above filler peers in two-drop draw slot","N_risk":"small body dies to sweepers, single blue pip","G_hol":"solid playable value creature in B band"},"scores":{"K1":55,"K2":65,"K3":20,"K4":70,"K5":60,"N_risk":20,"G_hol":65}}
```

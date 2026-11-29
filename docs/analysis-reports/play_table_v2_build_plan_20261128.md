# PLAY table v2 build plan (2026-11-28)

Source: read-only planning pass over the Owner-filed spec issues #1933–#1969 (PLAY, LOOK #1962–#1967,
FEEL #1956–#1961, UX #1968) filtered through the do-not-build list #1977 (binding). Verified against
the code at `89cc3b1b9`; re-check line numbers before use. Classification: `CODE_DERIVED`.

Owner context: 2026-11-28 "das LOOKS AND FEELS massiv verbessert … große Schritte"; "die echte
Commander-Tax und Commander Damage will ich ingame aber auch sehen"; at 20:33 CET the Owner judged
step 1 (#1982) as too small from the before/after screenshots: "denk an die Nutzerexperience".

## Key facts from the code

- `partie.js` `pilotStateToFrame` whitelists per permanent only object_id, name, tapped, power,
  toughness, damage, counters. The Java redactor (`XmageFullGameStateRedactor.publicPermanent`) also
  emits controller_id, face_down, abilities[] and source_tap_mana_abilities_blocked. No
  summoning_sick, attached_to, owner_id, is_token, phased_out, combat ids or state_version.
- Stack items: object_id, name, controller_id, face_down only. No targets, no rule text.
- `commander_status[]`: owner_id, name, casts_from_command, commander_damage_to_player[]. No tax;
  capability `commander_tax_visible=false`.
- Combat in frames is matched by card NAME (`a.attacker === card.name`); twin creatures mis-mark.
- `grouped()` stacks on a 7-field key; clickable objects stay un-stacked via `state.click.objects`.
  `boardclick.js` knows each object's zone, so graveyard/exile castables come from engine options.
- The tile writes `P/T −damage` today (reduced toughness display, forbidden by #1977 #1).
- No browser harness in CI; layout acceptance = static/CSS guards plus Playwright screenshots in the
  agent container.

## Verdicts (BUILD-NOW / LATER / REJECT)

- #1933 audit: BUILD-NOW as a comment, no code. Q1 playability from decision options; Q2 UNKNOWN
  (treat NO); Q3 NO; Q4 partial; Q5/Q10 UNKNOWN; Q6 partial; Q7 NO; Q8 name+controller only; Q9 casts
  yes, tax no.
- #1934 state store: minimal — render purely from frames[index], drop stale async responses with a
  request counter, stateVersion once the bridge provides it.
- LOOK-01 partial (key + controller + face_down; face-down never stacks). LOOK-02/03 BUILD. LOOK-04/08
  LATER. LOOK-09 BUILD (stack ×N collapse, display only). LOOK-10 LATER.
- LOOK-07 BUILD (card floors 72×88 own, 60×74 opponent, ◀ +N ▶ overflow — fixes 4-seat clipping).
  LOOK-16 BUILD adapted to fluid bands at 1440×900. LOOK-34/42/44 BUILD. LOOK-11/30 LATER.
- LOOK-19..23 BUILD (chips, matrix, levels, poison pill only non-zero, eliminated strip). Cause tag
  LATER (#1969).
- LOOK-24 BUILD. LOOK-28 partial (new-delta, engine-option playable frame). LOOK-29 LATER. LOOK-31
  LATER; LOOK-32/33 consumed from the step-1 tokens (#1982).
- LOOK-12 BUILD: intact P/T plus crimson damage pill (#1977 #1). LOOK-13 BUILD. LOOK-15 BUILD: 90°
  tap with upright badges (#1977 #7). LOOK-26 BUILD. LOOK-05/14/25/27/45 need bridge fields → LATER.
- LOOK-17/18/40/41 BUILD (3+2 survey grid, focus hotkeys 1–5, hand scrolls instead of shrinking,
  density control). LOOK-06 count only. LOOK-36/37 BUILD (command tile with engine cast count, tax
  "—" until the bridge supplies it; castable tray from engine options). LOOK-38 BUILD (numbered LIFO,
  seat-colour edge). LOOK-39 BUILD (fanned backs, public hand_count). LOOK-35/43 LATER.
- FEEL-01/03/24/32/39 BUILD as guard rules (non-blocking input, highlights only from engine ids,
  transform/opacity only, no static will-change, 2.5 s watchdog). FEEL-05/34 BUILD. FEEL-09 BUILD
  (100–120 ms tap transition). FEEL-18 BUILD (visual thresholds on the plate). FEEL-04 REJECT
  (#1977 #4). FEEL-31 REJECT for now. Other FEEL items LATER (animation pipeline #1937, audio #1941
  synthesised only).
- #1944 REJECT until the bridge has a real dry-run (#1977 #2). #1946 LATER (bridge cancel). #1947
  BUILD as torch + ribbon; horseshoe LATER. #1942 strip now, final-duel rebuild LATER. #1969 LATER.

## Package split

- **PR-A** English PLAY strings + guard — PR #1984.
- **PR-B** geometry at 1440×900: 4–6 seats fit (3+2 / 2×2), compact hand dock, replay controls in one
  bar, structured side rail (Stack / Log tabs), seat-colour ribbon + torch, hotkeys 1–5, density, hand
  scroll. Tests first: card floor vars 72×88 / 60×74, `.hand-fan` scrolls, no static will-change,
  3-column grid for 5–6 seats.
- **PR-C** seat plates and permanent truth: life, poison pill, commander damage chips + matrix
  drawer, 90° tap with upright P/T, damage pill, counter pills, face-down never stacks, ×N badge,
  stack ×N collapse, opponent hand fan, land count, eliminated strip. Tests first: twins with
  different damage never share a key; 5/5 with 6 damage prints 5/5; face-down never stacks; 30 tokens
  in 3 states → three tiles ×12/×10/×8; five fast clicks all accepted.
- **PR-D** near-hand dock and command zone: command tile/ghost with engine cast count; tax "—" until
  PR-E; castable tray (graveyard/exile) from engine options. Guard: no tax arithmetic in JS.
- **PR-E** (BEHAVIOUR, Studio bridge gate): bridge fields commander_tax (computed in Java from the
  engine, flips `commander_tax_visible`), summoning_sick, attached_to, owner_id, is_token, phased_out,
  combat object ids, state_version; Java tests + schema/capability test + hidden-info test. PR-C/D
  feature-detect these fields.

Recommendation after the Owner's 20:33 feedback: build PR-B + PR-C + PR-D as one visible "new game
table" step (one PR, class B review), with Playwright before/after screenshots of a 4-seat and a
6-seat game, then PR-E for the real commander tax.

## Risks

- `partie.js` is ~4,200 lines; keep new helpers in board_ux.js / separate files.
- Combat by name misleads for twins until PR-E; PR-C must not extend it.
- Q2, Q5, Q10 of #1933 need the bridge session.
- Art-crop images (LOOK-11) would be a new image variant; out of v2.

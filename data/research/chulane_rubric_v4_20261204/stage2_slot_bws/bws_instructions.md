# Stage-2 Slot BWS Instructions (PRePair Best-Worst Scaling — Chulane, Bracket 3)

You compare Magic: The Gathering cards **within the same functional deck slot** (`<BUCKET>`) for a tuned 4-player **Bracket 3** Commander deck led by **Chulane, Teller of Tales** (`{2}{G}{W}{U}`, 2/4 Vigilance; whenever you cast a creature spell, draw a card, then you may put a land card from your hand onto the battlefield; `{3},{T}`: return target creature you control to its owner's hand).

Each line in `<INPUT_FILE>` gives **k** cards (usually 4; sometimes 2) with Oracle text and short pointwise notes (no numeric scores). For each tuple:
- Choose `best_oracle_id`: the **single strongest** card for this `<BUCKET>` slot in a tuned 4P Bracket-3 Chulane deck.
- Choose `worst_oracle_id`: the **single weakest** card for this `<BUCKET>` slot (must differ from `best_oracle_id`).
- Add `tie_top` (bool) if top two are practically interchangeable, `tie_bottom` (bool) if bottom two are practically interchangeable, and a crisp `why` (<= 220 chars, concrete MTG function only).
- **Hard blindness rules:** Never mention popularity, play rates, EDHREC, prices, tier lists, or numeric rating values. Never use shell/web/grep or read files outside `<RATER_DIR>`.
- Write exactly `<N>` compact JSONL lines to `<OUTPUT_FILE>` in exact `tuple_id` order:
  `{"tuple_id":"...","best_oracle_id":"...","worst_oracle_id":"...","tie_top":false,"tie_bottom":false,"why":"..."}`

# Option A — priority second reading and adjudication rule (Refs #2108)

Pre-registered on branch `research/option-a-priority-freeze-20261213` before any second-reading output was opened.
Base commit `30c2b19116421e22d1624feec5723ff3c14f3153`.

## Set
`priority_manifest.json`: rule `review=='single' and (h_working>=80 or (seat_check=='screen_direct' and h_working>=70))`
over `research-judgments.zip` → 294 cards = 115 TAM + 179 Chulane. Six disjoint batches 58/57/45/45/45/44,
order by `sha256('option-a-20261213|deck|oracle_id')`.

## Blind second reader (rater X2)
Input per card: Scryfall Oracle facts (snapshot named in the manifest) and commander context (commander Oracle text,
one-line deck plan, 6 players, bracket B3, the common anchor scale). No working H, reason, role, seat_check,
usage, prices or ownership. Output per card: `h`, `reason`, verbatim `oracle_quote`, `limits`.
Blindness is enforced by brief and input construction; file-system isolation of the reader was not technically
enforced (recorded limit, `UNKNOWN`, not `PASS`).

## Adjudication (individual, never averaged)
- `|H1 - X2| <= 10` → `agree`; final H = H1, status `reviewed`.
- `|H1 - X2| >= 15` → `open`; adjudicated card by card with an Oracle quote or Comprehensive Rules reference.
  Final H is H1, X2 or a value the adjudication justifies from the cited text — never a mean.
  Until adjudicated the card stays `single`.
- A failed quote check (quote not verbatim in Oracle text) makes that reading invalid → card stays `single`/open.

## Freeze
`PARTIAL` only: reviewed/single counts per commander with denominators, file hashes, base commit, open cases.
No live tier list. `unknown != 0`, `NOT_RUN != PASS`.

# Researched playstyles (BUILD, tab "Recommendations")

One file per commander (`chulane.json`, `tam.json`), schema `studio-playstyles-1`, read by
`src/commander_lab/studio/playstyle_data.py`. Each file holds the sources, the playstyles with plan,
mulligan, turn plan, win conditions and weaknesses, the recommended cards per playstyle and where the
sources disagree. Refs #2630.

## What it is and what it is not

- Proposals (class VORSCHLAG, register E15) from published guides, articles and public deck pages.
  A guide is an opinion, not a measurement. The texts are the research's own words, not quotations.
- Not a rating: no card gets a value, tier or rank from this folder, and nothing here enters card
  ratings, the tier list or simulation figures. The card order is the order of the file.
- No prices and no win rates. The loader refuses unknown fields and amounts of money.

## Provenance

- Sources name the site, never the author (`AGENTS.md` §12); one page whose address spells a
  person's name, and that nothing cited, is left out.
- Every source has its address, its publication date where the page shows one, the access date, its
  kind and whether it was `read` or only seen as a search snippet (`snippet_only`). `transfer: true`
  marks advice written for another commander.
- A card is shown as "Source: guide or article" when one of its sources is a read article or primer,
  otherwise as "Source: deck data only". This is the kind of the source, not a check of what the
  page says about that card.
- Every disagreement names its sources. Where the research listed none (Tam), they are the pages
  the sentence itself names.
- `inferred` lists the mulligan and turn plans the research wrote from its reading of the sources.
- Where a research sentence contradicted the card's Oracle text, it was corrected.
- Card identity (`oracle_id`), legality and colour identity were checked against the card data of the
  repository when the files were written (`observed_on`); the Studio checks legality and colours
  again against its own store and does not offer a card that fails.

## Changing it

Edit the file, keep both languages, and run `python -m pytest -q tests/unit/test_studio_playstyles.py`.
A card is named by `oracle_id` and Oracle name. A cut is named only where a source or the research
names one; otherwise, for a list of 100 cards or more, the Studio offers the first fitting card of
the "Cuts" order and says so. Each cut is meant for one swap alone.

# Commander Studio: pages, decks and commands

The Studio in this repository plays and simulates. Decks are built in `owner-build-studio` (the Owner)
and `deckbuild-studio` (the Owner's friends) and come in as text lists (register E30, E32, E35).
The pages are static files in `src/commander_lab/studio/static/`, the server is `web.py`. It listens on
`127.0.0.1` only, rejects other host names and accepts writes only from its own pages.

| Page | What it does | Data class |
|---|---|---|
| `spielen.html` (start page) | set the table, start a game, open old games | `PLAYED_GAME` |
| `freunde.html` | open a table for friends in the home network | `PLAYED_GAME` |
| `spieldeck.html` | put a play deck together from every card the pinned engine knows | none |
| `partie.html` | the table itself, live and as a replay; always English | as the game |
| `simulieren.html` | one deck against a table of AI decks, as a series | `SIMULATED_RESULT` |
| `vergleich.html` | two revisions of a deck on the same seeds, experiments, card figures, notes | `SIMULATED_RESULT` |

Every page except the table can be switched between English (default) and German.

## Decks

- **Pasted list.** Play, Simulate and Compare read a text list (`POST /api/decks/from-list`,
  `deck_entry.py`). Plain lists, Moxfield, Archidekt and Arena forms work; sideboard, maybeboard and
  tokens stay out and are counted. Cards are resolved against the public card data and checked against
  the card list of the pinned engine. A list with a problem is named and not stored.
- **Revisions.** The same deck with a changed list becomes its next revision. A revision never changes;
  `deck_hash` names its content. Compare puts two of them side by side.
- **Play decks.** A deck of `spieldeck.html` (`pd-…`) can also take the own seat in Play, Simulate and
  Compare. It is stored as a revision of its current list at that moment and is edited only on its page.
- **Opponents** are the decks under `data/decks/opponents` and `data/opponents`.

The engine, not this list check, decides what is legal: `UNKNOWN` is not `PASS`.

## Reading a result

- A series is one table, one seat order and one pilot. Series are never added up, and every figure shows
  its n of N. An open figure is "unknown", never 0.
- A series that is cancelled or ended early is a partial result. Only a series whose plan is intact counts as
  a finding, with maturity R0 to R3 (at most R1 today).
- After an experiment is adopted, `main` points to the variant. "Undo decision" restores the revision
  before it while `main` has not moved on.
- While `engine-bridge/` differs from the sealed source, pages and records show
  `BRIDGE_AHEAD_OF_QUALIFICATION` (`docs/STUDIO_BRIDGE_GATE_TOOLING.md`).

## Commands

The easy start is `Studio starten.cmd` (`docs/STUDIO_START_EINFACH.md`). By hand, from the repository
folder with `PYTHONPATH=src`; `--data` is a global option and comes before the command:

```sh
python -m commander_lab.studio --data <folder> import-scryfall <oracle-cards.jsonl.gz>
python -m commander_lab.studio --data <folder> serve --open
python -m commander_lab.studio --data <folder> serve --play-only
python -m commander_lab.studio --data <folder> doctor
python -m commander_lab.studio --data <folder> backup --to <folder>
```

`import-scryfall` reads the public "Oracle Cards" bulk file of Scryfall: names, types, costs, legality
and picture addresses. No collection and no price is read or stored.

## Stores of the older Studio

A store written before the split still opens: its schema is unchanged and the tables of the deck builder
are left alone. Its decks and revisions appear here as before, drafts and marks do not. `export-state`
writes all of it to one file (`docs/STUDIO_STATE_EXPORT_FORMAT.md`).

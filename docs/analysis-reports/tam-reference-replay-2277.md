# TAM reference admission replay

Refs #2277, #2279, #2123. Application source 1c942418, 2026-12-14.
DIRECTLY_VERIFIED for the public capture and a synthetic matching revision.
The original catalog was available locally. No new pin or external data fetch was needed.

## Reproduce in a disposable store

1. Verify the local Oracle gzip SHA-256 against the existing release pin
   `f2177fb9c6a4266842f4badca1c1e1809a959dd685d74299d359133cb20d10ec`.
   Its gzip timestamp was 2026-12-07 10:00:59 UTC. The release manifest supplies
   the date. A gzip timestamp alone cannot establish publication.
2. Copy the unchanged bytes to a temporary file named
   `oracle-cards-2026-12-07.jsonl.gz`. The catalog importer parses the date from
   the filename. Use `catalog.import_scryfall_oracle` in a fresh StudioStore.
   Keep the original data folder and existing stores untouched.
3. Set the connection to query-only and run `tam_reference_admission._admit_release`
   on the bundled public `tam_other_sources.json`. The 35,420-row catalog passed
   the pinned projection and printing checks. The resulting 100-slot receipt was
   `76bfb61cc47a706208461a8b45dd9442258e93af9fa47210a6985694e1361964`.
   Appending one space to the capture bytes produced `capture_hash_mismatch`.
4. Reopen the disposable store. Use `decks.create_revision` with one RevisionCard
   per receipt slot, preserving quantity and zone, and the card ID prefix
   `scryfall:` followed by the Oracle ID. Use deck ID `tam-test`, branch `main`.
   Serve this store locally. Open
   `index.html?commander=Tam%2C%20the%20Possibility&deck=tam-test` and choose
   the Tam Finder, Check deck, Reference deck. Block external browser requests.

## Observations

Chromium at 2560×1440 and touch emulation at 390×844 both returned HTTP 200
for the saved reference. All 100 quantities matched, including commander 1/1.
The UI showed 99/99 shared main-deck copies, source-reported B3 and no
measurement for 6–8 players. This is a self-comparison control.

Remove one main-deck copy on desktop, wait for draft PUT 200 and reload.
Open the same draft on mobile. Both scoped GETs had a draft stamp, returned
200 and showed at least 98/99 shared. One current quantity was null.
Replacing the revision ID with a stale value returned 409 on all four reads.
Document width matched viewport width in all four cases.

Protection showed 2/98 assessed copies for attacks, 3/98 for removal and
1/98 for recovery in each draft view. The respective unassessed counts were
96, 95 and 97. These rows can overlap. They do not measure effectiveness.

This verifies one reference under the exact catalog. It does not attest a
different local store, additional decks, owner revisions or full BUILD acceptance.

# Offline viewer for provisional card judgments

Open **Local research · read only ↗** in the BUILD pool, Tam Finder or next
to the Tier List tabs. A separate tab opens with both approved public snapshots (no personal deck or selection).
Only this explicit page request includes the inert base64 payload. It is absent from the
app startup and the Tier List; a missing or invalid payload leaves only manual selection.
No tier activation, database import, or writes. Scope: E15, #2272, research only.
A checkout uses the pinned archive and two immutable overlays below. The wheel and sdist include one Git-tracked
`src/commander_lab/studio/comparison.jsonl.gz` outside the static mount (#490).
No source archive or sample deck is packaged. The server verifies the compressed bytes
before expanding; the client checks the combined digest and all four members again.

For maintainers only: rebuild **only** after a separately reviewed canonical release.
This snapshot uses the RC2 ZIP (SHA-256 `b1f5c36c5f30e7c6c1b15b73e456e532edd26c2c967d99ba977352d7a74b5499`)
and the two pinned overlays linked below. Join the verified bytes in order:
`tam.jsonl`, `chulane.jsonl`, `judgments.jsonl`, `judgments.delta.jsonl`. No separators,
newline conversion or JSON rewriting. Expect 3,375,510 bytes, SHA-256
`0599ab7f33eb4e138f42bf11eabaa8bc1722feb4ee3257520ae14afdfcad229f`.
Compress using Python 3.12 `gzip.GzipFile(filename="", mode="wb", fileobj=output, compresslevel=9, mtime=0)`
with a fresh binary output (no filename header). Expect 960,396 bytes, SHA-256
`868a3ddd30c61bb1f89e7ebf47e7bf81cae476ca29a1730a471dc4d19b7f11bd`.
Do not substitute a different build or relax the pins. Verify wheel and sdist
bytes, browser allowlist, and the missing/corrupt fallback before publishing.
The viewer is in German. Alternatively open `scripts/curated_view/index.html`
directly via `file://` and follow the link in your local checkout. Select the exact `tam.jsonl` or
`chulane.jsonl` snapshot file from the dated research folder. The viewer checks the full-file
SHA-256 against the two fixed digests from that snapshot before parsing any rows. Editing,
re-serializing or partially copying a file causes rejection.

This is a local reading aid for the fixed, provisional research projection. It displays each row's
fields as supplied, with filters for search, role and review label and a 50-row page. It does not
compute or combine judgments, normalize values, create rankings, or infer missing rows. H is a
working judgment on hold for production; the B3 reference scenario uses six players. It is not a
Commander deck preset, a live legality check, a recommendation, or a calibrated tier list.

Standalone HTML opened outside Studio still requires manual selection. The selected file is read in the browser's memory only. There are
no additional data requests, browser storage, images, imports, or third-party resources. Replacing the file,
closing the view, or leaving the page clears the displayed records and invalidates pending reads.
The restrictive Content Security Policy is in `index.html`.

## Integrity allowlist

These are the manifest digests for the two JSONL files:

* `tam.jsonl`: `a5611908070423a4857f4b8415ed786aec1d2655f812e590844809dd69a3cdaa`
* `chulane.jsonl`: `2ea7a8edd3cfe9e35be82cb2b5c99653ac2613844f9bbf606df663e6b989910f`

The viewer does not verify counts or reproduce the broader manifest audit. Read the source folder's
README for scope, methodology, caveats, and lineage.

## Tests

Run the viewer's offline contract tests with `node --test tests/js/curated_view.test.mjs`.

For the 2026-12-13 rc2 projection, extract the two JSONL files from
`data/research/tam-chulane-judgments-20261213/research-judgments.zip` (Refs #2373).
If direct file viewing is unavailable, run `python -m http.server 8760 --bind 127.0.0.1`
inside `src/commander_lab/studio/static/curated_view/` and open http://127.0.0.1:8760/ locally.
Keep the JSONL files outside the served directory.

## Standalone: optional Partial V2 research decisions (Refs #2108)

Keep both files below beside the extracted RC2 files **outside** this viewer.
Select one RC2 deck file and both additions together in one file picker.
One deck alone opens the older RC2 snapshot, labelled as such; an incomplete
update fails closed. These are exact snapshots, not floating branch links:

* [judgments.jsonl](https://raw.githubusercontent.com/moeendres-png/commander-playtest-lab/195b0713dfd284579105d753bb3d2933c911ac43/data/research/tam-chulane-option-a-20261213/partial-v1/judgments.jsonl) — SHA-256 `10d35c07c8e1f9ab9155769a1f40db0e20e8e6c8eef0dfd813d4355aaf78ca5b`
* [judgments.delta.jsonl](https://raw.githubusercontent.com/moeendres-png/commander-playtest-lab/72a6ed2b627b83f2f13ddd6d1ba1331c34c91dec/data/research/tam-chulane-option-a-20261213/partial-v2/judgments.delta.jsonl) — SHA-256 `0ed2c297d2cfcc94d9695e35690d5bbc582600cdc614b3d557ebc6707e114609`

The 12 delta rows replace the matching lines in the 294-row freeze, keeping
its order (joined SHA-256 `d58a00ea41dda214ba56c2e0ec6230ae1fffc46dbaa022a9ba8f6df4c5e0069a`).
Only matching deck + Oracle ID + name single judgments are replaced, as entire
records. One unresolved Chulane HOLD has no displayed H. Expected reviewed:
Tam 692/1,649; Chulane 620/5,660. Select up to four records per deck for a
temporary comparison. Switching files clears the selection. This viewer does
not populate Studio or turn usage, ownership, price or fit into judgments.

# Commander Studio native acceptance checkpoint

Refs #2123. Runtime baseline `c55ec0039a0bb65d4357c3bc609c290fb1dfe7eb`. The Studio launched from `a7e455934ca453b2067e0b5ef450b279c267ff72`, whose diff from that main baseline consists of analysis tools, verification tests and shard weights. The working database was an isolated new SQLite database. Its quick check returned `ok`. The engine was the pinned `a321e213c9bec166544153675ec720fcb0fa5b94` with bridge JAR SHA-256 `e80aafdf16a32caf5face72398be58baa68716c367e22c4f718f9e785f4ec38a`, Java 21.0.13 and Python 3.12.14. Doctor and provision reported an available engine and matching pin. AppCDS was unavailable. The live engine status reports `BRIDGE_AHEAD_OF_QUALIFICATION` and `covered_by_sealed_epoch=false`.

## BUILD

Imported the dated local catalog into the isolated empty database. It returned 35,420 public Oracle records and no inventory links. A catalog-only deck import through the CLI could not resolve Chulane even with the Oracle record present. The normal deck save route materializes explicitly selected public IDs without adding inventory, so the exact fixture could be saved through Studio. A later CLI reimport of the exported snapshot succeeded once the exact IDs were established.

The saved fixture A and variant B each exported 100 slots. Moving one basic Forest to Island produced a different revision. Reload read the original A, both revisions were in history, and the reimport copy had the original card multiset. The saved content hashes independently reproduced as `f73955c253d51529ad58c74e58e7f8810764de16779c456988c2c901ad5445ff` and `656571799d1c07ec1e5c32e7f7908597666f1b002cb2b2a5e6df83fb0dd98683`. Both validations reported zero issues with catalog cards permitted. A save against a stale head returned HTTP 409. The engine readiness call on A reported zero unsupported cards and zero unknown-to-pilot cards.

Chromium at 1440, 1080 and 390 CSS pixels reopened the fixture and selected its variant by keyboard. All three showed `100 / 100` without page errors or document overflow. The page made the existing read calculations through `/api/strength` and `/api/check`, both POST routes. A separate DB readback checks their effect on deck and inventory state. This checkpoint does not adjudicate every B02 and B03 case.

## PLAY

The four full games ran through the served Studio routes and the local rules engine using the same stored A revision. Log headers identify A's engine deck hash `0d1672225b80c7f66a3989014bb87393c920e8a34b9ce90fc5b3942c96ff5fdb`. A deterministic test driver answered the human seat using only options offered for the current decision. Each engine log ends with a result naming one winner, and the final Studio snapshot revealed the hands. The two-seat game rejected one stale decision with HTTP 422 and retained the live choice. Requests for seven, eight and nine human-play seats were rejected with HTTP 422.

| Seats | Seed | Accepted human responses | Engine ending |
| ---: | ---: | ---: | --- |
| 2 | 2123102 | 250 | Natural |
| 4 | 2123104 | 622 | Natural |
| 5 | 2123105 | 568 | Natural |
| 6 | 2123106 | 1,465 | Natural |

The game logs contain 11 distinct engine decision-class labels across the four runs. That observation alone does not establish a mapping onto all 17 Owner protocol classes. Browser playback, a browser-driven live session, concede/reap, and Owner-PC acceptance are separate work. The targeted non-external test selection also passed 199 tests, with 10 deselected.

## SIMULATE

The first two one-game batches, at two and four seats, ended on the real engine via the running Studio. The exact A revision, requested seeds and opponents matched. These results remain `SIMULATED_RESULT`. The native batch form currently offers at least five games and has no worker or games-per-JVM selector. The one-game, one-worker, one-game-per-JVM checks use the normal HTTP route, with the control gap visible in this report.

The remaining six-, seven- and eight-seat runs, fixed-budget eight-seat A/B estimate, cancel/resume, history, and browser matrix require their own completed records. Raw game logs, browser screenshots and the temporary database remain outside Git. This is a partial checkpoint and #2123 remains open.

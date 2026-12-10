# Commander Studio workspace language verification (Refs #2124)

Source lock: main `0ee34707c8fa5324f25eda5afccf0230fadd4e50`. This is a presentation-only change for BUILD, Tier List, Deck Browser, and Data Health. Actual card, user, and source text retains its original language. English is the default even when the browser is set to German. The shared Language control switches these four views between English and Deutsch and persists on the current browser and Studio origin. The selection is display-only, and the BUILD editor can block a switch while an edit is open. No stored deck values, endpoint schemas, numerical evidence, pricing rules, or gameplay are changed.

## Browser verification

Chromium 143.0.7499.0, fresh en-US and de-DE browser contexts, 1440 × 900. The actual Studio FastAPI application served the candidate assets and a disposable SQLite store seeded with the deterministic Deck Browser and BUILD test fixtures (Test Commander, a complete 100-card revision, source decks, collection and source dates). Non-local browser requests were blocked. No live engine games or price queries were run. Four screenshots accompanied this verification.

| View | Route | Verified render |
| --- | --- | --- |
| BUILD | `/index.html` | English workspace title and shell, 100/100 saved fixture; opened and closed the English search-operator help; shell still reports missing layers from structured counts. Switching into SIMULATE kept the legacy error copy and number format. BUILD pool/header renders and search help remained English beside that pane. Returning to the deck list restored the workspace formatting. |
| Tier List | `/tierliste.html` | English workspace title, search control, Tier/Strength Index copy, and loaded collection. |
| Deck Browser | `/decks.html` | English workspace title, search control and filtered deck listing from the seeded source. |
| Data Health | `/daten.html` | English workspace title, Source registry & freshness heading, rendered collection count; used Refresh without a JavaScript error. |

Every route declared `lang=en`; all four opened with the English shell, and there were zero uncaught page errors. Controls and rendered notices were verified with the actual scripts rather than HTML attribute checks alone. Module-level regression tests also exercise preserved stored names, unchanged evidence class, unknown versus zero, copy actions, and a German-language fallback for out-of-scope shared helpers. Detailed test counts and exact CI/review evidence live on the PR rather than being inferred from this browser report.


## Language-switch follow-up

The same local FastAPI fixture and Chromium verified switching English → Deutsch → English, retaining Deutsch through navigation and reload, and leaving PLAY without a language control. At 1440 px, a BUILD card modal kept English status and numbers beside the intentionally German SIMULATE pane, which marks its own language. At 390 px the native selector remained usable. Tier List also retained the fixture card name across both languages. These checks cover the tested paths, not every possible data state. The browser only used synthetic local data; XMage and external price retrieval were not run for this presentation change.

## Current-main integration verification

Source lock: main `c86e4c48b7b7a6395bfe5555125bd02282c17888`; original localization head `561436edc2e3c0b31f07d79dc450ba99d9f29188`. Tier List now presents loading, failure, retry and displayed slot-row counts in either workspace language. The combined source retains the already-merged draft queue, latest-response guards, modal focus and data/scroll behavior. It makes no storage, rating, or gameplay changes.

The 54 changed pytest suites passed 888 tests with no skips. Chromium 143 rendered all four native routes in English and Deutsch using the actual local app and an isolated synthetic store. English remained the default with a German browser; the preference survived navigation and reload, switched back correctly, and was not available in PLAY. Six additional native synthetic browser scenarios (three per language) covered the Tier List: the cross-deck write queue and modal focus; the failed-read/retry path without stale slot rows; and obsolete successful or failed requests. The 63-to-63-card draft switch retained its 500px scroll position. No external data or live engine was used.

# #2108 · Qualifikationsbereitschaft, vereinfachte Queue & Bracket-Impact-Audit (2026-12-17)

**Gesamtstatus:** `STOP` (Pre-Dispatch-Vorbereitung; kein Qualifikationslauf durchgeführt, keine Live-Freigabe) - Der bereinigte Kartenpool-Finder und die vereinfachte **2-Commander-Batch-Queue (`chulane`, `tam`) mit integrierter 4-8P-Spielerskalierung (6P-Anker, Fokus 6-8P, ohne Bracket-Scoring)** sind vollständig vorbereitet (**`46,904`** offene Erst-/Zweitbewertungen statt `430,220` = **`89.1 %` Reduktion**, zuzüglich **`1,068`** additiver Scaling-Enrichment-Slots ohne pauschale Neubewertung). Produktive S–F-Stufen und Massenbepunktung bleiben Fail-Closed gesperrt, bis ein **unabhängiger Custodian** vorab die Expositionsausschlüsse (`prior_exposure_exclusions_verified`) sowie für Track 2 die Holdout-Eignung (`holdout_eligibility_verified`) prüft und das externe Turnkey-Qualifikations-Kit (eigenständiger Option-L3-Nonland-Build ohne Land-Holdout bzw. rein TAM-gebundene Track-2-Landkalibrations-Alternative `tam_land_calibration_alternative_20261217.md`) extern doppelt verblindet durchlaufen wurde.

## 1. Qualifikations-Gate-Matrix

| Anforderung | Status | Befund |
| --- | --- | --- |
| Unabhängige Modellfamilie (2 Familien) | `BLOCKED_SINGLE_FAMILY_RUNTIME` | Laufzeitumgebung stellt nur eine Sitzungs-/Subagent-Modellfamilie bereit; Turnkey-Blindpakete bereitgestellt |
| Operative Rater-Isolation & getrennte Verwahrung | `BLOCKED_SHARED_VM_WORKSPACE` / `BLOCKED_NO_EXTERNAL_CUSTODIAN` | Gemeinsamer VM-Workspace ohne externen Custody-Signaturanker; Pre-Dispatch-Custodian-Attestierung erzwungen |
| Frische TAM-Landpanels (eingefrorene Prädikate) | `EXHAUSTED_0_OF_8` | `0` unvorbelastete `straightforward` und `0` `timing` (je `8` benötigt); C3/C4 bleiben vorbelastet (`False`) |
| TAM-Landkalibrations-Alternative (Track 2, nur TAM) | `READY_FOR_EXTERNAL_RUN` | Rein TAM-gebunden in `tam_land_calibration_alternative_20261217.md`: 12 L2-Szenarien (12/12 inkl. `neutral`) + 2x12 L4 (>=10/12) + 15 reale TAM-Holdout-Länder (>=13/15, keine Schwellensenkung); Chulane bleibt auf Option L3 |
| Nonland-First-Read (`first_read_2108`, 48 Karten) | `NOT_RUN` | Strukturell **22,243** unvorbelastete Nichtländer verfügbar; Option-L3-Pakete eigenständig ohne Land-Holdout baubar (`--scope nonland_only_l3`) |
| Option-A-Follow-up (`option_a_followup_2108`, 48 Karten) | `NOT_RUN` | Vorab gebucht (`6 x 8` Fälle), im selben externen Blindlauf abgedeckt; Einzelkarten-Dissens verbleibt unqualifiziert (`hold`) |
| Produktionsimport & Live-S–F-Tierlist | `STOP` | Fail-Closed blockiert (`UNKNOWN` und `NOT_RUN` sind niemals `PASS`) |

## 2. Klärung der 4 `unknown`-Preiskarten & `Carpet of Flowers`-HOLD

- **Alle 4 Karten ohne Preis stammen aus *Star Trek Commander* (`trc`, Release `2026-11-13`):**

| Karte | Oracle-ID | Set / Nr. | Cardmarket ID (Expansion) | Guide-Felder | Scryfall EUR/USD | Chulane | TAM | Status |
| --- | --- | --- | --- | --- | --- | :---: | :---: | --- |
| Disruptor Pistol | `bb8c2c0f-fc63-40c6-98c6-691e42b3b8c9` | `trc #177` | `918363` (Exp. `6661`) | alle `null` | alle `null` | Ja | Ja | `price_unknown_pending_cardmarket` |
| Gin'tak Charge | `286213a8-ae53-4f97-9f81-e13bed462d0a` | `trc #163` | `918356` (Exp. `6661`) | alle `null` | alle `null` | Nein | Ja | `price_unknown_pending_cardmarket` |
| Gorn Captain | `60ff591d-170d-410a-9710-510e811f9827` | `trc #172` | `918360` (Exp. `6661`) | alle `null` | alle `null` | Ja | Ja | `price_unknown_pending_cardmarket` |
| Kolinahr Priest | `b03c6720-b899-4eba-b28d-54ded03e086d` | `trc #146` | `918348` (Exp. `6661`) | alle `null` | alle `null` | Ja | Ja | `price_unknown_pending_cardmarket` |

- **Bewertungssperre eingehalten:** Keine dieser 4 Karten wird als `0 EUR` behandelt oder bewertet (`in_budget = None`, automatisch nachprüfbar bei künftigem Cardmarket-Preisupdate).
- **`Carpet of Flowers` (`2ffc6372-f63b-4f32-8dd0-2d7938aeb412`):** Chulane bleibt fachlich korrekt auf **`HOLD`** (`h = None`, Grenze: *The opponent-specific Island count is unknown.*); TAM behält getrennt **`H = 75`** (`reviewed`).

## 3. Landpanel-Kapazität & zulässige Alternativen (Oracle 2026-12-17)

- **Geprüfte Gesamt-Expositionsliste:** `6,750` eindeutige öffentliche IDs (`comparison.jsonl.gz`: `6,687`, C3/C4-Kontrollen: `24`, C1–C4-Kalibration: `48`, Batches `1a-1d`: `122`, weitere Landtests: `125`) + `3,299` lokale private Ergänzungen − `938` Überschneidung = **`9,111`** eindeutig ausgeschlossene Identitäten.

### 3.1 Eingefrorene Land-Prädikate (mathematisch erschöpft)

| Prädikat | Gesamt im Katalog | Nach öffentl. Ausschlüssen | Nach öffentl. + privaten Ausschlüssen | Benötigt für 2 Panels | Machbar? |
| --- | ---: | ---: | ---: | ---: | --- |
| `straightforward` | 20 | 0 | 0 | 8 | Nein (erschöpft) |
| `timing` | 22 | 0 | 0 | 8 | Nein (erschöpft) |
| `conditional` | 93 | 14 | 0 | 8 | Nein (erschöpft) |

### 3.2 Untersuchte zulässige Alternativen (ohne Schwellensenkung)

- **Alternative L1 - Erweiterte deterministische Direktmana-Landklassen (`activated = False`):**

| Erweiterte Mechanik-Klasse (L1) | Unvorbelastet (öffentl.) | Unvorbelastet (öffentl. + privat) | Im gefilterten TAM-Pool (`30,862`) | Benötigt |
| --- | ---: | ---: | ---: | ---: |
| `untapped_direct_fixing_or_utility` | 89 | 8 | 4 | 8 |
| `conditional_untapped_fixing` | 23 | 0 | 0 | 8 |
| `mandatory_tapped_fixing_or_utility` | 205 | 8 | 7 | 8 |

- **Alternative L2 - Fiktives 12-Szenarien-Ressourcen-Ledger-QA (`docs/analysis-reports/rating_scope_2108.md`):** Im Turnkey-Qualifikations-Kit verpackt (`12/12`-Gate), ergänzt durch L4 (`2 x 12` synthetische Commander-Länder, `>= 10/12`) und `15` unvorbelastete reale TAM-Holdout-Nichtstandardländer (siehe `docs/analysis-reports/tam_land_calibration_alternative_20261217.md`).
- **Alternative L3 - Phasenweise Qualifikation (Erst Nichtländer, Länder separat halten):** Sobald zwei unabhängige Modellfamilien und externe Custody bereitstehen, können `first_read_2108` und `option_a_followup_2108` sofort auf den verfügbaren **10,854** Chulane- bzw. **22,243** TAM-Nichtländern laufen (`22,243` in der Vereinigung), während unkalibrierte TAM-Länder ausdrücklich markiert/gesperrt bleiben.

## 4. Reproduzierbares Bracket-Impact-Audit über den gesamten Arbeitsbestand

| Kennzahl | Wert | Bedeutung |
| --- | ---: | --- |
| Geprüfte Arbeitsurteile gesamt | `11,094` | `11,093` numerisch + `1` HOLD (`snapshot`, `Wheel`, `TAM-51`) |
| Nominelle Bracket-Metadaten (nur Header/Scope) | `3,785` | Reine `scope`/`bracket`-Metadaten ohne Score-Einfluss |
| Geprüfte Game-Changer-Urteile (`commander_flags.json`) | `65` | `0` Bracket-Verzerrungen |
| Harmlose Regel-/Strategietreffer (False Positives) | `27` | Kartenregeltexte wie *Extra Turn* oder *Solar Tide* („power bracket“) |
| Echte Commander-Bracket-Score-Verzerrungen | `0` | **0 pauschale Neubewertungen erforderlich; Bestand 100 % erhalten** |

## 5. Quell-Integrität (SHA-256)

| Datei | SHA-256 |
| --- | --- |
| `oracle_sha256` | `faf2115a1bca707e6ec422ed72d29ed6c1c1850a2354e1b07d6fb4f9e58e4514` |
| `default_cards_sha256` | `3cc790826d4e65cc7ef66821bc048c9c5507a2ec35a92cef4924c5e8757797c2` |
| `cardmarket_guide_sha256` | `3c06ebd9ae2562e819153b729593196a31253e6df546cef4d45471f76ad13d87` |
| `cardmarket_products_sha256` | `92b058592bda911440c0884a2d11640cb39897afef2f8e03a92806caed9a51f6` |
| `chulane_relevant_sha256` | `3fc27d19b4726bcfb23258e214064c665d09bc4babb6ba596f5bf969c94ba0cd` |
| `tam_relevant_sha256` | `1f0b52b6b102f5b0b5702c90cc7591cf368ce233504e4d8388632fbc7249a4e6` |

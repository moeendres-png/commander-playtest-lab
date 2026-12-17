# Gesamtauswertung: Commander-Studio Kartenpool-Filterung (Chulane & TAM)

- **Bezug:** Issue #2108 · Filterstand **2026-12-17**
- **Preisstichtag Cardmarket:** Price Guide `2026-12-17T02:44:41+0100`, Product List `2026-12-17T12:34:03+0100`
- **Scryfall-Bulk-Stand:** Oracle `2026-12-17`, Default Cards `2026-12-17`
- **Auftragsgrenze:** Ausschließlich Filterung, Kategorisierung und Dokumentation; keine Neubewertung, keine Löschung von Urteilen, keine Änderung am Finder oder an der Tierlist.

## Filterregeln

| Kategorie | Chulane (WUG) | TAM (WUBRG) |
| --- | ---: | ---: |
| Legale Karten aus Eigenbestand (`collection_1655`) | Preis egal | Preis egal |
| Kreaturen (Nichtbesitz, inklusiv) | max. 5,00 € | max. 5,00 € |
| Planeswalker (Nichtbesitz, inklusiv) | max. 2,00 € | max. 15,00 € |
| Alle sonstigen Karten (Nichtbesitz, inklusiv) | max. 2,00 € | max. 5,00 € |

## Gesamtauswertung nach Commander

| Kennzahl | Chulane | TAM |
| --- | ---: | ---: |
| Bisherige aktive Finder-Kartenanzahl (Studio BUILD / Fokus) | 1,837 | 4,364 |
| Bisherige 6P/B3-Bewertungen gesamt (numerisch + HOLD) | 6,460 + 1 HOLD | 4,633 + 0 HOLD |
| Vollständiger legaler Papier-Oracle-Kartenpool (ohne Commander) | 18,681 | 32,575 |
| **Neue relevante Kartenanzahl (gesamt)** | **17,111** | **30,862** |
| Davon legale Besitzkarten (gesamt / frei / reserviert) | 926 (925 / 1) | 1,653 (1,650 / 3) |
| Davon preislich zulässige Zukaufkarten | 16,185 | 29,209 |
| Bereits bewertete relevante Karten (numerisch + HOLD) | 5,829 + 1 HOLD | 4,252 + 0 HOLD |
| Davon relevant & mehrfach geprüft (`reviewed`) | 551 | 517 |
| Davon relevant & Einzelurteil (`single`, teilbewertet) | 5,278 | 3,735 |
| Noch komplett unbewertete relevante Karten | 11,281 | 26,610 |
| **Noch zu bewertende relevante Karten (unbewertet + HOLD)** | **11,282** | **26,610** |
| Noch nicht oder nur teilweise bewertete relevante Karten (`unrated + HOLD + single`) | 16,560 | 30,345 |
| Relevante Karten, die bisher im aktiven Finder fehlen | 15,641 | 26,832 |
| **Bereits bewertete aussortierte Karten (Urteil erhalten!)** | **631** | **381** |
| **Unbewertete aussortierte Karten (eingesparte zukünftige Bewertungen)** | **936** | **1,328** |
| Unbesitz-Karten mit ungeklärtem Preis (separat dokumentiert, nicht 0 €) | 3 | 4 |

## Bewertungsabgleich ohne Doppelzählung (6P/B3)

- **Chulane:** Repo `comparison.jsonl.gz` (5,660) + Wheel `finder_working.json` (801) = **6,460 numerisch + 1 HOLD** (0 Überschneidungen).
- **TAM:** Repo `comparison.jsonl.gz` (1,649) + Wheel `finder_working.json` (2,933) + TAM-Breitkatalog-51 (51) = **4,633 numerisch** (0 Überschneidungen).
- **Gesamtbestand 6P/B3:** **11,093 numerische Arbeitsbewertungen + 1 HOLD** — zu 100 % auf relevante, über-Budget-erhaltene und preisunklare Gruppen aufgeteilt (0 verlorene Urteile).

## Datenquellen, Integrität & Sensitivität

| Quelle | Zeitstempel / Version | SHA-256 |
| --- | --- | --- |
| Scryfall Oracle (oracle-cards-20261217100202.jsonl.gz) | `2026-12-17` | `faf2115a1bca707e6ec422ed72d29ed6c1c1850a2354e1b07d6fb4f9e58e4514` |
| Scryfall Default (default-cards-20261217100618.jsonl.gz) | `2026-12-17` | `3cc790826d4e65cc7ef66821bc048c9c5507a2ec35a92cef4924c5e8757797c2` |
| Cardmarket Price Guide (price_guide_1.json) | `2026-12-17T02:44:41+0100` | `3c06ebd9ae2562e819153b729593196a31253e6df546cef4d45471f76ad13d87` |
| Cardmarket Singles Product List (products_singles_1.json) | `2026-12-17T12:34:03+0100` | `92b058592bda911440c0884a2d11640cb39897afef2f8e03a92806caed9a51f6` |
| collection_1655 (01_CARD_IDENTITY + 05_INVENTORY_CURRENT) | `2026-11-12` | `c6e03ef156e2dbae0b8f8bbba8af14a012e561648ce73eea20585ff1c12960f6` |
| CPL-2108-Studio-Wheel-fd6d36db.zip | `2026-12-16` | `1de698eecb2f8b013a622ff9d6589fdfb030da77394fbf5f5d0fc1a11c5b54e6` |
| CPL-TAM-Breitkatalog-Arbeitsurteile-51-20261216.zip | `2026-12-16` | `1efd59ea59ff477c536a78de607cb914a9e3f5fab2d4f597a8889ed780da91c6` |

- **Sammlung `data/research/collection_1655/`:** 1,655 Identitäten aufgelöst (3 Datenhinweise: u. a. 3 reservierte Kopien `Gaze of Granite`, `Reclamation Sage`, `Vernal Fen`, sowie 1 nicht Commander-legale Karte `Crusade`).
- **Cardmarket-Produktnamensprüfung:** 97,195 verifizierte Druckzuordnungen; 0 mehrdeutige `cardmarket_id`s; 91 abgelehnte Namensabweichungen (verhindert z. B. Emblem-ID-Fehlzuordnungen); 7 Drucke ohne Product-List-Eintrag; 0 ohne Price-Guide-Eintrag.
- **Preisquellenverteilung (Nichtbesitz, Chulane / TAM):** {'cardmarket_guide_trend_nonfoil': 17715, 'cardmarket_guide_trend_foil_fallback': 30, 'unknown': 3, 'scryfall_eur_trend_fallback': 7} / {'cardmarket_guide_trend_nonfoil': 30833, 'cardmarket_guide_trend_foil_fallback': 75, 'unknown': 4, 'scryfall_eur_trend_fallback': 10}
- **Sensitivität (nur `catalog._is_standard`-Drucke statt aller spielbaren Papierdrucke):** Budgetentscheidung ändert sich bei Chulane für **58** und bei TAM für **99** Nichtbesitz-Karten.
- **Sensitivität (nur Scryfall `prices.eur` ohne Cardmarket Price Guide):** Budgetentscheidung ändert sich bei Chulane für **1** und bei TAM für **1** Nichtbesitz-Karten.

## Hinweise zum Datenschutz und zur Reproduktion

- Im öffentlichen Repository liegen ausschließlich aggregierte Kennzahlen, Methodik und SHA-256-Prüfsummen — **keine** Einzelkartenpreise und **keine** privaten Einzelurteile.
- Die vollständigen Einzellisten (`bewertete_karten_ausserhalb_budget.md`, alle CSV/JSONL/Markdown-Listen) liegen im lokalen Ausgabepaket.

```bash
python -m scripts.analysis.card_pool_filter_2108 \
  --oracle <oracle-cards.jsonl.gz> \
  --default-cards <default-cards.jsonl.gz> \
  --cardmarket-guide <price_guide_1.json> \
  --cardmarket-products <products_singles_1.json> \
  --wheel-zip <CPL-2108-Studio-Wheel-fd6d36db.zip> \
  --tam51-zip <CPL-TAM-Breitkatalog-Arbeitsurteile-51-20261216.zip> \
  --out-dir <ausserhalb-repo-ausgabepfad> \
  --public-summary-out docs/analysis-reports/card_pool_filter_2108_20261217.md
```

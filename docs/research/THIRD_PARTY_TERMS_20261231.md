# Bedingungen der Fremddaten in den öffentlichen Repositories

Gelesen am 2026-12-31. Keine Rechtsberatung. „Verboten“ heißt: Die Bedingungen der Seite schließen die
Weitergabe ohne Genehmigung aus, und dem Projekt liegt keine Genehmigung vor.

| Quelle | Was wir veröffentlichen | Was die Bedingungen sagen | Weitergabe |
|---|---|---|---|
| [EDHTop16](https://edhtop16.com/terms) (Stand 2026-08-02) | `edhtop16_commander_signals.csv`, 200 Zeilen | Statistiken und Analysen „may not be reproduced or redistributed without permission“ | verboten |
| [EDHREC](https://edhrec.com/terms) (gültig ab 2024-08-06) | Teil des Korpus `chulane_corpus/edhrec`, Signaldateien in `deckbuilder_1655`, `edhrec_20261115`, `edhrec_observations_chulane`, `tam_evidence_20261211` (`tam_card_signals`, `tam_bracket_signals_b2` bis `b5`, `tam_cohort_lists_edhrec`); nur hier: `data/provenance/edhrec_v5_20261110`; `data/studio_public/edhrec_chulane_*` | Nur persönliche, nicht kommerzielle Nutzung; kein Teil der Seite darf „copied, reproduced, distributed, republished, downloaded“ werden; keine automatischen Abfragen | verboten |
| [Archidekt](https://archidekt.com/terms) (gültig ab 2018-09-07) | Teil des Korpus `chulane_corpus/archidekt`, `tam_evidence_20261211/tam_archidekt_decks_1` bis `10` | Gleicher Wortlaut wie EDHREC | verboten |
| [TopDeck.gg](https://topdeck.gg/developer-terms) (gültig ab 2026-10-27) | `topdeck_*`, Turnierlisten ohne Spielernamen | Öffentliche Turnierdaten aus der API dürfen angezeigt werden (§8.3), mit sichtbarem Hinweis und Link; kein Verkauf, keine Lizenzierung | mit Hinweis erlaubt; ein Rohdaten-Export ist nicht ausdrücklich geregelt |
| [Playgroup](https://playgroup.gg/tos) | `playgroup`, zusammengefasste Statistiken | Zusammengefasste Statistiken unter CC BY 4.0 | mit Nennung und Link erlaubt |
| Playgroup, einzelne Decks | `tam_evidence_20261211/tam_playgroup_decks` (7 Decks), `tam_cohort_lists_playgroup` | Decks gehören laut [API-Beschreibung](https://playgroup.gg/api/public/v1/openapi.yaml) den Spielern; CC BY 4.0 nennt nur Statistiken | nicht belegt |
| [Scryfall](https://scryfall.com/docs/api) | Kartendaten, Rulings, Rollen-Tags | Keine Bezahlschranke; Daten nicht bloß neu verpacken oder weiterreichen, die Software muss Mehrwert bieten | als Teil des Programms erlaubt |
| [MTGJSON](https://mtgjson.com/license/) | `mtgjson_printings_*` | MIT-Lizenz | erlaubt, mit Lizenzhinweis |
| [Commander Spellbook](https://commanderspellbook.com/about) | Combo-Dateien | MIT nur für den Quellcode belegt | für die Daten unbekannt |
| [Kartentexte und Bilder (Wizards)](https://company.wizards.com/en/legal/fancontentpolicy) | Kartentexte; Bilder werden nur geladen, nicht gespeichert | Fan-Inhalte kostenlos und nicht kommerziell | im Rahmen der Fan-Regeln |

Der Korpus aus EDHREC und Archidekt umfasst zusammen 10.551 JSON-Dateien und liegt in
`commander-playtest-lab` und `owner-build-studio`. Er ist die Grundlage der Nutzungszahlen in BUILD. Eine
Entfernung aus dem aktuellen Stand ließe alte Fassungen in der Git-Historie lesbar.

Die EDHREC-Dateien des Korpus enthalten je einen Gesamtpreis des Decks (Feld `price`), der nirgends genutzt
wird. Nicht geprüft: die Quellen einzelner Deck-Referenzen (`tam_curated_references`,
`tam_guide_evidence_*`, `tam_other_sources`), darunter Draftsim.

# Lückenregister Chulane-Kartenfinder — 2026-12-12

Nur lesende Prüfung lokaler Archive, keine Bewertungen, keine Downloads, nichts ins öffentliche Repo. Register enthält **nur Einträge mit mindestens einer Lücke**, jede mit Grund-Code(s). Maschinenlesbar: `chulane_lueckenregister.json` (gleicher Ordner).

## Summen (selbst nachgezählt)

- Finder-Einträge gesamt: **6543** (mit Preis 6528, ohne Preis 15)
- Eindeutige oracle_ids: **6417**; ohne oracle_id: 2; Dubletten-Gruppen: 124
- Einträge mit mindestens einem Lücken-Code: **5935**; ohne Code: 608 (Stand-Differenz der Archive gilt trotzdem global, s. u.)

| Code | Einträge | Bedeutung |
|---|---:|---|
| `LEGALITAET_UNBEKANNT_ARCHIV` | 5918 | Keine Commander-Legalität in den geprüften lokalen Archiven belegt und nicht auf der Bannliste; legal/not_legal nicht unterscheidbar (Bannliste allein beweist keine Legalität). |
| `ORACLE_ID_DUBLETTE` | 248 | Dieselbe oracle_id steht mehrfach im Finder (je Gruppe: Vorder­seiten-Name + voller Oracle-Name). |
| `RUECKSEITE_FEHLT_ARCHIV` | 221 | Mehrseitige Karte (transform/modal_dfc/flip/prepare): Textarchiv enthält nur die Vorderseite, Rückseite/Zweitfläche fehlt (kein card_faces im Archiv). |
| `NAME_NUR_VORDERSEITE` | 182 | name_roh ist nur die Vorderseite einer mehrseitigen Karte; voller Oracle-Name weicht ab. |
| `FLAECHEN_METADATEN_UNVOLLSTAENDIG` | 134 | Beide Flächentexte im Archiv vorhanden (adventure/split) bzw. Zweitfläche als Spell (prepare), aber Mana-Kosten/Typ je Fläche nicht vollständig (nur Vorderseite). |
| `KARTENTEXT_FEHLT_ARCHIV` | 57 | Kein Kartentext in den geprüften lokalen Archiven unter dem Oracle-Namen. |
| `TOKEN_EMBLEM_VERDACHT` | 57 | Verdacht Token/Emblem/Nicht-Deckkarte: kein Eintrag im Karten-Textarchiv (pilot_card_knowledge, 32.820 Karten, keine Token-Layouts) und kein XMage-Eintrag. Nicht als Tatsache behauptet. |
| `PREIS_FEHLT` | 15 | Kein EUR-Preis im Finder-Archiv (status karte_ohne_eur_trend). |
| `KARTENTEXT_NICHT_UNTER_ORACLE_NAME` | 8 | Kartentext existiert im Archiv nur unter abweichendem (korrigiertem) Namen, nicht unter dem Finder-Oracle-Namen; Zuordnung nicht geraten. |
| `ORACLE_NAME_VERDOPPELT` | 6 | Oracle-Name in der Form 'X // X' (verdoppelt); unter diesem Namen kein Eintrag im Textarchiv, eigene oracle_id. |
| `LEGALITAET_GEBANNT_COMMANDER` | 4 | In commander_flags.json als in Commander gebannt geführt (Stand 2026-10-31). |
| `MELD_ERGEBNIS_NICHT_IM_EINTRAG` | 4 | Meld-Karte: das Meld-Ergebnis ist nicht Teil des Archiveintrags. |
| `ORACLE_ID_FEHLT` | 2 | Finder-Eintrag ohne oracle_id; Identität nicht eindeutig über ID festmachbar. |
| `ORACLE_NAME_DREIFACH` | 2 | Oracle-Name mit drei Segmenten 'X // Y // X'; unter diesem Namen kein Eintrag im Textarchiv. |
| `NAME_ROH_ABWEICHEND` | 1 | name_roh weicht vom Oracle-Namen ab und ist keine reine Vorderseiten-Form (Alias/Kurzform, mehrdeutig). |

## Archive und Datenstände

| Archiv | Umfang | Stand | Grenzen |
|---|---:|---|---|
| `~/workspace/projects/kartenpreise-de-2026-12-11/preise_chulane_finder.json` | 6543 | Bulk 2026-12-11T10:06:20Z, Abruf 2026-12-11T20:20:16Z | Kein Kartentext, keine Legalität, keine Flächen. |
| `~/workspace/projects/kartenpreise-de-2026-12-11/chulane_option_b_vergleich_vorhandene_karten.json` | 927 | 2026-12-11 | Kein Kartentext, keine Legalität. |
| `~/workspace/projects/commander-playtest-lab/data/cards/pilot_card_knowledge.json` | 32820 | Snapshot 2026-11-09, generiert 2026-11-12 | Keine oracle_id, keine legalities, kein card_faces; mehrseitige Karten nur Vorderseite (adventure/split: beide Texte, Metadaten nur Vorderseite); keine Tokens/Embleme. |
| `~/workspace/projects/commander-playtest-lab/data/cards/xmage_card_facts.json` | 32615 | Export 2026-11-12 | Keine oracle_id/Legalität; Rückseiten nicht als eigene Einträge. |
| `~/workspace/projects/commander-playtest-lab/data/cards/commander_flags.json` | 83 gebannt, 53 Game Changer | 2026-10-31T09:01:54Z | Nur Bannliste gespeichert (legal 32.116 / not_legal 7.088 nur als Zählung in source, keine Listen); Abwesenheit beweist keine Legalität. |
| `~/workspace/projects/commander-playtest-lab/data/research/collection_1655/01_CARD_IDENTITY.csv` | 1655 | Legalität verifiziert 2026-08-10 bis 2026-11-09 | oracle_id bei 1351 von 1655 leer; nur Sammlungsumfang. |
| `~/workspace/projects/commander-playtest-lab/data/cards/official_precon_oracle_cards.json` | 512 | 2026-08-16 | Nur Precon-Umfang. |
| `~/workspace/projects/commander-playtest-lab/data/cards/oracle_subset.json` | 195 | 2026-08-07 | Nur Teilmenge, keine oracle_id. |
| `~/workspace/projects/commander-playtest-lab/data/research/chulane_legal_pool_gap_matrix.json` | 927 | 2026-11-12T13:02:06Z | Nur 927er-Pool; oracle_id dort projektintern präfigiert. |
| `~/workspace/your_files/kartenverstaendnis_v4_1_llm.jsonl (card_understanding v4.1)` | 922 | v4.1 | Kein vollständiger Kartentext, keine Legalität; im CPL-Checkout (HEAD 2026-11-14) nicht enthalten, nur als Export in your_files. |

**Datenstand-Befund:** Kein geprüftes Archiv hat den Finder-Stand 2026-12-11. Kartentext-Archiv: Snapshot 2026-11-09; Bannliste: 2026-10-31; Legalitätsbelege: 2026-08 bis 2026-11-12. Text/Legalität sind damit nirgends auf Finder-Stand verifiziert.

## Auffällige Einzelfälle

- **Dubletten-Muster (124 Gruppen, 248 Einträge):** dieselbe oracle_id zweimal — einmal `name_roh` = Vorderseite, einmal voller Oracle-Name (z. B. „Aang, Swift Savior“ und „Aang, Swift Savior // Aang and La, Ocean's Fury“, gleiche ID/Preis). Zwei Gruppen mit abweichenden Preisen: Cosima, God of the Voyage (0,12 € AKHM 12 vs. 0,46 € KHM 50) und Reidane, God of the Worthy (0,11 € AKHM 3 vs. 0,46 € KHM 21).
- **Ohne oracle_id (2):** Bloomvine Regent („Bloomvine Regent // Claim Territory // Bloomvine Regent“, PTDM 136p — gleiche Printing/Preis wie der korrekte Eintrag „Bloomvine Regent // Claim Territory“ mit ID) und Marang River Regent („Marang River Regent // Coil and Catch // Marang River Regent“, PTDM 51p, kein korrekter Gegen-Eintrag im Finder).
- **Verdoppelter Oracle-Name „X // X“ (6):** „Aang, at the Crossroads // Aang, at the Crossroads“, „Ambitious Farmhand // Ambitious Farmhand“, „Dennick, Pious Apprentice // Dennick, Pious Apprentice“, „Dion, Bahamut's Dominant // Dion, Bahamut's Dominant“, „Ojer Kaslem, Deepest Growth // Ojer Kaslem, Deepest Growth“, „Umara Wizard // Umara Wizard“. Je eigene oracle_id, kein Textarchiv-Treffer unter diesem Namen; bei Aang/Dennick/Ojer steht zusätzlich der korrekte Eintrag mit gleicher Set-Nummer/Preis im Finder. Nicht zusammengeführt.
- **Name nur Kurzform (1):** „Mu Yanling“ → Oracle-Name „Mu Yanling, Sky Dancer“ (ID vorhanden, Rohname mehrdeutig).
- **In Commander gebannt, trotzdem im Finder (4):** Ancestral Recall, Erayo, Soratami Ascendant // Erayo's Essence, Library of Alexandria, Mana Crypt.
- **Ohne Preis (15):** Beau, Cat Beast, Elf, Everywhere, Fractal, Koma's Coil, Mercenary, Narset Transcendent Emblem, Robot, Tamiyo, Field Researcher Emblem, Teferi, Who Slows the Sunset Emblem, Treefolk, Venser, the Sojourner Emblem, Vivien Reid Emblem, Volo's Journal.
- **Token/Emblem-Verdacht (57):** Angel, Ape, Badger, Bear, Beast, Beau, Bird, Cat, Cat Beast, Citizen, Cleric, Clue, Copy, Dragon, Eldrazi, Elemental, Elephant, Elf, Elf Warrior, Everywhere, Food, Forest Dryad, Fractal, Frog Lizard, Gnome Soldier, Human, Human Soldier, Hydra, Illusion, Insect, Koma's Coil, Manifest, Map, Mercenary, Merfolk, Merfolk Wizard, Narset Transcendent Emblem, On an Adventure, Ooze, Phyrexian Golem, Plant, Robot, Saproling, Squid, Squirrel, Tamiyo, Field Researcher Emblem, Teferi, Who Slows the Sunset Emblem, Tentacle, Treasure, Treefolk, Venser, the Sojourner Emblem, Vivien Reid Emblem, Volo's Journal, Warrior, Zombie, Zombie Army, Zombie Warrior. Diese Einträge sind im Finder als „echte Karten“ gezählt; in keinem geprüften Kartenarchiv vorhanden.

## Methode und Grenzen

- Jeder Finder-Eintrag gegen alle Archive geprüft: eindeutige oracle_id, Kartentext samt Flächen, Commander-Legalität, Datenstand.
- Text-/Legalitätsabgleich namensbasiert über oracle_name (Textarchiv führt keine oracle_id); konservativ: kein Treffer = unbekannt, keine Ähnlichkeits-Zuordnung.
- Leerer oracle_text bei Vanilla-Kreaturen (7 Einträge) nicht als Lücke gewertet.
- Datenstand: Kein Archiv hat den Finder-Stand 2026-12-11; Textarchiv 2026-11-09, Bannliste 2026-10-31, Legalitätsbelege 2026-08 bis 2026-11. Diese Stand-Differenz gilt global und ist je Eintrag in datenstand dokumentiert, aber nicht als eigener Code gezählt.
- Legalität: Nur 621 Einträge haben einen Legalitätsbeleg in den Archiven; 4 sind gebannt; der Rest ist unbekannt (legal vs. not_legal aus den Archiven nicht unterscheidbar — die Bannliste allein beweist keine Legalität).
- Kartentext: 6.478 Einträge mit Textarchiv-Treffer, 65 ohne (57 Token/Emblem-Verdacht + 8 malformierte Namen). Bei mehrseitigen Karten fehlt die Rückseite im Archiv (221 Einträge) bzw. sind Flächen-Metadaten unvollständig (134).

# TAM-Lückenregister — Zusammenfassung (2026-12-12)

Register: `tam_lueckenregister.json` (166 Einträge, nur Lücken/Ausschlüsse/Systematik).
Nur lesend geprüft, keine Bewertungen erstellt, nichts ins öffentliche Repo.
Bewertungsdatei wurde nur gezählt, keine Inhalte übernommen.

## Selbst nachgezählte Basis (Finder `preise_tam_finder.json`, CSV zellgleich)

| Größe | Wert |
|---|---|
| Roh-Einträge | 1803 = 1662 `karte` + 1 `karte_ohne_eur_trend` + 140 `nicht_karte_oder_decktitel` |
| Karten-Einträge mit Oracle-ID | 1663 |
| Eindeutige Oracle-IDs | **1654** (nicht 1663 — 9 Duplikat-Überschuss) |
| Mit EUR-Preis | 1662 Einträge / 1653 eindeutig; ohne Preis nur Svega, the Unconventional |
| Bewertungszeilen (nur gezählt) | 1653 → Delta −1 zu 1654 eindeutig, −10 zu 1663 Einträgen |

Finder-Stand: Scryfall-Bulk 2026-12-11T10:06:20.230+00:00, Abruf 2026-12-11T20:20:16.548971+00:00.
Dieser Preis-Bulk wurde gestreamt und liegt nicht als Datei vor.

## Abdeckung in vorhandenen Archiven

Lokaler Scryfall-Oracle-Bulk `~/workspace/projects/importer-a-test/oracle-cards.jsonl.gz`
(39288 Datensätze, Datei-mtime 2026-11-12; Gegenprobe Default-Cards-Bulk
`~/workspace/projects/dbs-data-copy/scryfall/default-cards.jsonl.gz`, 120054 Datensätze,
mtime 2026-11-11, gleiche Treffer/Verteilung):

- **1654/1654** eindeutige Oracle-IDs gefunden, Namen exakt wie Finder-`oracle_name`.
- Vollständiger Kartentext: 1600 mit Top-Level-`oracle_text` + 54 mit `card_faces`
  (modal_dfc 30, transform 18, prepare 5, split 1), beide Flächen jeweils mit Text.
  1600 + 54 = 1654. Kein fehlender Kartentext im Gesamtarchiv.
- Commander-Legalität vorhanden für 1654/1654: **1650 legal, 2 banned**
  (Mana Crypt, Time Vault), **2 not_legal** (Svega, the Unconventional;
  Urza, Academy Headmaster). 1650 + 2 + 2 = 1654.

CPL-Checkout allein (`data/cards/`) deckt das **nicht** ab:

- `pilot_card_knowledge.json` (32820 Karten, Snapshot 2026-11-09): namensgeschlüsselt,
  **ohne `oracle_id`, ohne `legalities`**; Treffer 1652/1654 (fehlen Svega, Urza, Academy
  Headmaster); bei 53/54 Mehrflächen-Karten nur Vorderseiten-Text (Ausnahme
  Restricted Office // Lecture Hall verkettet, ohne `card_faces`-Struktur).
- Legalität nur in Teilarchiven: `official_precon_oracle_cards.json` 163/1654 per
  Oracle-ID (Stand 2026-08-16), `oracle_subset.json` 97/1654 nur per Name
  (158/195 Einträge ohne `oracle_id`, Stand 2026-08-07), `commander_flags.json` nur
  Banned-/Game-Changer-Listen (Bulk-Stand 2026-10-31; Banned-Überschneidung = dieselben 2).
- Kein `card_faces`-Datenfile im CPL-Checkout (nur Code in `studio/catalog.py`,
  `studio/printings.py`). `xmage_card_facts.json`: Namens-Treffer 1586/1654.

## Summen je Grund-Code (Register-Einträge; ein Eintrag kann mehrere Codes tragen)

| Code | Anzahl |
|---|---|
| NICHT_KARTE_OHNE_ORACLE_ID | 140 |
| DUPLIKAT_ORACLE_ID | 12 Einträge in 3 Gruppen (Überschuss 9) |
| NAMENSVARIANTE | 9 |
| CASEFOLD_KOLLISION_MIT_ANDEREM_EINTRAG | 12 |
| LEGALITAET_BANNED | 2 |
| LEGALITAET_NOT_LEGAL | 2 |
| OHNE_EUR_PREIS | 1 |
| NAMEN_MEHRDEUTIG_IM_BULK | 2 |
| MELD_ERGEBNIS_NICHT_IM_FINDER | 2 |
| DATENSTAND_ARCHIV_AELTER_ALS_FINDER | 1 systematisch (1654 Karten betroffen) |
| CPL_PILOT_OHNE_ORACLE_ID_UND_LEGALITAET | 1 systematisch |
| CPL_PILOT_MULTIFACE_NUR_VORDERSEITE | 1 systematisch (53 Karten, Namen im Register) |
| CPL_PILOT_FEHLT | 1 systematisch (2 Karten) |
| PILOT_TEXT_ABWEICHUNG_VOM_BULK | 1 (Face Yourself) |
| BEWERTUNG_ZAHL_DELTA | 1 systematisch (Delta −1) |

Duplikat-Gruppen: Tam, the Possibility 7 Rohvarianten (u. a. „Tam“, „Tam of Possibility“,
„Tam,The possibility“), Esika, God of the Tree // The Prismatic Bridge 3 („Esika“,
„Esika, God of the Tree“, voller Name), Jiang Yanggu, Wildcrafter 2 („Jiang Yanggu“, voller Name).
Namens-mehrdeutig im Bulk (Finder-Oracle-ID löst es auf, Namens-Lookup nicht):
Llanowar Elves (Token-Namensvetter), Savage Lands (Front-Card-Namensvetter).
Meld: The Mightstone and Weakstone + Urza, Lord Protector ohne `card_faces`;
Meld-Ergebnis Urza, Planeswalker ist kein Finder-Eintrag.
140 Nicht-Karten: kein exakter/Casefold-Treffer als Karten- oder Flächenname im Bulk —
Decktitel, nicht geraten; 5 Casefold-Gruppen kollidieren mit Karten-/anderen Einträgen
(z. B. „Tam the possibility“ Nicht-Karte vs. „Tam the Possibility“ Karte).

## Offene Punkte

1. **Datenstand:** Text/`card_faces`/Legalität sind nur auf Nov-Bulk-Stand verifiziert,
   nicht auf Finder-Stand 2026-12-11. Für Schlussstand datierten Scryfall-Oracle-Bulk
   lokal ablegen und Abgleich wiederholen (in dieser Lane kein Download).
2. **Bewertungs-Delta −1:** fehlende Karte nur mit Erlaubnis zum Inhaltsabgleich
   identifizierbar (hier nur gezählt). Numerisch = Zahl eindeutiger Karten mit Preis
   (1653), Identität ungeprüft.
3. **140 Nicht-Karten:** Herkunft nicht gegen Finder-Quelle geprüft.
4. **Face Yourself:** Oracle-Text Pilot („sacrifice this creature“) vs. Bulk
   („sacrifice this token“) — neuerer Stand entscheidet.
5. **Umfang entscheiden:** 4 banned/not_legal und Meld-Ergebnis Urza, Planeswalker
   bewusst ein-/ausschließen.

# CCER Phase B — B0 Neu-Export-Spezifikation (Inclusion, Oracle-ID-Join)

Stand: 2026-12-12. Spezifikation, keine Produktion, kein ausgeführter
Export (NOT_RUN), keine Scorekorrektur. Grundlage:
`phase-b-u-pipeline-final.md` (§2, §5, §6.3, §9–§10),
`phase-b-b0-ledger-schema.md` (§0, §5, §8–§9),
`phase-b-datenvertrag-final.md` (§2, §5, §9–§10),
`lane2-chulane-uok-diskrepanz.md`,
`phase-b-b0-rest-229-230-crosswalk.md` (Zahlenbasis).
Normativ: **MUSS** = Gate (Verletzung ⇒ HOLD), **DARF NICHT** =
verboten, **SOLL** = Abweichung nur mit Freeze-Protokoll-Begründung.
UNGEFROREN markierte Werte sind vor dem ersten Freeze zu entscheiden,
nie stille Defaults.

Zweck: Der bisherige Inclusion-Export
(`chulane_decklist_inclusion_20261112.csv`, Slice EDHREC B3, Nenner
755 roh, Filter undokumentiert, nur Namen, kein Oracle-ID-Join) ist
provisorisch: JOINED-Zählung zulässig, ADMISSIBLE nicht (Pipeline
§5.2.5). Diese Spezifikation legt fest, was ein Neu-Export liefern
MUSS, damit OBSERVED → JOINED → ADMISSIBLE → CONTRIBUTING als
ausführbare, reproduzierbare Zählung existieren.

## 1. Export-Artefakte (genau diese, alles andere abgeleitet)

| # | Artefakt | Inhalt |
|---|---|---|
| E1 | `inclusion-export.jsonl` | 1 Zeile je (Karte × Kontext-Slice), kanonisch serialisiert (§4) |
| E2 | `universe-manifest.json` | Nenner-Definition und -Reproduktion (§3), Filter/Dedup, Cluster |
| E3 | `export-manifest.json` | Snapshot-Bindung, alle Hashes (§4), Zähler (§6), Gate-Ergebnis |
| E4 | `source-index.jsonl` | Vollständiger Quellen-Identitätsindex des Slices (alle beobachteten Identitäten inkl. NOT_IN_CANDIDATES), Voraussetzung für B0c |

B0-Artefakte (Ledger, Absence-Verification, B0-Manifest,
Quarantäne-Report) entstehen aus E1–E4 nach Ledger-Schema §0; sie
sind nicht Teil des Exports und fließen nie als Eingabe zurück.

## 2. Zeilenschema E1 (alle Felder Pflicht, `null` nur wo erlaubt)

| Feld | Typ | Regel |
|---|---|---|
| `schema_version` | const `ccer-inclusion-export/1.0.0` | |
| `source_id`, `snapshot_id` | wie Ledger §1 | ein Export = eine Quelle × ein Snapshot × ein Kontext; keine Poolung in einer Datei |
| `commander_oracle_id` | `oracle_id` | exakt ein Commander (bzw. dokumentiertes Paar); Namensangabe allein unzulässig |
| `bracket` | int 1–5 | plus `bracket_semantics`: `EDHREC_CLASSIFIED` / `AUTHOR_DECLARED` / `GUIDE` — Semantiken nie mischen |
| `card_oracle_id` | `oracle_id` oder `null` | **Primärschlüssel des Joins.** `null` nur, wenn die Quelle keine Oracle-ID hergibt; dann sind `source_name_raw` + Ledger-Pfad Pflicht und die Zeile ist bis zum Ledger-Eintrag nicht JOINED |
| `card_digest` | `sha256_ref` oder `null` | Facts-Digest aus der Registry; bei gesetzter `card_oracle_id` Pflicht, muss zum Registry-Snapshot passen (sonst Quarantäne `NOT_IN_REGISTRY`) |
| `source_card_id` | String oder `null` | opak, **keine Oracle-ID**; DARF NICHT als `card_oracle_id` gespeichert/gejoint/in Fingerprints verwendet werden |
| `source_name_raw`, `source_name_normalized`, `normalization_version` | String | Rohname immer mitführen, auch bei Oracle-ID-Zeilen (Widerspruch Name↔Registry ⇒ Quarantäne, Ledger §6.5 Schritt 1) |
| `face_layout` | Enum oder `null` | Layout/Gesicht der Zeile aus Registry; bei Vorderseiten-Zeilen Pflicht |
| `decks_with_card` | int ≥ 0 | Zähler `x`; explizite Nullzeilen sind erlaubt und erwünscht (`OBSERVED_ZERO_EXPLICIT`), Abwesenheit einer Zeile ist nie eine Null |
| `universe_decks` | int ≥ 1 | Nenner `N` des Slices, identisch zu E2; zeilenweiser `card_universe_decks` (`N_i ≤ N`) zusätzlich, wenn Eligibility-Fenster abweicht (§5) |
| `window_start`, `window_end` | Datum (ISO) | Erhebungsfenster des Universums; ohne Fenster kein negatives U |
| `eligibility` | Objekt | `legal`, `color_identity_compatible`, `released_before_window`, `not_commander_duplicate`: Boolean oder `null` (= unentscheidbar), plus `evidence_ref` (Registry-Eintrag + Hash) |

Verboten in E1: Preise, Besitz, Simulationsergebnisse,
personenbezogene Daten, Scores/Δ/U-Werte (Export ist Evidenz, keine
Rechnung), Fuzzy-Treffer, „wahrscheinlichste" Oracle-ID.

**Oracle-ID-Herkunft.** `card_oracle_id` MUSS aus einem belegten
Crosswalk (Quellen-ID/Name → Oracle-ID, Registry-Version, Beleg-Hash)
oder direkt aus der Quelle stammen; die Herkunft steht je Zeile in
`oracle_id_provenance`: `SOURCE_NATIVE` / `CROSSWALK_VERIFIED` /
`LEDGER_RESOLVED` / `null`. Ein Export, der Oracle-IDs per
Namens-Heuristik ohne Ledger erzeugt, ist kein Neu-Export im Sinne
dieser Spezifikation, sondern ein B0-Lauf ohne Artefakte — HOLD.

## 3. Nenner (E2): Definition, Filter, Dedup, Cluster

E2 MUSS den Nenner reproduzierbar machen, nicht nur behaupten:

1. **Universum:** Commander (Oracle-ID), Bracket + Semantik,
   Snapshot-Datum, Fenster, Einschluss-/Ausschlussfilter als
   ausführbare Regel (Code-/Regel-Referenz + Hash), nicht als Prosa.
   Jeder Filterschritt mit Zähler vorher/nachher (Wasserfall), sodass
   z. B. 764 (Korpus) → 755 (Export) schrittweise nachvollziehbar
   wäre; ein unerklärter Sprung ist HOLD.
2. **Dedup:** kanonischer Oracle-ID-Fingerprint je Deck (volle 64
   Hex, sortierte Oracle-ID-Multimenge inkl. Commander-Slot-Regel,
   Regelversion + Hash). Exakte Duplikate zählen einmal; Anzahl
   entfernter Duplikate im Wasserfall.
3. **Cluster:** Near-Dupes (Jaccard ≥ 0,95, Schwelle UNGEFROREN) und
   Konzentration (Autor/Pilot, nur aggregiert, keine Personendaten)
   als Clustergrößen-Verteilung; daraus `effective_n =
   (Σ w_c)² / Σ w_c²` (Pipeline §5.2). Sind Dedup oder Cluster
   unbekannt, ist `effective_n = null` — nie `N`. Roh-`N`,
   deduptes `N` und `effective_n` stehen alle drei in E2/E3.
4. **Zähler-Nenner-Bindung:** `decks_with_card` und `universe_decks`
   stammen aus demselben Universum; ein Export DARF NICHT Zähler aus
   einem und Nenner aus einem anderen Snapshot kombinieren
   (755 ≠ 763 ≠ 764, Lane 2).
5. **Vollständigkeit:** `lists_complete: true/false` mit Beleg
   (keine Kategorie-Kappung, kein Inclusion-Floor). `false` ⇒
   Signal-Charakter: OBSERVED/JOINED diagnostisch, nie
   JOINED_ZERO_VERIFIED, nie negatives U, nicht ADMISSIBLE für
   Primär-U (Pipeline §5.3/§6.3).

## 4. Snapshot-Hash und Reproduzierbarkeit

- Kanonische Serialisierung wie Ledger §5.1 (UTF-8, NFC, sortierte
  Schlüssel, keine Floats für Zähler, LF-Zeilenenden, Zeilen sortiert
  nach (`card_oracle_id`, `source_card_id`, `source_name_raw`)).
- `export_hash = sha256:` über die kanonischen E1-Bytes;
  `universe_hash` über E2 ohne Hash-Felder; `source_index_hash`
  über E4; `snapshot_hash = sha256:` über das Tupel
  (`source_id`, `snapshot_id`, `export_hash`, `universe_hash`,
  `source_index_hash`, `registry_hash`, `candidate_set_hash`,
  `config_hash`) in dieser Reihenfolge, LF-getrennt.
- E3 führt alle Eingabe-Hashes (Registry, Kandidatenmenge, Config,
  Filter-Regel, Dedup-Regel) plus Erzeuger-Version (Code-Commit).
  Keine Wall-Clock als Pflichtfeld; Snapshot-Datum ist ein
  Datenfeld, kein Hash-Bestandteil außer über `snapshot_id`.
- Reproduktionslauf aus (E1–E4, Registry-Hash, Ledger-Version) MUSS
  bitgleiche JOINED-Menge und gleiche vier Zähler (§6) erzeugen;
  Abweichung = Reproduktionsfehler, HOLD (Pipeline §3.2, §11.12).
- CAS-Bindung: Ein Score-Lauf referenziert `snapshot_hash`; ändert
  sich ein Hash, ist es ein neuer Snapshot, nie ein Edit
  (Datenvertrag §10.2).

## 5. Eligibility / Release-Zeit (je Karte, vor jeder Rechnung)

Für negatives U und für `N_i` MUSS je Kandidatenkarte aus dem
Registry-Snapshot belegt sein (Pipeline §5.1, §6.3):

1. Erscheinungsdatum < Fensterbeginn, sonst `N_i` = Decks ab
   Erscheinung (aus E2 ableitbar) oder Karte nicht ADMISSIBLE für
   negatives U; positives U nur mit `N_i = N` + Kennzeichnung, wenn
   vor Fensterbeginn existent.
2. Legalität im Fenster (inkl. Bannings mit Datum), Farbidentität ⊆
   Commander, kein Commander-Slot-Duplikat (Commander selbst ist
   NOT_IN_CANDIDATES bzw. `not_commander_duplicate = false`, nie
   JOINED_ZERO).
3. Unentscheidbar (`null`) ⇒ Quarantäne `INELIGIBLE_AMBIGUOUS` für
   den Negativ-Pfad; bewiesen nicht wählbar (`false`) ⇒ UNKNOWN mit
   Vermerk, kein Negativbefund, keine Quarantäne (Ledger §8).

## 6. Die vier Zähler als ausführbare Definition

Je Kontext (Commander × Bracket × Strategie × Tisch-Referenz ×
Snapshot), immer als Zähler/Nenner gegen Kandidatenmenge **und**
gegen Vorgängerzustand; eine einzelne „U-OK"-Zahl ist verboten
(Pipeline §2/§10). Monotonie:
CONTRIBUTING ⊆ ADMISSIBLE ⊆ JOINED ⊆ (OBSERVED ∪
JOINED_ZERO_VERIFIED). Quarantäne zählt in keinem der vier Zähler,
bleibt aber im Kandidaten-Nenner und wird je Grundcode gezählt.

| Zähler | Ausführbare Bedingung (alle Punkte, fail-closed) |
|---|---|
| **OBSERVED** | E1-Zeile existiert: `OBSERVED_POSITIVE` (`decks_with_card ≥ 1`) oder `OBSERVED_ZERO_EXPLICIT` (`= 0`, explizite Nullzeile aus vollständigen Listen). Bloße Abwesenheit ist nicht OBSERVED. Gezählt werden Zeilen **und** distinkte Quellenidentitäten getrennt. |
| **JOINED** | Ledger-Eintrag ordnet die Zeile eindeutig genau einer Kandidaten-Oracle-ID zu (`EXACT_ORACLE` / `EXACT_FULL_NAME_UNIQUE` / `FRONT_FACE_UNIQUE` / `CROSSWALK_VERIFIED` / `MANUAL_ADJUDICATED`), nicht quarantäniert; **oder** `JOINED_ZERO_VERIFIED` per B0c (E4 vollständig + `lists_complete` + Eligibility alle `true` + kein Face-Hiding-Risiko, Ledger §8). `JOINED_NOT_IN_CANDIDATES` getrennt zählen. |
| **ADMISSIBLE** | JOINED **und**: Nenner dokumentiert/reproduzierbar (§3), `effective_n ≥ 100`, Kontextfaktor > 0 (aus Fit-Feldern abgeleitet, Pipeline §8), Rollenprior `p0` eingefroren mit Provenienz (Pipeline §7), Lineage eindeutig (eine Familie, ein Signal), Eligibility belegt (§5), Snapshot nicht provisorisch (Filter/Dedup dokumentiert, Oracle-ID-Join oder Ledger vollständig). U ist berechenbar — auch als gemessene 0. |
| **CONTRIBUTING** | ADMISSIBLE **und** signierter U-Rohwert ≠ 0 vor Rundung (Beta-Binomial κ = 50: positiv L95 > p0; negativ U95 < p0 **und** Auswahlmöglichkeit bewiesen, Pipeline §6.3), nach Kontext-/Reliability-Skalierung ≠ 0. `CONTRIBUTING_POS` / `CONTRIBUTING_NEG` getrennt; U-CONTRIBUTING und Δ ≠ 0 getrennt berichten. |

Zählgleichungen (Validierung, sonst HOLD; Ledger §9):
`observed_rows_raw = observed_rows_deduped + duplicate_rows`;
`observed_rows_deduped = joined_candidate_rows +
joined_not_in_candidates_rows + quarantined_rows`;
`candidates = joined_candidate_oracles + joined_zero_verified +
absence_unknown + absence_quarantined +
candidates_only_quarantined_observed`;
`admissible ≤ joined`, `contributing_pos + contributing_neg ≤
admissible`. Übergangsverluste je Grund (JOINED→ADMISSIBLE,
ADMISSIBLE→CONTRIBUTING) sind Pflichtausweis.

**Erwartungswerte Chulane B3** (alter Export, nur
Reproduktionsanker, keine Zielwerte für den Neu-Export):
Kandidaten 6.329; OBSERVED 5.352 distinkt; JOINED exakt 5.188,
R3-Erwartung 5.341/5.339 (Crosswalk-Datei §5–§6);
NOT_IN_CANDIDATES 8; ADMISSIBLE/CONTRIBUTING unter dieser
Spezifikation **UNKNOWN** bis Neu-Export + B0 (Altwerte 4.160
Null-Rohwerte / 1.028 Δ ≠ 0 sind positive-only-Altstand, nie als
CONTRIBUTING zitieren). Ein Neu-Export mit anderem Fenster/Filter
wird andere Zahlen liefern; das ist kein Fehler, solange E2 den
Unterschied schrittweise erklärt.

## 7. Gates vor erster ADMISSIBLE-Zahl (Reihenfolge normativ)

1. **B0a** Registry- + Kandidaten-Freeze (Hashes in E3).
2. **B0b** Ledger über 100 % der OBSERVED-Identitäten; Quarantäne-
   Rate unter eingefrorener Schwelle (Vorschlag Ledger §7.4:
   > 2 % OBSERVED oder > 1 % Kandidaten ⇒ HOLD, UNGEFROREN).
3. **B0c** Abwesenheitsprüfung nur bei `lists_complete` + E4.
4. **B1** Nenner-Qualifikation: `effective_n ≥ 100`, eine
   Evidenz-Familie, Primärquelle benannt; Signal-Listen nie Primär-U.
5. **B2/B3** Prior + Schätzung erst danach; Sensitivität (κ, p0,
   Skala) als Parametervariation derselben Funktion.

Ein Gate-Fehler stoppt die Stufe (HOLD); er wird nicht durch
Schwellenänderung, Poolung, Normalisierungs-Trick oder
Nenner-Wechsel geheilt.

## 8. Negativtests (mindestens, synthetisch; Ausführung NOT_RUN)

1. Zeile mit `source_card_id` als `card_oracle_id` ⇒ Ablehnung.
2. Oracle-ID nicht in Registry / Digest-Mismatch ⇒ Quarantäne.
3. Vorderseiten-Zeile ohne Registry-Eindeutigkeit oder mit
   nicht erlaubtem Layout ⇒ `FACE_AMBIGUITY`, kein Join.
4. Whole-and-Face-Name (z. B. Rampant Growth) ohne Crosswalk ⇒
   Quarantäne, auch bei exaktem Vollnamen-Treffer.
5. Zwei Gesichter als Aggregate ohne deckgenaue Distinct-Zählung ⇒
   `DUPLICATE_ORACLE_AGGREGATE`, keine Summe/kein Maximum.
6. `lists_complete = false` + Abwesenheit ⇒ UNKNOWN, nie
   JOINED_ZERO_VERIFIED, nie negatives U.
7. Undokumentierter Filter / Wasserfall-Lücke / `effective_n = null`
   oder `< 100` ⇒ nicht ADMISSIBLE.
8. Release nach Fensterbeginn ohne `N_i` ⇒ kein negatives U.
9. Poolung B3+B4 oder EDHREC+Archidekt zur `effective_n`-Erzeugung
   ⇒ Ablehnung.
10. Gleicher `snapshot_hash` ⇒ gleiche vier Zähler; geänderter Hash
    bei gleichen Zählern wird als neuer Snapshot ausgewiesen.

## 9. Offene Freeze-Punkte

Layout-Allowlist (Ledger §6.3), Quarantäne-Schwelle (§7.2),
Near-Dupe-Schwelle (§3.3), `p0`-Schrumpfung/Rollen-Mindestbesetzung
(Pipeline §7.3), Reliability-Zuordnung (Pipeline §8),
Whole-and-Face-Liste aus Registry-Index ableiten (Crosswalk-Datei
§5), EDHREC-Quellenkonvention Vorderseite=ganze Karte belegen,
5.287-Zahl klären oder zurückziehen. Bis zur Entscheidung gilt:
Export spezifiziert, nicht ausgeführt — **NOT_RUN**; keine
ADMISSIBLE-/CONTRIBUTING-Zahl für Chulane behauptet.

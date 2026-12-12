# CCER/Deck-Fit Phase B — B0 Mapping-Ledger Schema + Quarantäne-Codes

Stand: 2026-12-12. Implementierbare Spezifikation zur U-Pipeline final
(`phase-b-u-pipeline-final.md`, im Folgenden „Pipeline“ §2–§4, §6.3,
§9–§11). Kein Push, keine Produktion, keine Scorekorrektur, keine
personenbezogenen Daten, kein ausgeführter B0-Lauf (NOT_RUN). Dieses
Dokument legt Formate, Validierung und das deterministische
Entscheidungsverfahren fest; es ändert keine Festlegung der Pipeline.
Wo die Pipeline einen Wert offen lässt (Schwellen, Layout-Allowlist),
steht hier ein als **UNGEFROREN** markierter Vorschlag, der vor dem
ersten Freeze zu entscheiden ist — nie ein stiller Default.

Normative Sprache: **MUSS** = Gate-Bedingung (Verletzung ⇒ HOLD/
Ablehnung), **DARF NICHT** = verboten, **SOLL** = Abweichung nur mit
protokollierter Begründung im Freeze-Protokoll.

## 0. Artefakte und Abgrenzung

B0 produziert genau vier Artefakte je (Quelle × Snapshot × Kontext).
Alles andere ist abgeleitet und darf nicht als Eingabe zurückfließen.

| # | Artefakt | Format | Inhalt |
|---|---|---|---|
| A1 | `mapping-ledger.jsonl` | JSON Lines, 1 Eintrag/Zeile, kanonisch (§5) | Ein Eintrag je **Quellenidentität** (§2), unveränderlich, versioniert |
| A2 | `absence-verification.jsonl` | JSON Lines | Ein Eintrag je Kandidatenkarte ohne OBSERVED-Zeile (B0c, §8); getrennt vom Ledger, damit die `match_method`-Enum der Pipeline §3.2 unverändert bleibt |
| A3 | `b0-manifest.json` | JSON-Objekt | Eingabe-Hashes, Zähler (§9), Gate-Ergebnis, Ledger-Hash |
| A4 | `b0-quarantine-report.json` | JSON-Objekt | Quarantäne-Zähler je Grundcode + Raten (§7.4), rein abgeleitet aus A1/A2 |

Eingaben (alle eingefroren, Hash im Manifest):

| Eingabe | Pflichtfelder (Minimum) |
|---|---|
| Kandidatenmenge | `candidate_set_id`, Liste `card_oracle_id` (UUID) + `card_digest` (`sha256:…`) + Layout/Faces je Karte, `candidate_set_hash` |
| Inclusion-Export | `source_id`, `snapshot_id`, `export_hash`, Datum, Filter-/Dedup-Dokumentation (Referenz + Hash), Zeilen mit Rohname und/oder `source_card_id`, `decks_with_card` |
| Oracle-Registry-Snapshot | `registry_version`, `registry_hash`, je Oracle-ID: Vollname, Faces (Name, Index), Layout, Legalität, Erscheinungsdatum, Farbidentität |
| Crosswalk (optional) | Einträge (`source_id`, `source_card_id`, `card_oracle_id`, `registry_version`, Beleg-Referenz + Hash); ohne Crosswalk kein `CROSSWALK_VERIFIED` |
| B0-Config | Normalisierungsversion, Schwellen (§7.4), Layout-Allowlist (§6.3), `requires_crosswalk_names` (§6.4), `config_hash` |

Ohne Registry-Snapshot ist kein Join über den exakten Vollnamen
hinaus zulässig (Pipeline §3); ohne dokumentierten Export-Filter ist
JOINED-Zählung zulässig, ADMISSIBLE nicht (Pipeline §5.2.5) — das
Ledger selbst bleibt in beiden Fällen Pflicht.

**Identität vs. Beobachtung.** Das Ledger mappt *Identitäten*, es
speichert keine Zähler. `decks_with_card` lebt in der
Quellenbeobachtung (Export-Zeile) und wird über `source_row_id` mit
dem Ledger verknüpft. Begründung: Ein Identitäts-Mapping darf sich
nicht ändern, weil ein Zähler korrigiert wird; umgekehrt darf ein
Zähler nie eine Identität beweisen. Die Aggregation mehrerer Zeilen
auf eine Oracle-ID (Pipeline §3.1.5) ist ein eigener Schritt (§6.6),
dessen Ergebnis als `aggregation`-Block im Manifest steht, nicht als
Ledger-Edit.

## 1. Primitive Typen und Formate

| Typ | Format | Regel |
|---|---|---|
| `oracle_id` | UUID, kleingeschrieben, mit Bindestrichen | MUSS in Registry bzw. Kandidatenmenge existieren (je Feld, §3) |
| `sha256_ref` | `sha256:` + 64 Hex-Zeichen, klein | Hash über kanonische Serialisierung (§5) |
| `source_id` | `^[a-z0-9][a-z0-9_-]{1,63}$` | Registry-Code der Quelle, keine Zugangsdaten, keine URL mit Credentials |
| `snapshot_id` | `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$` | Eindeutig je `source_id` |
| `source_card_id` | String, 1–256 Zeichen, opak | **Keine Oracle-ID** (Pipeline §3.1.1). DARF NICHT als `card_oracle_id` gespeichert, gejoint oder in Fingerprints verwendet werden; einziger erlaubter Gebrauch: Ledger-Schlüssel Quellenseite + Crosswalk-Lookup |
| `version` | `^[a-z][a-z0-9-]*/[0-9]+\.[0-9]+\.[0-9]+$`, z. B. `b0-ledger/1.0.0`, `norm/1.0.0` | Major-Wechsel = inkompatibles Schema, alte Version bleibt lesbar |
| `timestamp` | ISO-8601 UTC, Sekunden, `Z` | Nur aus Freeze-/Config-Kontext, nie Wall-Clock in gehashte Inhalte (§5.3) |
| `count` | Integer ≥ 0 | Keine Floats in Ledger/Manifest-Zählern |

**Adapter-Ablehnung `E_SOURCE_ID_AS_ORACLE`:** Bietet ein Export ein
Feld als Oracle-ID an, dessen Werte aus `source_card_id` stammen
oder das nicht als explizites Oracle-ID-Feld der Quelle dokumentiert
ist, MUSS der Adapter den Lauf mit diesem Fehler ablehnen (HOLD,
kein Ledger-Eintrag mit Join). Das ist Pipeline-Negativtest 4. Ein
`source_card_id`, der zufällig wie eine UUID aussieht, ist dagegen
zulässig, solange er nur als opaker Schlüssel dient; er wird nie
gegen die Registry gejoint.

## 2. Quellenidentität und Zeilen

Eine **Quellenidentität** ist die Einheit des Ledgers:

```
source_identity_key =
  "id:"   + source_card_id                      falls source_card_id vorhanden
  "name:" + source_name_normalized + "|" + sha256(source_name_raw)[0:16]
                                                  sonst (Name ist der einzige Schlüssel)
```

- Mehrere Export-Zeilen mit gleicher Quellenidentität teilen sich
  **einen** Ledger-Eintrag; die Zeilen selbst bleiben als
  Beobachtungen bestehen (`source_row_id = sha256(export_hash |
  ordinal | kanonische Rohzeile)`, `ordinal` = 0-basierte Position
  im Export, wird mitgespeichert).
- Nachweislich identische Duplikatzeilen (gleiche Quellenidentität,
  gleicher `decks_with_card`, gleicher Rohname) zählen einmal
  (Pipeline §3.1.5); jede weitere wird als `duplicate_of` auf die
  erste `source_row_id` protokolliert, nicht gelöscht.
- Gleiche Quellenidentität mit **widersprüchlichen** Zählern ist kein
  Duplikat, sondern fail-closed Quarantäne
  `DUPLICATE_ORACLE_AGGREGATE` mit Detail
  `CONFLICTING_AGGREGATE_COUNTS` (§7.2) — die geschlossene Codeliste
  der Pipeline §4 wird dafür nicht erweitert.
- Eine Zeile ohne Rohname **und** ohne `source_card_id` ist kein
  Ledger-Fall, sondern ein Export-Defekt: Adapter-Ablehnung
  `E_ROW_WITHOUT_IDENTITY`, HOLD.

## 3. Ledger-Eintrag: Feldschema

Ein Eintrag je Quellenidentität. „Pflicht“ = Feld vorhanden;
`null` nur, wo ausdrücklich erlaubt.

| Feld | Typ | Pflicht | Null erlaubt | Constraint |
|---|---|---|---|---|
| `schema_version` | const `b0-ledger/1.0.0` | ja | nein | |
| `entry_id` | `sha256_ref` | ja | nein | = Hash über alle Felder außer `entry_id`/`entry_hash` (§5.2); deterministisch, kein Zufall |
| `ledger_version` | `version` | ja | nein | Version des Ledger-Laufs, z. B. `ledger/1.0.0` |
| `supersedes_entry_id` | `sha256_ref` | ja | ja | Nur bei Korrektur/Freigabe (§7.5); Ziel MUSS existieren und dieselbe Quellenidentität haben |
| `source_id` | `source_id` | ja | nein | |
| `snapshot_id` | `snapshot_id` | ja | nein | |
| `export_hash` | `sha256_ref` | ja | nein | Bindet den Eintrag an den Export-Stand |
| `source_identity_key` | String (§2) | ja | nein | Eindeutig je (`source_id`, `snapshot_id`, aktive Version, §7.5) |
| `source_card_id` | String | ja | ja | Opak (§1); `null` nur bei reinen Namenszeilen |
| `source_name_raw` | String | ja | ja | Verbatim aus Export, kein Trim; `null` nur bei reinen ID-Zeilen |
| `source_name_normalized` | String | ja | ja | Ergebnis von §4; `null` gdw. `source_name_raw` null |
| `normalization_version` | `version` | ja | nein | Auch bei `null`-Namen gesetzt (Lauf-Kontext) |
| `outcome` | Enum §3.1 | ja | nein | |
| `match_method` | Enum §3.2 | ja | nein | `QUARANTINE` gdw. `outcome = QUARANTINED` |
| `attempted_match_method` | Enum §3.2 | ja | ja | Nur bei Quarantäne nach vorläufigem Join (§6.5.9 Wählbarkeit, §6.6 Aggregation): Methode vor dem Fail-Closed; sonst `null` |
| `card_oracle_id` | `oracle_id` | ja | ja | `null` gdw. `outcome = QUARANTINED`; sonst MUSS in Registry existieren |
| `candidate_membership` | Boolean | ja | ja | `true`/`false` bei Join; `null` bei Quarantäne (unentscheidbar, nicht `false`) |
| `face_layout` | String | ja | ja | Registry-Layout verbatim; `null` bei Quarantäne ohne Layout-Beleg |
| `face_index` | Integer ≥ 0 | ja | ja | Gesicht, auf das sich der Join bezieht; `null` bei Vollnamen-/Oracle-Join ohne Gesichtswahl |
| `face_name_normalized` | String | ja | ja | Nur bei `FRONT_FACE_UNIQUE`/`FACE_AMBIGUITY`-Beleg gesetzt |
| `registry_version` | `version` | ja | nein | Belegstand der Auflösung |
| `registry_hash` | `sha256_ref` | ja | nein | |
| `candidate_set_hash` | `sha256_ref` | ja | nein | Stand der Kandidatenmenge für `candidate_membership` |
| `evidence_ref` | Objekt §3.3 | ja | ja | Pflicht bei jedem Join und bei `MANUAL_ADJUDICATED`/`CROSSWALK_VERIFIED`; bei Quarantäne Pflicht, sobald ein Beleg existiert (z. B. kollidierende Registry-Einträge), sonst `null` mit `quarantine_detail` als Begründung |
| `quarantine_reason` | Enum §7.1 | ja | ja | Primärgrund; gesetzt gdw. `outcome = QUARANTINED` |
| `quarantine_reasons` | Array Enum §7.1 | ja | nein | Alle zutreffenden Gründe, sortiert nach Präzedenz (§7.3), ohne Duplikate; leer gdw. kein Quarantäne-Fall; `quarantine_reason` = erstes Element |
| `quarantine_detail` | Enum §7.2 | ja | ja | Nur bei Quarantäne; Diagnostik, nie Zählschlüssel |
| `adjudication` | Objekt §3.4 | ja | ja | Pflicht gdw. `match_method = MANUAL_ADJUDICATED`, sonst `null` |
| `source_row_ids` | Array `sha256_ref` | ja | nein | Alle Beobachtungszeilen dieser Identität, sortiert; ≥ 1 Element |
| `entry_hash` | `sha256_ref` | ja | nein | = `entry_id` (gleicher Hash, zwei Namen für Lesbarkeit in Manifest/Referenzen); MUSS übereinstimmen |

### 3.1 `outcome`

| Wert | Bedeutung | Zählung (Pipeline §2) |
|---|---|---|
| `JOINED_CANDIDATE` | Eindeutig genau einer Kandidaten-Oracle-ID zugeordnet | JOINED (positiv bzw. explizit-null, je Beobachtung) |
| `JOINED_NOT_IN_CANDIDATES` | Eindeutig zugeordnet, aber keine Kandidatenkarte | `OBSERVED_NOT_IN_CANDIDATES`; kein JOINED, keine Quarantäne (Pipeline §3.1.6) |
| `QUARANTINED` | Nicht eindeutig/entscheidbar | Kein Zustand; Zählung mit Grundcode; bleibt im Kandidaten-Nenner, soweit zuordenbar (§7.4) |

`JOINED_ZERO_VERIFIED` ist **kein** Ledger-Outcome: Es entsteht aus
Abwesenheit, nicht aus einer Quellenidentität, und lebt in A2 (§8).

### 3.2 `match_method` (geschlossen, Pipeline §3.2)

`EXACT_ORACLE` · `EXACT_FULL_NAME_UNIQUE` · `FRONT_FACE_UNIQUE` ·
`CROSSWALK_VERIFIED` · `MANUAL_ADJUDICATED` · `QUARANTINE`

- `EXACT_ORACLE` nur, wenn die Quelle ein **explizit als Oracle-ID
  dokumentiertes** Feld liefert (nicht `source_card_id`), der Wert
  in der Registry existiert und der mitgelieferte Name (falls
  vorhanden) zum Registry-Vollnamen oder einem Gesicht passt.
  Namenskonflikt ⇒ Quarantäne `AMBIGUOUS_NAME` /
  Detail `ORACLE_NAME_CONFLICT`, nie stiller Oracle-Sieg.
- `FRONT_FACE_UNIQUE` wird **nicht** als exakter Join gezählt
  (Pipeline §3.1.3); Berichte weisen ihn getrennt aus. So bleiben
  die 5.188 exakten Chulane-Joins und die 156 DFC-Fälle getrennte
  Zahlen, bis jeder DFC-Fall einzeln belegt ist.
- Erweiterungen nur per Schema-Major-Version.

### 3.3 `evidence_ref`

```json
{ "kind": "REGISTRY_ENTRY | CROSSWALK_ENTRY | ADJUDICATION_RECORD | REGISTRY_COLLISION_SET",
  "ref":  "string, stabiler Bezeichner innerhalb der Eingabe",
  "sha256": "sha256:…" }
```

`sha256` ist der Hash des Belegobjekts in kanonischer Form (§5.1),
damit ein Belegwechsel erkennbar ist, ohne den Beleg ins Ledger zu
kopieren. Keine URLs mit Credentials, keine personenbezogenen Daten.

### 3.4 `adjudication` (nur `MANUAL_ADJUDICATED`)

```json
{ "decided_by_role": "string (Rollen-ID, kein Klarname)",
  "second_review_by_role": "string, != decided_by_role",
  "decided_at": "timestamp",
  "rationale_code": "REGISTRY_GAP_RESOLVED | SOURCE_CONVENTION_DOCUMENTED | CROSSWALK_SUPERSEDED",
  "evidence_ref": { "...": "wie §3.3, Pflicht" } }
```

Vier-Augen-Prinzip ist Schema-Constraint, nicht Konvention:
`second_review_by_role` MUSS vorhanden und verschieden sein
(Pipeline §3.2 Akzeptanz). Manuelle Adjudikation DARF NICHT
`DUPLICATE_ORACLE_AGGREGATE` ohne deckgenaue Distinct-Zählung und
DARF NICHT Wählbarkeit (§7.1 `INELIGIBLE_AMBIGUOUS`) ohne
Registry-Beleg aufheben.

## 4. Normalisierung `norm/1.0.0` (deterministisch, versioniert)

Angewandt auf Rohname und — identisch — auf alle Registry-Namen
(Vollnamen und Gesichter), damit beide Seiten denselben Schlüsselraum
haben. Reihenfolge ist normativ:

1. Unicode-NFC.
2. Apostroph-Varianten (U+2019, U+02BC, U+0060) → U+0027 (`'`).
3. Bindestrich-Varianten (U+2010–U+2015, U+2212) → U+002D (`-`).
4. Whitespace: jede Folge von Unicode-Whitespace (inkl. U+00A0) →
   ein U+0020; führender/abschließender Whitespace entfernt.
5. Casefold (Unicode, locale-unabhängig).
6. Gesichts-Trenner: ` // ` bleibt als Trenner erhalten; normalisiert
   wird je Teil, dann mit ` // ` verbunden. Ein einzelnes `/` ist
   kein Trenner und bleibt Teil des Namens.

Explizit **nicht** normalisiert: Diakritika (bleiben erhalten,
Pipeline §3.1.2), sonstige Interpunktion (Komma, Punkt, Doppelpunkt
bleiben), Wortreihenfolge, Artikel. Jede Lockerung wäre eine neue
Normalisierungsversion und muss die Kollisionsprüfung (§6.2) neu
bestehen. Beispiel: `Fire // Ice` → `fire // ice`;
`Lim-Dûl’s Vault` → `lim-dûl's vault` (Diakritikum bleibt).

## 5. Kanonische Serialisierung und Hashes

### 5.1 Kanonisches JSON

UTF-8, NFC, Objektschlüssel lexikografisch sortiert, keine
Whitespace-Trenner außer `,`/`:` ohne Leerzeichen, Strings minimal
escaped (nur `"`, `\`, Steuerzeichen als `\u00XX`), Integer dezimal
ohne Exponent, `null`/`true`/`false` literal, Arrays in der im
Schema festgelegten Reihenfolge (sortiert, wo angegeben). Floats
kommen in A1–A4 nicht vor; ein Float im Input ist ein Schemafehler.

### 5.2 Hashes

- `entry_id = entry_hash = sha256(kanonisches JSON des Eintrags ohne
  entry_id und entry_hash)`, als `sha256_ref` geschrieben.
- `ledger_hash = sha256(Konkatenation der entry_hash-Werte aller
  aktiven Einträge (§7.5), lexikografisch sortiert, je mit `\n`
  abgeschlossen)`. Inaktive (superseded) Einträge gehen nicht ein,
  bleiben aber in der Datei lesbar.
- `candidate_set_hash`, `export_hash`, `registry_hash`,
  `config_hash` analog über die kanonische Form der jeweiligen
  Eingabe; das Manifest (§9) führt alle vier plus `ledger_hash`.

### 5.3 Reproduzierbarkeit

Gleiches Tupel (`export_hash`, `registry_hash`,
`candidate_set_hash`, `config_hash`, `ledger_version`) MUSS eine
bitgleiche aktive JOINED-Menge und denselben `ledger_hash` erzeugen
(Pipeline §3.2, Negativtest 12). Deshalb: keine Wall-Clock, kein
Zufall, keine HashMap-Iterationsreihenfolge in gehashten Inhalten;
`decided_at` in Adjudikationen ist Eingabe, kein Laufzeitwert.

## 6. Entscheidungsverfahren B0b (deterministisch, fail-closed)

Pro Quellenidentität genau ein Durchlauf; erster zutreffender Schritt
entscheidet, spätere Schritte werden nur noch für
`quarantine_reasons` (alle Gründe, §7.3) ausgewertet.

### 6.1 Registry-Index (einmal je Lauf)

Aus dem Registry-Snapshot werden gebaut:

- `by_oracle`: `oracle_id → {full_name_norm, layout, faces[], legal, released, color_identity}`
- `by_full_name`: `full_name_norm → Menge(oracle_id)`
- `by_face_name`: `face_name_norm → Menge(oracle_id, face_index, layout)`
- `by_any_name`: Vereinigung beider Namensräume (für
  Ganzkarte-vs.-Hälfte-Erkennung)

### 6.2 Kollisionsprüfung vor jedem Join

Bildet die Normalisierung (§4) zwei verschiedene Oracle-IDs auf
denselben Vollnamen-Schlüssel ab (`by_full_name` mit > 1 Element),
ist das entweder echte Namensmehrdeutigkeit oder
Normalisierungskollision. Unterscheidung: Sind die Roh-Vollnamen in
der Registry bereits identisch ⇒ `AMBIGUOUS_NAME`; werden sie erst
durch §4 gleich ⇒ `NORMALIZATION_COLLISION`. Betroffene Zeilen gehen
in Quarantäne (alle, Pipeline §3.1.2), kein „erster Treffer gewinnt“.

### 6.3 Layout-Allowlist für `FRONT_FACE_UNIQUE` (UNGEFROREN)

Ein Vorderseiten-Name joint nur bei eindeutigem Gesichtstreffer
**und** erlaubtem Layout (Pipeline §3.1.3). Vorschlag, vor Freeze zu
entscheiden:

| Layout | Front-Join | Bedingung |
|---|---|---|
| `transform`, `modal_dfc` | erlaubt | Gesicht eindeutig in `by_face_name` |
| `adventure`, `split` | nur mit Beleg | Quellenkonvention „Zeile bezeichnet ganze Karte“ dokumentiert (Adjudikation mit `rationale_code = SOURCE_CONVENTION_DOCUMENTED` oder Crosswalk-Eintrag), sonst `FACE_AMBIGUITY` |
| `meld` | verboten | Komponente ≠ Ergebnis; nur Vollname/Oracle/Crosswalk |
| alle übrigen / unbekannt | verboten | `FACE_AMBIGUITY`, bis Allowlist per Config-Version erweitert wird |

Begründung: Bei Split/Adventure bezeichnet ein Halbname in
Decklisten je nach Quelle die ganze Karte oder nur die Hälfte; ohne
Konventionsbeleg würde ein Join Identität behaupten, die die Quelle
nicht hergibt.

### 6.4 Bekannte Mehrdeutigkeiten (`requires_crosswalk_names`)

Die Pipeline (§3.1.4) nennt Brainstorm, Rampant Growth und Swords to
Plowshares als Kartenhälften-/Namensmehrdeutigkeiten. Implementierung:
Config-Liste normalisierter Namen (Initialstand genau diese drei);
für sie sind automatische Methoden (`EXACT_FULL_NAME_UNIQUE`,
`FRONT_FACE_UNIQUE`) **verboten** — Join nur per
`CROSSWALK_VERIFIED` oder `MANUAL_ADJUDICATED` mit Beleg, sonst
Quarantäne `AMBIGUOUS_NAME` / Detail `REQUIRES_CROSSWALK`. Das gilt
auch, wenn der Registry-Index den Namen eindeutig zeigt: Die
Mehrdeutigkeit liegt in der Quellenkonvention, nicht nur in der
Registry. Listenänderungen nur per Config-Version mit Begründung im
Freeze-Protokoll.

### 6.5 Ablauf je Quellenidentität

```
1. Explizite Oracle-ID vorhanden?
   - nicht in Registry            -> QUARANTINE NOT_IN_REGISTRY / ORACLE_NOT_IN_REGISTRY
   - Name widerspricht Registry   -> QUARANTINE AMBIGUOUS_NAME / ORACLE_NAME_CONFLICT
   - sonst                        -> JOIN EXACT_ORACLE
2. Crosswalk-Eintrag für (source_id, source_card_id) mit
   registry_version == Lauf-Registry und gültigem Beleg-Hash?
   - ja, Oracle in Registry       -> JOIN CROSSWALK_VERIFIED
   - ja, Oracle nicht in Registry -> QUARANTINE NOT_IN_REGISTRY / CROSSWALK_TARGET_MISSING
   - Crosswalk mit anderer registry_version -> ignorieren (kein Join,
     kein Fehler), weiter mit 3; Protokoll im Manifest-Zähler
     crosswalk_stale_ignored
3. Nur source_card_id, kein Name, kein Crosswalk
                                  -> QUARANTINE SOURCE_ID_UNMAPPED
4. Name in requires_crosswalk_names (§6.4)
                                  -> QUARANTINE AMBIGUOUS_NAME / REQUIRES_CROSSWALK
5. Vollname-Treffer in by_full_name:
   - genau 1 Oracle, und Name ist nicht zugleich Gesicht einer
     anderen Oracle (by_any_name eindeutig)
                                  -> JOIN EXACT_FULL_NAME_UNIQUE
   - > 1 Oracle                   -> QUARANTINE AMBIGUOUS_NAME bzw.
                                     NORMALIZATION_COLLISION (§6.2)
   - 1 Oracle, aber Name auch Gesicht einer anderen Oracle
                                  -> QUARANTINE FACE_AMBIGUITY / WHOLE_AND_FACE
6. Kein Vollname-Treffer, Gesichtstreffer in by_face_name:
   - genau 1 (oracle, face), Layout erlaubt (§6.3)
                                  -> JOIN FRONT_FACE_UNIQUE
   - > 1 Treffer                  -> QUARANTINE FACE_AMBIGUITY / FACE_MULTIPLE_ORACLES
   - 1 Treffer, Layout nicht erlaubt
                                  -> QUARANTINE FACE_AMBIGUITY / LAYOUT_NOT_ALLOWED
7. Kein Treffer:
   - Name syntaktisch Kartenname, Registry-Lücke möglich
                                  -> QUARANTINE NOT_IN_REGISTRY / NAME_NOT_IN_REGISTRY
8. Nach jedem JOIN: candidate_membership aus Kandidatenmenge;
   false -> outcome JOINED_NOT_IN_CANDIDATES (kein Fehler).
9. Wählbarkeit (Legalität/Farbidentität/Erscheinung) unentscheidbar
   -> QUARANTINE INELIGIBLE_AMBIGUOUS (nur wenn die Karte sonst
   JOINED_CANDIDATE wäre; bei NOT_IN_CANDIDATES kein Quarantäne-Grund,
   sondern Vermerk im Manifest-Zähler).
```

Fuzzy-Matching, Edit-Distanz und „wahrscheinlichste“ Treffer sind
verboten (Pipeline §3.1.4) und kommen im Ablauf nicht vor. Schritt 7
ist bewusst Quarantäne statt „unbekannt“: Eine beobachtete Zeile
ohne Registry-Eintrag ist ein belegbarer Defekt des Snapshots, keine
Abwesenheit.

### 6.6 Aggregation auf Oracle-Ebene (zweiter Pass)

Nach §6.5 werden alle `JOINED_*`-Einträge je `card_oracle_id`
gruppiert:

- Genau eine Quellenidentität je Oracle-ID: fertig.
- Mehrere Identitäten (z. B. beide Gesichter als eigene Zeilen):
  Zusammenführung **nur** mit deckgenauer Distinct-Zählung
  (Pipeline §3.1.5). Liegen nur Aggregate vor und ist Überlappung
  möglich ⇒ alle beteiligten Einträge werden in einer neuen
  Ledger-Version (§7.5) zu `QUARANTINED` /
  `DUPLICATE_ORACLE_AGGREGATE` / Detail
  `MULTIPLE_AGGREGATES_ONE_ORACLE`, mit
  `attempted_match_method` = ursprüngliche Methode. Summe oder
  Maximum ist verboten.
- Identische Duplikate wurden bereits in §2 dedupliziert und lösen
  diesen Pass nicht aus.

## 7. Quarantäne-Codes

### 7.1 Geschlossene Liste (Pipeline §4, unverändert)

| Code | Präziser Auslöser (Prädikat) | Stufe | Freigabe nur durch |
|---|---|---|---|
| `AMBIGUOUS_NAME` | Normalisierter Name → > 1 Oracle-ID; oder Name in `requires_crosswalk_names` ohne Crosswalk; oder Oracle-ID/Name-Konflikt | B0b §6.5 | Crosswalk oder Adjudikation mit Beleg |
| `FACE_AMBIGUITY` | Gesicht → > 1 Oracle; oder Name zugleich Ganzkarte und Hälfte; oder Layout nicht in Allowlist | B0b §6.5 | Crosswalk/Adjudikation; Layout-Allowlist-Erweiterung per Config |
| `NORMALIZATION_COLLISION` | Zwei Registry-Rohnamen verschieden, nach §4 gleich (§6.2) | B0b §6.2 | Neue Normalisierungsversion ohne Kollision, oder Crosswalk je Zeile |
| `DUPLICATE_ORACLE_AGGREGATE` | Mehrere Aggregate auf eine Oracle-ID ohne deckgenaue Distinct-Zählung; oder widersprüchliche Zähler derselben Identität | B0b §6.6 / §2 | Deckgenaue Distinct-Zählung (neuer Export) oder korrigierter Export |
| `SOURCE_ID_UNMAPPED` | Nur `source_card_id`, kein Name, kein gültiger Crosswalk | B0b §6.5 | Crosswalk-Eintrag mit Beleg |
| `NOT_IN_REGISTRY` | Oracle-ID, Crosswalk-Ziel oder Name nicht im eingefrorenen Registry-Snapshot | B0b §6.5 | Neuer Registry-Snapshot (neue Version + Hash), dann Re-Run |
| `INELIGIBLE_AMBIGUOUS` | Wählbarkeit (Legalität/Farbidentität/Erscheinungsdatum) aus Registry nicht entscheidbar | B0b §6.5.9, B0c | Registry-Beleg; nie Adjudikation allein |

Wirkung aller Codes identisch und nicht verhandelbar: kein U, kein 0,
kein Beitrag, kein Zustand (Pipeline §2/§4); Zählung mit Grundcode;
Karte bleibt im Kandidaten-Nenner, soweit eine Kandidatenzuordnung
belegbar ist (§7.4). Quarantäne ist kein `MISSING` und kein
`INADMISSIBLE` — die Status-Abbildung der Pipeline §2 bleibt:
nicht JOINED ⇒ `MISSING` für U-Zwecke, aber mit Quarantäne-Grund
statt bloßer Abwesenheit berichtet.

### 7.2 Detail-Codes (geschlossen, nur Diagnostik)

`REQUIRES_CROSSWALK`, `ORACLE_NAME_CONFLICT`,
`WHOLE_AND_FACE`, `FACE_MULTIPLE_ORACLES`, `LAYOUT_NOT_ALLOWED`,
`MULTIPLE_AGGREGATES_ONE_ORACLE`, `CONFLICTING_AGGREGATE_COUNTS`,
`ORACLE_NOT_IN_REGISTRY`, `CROSSWALK_TARGET_MISSING`,
`NAME_NOT_IN_REGISTRY`, `ELIGIBILITY_FIELD_MISSING`,
`ELIGIBILITY_CONFLICT`.

Details werden nie gezählt und nie in Gates verwendet; gezählt wird
ausschließlich der Primärgrund. Neue Details nur per
Schema-Minor-Version, neue Primärcodes nur per Major-Version +
Pipeline-Änderung.

### 7.3 Präzedenz bei mehreren Gründen

`quarantine_reasons` enthält alle zutreffenden Gründe;
`quarantine_reason` (Zählschlüssel) ist der erste in dieser Ordnung:

```
NOT_IN_REGISTRY
> SOURCE_ID_UNMAPPED
> NORMALIZATION_COLLISION
> AMBIGUOUS_NAME
> FACE_AMBIGUITY
> DUPLICATE_ORACLE_AGGREGATE
> INELIGIBLE_AMBIGUOUS
```

Begründung: Fehlende Belegbasis (Registry/Crosswalk) schlägt
Mehrdeutigkeit, Mehrdeutigkeit schlägt Aggregation, Aggregation
schlägt Wählbarkeit — der Primärgrund nennt die früheste
Behebungspflicht. Die Ordnung ist Teil der Config (`config_hash`),
Änderung = neue Config-Version, weil sie Zähler verschiebt.

### 7.4 Raten und HOLD-Schwelle

```
quarantine_rate_observed   = deduplizierte OBSERVED-Zeilen
                             quarantänierter Quellenidentitäten
                             / deduplizierte OBSERVED-Zeilen gesamt
quarantine_rate_candidates = Kandidaten, deren einzige Beobachtung
                             quarantäniert ist oder deren
                             Abwesenheitsprüfung (§8) an Quarantäne
                             scheitert
                             / Kandidatenmenge
```

- Quarantänierte Identitäten ohne belegbare Kandidatenzuordnung
  (Identität selbst unbekannt) zählen nur in der ersten Rate; ihre
  Anzahl wird als `quarantined_identity_unknown` getrennt berichtet,
  damit die zweite Rate als Untergrenze erkennbar ist.
- **UNGEFROREN (Vorschlag Pipeline §4):** HOLD, wenn
  `quarantine_rate_observed > 0,02` **oder**
  `quarantine_rate_candidates > 0,01`. HOLD heißt: Snapshot nicht
  ADMISSIBLE-fähig, keine Teilrechnung, keine Schwellenänderung zur
  Heilung (Pipeline §9). Die Schwellen stehen in der Config; ein
  Lauf ohne eingefrorene Schwellen meldet die Raten und
  `gate = UNDECIDED_THRESHOLD_UNFROZEN`, nie `PASS`.

### 7.5 Freigabe und Versionierung

- Korrektur/Freigabe = **neuer Eintrag** mit neuer `ledger_version`
  und `supersedes_entry_id` auf den alten; der alte bleibt in der
  Datei lesbar, wird aber inaktiv. Editieren/Löschen ist verboten.
- Aktiv ist je (`source_id`, `snapshot_id`, `source_identity_key`)
  genau der Eintrag, der von keinem anderen superseded wird.
  Verzweigung (zwei Einträge superseden denselben) ist ein
  Validierungsfehler (`E_SUPERSEDES_FORK`), HOLD.
- Eine Freigabe MUSS den behobenen Grund im Beleg adressieren
  (Crosswalk-Hash, neuer Registry-Hash, Distinct-Zählung); ein
  bloßer Methodenwechsel ohne neuen Beleg ist ungültig
  (`E_RELEASE_WITHOUT_EVIDENCE`).

## 8. Abwesenheitsprüfung B0c (`absence-verification.jsonl`)

Ein Eintrag je Kandidatenkarte **ohne** OBSERVED-Zeile. Nur hier
kann `JOINED_ZERO_VERIFIED` entstehen (Pipeline §2, §6.3).

| Feld | Typ | Constraint |
|---|---|---|
| `schema_version` | const `b0-absence/1.0.0` | |
| `card_oracle_id`, `card_digest` | `oracle_id`, `sha256_ref` | Aus Kandidatenmenge |
| `source_id`, `snapshot_id`, `export_hash`, `registry_hash`, `candidate_set_hash` | wie §3 | Bindung an denselben Lauf |
| `source_index_complete` | Boolean | Vollständiger Quellen-Identitätsindex liegt vor und ist gehasht (`source_index_hash`, Pflicht wenn `true`) |
| `lists_complete` | Boolean | Listen vollständig, nicht gekappt, kein Inclusion-Floor (Pipeline §6.3.2) |
| `eligibility` | Objekt | `legal`, `color_identity_compatible`, `released_before_window`, `not_commander_duplicate`: je Boolean oder `null` (= unentscheidbar), plus `evidence_ref` |
| `face_hiding_risk` | Boolean | `true`, wenn ein Gesicht der Karte in Quarantäne ist oder ein Gesichtstreffer im Export existiert, der die Karte verstecken könnte |
| `outcome` | Enum | `JOINED_ZERO_VERIFIED` / `UNKNOWN` / `QUARANTINED` |
| `quarantine_reason` | Enum §7.1 / `null` | Nur `INELIGIBLE_AMBIGUOUS` oder `FACE_AMBIGUITY` zulässig |

Entscheidung (fail-closed, Reihenfolge normativ):

```
source_index_complete = false oder lists_complete = false
    -> UNKNOWN            (Abwesenheit nicht verifiziert; Pipeline
                           Negativtest 2; kein Quarantäne-Grund,
                           U = null, Status MISSING)
face_hiding_risk = true   -> QUARANTINED / FACE_AMBIGUITY
irgendein eligibility-Feld null
                          -> QUARANTINED / INELIGIBLE_AMBIGUOUS
irgendein eligibility-Feld false
                          -> UNKNOWN mit Vermerk ineligible_proven
                             (bewiesen nicht wählbar ist kein
                             Negativbefund und keine Quarantäne)
alle true                 -> JOINED_ZERO_VERIFIED
```

Signal-Listen (gekappte Kategorien/Floor) haben
`lists_complete = false` per Definition; aus ihnen entsteht nie
`JOINED_ZERO_VERIFIED` und nie negatives U (Pipeline §6.3,
Negativtest 1).

## 9. Manifest und Zählgleichungen

`b0-manifest.json` Pflichtfelder: `schema_version`
(`b0-manifest/1.0.0`), `source_id`, `snapshot_id`,
`ledger_version`, alle Eingabe-Hashes (§5.2), `config_hash`,
`normalization_version`, `registry_version`, `gate`
(`PASS` / `HOLD` / `UNDECIDED_THRESHOLD_UNFROZEN`), `gate_reasons[]`,
`counts{…}`, `aggregation{…}`, `created_from` (Hash-Tupel §5.3).
Keine Wall-Clock als Pflichtfeld.

`counts` MUSS mindestens enthalten und die Gleichungen erfüllen
(Validierung schlägt sonst fehl, HOLD):

```
observed_rows_raw = observed_rows_deduped + duplicate_rows
observed_rows_deduped = joined_candidate_rows
                      + joined_not_in_candidates_rows
                      + quarantined_rows
source_identities = joined_candidate_identities
                  + joined_not_in_candidates_identities
                  + quarantined_identities
candidates = joined_candidate_oracles
           + joined_zero_verified
           + absence_unknown
           + absence_quarantined
           + candidates_only_quarantined_observed
```

Dazu getrennt: JOINED nach Methode (`EXACT_*` vs.
`FRONT_FACE_UNIQUE` vs. `CROSSWALK_VERIFIED` vs.
`MANUAL_ADJUDICATED`), Quarantäne je Primärgrund (Summe =
`quarantined_identities`), `crosswalk_stale_ignored`,
`quarantined_identity_unknown`, beide Raten (§7.4). Eine einzelne
„U-OK“-Zahl ist verboten (Pipeline §2); das Manifest führt die vier
Zustände getrennt, soweit B0 sie liefert (OBSERVED/JOINED;
ADMISSIBLE/CONTRIBUTING entstehen erst in B1–B3 und stehen hier als
`null`, nicht 0).

Chulane-Erwartungswerte für den ersten echten Lauf (Pipeline §1,
§10): Kandidaten 6.329, OBSERVED-Zeilen 5.352, exakter Join 5.188,
nicht exakt gejoint 1.141 (Aufteilung Quarantäne/unbekannt erst
durch B0), `OBSERVED_NOT_IN_CANDIDATES` 164 vor DFC-Auflösung, 156
DFC-Fälle zunächst `FACE_AMBIGUITY`-Kandidaten. Abweichung von
5.188/5.352/164 im exakten Pfad ist ein Reproduktionsfehler, kein
neuer Befund. ADMISSIBLE/CONTRIBUTING bleiben bis Neu-Export + B0
UNKNOWN (Pipeline §5.2.5, §12).

## 10. JSON-Schema (A1, normativ)

Draft 2020-12, `additionalProperties: false` überall. Das Schema
prüft Form; die Kreuzfeld-Regeln §11 prüft der Validator.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "b0-ledger/1.0.0",
  "type": "object",
  "additionalProperties": false,
  "required": ["schema_version","entry_id","ledger_version",
    "supersedes_entry_id","source_id","snapshot_id","export_hash",
    "source_identity_key","source_card_id","source_name_raw",
    "source_name_normalized","normalization_version","outcome",
    "match_method","attempted_match_method","card_oracle_id",
    "candidate_membership","face_layout","face_index",
    "face_name_normalized","registry_version","registry_hash",
    "candidate_set_hash","evidence_ref","quarantine_reason",
    "quarantine_reasons","quarantine_detail","adjudication",
    "source_row_ids","entry_hash"],
  "properties": {
    "schema_version": {"const": "b0-ledger/1.0.0"},
    "entry_id": {"$ref": "#/$defs/sha256"},
    "entry_hash": {"$ref": "#/$defs/sha256"},
    "ledger_version": {"$ref": "#/$defs/version"},
    "supersedes_entry_id": {"anyOf": [{"$ref": "#/$defs/sha256"}, {"type": "null"}]},
    "source_id": {"type": "string", "pattern": "^[a-z0-9][a-z0-9_-]{1,63}$"},
    "snapshot_id": {"type": "string", "pattern": "^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"},
    "export_hash": {"$ref": "#/$defs/sha256"},
    "registry_hash": {"$ref": "#/$defs/sha256"},
    "candidate_set_hash": {"$ref": "#/$defs/sha256"},
    "source_identity_key": {"type": "string", "minLength": 3, "maxLength": 512},
    "source_card_id": {"type": ["string","null"], "minLength": 1, "maxLength": 256},
    "source_name_raw": {"type": ["string","null"], "minLength": 1},
    "source_name_normalized": {"type": ["string","null"], "minLength": 1},
    "normalization_version": {"$ref": "#/$defs/version"},
    "registry_version": {"$ref": "#/$defs/version"},
    "outcome": {"enum": ["JOINED_CANDIDATE","JOINED_NOT_IN_CANDIDATES","QUARANTINED"]},
    "match_method": {"enum": ["EXACT_ORACLE","EXACT_FULL_NAME_UNIQUE",
      "FRONT_FACE_UNIQUE","CROSSWALK_VERIFIED","MANUAL_ADJUDICATED","QUARANTINE"]},
    "attempted_match_method": {"anyOf": [
      {"enum": ["EXACT_ORACLE","EXACT_FULL_NAME_UNIQUE","FRONT_FACE_UNIQUE",
                "CROSSWALK_VERIFIED","MANUAL_ADJUDICATED"]},
      {"type": "null"}]},
    "card_oracle_id": {"anyOf": [{"$ref": "#/$defs/uuid"}, {"type": "null"}]},
    "candidate_membership": {"type": ["boolean","null"]},
    "face_layout": {"type": ["string","null"], "minLength": 1},
    "face_index": {"type": ["integer","null"], "minimum": 0},
    "face_name_normalized": {"type": ["string","null"], "minLength": 1},
    "evidence_ref": {"anyOf": [{"$ref": "#/$defs/evidence"}, {"type": "null"}]},
    "quarantine_reason": {"anyOf": [{"$ref": "#/$defs/qcode"}, {"type": "null"}]},
    "quarantine_reasons": {"type": "array", "uniqueItems": true,
      "items": {"$ref": "#/$defs/qcode"}},
    "quarantine_detail": {"anyOf": [{"$ref": "#/$defs/qdetail"}, {"type": "null"}]},
    "adjudication": {"anyOf": [{"$ref": "#/$defs/adjudication"}, {"type": "null"}]},
    "source_row_ids": {"type": "array", "minItems": 1, "uniqueItems": true,
      "items": {"$ref": "#/$defs/sha256"}}
  },
  "$defs": {
    "sha256": {"type": "string", "pattern": "^sha256:[0-9a-f]{64}$"},
    "uuid": {"type": "string",
      "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"},
    "version": {"type": "string",
      "pattern": "^[a-z][a-z0-9-]*/[0-9]+\\.[0-9]+\\.[0-9]+$"},
    "qcode": {"enum": ["AMBIGUOUS_NAME","FACE_AMBIGUITY",
      "NORMALIZATION_COLLISION","DUPLICATE_ORACLE_AGGREGATE",
      "SOURCE_ID_UNMAPPED","NOT_IN_REGISTRY","INELIGIBLE_AMBIGUOUS"]},
    "qdetail": {"enum": ["REQUIRES_CROSSWALK","ORACLE_NAME_CONFLICT",
      "WHOLE_AND_FACE","FACE_MULTIPLE_ORACLES","LAYOUT_NOT_ALLOWED",
      "MULTIPLE_AGGREGATES_ONE_ORACLE","CONFLICTING_AGGREGATE_COUNTS",
      "ORACLE_NOT_IN_REGISTRY","CROSSWALK_TARGET_MISSING",
      "NAME_NOT_IN_REGISTRY","ELIGIBILITY_FIELD_MISSING",
      "ELIGIBILITY_CONFLICT"]},
    "evidence": {"type": "object", "additionalProperties": false,
      "required": ["kind","ref","sha256"],
      "properties": {
        "kind": {"enum": ["REGISTRY_ENTRY","CROSSWALK_ENTRY",
          "ADJUDICATION_RECORD","REGISTRY_COLLISION_SET"]},
        "ref": {"type": "string", "minLength": 1, "maxLength": 512},
        "sha256": {"$ref": "#/$defs/sha256"}}},
    "adjudication": {"type": "object", "additionalProperties": false,
      "required": ["decided_by_role","second_review_by_role",
        "decided_at","rationale_code","evidence_ref"],
      "properties": {
        "decided_by_role": {"type": "string", "minLength": 1},
        "second_review_by_role": {"type": "string", "minLength": 1},
        "decided_at": {"type": "string", "format": "date-time"},
        "rationale_code": {"enum": ["REGISTRY_GAP_RESOLVED",
          "SOURCE_CONVENTION_DOCUMENTED","CROSSWALK_SUPERSEDED"]},
        "evidence_ref": {"$ref": "#/$defs/evidence"}}}
  }
}
```

A2/A3/A4 erhalten analoge Schemata (`b0-absence/1.0.0`,
`b0-manifest/1.0.0`, `b0-quarantine-report/1.0.0`) aus den
Feldtabellen §8/§9; sie sind Teil desselben Schema-Pakets und
werden mit derselben Major-Version versioniert.

### 10.1 SQL-Abbildung (optional, falls persistiert)

JSONL ist das Austausch-/Freeze-Format; eine DB ist nur Index.
Mindest-Constraints bei Persistierung (Postgres/SQLite-kompatibel):

```sql
CREATE TABLE mapping_ledger (
  entry_id            TEXT PRIMARY KEY,
  ledger_version      TEXT NOT NULL,
  supersedes_entry_id TEXT REFERENCES mapping_ledger(entry_id),
  source_id           TEXT NOT NULL,
  snapshot_id         TEXT NOT NULL,
  source_identity_key TEXT NOT NULL,
  outcome             TEXT NOT NULL CHECK (outcome IN
    ('JOINED_CANDIDATE','JOINED_NOT_IN_CANDIDATES','QUARANTINED')),
  match_method        TEXT NOT NULL,
  card_oracle_id      TEXT,
  quarantine_reason   TEXT,
  entry_json          TEXT NOT NULL,  -- kanonisches JSON, Quelle der Wahrheit
  CHECK ((outcome = 'QUARANTINED') = (card_oracle_id IS NULL)),
  CHECK ((outcome = 'QUARANTINED') = (quarantine_reason IS NOT NULL)),
  CHECK ((outcome = 'QUARANTINED') = (match_method = 'QUARANTINE'))
);
-- Aktiv-Eindeutigkeit (§7.5) als Partial-Unique-Index über die
-- aktive Sicht; Supersedes-Fork per Trigger/Validator (§11 V09).
```

## 11. Validator-Regeln (Kreuzfeld, alle fail-closed)

| ID | Regel |
|---|---|
| V01 | `outcome = QUARANTINED` ⇔ `match_method = QUARANTINE` ⇔ `card_oracle_id = null` ⇔ `quarantine_reason ≠ null` ⇔ `candidate_membership = null` |
| V02 | `quarantine_reasons` präzedenzsortiert (§7.3), `quarantine_reason` = erstes Element; bei Join leer und `quarantine_detail = null` |
| V03 | Join ⇒ `card_oracle_id` in Registry; `candidate_membership` konsistent zu Kandidatenmenge und `outcome` |
| V04 | `source_name_normalized = norm(source_name_raw)` unter `normalization_version`; beide null oder beide gesetzt; mindestens eines von `source_card_id`/`source_name_raw` gesetzt |
| V05 | `FRONT_FACE_UNIQUE` ⇒ `face_index`, `face_name_normalized`, `face_layout` gesetzt und Layout in Allowlist der Config |
| V06 | `MANUAL_ADJUDICATED` ⇒ `adjudication` gesetzt, Rollen verschieden, Beleg-Hash gültig; sonst `adjudication = null` |
| V07 | `CROSSWALK_VERIFIED` ⇒ `evidence_ref.kind = CROSSWALK_ENTRY` und Crosswalk-Registry-Version = `registry_version` |
| V08 | `entry_id = entry_hash =` recomputed Hash (§5.2); `source_row_ids` sortiert, disjunkt über aktive Einträge, Vereinigung = deduplizierte OBSERVED-Zeilen (100 %-Abdeckung, Pipeline §3.2) |
| V09 | Supersedes-Ketten: Ziel existiert, gleiche Quellenidentität, kein Fork, kein Zyklus, genau ein aktiver Eintrag je Identität |
| V10 | Name in `requires_crosswalk_names` ⇒ Methode ∈ {`CROSSWALK_VERIFIED`, `MANUAL_ADJUDICATED`, `QUARANTINE`} |
| V11 | `source_card_id` kommt in keinem Join-Pfad als Oracle-ID vor; `card_oracle_id ≠ source_card_id` (Stringvergleich) |
| V12 | Manifest-Gleichungen §9 erfüllt; `ledger_hash` recomputed; Gate-Logik §7.4 korrekt angewendet |
| V13 | A2: `JOINED_ZERO_VERIFIED` ⇒ `source_index_complete ∧ lists_complete ∧ ¬face_hiding_risk ∧` alle Eligibility-Felder `true`; A2-Oracle-IDs disjunkt zu JOINED_CANDIDATE-Oracle-IDs |
| V14 | Kein Float, kein unbekanntes Feld, keine unbekannte Enum in A1–A4 (Schema §10) |

Verletzung ⇒ Lauf ungültig (HOLD), nicht Eintrag still verwerfen.

## 12. Implementierungsschnitt (Funktionen, ohne zweite Logik)

```python
def normalize_name(raw: str, version: str) -> str: ...          # §4
def build_registry_index(registry) -> RegistryIndex: ...        # §6.1/6.2
def reconcile_identity(obs, index, crosswalk, config) -> LedgerEntry: ...  # §6.5
def aggregate_oracle_level(entries, observations) -> list[LedgerEntry]: ... # §6.6
def verify_absence(candidate, index, export_meta, ledger) -> AbsenceEntry: ... # §8
def validate_ledger(entries, absence, manifest, inputs) -> list[Violation]: ... # §11
def canonical_json(obj) -> bytes; def sha256_ref(data: bytes) -> str: ...  # §5
```

Alle Funktionen rein (Eingaben → Ausgaben, keine Wall-Clock, kein
Netz, keine globale Config); Sensitivitätsläufe variieren nur
Config-Werte derselben Funktionen (Pipeline §11.12). Adapter je
Quelle liefern ausschließlich die Eingabeformate §0; quellspezifische
Logik im Reconciler ist verboten.

## 13. Tests (Mindestmenge, synthetische Fixtures)

Fixtures sind synthetisch (erfundene UUIDs/Namen), außer den drei
benannten Mehrdeutigkeiten §6.4 und den Chulane-Zählern §9 als
Reproduktions-Erwartung. Kein Fixture aus Sammlungsdaten.

| # | Test | Erwartung |
|---|---|---|
| T01 | Exakter Vollname, eindeutig | `JOINED_CANDIDATE` / `EXACT_FULL_NAME_UNIQUE` |
| T02 | Brainstorm / Rampant Growth / Swords to Plowshares ohne Crosswalk (Pipeline Negativtest 3) | `QUARANTINED` / `AMBIGUOUS_NAME` / `REQUIRES_CROSSWALK`, kein U |
| T03 | Dieselben mit gültigem Crosswalk | `CROSSWALK_VERIFIED`; mit Crosswalk anderer Registry-Version: ignoriert, Quarantäne bleibt, `crosswalk_stale_ignored` +1 |
| T04 | `source_card_id` als Oracle-ID angeboten (Negativtest 4) | Adapter-Ablehnung `E_SOURCE_ID_AS_ORACLE`, kein Join |
| T05 | Nur `source_card_id`, kein Name/Crosswalk | `SOURCE_ID_UNMAPPED` |
| T06 | DFC-Vorderseite eindeutig, Layout `transform` | `FRONT_FACE_UNIQUE`, getrennt gezählt, nicht exakt |
| T07 | Vorderseite auf 2 Oracle-IDs; Ganzkarte+Hälfte; `meld`-Komponente | je `FACE_AMBIGUITY` mit passendem Detail |
| T08 | Zwei Gesichter, nur Aggregate (Negativtest 5) | beide `DUPLICATE_ORACLE_AGGREGATE`, keine Summe; mit deckgenauer Distinct-Zählung: Join + Aggregation im Manifest |
| T09 | Normalisierung: Apostroph-/Bindestrich-Varianten joinen; Diakritika-Unterschied joint nicht; erzeugte Kollision | Join / `NOT_IN_REGISTRY` / `NORMALIZATION_COLLISION` für alle Betroffenen |
| T10 | Beobachtete Karte nicht in Kandidaten | `JOINED_NOT_IN_CANDIDATES`, keine Quarantäne |
| T11 | Name/Oracle-ID nicht in Registry | `NOT_IN_REGISTRY` |
| T12 | Eligibility-Feld fehlt (`null`) bei sonstigem Join | `INELIGIBLE_AMBIGUOUS`; bei NOT_IN_CANDIDATES kein Quarantäne-Grund |
| T13 | Abwesenheit: vollständige Listen + Index + Eligibility | `JOINED_ZERO_VERIFIED`; gekappte Liste (Negativtest 1/2): `UNKNOWN`, nie Negativ-U; Gesicht in Quarantäne: `QUARANTINED/FACE_AMBIGUITY` |
| T14 | Mehrere Gründe gleichzeitig | `quarantine_reasons` vollständig, Primärgrund nach §7.3 |
| T15 | Freigabe per neuer Version; Fork-Versuch; Freigabe ohne Beleg | aktiver Eintrag wechselt, alter lesbar / `E_SUPERSEDES_FORK` / `E_RELEASE_WITHOUT_EVIDENCE` |
| T16 | Manuelle Adjudikation ohne Zweitprüfung | Validator V06 schlägt fehl |
| T17 | Reproduzierbarkeit: gleiches Hash-Tupel zweimal | bitgleiche aktive Menge, gleicher `ledger_hash` (Negativtest 12) |
| T18 | Zählgleichungen §9 + 100 %-Ledger-Abdeckung der OBSERVED-Zeilen | V08/V12; eine Zeile ohne Eintrag ⇒ HOLD |
| T19 | Schwellen: Rate knapp über/unter Vorschlag; Schwellen ungefroren | `HOLD` / kein HOLD / `UNDECIDED_THRESHOLD_UNFROZEN`, nie `PASS` |
| T20 | Chulane-Reproduktion (echter Lauf, sobald Neu-Export vorliegt) | exakt 5.188 / 5.352 / 164 im exakten Pfad (§9); bis dahin NOT_RUN |

## 14. Offene Freeze-Punkte (vor erstem B0-Lauf zu entscheiden)

1. Quarantäne-Schwellen (§7.4, Vorschlag 2 %/1 %) einfrieren oder
   ersetzen.
2. Layout-Allowlist (§6.3) bestätigen, insb. `adventure`/`split`-
   Konventionsbeleg je Quelle.
3. `requires_crosswalk_names` (§6.4) als Config-Initialstand
   bestätigen; Verfahren für Erweiterungen.
4. Registry-Quelle und Snapshot-Rhythmus (Version + Hash-Verfahren
   §5.2) festlegen; ohne Registry kein Join über exakten Vollnamen.
5. Neu-Export Chulane-B3 mit dokumentiertem Filter/Dedup und
   Oracle-ID-Feld-Deklaration (Pipeline §5.2.5, §12) — bis dahin ist
   B0 spezifiziert, nicht ausgeführt: **NOT_RUN**, keine
   ADMISSIBLE-/CONTRIBUTING-Zahl unter dieser Spezifikation.

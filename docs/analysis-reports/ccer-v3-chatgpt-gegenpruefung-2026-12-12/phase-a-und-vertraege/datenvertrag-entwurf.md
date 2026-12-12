# CCER V3 — Datenvertrag (Entwurf, Phase A)

| | |
|---|---|
| Status | **ENTWURF** — nicht freigegeben, kein Produktionsimport, kein Gate-Pass |
| Schema-ID | `ccer-v3` |
| Schema-Version dieses Entwurfs | `1.0.0-draft.1` |
| Geltung | Nur lokale Arbeitsdatei. Nichts hieraus ist gemergt, veröffentlicht oder als Messergebnis zu zitieren. |
| Änderungsregel | Jede inhaltliche Änderung erhöht die Schema-Version (SemVer, §2) und erzeugt eine neue Datei-Version; historische Datensätze werden nie umgeschrieben (§9). |

Dieser Vertrag legt fest, **was ein CCER-V3-Datensatz ist**, bevor irgendein
Wert erhoben wird. Er legt keine Rubrik-Inhalte fest (was K1–K4 inhaltlich
messen, steht in der Rubrikversion), sondern die Form, die Herkunftsbindung
und die Invarianten, unter denen Werte überhaupt vergleichbar sind.

---

## 1. Grundprinzipien (nicht verhandelbar)

1. **Unbekannt ist `null`, niemals `0`.** `0` ist ein gemessener/gesetzter
   Wert mit eigener Bedeutung. Fehlende Evidenz, fehlendes Urteil und
   fehlende Herkunft werden als `null` plus Statuscode (§6) kodiert, nie als
   `0`, nie als leerer String, nie als weggelassenes Feld. Alle Pflichtfelder
   sind immer vorhanden; ihr Wert darf `null` sein, wo es die Feldtabelle
   erlaubt.
2. **Kontextbindung.** Jeder Wert gilt nur in genau einem Kontext
   (Commander × Bracket × Tischgröße × Strategie × Snapshot, §3). Ein Wert
   ohne vollständige Kontextbindung ist kein Datensatz, sondern ein Fehler
   und wird abgelehnt (fail closed), nicht „bestmöglich“ eingeordnet.
3. **Tischgröße getrennt.** Tischgrößen 4, 5, 6, 7, 8 sind fünf getrennte
   Kontexte mit getrennten Datensätzen. Aggregate wie „6–8“ sind als
   Kontext verboten; sie dürfen höchstens als abgeleitete, als solche
   markierte Auswertung existieren, nie als gespeicherter Primärwert.
4. **Score-Trennung.** Simulation, Preis und Besitz sind **Nicht-Score-
   Felder** (§8). Sie fließen nicht in K1–K4, H, G, das holistische Urteil
   oder die Slot-Priorität ein und werden räumlich getrennt gespeichert
   (`non_score`-Block), damit ein Score-Leser sie gar nicht erst sieht.
5. **Slot-Priorität ist separat.** Sie ist eine eigene, versionierte
   Ableitung (§7.4), kein Bestandteil von H oder G und kein Ersatz für sie.
6. **Historie ist unveränderlich.** Korrekturen sind neue Versionen, die die
   alte ersetzen, nicht editieren (§9.3).
7. **Privacy by construction.** Keine privaten Daten, keine Besitzdaten im
   Score, keine identifizierenden Rater-Daten (§10).

## 2. Versionierung

| Ebene | Feld | Regel |
|---|---|---|
| Schema | `schema_id` + `schema_version` | SemVer. **Major**: Feld entfernt/umbenannt, Bedeutung geändert, Enum-Wert entfernt → alte Datensätze sind unter neuem Schema ungültig. **Minor**: optionales Feld oder Enum-Wert hinzugefügt. **Patch**: nur Dokumentation/Klarstellung ohne Bedeutungsänderung. |
| Rubrik | `rubric_version` | Eigene Versionsachse (z. B. `ccer-rubric/3.0.0`). Ein Rubrikwechsel macht Werte nicht automatisch vergleichbar; Vergleichbarkeit wird nur über eine explizite, versionierte Äquivalenz-Erklärung hergestellt, nie angenommen. |
| Datensatz | `record_version` (Integer ≥ 1) + `supersedes_record_id` | Jede Korrektur/Re-Adjudikation erhöht `record_version` und verweist auf den ersetzten Datensatz (§9.3). |
| Strategie | `strategy.version` | Strategiedefinitionen sind versioniert; eine geänderte Strategie ist ein neuer Kontext, kein Edit. |
| Snapshot | `snapshot_id` + `snapshot_seq` | Monoton steigende Sequenz je Quelle (§9.1). |

Ein Datensatz, dessen `schema_version`-Major vom Leser nicht unterstützt
wird, wird abgelehnt statt teilweise gelesen.

## 3. Identität und Kontextbindung

### 3.1 Kontextschlüssel

Der Kontext eines Datensatzes ist das Tupel:

```
(commander_oracle_id, bracket, table_size, strategy.id, strategy.version,
 rubric_version, schema_version-major)
```

Zusätzlich bindet jeder Evidenzkanal (U/P/E) seine Werte an eine konkrete
`snapshot_id` (§7.1). Die vollständige Bindung eines Werts lautet daher:

```
Kontextschlüssel + Karten-Oracle-ID + Snapshot-ID(s) des Kanals
```

**Regel (veraltete Antworten):** Eine eingehende Antwort/ein Import wird nur
akzeptiert, wenn Commander, Bracket, Tischgröße und Snapshot exakt zum
erwarteten Kontext passen. Eine Antwort zu einem anderen oder älteren
Kontext darf den aktuellen Kontext **nicht überschreiben** — auch nicht
teilweise, auch nicht „weil sie neuer eintrifft“. Maßgeblich ist die
Snapshot-Sequenz (§9.1), nicht die Ankunftsreihenfolge. Nicht passende
Antworten werden verworfen und protokolliert (Grund, erwarteter vs.
erhaltener Kontext), nicht still umetikettiert.

### 3.2 Oracle-Identität und Facts-Digest

- `commander_oracle_id` und `card_oracle_id`: Oracle-IDs (UUID-Form),
  keine Namen. Namen sind Anzeige, nie Schlüssel (Namensänderungen,
  DFC-/Split-Fälle, Lokalisierung).
- `commander_oracle_facts_digest` und `card_oracle_facts_digest`:
  `sha256:<64 Hex>` über die kanonisierten Oracle-Facts (Oracle-Text,
  Mana-Kosten, Typenzeile, Farben/Farbidentität, P/T bzw. Loyalität,
  Schlüsselwörter, Legalität — exakte Feldliste und Kanonisierung legt die
  Rubrikversion fest und versioniert sie mit). Der Digest bindet das Urteil
  an den exakten Regeltextstand, den der Rater gesehen hat.
- Ändert sich der Digest einer Karte oder des Commanders, gilt §9.2
  (Re-Adjudikation). Der alte Datensatz bleibt als Historie bestehen und
  wird als `STALE_ORACLE` markiert, nicht angepasst.

### 3.3 Dubletten- und Quellen-Fingerprints

| Fingerprint | Bildung (kanonisches JSON, SHA-256) | Zweck |
|---|---|---|
| `record_fingerprint` | Kontextschlüssel + `card_oracle_id` + beide Facts-Digests + `rubric_version` | Dublettenerkennung: Zwei Datensätze mit gleichem Fingerprint und gleicher `record_version` sind dieselbe Aussage; der zweite Import ist ein No-Op oder ein Konflikt (bei abweichenden Werten), nie eine zweite Stimme. |
| `source_fingerprint` (je Kanal) | Quelle + Snapshot-ID + Abfrage-/Extraktionsparameter + `retrieved_at`-Fenster | Herkunftsnachweis: Derselbe Wert aus derselben Quelle/Snapshot ist eine Quelle, auch wenn er über zwei Wege importiert wurde. |
| `evidence_fingerprint` (je Kanal) | `source_fingerprint` + `n`/`N`/Intervall + Schätzwert | Erkennt identische Evidenz unter verschiedener Beschriftung (verhindert Doppelzählung als unabhängige Bestätigung). |

Fingerprints werden beim Schreiben berechnet und beim Lesen verifiziert;
Abweichung = Datensatz ungültig (fail closed), nicht „ungefähr gleich“.

## 4. Feldtabelle

Pflicht = Feld immer vorhanden. „`null` erlaubt“ heißt: Wert darf `null`
sein, wenn die Sache unbekannt/fehlt; dann ist der zugehörige Statuscode
Pflicht. Kein Feld darf fehlen, weil es unbekannt ist.

### 4.1 Kopf und Kontext

| Feld | Typ | Pflicht | `null` erlaubt | Bedeutung / Regel |
|---|---|---|---|---|
| `schema_id` | const `"ccer-v3"` | ja | nein | Schema-Familie. |
| `schema_version` | string (SemVer) | ja | nein | Version dieses Vertrags (§2). |
| `record_id` | string (UUID) | ja | nein | Eindeutige ID dieser Datensatz-Version. |
| `record_version` | integer ≥ 1 | ja | nein | Version innerhalb der Aussage (§9.3). |
| `supersedes_record_id` | string (UUID) | ja | ja (nur v1) | Ersetzter Vorgänger; bei `record_version > 1` Pflichtwert. |
| `record_status` | enum (§6.2) | ja | nein | `ACTIVE` / `SUPERSEDED` / `STALE_ORACLE` / `WITHDRAWN`. |
| `created_at` | string (RFC 3339, UTC) | ja | nein | Erstellungszeitpunkt dieser Version. |
| `commander_oracle_id` | string (UUID) | ja | nein | Commander-Identität (§3.2). Bei Partnern: ein Datensatz je Commander-Kombination, Kombination als sortierte ID-Liste im Feld `commander_oracle_ids` (siehe offene Punkte). |
| `commander_oracle_facts_digest` | string `sha256:…` | ja | nein | Regeltextstand des Commanders (§3.2). |
| `card_oracle_id` | string (UUID) | ja | nein | Karten-Identität. |
| `card_oracle_facts_digest` | string `sha256:…` | ja | nein | Regeltextstand der Karte. |
| `rubric_version` | string | ja | nein | Rubrik, nach der geurteilt wurde. |
| `bracket` | integer 1–5 | ja | nein | Bracket-Kontext. Kein Default; unbekannt heißt: kein Datensatz. |
| `strategy` | object `{id, version}` | ja | nein | Strategie-Kontext, versioniert. |
| `table_size` | integer 4–8 | ja | nein | Tischgröße, **getrennt je Wert** (§1.3). Bereiche sind ungültig. |
| `record_fingerprint` | string `sha256:…` | ja | nein | §3.3. |

### 4.2 Komponenten und H

Wertebereiche sind aus V2 übernommen als **Entwurfs-Annahme** und vor dem
Pilot durch die Rubrikversion zu bestätigen oder zu ändern (offene Punkte).
`null` heißt: nicht beurteilt / nicht beurteilbar — nie `0`.

| Feld | Typ | Pflicht | `null` erlaubt | Bedeutung / Regel |
|---|---|---|---|---|
| `k1`, `k2`, `k4` | number 0–100 | ja | ja | Komponenten laut Rubrik. Bei `null` ist `component_status` Pflicht. |
| `k3` | number −40…40 | ja | ja | Vorzeichenbehaftete Komponente laut Rubrik. `0` = explizit neutral beurteilt, `null` = unbekannt. |
| `component_status` | enum (§6.1) | ja | nein | Warum Komponenten ggf. fehlen (`MISSING`, `INADMISSIBLE`, …); bei vollständigen Komponenten `POSITIVE`/`NEUTRAL`/`NEGATIVE` nur als Kanalstatus, nicht als Wertersatz (siehe §6.1-Anmerkung). |
| `h` | number 0–100, 5er-Raster | ja | ja | Abgeleiteter Gesamtwert. Formel + Raster stehen in der Rubrikversion; `h` muss aus K1–K4 reproduzierbar sein (Invariant V-05). Fehlt eine Komponente, ist `h = null` — keine Teilformel, kein Imputieren. |
| `h_formula_version` | string | ja | ja (nur wenn `h = null`) | Version der H-Formel, mit der `h` berechnet wurde. |

### 4.3 Holistisches Urteil und Rater-Provenienz

Das holistische Urteil ist eine **eigene** Aussage neben H, kein zweites H
und keine Korrektur von H. Abweichungen H ↔ holistisch sind ein Befund,
kein Fehler, und werden nicht weggerundet.

| Feld | Typ | Pflicht | `null` erlaubt | Bedeutung / Regel |
|---|---|---|---|---|
| `holistic.verdict` | enum: `STRONG_FIT` / `FIT` / `MARGINAL` / `POOR_FIT` / `UNSUITABLE` | ja | ja | Holistisches Urteil laut Rubrik. `null` = kein holistisches Urteil erhoben. |
| `holistic.score` | number 0–100 | ja | ja | Optionaler numerischer Ausdruck des Urteils, falls die Rubrik einen vorsieht; sonst `null`. Darf nicht aus H kopiert sein (Provenienz muss getrennte Erhebung zeigen). |
| `holistic.rationale_code` | string | ja | ja | Code aus der Rubrik-Code-Liste (kein Freitext mit privaten Daten). |
| `rater.rater_pseudonym` | string | ja | nein | Anonymisiertes, stabiles Pseudonym (z. B. gesalzener Hash). **Kein Name, keine E-Mail, keine Account-ID** (§10). |
| `rater.model_family` | string | ja | nein | Modellfamilie des Raters (z. B. Familie, nicht zwingend exakte Deployment-ID). Bei menschlichem Rater: `HUMAN`. |
| `rater.model_version_class` | string | ja | ja | Versionsklasse, soweit bekannt; `null` = unbekannt, nicht geraten. |
| `rater.blind` | boolean | ja | nein | `true`, wenn der Rater weder andere Urteile noch U/P/E noch H zum Zeitpunkt des Urteils gesehen hat. Blindheit ist eine Tatsache der Erhebung, kein Zielwert; `false` ist ein gültiger, auszuweisender Zustand. |
| `rater.rated_at` | string (RFC 3339, UTC) | ja | nein | Zeitpunkt des Urteils. |
| `rater.panel_id` | string | ja | ja | Panel-/Wellen-Zugehörigkeit, falls Teil eines Panels; sonst `null`. |
| `rater.wave_id` | string | ja | ja | Erhebungswelle; sonst `null`. |

Mehrere Rater zum selben Kontext = mehrere Datensätze (oder ein
Panel-Datensatz mit `raters[]`, offene Punkte). Aggregation ist eine
abgeleitete Sicht mit eigener Version, nie ein Überschreiben der
Einzelurteile.

### 4.4 Evidenzkanäle U, P, E

U, P und E sind drei getrennte Evidenzkanäle mit **identischer Struktur**.
Ihre semantische Festlegung (was U, P, E jeweils messen) trifft die
Rubrikversion; der Datenvertrag erzwingt nur, dass sie nie vermischt,
nie gegenseitig imputiert und nie ohne Herkunft geführt werden. Jeder Kanal
ist ein eigenes Objekt `evidence.u` / `evidence.p` / `evidence.e`.

| Feld (je Kanal) | Typ | Pflicht | `null` erlaubt | Bedeutung / Regel |
|---|---|---|---|---|
| `status` | enum (§6.1) | ja | nein | Getrennt kodiert: `MISSING` / `NEUTRAL` / `INADMISSIBLE` / `CONTRADICTORY` / `NEGATIVE` / `POSITIVE`. |
| `snapshot_id` | string | ja | ja (nur bei `MISSING`) | Snapshot, aus dem die Werte stammen. Ohne Snapshot keine Werte. |
| `snapshot_seq` | integer ≥ 0 | ja | ja (nur bei `MISSING`) | Monotone Sequenz der Quelle (§9.1). |
| `source.kind` | enum: `CORPUS` / `REGISTRY` / `SURVEY` / `EXPERT` / `OTHER_DECLARED` | ja | ja (nur bei `MISSING`) | Herkunftsart. |
| `source.name_code` | string | ja | ja (nur bei `MISSING`) | Codename der Quelle aus der Quellen-Registry (keine URLs mit Zugangsdaten, keine privaten Pfade). |
| `source.retrieved_at` | string (RFC 3339, UTC) | ja | ja (nur bei `MISSING`) | Abruf-/Extraktionszeitpunkt. |
| `source_fingerprint` | string `sha256:…` | ja | ja (nur bei `MISSING`) | §3.3. |
| `evidence_fingerprint` | string `sha256:…` | ja | ja (nur bei `MISSING`) | §3.3. |
| `n` | integer ≥ 0 | ja | ja | Zähler (z. B. Treffer). `n = 0` bei `N > 0` ist ein echtes Ergebnis; `n = null` ist unbekannt. |
| `N` | integer ≥ 0 | ja | ja | Nenner/Grundgesamtheit. `n ≤ N` (V-07). |
| `estimate` | number | ja | ja | Schätzwert des Kanals in der Einheit der Rubrik; `null`, wenn nicht schätzbar. |
| `interval.low` / `interval.high` | number | ja | ja | Intervallgrenzen; `low ≤ high` (V-08). Kein Intervall → beide `null`, nicht Punktwert als Scheinintervall. |
| `interval.level` | number (0,1) | ja | ja | Konfidenz-/Kredibilitätsniveau, falls Intervall vorhanden. |
| `interval.method` | string | ja | ja | Methode (Code aus Rubrik-Liste), falls Intervall vorhanden. |
| `q_factor` | number ≥ 0 | ja | ja | Qualitäts-/Gewichtungsfaktor des Kanals laut Rubrik (Definition, Bereich und Wirkung auf G stehen in der Rubrikversion). `q_factor = null` = nicht bestimmt; `0` = bestimmt und ohne Gewicht — zwei verschiedene Aussagen. |
| `uncertainty.kind` | enum: `SAMPLING` / `MEASUREMENT` / `MODEL` / `MIXED` / `UNKNOWN` | ja | nein | Art der Unsicherheit. `UNKNOWN` ist ein ehrlicher Wert, kein Mangel des Formats. |
| `uncertainty.magnitude` | number ≥ 0 | ja | ja | Größe in der Einheit des Schätzwerts, falls quantifiziert; sonst `null`. |
| `uncertainty.note_code` | string | ja | ja | Code aus Rubrik-Liste, kein Freitext. |

Statusregeln je Kanal:

- `MISSING`: `snapshot_id`, Quelle, `n`/`N`, `estimate`, Intervall und
  `q_factor` sind `null`. Fehlend ist nicht neutral und nicht negativ.
- `NEUTRAL`: Evidenz liegt vor und ist nach Rubrik neutral (z. B.
  Schätzwert im Neutralband). Werte sind vorhanden; Neutralität ist ein
  Befund, kein Fehlen.
- `INADMISSIBLE`: Evidenz existiert, darf aber nach Rubrik/Privacy nicht
  verwendet werden (z. B. Besitzdaten, nicht zugelassene Quelle). Werte
  werden **nicht** gespeichert (alle Wertfelder `null`), nur Status +
  Herkunftsart, damit die Unzulässigkeit auditierbar bleibt, ohne die
  unzulässigen Daten zu kopieren.
- `CONTRADICTORY`: Quellen innerhalb des Kanals widersprechen sich nach
  Rubrik-Kriterium. Beide Seiten werden über ihre Fingerprints referenziert
  (`contradiction_refs[]`), der Schätzwert ist `null`, bis eine
  Adjudikation (neue Version) entscheidet. Kein Mittelwert als Vertuschung.
- `NEGATIVE` / `POSITIVE`: Evidenz liegt vor und zeigt nach Rubrik in die
  jeweilige Richtung; Werte vorhanden.

### 4.5 G und Evidenzstatus

| Feld | Typ | Pflicht | `null` erlaubt | Bedeutung / Regel |
|---|---|---|---|---|
| `g` | number | ja | ja | Aggregierter Evidenzwert laut Rubrik-Formel aus U/P/E. `null`, wenn die Formel bei vorliegender Kanallage keinen Wert erlaubt (z. B. alle Kanäle `MISSING`/`INADMISSIBLE`). Kein G aus null Kanälen. |
| `g_formula_version` | string | ja | ja (nur wenn `g = null`) | Version der G-Formel inkl. q-Faktor-Wirkung. |
| `g_evidence_status` | enum (§6.1) + `PARTIAL` | ja | nein | Evidenzlage hinter G, getrennt vom Wert: `MISSING` (kein Kanal), `PARTIAL` (mind. ein Kanal fehlt/unzulässig), `CONTRADICTORY`, `NEUTRAL`, `NEGATIVE`, `POSITIVE`. Ein G ohne diesen Status ist ungültig. |

G ersetzt weder H noch das holistische Urteil; alle drei stehen nebeneinander
und dürfen sichtbar auseinanderfallen.

### 4.6 Slot-Priorität (separat)

| Feld | Typ | Pflicht | `null` erlaubt | Bedeutung / Regel |
|---|---|---|---|---|
| `slot_priority.tier` | enum: `CORE` / `HIGH` / `MEDIUM` / `LOW` / `CUT_CANDIDATE` | ja | ja | Prioritätsstufe für den Deck-Slot. `null` = nicht priorisiert. |
| `slot_priority.rank` | integer ≥ 1 | ja | ja | Rang innerhalb des Kontexts, falls vergeben. Ränge sind kontextlokal, nie global. |
| `slot_priority.basis` | enum: `H` / `HOLISTIC` / `G` / `COMBINED_DECLARED` / `MANUAL_DECLARED` | ja | ja (nur wenn Tier `null`) | Worauf die Priorität beruht — deklariert, nicht geraten. |
| `slot_priority.version` | string | ja | ja (nur wenn Tier `null`) | Version der Priorisierungsregel. |
| `slot_priority.computed_at` | string (RFC 3339, UTC) | ja | ja (nur wenn Tier `null`) | Berechnungszeitpunkt. |

Die Slot-Priorität wird nie in H oder G zurückgerechnet und nie aus Preis,
Besitz oder Simulation abgeleitet.

### 4.7 Nicht-Score-Felder

Siehe §8. Alle Felder unter `non_score` sind optional im Wert (`null`
erlaubt), aber der Block selbst ist immer vorhanden (ggf. alle `null`),
damit „nicht erhoben“ von „nicht vorgesehen“ unterscheidbar bleibt.

## 5. JSON-Schema-Entwurf

JSON Schema Draft 2020-12. Der Entwurf ist bewusst strikt
(`additionalProperties: false`): Neue Felder kommen über eine
Schema-Minor-Version, nicht über stilles Mitführen. Die Invarianten in §11,
die JSON Schema nicht ausdrücken kann (Fingerprints, Formel-Reproduktion,
Kontextbindung), sind Teil des Vertrags und werden vom Validator geprüft.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://example.invalid/ccer-v3/1.0.0-draft.1/record.schema.json",
  "title": "CCER V3 record (draft)",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "schema_id", "schema_version", "record_id", "record_version",
    "supersedes_record_id", "record_status", "created_at",
    "commander_oracle_id", "commander_oracle_facts_digest",
    "card_oracle_id", "card_oracle_facts_digest",
    "rubric_version", "bracket", "strategy", "table_size",
    "record_fingerprint",
    "k1", "k2", "k3", "k4", "component_status", "h", "h_formula_version",
    "holistic", "rater", "evidence", "g", "g_formula_version",
    "g_evidence_status", "slot_priority", "non_score"
  ],
  "properties": {
    "schema_id": { "const": "ccer-v3" },
    "schema_version": { "type": "string", "pattern": "^\\d+\\.\\d+\\.\\d+(-[0-9A-Za-z.-]+)?$" },
    "record_id": { "type": "string", "format": "uuid" },
    "record_version": { "type": "integer", "minimum": 1 },
    "supersedes_record_id": { "type": ["string", "null"], "format": "uuid" },
    "record_status": { "enum": ["ACTIVE", "SUPERSEDED", "STALE_ORACLE", "WITHDRAWN"] },
    "created_at": { "type": "string", "format": "date-time" },
    "commander_oracle_id": { "type": "string", "format": "uuid" },
    "commander_oracle_facts_digest": { "$ref": "#/$defs/sha256" },
    "card_oracle_id": { "type": "string", "format": "uuid" },
    "card_oracle_facts_digest": { "$ref": "#/$defs/sha256" },
    "rubric_version": { "type": "string", "minLength": 1 },
    "bracket": { "type": "integer", "minimum": 1, "maximum": 5 },
    "strategy": {
      "type": "object", "additionalProperties": false,
      "required": ["id", "version"],
      "properties": {
        "id": { "type": "string", "minLength": 1 },
        "version": { "type": "string", "minLength": 1 }
      }
    },
    "table_size": { "type": "integer", "minimum": 4, "maximum": 8 },
    "record_fingerprint": { "$ref": "#/$defs/sha256" },
    "k1": { "$ref": "#/$defs/kPos" },
    "k2": { "$ref": "#/$defs/kPos" },
    "k4": { "$ref": "#/$defs/kPos" },
    "k3": { "type": ["number", "null"], "minimum": -40, "maximum": 40 },
    "component_status": { "$ref": "#/$defs/channelStatus" },
    "h": { "type": ["number", "null"], "minimum": 0, "maximum": 100, "multipleOf": 5 },
    "h_formula_version": { "type": ["string", "null"] },
    "holistic": {
      "type": "object", "additionalProperties": false,
      "required": ["verdict", "score", "rationale_code"],
      "properties": {
        "verdict": { "type": ["string", "null"],
          "enum": ["STRONG_FIT", "FIT", "MARGINAL", "POOR_FIT", "UNSUITABLE", null] },
        "score": { "type": ["number", "null"], "minimum": 0, "maximum": 100 },
        "rationale_code": { "type": ["string", "null"] }
      }
    },
    "rater": {
      "type": "object", "additionalProperties": false,
      "required": ["rater_pseudonym", "model_family", "model_version_class",
                   "blind", "rated_at", "panel_id", "wave_id"],
      "properties": {
        "rater_pseudonym": { "type": "string", "minLength": 1 },
        "model_family": { "type": "string", "minLength": 1 },
        "model_version_class": { "type": ["string", "null"] },
        "blind": { "type": "boolean" },
        "rated_at": { "type": "string", "format": "date-time" },
        "panel_id": { "type": ["string", "null"] },
        "wave_id": { "type": ["string", "null"] }
      }
    },
    "evidence": {
      "type": "object", "additionalProperties": false,
      "required": ["u", "p", "e"],
      "properties": {
        "u": { "$ref": "#/$defs/evidenceChannel" },
        "p": { "$ref": "#/$defs/evidenceChannel" },
        "e": { "$ref": "#/$defs/evidenceChannel" }
      }
    },
    "g": { "type": ["number", "null"] },
    "g_formula_version": { "type": ["string", "null"] },
    "g_evidence_status": {
      "enum": ["MISSING", "PARTIAL", "CONTRADICTORY", "NEUTRAL", "NEGATIVE", "POSITIVE"]
    },
    "slot_priority": {
      "type": "object", "additionalProperties": false,
      "required": ["tier", "rank", "basis", "version", "computed_at"],
      "properties": {
        "tier": { "type": ["string", "null"],
          "enum": ["CORE", "HIGH", "MEDIUM", "LOW", "CUT_CANDIDATE", null] },
        "rank": { "type": ["integer", "null"], "minimum": 1 },
        "basis": { "type": ["string", "null"],
          "enum": ["H", "HOLISTIC", "G", "COMBINED_DECLARED", "MANUAL_DECLARED", null] },
        "version": { "type": ["string", "null"] },
        "computed_at": { "type": ["string", "null"], "format": "date-time" }
      }
    },
    "non_score": { "$ref": "#/$defs/nonScore" }
  },
  "$defs": {
    "sha256": { "type": "string", "pattern": "^sha256:[0-9a-f]{64}$" },
    "kPos": { "type": ["number", "null"], "minimum": 0, "maximum": 100 },
    "channelStatus": {
      "enum": ["MISSING", "NEUTRAL", "INADMISSIBLE", "CONTRADICTORY", "NEGATIVE", "POSITIVE"]
    },
    "evidenceChannel": {
      "type": "object", "additionalProperties": false,
      "required": ["status", "snapshot_id", "snapshot_seq", "source",
                   "source_fingerprint", "evidence_fingerprint",
                   "n", "N", "estimate", "interval", "q_factor",
                   "uncertainty", "contradiction_refs"],
      "properties": {
        "status": { "$ref": "#/$defs/channelStatus" },
        "snapshot_id": { "type": ["string", "null"] },
        "snapshot_seq": { "type": ["integer", "null"], "minimum": 0 },
        "source": {
          "type": "object", "additionalProperties": false,
          "required": ["kind", "name_code", "retrieved_at"],
          "properties": {
            "kind": { "type": ["string", "null"],
              "enum": ["CORPUS", "REGISTRY", "SURVEY", "EXPERT", "OTHER_DECLARED", null] },
            "name_code": { "type": ["string", "null"] },
            "retrieved_at": { "type": ["string", "null"], "format": "date-time" }
          }
        },
        "source_fingerprint": { "anyOf": [{ "$ref": "#/$defs/sha256" }, { "type": "null" }] },
        "evidence_fingerprint": { "anyOf": [{ "$ref": "#/$defs/sha256" }, { "type": "null" }] },
        "n": { "type": ["integer", "null"], "minimum": 0 },
        "N": { "type": ["integer", "null"], "minimum": 0 },
        "estimate": { "type": ["number", "null"] },
        "interval": {
          "type": "object", "additionalProperties": false,
          "required": ["low", "high", "level", "method"],
          "properties": {
            "low": { "type": ["number", "null"] },
            "high": { "type": ["number", "null"] },
            "level": { "type": ["number", "null"], "exclusiveMinimum": 0, "exclusiveMaximum": 1 },
            "method": { "type": ["string", "null"] }
          }
        },
        "q_factor": { "type": ["number", "null"], "minimum": 0 },
        "uncertainty": {
          "type": "object", "additionalProperties": false,
          "required": ["kind", "magnitude", "note_code"],
          "properties": {
            "kind": { "enum": ["SAMPLING", "MEASUREMENT", "MODEL", "MIXED", "UNKNOWN"] },
            "magnitude": { "type": ["number", "null"], "minimum": 0 },
            "note_code": { "type": ["string", "null"] }
          }
        },
        "contradiction_refs": {
          "type": "array",
          "items": { "$ref": "#/$defs/sha256" }
        }
      }
    },
    "nonScore": {
      "type": "object", "additionalProperties": false,
      "required": ["simulation", "price", "ownership"],
      "properties": {
        "simulation": {
          "type": "object", "additionalProperties": false,
          "required": ["run_id", "engine_pin", "metric_code", "value", "n_games", "computed_at"],
          "properties": {
            "run_id": { "type": ["string", "null"] },
            "engine_pin": { "type": ["string", "null"] },
            "metric_code": { "type": ["string", "null"] },
            "value": { "type": ["number", "null"] },
            "n_games": { "type": ["integer", "null"], "minimum": 0 },
            "computed_at": { "type": ["string", "null"], "format": "date-time" }
          }
        },
        "price": {
          "type": "object", "additionalProperties": false,
          "required": ["amount", "currency", "snapshot_id", "retrieved_at"],
          "properties": {
            "amount": { "type": ["number", "null"], "minimum": 0 },
            "currency": { "type": ["string", "null"], "pattern": "^[A-Z]{3}$" },
            "snapshot_id": { "type": ["string", "null"] },
            "retrieved_at": { "type": ["string", "null"], "format": "date-time" }
          }
        },
        "ownership": {
          "type": "object", "additionalProperties": false,
          "required": ["owned", "quantity_class", "as_of"],
          "properties": {
            "owned": { "type": ["boolean", "null"] },
            "quantity_class": { "type": ["string", "null"],
              "enum": ["ZERO", "ONE", "MULTIPLE", null] },
            "as_of": { "type": ["string", "null"], "format": "date-time" }
          }
        }
      }
    }
  }
}
```

Anmerkung: `"format": "uuid"` neben `type: ["string", "null"]` (bei
`supersedes_record_id`) ist von Validatoren unterschiedlich streng
behandelt; der Vertrags-Validator prüft UUID-Form nur bei Nicht-`null`
(Invariant V-02). Ebenso ist `h.multipleOf: 5` Entwurfs-Annahme aus V2.

## 6. Status-Codes

### 6.1 Kanal-/Evidenzstatus (U, P, E, Komponenten, G-Basis)

Sechs getrennt kodierte Zustände — sie dürfen nirgends zusammengelegt
werden, insbesondere nicht in Auswertungen („fehlend oder neutral“ ist
verboten; jede Kategorie wird einzeln gezählt und ausgewiesen):

| Code | Bedeutung | Wertfelder |
|---|---|---|
| `MISSING` | Keine Evidenz vorhanden/erhoben. | alle `null` |
| `NEUTRAL` | Evidenz vorhanden, nach Rubrik neutral. | vorhanden |
| `INADMISSIBLE` | Evidenz vorhanden, Verwendung unzulässig. | `null` (nicht kopieren), Herkunftsart bleibt |
| `CONTRADICTORY` | Quellen widersprechen sich. | Schätzwert `null`, `contradiction_refs` Pflicht |
| `NEGATIVE` | Evidenz vorhanden, Richtung negativ. | vorhanden |
| `POSITIVE` | Evidenz vorhanden, Richtung positiv. | vorhanden |

Für `component_status` gilt dieselbe Liste mit der Bedeutung: warum
Komponenten fehlen (`MISSING`/`INADMISSIBLE`/`CONTRADICTORY`) bzw. dass sie
vollständig vorliegen. Liegen alle Komponenten vor, trägt
`component_status` den von der Rubrik definierten Vollständigkeits-Code;
solange die Rubrik keinen eigenen Code definiert, ist das `NEUTRAL` im
Sinne von „kein Mangel“ — diese Doppelbedeutung ist ein offener Punkt
(§13) und vor dem Pilot aufzulösen, weil sie §6.1 sonst verwässert.

`g_evidence_status` ergänzt `PARTIAL` (mindestens ein Kanal
`MISSING`/`INADMISSIBLE`, aber G nach Formel bildbar). `PARTIAL` ist nur
für G zulässig, nie für einen Einzelkanal.

### 6.2 Datensatzstatus

| Code | Bedeutung |
|---|---|
| `ACTIVE` | Aktuelle Version der Aussage. |
| `SUPERSEDED` | Durch neuere `record_version` ersetzt; bleibt lesbar. |
| `STALE_ORACLE` | Facts-Digest hat sich geändert; Re-Adjudikation ausstehend (§9.2). |
| `WITHDRAWN` | Zurückgezogen (z. B. Fehlimport); bleibt als Grabstein lesbar, wird in keiner Auswertung gezählt. |

## 7. Ableitungsregeln

### 7.1 Snapshot-Bindung je Kanal

Jeder Kanalwert gehört zu genau einer `snapshot_id`. Ein Kanal, dessen
Werte aus zwei Snapshots gemischt wären, ist ungültig; Mischen ist nur über
eine deklarierte, versionierte Fusionsregel erlaubt, die dann selbst eine
neue Snapshot-ID erzeugt.

### 7.2 H

H wird ausschließlich aus K1–K4 nach der versionierten Formel berechnet.
Fehlt eine Komponente (`null`), ist `h = null`. H wird nie aus dem
holistischen Urteil, G, U/P/E, Preis, Besitz oder Simulation abgeleitet
oder „korrigiert“.

### 7.3 G

G wird ausschließlich aus U/P/E nach der versionierten Formel (inkl.
q-Faktoren) berechnet. Kanäle mit `MISSING`/`INADMISSIBLE` tragen nichts
bei und werden nicht durch andere Kanäle ersetzt; ob G bei Teil-Lage
bildbar ist, entscheidet die Formel — der Vertrag erzwingt nur:
`g_evidence_status` weist die Lage ehrlich aus (`PARTIAL` statt scheinbar
vollständig), und bei keinem verwertbaren Kanal ist `g = null` mit
`g_evidence_status = MISSING`.

### 7.4 Slot-Priorität

Eigene Ableitung mit eigener Version und deklarierter Basis (§4.6). Sie darf
H, holistisches Urteil und G als Eingaben deklarieren, aber nie Preis,
Besitz oder Simulation. Eine Änderung der Priorisierungsregel erzeugt neue
Prioritäten als neue Datensatz-Versionen, keine stillen Umsortierungen.

## 8. Nicht-Score-Felder (Simulation, Preis, Besitz)

| Block | Inhalt | Regel |
|---|---|---|
| `non_score.simulation` | Lauf-ID, Engine-Pin, Metrik-Code, Wert, Spielezahl, Zeitpunkt | Nur Referenz/Anzeige. Kein Eingang in K/H/G/holistisch/Slot. Ohne Engine-Pin ist ein Simulationswert wertlos und wird nicht gespeichert (`value = null`). |
| `non_score.price` | Betrag, Währung, Snapshot-ID, Zeitpunkt | Nur Anzeige. Preis ist nie ein Qualitäts- oder Prioritätssignal. Ohne Snapshot/Zeitpunkt kein Betrag. |
| `non_score.ownership` | `owned` (bool/`null`), Mengenklasse, Stand | **Besitz ist kein Score-Eingang.** Gespeichert wird höchstens die grobe Klasse, nie Eigentümer, nie Sammlung, nie Lagerort. Standard ist `null` (nicht erhoben); Erhebung nur, wenn ein deklarierter Zweck es verlangt (§10). |

Ein Leser, der Scores verarbeitet, muss den `non_score`-Block ignorieren
können, ohne dass sich irgendein Score ändert (Test: Scores mit und ohne
`non_score`-Inhalt sind identisch).

## 9. Änderungs- und Konsistenzregeln

### 9.1 Atomare Snapshot-Ersetzung

- Ein neuer Snapshot einer Quelle ersetzt den alten **atomar**: Entweder
  sind alle Kanalwerte des neuen Snapshots sichtbar oder keine. Teilweise
  ersetzte Snapshots (halbe Quelle neu, halbe alt) sind verboten.
- Ersetzung erfolgt per Compare-and-Swap auf `(source.name_code,
  snapshot_seq)`: Akzeptiert wird nur `snapshot_seq` größer als der
  aktuelle Stand derselben Quelle. Gleicher Seq mit anderem Inhalt =
  Konflikt, Abbruch, Protokoll — kein Überschreiben.
- Während der Ersetzung lesende Prozesse sehen den alten oder den neuen
  Stand, nie eine Mischung. Die Ersetzung erzeugt neue Datensatz-Versionen
  (§9.3); sie editiert keine bestehenden Datensätze.
- Veraltete Antworten (kleinere Seq, anderer Kontext) werden verworfen
  (§3.1), auch wenn sie später eintreffen.

### 9.2 Oracle-Text-Änderung → Re-Adjudikation

- Weicht der aktuelle Facts-Digest von Karte oder Commander vom
  gespeicherten Digest ab, wird der Datensatz `STALE_ORACLE`. Seine Werte
  bleiben historisch lesbar, zählen aber in keiner aktuellen Auswertung.
- Re-Adjudikation heißt: neues Urteil auf dem neuen Digest, neue
  `record_version`, `supersedes_record_id` auf den stale Datensatz,
  Rater-Provenienz neu. Es gibt kein „Digest aktualisieren und Werte
  behalten“.
- Dasselbe gilt bei Rubrik-Majorwechsel: alte Werte werden nicht in die
  neue Rubrik „mitgenommen“, sondern neu erhoben oder als historisch
  ausgewiesen.

### 9.3 Historische Urteile unveränderlich, Korrekturschicht als neue Version

- Ein geschriebener Datensatz wird nie editiert oder gelöscht. Korrektur,
  Re-Adjudikation, Snapshot-Ersetzung und Prioritätsänderung erzeugen je
  eine neue `record_version` mit `supersedes_record_id`; der Vorgänger
  wechselt auf `SUPERSEDED` (bzw. bleibt `STALE_ORACLE`/`WITHDRAWN`).
- Die Kette `record_version` + `supersedes_record_id` muss lückenlos und
  zyklenfrei sein; genau eine Version je Aussage ist `ACTIVE`.
- Korrekturgrund ist ein Code aus der Rubrik-Liste (kein Freitext mit
  privaten Daten); das Feld dafür (`correction_reason_code`) ist vor dem
  Pilot ins Schema aufzunehmen (offene Punkte).

## 10. Privacy

1. **Keine privaten Daten** im Datensatz: keine Namen, E-Mails, Account-IDs,
   IP-Adressen, Geräte-IDs, privaten Pfade/URLs, Freitext-Kommentare mit
   Personenbezug. Begründungen laufen über Codes (`rationale_code`,
   `note_code`), nicht über Freitext.
2. **Rater anonymisiert:** nur Pseudonym + Modellfamilie (+ Versionsklasse)
   + Blind-Flag + Zeitpunkt. Die Zuordnung Pseudonym → Person/Deployment
   liegt, wenn überhaupt, außerhalb dieses Datenbestands und wird nie mit
   exportiert.
3. **Keine Besitzdaten im Score:** Besitz ist höchstens grobe Klasse im
   `non_score`-Block (§8), Standard `null`, nie Eingang in irgendeine
   Ableitung, nie Filter, der Scores verändert. Auswertungen, die Besitz
   anzeigen, müssen Score und Besitz sichtbar trennen.
4. **Quellen ohne Geheimnisse:** `source.name_code` ist ein Registry-Code;
   Zugangsdaten, Tokens oder signierte URLs gehören nie in den Datensatz.
5. Export = Datensatz ohne `non_score.ownership`, sofern der Empfänger den
   Besitz-Block nicht ausdrücklich und zweckgebunden braucht.

## 11. Invarianten (Validator-Pflichten)

| ID | Invariante |
|---|---|
| V-01 | Alle Pflichtfelder vorhanden; kein unbekannter Wert als `0`/Leerstring kodiert. `null` nur, wo die Feldtabelle es erlaubt. |
| V-02 | Oracle-IDs und `record_id` sind UUIDs; Digests/Fingerprints matchen `sha256:<64 Hex>`. |
| V-03 | `table_size` ∈ {4,5,6,7,8} als Einzelwert; `bracket` ∈ 1–5; Kontext vollständig. |
| V-04 | `record_fingerprint` reproduziert sich aus Kontext + Karten-ID + Digests + Rubrikversion. |
| V-05 | `h` reproduziert sich aus K1–K4 nach `h_formula_version`; fehlt eine Komponente, ist `h = null` und `h_formula_version = null`. |
| V-06 | Kanalstatus-Konsistenz (§4.4): `MISSING`/`INADMISSIBLE` ⇒ Wertfelder `null`; `NEUTRAL`/`NEGATIVE`/`POSITIVE` ⇒ Snapshot + Quelle + Fingerprints vorhanden; `CONTRADICTORY` ⇒ `estimate = null` und `contradiction_refs` nicht leer. |
| V-07 | `n`/`N`: beide `null` oder beide gesetzt mit `0 ≤ n ≤ N`. |
| V-08 | Intervall: `low`/`high`/`level`/`method` alle `null` oder alle gesetzt mit `low ≤ high`. |
| V-09 | `g = null` ⇔ `g_formula_version = null`; kein verwertbarer Kanal ⇒ `g = null`, `g_evidence_status = MISSING`; Teil-Lage ⇒ `PARTIAL` (sofern G bildbar). |
| V-10 | Slot-Priorität: `tier = null` ⇔ `basis`/`version`/`computed_at` `null`; `rank` nur mit `tier`. |
| V-11 | Versionskette: `record_version = 1` ⇔ `supersedes_record_id = null`; genau ein `ACTIVE` je Aussage; keine Zyklen. |
| V-12 | Kontextbindung beim Import (§3.1) und Snapshot-CAS (§9.1) eingehalten; verworfene Antworten protokolliert. |
| V-13 | `non_score`: Simulationswert nur mit Engine-Pin; Preis nur mit Snapshot + Zeitpunkt; Besitz nur als Klasse, nie als Identität. |
| V-14 | Privacy-Scan: kein Feld enthält Namen/E-Mails/Tokens/private Pfade; Rater nur Pseudonym + Familie + Blind-Flag + Zeitpunkt. |
| V-15 | Dubletten: gleicher `record_fingerprint` + gleiche `record_version` mit abweichenden Werten = Konflikt (Abbruch), nicht zweite Stimme. Identische Evidenz (`evidence_fingerprint`) zählt einmal. |

## 12. Migration V2 / V2C → V3

**Keine Übernahme ohne neuen Pilot.** V2/V2C-Werte werden nicht in V3
importiert, nicht umgerechnet und nicht als V3-Datensätze umetikettiert.
Begründung: V2 ist als provisorisch, einzel-rater- und
kalibrierungs-offen ausgewiesen; V3 ändert Kontextbindung (Tischgröße
getrennt statt 6–8-Aggregat), Evidenzstruktur (U/P/E mit Snapshot-Bindung)
und Provenienz (Blind-Flag, Fingerprints). Eine Übernahme würde genau die
Eigenschaften vortäuschen, die V3 erst herstellen soll.

| V2/V2C-Element | V3-Behandlung |
|---|---|
| K1–K4, H, Band | **Nicht übernehmen.** Höchstens als historischer Vergleich in einer getrennten, als V2 markierten Sicht referenzierbar. |
| Tischgröße „6–8“ (Aggregat) | Nicht auf 6/7/8 aufteilen (das wäre erfundene Präzision). V3 erhebt je Tischgröße neu. |
| Rater-/Wellen-Angaben | Nur als Provenienz-Referenz der V2-Sicht; V3-Pseudonyme werden neu vergeben, keine Verknüpfung zur Re-Identifikation. |
| Oracle-IDs | Als Identitätsliste wiederverwendbar (welche Karten existieren), nicht als Wertübernahme. Digests werden für V3 neu berechnet. |
| Pilot-Diagnostik (ICC etc.) | Historischer Befund; V3-Pilot misst neu und darf V2-Zahlen nicht als Gate-Evidenz zitieren. |
| HOLD-/Status-Codes | Semantik wird in §6 neu festgelegt; keine Code-Übersetzungstabelle, die alte Zustände in neue „übersetzt“. |

Ablauf: (1) V3-Schema + Rubrikversion einfrieren, (2) neuer Pilot unter
V3-Bedingungen (getrennte Tischgrößen, blinde Rater, Snapshot-gebundene
U/P/E), (3) Gate-Auswertung des Piloten, (4) erst danach Entscheidung über
V3-Erhebung. Bis Schritt 4 existiert kein V3-Wert mit Produktionsanspruch.

## 13. Offene Punkte (vor Pilot zu entscheiden)

1. **U/P/E-Semantik:** Verbindliche Definition, Einheit und Neutralband je
   Kanal; q-Faktor-Definition, Bereich und Wirkung in der G-Formel.
2. **K1–K4/H:** Wertebereiche, 5er-Raster und H-Formel aus V2 bestätigen
   oder neu festlegen; Vollständigkeits-Code für `component_status`
   (§6.1-Doppelbedeutung auflösen).
3. **Partner-Commander:** `commander_oracle_id` (Einzel) vs.
   `commander_oracle_ids` (sortierte Liste) — Schema muss beides eindeutig
   regeln, inkl. Digest-Bildung über die Kombination.
4. **Panel-Modell:** Ein Datensatz je Rater (Entwurfsannahme) vs.
   Panel-Datensatz mit `raters[]`; Aggregationsregel und ihre Version.
5. **Facts-Digest:** Exakte Feldliste + Kanonisierung (Reihenfolge,
   Normalisierung, DFC-Gesichter, Legalitätsänderungen als Digest-Wechsel
   ja/nein).
6. **Korrekturgrund:** `correction_reason_code` ins Schema aufnehmen;
   Code-Liste festlegen.
7. **Quellen-Registry:** Wer vergibt `source.name_code`, welche Quellen sind
   zulässig, welche sind per se `INADMISSIBLE`.
8. **Snapshot-Sequenz:** Vergabestelle je Quelle; Verhalten bei
   Quellenwechsel (neue Sequenzlinie vs. Fortführung).
9. **Holistisches Urteil:** Enum-Stufen und ob `holistic.score` überhaupt
   erhoben wird; Trennung der Erhebung von H (Blindheit auch gegenüber H).
10. **Slot-Priorität:** Tier-Definitionen, Rang-Bindung (je Commander?
    je Strategie?), ob `MANUAL_DECLARED` zulässig ist.
11. **Besitz-Block:** Ob `non_score.ownership` überhaupt erhoben wird oder
    der Block leer bleibt (Privacy-Minimum wäre: nie erheben).
12. **Aufbewahrung:** Wie lange `SUPERSEDED`/`WITHDRAWN`-Versionen und
    Import-Verwerfungsprotokolle vorgehalten werden.

## 14. Beispiel (illustrativ, keine echten Werte)

Ein Datensatz mit fehlendem P-Kanal, neutralem E-Kanal und ohne
Nicht-Score-Inhalte — zeigt die `null`- und Status-Semantik:

```json
{
  "schema_id": "ccer-v3",
  "schema_version": "1.0.0-draft.1",
  "record_id": "00000000-0000-4000-8000-000000000001",
  "record_version": 1,
  "supersedes_record_id": null,
  "record_status": "ACTIVE",
  "created_at": "2026-12-12T18:45:00Z",
  "commander_oracle_id": "00000000-0000-4000-8000-0000000000c1",
  "commander_oracle_facts_digest": "sha256:00000000000000000000000000000000000000000000000000000000000000c1",
  "card_oracle_id": "00000000-0000-4000-8000-0000000000a1",
  "card_oracle_facts_digest": "sha256:00000000000000000000000000000000000000000000000000000000000000a1",
  "rubric_version": "ccer-rubric/3.0.0-draft",
  "bracket": 3,
  "strategy": { "id": "EXAMPLE-STRATEGY", "version": "0.1.0" },
  "table_size": 4,
  "record_fingerprint": "sha256:00000000000000000000000000000000000000000000000000000000000000f1",
  "k1": 70, "k2": 55, "k3": 0, "k4": 60,
  "component_status": "NEUTRAL",
  "h": 60,
  "h_formula_version": "h-formula/0.1.0-draft",
  "holistic": { "verdict": "FIT", "score": null, "rationale_code": "EXAMPLE" },
  "rater": {
    "rater_pseudonym": "rater-0001",
    "model_family": "EXAMPLE-FAMILY",
    "model_version_class": null,
    "blind": true,
    "rated_at": "2026-12-12T18:40:00Z",
    "panel_id": null,
    "wave_id": null
  },
  "evidence": {
    "u": {
      "status": "POSITIVE",
      "snapshot_id": "snap-example-1", "snapshot_seq": 1,
      "source": { "kind": "CORPUS", "name_code": "EXAMPLE-CORPUS",
                  "retrieved_at": "2026-12-12T18:00:00Z" },
      "source_fingerprint": "sha256:0000000000000000000000000000000000000000000000000000000000000011",
      "evidence_fingerprint": "sha256:0000000000000000000000000000000000000000000000000000000000000012",
      "n": 30, "N": 100, "estimate": 0.3,
      "interval": { "low": 0.22, "high": 0.39, "level": 0.95, "method": "EXAMPLE" },
      "q_factor": 0.8,
      "uncertainty": { "kind": "SAMPLING", "magnitude": 0.045, "note_code": null },
      "contradiction_refs": []
    },
    "p": {
      "status": "MISSING",
      "snapshot_id": null, "snapshot_seq": null,
      "source": { "kind": null, "name_code": null, "retrieved_at": null },
      "source_fingerprint": null, "evidence_fingerprint": null,
      "n": null, "N": null, "estimate": null,
      "interval": { "low": null, "high": null, "level": null, "method": null },
      "q_factor": null,
      "uncertainty": { "kind": "UNKNOWN", "magnitude": null, "note_code": null },
      "contradiction_refs": []
    },
    "e": {
      "status": "NEUTRAL",
      "snapshot_id": "snap-example-2", "snapshot_seq": 3,
      "source": { "kind": "REGISTRY", "name_code": "EXAMPLE-REGISTRY",
                  "retrieved_at": "2026-12-12T18:05:00Z" },
      "source_fingerprint": "sha256:0000000000000000000000000000000000000000000000000000000000000021",
      "evidence_fingerprint": "sha256:0000000000000000000000000000000000000000000000000000000000000022",
      "n": 0, "N": 50, "estimate": 0.0,
      "interval": { "low": null, "high": null, "level": null, "method": null },
      "q_factor": 0.5,
      "uncertainty": { "kind": "MEASUREMENT", "magnitude": null, "note_code": null },
      "contradiction_refs": []
    }
  },
  "g": 0.18,
  "g_formula_version": "g-formula/0.1.0-draft",
  "g_evidence_status": "PARTIAL",
  "slot_priority": { "tier": null, "rank": null, "basis": null,
                     "version": null, "computed_at": null },
  "non_score": {
    "simulation": { "run_id": null, "engine_pin": null, "metric_code": null,
                    "value": null, "n_games": null, "computed_at": null },
    "price": { "amount": null, "currency": null, "snapshot_id": null,
               "retrieved_at": null },
    "ownership": { "owned": null, "quantity_class": null, "as_of": null }
  }
}
```

Beachte: `k3: 0` (explizit neutral beurteilt) vs. P-Kanal `null`/`MISSING`
(unbekannt) vs. E-Kanal `n: 0, N: 50` (echtes Null-Ergebnis bei vorhandener
Evidenz) — drei verschiedene Aussagen, drei verschiedene Kodierungen.

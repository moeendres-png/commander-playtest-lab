# CCER Phase B / B2 Zusatzlane — #2325-P1-Fix-Spezifikation

| | |
|---|---|
| Stand | 2026-12-12 |
| Gegenstand | Schließung der 5 P1 aus `phase-b-datenvertrag-review.md` (PR #2325, Head `6f4030ab60c5982338c9137771fe2a9683eb64d0`, Base `7e24e108`) |
| Maßstab | `phase-b-datenvertrag-final.md` (`CPL-CCER-V3-HYBRID/2.0.0`, Schema `ccer-v3-hybrid`/`2.0.0`), insb. §1.2, §2, §3, §8–§9. Diese Datei spezifiziert die dort referenzierten, aber nicht ausgeführten Teile §10.1–§10.5, §11, §12 als umsetzbare Fix-Vorgabe. |
| Status | **Spezifikation, keine Implementierung, kein Push, kein Merge.** Alle Tests unten sind spezifiziert, **NOT_RUN**. Kalibrierung bleibt **NOT_ESTABLISHED**, Produktion **BLOCKED**. |
| Geltung | Bei Widerspruch zwischen Review-era-Parametern (Kontextfaktoren als Primärmodell, P-Mindest-n 200, U positive-only, `G = H`) und dem B2-Finalvertrag gilt der Finalvertrag. Abweichungen B1↔B2 sind in §9 als Freeze-Reconciliation offen ausgewiesen, nicht still entschieden. |

> **Grundsatz:** Unbekannt ist `null`, niemals `0`. Jede P1-Schließung
> ist erst geschlossen, wenn der zugehörige Fail-before-Test (§7) auf
> Head `6f4030ab` fehlschlägt und nach dem Fix besteht. Ein Fix ohne
> diesen Nachweis ist eine Behauptung, kein Fix.

---

## 0. Parameterdelta Prototyp → Fix-Ziel (verbindlich)

| Punkt | #2325-Prototyp (Review) | Fix-Ziel (B2-Finalvertrag) |
|---|---|---|
| Kontext | `cohort="B3"`-String, Caller-`context_factor` ∈ {0; 0,25; 0,5; 1,0} | Exakter Join (Karte, Commander-Menge, Bracket, Strategie id+Version, `pod_size` 4–8 Einzelwert); kein Transfer im Primärmodell; Faktoren nur deklarierte `-TRANSFER-SENS`-Sensitivität |
| Caller-Behauptungen | `context_factor`, `reliability_factor`, `quality` entscheiden | Alle drei Felder **verboten** (`additionalProperties: false`); Ableitung aus Fit-/Registry-Feldern oder gar nicht |
| U | positive-only, rohes `n_decks ≥ 100`, U=0 zählt „qualifying“ | Bedingt symmetrisch, `effective_n ≥ 100`, Prior 50 auf `p_role` mit Provenienz, Beta-95 %-Intervall, Sättigung ±20 pp; ohne Auswahlbeleg ist U=0 `CENSORED_ZERO`, nicht beitragend |
| P | Mindest-n 200/Arm, Pilotkonzentration ≤ 15 % bekannt | **≥ 300 Spiele/Arm**, ≥ 25 Decks, ≥ 20 Piloten, Konzentration ≤ 15 % bekannt, nur Matched-Winrate, Qualitätsdeckel `q_P ≤ 0,5` aus Registry, kein zusätzliches `n/(n+200)`-Shrinkage |
| Q | ≥ 2 Quellen (String-Identität), `quality`-Sieger bei Widerspruch | ≥ 2 unabhängige Registry-Quellen (verschiedene `source`, `lineage`, `independence_group`), `q_i` aus `assessment`-Enum abgeleitet, `Q = t·Σq_i/(n+2)`, Primärmodell `t = 1` |
| Δ/G ohne Evidenz | `combine(55, [])` ⇒ `delta=0.0, G=55` | Kein beitragender Kanal ⇒ **`delta = null`, `g = null`, `g_status = BLIND_ONLY`**; H getrennt |
| Rundung | `round()` banker's 4 dp im Pfad, `round5_half_up` toter Code | Keine Zwischenrundung; nur H und G Half-up aufs 5er-Raster; H-Rasterverstoß = Ablehnung |
| Sensitivität | Zweite Implementierung (`deck_fit_sensitivity._delta`), stilles Überspringen | Nur Config-Varianten + Eingabe-Ablationen derselben reinen Funktion, fail-closed |
| Applied Run | `summary.json`/`sensitivity.json` ohne Generator/Eingaben/Hashes | Generator + Eingaben + Hashes + Freeze-/Config-Version sind Pflichtbestandteil (§5) |

Alte Applied-Run-Zahlen (7.978 Karten; Δ≠0 TAM 115 / Chulane 1.028;
Chulane-U-„OK“ 5.188, davon 4.160 Δ=0) sind nach dem Fix **nicht
fortschreibbar**: Kontextbindung, `CENSORED_ZERO` und P-Gates ändern
Zähler und Nenner. Sie werden als `SUPERSEDED` markiert, nicht
vergleichend weiterverwendet.

---

## 1. Zielarchitektur: eine reine Funktion (§11)

### 1.1 Signatur und Reinheit

```
evaluate(record, config, manifest) -> result
```

- `record`: typisierter Zieldatensatz nach Finalvertrag §9.1/§9.2.
- `config`: unveränderliches, versioniertes Config-Objekt (§1.2).
- `manifest`: eingefrorenes Snapshot-/Registry-Manifest (§2.3).
- Kein I/O, keine Uhr, kein Zufall, keine globalen Mutationen, keine
  Umgebungsvariablen. Gleiche Eingabe ⇒ byte-identisches Ergebnis
  (kanonisches JSON: sortierte Schlüssel, `-0.0 → 0.0`, keine
  gerundeten Strings statt Zahlen).
- Applied Run und Sensitivität sind **Aufrufer**, keine Rechner:
  Sie laden Eingaben, rufen `evaluate` je Datensatz, aggregieren
  Zähler. Jede Formelzeile außerhalb von `evaluate` (Gewichte, Kappe,
  Shrinkage, Intervall, Dedup) ist ein Defekt. Grep-Gate im PR:
  `WEIGHTS`/`CAP`/Formelkonstanten existieren nur im Config-/
  Kernmodul; `deck_fit_sensitivity.py` enthält keine eigene
  Δ-Arithmetik mehr (`_delta` wird gelöscht, nicht umbenannt).

### 1.2 Config-Objekt (§10.5)

- Frozen Dataclass (oder gleichwertig unveränderlich); Felder:
  `freeze_id`, Gewichte (1,5/2,0/0,5), Kappe ±4, Mindest-n
  (U `effective_n ≥ 100`; P 300/Arm, 25 Decks, 20 Piloten,
  Konzentration ≤ 0,15), U-Prior 50, U-Sättigung 0,20, P-Skala
  0,10, `quality_class → q_P`-Tabelle (alle Werte ≤ 0,5),
  `assessment → q_i`-Tabelle, Q-Shrinkage `+2`, Kontextmodus
  (`STRICT` primär; `TRANSFER` nur mit Suffix `-TRANSFER-SENS`).
- `config_hash = sha256:` + Hash der kanonischen Config-Serialisierung.
  Jedes Ergebnis trägt `freeze_id` + `config_hash` + `input_hash`.
- Keine öffentlichen Override-Kwargs (`usage_raw(min_n=…)`,
  `_combine(cap=…)`, mutierbares `WEIGHTS`-Dict werden entfernt bzw.
  privat und config-gebunden). Ein Parameterwechsel ist ein neues
  Config-Objekt mit neuer `freeze_id`; sonst ist er unmöglich, nicht
  nur unerwünscht (Review P2-3 wird damit mitgeschlossen).
- `record.freeze_id ≠ config.freeze_id` ⇒ Ablehnung des Datensatzes,
  kein stilles Weiterrechnen.

### 1.3 Ergebnis-Objekt (Audit-Trail Pflicht)

Mindestens: `h`, `u/p/q` (Wert oder `null`), Beiträge je Kanal,
`delta` (oder `null`), `g_roh`, `g`, `g_status`
(`BLIND_ONLY`/`H_MISSING`/`PARTIAL`/`COMPLETE`), Kanalstatus je Kanal
(§3.3), Zustandszählung (4 getrennte Zähler, §3.2), **alle** Signale
inkl. verworfener mit Zustand + Grundcode (§6.4), `freeze_id`,
`config_hash`, `input_hash`. Kein Ergebnis ohne verworfene Signale;
`dropped_duplicate_sources` als nackte ID-Liste entfällt.

---

## 2. P1-1 — Kontext- und Snapshot-Bindung

**Ist (Review-Probe):** `Signal` ohne Oracle-IDs, Bracket nur
hartcodierter String, keine Tischgröße/Strategie/Schema-Version/
Snapshot/`retrieved_at`/Fingerprints; Q mit `context_factor=1.0`
wird ohne prüfbaren Fit akzeptiert; „4–8P reference“ im README-UI-
Konzept; „Bracket fehlt ⇒ Faktor 0,25“.

### 2.1 Soll: Schema und Join

1. Ziel- und Signal-Objekte exakt nach Finalvertrag §9.1/§9.2.
   Pflicht u. a.: `card_oracle_id`/`card_digest`,
   `commander_oracle_ids` (sortiert, 1–2) + `commander_digest`,
   `bracket` int 1–5, `strategy{id,version}`, `pod_size` int 4–8,
   je Signal `channel`, `oracle_id`, `digest`, `source`, `snapshot
   {id,seq,digest}`, `family` (kanal-qualifiziert, §6.2), `lineage`,
   `commander`, `bracket`, `strategy`, `pod_size`, `num`, `den`,
   `effective_n`, `retrieved_at` (RFC 3339 UTC), `eligibility
   {declared,reason_code}` plus Kanal-Zusatzfelder (U: `p_role` +
   Provenienz, `cohort_brackets`, `selection_opportunity`; P:
   Arm-Felder, `distinct_decks/pilots`, `max_pilot_share`, `method`,
   `quality_class`; Q: `assessment`, `independence_group`).
2. **Join exakt oder gar nicht:** `JOINED` nur bei Übereinstimmung
   aller Schlüssel (Karten-ID+Digest, Commander-Menge, Bracket,
   Strategie id+Version, `pod_size`). `null`/Abweichung ⇒ nicht
   `JOINED`, Beitrag `null`, Grundcode (`NOT_JOINED_POD`,
   `NOT_JOINED_BRACKET`, `NOT_JOINED_STRATEGY`, `NOT_JOINED_COMMANDER`,
   `NOT_JOINED_CARD`). Kein Diskontieren im Primärmodell.
3. **Aggregat-Kontexte sind Validierungsfehler:** `pod_size` als
   `"4-8"`/Bereich/Liste, `cohort_brackets ≠ {bracket}` (insb. B3
   gepoolt), fehlender Bracket im Ziel ⇒ Ablehnung bzw. Signal nicht
   `JOINED` — niemals Faktor 0,25. README-UI-Konzept „4–8P
   reference“ wird gestrichen oder als verbotenes Aggregat markiert.
4. **Caller-Felder verboten:** `context_factor`, `quality`,
   `reliability_factor` (sowie `price`, `ownership`, `simulation`,
   `salt`, `views`) sind unbekannte Zusatzfelder ⇒ Ablehnung des
   Datensatzes (`additionalProperties: false` auf jeder Ebene).
   T28–T30 (Invarianz durch Ignorieren) werden zu Ablehnungstests
   umgeschrieben — Ignorieren beweist keinen Ausschluss (P2-6).
5. **Eligibility wird nachgerechnet:** `eligibility.declared` ist
   Import-Behauptung; Abweichung zur Nachrechnung ⇒ Signal
   `INADMISSIBLE`, Grund `ELIGIBILITY_MISMATCH`, fail closed.
   Gleiches für `q_P` (aus `quality_class`), `q_i` (aus
   `assessment`), `selection_opportunity.proven` (aus den vier
   Belegfeldern + Manifest-Registrierung `COMPLETE_LIST_COHORT`).
6. **Strikte Typen:** Bool ist keine Zahl (`reliability_factor=True`,
   `pilot_concentration=False` waren akzeptiert); NaN/Inf/String in
   Zahlenfeldern, negative Zähler, `num > den`,
   `effective_n > den`, `lo > hi` ⇒ Validierungsfehler bzw.
   Signal unzulässig mit Grundcode. Kein Clamping als Reparatur.
   Untypisiertes `payload: dict` entfällt; fehlende Keys/falsche
   Typen sind Validierungsfehler, kein `KeyError`/`TypeError`.

### 2.2 Fingerprints

- `input_hash` = `sha256:` über kanonisches JSON des Datensatzes
  (sortierte Schlüssel, UTF-8, keine Float-Formatierungsfreiheit:
  Zahlen in definierter Repräsentation). Ändert sich ein
  Lineage-Feld, ändert sich der Hash — sonst ist er wertlos.
- Karten-`digest`/`commander_digest` sind Facts-Digests aus dem
  Snapshot; Digest-Abweichung zwischen Ziel und Signal ⇒ nicht
  `JOINED` (`NOT_JOINED_CARD`), nicht „ungefähr gleiche Karte“.

### 2.3 Snapshot-Manifest und CAS (§10.2)

Das Manifest ist Teil des Freeze und wird mit dem PR eingecheckt:

```
manifest = {
  freeze_id, manifest_hash,
  sources: [ { source, family, method, cohort_kind,
               snapshot: {id, seq, digest}, retrieved_at } ],
  registries: { families, lineages, independence_groups,
                quality_classes, assessments }
}
```

Akzeptanzregeln je Signal (alle fail closed, Grundcode im Ergebnis):

| Fall | Ergebnis |
|---|---|
| `source`/`family`/`lineage` nicht im Manifest/Registry | Signal `INADMISSIBLE`, `UNKNOWN_SOURCE`/`UNKNOWN_FAMILY`/`UNKNOWN_LINEAGE` |
| `snapshot.seq` < Manifest-Seq der Quelle | `INADMISSIBLE_SNAPSHOT_STALE` (alter Stand trägt nichts bei) |
| `snapshot.seq` = Manifest-Seq, `digest` ≠ Manifest-Digest | **Lauf-Abbruch** (`SNAPSHOT_CONFLICT`): gleicher Stand, anderer Inhalt ist ein Integritätsfehler, kein Signalproblem |
| `snapshot.seq` > Manifest-Seq | `INADMISSIBLE_SNAPSHOT_UNFROZEN` bis Manifest per Freeze-Update nachgezogen ist; kein stilles Mitlaufen neuerer Daten |
| Snapshot-Digest ≠ Hash des archivierten Snapshot-Inhalts | Lauf-Abbruch (`SNAPSHOT_DIGEST_MISMATCH`) |
| `retrieved_at` fehlt/nicht UTC/nicht parsbar | Validierungsfehler |

CAS beim Import/Manifest-Update: Ein Manifest-Update nennt den
erwarteten Vorgänger-`manifest_hash` (compare-and-swap); stimmt er
nicht, wird nichts geschrieben und der Konflikt berichtet.
`atomic_replace`/`verify_sha256` bleiben generische Helfer und werden
nicht als Snapshot-CAS ausgegeben (Review P3).

**Abnahme P1-1:** Tests N-01 bis N-08 (§7). Insbesondere kann ein
4P-Guide in 8P-Kontext keinen Faktor 1,0 mehr behaupten — das Feld
existiert nicht, und das Signal ist nicht `JOINED`.

---

## 3. P1-2 — Δ ist `null` ohne beitragenden Kanal

**Ist (Review-Proben):** `combine(55, [])` ⇒ `delta=0.0, G=55`;
U mit `n_with=0, N=1000` ⇒ `raw=0.0`, Familie „qualifying“;
4.160 von 5.188 Chulane-U-„OK“ sind Δ=0-Fälle; Statusvokabular nicht
auf den Vertrag abgebildet (`CONTEXT_MISMATCH` vermischt unzulässig
+ falscher Kontext; `PARTIAL` bedeutet Decklisten-Partial statt
G-Teillage).

### 3.1 Soll: Beitrags- und Null-Regeln

Ein Kanal ist beitragend nur mit mindestens einem `CONTRIBUTING`-
Signal (Q: ≥ 2 beitragende Quellen) und einem Wert:

| Kanal | beitragend | nicht beitragend (Wert `null` bzw. zensiert) |
|---|---|---|
| U | U ≠ 0 (positiv oder belegt negativ) **oder** U = 0 neutral **mit** Auswahlbeleg (§2.1 Nr. 5) | fehlend, nicht gejoint, `effective_n < 100`, `CENSORED_ZERO` (Intervall enthält `p_role` oder liegt darunter, aber Auswahl nicht belegt) |
| P | alle Gates erfüllt, inkl. P = 0 neutral (Intervall enthält 0) | < 300/Arm, < 25 Decks, < 20 Piloten, Konzentration > 15 % oder unbekannt, Methode ≠ `MATCHED_WINRATE` |
| Q | `n ≥ 2` unabhängige Quellen, inkl. Q = 0 neutral/gemischt (`mixed_sign`) | 0 Quellen (`MISSING`), 1 Quelle (`INSUFFICIENT_SOURCES`, Quelle bleibt `ADMISSIBLE`) |

Aggregation exakt nach Finalvertrag §8.2:

```
kein Kanal beitragend  ⇒ delta = null, g = null, g_status = BLIND_ONLY
sonst                  ⇒ delta = clip(-4, +4, 1,5·U + 2,0·P + 0,5·Q)
                         (nicht beitragende Kanäle fehlen; keine Umverteilung)
                         h = null ⇒ g = null, g_status = H_MISSING (Δ bleibt)
                         sonst g = round5_half_up(clip(0,100,h+delta)),
                         g_status = COMPLETE (3 Kanäle) sonst PARTIAL
```

- `delta = 0` existiert nur als gemessenes Neutrallergebnis
  beitragender Kanäle und ist von `delta = null` strikt verschieden.
  `-0.0` wird zu `0.0` normalisiert.
- `CENSORED_ZERO` ist höchstens `ADMISSIBLE`, nie `CONTRIBUTING`,
  und erzeugt allein kein Δ/G. Damit fallen die 4.160 Δ=0-„OK“-Fälle
  aus der Beitragszählung; sie werden als zensiert berichtet, nicht
  als neutral-qualifizierend.
- H-Validierung in der Funktion: `h ∈ {0,5,…,100}` oder `null`;
  H = 62,5 wird abgelehnt statt zu G = 64,0 verrechnet (P2-1).
  Keine Zwischenrundung, kein `round(…, 4)` im Rechenpfad.

### 3.2 Zustände und Zählung

Vier geschachtelte Zustände je Signal (`OBSERVED ⊇ JOINED ⊇
ADMISSIBLE ⊇ CONTRIBUTING`, Finalvertrag §2), vier Booleans +
Höchstzustand + Grundcode je Signal. Abdeckung wird als vier
getrennte Zähler/Nenner je Kanal/Commander/Kontext berichtet.
„Vorhanden“ ist nie ein Synonym für „beitragend“. Q-Quellen haben
eigene Zustände; eine einzelne zulässige Quelle ist `ADMISSIBLE`,
nicht beitragend.

### 3.3 Status-Mapping alt → neu

| Alt (#2325) | Neu | Anmerkung |
|---|---|---|
| `BLIND_ONLY` mit `delta=0.0, G=H` | `BLIND_ONLY` mit `delta=null, g=null` | Kernfix P1-2 |
| U `OK` mit raw 0 ohne Auswahlbeleg | Kanalstatus `CENSORED_ZERO` | nicht neutral, nicht beitragend |
| `CONTEXT_MISMATCH` | `NOT_JOINED_*`-Grundcodes (§2.1) | Zustand ≠ Status; falscher Kontext ist kein Unzulässigkeitsgrund |
| `PARTIAL` (Deckliste) | `g_status=PARTIAL` nur als G-Teillage (1–2 Kanäle beitragend) | Decklisten-Vollständigkeit ist ein Eingabe-/Manifest-Fakt, kein G-Status |
| — (fehlte) | Kanalstatus `POSITIVE/NEGATIVE/NEUTRAL/CENSORED_ZERO/CONTRADICTORY/INSUFFICIENT/MISSING` | getrennte Achse zum Zustand |
| `INSUFFICIENT_N` | bleibt, als Grundcode + Kanalstatus `INSUFFICIENT` | Wert `null`, nie 0 |

**Abnahme P1-2:** Tests N-09 bis N-13 (§7), inkl. `combine`-Äquivalent
mit leerer Signalliste ⇒ `delta is None and g is None`.

---

## 4. P1-4 — Dedup deterministisch und auditierbar (§10.1)

**Ist (Review-Proben):** (a) U n=50 (`INSUFFICIENT_N`, quality 1,0)
verdrängt U n=769 (quality 0,5); (b) widersprüchliche Q-Signale
(+10/−10 Votes): höhere `quality` gewinnt still (Δ=0,4167), Verlierer
nur als nackte `source_id`; (c) `lineage_id="LIN-U"` umgeht die
Lineage-Sperre gegenüber `"lin-U"` (Δ=1,9808 statt Dedup);
(d) `evidence_family_id="P"` auf U-Signal blockiert echtes P-Signal.
`quality` ist undefiniert, ohne Provenienz, entscheidet aber.

### 4.1 ID-Kanonisierung

Alle Registry-IDs (`source`, `family`, `lineage`,
`independence_group`, `quality_class`) werden vor jedem Vergleich
kanonisiert: Unicode-NFKC, `strip`, interne Whitespace-Folgen →
`-`, `casefold`. Leere ID nach Kanonisierung = Validierungsfehler.
Kanonisierte Form muss in der Registry existieren; die Rohform wird
im Audit-Trail mitgeführt. `"LIN-U"`, `" lin-u "`, `"Lin U"` sind
dieselbe Lineage. (Guide-Votes hatten Case/Space-Normalisierung
bereits; sie wird auf alle IDs verallgemeinert, nicht dupliziert.)

### 4.2 Namensraum-qualifizierte Familien

`family` ist Registry-ID mit Kanalbindung: U → `usage`,
P → `playgroup-matched`, Q → `guide` (Erweiterung nur per
Registry-/Freeze-Update). Ein U-Signal mit `family="P"` ist ein
**Validierungsfehler**, keine Kollision und kein Blockieren des
P-Kanals. Familien-IDs sind kanalübergreifend eindeutig; ein
Familien-Schlüssel ohne Kanalpräfix ist unzulässig.

### 4.3 Auswahlalgorithmus (je Ziel × Kanal, deterministisch)

1. **Zustandsfilter:** Nur `ADMISSIBLE`-Signale sind
   Auswahlkandidaten. Insuffiziente/unzulässige Signale können ein
   suffizientes Signal nie verdrängen (Probe a). Sie bleiben mit
   Grundcode im Audit-Trail.
2. **Lineage-Gruppierung:** Kandidaten mit gleicher kanonisierter
   `lineage` sind eine Stimme. Innerhalb einer Lineage:
   - übereinstimmende Werte (gleicher Kanalstatus und, bei U/P,
     überlappende Intervalle; bei Q gleiches `assessment`-Vorzeichen)
     ⇒ deterministischer Repräsentant: höchstes `effective_n`,
     dann höchste Snapshot-Seq, dann kleinste kanonisierte
     `source`-ID. Übrige: verworfen, Grund `DUPLICATE_CONCORDANT`,
     mit Repräsentanten-Referenz.
   - widersprüchliche Werte (entgegengesetzte Kanalstatus
     POSITIVE/NEGATIVE, nicht überlappende Intervalle bei U/P,
     entgegengesetzte `q_i`-Vorzeichen innerhalb einer
     Q-`independence_group`) ⇒ **kein Sieger**: Gruppe/Kanal
     `CONTRADICTORY`, Wert `null`, alle beteiligten Signale mit
     Grund `CONTRADICTORY_DUPLICATE` und gegenseitigen Referenzen
     (`contradiction_refs` Pflicht, nicht leer).
3. **Mehrere Lineages je Kanal (U/P):** Genau eine Lineage darf
   beitragen. Übereinstimmende Lineages ⇒ Repräsentant nach
   derselben deterministischen Ordnung (Suffizienz zuerst:
   `effective_n` bzw. `min(games_with, games_without)`), übrige
   `DUPLICATE_CONCORDANT`. Widersprüchliche Lineages ⇒ Kanal
   `CONTRADICTORY`, Wert `null`. Es gibt keinen
   `quality`-Tiebreaker; das Feld existiert nicht (§2.1 Nr. 4).
4. **Q-Sonderregel:** Gezählt wird je `independence_group` eine
   Stimme (§4.3 Nr. 2). Gemischte Vorzeichen **zwischen** Gruppen
   sind kein Dedup-Widerspruch, sondern werden formelgemäß
   verrechnet (`Q = Σq_i/(n+2)`, `mixed_sign=true`, Zähler je
   Richtung im Ergebnis). Widerspruch **innerhalb** einer Gruppe
   schließt die Gruppe aus (`CONTRADICTORY`), sie zählt nicht zu `n`.
5. **Kanalübergreifende Lineage:** Dieselbe kanonisierte `lineage`
   in zwei Kanälen (z. B. dieselbe Herkunft als U und Q) ⇒ beide
   betroffenen Kanalbeiträge ausgeschlossen, Grund
   `LINEAGE_ACROSS_CHANNELS`, sofern die Registry keine disjunkten
   Sub-Lineages deklariert. Eine Herkunft darf nicht doppelt zählen,
   auch nicht über Kanalgrenzen.
6. **Permutationsinvarianz:** Ergebnis ist unabhängig von der
   Eingabereihenfolge der Signale (Property-Test N-21). Jede
   Ordnung im Algorithmus ist total und daten-, nicht
   positionsbasiert.

### 4.4 Audit-Trail je verworfenem Signal

Pflichtfelder: kanonisierte + rohe `source`/`family`/`lineage`,
Kanal, Zustand (4 Booleans + Höchstzustand), Grundcode,
Repräsentanten- bzw. Widerspruchs-Referenzen, Snapshot
`{id,seq,digest}`. Ein verworfener Datensatz ohne Grund ist ein
Ergebnis-Validierungsfehler. Grundcode-Enum (mindestens):
`NOT_JOINED_*`, `INADMISSIBLE_SNAPSHOT_*`, `UNKNOWN_*`,
`ELIGIBILITY_MISMATCH`, `INSUFFICIENT_N`, `INSUFFICIENT_SOURCES`,
`CENSORED_ZERO`, `DUPLICATE_CONCORDANT`, `CONTRADICTORY_DUPLICATE`,
`LINEAGE_ACROSS_CHANNELS`, `DESCRIPTIVE_ONLY` (Cast-vs-Library),
`METHOD_NOT_ADMISSIBLE`.

**Abnahme P1-4:** Tests N-14 bis N-18 (§7) — exakt die vier
Review-Proben plus Permutation.

---

## 5. P1-3 — Applied Run reproduzierbar (§10.3)

**Ist:** Generator-Skript, Eingabe-Snapshots und Hashes fehlen im PR;
`summary.json`/`sensitivity.json` (7.978 Karten) sind aus dem PR
allein nicht nachrechenbar; T01/T02/T04 prüfen synthetische
Zählungen (1.649 + 6.329) statt echter Eingaben.

### 5.1 Pflichtbestandteile jedes Applied Runs (im PR, nicht daneben)

1. **Generator-Skript** (eingecheckt, ausführbar, keine
   Notebook-/Handschritte): liest Eingaben, ruft `evaluate` (§1),
   schreibt Ausgaben. Aufruf exakt dokumentiert (Kommandozeile im
   Run-Manifest).
2. **Eingaben:** entweder eingecheckt oder als content-adressierte
   Referenzen (`sha256:` + Ablageort) mit Manifest (§2.3). Keine
   Eingabe ohne Hash; kein Hash ohne nachprüfbaren Inhalt.
3. **Freeze-/Config-Version:** `freeze_id`, `config_hash`,
   `manifest_hash`, Schema-Version in jeder Ausgabedatei und je
   Ergebniszeile (`input_hash`).
4. **Umgebung:** Python-Version, Abhängigkeits-Lockfile-Hash,
   Code-Stand (Commit-SHA des Generators + Kernmoduls). Seed, falls
   irgendein Schritt Zufall nutzt (Ziel: keiner; Stichproben nur
   geseedet und als solche etikettiert).
5. **Ausgaben + `SHA256SUMS`** über Eingaben, Manifest, Config und
   Ausgaben. Determinismus: sortierte Schlüssel/Zeilen, keine
   Zeitstempel im gehashten Inhalt (Laufzeit-Metadaten getrennt),
   stabile Float-Repräsentation.
6. **Run-Manifest** (maschinenlesbar): Kommando, Eingabe-Hashes,
   Ausgabe-Hashes, Zähler je Zustand/Kanal/Kontext (§3.2),
   Nenner jeder berichteten Kennzahl (z. B. `delta_mean` über welche
   Zeilen — Review P3), Tie-Regeln für Top-N/Ranglisten.

### 5.2 Reproduzierbarkeits-Abnahme

- **Rerun-Test:** Generator zweimal auf denselben Eingaben ⇒
  byte-identische Ausgaben (Hash-Gleichheit), auf sauberem Checkout.
- **Nachrechnung aus dem PR allein:** Ein Reviewer ohne Zugriff auf
  die Erzeugungsumgebung kann `summary`/`sensitivity` aus
  Generator + Eingaben + Manifest reproduzieren. Gelingt das nicht,
  ist P1-3 offen, unabhängig von der Plausibilität der Zahlen.
- **Synthetik ehrlich etikettiert:** T01/T02/T04 bleiben als
  Zählfunktions-Tests bestehen, heißen aber so; sie belegen keine
  empirische Überschneidung (1.649 + 6.329 − 815 = 7.163 ist
  Arithmetik an synthetischen IDs, kein Datenbefund). Empirische
  Zähler stehen nur im Applied Run mit Eingabe-Hashes.
- Alte `summary.json`/`sensitivity.json` werden mit
  `SUPERSEDED`-Vermerk (Grund: P1-1/P1-2-Parameterwechsel, §0)
  ersetzt, nicht still überschrieben.

**Abnahme P1-3:** Test N-19 (§7) + Reviewer-Nachrechnung als
Merge-Gate (§8).

---

## 6. P1-5 — Sensitivität ist dieselbe Funktion (§10.4)

**Ist (Review-Proben):** `deck_fit_sensitivity._delta` rechnet
selbst: ungültiger Kontextfaktor wird still übersprungen statt
fail-closed; negatives U-raw wird akzeptiert (Δ=−1,5); Dedup nur je
Familie (Lineage/Familien-ID ignoriert); keine
Eligibility-/Statusprüfung. Keine Tests für das Modul.

### 6.1 Soll

1. `_delta` und jede eigene Δ-/Dedup-/Statuslogik in
   `deck_fit_sensitivity.py` werden **gelöscht**. Das Modul darf nur:
   Config-Varianten bauen, Eingabe-Ablationen erzeugen, `evaluate`
   aufrufen, Ergebnisse aggregieren.
2. **Fail-closed:** Eine ungültige Zeile (Validierungsfehler,
   Snapshot-Konflikt) bricht die betroffene Variante mit Fehler ab;
   stilles Überspringen ist verboten. Abgebrochene Varianten werden
   als `FAILED` mit Grund berichtet, nicht aus der Tabelle entfernt.
3. **Äquivalenz:** Sensitivitäts-Basislauf (Primär-Config, keine
   Ablation) ist zeilenweise byte-identisch zum Applied-Run-Primär-
   ergebnis. Abweichung = zweite Implementierung = P1-5 offen.
4. Negatives U entsteht nur über den bedingt-symmetrischen Pfad mit
   Auswahlbeleg (§3.1); ein rohes negatives `raw` als Eingabe
   existiert nicht mehr (Signale tragen Zählungen, keine Rohwerte).

### 6.2 Variantenkatalog (jede Variante = eigene `freeze_id`)

| Achse | Varianten | Vermerk |
|---|---|---|
| Kappe | 0 / 2 / 4 / 4,5 | Strukturell nie bindend (\|Δ\| < 3,0, Finalvertrag §1.1); Aussagekraft nur gegen Gewichts-/Kontext-Skalierung, so ausweisen |
| Gewichte | deklarierte Skalierungen der 1,5/2,0/0,5 | Keine Renormierung auch in Varianten |
| U-Prior | 25 / 50 / 100 | Primär 50 |
| P-Qualitätsdeckel | `q_P`-Tabelle skaliert (≤ 0,5 bleibt) | P ohne Daten: synthetisches Gitter, als solches etikettiert |
| Mindest-n | U 100/200/400; P 300/Arm-Varianten | Wo degeneriert (U-Kohorten-n je Deck konstant ⇒ wirkungslos), als wirkungslos ausweisen statt als Robustheit |
| Transfer | Kontextfaktoren 1,0/0,5/0,25, Suffix `-TRANSFER-SENS` | Nie mit Primär mischen, kein primäres G, Bracket-Pooling bleibt verboten |
| Leave-one-family-out | je Kanal U/P/Q | vorhanden, auf `evaluate` umgestellt |
| **LOSO** | leave-one-source-out je `source` und je `lineage`, inkl. Guide-Quellen und Quellenwahl-Tausch bei Dedup (Repräsentant entfernt ⇒ nächster Konkordanz-Kandidat oder `CONTRADICTORY`/`MISSING`) | neu; misst Dedup-Stabilität, nicht nur Kanalbeitrag |

### 6.3 Berichtsregeln

- Kennzahlen über **alle** Zeilen oder geseedete Stichprobe mit
  benannter Tie-Regel; `pair_reversals` nicht nur erste 400 Zeilen
  in Dateireihenfolge; Top-100 mit Tie-Regel; `-0.0` normalisiert;
  Nenner jeder Kennzahl im Run-Manifest (§5.1 Nr. 6).
- Quantile statt nur Mean/Max; Status-/Coverage-Flips je Variante
  (BLIND_ONLY ↔ PARTIAL/COMPLETE, `CENSORED_ZERO`-Anteil) und
  Rang-Reversals mit definierter Rangbasis.
- `usage_min_n or 100`-Muster (0 ⇒ still 100) ist verboten;
  Config-Werte werden validiert, nicht per Truthiness repariert.

**Abnahme P1-5:** Tests N-20 bis N-22 (§7) + Grep-Gate (§1.1).

---

## 7. Testplan: Fail-before auf `6f4030ab`, Pass-after (§12)

Jeder Test wird zuerst gegen den Prototyp-Head ausgeführt und muss
dort fehlschlagen (oder als „nicht ausdrückbar“ dokumentiert sein,
wo das neue Schema fehlt); erst dann zählt er als P1-Nachweis.
Bestehende 52 Tests werden angepasst, nicht gelöscht; T09/T10
(Kappe, strukturell nicht fehlschlagbar) werden durch
Schranken-Property-Tests ersetzt oder als nicht-aussagekräftig
markiert (P2-7).

| ID | Probe / Fall | Erwartung nach Fix |
|---|---|---|
| N-01 | Q-Signal, 4P-Guide, Ziel 8P, mit `context_factor=1.0` | Ablehnung (unbekanntes Feld); ohne Feld: nicht `JOINED`, Grund `NOT_JOINED_POD`, Beitrag `null` |
| N-02 | Bracket fehlt im Ziel / Signal-Bracket `null` | Ziel-Ablehnung bzw. nicht `JOINED`; kein Faktor 0,25 |
| N-03 | `pod_size="4-8"`, `cohort_brackets={2,3}` bei B3-Ziel | Validierungsfehler / Signal unzulässig; kein Pooling |
| N-04 | `context_factor`/`quality`/`reliability_factor`/`price` im Payload | Ablehnung (`additionalProperties: false`) |
| N-05 | Snapshot-Seq älter / gleich+anderer Digest / neuer als Manifest | `INADMISSIBLE_SNAPSHOT_STALE` / Lauf-Abbruch / `INADMISSIBLE_SNAPSHOT_UNFROZEN` |
| N-06 | `eligibility.declared` widerspricht Nachrechnung | `INADMISSIBLE`, `ELIGIBILITY_MISMATCH` |
| N-07 | Bool/NaN/Inf/String in Zahlenfeldern, `num > den` | Validierungsfehler, kein `KeyError`/`TypeError`, kein Clamping |
| N-08 | Commander-Menge/Strategie-Version/Karten-Digest abweichend | nicht `JOINED` mit passendem Grundcode |
| N-09 | Leere Signalliste, H=55 | `delta is None`, `g is None`, `BLIND_ONLY` (vorher `0.0/55`) |
| N-10 | U `num=0, den=1000` ohne Auswahlbeleg | `CENSORED_ZERO`, nicht beitragend, allein ⇒ `BLIND_ONLY` |
| N-11 | U-Intervall enthält `p_role`, mit Auswahlbeleg | U=0 `NEUTRAL`, beitragend, `delta=0.0` gemessen |
| N-12 | Nur P neutral (Intervall enthält 0, Gates erfüllt) / nur 1 Guide-Quelle | P beitragend `delta=0.0` / Q `INSUFFICIENT_SOURCES`, `delta is None` |
| N-13 | H=62,5; H=`null` bei beitragendem Kanal | Ablehnung / `delta` gesetzt, `g is None`, `H_MISSING` |
| N-14 | U n=50 insuffizient vs. U n=769 suffizient (Probe a) | Suffizientes Signal trägt bei; insuffizientes mit Grund im Audit-Trail |
| N-15 | Zwei widersprüchliche Q-Signale gleicher `independence_group` (Probe b) | Gruppe `CONTRADICTORY`, zählt nicht; kein Quality-Sieger |
| N-16 | `lineage="LIN-U"` vs. `"lin-U"` (Probe c) | Eine Lineage, Dedup greift, kein Δ=1,9808 |
| N-17 | U-Signal mit `family="P"` (Probe d) | Validierungsfehler; echtes P-Signal unbeeinflusst |
| N-18 | Gleiche Lineage in U und Q | Beide Beiträge ausgeschlossen, `LINEAGE_ACROSS_CHANNELS` |
| N-19 | Applied-Run-Rerun auf sauberem Checkout | Byte-identische Ausgaben, Hashes im Run-Manifest stimmen |
| N-20 | Sensitivität mit ungültiger Zeile | Variante `FAILED` mit Grund, kein stilles Überspringen |
| N-21 | Signal-Permutation (Property) + Monotonie + Δ-Schranken \|Δ\| < 3,0 | Ergebnis invariant; Schranken halten |
| N-22 | Sensitivitäts-Basislauf vs. Primär-Ergebnis | Zeilenweise byte-identisch |
| N-23 | Parameter-Override ohne neue `freeze_id` (Kwargs, Dict-Mutation) | Nicht möglich / Ablehnung |
| N-24 | LOSO: Repräsentant entfernt | Nächster konkordanter Kandidat oder Status-Flip, auditierbar berichtet |

Property-Tests (N-21) laufen über generierte Datensätze inkl.
Dedup-Konflikten, nicht nur über konfliktfreie Eingaben.

---

## 8. Umsetzungsreihenfolge und Merge-Gates

1. **Schema + Config + Manifest** (§1.2, §2): typisierte Eingaben,
   verbotene Felder, Kanonisierung, Registry. Alt-`Signal`/
   `payload: dict` entfernen.
2. **Reine Funktion** (§1.1, §3, §4): Zustände, Join, Gates, Dedup,
   Δ-`null`-Semantik, Rundungsvertrag. `_combine(cap=, weights=)`-
   Overrides und mutierbares `WEIGHTS` entfernen.
3. **Sensitivität umstellen** (§6): `_delta` löschen, Varianten nur
   über Config/Ablation, LOSO ergänzen.
4. **Applied Run neu erzeugen** (§5): Generator + Eingaben/Hashes
   einchecken, alte Ausgaben `SUPERSEDED`, README-„4–8P“-Konzept
   und PR-Body-Zahlen (45 vs. 52 Tests) korrigieren.
5. **Tests** (§7): Fail-before-Protokoll auf `6f4030ab` im PR
   verlinken, dann Pass-after.

Merge-Gates (alle, kein Teil-Grün):

- N-01 bis N-24 grün; angepasste Bestandstests grün; CI am
  aktuellen Head-SHA grün (Review-Stand: CI **UNKNOWN**, check-runs
  per Token 403 — kein Grün behauptbar, bis neu geprüft).
- Reviewer-Nachrechnung des Applied Runs aus dem PR allein (§5.2).
- Grep-Gate: keine zweite Formel-Implementierung (§1.1).
- Kein Ergebnis ohne Audit-Trail verworfener Signale (§4.4).
- Erst danach ist #2325 Phase-B-Eingang; als Vertrags-
  Implementierung zählt er erst mit Pilot-Gates des
  Methodenfreeze, nicht mit diesem Fix allein.

---

## 9. Offen / nicht Teil dieser Spezifikation

- **B1↔B2-Reconciliation (Freeze-Blocker, nicht hier entschieden):**
  B1 (`phase-b-b1-methodenfreeze-v1.md` §5) beschreibt P mit
  zusätzlichem Shrinkage `n/(n+200)` und „Intervall enthält 0 ⇒
  kein P (`null`)“, Q mit `q_i ∈ {−1,0,+1}` und Widerspruch nicht
  formelgemäß verrechnet; B2-Finalvertrag §6.3/§7/§8 legt
  `q_P ≤ 0,5` ohne Shrinkage, P=0 neutral beitragend, `q_i`-Stufen
  ±1/±0,5/0 und `mixed_sign`-Verrechnung fest. Diese Spezifikation
  folgt B2 (§0); vor Freeze muss eine Fassung verbindlich werden,
  sonst implementieren zwei Lanes zwei Funktionen.
- Registry-Inhalte (welche Quellen/Lineages/Unabhängigkeitsgruppen,
  `quality_class`-Tabelle, `p_role`-Provenienz je Rolle/Kontext)
  sind Freeze-Artefakte (B2/B3), hier nur als Schema spezifiziert.
- Partner-Commander über die sortierte Commander-Menge hinaus,
  Panel-Modell, `correction_reason_code` (Datenvertrag-Entwurf
  §13.3/§13.4/§13.6) bleiben offene Vertragsentscheidungen.
- P2/P3 des Reviews sind nur soweit mitgeschlossen, wie sie an den
  P1 hängen (Rundung §3.1, Config §1.2, Payload §2.1, Testqualität
  §7). Übrige P2 (effektives n bei U über Duplikat-Kollaps hinaus,
  Guide-Registry-Tiefe) bleiben vor Pilot zu schließen.

## Fazit

Die fünf P1 sind keine fünf Einzelbugs, sondern ein fehlendes
Fundament: ohne Kontext-/Snapshot-Bindung (P1-1) ist jede Zahl
ungebunden, ohne Δ-`null` (P1-2) ist Fehlendes als Neutralbefund
lesbar, ohne reproduzierbaren Applied Run (P1-3) ist nichts davon
nachprüfbar, ohne deterministisches Dedup (P1-4) entscheidet eine
undefinierte Caller-Behauptung, und ohne eine einzige Funktion
(P1-5) misst die Sensitivität etwas anderes als der Prototyp. Der
Fix ist daher ein Umbau auf Schema + Manifest + reine Funktion +
Audit-Trail (§1–§6), nachgewiesen durch Fail-before-Tests an den
Review-Probes (§7) — nicht fünf lokale Patches.

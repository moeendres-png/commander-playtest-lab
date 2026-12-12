# CCER/Deck-Fit Phase B — U-Pipeline final (B0 Reconciliation)

Stand: 2026-12-12. Spezifikation, keine Produktion, kein Push, keine
Scorekorrektur, keine personenbezogenen Daten. Grundlage:
`lane2-chulane-uok-diskrepanz.md`, `phase-a-bericht.md`,
`phase-b-entscheidungsvorlage.md`, `phase-b-datenvertrag-review.md`,
`phase-b-pilot-vorregistrierung.md` sowie die Finalwahl
(breite B3-Inclusion bevorzugt; Score-Eignung getrennt von
Identitätsabdeckung; 376 nicht exakt reproduziert).

## 0. Festlegungen in einem Absatz

Primärquelle für U ist die **breite, ungekappte B3-Decklisten-Inclusion**
(eine Quelle, ein Bracket, ein Snapshot, keine Poolung), nicht die
kategorie-gekappten EDHREC-Signal-Listen. U ist **bedingt symmetrisch**:
positiv bei belastbar über dem Rollenprior liegender Inclusion, negativ
**nur** bei bewiesener Auswahlmöglichkeit (Karte war im Nenner
nachweislich wählbar und wurde seltener/nicht gewählt); sonst ist
Abwesenheit `unbekannt`/`null`, niemals 0. Schätzung: Beta-Binomial mit
Priorstärke **κ = 50** auf Rollenprior `p0`, nur der
Unsicherheitsband-übersteigende Teil zählt (L95/U95). Mindestgröße:
**`effective_n ≥ 100`**. Δ-Beitrag: `1,5 · U` innerhalb
`Δ = clip(−4, +4, 1,5U + 2,0P + 0,5Q)`, keine Gewichts-Umverteilung.
Vier Zustände werden immer getrennt gezählt und ausgewiesen:
**OBSERVED → JOINED → ADMISSIBLE → CONTRIBUTING** (§2). Kein Zustand
darf aus einem anderen gefolgert oder mit ihm zusammengelegt werden.

## 1. Ausgangslage Chulane (Zahlen mit Herkunft)

| Zahl | Bedeutung | Herkunft/Status |
|---|---|---|
| 6.329 | Kandidatenmenge (V2C-Karten, Oracle-IDs) | Phase A, nachgerechnet |
| 5.352 | distinkte Karten im Inclusion-Slice `edhrec, bracket=3` | Lane 2, aus Rohdatei |
| **5.188/6.329 = 81,97 %** | exakter Namens-Join Inclusion ∩ Kandidaten | Lane 2, exakt reproduziert; **bevorzugte Identitätsabdeckung** (Finalwahl) |
| 1.141 = 18,03 % | Kandidaten ohne exakten Join-Treffer (`BLIND_ONLY`) | Lane 2; unbekannt, nicht 0 |
| 156 | DFC-Karten, nur Vorderseite in Inclusion, `Front // Back` in V2C | Lane 2; front-normalisiert 5.344/6.329 = 84,44 % wäre eine Normalisierungs-Schätzung, keine exakte Zahl |
| 755 | Deck-Universum des Inclusion-Slices (Export 2026-11-12, Filter undokumentiert) | Lane 2; eigener Nenner, nie mit 763 (Signal-Modalnenner) oder 764 (Korpus) mischen |
| 2.031 / 929 | von 5.188 mit `decks_with_card = 1` bzw. `≥ 10` | Lane 2 |
| 4.160 / 1.028 | U-Rohwert 0 (positive-only-Rechnung) bzw. Δ ≠ 0 | Lane 2; 1.028/6.329 = 16,24 % |
| 376 | Signal-Union B2–B5 (gekappte Listen, ~5-%-Floor) | **nicht exakt reproduziert** (Finalwahl): Crosswalk 375/378 je nach Join-Regel, B3-Signale 227–230 (Lane 2: 229). Kein Freeze-Zielwert, nur Intervall mit Methode zitieren |

Konsequenzen:

1. 5.188 ist **Identitätsabdeckung** (JOINED, §2), nicht
   Score-Eignung und nicht Evidenzstärke. ADMISSIBLE und CONTRIBUTING
   sind eigene, kleinere oder — bei bewiesener Nichtauswahl, §6.3 —
   anders zusammengesetzte Mengen und müssen neu gezählt werden.
2. 376 ist keine U-Abdeckung und kein Widerspruch zu 5.188: andere
   Quelle, andere Definition (Kappung + Floor + Bracket-Union, also
   selbst gepoolt im Abdeckungs-Sinn). Signal-Abwesenheit ist nie ein
   Negativbefund.
3. Die bisherige positive-only-Rechnung (Δ nie negativ, 1.028
   CONTRIBUTING) ist unter der bedingt symmetrischen Festlegung nur
   noch die positive Teilmenge. Ob und wie viele der 1.141 bzw. der
   4.160 Null-Rohwerte negativ beitragend werden, ist **UNKNOWN**,
   bis B0 (§3–§5) Auswahlmöglichkeit und Identität je Karte belegt.
4. TAM bleibt der Gegenfall: EDHREC-B3-Signal beobachtet 269/1.649
   (16,3 %, N = 769), Archidekt B3 vollständig bestimmbar
   (914 beobachtet, 735 echtes n = 0, N = 61), fällt aber unter
   `effective_n ≥ 100` heraus (Phase A §4.4). Negatives U ist für
   TAM B3 damit praktisch unmöglich — bewusste Asymmetrie der
   Verfügbarkeit, keine Regelverletzung.

## 2. Zustandsmodell: OBSERVED / JOINED / ADMISSIBLE / CONTRIBUTING

Jede Kandidatenkarte (Oracle-ID) trägt je Kontext (Commander ×
Bracket × Strategie × Tisch-Referenz × Snapshot) genau einen
höchsten erreichten Zustand plus Substatus. Zählung immer als
Zähler/Nenner gegen die Kandidatenmenge und gegen den Vorgängerzustand.

| Zustand | Definition | Was er **nicht** bedeutet |
|---|---|---|
| **OBSERVED** | Es existiert eine Quellenbeobachtung zur Karte: Zeile mit `decks_with_card ≥ 1` (`OBSERVED_POSITIVE`) oder explizite Nullzeile aus vollständigen Listen (`OBSERVED_ZERO_EXPLICIT`). | Keine Identitätssicherheit; keine Aussage über nicht beobachtete Karten. Bloße Abwesenheit in einer Positiv-Liste ist **nicht** OBSERVED. |
| **JOINED** | Beobachtung ist über das Mapping-Ledger (§3) eindeutig genau einer Oracle-ID der Kandidatenmenge zugeordnet (`JOINED_POSITIVE` / `JOINED_ZERO_EXPLICIT`), **oder** Abwesenheit ist gegen einen vollständigen Quellen-Identitätsindex verifiziert (`JOINED_ZERO_VERIFIED`, §6.3). Nicht in Quarantäne. | Keine Score-Eignung; Nenner/Kontext/Prior können noch fehlen. |
| **ADMISSIBLE** | JOINED **und** alle Qualifikationen erfüllt: Nenner dokumentiert und reproduzierbar (§5), `effective_n ≥ 100`, Kontextfaktor > 0 (§8), Rollenprior `p0` eingefroren (§7), Lineage eindeutig (eine Familie, ein Signal), Karte im Snapshot wählbar/eligibel (§6.3). U ist berechenbar — auch als gemessene 0. | Kein von 0 verschiedener Beitrag; ADMISSIBLE mit U = 0 ist ein Befund („nicht belastbar abweichend“), kein Fehlen. |
| **CONTRIBUTING** | ADMISSIBLE **und** signierter U-Rohwert ≠ 0 vor Rundung (positiv: L95 > p0; negativ: U95 < p0 bei bewiesener Auswahlmöglichkeit), nach Kontext-/Reliability-Skalierung weiterhin ≠ 0. Getrennt zählen: `CONTRIBUTING_POS` / `CONTRIBUTING_NEG`. | Keine Δ-Aussage allein: Δ ≠ 0 kann auch aus P/Q kommen; U-CONTRIBUTING und Δ ≠ 0 getrennt berichten. |

Regeln:

- **Monotonie der Zählung:** CONTRIBUTING ⊆ ADMISSIBLE ⊆ JOINED ⊆
  (OBSERVED ∪ JOINED_ZERO_VERIFIED). Berichtet werden alle vier
  Zähler, beide Subzählungen bei CONTRIBUTING und die Übergänge
  (z. B. JOINED→ADMISSIBLE-Verluste je Grund). Eine einzelne
  „U-OK“-Zahl ist verboten; sie war die Ursache der 376/5.188-Verwirrung.
- **Quarantäne** (§4) ist kein fünfter Zustand, sondern ein
  Ausschlussgrund auf dem Weg OBSERVED→JOINED (bzw. bei
  Abwesenheitsprüfung): quarantänierte Karten zählen in keinem der
  vier Zähler, werden aber mit Grundcode gezählt und bleiben im
  Kandidaten-Nenner.
- **Unbekannt** = Kandidat in keinem Zustand und nicht quarantäniert:
  U = `null`, Status `MISSING`. Unbekannt ist nie 0, wird nie
  renormiert und erzeugt keinen Δ-Beitrag; ohne jeden qualifizierenden
  Kanal ist Δ = `null` („Blind only“, H getrennt).
- **Status-Mapping** auf den Datenvertrag: ADMISSIBLE+positiv →
  `POSITIVE`, ADMISSIBLE+negativ → `NEGATIVE`, ADMISSIBLE+U = 0 →
  `NEUTRAL`, nicht JOINED → `MISSING`, Kontextfaktor 0 / falscher
  Scope → `INADMISSIBLE`, widersprüchliche Quellen → `CONTRADICTORY`
  (kein stiller Quality-Sieg; vgl. Datenvertrag-Review P1-4).

## 3. B0: Identitäts-Reconciliation und Mapping-Ledger

B0 läuft vor jeder U-Rechnung und ist deren Eingangsgate. Eingaben:
(a) eingefrorene Kandidatenmenge als Oracle-ID-Liste mit
Facts-Digests und Layout/Faces je Karte, (b) Inclusion-Export mit
Snapshot-ID, Datum, Hash, Filter-/Dedup-Dokumentation, (c) Oracle-
Registry-Snapshot (Name, Faces, Layout, Legalität, Erscheinungsdatum)
mit Version + Hash. Ohne (c) ist kein Join über den exakten
Vollnamen hinaus zulässig.

### 3.1 Identitätsregeln

1. **Schlüssel ist die Oracle-ID.** Namen sind Anzeige und
   Join-Hilfe, nie Identität. `source_card_id` ist eine opake
   Quellen-ID: Sie ist **keine Oracle-ID**, darf nie als solche
   gespeichert, gejoint oder in Fingerprints verwendet werden; sie
   dient nur als Ledger-Schlüssel auf Quellenseite.
2. **Deterministische Normalisierung**, versioniert und im Ledger
   protokolliert: Unicode-NFC, Casefold, Apostroph-/Bindestrich-
   Vereinheitlichung, Whitespace-Kollaps. Diakritika werden **nicht**
   still entfernt; jede Normalisierungsstufe, die zwei verschiedene
   Oracle-IDs auf denselben Schlüssel abbildet, erzeugt eine
   Kollision → Quarantäne für alle betroffenen Zeilen.
3. **Gesichter/Layouts:** DFC, Split, Adventure, MDFC, Meld u. a.
   werden über die Registry-Faces aufgelöst. Ein Vorderseiten-Name
   joint nur, wenn er in der Registry **eindeutig** genau einer
   Oracle-ID gehört und das Layout dies zulässt; der Join wird als
   `FRONT_FACE_UNIQUE` gekennzeichnet (nicht als exakter Join
   gezählt). So werden die 156 Chulane-DFC-Fälle einzeln belegt
   statt pauschal zu 5.344 normalisiert.
4. **Mehrdeutigkeiten sind Quarantäne, keine Schätzung.** Bekannte
   Fälle: **Brainstorm, Rampant Growth, Swords to Plowshares**
   (Kartenhälften-/Namensmehrdeutigkeiten, Finalwahl). Allgemein:
   Bildet ein normalisierter Name oder ein Gesicht auf mehr als eine
   Oracle-ID ab — oder ein Name zugleich auf eine ganze Karte und
   eine Kartenhälfte —, geht die Zeile in Quarantäne
   (`AMBIGUOUS_NAME` / `FACE_AMBIGUITY`), bis ein belegter
   Crosswalk-Eintrag (Quellen-ID + Registry-Beleg + Layout) sie
   eindeutig auflöst. Fuzzy-Matching, Edit-Distanz und
   „wahrscheinlichste“ Treffer sind verboten.
5. **Aggregation auf Oracle-Ebene:** Mehrere Quellenzeilen auf
   dieselbe Oracle-ID (z. B. beide Gesichter) werden nur mit
   deckgenauer Distinct-Zählung zusammengeführt (eine physische
   Karte zählt je Deck einmal). Liegen nur Aggregate vor und ist
   Überlappung möglich, gilt fail-closed: Quarantäne
   (`DUPLICATE_ORACLE_AGGREGATE`) statt Summe oder Maximum.
   Nachweislich identische Duplikatzeilen (gleiche Quelle, gleicher
   Zähler) zählen einmal und werden als Duplikat protokolliert.
6. **Kandidaten außerhalb der Menge:** Beobachtete Karten ohne
   Kandidaten-Oracle-ID werden gezählt (`OBSERVED_NOT_IN_CANDIDATES`,
   Chulane: 5.352 − 5.188 = 164 Zeilen vor DFC-Auflösung) und nicht
   still verworfen; sie gehören zur Abdeckungsrechnung, nicht zu U.

### 3.2 Mapping-Ledger (Pflichtartefakt)

Ein Ledger-Eintrag je Quellenidentität, unveränderlich, versioniert,
mit Hash über die Gesamtdatei im Freeze-Protokoll:

| Feld | Inhalt |
|---|---|
| `source_id`, `snapshot_id` | Quelle und Snapshot (Registry-Code, keine Zugangsdaten) |
| `source_card_id` | opake Quellen-ID oder `null` (nie Oracle-ID) |
| `source_name_raw`, `source_name_normalized` | Rohname und normalisierte Form + Normalisierungsversion |
| `card_oracle_id` | Ziel-Oracle-ID oder `null` bei Quarantäne |
| `match_method` | `EXACT_ORACLE` / `EXACT_FULL_NAME_UNIQUE` / `FRONT_FACE_UNIQUE` / `CROSSWALK_VERIFIED` / `MANUAL_ADJUDICATED` / `QUARANTINE` |
| `registry_version`, `registry_hash` | Belegstand der Auflösung |
| `face_layout` | Layout/Gesicht, auf das sich der Join bezieht |
| `evidence_ref` | Beleg (Registry-Eintrag, Crosswalk-Zeile) als Referenz/Hash |
| `quarantine_reason` | Grundcode (§4) oder `null` |
| `ledger_version`, `supersedes` | Korrektur = neue Version, nie Edit |

Akzeptanz: Ledger deckt 100 % der OBSERVED-Zeilen ab (JOINED oder
Quarantäne, keine Zeile ohne Eintrag); jede `MANUAL_ADJUDICATED`-
Zeile trägt Beleg und Zweitprüfung; Reproduktionslauf aus
(Export-Hash, Registry-Hash, Ledger-Version) erzeugt bitgleiche
JOINED-Menge. Die 376-Signalzahl scheitert an genau diesem Gate
(375/378 je Crosswalk) und bleibt deshalb Intervall, bis ein Ledger
sie festlegt.

## 4. Quarantäne

Grundcodes (geschlossen, Erweiterungen nur per Version):

| Code | Auslöser |
|---|---|
| `AMBIGUOUS_NAME` | Name bildet auf > 1 Oracle-ID ab (u. a. Brainstorm/Rampant Growth/Swords to Plowshares bis zur Klärung) |
| `FACE_AMBIGUITY` | Gesicht/Hälfte vs. ganze Karte nicht eindeutig |
| `NORMALIZATION_COLLISION` | Normalisierung erzeugt Kollision verschiedener Oracle-IDs |
| `DUPLICATE_ORACLE_AGGREGATE` | Mehrere Aggregate auf eine Oracle-ID ohne deckgenaue Distinct-Zählung |
| `SOURCE_ID_UNMAPPED` | Nur `source_card_id` vorhanden, kein belegter Crosswalk |
| `NOT_IN_REGISTRY` | Kein Registry-Eintrag im eingefrorenen Snapshot |
| `INELIGIBLE_AMBIGUOUS` | Wählbarkeit (Legalität/Farbidentität/Erscheinung) nicht entscheidbar |

Regeln: Quarantäne ⇒ kein U, kein 0, kein Beitrag, Zählung mit
Grund; Freigabe nur durch neuen Ledger-Eintrag mit Beleg
(neue Version, alte bleibt lesbar). Quarantäne-Anteil wird je
Snapshot berichtet; steigt er über die eingefrorene Schwelle
(Setzung vor Freeze, Vorschlag: > 2 % der OBSERVED-Zeilen oder
> 1 % der Kandidaten), ist der Snapshot nicht ADMISSIBLE-fähig
(HOLD statt Teilrechnung). Für Chulane sind die 156 DFC-Fälle
zunächst `FACE_AMBIGUITY`-Kandidaten, bis `FRONT_FACE_UNIQUE`
einzeln belegt ist — 5.188 bleibt bis dahin die JOINED-Untergrenze.

## 5. Nenner und `effective_n`-Qualifikation

### 5.1 Nenner-Definition (je Kontext, vor Freeze eingefroren)

Der Nenner `N` ist die Zahl der Decks des einen gewählten
Universums: Commander exakt, Bracket exakt (Primär B3),
Bracket-Semantik der Quelle gekennzeichnet (EDHREC-Klassifikation
≠ Autordeklaration ≠ Guide-Angabe), Snapshot-Datum, Einschluss-/
Ausschlussfilter, Dedup-Regel und Vollständigkeit der Listen
dokumentiert und aus dem Export reproduzierbar. Zähler und Nenner
stammen immer aus demselben Universum: Chulane-Inclusion
`x/755` wird nie als `x/763` oder `x/764` gelesen. Kartenbezogener
Nenner `N_i ≤ N`, wenn die Karte nicht im ganzen Fenster wählbar
war (Erscheinung nach Fensterbeginn, Legalitätswechsel); ist das
Fenster je Karte nicht bestimmbar, ist die Karte nicht ADMISSIBLE
für negatives U und für positives U nur mit `N_i = N` und
Kennzeichnung zulässig, wenn sie vor Fensterbeginn existierte.

### 5.2 Von `N` zu `effective_n`

`effective_n` ist die unabhängige Informationsmenge, nicht die
rohe Deckzahl:

1. **Dedup:** Exakte Duplikate über kanonischen Oracle-ID-
   Fingerprint (volle 64 Hex) zählen einmal. Near-Dupes
   (Jaccard ≥ 0,95, Lineage-Audit) bilden ein Cluster.
2. **Cluster-/Konzentrationskorrektur:** Mit Clustergrößen bzw.
   Gewichten `w_c` gilt
   `effective_n = (Σ w_c)² / Σ w_c²` über unabhängige Cluster
   (ein Cluster = eine Stimme, `w_c = 1` nach Dedup; bei
   Pilot-/Autor-Konzentration Gewichte je Cluster eingefroren).
   Sind Dedup oder Konzentration unbekannt, ist
   `effective_n = null` — nicht `N`.
3. **Qualifikation:** ADMISSIBLE nur bei `effective_n ≥ 100`.
   Darunter: U = `null`, Status `MISSING` mit Grund
   `INSUFFICIENT_EFFECTIVE_N` (Archidekt TAM B3: N = 61, fällt
   heraus; TAM B5 EDHREC N = 10 ebenso).
4. **Verwendung in der Schätzung:** Die Beta-Posterior (§6) rechnet
   mit effektiven Zählungen `x_eff = (x/N)·effective_n` und
   `effective_n` statt `N`, damit Clusterung das Band verbreitert
   statt Scheingenauigkeit zu erzeugen. `x`, `N`, `effective_n`
   werden alle drei gespeichert.
5. **Provenienz-Gate:** Undokumentierter Filter (Chulane 755,
   Export 2026-11-12) ⇒ Snapshot ist **provisorisch**: JOINED-Zählung
   zulässig, ADMISSIBLE erst nach Neu-Export aus aktuellem Korpus
   mit dokumentiertem Filter/Dedup, Oracle-ID-Join, Datum + Hash
   (Lane-2-Empfehlung 2). Bis dahin ist jede ADMISSIBLE-Zahl für
   Chulane eine Sensitivitätsrechnung, kein Freeze-Wert.

### 5.3 Lineage

Eine Evidenz-Familie `decklisten-usage`, ein Beitrag: EDHREC-
Aggregat, EDHREC-Einzellisten, Archidekt- und Moxfield-Listen sind
dieselbe Population mit Überlappung (Phase A §4.3). Primärquelle
wird vor Freeze benannt; andere Quellen sind Validierung/LOSO,
nie zweiter U-Beitrag, nie Poolung zur `effective_n`-Erzeugung.
Signal-Listen (gekappte Kategorien, Floor) sind diagnostisch
(OBSERVED/JOINED), nicht ADMISSIBLE für Primär-U.

## 6. Schätzung: Beta-Binomial, κ = 50, bedingt symmetrisch

### 6.1 Formel

Für ADMISSIBLE Karten mit Zähler `x`, Nenner `N`, `effective_n`
(§5.2) und Rollenprior `p0` (§7):

```
α = x_eff + 50·p0            β = (effective_n − x_eff) + 50·(1 − p0)
p̃ = (x_eff + 50·p0) / (effective_n + 50)        (Posterior-Mittel)
L95 = Q_Beta(0,05; α, β)    U95 = Q_Beta(0,95; α, β)

U_raw =  min(1, (L95 − p0)/0,20)        falls L95 > p0
        −min(1, (p0 − U95)/0,20)        falls U95 < p0 und Auswahlmöglichkeit bewiesen (§6.3)
         0                               sonst (gemessen nicht belastbar abweichend)
U = U_raw · context_factor · reliability_factor        (§8)
Δ-Beitrag = 1,5 · U,  Δ = clip(−4, +4, 1,5U + 2,0P + 0,5Q)
```

- Skala 0,20 = 20 Prozentpunkte belastbare Abweichung für vollen
  U-Rohwert (Deck-Fit-Setzung, Phase A §5); Kappe |U_raw| ≤ 1,
  |Δ-Beitrag| ≤ 1,5 vor Kontextfaktor.
- Nur der bandübersteigende Teil zählt: Punktschätzer allein
  erzeugt nie einen Beitrag. Rechenbeispiele (κ = 50, ohne
  Kontextfaktor): x = 1, N = 755, p0 = 0,02 → p̃ = 0,0025,
  L95 ≈ 0,0004 → U_raw = 0 (und ohne Auswahlbeweis kein Negativ);
  x = 100, N = 755, p0 = 0,05 → p̃ = 0,1273, L95 ≈ 0,1086 →
  U_raw ≈ 0,29; x = 377, N = 755, p0 = 0,05 → U_raw = 1 (Kappe).
  Shrinkage-Kontrolle: 8/10 bei p0 = 0,20 → p̃ = 0,30, aber
  `effective_n = 10 < 100` ⇒ nicht ADMISSIBLE.
- Rundung: volle Präzision bis zur Ausgabe; CONTRIBUTING wird vor
  Rundung entschieden; Anzeige-Rundung half-up nach eingefrorenem
  Vertrag, nie als Score-Kappung.

### 6.2 Positive Seite

Positives U braucht JOINED + ADMISSIBLE (§2). Es braucht keinen
Auswahlbeweis über die Nenner-Qualifikation hinaus, weil die Karte
beobachtet gewählt wurde. Signal-Listen-Positive bleiben trotzdem
nicht ADMISSIBLE (§5.3: Kappung/Floor verzerren Zähler/Nenner).

### 6.3 Negative Seite: bewiesene Auswahlmöglichkeit

Negatives U ist nur zulässig, wenn **alle** Punkte je Karte belegt
sind (Checkliste im Datensatz, nicht Caller-Behauptung):

1. Karte war im gesamten Nenner-Fenster legal, farbidentitäts-
   kompatibel zum Commander, kein Commander-Slot-Duplikat, vor
   Fensterbeginn erschienen (Registry-Beleg mit Datum).
2. Listen des Universums sind vollständig (nicht gekappt, kein
   Inclusion-Floor); Abwesenheit in vollständigen Listen ist
   beobachtete Nichtwahl, nicht Erhebungsartefakt.
3. Identität ist JOINED (`OBSERVED_ZERO_EXPLICIT` oder
   `JOINED_ZERO_VERIFIED` gegen vollständigen Quellen-Index);
   kein Quarantäne-Grund, insbesondere keine Gesichts-Mehrdeutigkeit,
   die die Karte verstecken könnte.
4. Nenner/`effective_n` qualifiziert (§5), Kontextfaktor > 0 (§8).

Fehlt ein Punkt: kein negatives U. Die Karte ist dann je nach Lage
ADMISSIBLE mit U = 0 (wenn positiv-seitig qualifiziert und
beobachtet) oder `null`/unbekannt (wenn nicht JOINED). EDHREC-
Signal-Abwesenheit erfüllt Punkt 2 nie. Für Chulane heißt das:
Die 1.141 ohne exakten Join sind heute unbekannt; erst B0 +
Neu-Export (§5.2.5) kann einen Teil davon als
`JOINED_ZERO_VERIFIED` negativ beitragend machen — Zahl UNKNOWN,
nicht geschätzt.

### 6.4 Asymmetrie ehrlich ausweisen

Bedingt symmetrisch ist nicht symmetrisch verfügbar: Kontexte mit
vollständigen Listen und `effective_n ≥ 100` (Chulane B3 nach
Neu-Export) können Negativ-U haben, TAM B3 praktisch nicht (§1.4).
Jede Δ-Ausweisung trägt die Kennzeichnung, ob Negativ-U im Kontext
möglich war und wie viele CONTRIBUTING_NEG es gab; Kontexte werden
nie gepoolt oder direkt verglichen, um die Asymmetrie zu verstecken.

## 7. Rollenprior `p0`

1. **Definition:** `p0` ist die erwartete Inclusion-Wahrscheinlichkeit
   einer typischen Karte der Primärrolle im selben Kontext
   (Commander × Bracket × Snapshot). Rollentaxonomie eingefroren
   und identisch zur Pilot-Schichtung: Länder, Ramp, Schutz,
   Removal, Engines, Finisher, Übrige (Restschicht). Jede Karte hat
   genau eine Primärrolle, zugeordnet vor und unabhängig von jeder
   U-Rechnung; Rollenwechsel nach Einsicht in Inclusion ist verboten.
2. **Schätzung leave-one-out:** Für Karte i in Rolle r mit
   `m_r` JOINED-Kandidaten der Rolle im qualifizierten Nenner:
   `p0_i = (Σ_{j∈r, j≠i} x_j) / ((m_r − 1) · N)`, damit eine
   Staple-Karte ihren eigenen Prior nicht anhebt. `p0` wird
   zusätzlich zum globalen Prior aller Rollen geschrumpft
   (Stärke vor Freeze eingefroren) und auf `[0,001; 0,95]` gekappt;
   Kappung wird je Karte protokolliert.
3. **Mindestbesetzung:** Rollen mit `m_r` unter der eingefrorenen
   Schwelle (Vorschlag: < 30 Kandidaten oder Σx = 0) erhalten keinen
   eigenen Prior; Karten fallen auf den globalen Prior zurück und
   werden gekennzeichnet, oder sind nicht ADMISSIBLE — Entscheidung
   vor Freeze, nicht je Karte. „Übrige“ ist heterogen: eigener
   Prior nur mit Kennzeichnung und Sensitivität ohne Übrige-Prior.
4. **Provenienz:** Rollenzuordnung (Regel + Version + Hash),
   `m_r`, Σx, N, Schrumpfungsstärke und resultierende `p0`-
   Verteilung je Rolle stehen im Freeze-Protokoll. `p0` ohne
   Provenienz ist Caller-Behauptung und macht die Karte nicht
   ADMISSIBLE (Datenvertrag-Review P2-4).
5. **Sensitivität (Pflicht):** κ ∈ {25, 50, 100}, `p0` × {0,5; 1; 2}
   (gekappt), Skala 0,20 ∈ {0,10; 0,20; 0,40}; berichtet werden
   CONTRIBUTING_POS/NEG-Zähler und Rang-Reversals je Variante.
   Sensitivität wählt keine Parameter aus; Primärwerte bleiben
   κ = 50, Skala 0,20.

## 8. Kontextfaktoren und Reliability

Faktoren werden aus Fit-Feldern **abgeleitet**, nie vom Caller
behauptet (Datenvertrag-Review P1-1). `context_factor` ist das
Minimum der Dimensions-Kappen (kein Produkt, keine doppelte
Diskontierung derselben Unsicherheit):

| Dimension | 1,0 | 0,5 | 0,25 | 0 |
|---|---|---|---|---|
| Commander | exakt | — | — | anderer Commander |
| Bracket | exakt (B3) | — | Bracket fehlt/allgemeines Multiplayer | falsches Bracket |
| Strategie | verifiziert passend | unverifiziert | — | widersprechend |
| Tischgröße | exakt passend | — | unbekannt oder bekannt abweichend (diskontierter Transfer, als „Tischgröße unbekannt“ etikettiert) | — (P bleibt strikt getrennt) |
| Quellen-Vollständigkeit | vollständige Listen | dokumentierte Teilmenge mit bekanntem Filter | — | gekappt/Floor (Signal-Listen) für Primär-U |

- `context_factor = 0` ⇒ nicht ADMISSIBLE, Status `INADMISSIBLE`,
  U = `null` (nicht 0).
- `reliability_factor ∈ {1,0; 0,75; 0,5}` nur für Provenienz-/
  Vollständigkeitsqualität des Snapshots (Filter dokumentiert,
  Dedup belegt, Hashes vollständig); darunter nicht ADMISSIBLE.
  Stichprobengröße wird hier **nicht** erneut diskontiert (dafür
  `effective_n` + L95/U95).
- Faktoren 0,5/0,25 sind unkalibrierte Setzungen (Phase A §5):
  eingefroren vor Phase B, im Holdout mit Sensitivität
  Transferfaktor 0 / 0,25 / 0,5 geprüft. U aus B3-Inclusion wird
  nie als gemessene 6–8P-Leistung dargestellt; externe Evidenz
  trägt heute keinen Tischbezug (Phase A §4.4).

## 9. Pipeline-Stufen und Gates

| Stufe | Eingang → Ausgang | Gate (fail-closed) |
|---|---|---|
| B0a Registry-Freeze | Kandidaten + Registry-Snapshot → eingefrorene Identitätsbasis | Hashes im Protokoll; Layout/Faces vollständig |
| B0b Reconciliation | OBSERVED-Zeilen → Ledger → JOINED + Quarantäne | 100 % Ledger-Abdeckung; Quarantäne-Schwelle (§4); Reproduktionslauf bitgleich |
| B0c Abwesenheitsprüfung | Kandidaten ohne Zeile → `JOINED_ZERO_VERIFIED` oder unbekannt | Nur bei vollständigen Listen + vollständigem Quellen-Index (§6.3) |
| B1 Nenner-Qualifikation | Universum → N, `effective_n`, Lineage | Filter/Dedup dokumentiert; `effective_n ≥ 100`; eine Familie/ein Signal |
| B2 Prior | Rollen + JOINED-Zähler → `p0_i` (LOO) | Taxonomie eingefroren; Provenienz vollständig (§7.4) |
| B3 Schätzung | ADMISSIBLE → U_raw (bedingt symmetrisch) → U | Formel §6.1 als einzige Implementierung; Sensitivität = Parametervariation derselben Funktion |
| B4 Aggregation | U (+P/Q) → Δ, G nur bei Δ ≠ `null` | Keine Renormierung; Δ = `null` ohne qualifizierenden Kanal; Kappe ±4 |

Jede Stufe schreibt Zähler je Zustand (§2) und je Ausschlussgrund.
Ein Gate-Fehler stoppt die Stufe (HOLD), er wird nicht durch
Schwellenänderung, Poolung oder Normalisierungs-Trick geheilt.

## 10. Berichtspflicht (jede U-Ausweisung)

Immer gemeinsam, je Kontext, als Zähler/Nenner:

1. Kandidatenmenge; OBSERVED (positiv/explizit-null getrennt);
   JOINED (positiv/null-explizit/null-verifiziert getrennt);
   ADMISSIBLE; CONTRIBUTING_POS; CONTRIBUTING_NEG; Quarantäne je
   Grundcode; unbekannt. Chulane heute belegbar: Kandidaten 6.329,
   OBSERVED_POSITIVE-Zeilen 5.352, JOINED (exakt) 5.188,
   unbekannt/quarantäniert 1.141 (Aufteilung erst nach B0),
   ADMISSIBLE/CONTRIBUTING unter dieser Spezifikation **UNKNOWN**
   bis Neu-Export + B0 (positive-only-Altwerte 4.160 Null-Rohwerte,
   1.028 Δ ≠ 0 nur als Altstand kennzeichnen).
2. Nenner `N`, `effective_n`, Snapshot-Datum/-Hash, Filter/Dedup,
   Bracket-Semantik, Primärquelle und Lineage-ID.
3. `p0`-Verteilung je Rolle, κ = 50, Skala 0,20, Kontextfaktor-
   Verteilung, Reliability-Stufen.
4. Kennzeichnung: bedingt symmetrisch, Negativ-U möglich ja/nein,
   Tischgröße unbekannt/diskontiert, Kalibrierung
   NOT_ESTABLISHED, Produktion BLOCKED bis Pilot/Holdout.

## 11. Negativtests (mindestens, synthetisch)

1. Signal-Abwesenheit (gekappte Liste) erzeugt nie negatives U.
2. Abwesenheit ohne vollständige Listen / ohne Quellen-Index ⇒
   unbekannt, nicht `JOINED_ZERO_VERIFIED`.
3. Brainstorm/Rampant Growth/Swords to Plowshares ohne Crosswalk
   ⇒ Quarantäne, kein Join, kein U.
4. `source_card_id` als Oracle-ID angeboten ⇒ Ablehnung.
5. Zwei Gesichter, nur Aggregate ⇒ `DUPLICATE_ORACLE_AGGREGATE`,
   keine Summe.
6. `effective_n = 99` (auch bei N = 755 mit Clusterung) ⇒ nicht
   ADMISSIBLE; `effective_n = null` ⇒ nicht ADMISSIBLE.
7. Falsches Bracket / anderer Commander ⇒ Kontextfaktor 0,
   `INADMISSIBLE`, U = `null`.
8. L95 ≤ p0 ≤ U95 ⇒ ADMISSIBLE mit U = 0, nicht CONTRIBUTING,
   nicht unbekannt.
9. U95 < p0 ohne Auswahlbeweis ⇒ kein Negativ; mit vollständigem
   Beweis ⇒ CONTRIBUTING_NEG.
10. Poolung B3+B4 oder EDHREC+Archidekt zur `effective_n`-
    Erzeugung ⇒ Ablehnung (ein Signal je Familie).
11. Δ ohne qualifizierenden Kanal ⇒ Δ = `null`, nicht 0;
    Preis/Besitz/Simulation ändern U/Δ nicht.
12. Reproduzierbarkeit: gleicher Export-/Registry-/Ledger-Hash ⇒
    gleiche vier Zustandszähler; Sensitivität nutzt dieselbe
    Funktion (keine zweite Implementierung).

## 12. Offene Freeze-Punkte (vor erster Phase-B-Rechnung)

Neu-Export Chulane-B3-Inclusion (dokumentierter Filter/Dedup,
Oracle-ID-Join, Datum + Hash) und analoge Nenner-Provenienz je
Kontext; Quarantäne-Schwelle (§4); `p0`-Schrumpfung und
Rollen-Mindestbesetzung (§7.3); Reliability-Zuordnung (§8);
Kontextfaktor-Tabelle als Ableitung implementiert; Ledger für die
Signal-Crosswalks, falls 376 je als Zahl (statt Intervall
375/378, B3 227–230) zitiert werden soll. Bis dahin: B0 ist
spezifiziert, nicht ausgeführt — **NOT_RUN**, kein ADMISSIBLE-/
CONTRIBUTING-Wert unter dieser Spezifikation behauptet.

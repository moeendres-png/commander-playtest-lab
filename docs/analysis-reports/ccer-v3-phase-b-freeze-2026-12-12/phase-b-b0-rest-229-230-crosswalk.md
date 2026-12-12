# CCER Phase B — B0-Rest: 229-vs-230 geschlossen (deterministischer Crosswalk)

Stand: 2026-12-12. Nur lesend nachgerechnet; keine Produktion, keine
Scorekorrektur, kein Push. Basis: `phase-a-bericht.md`,
`datenabdeckung-chulane.md`, `lane2-chulane-uok-diskrepanz.md`,
`phase-b-u-pipeline-final.md` (§1–§4), `phase-b-b0-ledger-schema.md`
(§6), `phase-b-claim-check-2039.md` (B0-Restpunkt).

**Redaktion vor Push (2026-12-12):** Alle Karten-Einzelnamen in
dieser Datei sind durch neutrale Platzhalter-IDs ersetzt
(`S-01`/`S-02` Split-Vollnamen, `F-01` bis `F-10`
Vorderseiten-Fälle, `Q-01` bis `Q-05` Quarantäne-/
Whole-and-Face-Namen, `N-01` bis `N-09`
`NOT_IN_CANDIDATES`-Fälle; `OID-…`/`SID-…` anstelle der
Einzel-IDs in §2). Grund: Die Provenienz der Einzelnamen
(Signal-Union/Kandidatenmenge, nicht Sammlung) ist aus dieser
Datei nicht belegt. Zahlen, Join-Klassen, Zähler und
num/potential-Werte sind unverändert; die Zuordnung
Platzhalter → Kartenname ist nicht Teil dieser Datei.
Einzelkarten-Nachrechnung ist in dieser Fassung bewusst nicht
möglich und braucht die unredigierte Quelle mit
Provenienz-Beleg außerhalb dieses Pakets. Commander-Kürzel
(TAM/Chulane) bleiben als Scope-Bezeichnung stehen.

## 0. Ergebnis in einem Absatz

**230 ist die korrekte kandidatenlokale B3-Signalzahl, 229 ist ein
Methodenartefakt.** Die B3-Signal-CSV enthält 230 Zeilen / 230
distinkte Karten, und alle 230 lassen sich kandidatenlokal eindeutig
auf die 6.329 V2C-Kandidaten abbilden: 227 per exaktem Vollnamen
(davon 1 Split-Karte im Vollnamen) + 3 per reiner Vorderseite.
Phase A zählte 229, weil ihr Join asymmetrisch war: Signalname exakt
gegen die *Vorderseiten*-Menge der Kandidaten — das trifft die 3
Vorderseiten-Zeilen, verliert aber die Split-Zeile `S-01`,
deren Signalname der Vollname ist (die Kandidaten-Vorderseiten-
Menge enthält nur die Vorderseite von `S-01`). Unter den Ledger-Regeln (`phase-b-b0-ledger-schema.md` §6.4)
sind zusätzlich 2 der 230 quarantänepflichtig (Q-02,
Q-03), sodass die B0-JOINED-Zahl für B3-Signale
**228** lautet (230 OBSERVED-distinkt, 228 JOINED, 2 QUARANTINE,
0 NOT_IN_CANDIDATES) — sobald ein Registry-Snapshot die
Vorderseiten-Eindeutigkeit registryweit belegt (§4). Bis dahin ist
228 eine kandidatenlokale Erwartungszahl, kein ausgeführter B0-Lauf
(NOT_RUN).

## 1. Source-Lock (belegt, nicht angenommen)

| Eingabe | Stand | Beleg |
|---|---|---|
| CPL Main | `7e24e108254569dded323a5cbea520610f893d23` | Token-Helper-Read `branches/main`, 2026-12-12; unverändert gegenüber Phase A |
| B3-Signal-CSV | `data/research/edhrec_20261115/commander_bracket_signals_upgraded.csv`, 58.353 B, Git-Blob `acf7ab552e8966afa9c0c12a3731860d6d94e273`, SHA-256 (CSV-Bytes) `f8f54c14e7ee018f9950194a4a74984c1b728cae83037596a3f78c204de887b4` | Blob-SHA per Token-Helper-Read des Verzeichnisses = Blob-SHA im lokalen Audit-Capture `raw/audit-chu-edhrec-commander_bracket_signals_upgraded.csv.json`; Nachrechnung lief auf exakt diesen Bytes |
| Übrige Signal-CSVs | gesamt Blob `dc1eec9d…`, B2 `31a901fd…`, B4 `d7760fe3…`, B5 `131a09d6…` | dito, alle fünf Blob-SHAs Capture = Main |
| Kandidatenmenge | 6.329 Zeilen, 6.329 distinkte Namen, 6.329 distinkte `oracle_id`, 206 Namen mit ` // ` | lokal nachgezählt aus `data/main/chulane-provisional-v2.part00–03.jsonl`; SHA-256 über sortierte Oracle-IDs (LF-terminiert) `c5ec048b88258f5f48e53aecfd09a5a7fce806ce004050edd0a32366f01b9948` (eigene Kanonisierung, nur zur Identifikation dieses Stands) |
| Inclusion-CSV (Gegenprobe §5) | `data/research/chulane_decklist_inclusion_20261112.csv`, 1.087.966 B, Blob `265f2e4b3dde4d878796fe1b70aee89139072de2`, SHA-256 `650e0404eb10f57cbfc5bea77aa7dc922d8524fdd91ef730c269574e2ed2c58e` | per Token-Helper (Git-Blob) von Main `7e24e108` geladen und nachgerechnet |

Kein 429 aufgetreten. `source_card_id` der Signal-CSVs trifft 0
Kandidaten-Oracle-IDs (alle 5 CSVs) — bestätigt: opake Quellen-ID,
nie Oracle-ID (Pipeline §3.1.1).

## 2. Die drei Join-Regeln und ihre Zahlen (B3, nachgezählt)

Kandidaten-Vorderseite = Teil vor ` // ` (sonst Vollname). In der
Kandidatenmenge sind Vorderseiten kollisionsfrei (6.329 distinkte
Vorderseiten-Schlüssel, 0 Kollisionen; dito NFC+Casefold-Normalisierung).

| Regel | Definition | B3-Treffer (distinkt) | Verfehlt |
|---|---|---:|---|
| R1 exakt | Signalname = Kandidaten-Vollname | **227** (226 einfach + `S-01`) | `F-01`, `F-02`, `F-03` (nur Vorderseite im Signal) |
| R2 Phase A (asymmetrisch) | Signalname ∈ {Kandidaten-Vorderseiten} | **229** | `S-01` (Signal = Vollname, Vorderseiten-Menge enthält nur dessen Vorderseite) |
| R3 deterministisch (Ledger §6.5 Schritte 5–6) | erst R1, dann Vorderseiten-Treffer für den Rest | **230** = 227 + 3 | — |

Damit ist die Restabweichung vollständig erklärt: 229 (R2) und 230
(R3) sind keine widersprüchlichen Zählungen derselben Größe, sondern
Ergebnisse verschiedener Regeln; R2 ist die einzige der drei, die
eine exakt vorhandene Karte verliert, und ist zu verwerfen. Die
Pipeline-Spanne „B3 227–230" zerfällt in 227 (R1), 229 (R2, falsch),
230 (R3) und 228 (R3 minus Quarantäne, §3).

Die 4 nicht-trivialen B3-Zeilen (Beleg je Zeile):

| Signalname | Methode (R3) | Kandidat (Vollname) | `oracle_id` | `source_card_id` (opak) | num/potential |
|---|---|---|---|---|---|
| `S-01` | `EXACT_FULL_NAME_UNIQUE` (Split-Vollname) | `S-01` | `OID-S-01` (Platzhalter, redigiert) | `SID-S-01` (Platzhalter, redigiert) | 48/763 |
| `F-01` | `FRONT_FACE_UNIQUE`* | `F-01 // F-01b` | `OID-F-01` (Platzhalter, redigiert) | `SID-F-01` (Platzhalter, redigiert) | 60/763 |
| `F-02` | `FRONT_FACE_UNIQUE`* | `F-02 // F-02b` | `OID-F-02` (Platzhalter, redigiert) | `SID-F-02` (Platzhalter, redigiert) | 93/763 |
| `F-03` | `FRONT_FACE_UNIQUE`* | `F-03 // F-03b` | `OID-F-03` (Platzhalter, redigiert) | `SID-F-03` (Platzhalter, redigiert) | 50/763 |

\* Kandidatenlokal eindeutig; registryweit erst mit Registry-Snapshot
belegt (§4) und layoutabhängig (Ledger §6.3, UNGEFROREN).

## 3. Quarantäne-Anteil: aus 230 wird JOINED 228

Ledger §6.4 (`requires_crosswalk_names`, Initialstand Q-01 /
Q-02 / Q-03): automatische Methoden sind
für diese Namen verboten, Join nur per `CROSSWALK_VERIFIED` /
`MANUAL_ADJUDICATED`, sonst Quarantäne `AMBIGUOUS_NAME`. Mechanismus,
kandidatenlokal belegt: Jeder der drei Namen ist zugleich Vollname
einer Kandidatenkarte **und** Rückseiten-Name einer anderen
Kandidatenkarte (`Q-01b // Q-01`,
`Q-02b // Q-02`,
`Q-03b // Q-03`) — eine Quellenzeile mit
diesem Namen ist ohne Quellenkonventions-Beleg nicht eindeutig
(Ledger §6.5 Schritt 5, `WHOLE_AND_FACE`).

| Kohorte | Zeilen = distinkt | R1 exakt | + Vorderseite (R3) | R2 Phase A | NOT_IN_CANDIDATES | Quarantäne (§6.4) | JOINED (R3 − Quar.) |
|---|---:|---:|---:|---:|---:|---:|---:|
| gesamt | 242 | 240 | 242 | 241 | 0 | 3 | 239 |
| B2 | 208 | 204 | 207 | 205 | 1 (`N-01`) | 2 | 205 |
| **B3** | **230** | **227** | **230** | **229** | **0** | **2** | **228** |
| B4 | 247 | 242 | 247 | 247 | 0 | 3 | 244 |
| B5 | 222 | 214 | 221 | 221 | 1 (`N-02`) | 1 | 220 |
| **Union B2–B5** | **380 distinkt** (907 Zeilen) | 368 | **378** | 376 | 2 | 3 | **375** |

Alle Zahlen lokal aus den source-gelockten CSVs nachgerechnet.
Damit zerfällt auch die Pipeline-Spanne „376, Crosswalk 375/378":
376 = R2 (asymmetrisch, verliert `S-01` + `S-02`), 378 = R3, 375 = R3 minus 3 Quarantäne-Namen. Die
korrekte Zitierform ist nicht ein Intervall, sondern die
Zustandstabelle: Union OBSERVED 380 distinkt / JOINED 375 /
QUARANTINE 3 / NOT_IN_CANDIDATES 2 (kandidatenlokal, §4-Vorbehalt).
Warnung B2: R2 = 205 und JOINED = 205 sind zahlenmäßig gleich, aber
verschiedene Mengen (R2 verliert 2 Split-Vollnamen und behält die 2
Quarantäne-Namen; JOINED umgekehrt) — Gleichheit der Zahl ist kein
Beleg für Gleichheit der Menge.

Die 10 Vorderseiten-Fälle der Union (R3-Zuwachs über R1):
`F-01`, `F-04`, `F-05`,
`F-06`, `F-02`, `F-07`, `F-08`, `F-09`, `F-03`, `F-10` — je kandidatenlokal eindeutig auf
genau eine ` // `-Karte. Die 2 Split-Vollnamen: `S-01`
(B2/B3), `S-02` (B2). Die 2
NOT_IN_CANDIDATES sind New-Cards-Zeilen ohne Kandidatenkarte
(`N-01` B2, 2/99; `N-02` B5,
6/38) — kein Join-Defekt, sondern Kandidatenmengen-Grenze; sie
zählen als `OBSERVED_NOT_IN_CANDIDATES`, nie als unbekannt-0.

## 4. Was kandidatenlokal **nicht** belegt ist (ehrlicher Vorbehalt)

1. **Registryweite Eindeutigkeit.** R3 ist hier gegen die 6.329
   Kandidaten geprüft, nicht gegen eine Oracle-Registry. Ein
   Vorderseiten-Name könnte registryweit Gesicht einer weiteren,
   nicht-kandidaten Karte sein; dann wäre `FRONT_FACE_UNIQUE`
   falsch und `FACE_AMBIGUITY` richtig. Ohne eingefrorenen
   Registry-Snapshot (Pipeline §3, Ledger §6.1) bleibt jede
   Vorderseiten-Zuordnung eine Erwartung, kein Ledger-Eintrag.
2. **Layout-Allowlist.** Ob die 3 B3-Vorderseiten-Fälle (transform /
   modal_dfc) front-joinbar sind, hängt an der UNGEFRORENEN
   Allowlist (Ledger §6.3). Kandidatendaten tragen kein Layout-Feld;
   Layout ist hier nicht nachgerechnet.
3. **Quellenkonvention.** Dass eine Vorderseiten-Zeile die ganze
   Karte bezeichnet (und nicht nur die Hälfte), ist für EDHREC-
   Signale plausibel, aber im Bestand nicht dokumentiert. Für
   Split/Adventure verlangt Ledger §6.3 genau diesen Beleg.
4. **Signal-Listen bleiben diagnostisch.** Auch JOINED 228/375 macht
   Signale nicht ADMISSIBLE für Primär-U (Kappung + Floor, Pipeline
   §5.3/§6.2; Abwesenheit nie Negativbefund). Die Klärung betrifft
   nur die Identitätszählung OBSERVED→JOINED.

## 5. Gegenprobe Inclusion-Slice (dieselbe Fehlerklasse, größere Zahl)

Aus der source-gelockten Inclusion-CSV (§1), Slice `edhrec, B3`,
Nenner 755 roh (`universe:d0c5bee1271eea0b:755`):

| Regel | Treffer distinkt | Anmerkung |
|---|---:|---|
| R1 exakt | **5.188** / 6.329 = 81,97 % | reproduziert Lane 2 exakt; `decks_with_card = 1`: 2.031, `≥ 10`: 929 (ebenfalls exakt) |
| R2 asymmetrisch | 5.327 | gewinnt 156 Vorderseiten, verliert 17 Split-Vollnamen (u. a. `S-01`, `S-02`) |
| R3 deterministisch | **5.344** / 6.329 = 84,44 % | 5.188 + 156; reproduziert Lane-2-Schätzung als kandidatenlokale Zahl |
| R3 − Quarantäne (§6.4, 3 Namen) | 5.341 | Q-01 / Q-02 / Q-03 |
| R3 − alle Whole-and-Face (5 Namen) | 5.339 | zusätzlich `Q-04` (`Q-04b // Q-04`), `Q-05` (`Q-05b // Q-05`) — kandidatenlokal belegt, in der §6.4-Initialliste **nicht** enthalten |

OBSERVED-distinkt im Slice: 5.352; NOT_IN_CANDIDATES nach R3: 8
(Commander selbst (Chulane), 755/755, plus 7
weitere: N-03, N-04, N-05, N-06, N-07, N-08, N-09). Kandidaten ohne R3-Treffer: 985 (statt 1.141 unter
R1) — Aufteilung JOINED_ZERO_VERIFIED / unbekannt / Quarantäne erst
durch B0c mit vollständigem Quellen-Index, hier UNKNOWN.

**Nicht reproduziert:** Die im Claim-Check zitierte Kommentar-Zahl
„5.287 mit DFC-Front (83,54 %)" ergibt sich aus keiner der drei
Regeln (5.188 / 5.327 / 5.344) und auch nicht nach Quarantäne-Abzug
(5.341 / 5.339). Differenz zu R3: −57, zu R2: −40. Ohne die
Rechenvorschrift des Kommentars ist 5.287 **UNKNOWN / nicht
zitierfähig**; sie darf nicht neben 5.188/5.344 als dritte Zahl
stehen. (Mögliche Ursachen — Layout-Filter, Registry-Eindeutigkeit,
Eligibility — sind Vermutungen, keine Belege.)

**Folge für §6.4:** Die Initialliste (3 Namen) ist kandidatenlokal
unvollständig; mindestens `Q-04` und `Q-05`
erfüllen denselben Whole-and-Face-Mechanismus. Die Liste darf nicht
von Hand gepflegt werden: Sie muss aus dem Registry-Index abgeleitet
werden (`by_any_name`-Kollision Vollname-vs.-Gesicht, Ledger §6.1/
§6.5 Schritt 5) — dann ist sie vollständig per Konstruktion und die
Config-Liste nur noch ein zusätzlicher, begründungspflichtiger
Override.

## 6. Mapping-Ledger: konkrete Erwartungswerte für den ersten B0-Lauf

Für Signal-B3 (diagnostisch) und Inclusion-B3 (Primär-U-Kandidat)
getrennt; ein Ledger je (Quelle × Snapshot × Kontext), Ledger-Schema
`phase-b-b0-ledger-schema.md` §3/§9. Abweichung im exakten Pfad =
Reproduktionsfehler.

| Zähler | Signal B3 (2026-11-15) | Inclusion B3 (2026-11-12, provisorisch) |
|---|---:|---:|
| OBSERVED-Zeilen roh = distinkt | 230 | 5.352 |
| `EXACT_FULL_NAME_UNIQUE` | 227 (inkl. 1 Split-Vollname) | 5.188 (inkl. 17 Split-Vollnamen) |
| `FRONT_FACE_UNIQUE` (Erwartung*) | 3 | 156 |
| QUARANTINE `AMBIGUOUS_NAME` (§6.4) | 2 | 3 (5 bei abgeleiteter Whole-and-Face-Liste) |
| `OBSERVED_NOT_IN_CANDIDATES` | 0 | 8 (inkl. Commander) |
| JOINED (Kandidaten, Erwartung*) | 228 | 5.341 (5.339) |
| Kandidaten ohne JOINED | 6.101 | 988 (990) — davon JOINED_ZERO_VERIFIED UNKNOWN |

\* Erwartung unter Vorbehalt §4 (Registry + Layout + Konvention).
ADMISSIBLE/CONTRIBUTING: für Signale per Definition 0-fähig
(nicht ADMISSIBLE, Pipeline §5.3); für Inclusion bis Neu-Export
UNKNOWN (Pipeline §5.2.5) — siehe
`phase-b-b0-neuexport-spezifikation.md`.

## 7. Offene Punkte

1. Registry-Snapshot einfrieren (Version + Hash, Faces/Layout/
   Legalität/Erscheinung je Oracle-ID) — ohne ihn kein
   `FRONT_FACE_UNIQUE`-Ledger-Eintrag, nur Erwartungszahlen.
2. Layout-Allowlist entscheiden (Ledger §6.3, UNGEFROREN) und
   EDHREC-Quellenkonvention „Vorderseite = ganze Karte" belegen
   oder Vorderseiten-Fälle quarantänieren.
3. `requires_crosswalk_names` aus Registry-Index ableiten statt
   Handliste (mind. +Q-04, +Q-05 kandidatenlokal);
   Crosswalk-Belege für die betroffenen Namen beschaffen oder
   Quarantäne akzeptieren und zählen.
4. 5.287-Kommentarzahl: Rechenvorschrift liefern oder Zahl
   zurückziehen; bis dahin nicht zitieren.
5. Phase-A-Zahlen 229/376 in künftigen Berichten nur noch als
   „R2-Artefakt, ersetzt durch 230/378 (R3) bzw. JOINED 228/375"
   zitieren; alte Dateien werden nicht umgeschrieben.

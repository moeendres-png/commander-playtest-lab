# CCER V3 Phase A — Datenabdeckung Chulane (getrennt von TAM)

Stand: 2026-12-12. Nur lesend + lokal nachgerechnet, nichts gepusht.
Basis: `quellen-audit-phase-a.md` (Repo `moeendres-png/commander-playtest-lab`,
Main `7e24e108254569dded323a5cbea520610f893d23`) und dessen lokale Roh-Captures
unter `~/workspace/cpl-ccer-v3/raw/audit-chu-*` (EDHREC-CSVs + READMEs des
Korpus/Theme/TopDeck/Playgroup-Bestands). Ein frischer Direktabruf des Repos
über den Token-Helper scheiterte in dieser Lane (Netz-/Verbindungsfehler);
alle Repo-Zahlen unten stammen daher aus den Audit-Captures zu genau diesem
Main-Stand, nicht aus einem neueren Stand.

Evidenzklassen: **nachgezählt** = aus den Capture-Dateien selbst neu berechnet;
**README-belegt** = im Repo dokumentiert, nicht dateiweise nachgezählt;
**Angabe** = extern vorgegeben, hier nicht reproduziert.

Bezugsmenge: **6.329 V2C-Karten** (lokal nachgezählt:
`data/main/chulane-provisional-v2.part00–03.jsonl`, 6.329 Zeilen,
6.329 distinkte Namen, 6.329 distinkte oracle_ids; Modell
`CHULANE-LANDVALUE-B3-6TO8P-V2`, B3, 6–8P-Kontext des Blindurteils).

## 1. Abdeckung je Kanal

### 1.1 EDHREC-Signale (Snapshot 2026-11-15, Abruf 10:30 UTC) — nachgezählt

| Kohorte | Nenner N (Modal-`potential_decks`) | Zeilen mit Modal-Nenner | Karten (distinkt) | davon in V2C (Name/DFC-Vorderseite) | Anteil an 6.329 |
|---|---|---|---|---|---|
| gesamt (ohne Bracket) | 9.816 | 233/242 | 242 | 241 | 3,81 % |
| B2 (core) | 556 | 203/208 | 208 | 205 | 3,24 % |
| B3 (upgraded) | 763 | 220/230 | 230 | 229 | 3,62 % |
| B4 (optimized) | 697 | 238/247 | 247 | 247 | 3,90 % |
| B5 (cedh) | 232 | 206/222 | 222 | 221 | 3,49 % |
| **Union B2–B5** | — | — | **380** | **376** | **5,94 %** |

- Die Audit-Zahlen (gesamt 9.816; B2 556 / B3 763 / B4 697 / B5 232) sind
  damit **unabhängig nachgezählt bestätigt** (Modal-Nenner je CSV).
- Nicht-modale Nenner sind kartenbezogen (New-Cards-Zeilen mit kleinerem
  Fenster, einzelne Release-bedingte Nenner): gesamt 9 Zeilen
  (1.241–8.492), B2 5 (50–99), B3 10 (145–718), B4 9 (116–641),
  B5 16 (38–200). Für U ist der zeilenweise Nenner zu verwenden, nicht der
  Kohorten-Nenner.
- Join-Warnung: `source_card_id` der EDHREC-CSVs ist **keine** oracle_id
  (0/380 Treffer gegen die V2C-oracle_ids). Der Abgleich oben läuft über
  Namen inkl. DFC-Vorderseite; ohne DFC-Normalisierung nur 368/380.
  4 Signal-Karten fehlen in V2C auch normalisiert (u. a. zwei Split-Karten
  in `A // B`-Schreibweise und je eine New-Cards-Karte in B2/B5) —
  für diese Karten gibt es kein V2C-Blindurteil, sie sind für CCER
  schlicht nicht im Universum.
- Kategorie-Kappung (Creatures/Lands je 50) + ~5-%-Inclusion-Floor:
  fehlende Karte ≠ Inclusion 0. Nur 376 von 6.329 V2C-Karten (5,94 %)
  haben überhaupt ein Bracket-Signal; für 94,06 % ist EDHREC-Usage
  **unbekannt**, nicht 0.
- Bracket-Kohorten summieren sich auf 2.248 von 9.816 Gesamtdecks
  (22,9 %) — die Mehrheit der Chulane-Decks ist in keiner
  Bracket-Variante klassifiziert (vgl. TAM 13,8 %).
- Bracket = EDHREC-Variantenklassifikation (core/upgraded/optimized/cedh),
  nicht deklariert/verifiziert. Kein Tischbezug, keine Tischgröße.

### 1.2 Listen-Korpus `chulane_corpus` (Refresh 2026-11-15) — README-belegt

| Teilbestand | Listen |
|---|---|
| EDHREC klassifiziert: exhibition (B1) / core (B2) / upgraded (B3) / optimized (B4) / cedh (B5) | 45 / 558 / 764 / 700 / 233 (= 2.300) |
| EDHREC unklassifiziert (`bracket: null`) | 7.528 |
| Archidekt (autor-deklariertes `edhBracket`): B1 / B2 / B3 / B4 / B5 | 28 / 117 / **269** / **263** / 46 (= 723) |
| **Gesamt** | **10.551** (10.150 kanonisch, 401 Duplikate) |
| Bracket-Universen der Tier-Liste (gefilterte Store-Sicht, 10.128 Decks) | B1 59 / B2 608 / B3 889 / B4 814 / B5 256 |

- Arithmetik geprüft: 2.300 + 7.528 + 723 = 10.551; Archidekt-Summe 723;
  10.551 − 401 = 10.150; 10.150 − 22 (Archidekt-Listen mit anderem
  Commander, Chulane im Mainboard) = 10.128 Tier-Universum.
- Die Bracket-Universen (59/608/889/814/256) sind **kleiner** als
  EDHREC+Archidekt je Bracket (73/675/1.033/963/279; Differenzen
  14/67/144/149/23) — das ist die dokumentierte Filter-/Dedup-Sicht des
  Stores, kein Widerspruch, aber ein anderer Nenner. Welcher Nenner für
  CCER gilt, muss der Datenvertrag festlegen; Mischen ist unzulässig.
- Inclusion je Karte ist aus den Listen rechenbar (nicht kategorie-
  gekappt) — potenziell deutlich mehr als die 380 Signal-Karten.
  **Wie viele der 6.329 V2C-Karten im Korpus tatsächlich vorkommen, ist
  hier UNKNOWN**: die 10.551 Einzeldateien liegen lokal nicht vor
  (913.063 Kartenzeilen laut README), eine dateiweise Nachzählung steht
  aus. Keine Zahl dazu behaupten, bevor sie gezählt ist.
- Abgeleitete Inclusion aus einem 1.862-Decks-Teilexport
  (`chulane_decklist_inclusion_20261112.csv`) existiert, nicht nachgezählt.
- Kein Tischbezug (Listen, keine Partien), keine Tischgröße.

### 1.3 Theme-Observations (Snapshot 2026-11-11/12) — README-belegt

- **27.139** Karten×Theme-Zeilen, **147 Kohorten**
  (`edhrec:chulane-teller-of-tales/<theme>`), je Zeile `num_decks` /
  `potential_decks` / `inclusion_pct` / `lift` (54.278 Observations im
  Store). Durchschnitt ~185 Zeilen je Kohorte — das ist eine Zeilen-,
  keine Deckzahl.
- Kein Bracket-Bezug (Theme- statt Bracket-Kohorten), kein Tischbezug.
  Die Nenner je Kohorte stehen in den drei CSVs (~1,74 MB je Teil), die in
  dieser Lane nicht vorlagen: **N_eff je Theme-Kohorte = UNKNOWN**.
  Für bracket-normiertes U sind sie ohnehin nicht direkt verwendbar;
  Wert liegt in der Kartenabdeckung jenseits der 380 Signal-Karten
  (distinkte Karten in den 27.139 Zeilen hier ebenfalls UNKNOWN).

### 1.4 TopDeck (90-Tage-Fenster bis 2026-11-15) — README-belegt

- **7** vollständige Chulane-Turnierlisten (von 4.282 Turnieren /
  69.860 Standings; Data provided by TopDeck.gg).
- Kein Bracket-Label, Tischgröße im Bestand nicht dokumentiert
  (Turnier-Pods sind nicht als 6–8P ausgewiesen). N = 7 liegt unter jeder
  Schwelle (s. §3): nur deskriptiv.

### 1.5 Playgroup — ehrlich dünn

- Im Repo: Card Atlas (1.655 sammlungsbezogene Karten-Records,
  724 OK / 861 PARTIAL / 69 NO_DATA / 1 NOT_FOUND, Stand 2026-11-12/13) —
  **kein** Chulane-kartenbezogener Datensatz; Inhalte hier nicht
  ausgewertet.
- Commander-Seite (Audit-Abruf 2026-12-12, nicht im Repo als Datensatz):
  803 Decks, 394 mit ≥1 Partie, 2.192 Spiele, 37 % Siege. Das ist ein
  Aggregat ohne Karten-Inclusion und ohne Tischgrößen-Split.
- Kartenbezogene Partien-Inclusion/Win-Lift für Chulane: **im Repo nicht
  vorhanden**. Wer P für Chulane will, braucht erst einen datierten
  Capture als Datensatz.

## 2. Differenzen: Deck-Fit-Angabe und Archidekt-Angabe

### 2.1 EDHREC B3 763 (Audit) vs. 755 (Deck-Fit-Angabe); B4 697 vs. 695

- Differenzen: B3 **−8 (−1,05 %)**, B4 **−2 (−0,29 %)**. Die
  Deck-Fit-Zahlen stehen in keiner der hier vorliegenden Dateien
  (weder Audit noch Verträge noch Captures) — ihre Herkunft
  (Snapshot-Datum, Nennerdefinition, Filter) ist **UNKNOWN**.
- Was sich ausschließen lässt (nachgezählt): 755 und 695 kommen als
  kartenbezogene Nenner in den Signal-CSVs **nicht vor** (B3-Nenner:
  145–763, B4: 116–697, s. §1.1). Es ist also kein Zeilen-Nenner,
  sondern ein Kohorten-Nenner aus einer anderen Zählung.
- Plausible Mechanismen, **keiner belegt**:
  1. *Snapshot-Drift*: Signale vom 2026-11-15 10:30 UTC; der Korpus-
     Refresh desselben Tages zählt upgraded 764 / optimized 700
     (+1/+3 gegen die Signale) — EDHREC-Zählungen bewegen sich schon
     innerhalb eines Tages um einstellige Beträge (rollendes
     Zwei-Jahres-Indexfenster). Eine Deck-Fit-Zählung wenige Tage
     früher/später erklärt −8/−2 mühelos.
  2. *Gefilterter Nenner*: Decks nach Dedup/Gültigkeitsfilter statt
     rohem `potential_decks` (die Tier-Universen zeigen, dass Filter
     hier dreistellig wirken können; −8/−2 wäre ein sehr leichter
     Filter, z. B. nur Duplikate innerhalb der Kohorte).
  3. *Andere Deckmenge*: z. B. nur Decks mit vollständiger Liste /
     nur ein Teil-Export (vgl. 1.862er-Teilexport).
- Urteil: **Differenz erklärt sich der Größenordnung nach als
  Snapshot-/Nennerartefakt, ist aber ohne Deck-Fit-Provenienz nicht
  geschlossen (UNKNOWN).** Für CCER gilt der datierte, nachgezählte
  Nenner (763/697, 2026-11-15); die Deck-Fit-Zahlen dürfen nicht
  daneben als zweiter Nenner für dieselbe Kohorte stehen. Klärung
  braucht von der Deck-Fit-Seite: Abrufdatum + Nennerdefinition.

### 2.2 Archidekt B3 213 / B4 199 (Angabe) vs. Korpus B3 269 / B4 263 (README)

- Differenzen: B3 **−56 (−20,8 %)**, B4 **−64 (−24,3 %)** — zu groß für
  Snapshot-Drift allein bei gleichem Bestand, zu klein für eine andere
  Quelle. Im Repo (Audit-Capture, Main `7e24e108`) steht nur
  269/263; 213/199 ist dort **nicht reproduziert**. Ein frischer
  Repo-Abruf zur Gegenprüfung scheiterte in dieser Lane technisch
  (s. Kopf) — die Prüfung ist damit auf den Audit-Stand beschränkt.
- Plausible Mechanismen, **keiner belegt**: Gültigkeitsfilter
  (exakt 100 Karten, Singleton/banned/not-legal sauber, Commander-
  Bindung — 22 Listen im Korpus haben einen anderen Commander),
  Dedup gegen EDHREC-Listen (401 Duplikate im Korpus, davon 222
  quellenübergreifend dieselbe physische Liste), oder ein älterer
  Capture vor dem Refresh 2026-11-15 (+4 Archidekt-Listen allein an
  dem Tag — erklärt −56/−64 nicht).
- Urteil: **UNKNOWN.** 213/199 ist als gefilterte Teilmenge von 269/263
  plausibel (79 %/76 %), aber ohne Filterdefinition nicht verwendbar.
  Für CCER gilt bis zur Klärung der README-Bestand 269/263 mit der
  Kennzeichnung „README-belegt, nicht dateiweise nachgezählt“;
  wer 213/199 nutzen will, muss den Filter liefern. An der
  Scorefähigkeit ändert es nichts (beide > 100, s. §3).

## 3. Scorefähigkeit: CCER N_eff ≥ 30 vs. Deck Fit ≥ 100 (je Kohorte)

N_eff hier = Kohorten-Nenner (Modal-`potential_decks` bzw. Listenzahl);
zeilenweise kleinere Nenner sind in §1.1 ausgewiesen.

| Kohorte | N | CCER ≥ 30 | Deck Fit ≥ 100 |
|---|---|---|---|
| EDHREC gesamt (bracket-frei) | 9.816 | ja* | ja* |
| EDHREC B2 / B3 / B4 / B5 | 556 / 763 / 697 / 232 | ja / ja / ja / ja | ja / ja / ja / ja |
| Korpus EDHREC B1 / B2 / B3 / B4 / B5 | 45 / 558 / 764 / 700 / 233 | ja / ja / ja / ja / ja | **nein** / ja / ja / ja / ja |
| Korpus Archidekt B1 / B2 / B3 / B4 / B5 | 28 / 117 / 269 / 263 / 46 | **nein** / ja / ja / ja / ja | **nein** / ja / ja / ja / **nein** |
| Archidekt-Angabe B3 / B4 (ungeklärt) | 213 / 199 | ja / ja | ja / ja |
| Tier-Universen B1 / B2 / B3 / B4 / B5 | 59 / 608 / 889 / 814 / 256 | ja / ja / ja / ja / ja | **nein** / ja / ja / ja / ja |
| EDHREC unklassifiziert | 7.528 | ja* | ja* |
| Theme-Kohorten (147) | UNKNOWN | UNKNOWN | UNKNOWN |
| TopDeck | 7 | **nein** | **nein** |
| Playgroup (Kartenebene) | kein Datensatz | **nein** | **nein** |

\* Formal über der Schwelle, aber ohne Bracket-Bezug für bracket-
normiertes U nicht tragfähig (nur Gesamt-Popularität).

- Zeilen-Ebene EDHREC-Signale: Alle 907 Bracket-Signalzeilen haben
  Nenner ≥ 30 (Minimum 38 in B5). Nenner ≥ 100 gilt für B3/B4 alle
  Zeilen, B2 203/208, B5 213/222 — die übrigen Zeilen (New Cards)
  sind CCER-scorefähig, aber unter der Deck-Fit-Schwelle.
- Anders als TAM ist bei Chulane auch **B5 scorefähig** (EDHREC 232,
  Korpus 233) — nach beiden Schwellen.
- Die Schwellen sind nicht der Engpass; der Engpass ist die
  **Kartenabdeckung**: scorefähige Kohorten, aber nur 376/6.329
  V2C-Karten (5,94 %) mit Bracket-Signal. Ob der Listen-Korpus diese
  Abdeckung wesentlich hebt, ist die offene Zählung aus §1.2.

## 4. Tischbezug 6–8P: ehrlich nein

- **Kein Kanal** im Bestand trägt eine Tischgröße: EDHREC-Signale und
  Listen-Korpus sind Decklisten ohne Partien; Theme-Observations
  ebenso; TopDeck-Listen ohne dokumentierte Pod-Größe; Playgroup nur
  als Aggregat (803 Decks / 394 mit Partie / 2.192 Spiele) ohne
  Tischgrößen-Split und ohne Kartenebene im Repo.
- Der 6–8P-Bezug existiert bisher nur im **Blindurteil** (V2C-Modell
  `CHULANE-LANDVALUE-B3-6TO8P-V2` inkl. `table_sensitivity` je Karte),
  nicht in der externen Evidenz. Nach Methodenvertrag §3/§4.3 darf
  U/P ohne Tischgrößen-Scope nicht als 6–8P-Evidenz gelesen und
  3–5P-Evidenz nicht auf 6–8P übertragen werden.
- Konsequenz: U für Chulane ist heute „Bracket-Usage, Tischgröße
  unbekannt“; P ist für Chulane heute **nicht scorefähig** (kein
  Datensatz). Beides ist so zu kennzeichnen, nicht zu überbrücken.

## 5. Fazit / offene Punkte

1. Tragfähig jetzt: EDHREC-Bracket-Signale B2–B5 (556/763/697/232,
   nachgezählt, Snapshot 2026-11-15) und Listen-Korpus-Kohorten
   (README-belegt) — alle über CCER- (≥30) und bis auf B1/Archidekt-B5
   auch über Deck-Fit-Schwelle (≥100).
2. Abdeckung ist der Engpass: 376/6.329 V2C-Karten (5,94 %) mit
   Bracket-Signal; Rest = unbekannt, nie 0.
3. Deck-Fit-Differenz (−8/−2) und Archidekt-Angabe (213/199 vs.
   269/263): **UNKNOWN**, Provenienz/Filter von der angebenden Seite
   nötig; bis dahin gelten die datierten Audit-/README-Nenner.
4. Offen zu zählen (braucht lokalen Checkout von Main `7e24e108`):
   distinkte Korpus-Karten ∩ V2C, distinkte Theme-Karten ∩ V2C,
   N_eff je Theme-Kohorte, dateiweise Korpus-Nachzählung.
5. Tischbezug 6–8P in externer Evidenz: **nicht vorhanden**;
   Playgroup-P für Chulane: kein Datensatz im Repo.

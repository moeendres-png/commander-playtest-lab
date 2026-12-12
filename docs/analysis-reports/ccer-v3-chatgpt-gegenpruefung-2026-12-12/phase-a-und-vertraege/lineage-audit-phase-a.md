# CCER V3 Phase A — Lineage-Audit (Quellen-Überlappung / Doppelzählung)

Stand: 2026-12-12. Repo `moeendres-png/commander-playtest-lab`, Main
`7e24e108254569dded323a5cbea520610f893d23` (per GitHub-MCP
`get_file_contents` auf `data/research` frisch bestätigt, identisch zum
Quellen-Audit). Nur lesend, nichts gepusht. Grundlage:
`quellen-audit-phase-a.md`, `datenvertrag-entwurf.md` (Schema
`1.0.0-draft.1`), die 22 TAM-Dateien in
`data/research/tam_evidence_20261211/` (lokal nachgezählt) sowie
Repo-Register `data/provenance/source_inventory.json` /
`src/commander_lab/studio/sources.py`, `source_layers.py` und die
READMEs zu Chulane-Korpus, Playgroup-Atlas, TopDeck, EDHREC-Signalen.
Keine personenbezogenen Daten: nur Aggregate, keine Autor-/Spieler-/
Profilangaben.

Evidenzklassen wie im Quellen-Audit: **nachgezählt** (aus Dateien neu
berechnet), **README-/Register-belegt** (im Repo dokumentiert, nicht
dateiweise nachgezählt), **Angabe** (extern/plausibel, im Repo nicht
verifiziert — nie als Zahl verwenden).

**Wichtige Vorbemerkung:** Die U/P/E-Semantik ist im Datenvertrag
offen (§13.1). Dieses Audit ordnet Doppelzählung daher nach
*Beobachtungsmechanismus* (Familie), nicht nach Kanalbuchstabe. Sobald
U/P/E definiert sind, gilt: Zwei Kanäle, die aus derselben Familie
speisen, sind **eine** Evidenz, egal wie die Kanäle heißen. Die
Familien-Regeln unten sind die Bedingung dafür, dass U/P/E überhaupt
als getrennte Kanäle in G eingehen dürfen.

## 1. Inventar: Wer speist wen

### 1.1 Decklisten-Usage: EDHREC ist Aggregator, kein Ursprung

- **EDHREC-Signale** (TAM B2–B5 + gesamt, Snapshot 2026-11-17;
  Chulane B2–B5, 2026-11-15) sind Aggregate über Decklisten, die
  anderswo gehostet sind. Beleg im Repo (**nachgezählt/Stichprobe**):
  Die EDHREC-Deckdateien des Chulane-Korpus tragen ein `source_url`
  auf die Host-Plattform (Stichprobe: Moxfield-URL mit
  `utm_source=edhrec`); 9.808 Korpusdateien tragen ein `source_url`
  (Code-Search-Zählung). Sowohl `moxfield.com/decks` als auch
  `archidekt.com/decks` kommen darin in Tausender-Größenordnung vor.
  **Der exakte Split Moxfield vs. Archidekt ist nicht verifiziert:**
  Die Code-Search-Trefferzahlen (6.424 + 3.808) summieren sich über
  die 9.808 `source_url`-Dateien, bei 0 Dateien mit beiden Domains —
  die Suchindex-Zählung ist für eine Partition unbrauchbar (Angabe,
  keine Zahl). Verifiziert ist nur: **beide Hosts speisen EDHREC in
  großem Maßstab.**
- Das Quellenregister sagt es explizit (**Register-belegt**,
  `sources.py`, Feld `double_counting_risk`): Archidekt „Decks indexed
  by Archidekt overlap with EDHREC decklists; deduplicate by canonical
  oracle_id fingerprint“; Moxfield „Decks hosted on Moxfield overlap
  with EDHREC aggregations“. Moxfield ist im Register `UNAVAILABLE`/
  `prohibited` und wurde für TAM **nicht geöffnet** (Regel in den
  TAM-Dateien: „no Moxfield“); Moxfield-Evidenz existiert im Bestand
  nur indirekt — als Host hinter EDHREC-Listen, als externe Liste
  eines Guides (nicht geöffnet) und als EDHTuner-Aggregat-Angabe
  (1/18 Tam-Decks als Moxfield-B5 gemeldet, Liste nicht
  identifizierbar — **Angabe**, Quellen-Audit §2.6).
- **Konsequenz:** EDHREC-Aggregat, EDHREC-Einzellisten, Archidekt-Listen
  und (künftige) Moxfield-Listen sind **dieselbe Population mit
  Überlappung**, keine unabhängigen Bestätigungen. Die im
  Quellen-Audit gefeierte Kreuzvalidierung Chandra B3 (EDHREC 440/769
  vs. Archidekt 35/61) ist eine Konsistenzprobe zweier Sichten auf
  überlappende Listen — wertvoll, aber sie darf in G nicht als zwei
  unabhängige N zählen (769 + 61 wäre Doppelzählung der Schnittmenge,
  deren Größe für TAM unbekannt ist: EDHREC-Aggregate geben keine
  Listen-IDs her).
- Konkrete Schnittmenge, wo Listen vorliegen (**nachgezählt**):
  Archidekt-TAM (155 erfasst / 139 gültig) ∩ EDHREC-Listenstichprobe
  (12) = **1 exaktes Fingerprint-Duplikat** (auch im Datensatz
  vermerkt). Archidekt intern: 0 Duplikate (155 eindeutige
  Fingerprints, neu berechnet, 155/155 mit gespeichertem Wert
  identisch). Kuratierte 5, TopDeck 5 und die 1 Zusatzliste haben
  **0** exakte Duplikate gegen Archidekt/EDHREC-Stichprobe
  (nachgezählt, kanonischer Fingerprint s. §3 R4).
- Chulane-Korpus (**README-belegt**): 10.551 Listen (EDHREC
  klassifiziert 2.300 + unklassifiziert 7.528 + Archidekt 723),
  10.150 kanonisch, **401 Duplikate** — davon 222 dasselbe physische
  Deck unter anderer Schreibweise einer zweiteiligen Karte
  (EDHREC- vs. Archidekt-Spelling), erst der Oracle-ID-Fingerprint
  lässt sie kollabieren. Das ist der größte belegte
  Doppelzähl-Befund im Repo: Namens-Fingerprints reichen nicht.
- EDHREC-interne Überlappung (**Register-belegt**): Themen-/Budget-/
  Bracket-Ansichten überlappen die Commander-Seite und dürfen nie
  summiert werden. TAM konkret: Bracket-Kohorten (267+769+209+10 =
  1.255) sind eine Teilmenge der 9.094 Gesamtdecks desselben
  Snapshots; Gesamt- + Bracket-Signal für dieselbe Karte = dieselben
  Decks zweimal. Chulane-Theme-Tabellen (147 Kohorten, README-belegt)
  sind Sichten auf dieselbe Population.
- Abgeleitete Durchschnitte: EDHREC-Average-Liste, DeckCheck-/
  MTGGoldfish-/EDH.Wiki-Averages (23 verworfene Quellgruppen,
  25 DeckCheck-Kandidaten ohne Listen) und EDHTuner-Aggregate sind
  **Derivate** der Decklisten-Usage, keine neue Evidenz. Ein Guide,
  der die EDHREC-Average-Liste analysiert (DeckCortex, s. §1.4), hat
  EDHREC als Eltern-Lineage.

### 1.2 Playgroup: Spiele-Beobachtung, aber Deck-Identität überlappt

- Playgroup misst Partien (Tischbezug), nicht Listen-Präsenz —
  mechanistisch eine eigene Familie. Aber die *Decks* sind dieselben
  physischen Listen, die auch auf Archidekt/Moxfield/EDHREC stehen
  können; und innerhalb von Playgroup zählen wiederholte Partien
  desselben Decks/Pods mehrfach (**Register-belegt**:
  „Pod clustering“, „Repeated matches of the same deck/pilot
  combination“). N Spiele ≠ N unabhängige Decks.
- TAM-Bestand (**nachgezählt**): Die 5 Playgroup-Listen der
  Kohorten-Datei sind exakt die Top-5 der 7 Decks in
  `tam_playgroup_decks.json` (5/5 Partial-Fingerprint-Treffer), und
  die 2 Playgroup-Referenzen in den kuratierten Referenzen sind
  dieselben Decks noch einmal. Wer Kohorten-Datei + Playgroup-Datei +
  kuratierte Referenzen addiert, zählt diese Decks dreifach. Alle 7
  Listen sind partiell (56–97/100): Ein Partial-Fingerprint kann
  Gleichheit belegen, aber **Nicht-Gleichheit nie** — Überlappung zu
  Archidekt/EDHREC ist damit für TAM nicht ausschließbar (unbekannt,
  nicht 0).
- Commander-Seiten-Aggregat (778 Decks / 468 mit Partie / 1.404
  Spiele, 2026-12-11) enthält die 7 Einzeldecks als Teilmenge;
  Aggregat + Einzeldecks = Doppelzählung. Card Atlas (1.655 Records,
  README-belegt) ist dieselbe Playgroup-Population in
  Karten-Sicht — Atlas + Commander-Aggregat + Einzeldecks sind drei
  Sichten, eine Familie.

### 1.3 TopDeck: Turnier-Beobachtung, Listen-Identität überlappt

- TopDeck liefert Turnierlisten + Platzierung (eigene Familie), aber
  dieselbe Liste kann zusätzlich in EDHREC/Archidekt stehen und
  derselbe Spieler mit Kleinständerungen in Folgeturnieren auftreten
  (**Register-belegt**: „Same player entering sequential tournaments
  with minor card swaps“). Für TAM: 5 Turnierlisten, 0 exakte
  Duplikate gegen die übrigen TAM-Listen (nachgezählt) — Near-Dupes
  (1–3 Karten Unterschied) wurden damit nicht ausgeschlossen.
- Repo-interne Kopie (**README-belegt**): Die 7 Chulane-TopDeck-Listen
  in `topdeck_20261115/` sind identisch mit der Bestandsdatei in
  `deckbuilder_1655/`; TopDeck-Snapshots 2026-11-12 und 2026-11-15
  überlappen im 90-Tage-Fenster. Snapshot-Ordner sind keine neuen
  Stichproben.

### 1.4 Guides / Primer: Empfehlung, oft Kopie oder Derivat

- 7 Tam-Guides, 301 Zeilen (**nachgezählt**): empfohlene Karten
  184 Zeilen auf 106 Karten; 45 der 106 Karten werden von ≥2 Quellen
  empfohlen (Verteilung 61×1, 24×2, 13×3, 5×4, 2×5, 1×6 Quellen).
  „Von 6 Guides empfohlen“ ist **keine** 6-fache unabhängige Evidenz:
  Guides lesen einander, lesen EDHREC und kopieren Listen. Wie stark,
  ist im Bestand nicht belegt (**Angabe**: gegenseitige Beeinflussung
  plausibel, Größe unbekannt).
- Guide ↔ kuratierte Liste ist dieselbe Lineage: Draftsim-Guide =
  Draftsim-B3-Liste, FoilTilt-Guide = FoilTilt-B4-Liste, Nerd-Leagues-
  Guide (53 Zeilen, über beide Guide-Dateien verteilt: 31 + 22) =
  Nerd-Leagues-B2/B3/B4-Listen. Wer Guide-Empfehlung **und**
  Listen-Inclusion derselben Quelle zählt, zählt eine Stimme doppelt.
  Die drei Nerd-Leagues-Listen teilen 68–85 von 100 Karten
  (Datensatz-Angabe, paarweise) — ein Autor, ein Baukasten, drei
  Bracket-Etiketten, keine drei unabhängigen Decks im statistischen
  Sinn. Die Zusatzliste (Proxy Scriptorium B3) teilt 85 Karten mit
  Nerd-Leagues-B3 (Jaccard 0,766, nachgezählt) — verwandt, kein
  exaktes Duplikat, aber auch keine unabhängige Beobachtung.
- Ein Guide ist ein Archidekt-Primer (40 Zeilen): Guide-Evidenz und
  Archidekt-Deck sind hier buchstäblich dieselbe Seite. Ob dieses
  Deck in den 139 gültigen Archidekt-Decks steckt, ist aus dem
  Bestand nicht entscheidbar (Liste im Abruf nicht enthalten) —
  unbekannt, nicht 0.
- Ein Guide analysiert die EDHREC-Average-Liste und zitiert ein
  Spellbook-Bracket-Tag (DeckCortex): Eltern-Lineages EDHREC +
  Spellbook, eigene Stimme nur als Expertenurteil, nicht als Usage-
  oder Combo-Beleg. Ein Guide verlinkt seine Liste nur extern auf
  Moxfield (nicht geöffnet): Guide-Zeilen ohne Liste, Host-Lineage
  Moxfield unbekannt.
- Guides fehlen im Quellenregister (12 Quellen, kein Guide-Eintrag) —
  Register-Lücke, s. §4.

### 1.5 Spellbook: Combo-Existenz, Varianten-Multiplizität

- Commander Spellbook ist ein Combo-Register (Existenz/Regelprüfung),
  keine Usage- und keine Spielbeobachtung (**Register-belegt**,
  `COMBO_VERIFIED`). Doppelzähl-Risiko intern: redundante Varianten
  (gleiche Schleife, andere Bounce-Ziele) dürfen nicht als
  unabhängige Stärke-Behauptungen zählen (Register-Wortlaut); der
  Shell-Build im Repo zählt Varianten und warnt vor Inflation
  (Beispiel im Skript-Header: 3.282 Varianten für eine Karte —
  README-/Code-belegt, nicht nachgezählt).
- **Spellbook → EDHREC:** Dass EDHREC Combo-Anzeigen aus Spellbook
  speist, ist **Angabe** (externes Wissen, im Repo nicht verifiziert;
  im Bestand belegt ist nur die umgekehrte Zitierrichtung: ein Guide
  nutzt Spellbook-Tag + EDHREC-Average, und Spellbook-Einträge im
  Repo tragen ein Feld `edhrec_decks`). Für die Lineage heißt das
  vorsorglich: EDHREC-Combo-Sicht und Spellbook-Register als
  **eine** Familie behandeln, bis das Gegenteil belegt ist — nie
  beide als unabhängige Combo-Bestätigung zählen. Spellbook-
  `bracketTag` ist laut Repo-Doku ausdrücklich **kein**
  Bracket-Beleg.
- Spellbook-Combo + Guide-Empfehlung derselben Combo + Inclusion der
  Combo-Karten in Usage sind drei Sichten auf denselben Sachverhalt;
  nur die Usage-Sicht misst Verbreitung, nur Spellbook misst
  Existenz.

### 1.6 Sonstige Bestände mit Kopie-Charakter

- TAM 91 / TAM-Chandra 381 (Owner-Exporte, nur katalogisiert):
  8 Deckset-Überschneidungen, davon 3 unter den 187 qualifizierten
  (**README-belegt**, `tam_objective_sources_20261111.md`). Überlappung
  zu EDHREC/Archidekt-Beständen: offen (README des TAM-Datensatzes).
- `chulane_decklist_inclusion_20261112.csv` ist ein Teilexport
  (1.862 Decks) aus dem Korpus — Derivat, keine zweite Quelle.
  Deckbuilder-1655-Dateien (Playgroup-/TopDeck-/Spellbook-Sichten)
  sind abgeleitete Sichten auf dieselben Snapshots.
- Snapshot-Wiederholung: EDHREC rollierendes 2-Jahres-Fenster;
  Decks, die aus dem Fenster fallen, bleiben im Korpus
  (README-belegt). Zwei Snapshots derselben Quelle teilen den
  Großteil ihrer Decks — Zeitreihen-Punkte sind keine unabhängigen
  Stichproben, N darf nie über Snapshots summiert werden.

## 2. Evidenz-Familien (Vorschlag)

`evidence_family_id` = Beobachtungsmechanismus. Innerhalb einer
Familie zählt pro Kontext (Commander × Bracket × Tischgröße ×
Strategie) **genau eine** primäre Evidenz in G; weitere Sichten sind
Validierung mit `q_factor = 0` für G (oder gar nicht erst Kanal).

| `evidence_family_id` | Beobachtungseinheit | Mitglieder im Bestand | Unabhängig von |
|---|---|---|---|
| `decklisten-usage` | Deckliste (Präsenz) | EDHREC-Aggregate (gesamt/Bracket/Theme/Average), EDHREC-Listen, Archidekt-Listen, Moxfield-Listen (indirekt), kuratierte Listen, Zusatzlisten, EDHTuner-/DeckCheck-/Average-Derivate, TAM-91/381-Exporte | Spiele, Turniere, Combo-Existenz, Empfehlung — aber Deck-Identität kann dieselbe sein (R6) |
| `spiele-beobachtung` | Partie / Kartenereignis im Spiel | Playgroup Card Atlas, Commander-Aggregate, Einzeldeck-Bilanzen | Usage (Deck kann identisch sein) |
| `turnier-beobachtung` | Turnierliste + Ergebnis | TopDeck, EDHTop16 | Usage (Liste kann identisch sein) |
| `combo-register` | Combo-Variante (Existenz) | Spellbook-Register, EDHREC-Combo-Sicht (vorsorglich), Spellbook-Tags in Guides | Usage/Spiele (misst keine Verbreitung) |
| `experten-empfehlung` | Empfehlungs-Zeile / Primer-Urteil | Guides, Primer, kuratierte Bracket-Urteile | Usage — außer die Guide-Liste selbst, die ist `decklisten-usage` mit Guide-Lineage |

Entscheidend ist die Trennung **Familie ≠ Quelle ≠ Kanal**: EDHREC
allein besetzt drei Familien (Usage-Aggregat, Combo-Sicht,
Average-Derivat der Usage), und `decklisten-usage` hat fünf Quellen.
U/P/E dürfen nur dann alle drei in G eingehen, wenn ihre
`evidence_family_id` paarweise verschieden ist; sonst kollabieren sie
auf einen Beitrag (R1).

## 3. Lineage-Regeln (konkret, validator-prüfbar)

Ergänzung zum Datenvertrag §4.4 (je Kanal) und §11 (Invarianten).
Neue Pflichtfelder je Kanal, `null` nur bei `MISSING`/`INADMISSIBLE`
wie bisher:

| Feld | Regel |
|---|---|
| `evidence_family_id` | Enum aus §2, Registry-vergeben wie `source.name_code` (§13.7 des Vertrags). |
| `lineage_id` | `<familie>:<ursprungs-quelle>:<snapshot/capture>:<kohorte>`, z. B. `decklisten-usage:edhrec:2026-11-17:bracket-b3`, `decklisten-usage:archidekt:2026-12-11:bracket-b3`, `experten-empfehlung:nerd-leagues:2026-10-08:b2-b3-b4`. Stabil über Datei-Splits (Guide-Teile 1/2 = eine Lineage) und Ordner-Kopien (TopDeck 1655 = 20261115). |
| `parent_lineage_ids[]` | Für Derivate/Kopien: Average-Analyse → `[decklisten-usage:edhrec:…:average]`, Guide mit Moxfield-Liste → Host-Lineage, EDHREC-Liste mit `source_url` → Host-Quelle (archidekt/moxfield) als Parent. Leer nur bei Primärbeobachtung. |
| `origin_source_code` / `host_source_code` | Ursprung (wer die Liste erstellt/gespielt hat, soweit bekannt, sonst `null` = unbekannt) getrennt vom Host (wo sie abgerufen wurde). EDHREC ist fast nie Ursprung, sondern Aggregator/Host. |
| `observation_unit` | `DECKLIST` / `GAME` / `TOURNAMENT_ENTRY` / `COMBO_VARIANT` / `RECOMMENDATION`. Verhindert, dass Spiele-N und Listen-N in einem Nenner landen. |
| `dedup_basis` | `ORACLE_FINGERPRINT` / `PARTIAL_FINGERPRINT` / `AGGREGATE_NO_IDS` / `NONE`. Aggregate ohne Listen-IDs (EDHREC-Signale) können Überlappung **nicht** widerlegen — das muss im Datensatz stehen, nicht im Kopf des Lesers. |

Regeln:

- **R1 Ein Beitrag pro Familie.** In G geht pro
  `evidence_family_id` höchstens ein Kanalbeitrag ein. Speisen zwei
  Kanäle (z. B. U und P) aus derselben Familie, wählt die
  G-Formelversion den Primärkanal (größeres dedupliziertes N_eff,
  dann jüngerer Snapshot); der andere wird `q_factor = 0` mit
  Status unverändert (Evidenz existiert, zählt nur nicht doppelt)
  und als Validierung ausgewiesen. Kein Mittelwert aus beiden als
  „zwei Quellen“.
- **R2 Aggregat schlägt Liste nicht doppelt.** EDHREC-Aggregat und
  Listen-Inclusion aus Archidekt/EDHREC/Moxfield sind eine Familie:
  Entweder Aggregat (großes N, kategorie-gekappt, keine IDs) **oder**
  deduplizierte Listen (kleineres N, exakte Inclusion, Fingerprints)
  als Primärbeitrag; das andere ist Konsistenzprobe. Die
  Chandra-Übereinstimmung (57,2 % vs. 57,4 %) ist genau so zu
  berichten — als Probe, nicht als N = 830.
- **R3 Teilmenge nie addieren.** Bracket-/Theme-/Budget-Kohorten sind
  Teilmengen der Gesamtpopulation desselben Snapshots; Playgroup-
  Einzeldecks sind Teilmenge des Commander-Aggregats; Teilexporte
  (1.862er-CSV) Teilmenge des Korpus. Validator: gleiche
  `lineage_id` bis auf Kohorten-Suffix ⇒ Nenner-Addition verboten
  (Invariant V-16 neu).
- **R4 Fingerprint-Dedup identischer Listen.** Kanonischer
  Fingerprint = SHA-256 über sortierte `(oracle_id, quantity)` des
  Mainboards inkl. Commander, Maybeboard/Sideboard ausgeschlossen,
  DFC-/Split-Schreibweisen über Oracle-ID kollabiert (Chulane-Befund:
  222 Duplikate nur so sichtbar), volle 64 Hex (die 16-Hex-Kürzung in
  Teilen des Bestands ist für neue Datensätze verboten —
  Kollisions-/Verwechslungsrisiko ohne Nutzen). Gleicher Fingerprint
  = ein Deck, egal wie viele Hosts/Guides/Snapshots es zeigen;
  `duplicate_of` auf die früheste Lineage. N_eff einer Listen-Evidenz
  = Zahl eindeutiger Fingerprints, nie Zahl erfasster Dateien
  (Chulane: 10.150 statt 10.551; TAM-Archidekt: 139 statt 155 nach
  Validität, davon 1 auch in EDHREC-Stichprobe).
- **R5 Near-Dupes clustern, nicht ignorieren.** Jaccard ≥ 0,95
  (Bestands-Schwelle in der Kohorten-Datei) = gleiches Deck-Cluster,
  zählt einmal. Jaccard 0,70–0,95 (z. B. Zusatzliste vs.
  Nerd-Leagues-B3: 0,766; Nerd-Leagues B2/B3/B4 untereinander) =
  verwandte Builds: als Cluster mit `cluster_id` führen und in
  N_eff mit Gewicht < 1 oder als ein Build mit Bracket-Varianten
  zählen — die konkrete Gewichtung ist Rubrik-Entscheid, aber
  „3 unabhängige Decks“ ist verboten. Schwelle und Verfahren
  versioniert in der Rubrik.
- **R6 Deck-Identität familienübergreifend.** Dasselbe Deck in
  Usage + Turnier + Spiele ist ein Deck mit drei Beobachtungen,
  keine drei Decks. Cross-Family-Bestätigung („steht in Listen
  **und** gewinnt Turniere“) ist zulässig und wertvoll, muss aber
  als korrelierte Evidenz gekennzeichnet werden; G darf die
  Beiträge nicht wie unabhängige Stichproben gewichten (q-Faktor
  der zweiten Familie gedeckelt, Deckel in der G-Formelversion).
  Partial-Listen (Playgroup) können Identität nur positiv belegen;
  fehlender Fingerprint-Treffer heißt `dedup_basis =
  PARTIAL_FINGERPRINT`, Überlappung unbekannt — nie „unabhängig“.
- **R7 Guide-Kopien.** Eine Guide-Quelle = eine Lineage, egal wie
  viele Dateien/Bracket-Listen/Zeilen (Nerd Leagues: 53 Zeilen +
  3 Listen = 1 Lineage). Guide-Empfehlung und die eigene Liste
  desselben Guides sind zwei Familien, aber eine Lineage-Herkunft:
  nur eine davon darf Primärbeitrag sein, die andere Validierung
  (sonst bestätigt der Guide seine eigene Liste). Empfehlungs-Zählung
  pro Karte = Zahl unabhängiger Lineages, nicht Zeilen; Kopie-
  Verdacht (gleiche Liste/Quote/Reihenfolge in zwei Guides) ⇒
  `parent_lineage_ids` setzen und nur einmal zählen. Bis ein
  Kopie-Nachweis vorliegt, bleibt „45 Karten von ≥2 Guides
  empfohlen“ eine Obergrenze unabhängiger Stimmen, keine Zahl.
- **R8 Combo-Varianten deduplizieren.** Spellbook-Beitrag pro Karte
  = Existenz (ja/nein) bzw. Zahl deduplizierter Combo-Kerne
  (Kartenmenge + Ergebnis, Varianten mit austauschbaren Teilen
  kollabiert), nie rohe Variantenzahl. EDHREC-Combo-Sicht und
  Spellbook-Register sind bis zum Gegenbeleg eine Familie (R1);
  `bracketTag` ist kein Bracket-Beleg und erzeugt keine
  Bracket-Evidenz.
- **R9 Spiele/Turniere clustern.** Spiele-N_eff = eindeutige
  Deck-Fingerprints (bzw. Deck-Cluster nach R5) mit Partien, nicht
  Partienzahl; wiederholte Partien desselben Decks erhöhen die
  Präzision der Win-Rate, nicht die Deck-Stichprobe. Turnier-N_eff
  analog über Listen-Cluster über Events hinweg (Kleinständerungen
  = R5-Cluster), ohne Spieleridentität zu speichern (Fingerprint
  statt Person, Privacy §10 des Vertrags).
- **R10 Snapshot-Lineage.** Jeder Snapshot ist eine Lineage-Version
  (`snapshot_seq` je Quelle, Vertrag §9.1); derselbe Deck-
  Fingerprint in zwei Snapshots zählt pro Snapshot einmal und über
  Snapshots nie additiv. Rolling-Window-Quellen (EDHREC) müssen
  Fenster und Capture-Datum in der `lineage_id` tragen; ein
  Korpus, der Fenster-Aussteiger behält, ist eine eigene Lineage
  (`repo:chulane-corpus`), nicht „EDHREC aktuell“.
- **R11 Derivate erben, sie bestätigen nicht.** Average-Listen,
  EDHTuner-/DeckCheck-Aggregate, Teilexport-CSVs, 1655er-Sichten und
  Guide-Analysen fremder Aggregate tragen `parent_lineage_ids` und
  dürfen nie Primärbeitrag einer Familie sein, solange die
  Eltern-Lineage verfügbar ist. Ist nur das Derivat verfügbar
  (Moxfield-B5-Angabe), ist der Kanal `INADMISSIBLE` oder
  deskriptiv — nicht „zweite Quelle“.
- **R12 Unbekannte Überlappung ist ein Status, keine Null.** Wo
  `dedup_basis = AGGREGATE_NO_IDS` oder `PARTIAL_FINGERPRINT` ist,
  führt der Kanal `overlap_status = UNKNOWN` (neues Feld) und G
  behandelt die Familie als eine Evidenz mit dem größten
  Einzel-N_eff als Obergrenze — nie als Summe. Erst ein
  Fingerprint-Abgleich darf `overlap_status = MEASURED` mit
  Schnittmengengröße setzen (wie TAM: 1 von 12 bzw. 401 von 10.551).

Neue Invarianten (Ergänzung zu Vertrag §11): **V-16** keine
Nenner-Addition innerhalb einer Lineage-Familie mit
Teilmenge-Beziehung; **V-17** höchstens ein G-Beitrag mit
`q_factor > 0` pro `evidence_family_id`; **V-18** `lineage_id`/
`evidence_family_id` vorhanden und registry-gültig, sobald Kanal
nicht `MISSING`; **V-19** Derivat (`parent_lineage_ids` nicht leer)
ist nie alleiniger Primärbeitrag bei verfügbarer Eltern-Lineage;
**V-20** N_eff ≤ Zahl eindeutiger Fingerprints, wo
`dedup_basis = ORACLE_FINGERPRINT`.

## 4. Was im Bestand schon richtig ist / Lücken

Richtig (behalten): „Cohorts never pooled“ in allen TAM-Dateien;
Fingerprint-Dedup mit Cross-Check Archidekt↔EDHREC (1 Treffer
gefunden und vermerkt); `already_captured_not_repeated` (11 Einträge)
in den Zusatzquellen; Oracle-ID-Fingerprint im Chulane-Store;
`double_counting_risk` je Quelle im Register; neutrale
Turnier-Kennungen statt Spielernamen; Moxfield nicht geöffnet statt
halb zitiert.

Lücken: (1) Keine `evidence_family_id`/`lineage_id` im Datenvertrag
— `source.name_code` allein kann Überlappung nicht ausdrücken
(EDHREC-Aggregat vs. Archidekt-Liste sehen wie zwei Quellen aus).
(2) Guides fehlen im Quellenregister. (3) Zwei Fingerprint-Formate
(64 Hex Archidekt, 16 Hex kuratiert/Kohorten/Playgroup-partial) und
Namens- statt Oracle-ID-Basis in den TAM-Dateien — für TAM folgenlos
(0/1 Treffer), für Chulane nachweislich falsch (222 Fälle).
(4) EDHREC-Aggregate ohne Listen-IDs: Schnittmenge zu Archidekt/
Moxfield prinzipiell unmessbar, solange nur Aggregate vorliegen.
(5) Playgroup-Partial-Listen verhindern jeden Unabhängigkeits-
Nachweis. (6) Spellbook→EDHREC-Richtung unverifiziert (Angabe).
(7) Exakter Moxfield/Archidekt-Split hinter EDHREC unverifiziert
(Suchindex-Zählung inkonsistent).

## 5. Fazit für U/P/E

Größtes Doppelzähl-Risiko ist nicht ein einzelnes Duplikat, sondern
die Architektur: **EDHREC aggregiert Archidekt-/Moxfield-Listen**,
also sind die drei naheliegendsten Usage-Quellen eine Familie.
Zweitgrößtes Risiko: Guide-Empfehlung + eigene Guide-Liste +
EDHREC-Inclusion derselben Karten als drei Stimmen. Drittgrößtes:
Teilmenge-Addition (Bracket + Gesamt, Einzeldeck + Aggregat,
Snapshot + Snapshot, Ordner-Kopie + Original). Mit Familien-/
Lineage-IDs (R1–R12, V-16–V-20) ist das alles validator-prüfbar;
ohne sie ist jede G-Aggregation aus U/P/E eine mögliche
Doppelzählung mit unbekannter Größe — und unbekannt ist nach
Vertrag §1 nie 0.

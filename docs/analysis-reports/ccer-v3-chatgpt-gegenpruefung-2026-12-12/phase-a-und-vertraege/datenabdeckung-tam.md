# CCER V3 Phase A — Datenabdeckung TAM (getrennt, nur lesend)

Stand: 2026-12-12. Grundlage: `quellen-audit-phase-a.md` (Main
`7e24e108254569dded323a5cbea520610f893d23`, Repo
`moeendres-png/commander-playtest-lab`). Alle Zahlen unten sind lokal
nachgerechnet aus den im Audit geholten Repo-Dateien
(`audit-unwrapped/`, 22 Dateien aus `data/research/tam_evidence_20261211/`)
plus Kandidatenmenge `data/main/tam-provisional-v2.jsonl`. Nichts gepusht,
nichts im Repo verändert, keine neuen Abrufe.

**Kandidatenmenge:** 1.649 V2C-Karten (TAM, B3-Kontext). Lokal liegt die
V2-Datei mit 1.649 Zeilen / 1.649 eindeutigen Oracle-IDs / 1.649
eindeutigen Namen vor; V2C hat laut `data/pr2324/manifest-v2c.json` und
`REPORT-v2c-4to8p.md` dieselbe Zeilenzahl 1.649 (alle 240 TAM-Einträge in
`corrections-v2c.jsonl` matchen Name + Oracle-ID der V2-Menge). Annahme,
ausdrücklich: V2C-Identitätsmenge = V2-Identitätsmenge. Die V2C-Dateien
selbst liegen lokal nicht vor; falls V2C Identitäten getauscht hätte,
wären die Schnitte unten entsprechend zu korrigieren — **UNKNOWN**, bis
die V2C-Datei lokal geprüft ist.

**Matching:** Namensabgleich normalisiert (Kleinschreibung, Akzente,
Apostrophe), DFC-Vorderseiten auf die volle Kandidaten-Identität gemappt
(54 DFC-Kandidaten). Oracle-IDs stehen in den Evidenzdateien nicht zur
Verfügung; ein ID-basierter Abgleich ist damit **nicht** möglich
(Namens-Matching ist die schwächere Form, hier aber eindeutig: keine
Namensduplikate in der Kandidatenmenge). Ein Deck-Eintrag „Jiang Yanggu"
(ohne Zusatz, Archidekt B3) wurde **nicht** auf „Jiang Yanggu,
Wildcrafter" gemappt (mehrdeutig); die Karte ist über ein zweites Deck
ohnehin beobachtet, die Zählung ändert sich dadurch nicht.

## 0. Drei Abdeckungsbegriffe (nicht vermischen)

1. **Beobachtet:** Karte kommt in der Kohorte mindestens einmal vor
   (Signalzeile bzw. Listenplatz, n > 0).
2. **Bestimmbar:** Inclusion n/N ist für die Karte aus der Kohorte
   ableitbar — bei vollständigen Listen auch als echtes n = 0
   (nachgewiesene Nichtauswahl *innerhalb dieser Kohorte*).
3. **UNKNOWN:** keine ableitbare Inclusion. **Fehlend ≠ 0**, überall.

EDHREC-Signale sind kategorie-gekappt (max. 50 je Kategorie; in B3 sind
Lands und Planeswalkers je exakt 50) und haben einen beobachteten
Inclusion-Floor von ~5 % (B3: Minimum 5,07 %, keine Zeile darunter).
Abwesenheit in einer Signaldatei ist daher UNKNOWN, nie 0 und nie ein
Negativbefund. Umgekehrt sind Archidekt-/Listen-Kohorten vollständig:
dort ist n = 0 ein echter Wert der Kohorte (aber eben nur dieser
auswahlverzerrten Kohorte, nicht der Population).

## 1. Abdeckung je Evidenzkanal / Kohorte

Denominator durchgehend 1.649 Kandidaten. „Außerhalb" = in der Kohorte
beobachtete Karten, die **nicht** in der Kandidatenmenge sind (die
Kandidatenmenge ist ein B3-Funktionspool, kein vollständiges
TAM-Universum).

### 1.1 U — EDHREC Bracket-Signale (Snapshot 2026-11-17, Varianten-Klassifikation)

| Kohorte | N (Decks) | Signalzeilen | beobachtet ∩ Kandidaten | Abdeckung | UNKNOWN | außerhalb |
|---|---:|---:|---:|---:|---:|---:|
| B2 (core) | 267 | 263 | 262 | 15,9 % | 1.387 | 1 |
| **B3 (upgraded)** | **769** | **269** | **269** | **16,3 %** | **1.380** | **0** |
| B4 (optimized) | 209 | 265 | 265 | 16,1 % | 1.384 | 0 |
| B5 (cedh) | 10 | 330 | 285 | 17,3 % | 1.364 | 45 |
| Gesamt (kein Bracket) | 9.094 | 271 | 271 | 16,4 % | 1.378 | 0 |

- B3-Inclusion der 269 Zeilen: 40 Karten ≥ 50 %, 97 Karten 20–50 %,
  132 Karten 5–20 %. Unter ~5 % ist nichts beobachtbar (Floor).
- Union B2∪B3∪B4: 341 Kandidaten (20,7 %); mit B5: 433 (26,3 %). Die
  Bracket-Signale beschreiben nur 1.255 von 9.094 Gesamtdecks (13,8 %,
  Audit §2.1) — eine klassifizierte Minderheit.
- B5 hat 45 beobachtete Karten außerhalb des Kandidatenpools: der Pool
  ist B3-zentriert und deckt das B5-Universum sichtbar nicht ab.
- Tomik-Nenner (B3: 763 statt 769) wie im Audit; zeilenweiser Nenner.

### 1.2 U — Archidekt-Listen (Capture 2026-12-11, autor-deklariertes Bracket, nur gültige Listen)

Vollständige Listen ⇒ Inclusion für **alle 1.649** Kandidaten bestimmbar
(inkl. echtem n = 0). „Beobachtet" = n > 0.

| Kohorte | N (Listen) | beobachtet (n > 0) | Anteil | echtes n = 0 | bestimmbar |
|---|---:|---:|---:|---:|---:|
| B1 | 1 | 84 | 5,1 % | 1.565 | 1.649 |
| B2 | 18 | 623 | 37,8 % | 1.026 | 1.649 |
| **B3** | **61** | **914** | **55,4 %** | **735** | **1.649** |
| B4 | 24 | 679 | 41,2 % | 970 | 1.649 |
| B5 | 3 | 183 | 11,1 % | 1.466 | 1.649 |
| ohne Bracket | 32 | 822 | 49,8 % | 827 | 1.649 |
| alle gültigen (gepoolt, nur deskriptiv) | 139 | 1.561 | 94,7 % | 88 | 1.649 |

- B3-Inclusion-Verteilung über die Kandidaten: 735× n = 0, 364× n = 1,
  289× n = 2–5, 221× n = 6–30, 40× n ≥ 31 (Maximum 58/61).
- Alle 269 EDHREC-B3-Karten kommen auch in Archidekt B3 mindestens
  einmal vor (Schnitt = 269); Archidekt B3 beobachtet 645 weitere
  Kandidaten, die EDHREC B3 nicht listet (Kappung/Floor, nicht
  Widerspruch). Union beobachtet B3: 914 (55,4 %).
- Poolung über Brackets ist unzulässig (Methodenvertrag §4.2); die
  139er-Zeile ist nur eine Bestandsbeschreibung, keine Kohorte.
- Auswahlbias wie Audit §2.3 (1000er-Suchkappung, Detailauswahl);
  Abdeckung der Archidekt-Gesamtpopulation: **UNKNOWN**.

### 1.3 U — übrige Listen-Kohorten (alle klein)

| Kohorte | N | beobachtet ∩ Kandidaten | Anteil | bestimmbar | Anmerkung |
|---|---:|---:|---:|---:|---|
| EDHREC-Listen optimized/Planeswalkers | 12 | 392 | 23,8 % | 1.649 | B4-Klassifikation, `bracket_reported=null`, 429-verzerrt; 36 Karten außerhalb des Pools |
| Kuratiert B2 / B3 / B4 | 1 / 2 / 2 | 93 / 142 / 144 | 5,6 / 8,6 / 8,7 % | 1.649 je Liste | vollständige Listen (99 + Commander); B3-Listen enthalten 5 Karten außerhalb des Pools |
| TopDeck Turnierlisten | 5 | 281 | 17,0 % | 1.649 | kein Bracket-Label; 19 Karten außerhalb |
| Proxy Scriptorium | 1 | 99 | 6,0 % | 1.649 | B3-berichtet, verwandt mit Nerd-Leagues-B3 |

Diese Kohorten sind als U-Nenner nicht tragfähig (N ≪ 30), sie zeigen
aber: Listen-Evidenz beobachtet pro Liste nur ~6 % des Pools; erst
Dutzende Listen füllen die Abdeckung (Archidekt B3: 55,4 % bei 61).

Deskriptive Gesamtbilanz (alle Kohorten oben plus Guides, gepoolt nur
als Zählung): 1.586 von 1.649 Kandidaten (96,2 %) kommen irgendwo
mindestens einmal vor; 63 Kandidaten sind in **keiner** vorliegenden
Quelle beobachtet. Das ist keine scorefähige Abdeckung, nur Bestand.

### 1.4 E — Guides (Angabe „7 Quellen / 299 Einträge" geprüft)

- **7 Quellen: stimmt.** Zeilen: **299 ist der eingefrorene Stand** in
  der `validation`-Sektion; die Dateien enthalten nach der dokumentierten
  Korrektur (Shalai-Split + 1 Cut) **301 Zeilen** (184 recommended,
  50 conditional, 63 mention, 4 recommended_cut). Wer „299" zitiert,
  zitiert den Vor-Korrektur-Stand.
- Beobachtet: 142 Kandidaten (8,6 %) über alle Zeilenarten, 9 Karten
  außerhalb des Pools; nur `recommended`: 106 Kandidaten (6,4 %),
  alle im Pool. 1.507 Kandidaten (91,4 %) haben **keine** Guide-Zeile —
  UNKNOWN, nicht negativ.
- Bracket-Kontext: 120/301 Zeilen ohne Bracket-Angabe, 76 exakt B3,
  108 mit B3 im Bereich (nur 2 Quellen). Rest B2/B4/Bereiche.
- CCER-E-Bedingung (≥ 2 unabhängige, mechanisch begründete Guides):
  Unabhängigkeit und mechanische Begründung sind in den Daten **nicht
  kodiert** (jede Zeile hat ein `quote`, aber kein Unabhängigkeits-/
  Begründungs-Flag) ⇒ nur Obergrenzen zählbar:
  - `recommended` aus ≥ 2 verschiedenen Quellen: **45 Karten**
    (2,7 %); ≥ 3 Quellen: 21.
  - Davon mit Bracket-Angabe inkl. B3: **7 Karten** (0,4 %);
    exakt B3: 1 Karte.
  - Alle Zeilenarten ≥ 2 Quellen: 69 Karten.
  Wie viele davon die volle E-Bedingung erfüllen: **UNKNOWN**
  (Obergrenze 45, B3-bezogen Obergrenze 7).

### 1.5 P — Playgroup

**Card Atlas (Sammlungsbestand, 1.655 Karten, Stand 2026-11-12/13)** —
nur Aggregate aus dem Repo-README (Audit §3), keine Karteninhalte
ausgewertet:

| Status | Karten | Anteil |
|---|---:|---:|
| OK | 724 | 43,7 % |
| PARTIAL (`insufficient_sample`) | 861 | 52,0 % |
| NO_DATA | 69 | 4,2 % |
| NOT_FOUND | 1 | 0,1 % |
| OK + PARTIAL | 1.585 | 95,8 % |

- **TAM-Anteil: UNKNOWN / nicht bestimmbar.** Der Atlas ist ein
  sammlungsbezogener Bestand (1.655 Sammlungskarten), keine
  TAM-Kandidatenliste; ein Karten-Schnitt gegen die 1.649 würde
  Sammlungsinhalte auswerten (im Audit bewusst unterlassen) und wäre
  selbst dann keine TAM-spezifische Partien-Evidenz: Das Aggregat trägt
  keinen Commander-/Bracket-/Tischgrößen-Bezug zu TAM. PARTIAL ist
  zudem ausdrücklich „nicht als 0 lesen" (README), NO_DATA ist
  quellenleer — beides ist UNKNOWN, nicht neutral.
- **TAM-Playgroup im Repo:** 7 Partial-Listen (0 vollständig,
  56–97/100 extrahiert), davon 3 mit B3-Tag. Beobachtet (Untergrenze):
  318 Kandidaten (19,3 %), B3-getaggt 210 (12,7 %). Inclusion daraus ist
  nur eine Untergrenze; Abwesenheit ist UNKNOWN (fehlende Namen).
  Commander-Aggregat 2026-12-11: 778 Decks, 468 mit Partie, 1.404 Spiele
  — kein kartenbezogener Nenner.
- CCER-P-Bedingungen (≥ 300 Spiele je Arm, ≥ 20 Piloten, ≥ 25 Decks,
  ≤ 15 % je Pilot, Intervall ohne 0): mit diesem Bestand für **0 Karten**
  erfüllbar/nachweisbar. P ist für TAM derzeit leer, nicht neutral.

## 2. Schwellen-Vergleich: CCER (N_eff ≥ 30) vs. Deck Fit (N ≥ 100)

„Deck Fit ≥ 100" wird hier als die im Auftrag genannte alternative
N-Schwelle angewendet; eine darüber hinausgehende Definition liegt in
den lokalen Phase-A-Dokumenten nicht vor (**UNKNOWN**, ob Deck Fit
zusätzliche Bedingungen stellt). N = Kohorten-Nenner (Decks/Listen)
einer einzelnen Quelle × einem Bracket; keine Poolung. Schwellen-Pass
ist notwendig, nicht hinreichend: q_U-Staffel und Rollenprioren p0 sind
vor Phase B noch einzufrieren (Methodenvertrag §10) — finale
Scorefähigkeit ist bis dahin **UNKNOWN**, gezählt wird der
Schwellen-Pass.

### 2.1 Kohorten

Bracket-bezogene U-Kohorten (ohne Bracket ausgeschlossen, s. u.):

| Kohorte | N | CCER ≥ 30 | Deck Fit ≥ 100 |
|---|---:|:---:|:---:|
| EDHREC B2 | 267 | ✅ | ✅ |
| EDHREC B3 | 769 | ✅ | ✅ |
| EDHREC B4 | 209 | ✅ | ✅ |
| EDHREC B5 | 10 | ❌ | ❌ |
| Archidekt B3 | 61 | ✅ | ❌ |
| Archidekt B4 / B2 / B5 / B1 | 24 / 18 / 3 / 1 | ❌ | ❌ |
| EDHREC-Listen / Kuratiert / TopDeck / Proxy | 12 / ≤ 2 / 5 / 1 | ❌ | ❌ |

- **CCER: 4 Kohorten** bestehen (EDHREC B2/B3/B4 + Archidekt B3).
- **Deck Fit: 3 Kohorten** bestehen (nur EDHREC B2/B3/B4).
- Der gesamte Unterschied der beiden Schwellen ist **eine Kohorte**:
  Archidekt B3 (N = 61) — die einzige vollständige Listen-Kohorte mit
  Bracket-Bezug oberhalb von 30.
- Nicht gezählt trotz N ≥ Schwelle: EDHREC-Gesamt (N = 9.094, kein
  Bracket) und Archidekt ohne Bracket (N = 32) — ohne Bracket-Bezug
  kein bracket-normiertes U, unabhängig von der Schwelle.
- E und P haben eigene Bedingungen statt einer N-Schwelle: E-Obergrenze
  45 Karten (B3-bezogen 7), P 0 Karten (Abschnitt 1.4/1.5). Unter
  keiner der beiden Schwellen ändert sich daran etwas.

### 2.2 Karten (B3-Kontext der Kandidatenmenge)

| | CCER ≥ 30 | Deck Fit ≥ 100 |
|---|---|---|
| Bestehende B3-Kohorten | 2 (EDHREC 769, Archidekt 61) | 1 (EDHREC 769) |
| Karten beobachtet (n > 0, Union) | 914 (55,4 %) | 269 (16,3 %) |
| Karten mit bestimmbarer Inclusion (inkl. echtem n = 0) | **1.649 (100 %)** | **269 (16,3 %)** |
| Karten UNKNOWN | 0 | **1.380 (83,7 %)** |
| davon nachgewiesene Nichtauswahl (n = 0) | 735 (44,6 %, nur Archidekt) | 0 nachweisbar |

Das ist der eigentliche Schwellen-Effekt: Unter CCER trägt Archidekt B3
die volle Kandidatenmenge (jede Karte hat ein n/61, 735 davon als
echtes 0, 645 beobachtete Karten jenseits der EDHREC-Kappung). Unter
Deck Fit fällt genau diese Kohorte heraus, und es bleibt die
kategorie-gekappte EDHREC-Liste: 269 Karten mit Signal, 1.380 UNKNOWN —
und kein einziger belegbarer Negativbefund, weil EDHREC-Abwesenheit
wegen Kappung/Floor nichts beweist. Negatives U (Methodenvertrag §4.2)
wäre unter Deck Fit für TAM B3 damit praktisch unmöglich, unter CCER
für 735 Karten formal möglich (vorbehaltlich q_U/p0 und der
Auswahlverzerrung der 61 Listen).

Über alle Brackets (nur Zählung, Brackets bleiben getrennt):
beobachtete Union der bestehenden Kohorten CCER 930 Karten (56,4 %),
Deck Fit 341 Karten (20,7 %); bestimmbar bleibt CCER 1.649 (über
Archidekt B3), Deck Fit 341.

### 2.3 Was die Schwelle nicht heilt

- EDHREC-Bracket-Semantik bleibt Klassifikation, Archidekt bleibt
  Autordeklaration; N ändert daran nichts.
- Archidekt B3 (N = 61) ist klein: Inclusion-Schritte von 1,6 Prozent-
  punkten, 364 Karten mit n = 1. Shrinkage (κ = 50) ist dafür im
  Methodenvertrag vorgesehen, ersetzt aber keine größere Kohorte.
- B5 bleibt unter beiden Schwellen leer (EDHREC N = 10, Archidekt 3,
  keine verifizierte B5-Liste).
- Tischgrößen-Bezug hat keine der U-Kohorten; für H5–H8 bzw. 6–8P
  ist U-Übertragung eine offene Protokollfrage, keine Abdeckungszahl.

## 3. Ehrlich UNKNOWN (nicht bestimmbar aus Repo-Daten)

1. TAM-Anteil am Playgroup-Atlas und jede kartenbezogene
   Partien-Inclusion für TAM (P-Kanal leer, nicht 0).
2. Inclusion der 1.380 Kandidaten ohne EDHREC-B3-Signalzeile aus
   EDHREC-Sicht (Kappung + ~5-%-Floor); aus Archidekt-Sicht bestimmbar,
   aber nur für dessen 61 Listen.
3. Archidekt-Gesamtabdeckung (1000er-Suchkappung); EDHREC-Bracket-
   Klassifikation vs. deklariertes Bracket (keine Owner-Verifikation).
4. E-Scorefähigkeit im strengen Sinn (Unabhängigkeit/mechanische
   Begründung nicht kodiert; nur Obergrenzen 45 / B3 7).
5. Finale U-Scorefähigkeit (q_U-Staffel, p0 nicht eingefroren) und
   Deck-Fit-Bedingungen jenseits von N ≥ 100.
6. Identitätsgleichheit V2C = V2 (V2C-Dateien lokal nicht vorliegend;
   Zeilenzahl und Corrections sprechen dafür, bewiesen ist es nicht).
7. Karten außerhalb der 1.649 (z. B. 45 in EDHREC B5, 36 in den
   EDHREC-Listen, 19 bei TopDeck): keine Bewertung, keine Abdeckung —
   der Pool ist nicht das TAM-Universum.

## 4. Fazit

- B3-Abdeckung heute: EDHREC-Signal 269/1.649 (16,3 %), Archidekt-B3-
  Listen 914 beobachtet / 1.649 bestimmbar, Guides 106 recommended
  (6,4 %, E-Obergrenze 45, B3-bezogen 7), Playgroup-P 0 scorefähig
  (Atlas-Aggregat 43,7 % OK / 52,0 % PARTIAL / 4,2 % NO_DATA ist
  sammlungsbezogen, TAM-Anteil UNKNOWN).
- Guide-Angabe geprüft: 7 Quellen ja; 299 Einträge = eingefrorener
  Stand, aktuell 301 Zeilen in den Dateien.
- Schwellen: CCER (≥ 30) lässt 4 U-Kohorten zu und macht im B3-Kontext
  alle 1.649 Kandidaten bestimmbar (914 beobachtet, 735 echtes n = 0).
  Deck Fit (≥ 100) lässt 3 Kohorten zu, streicht mit Archidekt B3 die
  einzige vollständige B3-Listen-Kohorte und lässt 1.380 von 1.649
  Karten (83,7 %) UNKNOWN — ohne jeden belegbaren Negativbefund.
  Die Schwellenwahl entscheidet hier also nicht über Randkarten,
  sondern darüber, ob U für TAM B3 ein Vollabdeckungs- oder ein
  16-%-Kanal ist.

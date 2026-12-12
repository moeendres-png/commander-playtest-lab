# CCER V3 Phase A — Quellen-Audit (nur lesend, lokal nachgerechnet)

Stand: 2026-12-12. Repo `moeendres-png/commander-playtest-lab`, Main
`7e24e108254569dded323a5cbea520610f893d23` (aus den `ref=`-URLs der
MCP-Verzeichnisantwort). Alle 22 Dateien in
`data/research/tam_evidence_20261211/` per GitHub-MCP
(`get_file_contents`) geholt und lokal nachgezählt; 429-Antworten wurden
mit Pause + Retry behandelt (3×). Der lokale Baum
`~/workspace/github/commander-playtest-lab` steht auf `f3eca41b2`
(älter, Verzeichnis fehlt dort) und wurde **nicht** als Datenquelle
benutzt. Nichts gepusht, nichts im Repo verändert.

Evidenzklassen: **nachgezählt** = aus den Dateien selbst neu berechnet;
**README-belegt** = nur im Repo dokumentiert, nicht dateiweise
nachgezählt; **extern, nicht verifiziert** = Angabe von außen, die sich
so nicht reproduzieren ließ.

## 1. Erwartung vs. Ist (Kernzahlen)

| Prüfung | Erwartung | Ist (nachgezählt) | Urteil |
|---|---|---|---|
| EDHREC TAM B2 Deckzahl | 267 | 267 (262 Zeilen N=267, 1 Zeile N=266) | ✅ |
| EDHREC TAM B3 | 769 | 769 (268 Zeilen, 1 Zeile N=763) | ✅ |
| EDHREC TAM B4 | 209 | 209 (265/265 Zeilen) | ✅ |
| EDHREC TAM B5 | 10 | 10 (330/330 Zeilen) | ✅ |
| EDHREC TAM gesamt | 9.094 | 9.094 (270 Zeilen, 1 Zeile N=9.017) | ✅ |
| Abweichende Nenner | B2 eine Zeile N=266, B3 N=763, gesamt N=9.017 | exakt so; in allen drei Fällen dieselbe Karte: **Tomik, Orzhov Lawmage** (B2 114/266, B3 272/763, gesamt 3.658/9.017) | ✅ |
| Signalzeilen gesamt | 1.398 | 1.398 (263+269+265+330+271), je Datei 0 Karten-Duplikate | ✅ |
| Inclusion n/N-Konsistenz | Rundung ok | 1.398/1.398 Zeilen: `inclusion_rate = round(num_decks/potential_decks, 4)` exakt, max. Abweichung 0,00005 | ✅ |
| Archidekt TAM | 139/155 gültig, B3 61 | 155 Einträge, 155 eindeutige IDs, 139 `valid`, Bracket-Verteilung gültig: B1 1, B2 18, **B3 61**, B4 24, B5 3, ohne Angabe 32; 139 eindeutige Fingerprints, Fingerprint/Kartenzahl/Chandra-Flag für alle 155 neu berechnet: 0 Abweichungen | ✅ |
| Chandra B3 Archidekt vs. EDHREC | 35/61 vs. 440/769 | exakt so (57,4 % vs. 57,2 %) | ✅ |
| EDHREC-Listenstichprobe | 12 | 12 Listen, 12/12 neu gezählt exakt 100 Karten, Tam je 1×, Chandra 8/12, alle `bracket_reported=null` (nur Varianten-Label optimized/Planeswalkers) | ✅ |
| Playgroup-Listenstichprobe | 0/7 vollständig | 0/7: extrahiert 94/94/56/97/95/92/94 von je 100 (Kategorie-Summe; Walking Planes sichtbar nur 68, Lands-Sektion fehlt), B3 snippet-belegt für 3, null für 4 | ✅ |
| Oath of Nissa B3 / B5 | B3 475/769 Lift 11,53; B5 7/10 Lift 161,84 | exakt: B3 475/769, Rate 0,6177, Lift 11,5284; B5 7/10, Rate 0,7, Lift 161,84 | ✅ |
| Playgroup-Commander-Seiten extern | Tam 690 Decks/421 mit Partie, Chulane 765/378 | **nicht reproduziert** (s. §5) | ⚠️ extern, nicht verifiziert |

Alle Erwartungswerte aus dem Auftrag stimmen mit den Repo-Daten
überein — einzige Ausnahme sind die Playgroup-Seitenzahlen (§5).

## 2. Quelle für Quelle: Bestand + Eignung für U/P

Kriterium: N_eff ≥ 30 und Bracket-/Tischbezug. „Tischbezug" = echte
Partien statt nur Decklisten.

### 2.1 EDHREC TAM Bracket-Signale (Snapshot 2026-11-17, Owner-Export)

- Bestand: B2 N=267 (263 Karten), B3 N=769 (269), B4 N=209 (265),
  B5 N=10 (330). Kategorie-gekappt (max. 50/Kategorie, z. B. Lands und
  Planeswalkers je 50 in B2–B4): fehlende Karte ≠ Inclusion 0.
  Bracket = EDHREC-Variantenklassifikation (core/upgraded/optimized/
  cedh), nicht owner-verifiziert. Keine Decklisten, kein Tischbezug.
- **Eignung U/P: B2/B3/B4 ja** (N 267/769/209 ≥ 30, Bracketbezug über
  Variantenklassifikation — als Klassifikation zu kennzeichnen, nicht
  als deklariertes Bracket). **B5 nein** (N=10 < 30, 10-%-Schritte;
  Wilson-95 % für Oath of Nissa 7/10: [0,40; 0,89], Breite 0,50 —
  Lift 161,84 ist ein Kleinst-N-Artefakt, vgl. B3-Lift 11,53 bei
  praktisch gleicher Inclusion 61,8 % vs. 70 %). B5 nur deskriptiv.
- Lücke: Bracket-Kohorten summieren sich auf 1.255 von 9.094
  Gesamtdecks (13,8 %) — die große Mehrheit der TAM-Decks ist in
  keiner Bracket-Variante. Bracket-Inclusion beschreibt also eine
  klassifizierte Minderheit, nicht „die" TAM-Population.
- Tomik-Nenner (266/763/9.017): konsistent in sich (Rate stimmt),
  vermutlich kartenbezogener Nenner (Decks vor Karten-Release
  ausgeschlossen) — im Datensatz nicht erklärt. Für U/P: zeilenweisen
  Nenner verwenden, nicht den Kohorten-Nenner darüberstülpen.

### 2.2 EDHREC TAM Gesamt-Signale (ohne Bracket)

- Bestand: 271 Karten, N=9.094 (Tomik 9.017), gleicher Snapshot,
  kategorie-gekappt.
- **Eignung: nur als bracket-freie Gesamt-Popularität**, nicht als
  Bracket-Evidenz und nicht mit den Bracket-Signalen poolbar (steht so
  auch im Label der Datei). N_eff-Kriterium formal erfüllt, aber ohne
  Bracket-/Tischbezug für ein bracket-normiertes U/P nicht tragfähig.

### 2.3 Archidekt TAM (Capture 2026-12-11, öffentliche API)

- Bestand: 155 Detail-Decks, 139 gültig+eindeutig (exakt 100,
  Singleton/banned/not-legal sauber — Flags und Listen nachgezählt,
  s. o.), 16 verworfen mit Gründen (falscher Commander, ≠100, banned/
  not-legal). Bracket autor-deklariert (`edhBracket`): B3 61, B4 24,
  B2 18, B5 3, B1 1, ohne 32. Chandra gesamt 77/139, B3 35/61
  (Wilson-95 % [0,45; 0,69]) — deckungsgleich mit EDHREC B3 440/769
  (57,2 %, [0,54; 0,61]): zwei unabhängige Quellen, gleiche Inclusion.
  Auswahlbias dokumentiert: 511 Metadaten-Decks gesehen, Suche bei
  count=1000 gekappt, Detailauswahl = alle size=100 mit Bracket +
  priorisierte unbracketed; 1 exaktes Duplikat gegen die
  EDHREC-Stichprobe (Archidekt 27517582), 0 interne Duplikate.
- **Eignung: B3 ja** (N=61 ≥ 30, deklariertes Bracket, echte Listen —
  Inclusion je Karte aus Listen rechenbar, nicht kategorie-gekappt).
  B4 (24), B2 (18), B5 (3), B1 (1): unter N_eff-Schwelle, nur
  deskriptiv/als Stütze. Die 32 ohne Bracket: kein Bracketbezug.
  Kein Tischbezug (keine Partien).
- Lücke: Abdeckung unbekannt (1000er-Kappung, nur 9 Metadaten-Seiten);
  deklariertes Bracket ≠ verifiziertes Bracket; 3 theorycrafted unter
  den gültigen.

### 2.4 EDHREC-Listenstichprobe (optimized/Planeswalkers)

- Bestand: 12/12 vollständige Listen (nachgezählt), Index meldete 78
  Decks, Seite 1 zeigte 50, 21 Abrufe an HTTP 429 gescheitert, Rest
  nicht versucht (dokumentiert). Chandra 8/12.
- **Eignung: nein für U/P** (N=12 < 30, `bracket_reported=null`, nur
  Varianten-Label optimized≈B4-Klassifikation, Auswahl durch
  429-Abbruch verzerrt). Taugt als Listen-Plausibilisierung, nicht als
  Nenner.

### 2.5 Playgroup TAM (Capture 2026-12-11, nur Textabruf)

- Bestand: 7 Decks, **0 vollständig** (56–97/100 extrahiert,
  systematisch fehlende Planeswalker-Namen), B3 nur für 3 per Snippet,
  4× null. 5 davon sind die Top-5 der Commander-Seite mit
  Partienbilanzen (z. B. 12/24, 6/10 Siege/Spiele), 2 Zusatzkandidaten
  mit B3-Tag (8 bzw. 17 Spiele, Siege null). Commander-Seite im Repo
  festgehalten: 778 Decks, 468 mit Partie, 1.404 Spiele (Stand
  2026-12-11). Inclusion aus den Partial-Listen ist nur Untergrenze
  (steht so in der Datei).
- **Eignung: nein für U/P in dieser Form** (N=7 Listen, alle partiell,
  Bracket größtenteils unbelegt). Der Tischbezug existiert nur als
  Aggregat (Commander-Seite) und für 7 Einzeldecks — keine
  kartenbezogene Partien-Inclusion im Repo. Potenzial ja (s. §5),
  Bestand nein.
- Lücke: Vervollständigung braucht Live-Browser-Pass (im README so
  vermerkt); alle 778 Decks per Textabruf nicht listbar (nur Top 5).

### 2.6 Kuratierte Referenzen + TopDeck TAM + Guides + Sonstige

- Kuratiert: 5 vollständige Listen mit quellenberichtetem Bracket
  (Draftsim B3, FoilTilt B4, Nerd Leagues B2/B3/B4; je 99+Commander
  nachgezählt), 2 Playgroup-Referenzen partiell (94/97, Bracket null),
  17 verworfene Kandidaten mit Gründen, B5-Suche: keine verifizierte
  B5-Liste gefunden (unbekannt ≠ 0; EDHTuner-Aggregat 1/18 als
  Moxfield-B5 gemeldet, Liste ohne Moxfield nicht identifizierbar).
- TopDeck TAM: 5 vollständige Turnierlisten (2026-11-08 bis
  2026-12-05, Fenster 2026-10-01–12-12, 3.527 Turniere durchsucht),
  Chandra 4/5, **kein Bracket-Label** (zwei Events heißen „cEDH“, das
  ist kein B5-Label). Data provided by TopDeck.gg.
- Guides: 7 Quellen, 301 Zeilen nachgezählt (184 recommended auf 106
  Karten, 50 conditional, 63 mention, 4 recommended_cut; Korrektur
  Shalai-Split + DeckCortex-Cut eingerechnet, eingefrorener Stand
  299 Zeilen dokumentiert). Bracket-Kontext je Zeile teils null
  (120/301), teils Bereich ([2,3,4] u. ä.).
- Sonstige: 1 weitere vollständige Liste (Proxy Scriptorium B3,
  verwandt mit Nerd-Leagues-B3), 23 verworfene Quellgruppen mit
  Gründen, 25 DeckCheck-Kandidaten ohne vollständige Listen.
- **Eignung: nein als U/P-Nenner** (Einzellisten, N je Bracket ≤ 2;
  Guides sind Empfehlungs-, keine Inclusion-Daten). Wert: qualitative
  Stütze/Primer-Kontext, B5-Lücke ehrlich dokumentiert.

## 3. Chulane-Evidenz im Repo: vorhanden, deutlich größer als TAM

Ja — mehrere Bestände auf Main (Verzeichnisse per MCP verifiziert):

| Bestand | Umfang | Nachzählung |
|---|---|---|
| `data/research/edhrec_20261115/` EDHREC-Signale Chulane (2026-11-15) | gesamt 242 Karten N=9.816; B2/core 208 Karten N=556; B3/upgraded 230 N=763; B4/optimized 247 N=697; B5/cedh 222 N=232 (Modal-Nenner; New-Cards-Zeilen mit kleinerem Nenner, einzelne kartenbezogene Nenner wie bei Tomik) | **nachgezählt** (alle 5 CSVs) |
| `data/research/chulane_corpus/` Decklisten-Korpus | README: 10.551 Listen (EDHREC klassifiziert 2.300: cedh 233, core 558, exhibition 45, optimized 700, upgraded 764; EDHREC unklassifiziert 7.528; Archidekt 723: B1 28, B2 117, B3 269, B4 263, B5 46), 10.150 kanonisch (401 Duplikate), Bracket-Universen 59/608/889/814/256 | Verzeichnisstruktur verifiziert; **Zahlen README-belegt**, nicht dateiweise nachgezählt (10.551 Einzeldateien) |
| `data/research/edhrec_observations_chulane/` Theme-Tabellen | README: 27.139 Karten×Theme-Zeilen, 147 Kohorten, Snapshot 2026-11-11/12; Threshold-Audit: ~5-%-Inclusion-Floor + 50er-Kappung belegt | README-belegt (3 CSVs à ~1,74 MB nicht einzeln nachgezählt) |
| `data/research/topdeck_20261115/` | Chulane 7 vollständige Turnierlisten (90-Tage-Fenster), TAM dort nur 1 (älteres Fenster als §2.6) | README-belegt |
| `data/research/playgroup/` Card Atlas | 1.655 Karten-Records (724 OK, 861 PARTIAL, 69 NO_DATA, 1 NOT_FOUND), Stand 2026-11-12/13 — sammlungsbezogener Bestand, hier nur aggregiert genannt, keine Karteninhalte ausgewertet | README-belegt |
| `data/research/chulane_decklist_inclusion_20261112.csv` | abgeleitete Inclusion aus 1.862-Decks-Teilexport (laut Korpus-README) | nicht nachgezählt |

**Eignung Chulane U/P:** EDHREC-Bracket-Signale B2–B5 alle N ≥ 30
(556/763/697/232 — anders als TAM auch B5 tragfähig), Listen-Korpus
mit Bracket-Kohorten B2–B5 im dreistelligen Bereich (Archidekt B3 269,
EDHREC upgraded 764). Tischbezug kartenbezogen nur über Playgroup
(Card Atlas, PARTIAL-lastig) und TopDeck (7 Listen, kein Bracket).
Lücken: Signale Snapshot 2026-11-15 (älter als TAM 2026-11-17, aber
vergleichbar), Korpus-Refresh 2026-11-15, EDHREC-Floor ~5 % bedeutet
auch hier: fehlende Karte ≠ 0, Inclusion unter ~5 % unbeobachtbar.

## 4. Oath of Nissa / Chandra als Konsistenzprobe

- Oath of Nissa: EDHREC B2 127/267 (47,6 %), B3 475/769 (61,8 %,
  Lift 11,53), B4 139/209 (66,5 %), B5 7/10 (70 %, Lift 161,84),
  gesamt 5.477/9.094 (60,2 %). Inclusion steigt monoton mit Bracket;
  der B5-Lift ist bei N=10 nicht interpretierbar (s. §2.1). Archidekt
  B3: 43/61 (70,5 %) — höher als EDHREC B3, CIs überlappen
  ([0,58; 0,80] vs. [0,58; 0,65]).
- Chandra, Torch of Defiance: EDHREC B3 440/769 (57,2 %) vs.
  Archidekt B3 35/61 (57,4 %) — praktisch identisch, stärkste
  Kreuzvalidierung im Bestand. EDHREC-Listenstichprobe 8/12 (66,7 %,
  N klein), kuratierte Listen 3/5, TopDeck 4/5, Playgroup partiell
  2 gesichert + 5 unbekannt (fehlende Namen).

## 5. Playgroup-Commander-Seiten: externe Angabe vs. Abruf

Die im Auftrag genannte externe Angabe (Tam 690 Decks/421 mit Partie,
Chulane 765/378) ließ sich **nicht reproduzieren** und wird hier nur
als externe, nicht verifizierte Angabe geführt. Tatsächlich abgerufen
(Textabruf der Commander-Seiten, 2026-12-12, „Last full refresh
12 Dec 2026"):

- Tam: **785 Decks, 471 mit ≥1 Partie**, 1.417 Spiele, 36 % Siege
  (513–827). Repo-Stand 2026-12-11: 778/468, 1.404 Spiele — konsistent
  wachsend. Die externe Angabe 690/421 liegt deutlich darunter
  (älterer Stand oder andere Zählung; nicht klärbar).
- Chulane: **803 Decks, 394 mit ≥1 Partie**, 2.192 Spiele, 37 %
  (813–1.362). Externe Angabe 765/378 ebenfalls darunter.

Für U/P heißt das: Playgroup-Aggregate sind tagesaktuell abrufbar und
hätten N_eff weit über 30 **mit** Tischbezug (Partien), aber im Repo
liegt davon nur der TAM-Stand 2026-12-11 als Aggregat + 7 Partial-
Listen; kartenbezogene Inclusion/Win-Lift von Playgroup ist für TAM/
Chulane im Repo **nicht** als Datensatz vorhanden (nur Card Atlas,
sammlungsbezogen). Wer Playgroup für U/P nutzen will, muss erst einen
datierten Capture ins Repo bringen — die Seitenzahlen allein sind kein
Nenner für Karten-Inclusion.

## 6. Ehrliche Lücken / Risiken

1. **TAM B5 ist dünn bis leer**: EDHREC N=10, Archidekt B5 gültig 3,
   keine verifizierte B5-Liste, TopDeck ohne B5-Label. Kein U/P für
   TAM B5 aus diesem Bestand.
2. **Bracket-Abdeckung TAM**: nur 13,8 % der EDHREC-Gesamtdecks in
   Bracket-Varianten; Archidekt-Abdeckung durch 1000er-Kappung
   unbekannt. Bracket-Inclusion ≠ Gesamtpopulation.
3. **Kategorie-Kappung + ~5-%-Floor (EDHREC)**: Inclusion nur für
   gelistete Karten; Abwesenheit ist unbekannt, nie 0. U/P darf
   fehlende Karten nicht als 0 führen.
4. **Bracket-Semantik differiert je Quelle**: EDHREC-Klassifikation vs.
   Archidekt-Autordeklaration vs. Guide-Angabe vs. null. Nicht ohne
   Kennzeichnung mischen/poolen.
5. **Kein Tischbezug in den tragfähigen Nennern**: EDHREC/Archidekt
   messen Listen-Präsenz, keine Partien. Partien-Daten (Playgroup)
   liegen nur aggregiert/partiell vor.
6. **Snapshot-Alter**: TAM-Signale 2026-11-17, Chulane-Signale
   2026-11-15, Captures 2026-12-11. Kein Zeitreihen-Bestand im
   geprüften Verzeichnis.
7. **Chulane-Korpus-Zahlen README-belegt**, nicht dateiweise
   nachgezählt; für einen harten Claim wäre ein lokaler Checkout von
   Main `7e24e108` + Zählung nötig.
8. Frühere Checkpoint-Claims (EDHREC 49/50, Playgroup 21/23 u. ä.)
   sind laut README aus keinem Repo-Datensatz reproduzierbar und durch
   die Captures ersetzt — nicht verwenden.

## 7. Fazit für U/P (N_eff ≥ 30 + Bracket-/Tischbezug)

- **Tragfähig jetzt**: TAM EDHREC B2/B3/B4 (N 267/769/209), TAM
  Archidekt B3 (N=61, Listen-Inclusion), Chulane EDHREC B2/B3/B4/B5
  (N 556/763/697/232), Chulane Listen-Korpus Bracket-Kohorten
  (README-belegt).
- **Nur deskriptiv/Stütze**: TAM B5 (alle Quellen), Archidekt
  B1/B2/B4/B5, EDHREC-Listenstichprobe 12, kuratierte/TopDeck-/
  Guide-Einzellisten, EDHREC-Gesamt ohne Bracket.
- **Nicht vorhanden im Repo**: kartenbezogene Partien-Inclusion
  (Playgroup) für TAM/Chulane als Datensatz; verifizierte TAM-B5-Liste;
  Zeitreihen.

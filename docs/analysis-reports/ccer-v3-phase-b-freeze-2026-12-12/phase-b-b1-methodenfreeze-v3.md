# CCER Phase B / B1 — Methodenfreeze-Vertrag `CPL-CCER-V3-HYBRID` v3

| | |
|---|---|
| Vertrags-ID | `CPL-CCER-V3-HYBRID` |
| Methodenfreeze-Version | **3.0.0** (Datei `phase-b-b1-methodenfreeze-v3.md`) |
| Vorgänger | `phase-b-b1-methodenfreeze-v2.md`, Version 2.0.0, SHA-256 `94ccd83656cbcc8a148c92d55da1cf651d0eb316a033e5ee583a60e07cc1c5e4` (unverändert; v1 SHA-256 `bd15eaec9bf173fafd336d731cd8e4879260149a621f74f1ec5ced373d3e8904`) |
| Stand | 2026-12-12 |
| Status | **Freeze-Kandidat, nicht aktiviert. Pilot NOT_RUN, Produktion BLOCKED, Kalibrierung NOT_ESTABLISHED, Gate NOT PASSED / NOT_RUN** |
| Anlass | Fresh-Eye-Review zu v2: P1-1 bis P1-7, P2- und P3-Punkte werden hier entschieden/geschlossen (§0), nicht als offene Optionen weitergeführt |
| Maßstab | Phase-B-Adjudikation, Kommentar [#2330#issuecomment-7658465809](https://github.com/moeendres-png/commander-playtest-lab/pull/2330#issuecomment-7658465809) (2026-12-12 19:36:46 UTC); Source-Lock Main `7e24e108254569dded323a5cbea520610f893d23`, #2325-Head `6f4030ab60c5982338c9137771fe2a9683eb64d0`, #2330-Head `d77e68537a91d47fa8fc46c7099790a9e2dce4fa` |
| Geltung | Ersetzt v2 vollständig (Änderungsliste §12). Aktiviert keinen Score, startet keinen Piloten, erteilt keine Produktionsfreigabe. **Kein Merge ohne Fresh-Eye-Review + grüne Gates am exakten Head.** |

> **Grundsatz:** Unbekannt ist `null`, niemals `0`. `0` ist nur ein
> gemessenes, qualifizierendes Neutrallergebnis. **NOT_RUN ist nicht
> PASS, UNKNOWN ist nicht PASS.** H, Δ und G stehen getrennt; kein
> Eingang in den Stärke-Index (§1.2). Die Adjudikation ist
> ausdrücklich „recommendation for freeze, NOT a review PASS or
> release" — dieser Vertrag übernimmt ihre Parameter, erteilt aber
> selbst kein PASS.

> **Warum v3 statt Edit von v2:** Das Fresh-Eye-Review hat in v2
> materiale Unentschiedenheiten und Widersprüche gefunden
> (Sitz-Scope-Arithmetik, B1↔B2-Parameter, MAE-Population,
> Aggregation, Triaden-/Paar-/Retest-Definitionen). Nach der
> Versionierungsregel (§2) erzwingt jede Parameteränderung eine neue
> Hauptversion als neue Datei. v1 und v2 bleiben unverändert lesbar
> und werden nicht nachträglich umgerechnet.

---

## 0. Disposition des Fresh-Eye-Reviews (Schließungsnachweis)

| Punkt | Entscheid in v3 | Abschnitt |
|---|---|---|
| P1-1 Sitz-Scope | **Referenzsitz 6P voll pilotiert; 4P/5P/7P/8P UNKNOWN** bis eigenes Design. Umfang je Sitz × Stufe tabelliert, Arithmetik offengelegt | §3 |
| P1-2 B1↔B2-Widersprüche | Jeder Widerspruch enumeriert, als Blocker oder Superseded klassifiziert, verbindliche Richtung festgelegt (B2-Mechanik gilt, wo §10 es sagt) | §5, §10 |
| P1-3 P-Formel | Vollständig inkl. `clip(−1,+1)`, `d*`, `q_P`, Maximalbeispiel `|P| ≤ 0,5` | §5.3 |
| P1-4 `CENSORED_ZERO` | Nie `CONTRIBUTING`, erzeugt allein kein Δ/G, wird nie als 0 eingesetzt | §5.2, §5.5 |
| P1-5 MAE | `R_i`-Formel, Primärpopulation, Δ-Mindestabdeckung, kein Sitz-Pooling im Gate, Power-Konsequenz | §7.4, §8.3 |
| P1-6 Aggregation/Raterzahl | **Exakt 3 Modell-Rater**; H = Median der raterweisen `H_r`, dann 5er-Raster | §4.2 |
| P1-7 Triaden/Paare/Retest | G7 = Rater-Triaden-**Vollständigkeit** (kein Platzierungs-Gate); Paare aus dem Holdout, sekundär, kein Übernahme-Gate; Retest-Variable = holistisches Urteil, exakt 12 Items | §7.2, §8.1 |
| P2 Estimator/CI/`q_P` | U: Beta-Kredibilitätsintervall; P: Newcombe-Wilson; Q: Stufenformel; ICC/MAE: Bootstrap; `q_P ∈ (0; 0,5]` aus Registry | §5, §8 |
| P2 Kappe nie bindend | Offenlegung: `|Δ| < 3,0` strukturell, Kappe ±4 ist Sicherheitsnetz, keine empirische Stütze | §5.1 |
| P2 E15-Wortlaut | Bindender Wortlaut in §1.2, Provenienz-Vorbehalt benannt | §1.2 |
| P2 229/230 | Geschlossen zitiert: 230 OBSERVED / 228 JOINED-Erwartung / 229 Artefakt | §9.1 |
| P2 Missing-Gates | Je Stufe/Gate festgelegt, inkl. HOLD-/UNKNOWN-Folgen | §8.2 |
| P2 Superseded-Liste | Vollständig für die Phase-B-Dateien dieses Arbeitsstands | §10.2 |
| P2 Bootstrap/Seed/Holdout | Methode, Perzentildefinition, Seed-Ableitung, Zugriffs-/Entblindungsregel | §8.3, §8.4 |
| P3 Notation | Glossar mit einer Bedeutung je Symbol | §13 |

Offen bleiben nur die in §11 benannten B0–B4-Artefakte (Tabellen,
Registry, Power-Simulation, Roster, Tooling-Anpassung, Review/CI).
Sie sind **Blocker vor B4**, keine Methodenoptionen mehr.

## 1. Ebenen und harte Grenzen

### 1.1 Ebenen

Regelfakten → Blindurteil H → externe Evidenz (U/P/Q) → Δ → G.
Simulation (`NOT_COLLECTED`), Preis, Besitz und Favoriten haben
**0 Scoregewicht** in H, Δ und G und kein Eingabefeld in der
Berechnungsfunktion. Externe Evidenz verändert H nicht; H bleibt
nach Feststellung archiviert. V2/V2c ist nur Kontrolle, keine
historischen Row-Edits, kein H-Ersatz, kein Mittelwert mit H.

Blindrater sehen nur Regelfakten im eingefrorenen Kontext
(Commander, Karte, Bracket, Strategie, Tischgröße) plus
Rubrik/Anker — niemals Usage, Preise, Besitz, Altbewertungen
(inkl. V2/V2c), Guides, Δ-Werte/-Status/-Klasse, Simulationsergebnisse,
fremde Bewertungen oder Stichprobenzugehörigkeit. Das holistische
Urteil wird in einer separaten Sitzung **vor** den Komponenten
erhoben (keine Komponenten/Ergebnisse sichtbar). Ein
Blindheitsbruch invalidiert das betroffene Urteil für H und alle
Gates und ist ein HOLD-Ereignis (§8.5).

### 1.2 E15 (bindender Wortlaut) und Produktion

Bindender Wortlaut dieses Vertrags (übernommen aus v1 §1.2):

> **Keine Integration von Modellurteilen oder externer Evidenz in
> den Stärke-Index und keine aus diesem Vertrag ableitbare
> Erlaubnis für einen separaten Gesamtscore in Produktion.** G ist
> in Phase B ausschließlich Forschungs-/Pilot-Artefakt neben H.

Provenienz-Vorbehalt, ehrlich: Der ursprüngliche E15-Quelltext liegt
in den hier gelesenen Dateien nicht vor (`phase-a-bericht.md` hält
fest, dass der Wortlaut in den gelesenen Dateien fehlt). Der obige
Satz ist daher die **vertraglich bindende Fassung**, nicht ein als
quellenwörtlich belegtes Zitat. Weicht der Originaltext davon ab,
ist das vor B4 per Amendment zu korrigieren — bis dahin gilt die
strengere Lesart: kein Stärke-Index-Eingang, kein Gesamtscore,
keine Anzeige neben dem Stärke-Index ohne gesonderte Hans-Freigabe.

**Produktion bleibt BLOCKED**, bis (a) alle Pilot-Gates (§8)
bestanden sind, (b) der Human-Holdout vollständig vorliegt und
(c) Hans die Produktion ausdrücklich und gesondert freigibt. Ein
bestandener Pilot allein hebt BLOCKED nicht auf; ein separater
Gesamtscore ist nicht Gegenstand dieses Vertrags. Für die nicht
pilotierten Sitze bleibt Produktion auch nach einem bestandenen
6P-Piloten BLOCKED/UNKNOWN (§3).

## 2. Versionierung und Änderungsregel

1. Diese Datei ist nach Freeze unveränderlich. Korrekturen und
   Parameteränderungen nur als neue Datei mit neuer Hauptversion
   (`phase-b-b1-methodenfreeze-v4.md`, Version 4.0.0 usw.).
2. Jede Parameteränderung erzwingt eine neue Hauptversion — Formeln,
   Gewichte, Kappen, Schwellen, Mindest-n, Prioren, Skalen,
   Kontext-/Transferregeln, Zustandsdefinitionen, Rater-/Median-
   Regel, Gates, Auswertungskriterien, auch scheinbar kleine.
3. Eine neue Version enthält die Änderungsliste gegen die
   Vorversion (alt → neu je Parameter, Begründung, Entscheider),
   Auswirkung auf Vergleichbarkeit und bereits erhobene Daten.
   Vorversionen bleiben zitierbar; ihre Werte werden nicht
   umgerechnet oder umetikettiert.
4. Rein redaktionelle Korrekturen nur als Patch-Version mit
   Diff-Nachweis, dass kein Parameter berührt wurde. Im Zweifel
   gilt eine Änderung als Parameteränderung.
5. Jede Version wird im Freeze-Protokoll (§9.3) mit SHA-256-Hash,
   Datum/Zeit und Entscheider registriert. Datensätze, Läufe und
   Berichte zitieren Vertrags-ID **plus** Version **plus** Hash;
   eine Zahl ohne diese drei Angaben ist nicht zitierbar.
6. Ändert sich ein Parameter nach Beginn von Bewertungen, sind die
   betroffenen Bewertungen für die neue Version wertlos; der Pilot
   braucht eine neue, unberührte Auswertungsbasis. Kein Tuning an
   Kalibrierungs- oder Holdout-Ergebnissen innerhalb einer Version.

## 3. Sitz-Scope: Referenzsitz 6P, übrige Sitze UNKNOWN (P1-1)

### 3.1 Entscheid und Begründung

**Entscheid: Der Pilot läuft ausschließlich im Referenzkontext
6 Spieler (6P), Bracket 3, je Commander (TAM, Chulane) mit je einer
in B3 eingefrorenen Strategie (id + version) und Snapshot.**
4P, 5P, 7P und 8P werden in diesem Piloten **nicht erhoben, nicht
gegated und nicht validiert**; ihr Status ist **UNKNOWN**. Kein
Ergebnis, Gate oder Δ-Mehrwert aus 6P lizenziert eine Aussage über
einen anderen Sitz. Jeder weitere Sitz braucht ein eigenes Design
(eigene Ziehung, eigene Gates, eigene Power-Rechnung) als neue
Vertragsversion oder bleibt unvalidiert.

Begründung (Arithmetik, keine Präferenz): Die v2-Lesart „24/48/
120/120 je Commander **und je Sitz**" ist mit globaler
Oracle-Disjunktheit nicht erfüllbar, ohne die Stichprobe in eine
Fast-Vollerhebung zu verwandeln (Rahmengrößen Phase A: TAM 1.649,
Chulane 6.329, Überschneidung 815, Union 7.163):

```text
5 Sitze × 312 Items = 1.560 Items je Commander
TAM:     1.560 / 1.649 = 94,6 % des gesamten Rahmens (89 Karten Reserve)
Chulane: 1.560 / 6.329 = 24,6 %
beide Commander, global disjunkt: 3.120 verschiedene Oracle-IDs
Δ≠0-Population TAM: 115 Karten — fünf Holdouts à 48 Δ≠0-Karten
bräuchten 240; die Quote ist für TAM sitzübergreifend unerfüllbar
Urteilsmenge 6P beide Commander: 2.664 (§7.5) — × 5 Sitze ≈ 13.320
```

Die Alternative „reduziertes Design je Sitz" (kleinere Stufen,
Karten-Wiederverwendung über Sitze) wurde verworfen: Sie senkt die
Präzision genau dort, wo die Gates schon stumpf sind (§8.3), und
führt eine Kontaminationsentscheidung (Rater-Gedächtnis über Sitze)
ein, die der Pilot nicht braucht. 6P ist zudem der in
`phase-b-pilot-final.md` §1.2 kalibrierte Referenzkontext (Rubrik/
Anker auf 6P), und das B3-Tooling (`phase-b-b3-zeichnung-blindheit-v2.md`
§1, Option A) setzt denselben Scope um.

### 3.2 Umfang je Sitz × Stufe (je Commander, B3)

`0` heißt hier **Umfang null im Piloten** (keine Erhebung), nicht
ein gemessener Wert; der Validierungsstatus dieser Sitze ist
UNKNOWN.

| Sitz | Regel | Methode | Kalibrierung | Holdout | Paare | Retest-Items | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| 4P | 0 | 0 | 0 | 0 | 0 | 0 | UNKNOWN, nicht pilotiert |
| 5P | 0 | 0 | 0 | 0 | 0 | 0 | UNKNOWN, nicht pilotiert |
| **6P** | **24** | **48** | **120** | **120** | **60** (Partition des Holdouts) | **12** (Teilmenge der Kalibrierung) | **Referenzsitz, voll gegated** |
| 7P | 0 | 0 | 0 | 0 | 0 | 0 | UNKNOWN, nicht pilotiert |
| 8P | 0 | 0 | 0 | 0 | 0 | 0 | UNKNOWN, nicht pilotiert |

Je Commander 312 verschiedene Items (24+48+120+120), über beide
Commander **624 verschiedene Oracle-IDs** (global disjunkt inkl.
Cross-Commander-Intersektionen; Paare/Retest erzeugen keine neuen
Items). Das Daten-Schema (§6) führt `pod_size` weiterhin als
Einzelwert 4–8, damit Evidenz sitzexakt gejoint oder verworfen
werden kann — Schema-Fähigkeit ist keine Validierung der
Nicht-Referenzsitze.

### 3.3 Kontextbindung (unverändert strikt)

```text
Zielkontext = (card_oracle_id, commander_oracle_ids, bracket = 3,
               strategy{id, version}, pod_size = 6)   [Pilot]
```

- **Nur Bracket 3**, kein Bracket-Pooling; Evidenz zählt nur bei
  exakt gleichem Bracket. Unbekannter Bracket ist im Primärmodell
  nicht zulässig (nur deskriptiv).
- **Strikte Tischtrennung:** Keine Interpolation, keine Ableitung
  aus Nachbargrößen, kein numerischer Cross-Seat-Transfer im
  Primärmodell — auch nicht von 6P auf andere Sitze nach einem
  bestandenen Piloten. Fehlende Tischgröße = `null`.
  Diskontfaktoren 0,25/0,5 für unbekannte Strategie/Sitz sind
  **nur explorativ** (eigene `-TRANSFER-SENS`-Config, §8.6), nie
  Primärmodell, und heilen kein Gate.
- Commander-Menge exakt (Partner-Kombinationen eigene Kontexte);
  Strategie exakt (id + version); unverifizierte Strategie erreicht
  im Primärmodell nicht `CONTRIBUTING` (§6).
- Zielkontext und beobachteter Scope sind getrennte Felder; ein
  Scope-Beweis entsteht nicht aus Caller-Defaults.

## 4. Blindurteil H (Primärmodell)

### 4.1 H-Formel: V3 Balanced

```text
H_r_roh = 0,45·K1_r + 0,25·K2_r + 0,30·K4_r + 0,30·K3_r   (je Rater r)
H_r     = clip(0, 100, H_r_roh)
H       = round5_half_up(Median(H_1, H_2, H_3))
round5_half_up(x) = 5 · floor(x/5 + 0,5),  x ∈ [0, 100]
```

| Komponente | Bedeutung | Skala | Gewicht |
|---|---|---|---|
| K1 | Rollenwirkung (innerhalb der Rolle verankert) | 0–100 | 0,45 |
| K2 | Ressourceneffizienz | 0–100 | 0,25 |
| K4 | Floor/Robustheit | 0–100 | 0,30 |
| K3 | Zusatz-Fit ohne Doppelzählung zu K1/K2/K4 | **−40 bis +40** | 0,30 |

- Koeffizientensumme 1,30 ist festgelegt und wird **nicht**
  normalisiert (kein Teilen durch 1,30); Clip je Rater nach
  Summenbildung, Median danach, 5er-Raster zuletzt. Sättigung ist
  Vertragsbestandteil (K1=K2=K4=100, K3=+40 ⇒ `H_r_roh = 112` ⇒
  `H_r = 100`; K3=−40 bei sonst 0 ⇒ `−12` ⇒ `0`).
- `K3 = 0` heißt begründet „kein Zusatz-Effekt". Unbeurteilbar
  heißt `null`; ist eine Komponente eines Raters `null`, ist
  dessen `H_r` `null` (kein Ersatz durch 0, keine Renormierung).
- Die K3-Begründung benennt den Effekt zusätzlich zu K1/K2/K4;
  Doppelzählung ist ein Rubrikfehler.
- Anker K1/K2/K4: 0/25/50/75/100; K3: −40/−20/0/+20/+40
  (`methodenvertrag-entwurf.md` §2.3, unverändert übernommen).
- Zusätzlich je Rater ein unabhängiges blindes holistisches
  Gegenurteil (ganzzahlig 0–100, **kein** 5er-Raster), separate
  Sitzung zuerst (§1.1). Es ersetzt H nicht und geht nicht in H
  ein; es ist die Variable der Gates G1–G5 (§8.1).

### 4.2 Raterzahl und Aggregation (P1-6, entschieden)

- **Exakt 3 unabhängige Modell-Rater aus ≥ 2 Modellfamilien** je
  Item. „Mindestens 3" (v2) ist gestrichen: Ein vierter Rater
  änderte Median, ICC-Nenner und Gate-Arithmetik und wäre eine neue
  Version. Exakte Modellversionen, Generierungsparameter und
  Prompt-/Instruktionsversion (mit Hash) werden in B3 eingefroren;
  ein Wechsel mitten in Phase B ist eine neue Version (§2 Nr. 6).
- **Aggregation: Median der raterweisen `H_r`** (wie
  `phase-b-pilot-final.md` §1.1 und `phase-b-b4-statistik.md` §0),
  **nicht** H aus Komponenten-Medianen (v1/v2, superseded §10).
  Begründung: Die Urteilseinheit ist der Rater — K3-Doppelzählung
  und Clip sind raterinterne Entscheidungen; Komponenten-Mediane
  können ein H erzeugen, das kein Rater so geurteilt hat
  (Beispiel: Rater urteilen je eine Komponente 100, Rest 0 ⇒
  `H_r` = 45/25/30, Median 30; Komponenten-Mediane sind alle 0 ⇒
  H = 0). Komponenten-Mediane werden nur deskriptiv zur Diagnose
  berichtet; eine Komponenten-Median-Sensitivität ist nur auf der
  Kalibrierung zulässig, nie Holdout-Tuning.
- **H verlangt alle 3 vollständigen `H_r`.** Fehlt ein `H_r`, ist
  H `null` — kein Median aus zwei Werten, kein Weglassen eines
  Raters ohne vorregistrierte Regel (es gibt keine). Fehlende Werte
  werden je Rater, Stufe und Schicht als Zähler/Nenner berichtet,
  nie imputiert (§8.2).
- Rater-Ersatz nur **vor** der ersten Bewertung (neues Roster,
  Protokoll-Eintrag); nach Bewertungsbeginn ist ein Rater-Ausfall
  ein HOLD-Ereignis, kein Ersatz (§8.5).
- Provenienz je Bewertung (Rater-Pseudonym, Art, Familie/Version,
  Prompt-Hash, Paket-ID/Hash, Item-Oracle-ID, Zeitstempel,
  Werkzeugzugriffe, Rohantwort-Hash) ist Pflicht; ohne vollständige
  Provenienz zählt eine Bewertung nicht für die Gates.

### 4.3 Rundung und Anzeige (B1↔B2 entschieden)

- **H ist der 5er-Rasterwert** (§4.1) und geht so in G ein.
  Metriken und Δ werden in voller Präzision gerechnet; **keine
  Zwischenrundung** im Rechenpfad, kein Banker's Rounding.
- **G-Anzeige ist der 5er-Rasterwert `G = round5_half_up(G_roh)`**
  (§5.1, B2-Fassung). Die v2-Fassung „G-Anzeige half-up auf eine
  Dezimalstelle" ist superseded (§10). `G_roh` und Δ bleiben
  ungerundet gespeichert; eine Δ-Anzeige mit einer Dezimalstelle
  (half-up) ist reine Anzeigeformatierung und verändert keine
  gespeicherten Werte.
- Gate-Vergleiche auf den definierten (nicht anzeige-gerundeten)
  Werten, Schwellen wörtlich („≥"/„≤" schließt die Grenze ein;
  „> 0" ist strikt).
- Gleichstände bleiben Gleichstände; kein verstecktes Tie-Breaking
  über Preis, Besitz, Simulation oder Listenreihenfolge.

## 5. Externe Evidenz Δ = 1,5·U + 2,0·P + 0,5·Q, Kappe ±4

Die Kanalmechanik folgt verbindlich `phase-b-datenvertrag-final.md`
(B2) in der hier festgeschriebenen Fassung; Abweichungen der
B2-Datei von diesem Abschnitt sind in §10 enumeriert und vor B4 zu
amendieren. Wo B1 v2 und B2 widersprachen, gilt §10.1.

### 5.1 Δ, G und die nie bindende Kappe (P2)

```text
Δ_roh = 1,5·U + 2,0·P + 0,5·Q        (nur CONTRIBUTING-Kanäle, §6)
Δ     = clip(−4, +4, Δ_roh)
G_roh = clip(0, 100, H + Δ)           nur wenn H ≠ null und Δ ≠ null
G     = round5_half_up(G_roh)
```

- U ∈ [−1, +1], P ∈ [−0,5, +0,5] (§5.3), Q ∈ (−1, +1) (§5.4).
  `E` ist nur ein Alias von Q, kein eigener Kanal.
- **Offenlegung: Die Kappe ±4 ist strukturell nie bindend.**
  `|Δ| < 1,5·1 + 2,0·0,5 + 0,5·1 = 3,0` (Supremum 3,0 wird wegen
  `|Q| < 1` nicht erreicht). Zwei Karten können sich extern um
  höchstens knapp 6 Punkte unterscheiden — unter dem Rauschgate 10.
  Die Kappe ist ein Sicherheitsnetz für künftige
  Gewichtungs-Versionen, **keine** empirisch gestützte Wahl;
  Kappen-Sensitivität 4 vs. 4,5 ist im Primärmodell identisch und
  beweist nichts (§8.6). Wer die Kappe als bindenden Schutz
  zitiert, zitiert falsch.
- **Keine Renormierung:** Ein nicht-`CONTRIBUTING`-Kanal wird
  ausgelassen, nicht als 0 eingesetzt, sein Gewicht nicht
  umverteilt. Δ aus einem Kanal ist Teil-Lage (`PARTIAL`) und wird
  so gekennzeichnet; `COMPLETE` nur bei drei beitragenden Kanälen.
- **G = `null` und Δ = `null`, solange kein Kanal `CONTRIBUTING`
  ist.** Anzeige dann **„BLIND_ONLY"** mit H getrennt sichtbar —
  niemals `G = H` als gespeicherter Wert, keine versteckte
  Substitution in gespeichertem G. Fehlt H bei beitragendem Kanal,
  ist G `null` (`H_MISSING`), Δ bleibt getrennt ausweisbar.
- Ein gemessenes neutrales Ergebnis (Wert 0 bei erfüllten
  Zulässigkeitsbedingungen, §5.5) ist ein Befund, von `null`
  verschieden, und macht Δ bestimmbar. Abwesend/unschlüssig ist
  davon strikt getrennt.

### 5.2 U — Usage, bedingt symmetrisch (Estimator/CI festgelegt)

- Eingaben: `num`/`den` (verschiedene Decks mit/ohne Karte in der
  Kohorte), `effective_n ≤ den` nach Duplikat-/Cluster-Kollaps,
  `p_role ∈ (0,1)` Rollenreferenz desselben Kontexts/Snapshots mit
  Provenienz (Taxonomie-Version, Quelle, Snapshot; ohne Provenienz
  ist U unzulässig), Auswahlbeleg-Block (unten).
- **Mindest-`effective_n ≥ 100`**; rohes n wird nie als
  `effective_n` aliasiert. Darunter ist U nicht `CONTRIBUTING`
  (`INSUFFICIENT_N`). Skalierung `num_eff = num · effective_n/den`.
- **Estimator: Beta-Posterior, Priorstärke κ = 50** auf `p_role`
  je Rolle und Kontext; `p_role`-Tabelle inkl. Herkunft und Version
  wird in B2 eingefroren, bevor U-Werte angesehen werden.

```text
α = num_eff + 50·p_role
β = (effective_n − num_eff) + 50·(1 − p_role)
[L, U95] = [Beta-Quantil(0,025; α, β), Beta-Quantil(0,975; α, β)]
```

  `[L, U95]` ist das zweiseitige 95 %-**Kredibilitäts**intervall
  (kein frequentistisches KI, keine Normalapproximation); die
  verwendete Grenze ist konservativ (2,5 % je Seite).
  Scorewirksam ist nur die dem Nullpunkt nächste Grenze relativ zu
  `p_role`, gesättigt bei ±20 Prozentpunkten:

```text
L > p_role:                     U = +min(1, (L − p_role)/0,20)     POSITIVE
U95 < p_role, Auswahl belegt:   U = −min(1, (p_role − U95)/0,20)   NEGATIVE
U95 < p_role, ohne Beleg:       U = 0, CENSORED_ZERO (§5.5)
Intervall enthält p_role,
  Auswahl belegt:               U = 0, NEUTRAL, CONTRIBUTING
  ohne Beleg:                   U = 0, CENSORED_ZERO (§5.5)
```

- **Negatives U nur bei belegter Auswahlmöglichkeit**, vom
  Validator aus den Feldern nachgerechnet (Caller-Behauptung
  genügt nicht): (1) vollständige Listen-Kohorte ohne
  Kategorie-Kappung/Inclusion-Floor, jede Kandidatenkarte im
  Nenner bestimmbar; (2) Karte im Snapshot-Zeitraum legal und für
  diesen Kontext wählbar; (3) Nichtwahl als explizite 0-Zeile
  beobachtet, nicht aus Aggregat-Abwesenheit erschlossen;
  (4) Quelle im Manifest als `COMPLETE_LIST_COHORT` registriert.
  Bloße Abwesenheit/Seltenheit — insbesondere in gekappten Listen —
  ist kein Negativbefund und bleibt `CENSORED_ZERO`/`null`.
- Genau eine Quelle, ein Bracket, ein Snapshot je U-Schätzung;
  keine Poolung überlappender Kohorten/Quellen/Brackets, um
  `effective_n` zu erzeugen. Lift ist nur Anzeige, nie
  Scoreeingang. Positive-only ist eine vorregistrierte
  Sensitivität (§8.6), nicht das Primärmodell.
- Nachgerechnete Beispiele (`p_role = 0,20`): 440/769 ⇒
  [0,5153; 0,5834], U = +1,000; 100/200 ⇒ [0,3791; 0,5018],
  U = +0,895; 20/200 ⇒ [0,0828; 0,1630], U = −0,185 nur mit
  Auswahlbeleg, sonst `CENSORED_ZERO`; 0/1000 ⇒ [0,0046; 0,0162],
  U = −0,919 nur mit Beleg, sonst `CENSORED_ZERO`.

### 5.3 P — Playgroup, symmetrisch, Qualitätsdeckel 0,5 (P1-3)

- **Symmetrisch, nur aus Matched-Winrate-Differenz** (Arme mit/ohne
  die Karte nach der in B2 eingefrorenen Matching-Definition).
  Cast-vs-Library-Winrate ist nur deskriptiv, 0 Punkte, nie
  P-Grundlage (`DESCRIPTIVE_ONLY`).
- Mindestbedingungen, alle gleichzeitig: **≥ 300 Spiele je Arm**
  (rohe Spiele, B2-Fassung; v2 „300 effektive Beobachtungen" ist
  superseded, §10), ≥ 25 verschiedene Decks, ≥ 20 verschiedene
  Piloten, größte Pilotkonzentration ≤ 15 % und bekannt
  (unbekannt = unzulässig). Darunter ist P nicht `CONTRIBUTING`.
  Effektive/clusterbereinigte Zählungen werden berichtet, sind aber
  kein Gate-Ersatz. Strikte Tischtrennung gilt für P ohne Ausnahme
  (§3.3): nur 6P-Spiele zählen für den 6P-Kontext.
- **Estimator und Intervall (festgelegt):** Punktschätzer
  `d = wins_with/games_with − wins_without/games_without`;
  **[lo, hi] = Newcombe-Wilson-95 %-Intervall** für die Differenz
  zweier Anteile (Wilson-Score je Arm, z = 1,959964). Das
  Intervall ist **nicht cluster-adjustiert** — die v2-Formulierung
  „cluster-adjustiertes CI" ohne Methode ist gestrichen
  (superseded). Ehrliche Grenze: Wiederholte Decks/Piloten machen
  das Intervall eher zu schmal; dem wirken Deck-/Piloten-Floors,
  Konzentrationsdeckel und der Qualitätsdeckel entgegen, sie
  heilen es nicht. Eine Cluster-Bootstrap-Rechnung ist zulässige
  deskriptive Sensitivität, kein Gate und kein P-Ersatz.
- **Vollständige P-Formel:**

```text
d* = lo, wenn lo > 0;  hi, wenn hi < 0;  sonst 0
P  = q_P · clip(−1, +1, d* / 0,10)
q_P ∈ (0; 0,5]  aus der eingefrorenen Registry-Tabelle
                quality_class → q_P (Matching-Güte/Design)
```

  Gezählt wird nur der Teil der Differenz jenseits des
  Unsicherheitsbands (`d*`), gesättigt bei ±10 Prozentpunkten
  konservativer Differenz, danach mit `q_P` gedeckelt. **Kein
  zusätzliches Shrinkage `n/(n+200)`** (v1/v2-Fassung superseded;
  kein Doppelabschlag neben `q_P`). `q_P` setzt nie der Caller;
  fehlt die Klasse in der Tabelle, ist `q_P > 0,5` oder `q_P = 0`,
  ist P unzulässig (kein Clamping als Reparatur; `q_P = 0` darf
  kein neutrales beitragendes P erzeugen). Die
  `quality_class`-Tabelle selbst ist B2-Artefakt und Blocker vor
  B4 (§11); ihre Klassenkriterien werden festgelegt, bevor
  P-Ergebnisse angesehen werden. P ist ein beobachtender, nicht
  kausaler Term und wird so gekennzeichnet.
- **Intervall enthält 0 ⇒ `P = 0`, Status `NEUTRAL`,
  `CONTRIBUTING`** (B2-Fassung), sofern alle Gates erfüllt sind —
  gemessen neutral, nicht fehlend. Die v2-Fassung „CI enthält 0 ⇒
  kein P (`null`)" ist superseded (§10).
- **Maximalbeispiel (nachgerechnet, `q_P = 0,5`):** mit 180/300,
  ohne 120/300 ⇒ `d = +0,200`, [lo, hi] = [+0,120; +0,276],
  `d* = +0,120`, `clip(−1,+1, 0,120/0,10) = +1`, **`P = +0,500`**,
  Δ-Beitrag `2,0·P = +1,0` — das Maximum. Spiegelbildlich
  120/300 vs. 180/300 ⇒ `P = −0,500`. Weiter: 165/300 vs. 135/300
  ⇒ `d* = +0,020`, `P = +0,100`; 150/300 vs. 150/300 ⇒ Intervall
  [−0,080; +0,080] enthält 0, `P = 0` NEUTRAL beitragend.

### 5.4 Q — Guides, ≥ 2 unabhängige Quellen (`q_i`-Stufen festgelegt)

- **Symmetrisch, `Q ∈ (−1, +1)`,** nur bei **≥ 2 unabhängigen**,
  kontextpassenden (Commander/Bracket/Strategie/Tischgröße exakt),
  mechanisch begründeten Guide-Quellen. Unabhängig heißt:
  verschiedene Registry-`source`, verschiedene kanonisierte
  `lineage`, verschiedene `independence_group` (Autor-Lineage-
  Nachweis, §6); verschiedene IDs allein beweisen keine
  Unabhängigkeit. Mentions und Loop-only zählen nicht; ein
  einzelner Guide erzeugt kein Q, auch keinen Teilwert
  (`INSUFFICIENT_SOURCES`, die Quelle bleibt `ADMISSIBLE`).
- **`q_i`-Stufen (B2-Fassung, verbindlich)** — aus dem eingefrorenen
  `assessment`-Enum abgeleitet, nie frei vom Caller gesetzt:

| `assessment` | `q_i` | zählt? |
|---|---:|---|
| `RECOMMENDED` (mechanisch begründet) | +1,0 | ja |
| `CONDITIONAL` (bedingt empfohlen, Begründung vorhanden) | +0,5 | ja |
| `NEUTRAL_EXPLICIT` (ausdrücklich neutral) | 0,0 | ja |
| `CONDITIONAL_CUT` | −0,5 | ja |
| `RECOMMENDED_CUT` | −1,0 | ja |
| `MENTION` / `LOOP_ONLY` | — | nein |

  Die v2-Fassung `q_i ∈ {−1, 0, +1}` ist superseded (§10).
- **Formel:** `Q = Σq_i/(n+2)`, `n` = Zahl gezählter unabhängiger
  Quellen, Transferfaktor `t = 1` im Primärmodell (exakter Kontext;
  `t < 1` nur in deklarierter `-TRANSFER-SENS`-Sensitivität). Der
  `+2`-Term ist die Shrinkage gegen Kleinst-`n`: `[+1,+1] → 0,500`,
  `[+1,+0,5] → 0,375`, `[+1,+1,+1] → 0,600`, `[-1,-1] → -0,500`.
- Widersprechende Quellen **zwischen** Unabhängigkeitsgruppen
  werden formelgemäß verrechnet und als widersprüchliche Lage
  ausgewiesen (`mixed_sign = true`, Zähler je Richtung; `[+1,-1] →
  Q = 0` neutral beitragend), nicht still zu „neutral" gemittelt
  und nicht per Sieger entschieden. Widerspruch **innerhalb** einer
  Gruppe ⇒ Gruppe `CONTRADICTORY`, zählt nicht zu `n` (§6).

### 5.5 `CENSORED_ZERO` und neutrale Nullen (P1-4)

- **`CENSORED_ZERO` ist höchstens `ADMISSIBLE`, niemals
  `CONTRIBUTING`.** Es bedeutet: kein positiver Überschuss
  nachgewiesen, negativer Befund ohne Auswahlbeleg nicht prüfbar
  (§5.2). Es ist **kein** Neutrallergebnis.
- **Allein erzeugt `CENSORED_ZERO` kein Δ und kein G:** Ist U der
  einzige Kanal und zensiert, gilt `Δ = null`, `G = null`,
  `BLIND_ONLY` — exakt wie fehlende Evidenz, nur mit anderem
  Grundcode in der Zählung. Beispiel: 0/1000 ohne Auswahlbeleg ⇒
  `CENSORED_ZERO`, allein ⇒ `BLIND_ONLY` (nicht Δ = 0, nicht
  G = H).
- Neben einem beitragenden Kanal wird zensiertes U **ausgelassen**,
  nicht als 0 eingesetzt; Δ entsteht allein aus den beitragenden
  Kanälen, der Zensur-Status bleibt im Ergebnis sichtbar.
- Abgrenzung: Neutrales U **mit** Auswahlbeleg, neutrales P
  (Intervall enthält 0, Gates erfüllt) und neutrales/gemischtes Q
  (`n ≥ 2`) sind gemessene Nullen und `CONTRIBUTING`; sie machen Δ
  bestimmbar, ggf. Δ = 0. `Δ = 0` existiert nur so und ist von
  `Δ = null` strikt verschieden (`−0,0` wird zu `0,0` normalisiert).
- Zählung: `CENSORED_ZERO`-Fälle werden getrennt berichtet, nie als
  neutral-qualifizierend (die 4.160 Δ=0-„OK"-Fälle des
  #2325-Applied-Runs sind damit aus der Beitragszählung entfernt
  und als zensiert zu berichten; alte Applied-Run-Zahlen sind
  SUPERSEDED, §10.2).

## 6. Zustandsmodell und Datenvertrag (Mindestfelder)

Jedes Signal (U/P/Q je Karte und Kontext) durchläuft genau
`OBSERVED → JOINED → ADMISSIBLE → CONTRIBUTING`; kein Zustand wird
übersprungen. Zähler je Zustand werden getrennt je Kanal,
Commander und Kontext berichtet; die vier Zähler werden nie
vermisch oder gegenseitig als Beweis verwendet (z. B. ist eine
JOINED-Zahl kein Beleg für berechtigte Nenner oder `effective_n`).

| Zustand | Übergangsvoraussetzung |
|---|---|
| `OBSERVED` | Rohsignal in eingefrorenem Snapshot, Quelle + Snapshot im Manifest, Rohwerte unverändert archiviert |
| `JOINED` | Exakter Join über Oracle-IDs + Digest, Commander-Menge, Bracket, Strategie id+version, `pod_size`; kein Namens-Join, kein Identitäts-Alias über generische Split-Name-Präfixe |
| `ADMISSIBLE` | Manifest/Registry ok (Seq/Digest), Methode zulässig, Lineage vollständig, kein harter Ausschluss, Eligibility nachgerechnet |
| `CONTRIBUTING` | Zusätzlich Kanalschwellen: U `effective_n ≥ 100` + §5.2 (inkl. `CENSORED_ZERO`-Ausschluss §5.5); P ≥ 300 Spiele/Arm + Deck-/Piloten-/Konzentrationsregeln + `q_P ∈ (0; 0,5]`; Q ≥ 2 unabhängige Quellen |

- Nur `CONTRIBUTING`-Kanäle erzeugen einen Δ-Term. Jeder Stopp
  trägt einen maschinenlesbaren Grund; verworfene Datensätze werden
  mit Grund geführt, nicht gelöscht. Kanalstatus
  (`POSITIVE/NEGATIVE/NEUTRAL/CENSORED_ZERO/CONTRADICTORY/
  INSUFFICIENT/MISSING`) ist eine andere Achse als der Zustand;
  `BLIND_ONLY`/`PARTIAL`/`COMPLETE`/`H_MISSING` sind G-Status,
  keine Kanalzustände.
- Genau **eine** Evidenzfamilie trägt je Kanal bei; die
  deterministische Auswahl erfolgt **erst nach** vollständiger
  Eligibility-Prüfung (Duplicate-Selection vor Min-n ist
  verboten). Dedup ist deterministisch und auditierbar
  (ID-Kanonisierung NFKC/casefold, namensraum-qualifizierte
  Familien, Suffizienz schlägt Insuffizienz); Widerspruch ergibt
  „widersprüchlich" statt eines stillen Siegers; dieselbe Lineage
  in zwei Kanälen schließt beide Beiträge aus
  (`LINEAGE_ACROSS_CHANNELS`). Caller-Behauptungen über
  Qualität/Kontext/Reliability (`context_factor`, `quality`,
  `reliability_factor`, Preis, Besitz, Simulation) sind kein
  Eingabefeld und werden als unbekannte Zusatzfelder abgelehnt
  (`additionalProperties: false`), nicht ignoriert.
- Pflichtfelder je Datensatz: Zielkontext vs. beobachteter Scope,
  exakter Oracle-Fakten-Digest, `source`/`family`/`lineage`,
  Snapshot-ID/Sequenz/Digest/Zeit, Original-Query/Eligibility und
  Zähler, Estimator/Intervall, Rollen-Prior-Version, unabhängige
  Autor-Lineage, Status und nullable Werte (Schema B2 §9).
- Genau **eine** reine Berechnungsfunktion ist die einzige Wahrheit
  für H/Δ/G; Sensitivität und Applied Run rufen dieselbe Funktion
  mit deklarierter Config-/Vertragsversion und re-evaluieren die
  Eligibility. Eine zweite Implementierung ist verboten.
  Snapshot-Konflikt (gleiche Seq, anderer Digest) ist Lauf-Abbruch,
  kein Signalproblem.

## 7. Pilotdesign (6P, B3, je Commander)

Die Schritte B0–B4 laufen **strikt in dieser Reihenfolge** (§9.2);
kein Schritt beginnt, bevor der vorherige mit seinem Exit-Gate
abgeschlossen und protokolliert ist. Vor B4: keine Bewertung, kein
Δ mit Anspruch, keine Produktion.

### 7.1 Stufen und Disjunktheit

| Stufe | Umfang je Commander (6P/B3) | Zweck / Gate-Bezug |
|---|---:|---|
| Regel | 24 Fälle | Materielle Regel-Falschaussagen, G6 |
| Methode | 48 Karten | Formular-/Rubrik-Feasibility, Vollständigkeit G7; keine Reliabilitäts-/MAE-Verwendung, Items danach verbrannt |
| Kalibrierung | 120 Karten | G1–G3 primär, G6, Retest-Quelle (§7.3) |
| Holdout (versiegelt) | 120 Karten | MAE-Primärvergleich (§8.3), Paare (§7.2), Human-Referenz (§7.4) |

Oracle-IDs disjunkt über alle Stufen inkl. Cross-Commander-
Intersektionen (624 verschiedene IDs gesamt, §3.2). Ziehungs-
reihenfolge Holdout → Kalibrierung → Methode → Regel (Holdout wird
zuerst versiegelt); Commander-Reihenfolge TAM zuerst (kleinerer
Rahmen). Schichtung nach Primärrolle + Querschnitts-Flags nach
`phase-b-b3-zeichnung-blindheit-v2.md` §4.1–4.2; Kalibrierung wird
nicht Δ-quotiert, ihre Δ-Zusammensetzung wird versiegelt
mitprotokolliert. Ersatz nur vor der ersten Bewertung der Stufe,
nur aus derselben Zelle, mit Grundcode; danach fehlender Wert
(§8.2). Verbrannte Items werden nie wieder gezogen.

**Holdout-Δ-Substratifizierung (exakte Quoten je Commander, Summe
120):** `DELTA_UNKNOWN` 30, `DELTA_ZERO` 42, `DELTA_POS` 24,
`DELTA_NEG` 24 — bestimmbar 90/120, Δ≠0 48/120. Begründung:
Zufalls-Holdout enthielte erwartungsgemäß nur ≈ 8 (TAM) bzw.
≈ 19 (Chulane) Δ≠0-Karten; der MAE-Vergleich wäre nicht
entscheidungsfähig (§8.3). `DELTA_ZERO` heißt Δ exakt 0 (gemessene
Null, beitragend), `DELTA_UNKNOWN` heißt kein beitragender Kanal —
nie zusammenlegen. Der Sampler sieht nur die Klasse, nie den
Δ-Wert. Machbarkeit (POS/NEG-Split des TAM-Rahmens, Rollen-Zellen)
wird vor der Ziehung als Aggregat geprüft; unerfüllbare Quote =
HOLD und Amendment vor der Ziehung oder Bericht als nicht
entscheidungsfähig — keine Auffüllung aus einer anderen Klasse,
keine Quotenlockerung nach Einsicht. Ehrliche Kehrseite: Der
Primär-Estimand ist der Mehrwert auf dieser angereicherten,
Δ-bestimmbaren Population (§8.3), nicht auf dem Rahmen.

### 7.2 Paare: Quelle und Gate-Status (P1-7)

- **Quelle: 60 disjunkte Within-Role-Paare als Partition der 120
  Holdout-Karten** je Commander (Paarung innerhalb derselben
  Primärrolle nach Hash-Rang, Restpaarung schichtübergreifend
  deterministisch, protokolliert). Die Fassung „Paare = Partition
  der Kalibrierung" (`phase-b-b3-zeichnung-blindheit-v2.md` §4.4)
  ist superseded; das B3-Tooling ist vor der Ziehung anzupassen
  (Blocker §11). Modell-Rater geben **keine** eigenen Paarurteile
  ab (Design-B-Paaraufgaben superseded, §10.2).
- **Referenz:** Die beiden Human-Experten (§7.4) urteilen je Paar
  blind (A stärker / B stärker / Gleichstand, A/B-Position je Paar
  und Experte randomisiert), **nach** Abgabe und Versiegelung ihrer
  holistischen Holdout-Urteile, ohne Kenntnis von H/Δ/G oder
  fremden Urteilen. Paar-Referenz = übereinstimmendes Urteil; bei
  Widerspruch entscheidet der Adjudicator blind als drittes Urteil
  (Mehrheit der drei).
- **Gate-Status: kein Übernahme-Gate.** Paar-Konkordanz (H-Ordnung
  vs. `G_roh`-Ordnung gegen die Paar-Referenz) ist sekundär
  deskriptiv mit Bootstrap-KI (Resampling-Einheit Paar, §8.3);
  Gleichstand ist Tie, nie halber Treffer; Referenz-Ties und
  H-/G-Ties werden getrennt ausgewiesen, Nenner = Paare mit
  gerichteter Referenz. Sie heilt kein verfehltes MAE-Kriterium
  und senkt keine Schwelle. Vollständigkeitsbedingung der
  Sekundäraussage: 60/60 Paar-Referenzen je Commander, sonst ist
  die Sekundäraussage UNKNOWN (der Primärvergleich bleibt davon
  unberührt). Power ehrlich: Als Vorzeichen-Test gelesen erkennen
  60 Paare nur deutliche Ordnungsverbesserungen (kritischer Wert
  37/60 bei α = 0,05 einseitig; Power 0,45 bei wahrer Konkordanz
  0,60, 0,94 bei 0,70) — ein Null-Ergebnis widerlegt einen kleinen
  Δ-Effekt nicht.

### 7.3 Retest: Variable, Quelle, Umfang (P1-7)

- **Variable (primär, gegated): das holistische Urteil** (0–100),
  dieselbe Variable wie G1–G3. Komponenten werden in der
  Retest-Sitzung nach dem holistischen Urteil erneut erhoben;
  `H_r`-Retest-Differenzen sind deskriptiv, kein Gate.
- **Quelle/Umfang: exakt 12 Items je Commander**, stratifizierte
  Teilmenge der Kalibrierung (≥ 1 je benannter Rolle, soweit die
  Zellen es hergeben), **dieselben 12 Items für alle 3 Rater**,
  Liste bis zur Retest-Welle versiegelt, neue `item_id`s, neue
  randomisierte Reihenfolge, keine Retest-Kennzeichnung, keine
  Erstbewertung sichtbar. „≥ 12" (v2) ist durch „exakt 12"
  ersetzt; eine Erhöhung wäre eine neue Version.
- **Abstand ≥ 24 h** zwischen Erst- und Retest-Bewertung desselben
  Items durch denselben Rater, Zeitstempel protokolliert; kürzer
  macht die Retest-Bewertung ungültig (§8.2).
- Power ehrlich: Bei wahrer In-±10-Quote 0,85 besteht ein Rater
  das G5-Gate (≥ 10/12) mit ≈ 74 %; 10/12 hat ein Wilson-KI von
  55,2–95,3 %. Das Gate ist ein Grobfilter, kein Präzisionsbeweis;
  die Schwelle wird nicht gesenkt, um das zu kaschieren.

### 7.4 Human-Holdout und Referenz `R_i` (P1-5)

- **Exakt 2 unabhängige menschliche Experten + 1 unabhängiger
  Adjudicator** bewerten den versiegelten Holdout (120 Karten +
  60 Paare je Commander, §7.2) blind unter denselben Bedingungen
  wie die Primärrater, vor der Entblindung, ohne Kenntnis von H, Δ,
  V2/V2c oder fremden Bewertungen. Human-Urteile: holistisch
  ganzzahlig 0–100 (separate Sitzung zuerst), danach Komponenten
  K1–K4 + Begründung (deskriptiv; sie ersetzen weder H noch
  fließen sie in Kalibrierung/ICC ein).
- **Referenzformel je Holdout-Karte `i`:**

```text
h1, h2 = holistische Urteile der beiden Experten
Konflikt ⇔ |h1 − h2| > 10  oder  materielle Regeluneinigkeit
           (von einem Experten markiert / G6-Adjudikation)
ohne Konflikt:  R_i = (h1 + h2) / 2
mit Konflikt:   h3 = blindes holistisches Urteil des Adjudicators
                (sieht weder Experten-Identitäten noch h1/h2/H/Δ/G)
                R_i = Median(h1, h2, h3)
```

  `R_i` ist die **Primär-Referenz** des MAE-Vergleichs (§8.3), kein
  neues H und kein Produktionswert; kein 5er-Raster auf `R_i`
  (Raster-Variante nur Sensitivität). Inter-Human-Übereinstimmung
  (ICC, Median-Differenz, Anteil ≥ 15, Konfliktquote) wird
  berichtet, ist aber kein nachträglich erfundenes Gate.
- Fehlt ein Experten-Urteil, oder fehlt `h3` bei Konflikt, ist
  `R_i` `null` und der Human-Holdout unvollständig: Pilotstatus
  **UNKNOWN**, keine Übernahmeempfehlung — kein Ersatz durch einen
  weiteren Modell-Rater, keine Imputation. Personen/Zeit des
  Human-Holdouts sind UNKNOWN, bis B3 sie festlegt (Blocker §11).

### 7.5 Mengengerüst (Arithmetik, 6P, beide Commander)

| Posten | Rechnung | Menge |
|---|---|---:|
| Modell-Einzelbewertungen (alle Stufen) | 312 × 3 × 2 | 1.872 |
| Modell-Retest | 12 × 3 × 2 | 72 |
| Human-Kartenurteile | 120 × 2 × 2 | 480 |
| Human-Paarurteile | 60 × 2 × 2 | 240 |
| **Gesamt** | ohne Adjudikation/Konflikte (UNKNOWN) | **2.664** |

Zeit/Kosten je Urteil sind UNKNOWN, bis Methodenpilot-Zeiten und
Roster vorliegen; einzige harte Zeitbedingung ist der
Retest-Abstand ≥ 24 h.

## 8. Gates und Auswertung

### 8.1 Pilot-Gates (je Commander, 6P, keine Senkung)

Primär auf der Kalibrierung (G1–G3), Methode (G7), Retest
(G4/G5), alle Stufen (G6). Holdout-Werte von G1–G3 werden
bestätigend **berichtet, sind aber kein zweites Gate** und heilen
kein Kalibrierungs-FAIL (die Δ-angereicherte Holdout-Zusammensetzung
macht den Vergleich ohnehin nur deskriptiv). Gepoolte Werte nur
deskriptiv — Poolung darf kein Commander-FAIL verdecken; für andere
Sitze existiert kein Gate (UNKNOWN, §3). Alle Varianten- und
Rollen-Ergebnisse werden berichtet.

| Gate | Definition (Variable, Population) | Schwelle |
|---|---|---|
| G1 | ICC(2,1), absolute Übereinstimmung, Einzelmessung, **holistische Urteile**, Kalibrierung 120 × 3; 95 %-Bootstrap-KI berichtet, Punkt-Gate unverändert | **≥ 0,80** |
| G2 | Median aller absoluten paarweisen Rater-Differenzen der holistischen Urteile, Kalibrierung (Nenner 3·120 = 360 bei Vollständigkeit; gerade Anzahl: Mittel der beiden mittleren Werte) | **≤ 10** |
| G3 | Anteil paarweiser absoluter Differenzen ≥ 15, holistisch, Kalibrierung (Nenner wie G2) | **≤ 20 %** (≤ 72/360) |
| G4 | Median der absoluten Retest-Differenzen, holistisch, je Rater (12 Items, §7.3) | **≤ 5** |
| G5 | Retests mit Differenz ≤ 10, je Rater | **≥ 10/12**, Zähler/Nenner berichtet |
| G6 | Materielle Regel-Falschaussagen nach Adjudikation, **alle Stufen** (Regel-Fälle + Begründungen), inkl. ungelöster Dispute | **0** (offene Fälle blockieren PASS; G6 dann UNKNOWN) |
| G7 | **Rater-Triaden-Vollständigkeit**, Methodenstufe: Items mit allen 3 Ratern vollständig (holistisch + K1–K4 + Begründung + Provenienz) | **≥ 44/48** |

**Bedeutung von G7 (P1-7, entschieden):** G7 ist ein
Datenqualitäts-/Feasibility-Gate — es belegt, dass das
Erhebungsformular vollständig ausfüllbar ist. Es ist **kein**
Genauigkeits-, Platzierungs- oder Reliabilitäts-Gate; eine
Triaden-Platzierungsaufgabe existiert in diesem Design nicht. Die
gleichlautende Zahl 44/48 als „korrekte Triaden-Platzierungen" aus
`phase-b-pilot-final.md` (Design B) ist superseded und darf nicht
mit G7 verwechselt oder zitiert werden. Reliabilität belegen allein
G1–G5 auf der Kalibrierung.

ICC-Estimator (festgelegt): Zwei-Wege-ANOVA ohne Wiederholung,
`ICC(2,1) = (MSR − MSE) / (MSR + (k−1)·MSE + (k/n)·(MSC − MSE))`,
k = 3, n = Zahl vollständiger Kalibrierungs-Items; negative
Schätzwerte werden berichtet, nicht geklemmt; alle Urteile
identisch (0/0) ⇒ ICC undefiniert ⇒ G1 UNKNOWN, nicht 1. KI per
Bootstrap über Items (§8.3); degenerierte Replikate > 5 % ⇒ KI
UNKNOWN (Punkt-Gate bleibt, mit Vermerk berichtet). Power ehrlich:
n = 120 trennt wahres ρ = 0,70 von 0,85, im Band 0,78–0,83
entscheidet weitgehend der Zufall; 0 Fehler in 24 Regel-Fällen
lässt eine einseitige 95 %-Obergrenze von 11,73 % je Urteilssatz —
keine Behauptung hoher Power. Planung vor Freeze über angenommene
Effekte; n bei Bedarf per neuer Version erhöhen, ohne Gates zu
ändern.

Ein verfehltes Gate ist FAIL und wird nicht durch Schwellen-,
Stichproben- oder Ausschlussänderungen geheilt.

### 8.2 Missing-Gates (P2, je Stufe/Gate festgelegt)

Keine Imputation, nirgends. Fehlend ist nie 0 und nie stiller
Nenner-Verlust; jeder Ausschluss wird mit Grund gezählt.

| Fall | Regel | Folge |
|---|---|---|
| Holistische Urteile fehlend, Kalibrierung | > 5 % je Commander oder je Rater (> 6/120 je Rater) | **HOLD**; G1–G3 nicht PASS durch Ausschluss. Darunter: G1 auf vollständigen Items (n berichtet), G2/G3-Nenner = vorhandene Paare (Zähler/Nenner berichtet) |
| Komponente fehlend | `H_r` des Raters `null`; H verlangt 3/3 (§4.2) | Item-H `null`, gezählt; kein Median aus zwei |
| Methodenstufe unvollständig | G7 zählt vollständige Rater-Triaden | < 44/48 ⇒ G7 **FAIL** (nicht UNKNOWN), sofern die Stufe lief; nicht gelaufen ⇒ NOT_RUN |
| Retest fehlend/ungültig (< 24 h, Provenienz) | Nenner bleibt 12 je Rater | Fehlende zählen in G5 als nicht innerhalb; fehlt/ungültig ≥ 1, sind G4/G5 **UNKNOWN** (kein PASS auf Teilmenge) |
| Regel-Fall fehlend / G6-Disput offen | Adjudikation aller Stufen | G6 **UNKNOWN**, blockiert PASS |
| Holdout: `R_i` fehlend (Experte/Adjudicator) | Vollständigkeit Pflicht (§7.4) | MAE-Primärvergleich **UNKNOWN**, keine Übernahme |
| Holdout: H fehlend | > 6/120 je Commander | MAE **UNKNOWN**; darunter zählen H-lose Δ-bestimmbaren Items gegen die Mindestabdeckung (§8.3) |
| Paar-Referenz fehlend | 60/60 Pflicht für Sekundäraussage | Paar-Konkordanz UNKNOWN; Primärvergleich unberührt |
| Δ-Abdeckung unter Mindestfloor | §8.3 | MAE **UNKNOWN** (nicht entscheidungsfähig), kein FAIL/PASS |
| Provenienz unvollständig | Bewertung zählt nicht für Gates | Wie fehlend behandelt + HOLD-Prüfung (§8.5) |

### 8.3 Δ-Mehrwert (MAE): Primärpopulation, Kriterium, Power (P1-5)

Δ wird nur zur Übernahme vorgeschlagen, wenn **alle** Bedingungen
erfüllt sind; sonst bleibt es bei H allein bzw. der Pilot wird als
FAIL/UNKNOWN berichtet:

1. G1–G7 je Commander (6P) bestanden.
2. **Primärvergleich (MAE) je Commander getrennt, 6P, genau einmal
   auf dem versiegelten Holdout** (Formeln unten): Punktschätzer
   **≥ 1,0 Punkt** und untere Grenze des 95 %-Bootstrap-KI **> 0**.
   Beide Commander müssen unabhängig bestehen.
3. Human-Holdout vollständig und blind erhoben (§7.4).
4. Kein ungelöstes HOLD-/Abbruch-Ereignis, keine
   Blindheitsverletzung (§8.5).

**Primärpopulation** je Commander `c`:

```text
P_c = { i im Holdout von c : Δ_i bestimmbar (≥ 1 CONTRIBUTING-Kanal,
        inkl. Δ_i = 0 neutral) ∧ H_i ≠ null ∧ R_i ≠ null }
n_c = |P_c|
G_i^MAE = G_roh,i = clip(0, 100, H_i + Δ_i)     (ungerundet, §4.3)
d_i = |H_i − R_i| − |G_i^MAE − R_i|             (positiv: G hilft)
M_c = mean(d_i über P_c) = MAE_H − MAE_G
Kriterium: M_c ≥ 1,0  ∧  L_c > 0   (L_c: untere 95 %-Bootstrap-Grenze)
```

- Der MAE nutzt `G_roh`, nicht den 5er-Anzeigewert G — sonst
  löschte das Raster den Δ-Effekt, der gemessen werden soll
  (Beispiel §5.1/B2: Δ = 1,343, Anzeige bleibt 65). MAE mit
  5er-G ist vorregistrierte Sensitivität.
- **Kein H-Fallback in der Primärpopulation:** Δ-unbekannte Items
  (geplant 30/120) sind ausgeschlossen, nicht als Δ = 0 eingesetzt.
  Die v2-Fassung „All-Item mit H-Fallback als Analyse-Vorhersage"
  ist als Primärvergleich superseded; All-Item-verdünnt
  (Δ-unbekannt als 0, gekennzeichnet), Δ≠0-only und
  populationsgewichtete Rechnungen sind Sensitivitäten (§8.6).
  Berichtet werden bestimmbar x/120, Δ≠0 y/120, `n_c`,
  Ausschlussgründe, `mean|Δeff|` mit `Δeff_i = G_roh,i − H_i`.
- **Δ-Mindestabdeckung (Entscheidungsfähigkeits-Floor):**
  `n_c ≥ 72` (60 % des Holdouts) **und** Δ≠0-Items in `P_c` ≥ 36,
  sonst ist der Primärvergleich **UNKNOWN** (nicht
  entscheidungsfähig), weder PASS noch FAIL. Geplant sind 90/48
  (§7.1); der Floor toleriert Ziehungs-/Klassifikationsabweichung,
  ohne die Power-Rechnung zu entwerten. Zusätzlich arithmetische
  Machbarkeitsprüfung vor Entblindung: `mean|Δeff|` über `P_c`
  muss ≥ 1,0 sein, sonst ist `M_c ≥ 1,0` mathematisch unerfüllbar
  (`|d_i| ≤ |Δeff_i|`) und der Vergleich wird als nicht
  entscheidungsfähig (UNKNOWN) berichtet — keine
  Schwellen-Senkung, keine Holdout-Aufstockung nach Entblindung.
- **Sitz-Behandlung: kein Pooling im Gate.** Der Vergleich läuft
  je Commander im 6P-Kontext; es gibt keinen MAE-Wert für andere
  Sitze (UNKNOWN) und keinen sitzgepoolten Bootstrap (v2 „alle
  Sitze gemeinsam" superseded). Commander-Pooling ist ebenfalls
  verboten; ein Commander-FAIL wird nicht weggepoolt.
- **Power-Konsequenz (offengelegt, Normalnäherung aus
  `phase-b-b3-powerplanung-v2.md`, σ = sd(d)):** Bei wahrem
  Mehrwert μ = 1,0 ist die Power ≈ 50 %, egal wie groß n — „genau
  1 Punkt besser" ist mit diesem Kriterium nicht nachweisbar.
  Entscheidungsfähig ist der Pilot nur bei μ deutlich über 1,0 auf
  der angereicherten Population (Plan n_eff = 90: Power 0,79 bei
  μ = 1,25/σ = 3; 0,94 bei μ = 1,5/σ = 3; am Floor n_c = 72
  entsprechend niedriger, zwischen den n = 60- und n = 90-Zeilen
  der Power-Tabelle). Verdünnung: Δ = 0-Karten (geplant 42/90 der
  bestimmbaren) tragen d_i = 0; für μ = 1,25 braucht es
  ≈ 2,3 Punkte mittlerer Verbesserung je Δ≠0-Karte. Gemeinsame
  Power beider Commander ≈ Produkt der Einzel-Power (Plan-Szenario
  μ = 1,25/σ = 3: 0,79² ≈ 0,62). Fehlübernahme bei μ = 0 ist klein
  (≈ 0,1–0,9 % bei n_eff = 90). Diese Eigenschaften sind
  Kriteriumseigenschaften, kein Grund zur Schwellen-Senkung nach
  Ergebniseinsicht. Die bindende Freeze-Power-Simulation mit der
  B0–B2-Δ-Verteilung ist vor der Ziehung Pflicht und aktuell
  NOT_RUN (Blocker §11); zeigt sie Power < 80 % im als plausibel
  benannten Hauptszenario, wird vor der Ziehung eskaliert (Umfang
  per neuer Version erhöhen oder Pilot als nicht
  entscheidungsfähig berichten).
- „Nicht schlechter" (`M_c ≈ 0`, `L_c > 0` ohne `M_c ≥ 1`) ist kein
  Mehrwert. Keine Evidenz / kein Mehrwert ⇒ keine externe
  Übernahme. Auch bei erfüllten Bedingungen bleibt Produktion
  BLOCKED bis zur gesonderten Hans-Freigabe (§1.2); Kalibrierung
  bleibt NOT_ESTABLISHED.

**Bootstrap-Methode (bindend, MAE/ICC/Paare):** Resampling-Einheit
ist das Item (Oracle-ID) innerhalb des Commanders (6P) — bei Paaren
das Paar, bei ICC das Item mit allen 3 Rater-Urteilen als Block;
niemals Rater-Urteile oder a_i/b_i unabhängig. `B = 10.000`
Replikate, Perzentil-KI 95 % mit linearer Interpolation
(`h = (B−1)·p + 1`, NumPy `method="linear"` / R-Typ 7; für
B = 10.000 interpoliert die untere Grenze zwischen dem 250. und
251. sortierten Wert). **Seed per Hash-Ableitung, kein
Seed-Shopping:**

```text
seed_material = contract_hash ‖ 0x00 ‖ context_id ‖ 0x00 ‖
                analysis_id ‖ 0x00 ‖ str(B)
seed = uint64_le(SHA256(seed_material)[0:8]);  RNG = PCG64(seed)
analysis_id ∈ {"mae-bootstrap-v1", "icc-bootstrap-v1",
               "pair-bootstrap-v1"}  (je Analyse eigener Strom)
```

RNG-Implementierung + Bibliotheksversion stehen im
Freeze-Protokoll. Berichtet werden B, Seed-Ableitung, RNG/Version
und der Anteil der Replikate mit `M*_b ≤ 0` (deskriptiv, kein
Gate). Ein zweiter Lauf mit anderem Seed ist Sensitivität und
ersetzt den Primärlauf nie. BH q = 0,05 gilt nur für die Familie
explorativer Sekundärtests, nicht für Gates/MAE-Kriterium.

### 8.4 Holdout-Zugriff und Entblindung (P2)

- **Rollentrennung:** Verwahrung (Sampler/Seed-Geheimnis/Listen) ≠
  Paketbau ≠ Rater-Betrieb ≠ Analyse. Die Analyse sieht die
  Kalibrierung offen, den Holdout erst nach Entblindung. Δ-Werte
  des Holdouts sind bis zur Entblindung versiegelt; vor der Ziehung
  sind nur Δ-Klassen-Aggregate (§7.1) und Rahmen-Aggregate für die
  Power-Simulation zulässig (kein Outcome-Peeking, keine
  Δ-Gewichtsauswahl).
- **Versiegelung:** Holdout-Liste nur als Hash veröffentlicht;
  Ziehungs-Seeds aus Custodian-Geheimnis (HMAC-SHA256, ≥ 16 Byte)
  mit Commitments `SHA256(stage_seed)` im Freeze-Protokoll
  (`phase-b-b3-zeichnung-blindheit-v2.md` §5); bei Entblindung wird
  der Holdout-Seed offengelegt und die Ziehung reproduziert.
  Jeder Zugriff auf versiegelte Artefakte wird geloggt
  (Access-Log); Hash-Abweichung gegen das Freeze-Protokoll = HOLD.
- **Entblindung genau einmal**, erst wenn H, Δ, `R_i`,
  Paar-Referenzen und Auswerteskripte (an synthetischen Daten
  geprüft) eingefroren und gehasht sind. Der Primärvergleich läuft
  genau einmal (§8.3); ein Wiederholungslauf ist nur bei
  dokumentiertem technischem Fehler mit identischen Eingaben/Seed
  zulässig, protokolliert, ohne Ergebnisauswahl. Berührter Holdout
  vor Entblindung = HOLD; unwiederbringlich kontaminiert =
  Abbruch/UNKNOWN, kein stiller Neustart unter derselben Version.

### 8.5 HOLD- und Abbruch-Ereignisse

HOLD (Pause, Ursache klären, Weiterarbeit nur nach protokollierter
Entscheidung) u. a. bei: Blindheitsbruch oder -verdacht, berührtem
Holdout vor Entblindung, Hash-Abweichung gegen das
Freeze-Protokoll, unvollständiger Rater-Provenienz, Modellwechsel
oder Rater-Ausfall nach Bewertungsbeginn ohne neue Version,
Kontext-Mismatch zwischen H/Δ/Rating-Paket, offenen G6-Fällen,
Missing über den §8.2-Schwellen. Abbruch bei unwiederbringlich
kontaminierter Stichprobe oder systematischen Regelfehlern.

### 8.6 Vorregistrierte Sensitivitäten (nie Gate-Heilung)

Kappe 0/2/4 (4,5 nur explorativ, niemals Produktion; 4 vs. 4,5
primär identisch, §5.1); Prior 25/50/100; U-`effective_n`
100/200/400; P 300/400/769 Spiele je Arm; U positive-only;
Leave-one-Source- **und** Leave-one-Family-Out mit
Eligibility-Re-Evaluation; Cross-Seat-/Unknown-Bracket-Diskont
0,25/0,5 nur explorativ (`-TRANSFER-SENS`); MAE-Varianten
(All-Item-verdünnt, Δ≠0-only, populationsgewichtet, 5er-G,
Referenz-Varianten je Experte/Mittel/Raster); BCa-/Permutations-/
Wilcoxon-Gegenproben zum MAE-Bootstrap. Keine Sensitivität nutzt
den Holdout zum Tuning, verändert das Primärmodell oder heilt ein
verfehltes Gate. Degenerierte Varianten (z. B. wirkungslose
Mindest-n-Achse) werden als wirkungslos ausgewiesen, nicht als
Robustheit.

## 9. Freeze B0–B4

### 9.1 229/230 geschlossen (P2, zitierfähiger Stand)

Die Coverage-Diskrepanz ist geschlossen
(`phase-b-b0-rest-229-230-crosswalk.md`, deterministischer
Crosswalk R3): **230** ist die korrekte kandidatenlokale
B3-Signalzahl (230 Zeilen / 230 distinkte Karten; 227 exakter
Vollname inkl. 1 Split-Karte (`S-01`, Platzhalter wie im
Crosswalk, dort redigiert) + 3 Vorderseiten-Fälle);
**229 ist ein Methodenartefakt** der asymmetrischen Phase-A-Regel
R2 und wird nur noch als „R2-Artefakt, ersetzt durch 230 (R3) bzw.
JOINED 228" zitiert. Unter den Ledger-Quarantäneregeln sind 2 der
230 quarantänepflichtig, also **JOINED-Erwartung 228** (230
OBSERVED-distinkt, 228 JOINED, 2 QUARANTINE, 0
NOT_IN_CANDIDATES) — kandidatenlokale Erwartungszahl unter dem
Vorbehalt, dass ein Registry-Snapshot die Vorderseiten-
Eindeutigkeit registryweit belegt und die Layout-Allowlist
entschieden ist (B0-Rest, §11); bis dahin kein ausgeführter
B0-Lauf (NOT_RUN). Signal-Listen bleiben diagnostisch und machen
Signale nicht `ADMISSIBLE` für Primär-U. Die Kommentar-Zahl 5.287
(Inclusion-Slice) ist nicht reproduziert und **nicht zitierfähig**
(UNKNOWN), bis ihre Rechenvorschrift vorliegt.

### 9.2 Schritte und Exit-Gates

| Schritt | Inhalt | Exit-Gate |
|---|---|---|
| **B0** Bestands-/Lineage-Freeze | Source-Lock (Main/#2325/#2330-Heads), V2-Kontrolltabelle mit Hash, Snapshot-Manifeste, E15-Status (§1.2), Coverage-Reconciliation inkl. geschlossener 229/230 (§9.1), Registry-Snapshot + Layout-Allowlist, Provenienz/Filter/Release-Zeit-Eligibility, Cluster-Struktur | Bestandsprotokoll vollständig; keine ungeklärte Herkunft; Registry/Layout entschieden oder als Blocker benannt |
| **B1** Methodenfreeze (dieser Vertrag) | Formeln, Gewichte, Kappen, Schwellen, Sitz-Scope, Kontext-/Zustandsregeln, Rater-/Aggregationsregel, Gates (§§3–8) | Vertrag versioniert + Hash im Freeze-Protokoll; Fresh-Eye-Review ohne offene P1 |
| **B2** Datenvertrag und Implementierung | Schema/Lineage-Felder (§6), `p_role`-Tabelle, Q-Rubrik/`assessment`-Enum, P-Matching-Definition + `quality_class → q_P`-Tabelle, eine Berechnungsfunktion, Negativtests inkl. aller #2325-P1s (§10.1) | Negativtests grün; Implementierung rechnet exakt B1 v3 (Abweichung = Stopp) |
| **B3** Pilot-Vorregistrierung final | Stichproben/Stratifizierung (§7.1), deterministische Auswahl, Seed/Reserven/Hashes, Holdout-Versiegelung (§8.4), Strategie-Freeze je Commander, Rater-/Human-Roster, versionierte Prompts, Scoring-Skripte, Power-Bericht inkl. Freeze-Simulation (§8.3), signiertes Roster mit Zeitstempeln | Vorregistrierung vollständig; Power-Bericht protokolliert; keine offenen „vor Freeze zu entscheiden"-Punkte |
| **B4** Freeze-Protokoll und Go/No-Go | Alle Hashes, unabhängiges Review, offene Punkte = keine oder als Blocker benannt | Schriftliches Go von Hans **nur für den Piloten**; ohne Go kein Start |

### 9.3 Freeze-Protokoll (Pflichtfelder)

Vertrags-ID + Version + SHA-256 dieser Datei; Datum/Zeit;
Entscheider; Source-Lock (Main/#2325/#2330-Heads); Hashes von
Rahmen, Stichprobenlisten, Holdout-Liste (nur Hash veröffentlicht),
V2-Kontrolltabelle, Δ-Eingabe-Snapshots, Rating-Paketen,
Prompt-Version und Auswerteskripten; Rater-Set (Pseudonyme,
Familien, Versionen) und Human-Roster; Seed-Commitments;
Poweranalyse-Ergebnis; offene Punkte (Ziel: keine) und Amendments
(Ziel: keine). Ohne vollständiges Protokoll ist B4 nicht bestanden.

## 10. B1↔B2-Widersprüche, Blocker und Superseded-Liste (P1-2, P2)

### 10.1 Widerspruchsregister mit verbindlicher Richtung

„Blocker" = muss vor B4 in der betroffenen Datei/Implementierung
amendiert bzw. nachgewiesen sein, sonst implementieren zwei Lanes
zwei Funktionen. „Superseded" = alte Fassung darf nicht mehr
zitiert/implementiert werden; die neue Fassung steht in v3.

| # | Widerspruch | Verbindliche Richtung (v3) | Klasse |
|---|---|---|---|
| W1 | P-Shrinkage `n/(n+200)` (B1 v1/v2) vs. nur `q_P ≤ 0,5` (B2) | **Nur `q_P`**; kein Shrinkage (§5.3) | Superseded (B1-alt) |
| W2 | P-CI enthält 0 ⇒ `null` (B1 v2) vs. `P = 0` NEUTRAL beitragend (B2) | **`P = 0` beitragend** bei erfüllten Gates (§5.3) | Superseded (B1-alt) |
| W3 | `q_i ∈ {−1,0,+1}` (B1 v2) vs. Stufen ±1/±0,5/0 (B2) | **Stufen** über `assessment`-Enum (§5.4) | Superseded (B1-alt) |
| W4 | G-Anzeige 1 Dezimale (B1 v2) vs. 5er-Raster (B2) | **5er-Raster**; `G_roh` ungerundet gespeichert (§4.3) | Superseded (B1-alt) |
| W5 | P ≥ 300 effektive Beobachtungen/Arm + „cluster-adjustiertes CI" ohne Methode (B1 v2) vs. ≥ 300 Spiele/Arm + Newcombe-Wilson (B2) | **B2-Fassung**; Cluster-Grenze offengelegt (§5.3) | Superseded (B1-alt) |
| W6 | Aggregation Komponenten-Median (B1 v1/v2) vs. Median der `H_r` (Pilot-Final/B4) | **Median der `H_r`** (§4.2) | Superseded (B1-alt) |
| W7 | MAE All-Item mit H-Fallback (B1 v2) vs. Δ-bestimmbaren Primärpopulation (B4/Power) | **Δ-bestimmbaren Population**; All-Item nur Sensitivität (§8.3) | Superseded (B1-alt) |
| W8 | Sitze 4–8 je gegated (B1 v2-Lesart) vs. 6P-Referenz (Pilot-Final/B3-Zeichnung) | **6P voll, übrige UNKNOWN** (§3) | Superseded (B1-alt) |
| W9 | Bootstrap „alle Sitze gemeinsam" (B1 v2) vs. je Kontext (B4) | **Je Commander/6P**, kein Pooling (§8.3) | Superseded (B1-alt) |
| W10 | Paare aus Kalibrierung (B3-Zeichnung §4.4) vs. aus Holdout (B1 v2) | **Holdout-Partition** (§7.2); Tooling anzupassen | **Blocker** (Tooling) |
| W11 | `q_P ∈ [0; 0,5]` (B2) vs. neutrales P nur als Messbefund | **`q_P ∈ (0; 0,5]`**; `q_P = 0` unzulässig (§5.3); B2-Datei zu amendieren | **Blocker** (B2-Amendment) |
| W12 | `t`-Faktor in Q-Formel (B2) vs. exakter Kontext (B1) | `t = 1` primär; `t < 1` nur `-TRANSFER-SENS` (§5.4) | Entschieden, B2-Vermerk |
| W13 | Schema `pod_size` 4–8 (B2) vs. Pilot nur 6P | Schema bleibt; Validierung nur 6P (§3.2) | Entschieden, kein Widerspruch |
| W14 | #2325-P1s im Prototyp (rohes n/Wald, P-Minimum 200, Caller-Defaults, Duplicate-Selection vor Min-n, Q-IDs ≠ Unabhängigkeit, Sensitivity-Zweitimplementierung) | Fix-Spezifikation `phase-b-b2-p1-fixes.md` + Negativtests N-01–N-24 vor Freeze; bis dahin `external_evidence.py` nicht als B1-Implementierung behandeln | **Blocker** (B2) |
| W15 | Lokale Referenz `phase-b-tests/` weicht ab (P-Skalierung /0,05, CI mit 0 ⇒ neutrales P ohne Gates, Kontextfaktoren im Primärpfad) | Keine B1-Implementierung; grüne Tests gegen andere Spezifikation sind kein Nachweis | Superseded als Referenz |

### 10.2 Superseded-Liste (vollständig für diesen Arbeitsstand)

| Dokument / Stand | Status unter v3 |
|---|---|
| `phase-b-b1-methodenfreeze-v1.md`, `-v2.md` | **Superseded** durch v3; zitierbar als Historie, Werte nicht umrechnen |
| `methodenvertrag-entwurf.md`, `datenvertrag-entwurf.md`, `pilotvertrag-phase-b.md` | **Superseded** (Optionen: Kappe ±8, U positive-only, `G = H`, P-Minimum 200, Transfer-Faktoren als Primärmodell) |
| `phase-b-entscheidungsvorlage.md` | **Superseded** als Optionsliste; Entscheide stehen in v3 |
| `phase-b-pilot-vorregistrierung.md` | **Superseded** (1 Human, unabhängige Ziehung je Commander, Umfangslogik) |
| `phase-b-pilot-final.md` (Design B) | **Superseded** in Umfängen (Preflight/48/12/≥48), Triaden-Platzierung 44/48, Modell-Paaraufgaben, G2/G3-Nenner 72; **übernommen** nur: Median der `H_r`, 6P-Referenz, `R_i`-Bildung, Human-Paare als Sekundärgröße |
| `phase-b-b3-tooling.md`, `phase-b-b4-statistik.md` (n = 24/48-Annahmen) | Formeln/Bootstrap **gelten weiter** mit v3-Umfängen (120/120/60/12); alte n-Annahmen superseded |
| `phase-b-b3-zeichnung-blindheit-v2.md` | Sampler/Schichtung/Seed/Blindheit **gelten weiter**; Paar-Quelle Kalibrierung und offener Human-Umfang superseded (§7.2/§7.4) |
| `phase-b-b3-powerplanung-v2.md` | Rechnungen **gelten weiter**; „≥ 12 Retest"/Gate-Skalierung und Paar-Lesart durch §7.2/§7.3 präzisiert |
| `phase-b-datenvertrag-final.md` (B2) | Kanalmechanik **gilt** in v3-Fassung (§5/§6); W11/W12-Amendments offen (Blocker §11) |
| `phase-b-b2-p1-fixes.md` §9 (B1↔B2-Reconciliation offen) | **Geschlossen** durch §10.1; übrige Spezifikation gilt weiter |
| `phase-b-tests/`, `negativtests/` (alter Stand) | Keine v3-Referenz (W15); Negativtests in B2 neu zu verankern |
| #2325-Prototyp + Applied-Run-Zahlen (7.978 Karten; Δ≠0 TAM 115 / Chulane 1.028; Chulane-U-„OK" 5.188 inkl. 4.160 Δ=0) | **Superseded**, nicht fortschreibbar (Kontextbindung, `CENSORED_ZERO`, P-Gates ändern Zähler/Nenner) |
| #2330 Phase-A-Dateien | Historie/Anker der Adjudikation; Vertragsstände darin superseded, kein Merge ohne Superseded-Kennzeichnung + Gates (Disposition Option B) |
| Phase-A-Zahlen 229/376, Kommentar-Zahl 5.287 | 229/376 nur als R2-Artefakt (§9.1); 5.287 nicht zitierfähig |

## 11. Offene Blocker vor B4 (ehrlich, nicht wegdefiniert)

1. **B2-Artefakte:** `p_role`-Tabelle mit Provenienz,
   `quality_class → q_P`-Tabelle (W11-Amendment `q_P > 0`),
   P-Matching-Definition, Q-`assessment`-Rubrik, Registry
   (Quellen/Lineages/Unabhängigkeitsgruppen). Ohne sie ist Δ nicht
   reproduzierbar.
2. **B2-Implementierung:** Eine reine Funktion exakt nach v3,
   Negativtests inkl. #2325-P1s (W14) fail-before/pass-after grün;
   Applied Run reproduzierbar (Generator/Eingaben/Hashes).
3. **B0-Rest:** Registry-Snapshot einfrieren (Faces/Layout/
   Legalität je Oracle-ID), Layout-Allowlist entscheiden,
   `requires_crosswalk_names` aus Registry-Index ableiten,
   Provenienz/Filter/Release-Zeit-Eligibility und Cluster-Struktur
   verifizieren (§9.1-Vorbehalte).
4. **B3-Tooling:** Paar-Quelle auf Holdout-Partition umstellen
   (W10) und Tests anpassen; Δ-Klassen-Machbarkeit am eingefrorenen
   Rahmen prüfen (§7.1).
5. **Power:** Bindende Freeze-Power-Simulation (§8.3) mit
   B0–B2-Δ-Verteilung; Entscheidungsfähigkeit je Commander
   protokollieren. Aktuell NOT_RUN/UNKNOWN.
6. **Roster:** Exakt 3 Modell-Rater (Versionen/Prompts gehasht),
   2 Human-Experten + Adjudicator, Strategie-Freeze je Commander.
   Personen/Zeit aktuell UNKNOWN.
7. **E15-Original:** Wortlaut-Abgleich (§1.2); Abweichung =
   Amendment vor B4.
8. **Merge-Gates:** Kein Merge dieses Vertrags (als PR) ohne
   Fresh-Eye-Review und grüne Pflicht-Checks (quality, security,
   infrastructure) am exakten Head. Aktuell ist kein offener
   CPL-PR grün; der Vertrag bleibt bis dahin lokales
   Arbeitsdokument.

## 12. Änderungsliste v2 → v3

Begründung durchgehend: Fresh-Eye-Review zu v2 (P1/P2/P3, §0);
Entscheider: diese Lane als Freeze-Kandidat, Aktivierung erst nach
Fresh-Eye-Review ohne offene P1 und Hans-Go in B4. Bereits
erhobene Daten existieren nicht (Pilot NOT_RUN); Vergleichbarkeit
zu v2-Werten ist nicht gegeben und wird nicht behauptet.

| Punkt | v2 | v3 |
|---|---|---|
| Sitz-Scope | Sitze 4–8 je getrennt ausgewertet/gegated (arithmetisch unerfüllbar) | **6P-Referenz voll; 4P/5P/7P/8P UNKNOWN, Umfang 0, Tabelle §3.2** |
| Aggregation | Komponenten-Mediane → H (vorläufig, Blocker) | **Median der `H_r` → 5er-Raster; H verlangt 3/3** (§4.2) |
| Raterzahl | ≥ 3 Modell-Rater | **Exakt 3**, ≥ 2 Familien (§4.2) |
| G-Anzeige | Half-up 1 Dezimale | **5er-Raster**; `G_roh`/Δ ungerundet (§4.3) |
| P-Formel | Shrinkage `n/(n+200)`, cluster-CI ohne Methode, CI mit 0 ⇒ `null`, ≥ 300 effektive/Arm | **`P = q_P·clip(−1,+1,d*/0,10)`, Newcombe-Wilson, CI mit 0 ⇒ P = 0 beitragend, ≥ 300 Spiele/Arm, kein Shrinkage** (§5.3) |
| `q_P` | Deckel 0,5, Bereich offen | **`q_P ∈ (0; 0,5]` aus Registry, 0 unzulässig** (§5.3) |
| `q_i` | {−1, 0, +1} | **Stufen ±1/±0,5/0 via `assessment`** (§5.4) |
| U-Estimator | Geschrumpfte Differenz, Intervall unspezifiziert | **Beta-Posterior κ = 50, 95 %-Kredibilitätsintervall, Auswahlbeleg 4 Bedingungen** (§5.2) |
| `CENSORED_ZERO` | Als zensierte 0 erwähnt | **Nie `CONTRIBUTING`, allein kein Δ/G, nie als 0 eingesetzt** (§5.5) |
| Kappe ±4 | Äußere Schranke | **Offenlegung: strukturell nie bindend, `|Δ| < 3,0`** (§5.1) |
| MAE-Population | All-Item mit H-Fallback (Analyse-Vorhersage) | **Δ-bestimmbaren Primärpopulation; All-Item nur Sensitivität** (§8.3) |
| MAE-G | G (Anzeige) | **`G_roh` ungerundet**; 5er-G Sensitivität (§8.3) |
| `R_i` | Human-Referenz ohne Formel | **Mittel ohne Konflikt, Median der drei mit Konflikt (> 10 / Regeluneinigkeit)** (§7.4) |
| Δ-Mindestabdeckung | Offen (B3) | **Floor `n_c ≥ 72` + Δ≠0 ≥ 36 + `mean|Δeff| ≥ 1,0`, sonst UNKNOWN** (§8.3) |
| MAE-Sitz/Bootstrap | Bootstrap Oracle-ID, alle Sitze gemeinsam | **Je Commander/6P, kein Pooling; Methode/Perzentil/Seed festgelegt** (§8.3) |
| G7 Triaden | ≥ 44/48 vollständige Triaden, Bedeutung offen | **Rater-Triaden-Vollständigkeit, kein Platzierungs-Gate** (§8.1) |
| Paare | 60 aus Holdout, Rolle offen | **Holdout-Partition, Human-Referenz, sekundär, kein Übernahme-Gate, 60/60-Vollständigkeit** (§7.2) |
| Retest | ≥ 12 je Rater/Kontext, Variable offen | **Exakt 12 Kalibrierungs-Items, alle Rater, Variable holistisch, G5 ≥ 10/12** (§7.3) |
| G1–G3-Population | Kalibrierung primär, Holdout bestätigend (unklar) | **Gate nur Kalibrierung; Holdout deskriptiv** (§8.1) |
| Missing | Zähler/Nenner, keine Folgen | **Missing-Gates je Stufe/Gate mit HOLD/UNKNOWN/FAIL** (§8.2) |
| Holdout-Quoten | Nicht festgelegt | **30/42/24/24 exakt, Machbarkeits-HOLD** (§7.1) |
| Holdout-Zugriff | Versiegelung allgemein | **Rollentrennung, Access-Log, Seed-Commitments, Entblindung genau einmal** (§8.4) |
| 229/230 | Offene Diskrepanz in B0 | **Geschlossen: 230/228/229-Artefakt** (§9.1) |
| E15 | „E15 unverändert" ohne Wortlaut | **Bindender Wortlaut + Provenienz-Vorbehalt** (§1.2) |
| B1↔B2 | Blocker-Liste §12 v2 | **Widerspruchsregister W1–W15 + Superseded-Liste** (§10) |
| Notation | Mehrdeutig (n, Triade, G) | **Glossar §13** |

Unverändert übernommen: H Balanced 0,45/0,25/0,30/0,30 ohne
Normalisierung, K3 −40..+40, Δ = 1,5U + 2,0P + 0,5Q mit Clip ±4,
U bedingt symmetrisch, `effective_n ≥ 100`, Prior κ = 50,
P-Qualitätsdeckel 0,5, Q ≥ 2 unabhängige Quellen mit `Σq_i/(n+2)`,
nur B3, strikte Tischtrennung, G = `null`/BLIND_ONLY,
Zustands-Funnel, Pilotumfang 24/48/120/120 je Commander,
Gates G1–G6-Schwellen ohne Senkung, Human-Holdout 2 Experten +
Adjudicator, E15, Produktion BLOCKED.

## 13. Notation (P3)

| Symbol | Bedeutung (genau eine) |
|---|---|
| `H_r`, `H_r_roh` | Raterweiser H-Wert nach/ohne Clip, vor Median/Raster |
| `H` | Item-H: Median der drei `H_r`, 5er-Raster, oder `null` |
| `U`, `P`, `Q` | Kanalwerte in [−1,1] / [−0,5; 0,5] / (−1,1) oder `null` |
| `Δ_roh`, `Δ` | Gewichtete Summe vor/nach Clip ±4, oder `null` |
| `G_roh`, `G` | `clip(0,100,H+Δ)` ungerundet / 5er-Anzeigewert, oder `null` |
| `Δeff_i` | `G_roh,i − H_i` (effektives Δ nach G-Clip) |
| `R_i` | Human-Referenz §7.4 oder `null` |
| `d_i`, `M_c`, `L_c` | Gepaarte Fehlerdifferenz, MAE-Mehrwert, untere Bootstrap-Grenze je Commander `c` |
| `P_c`, `n_c` | MAE-Primärpopulation / ihre Größe (nicht Kanal P) |
| `effective_n` | U-Nenner nach Duplikat-/Cluster-Kollaps (nicht rohes n) |
| `q_P`, `q_i` | P-Qualitätsdeckel (Registry) / Q-Quellenstufe (`assessment`) |
| `d`, `d*` | P-Winrate-Differenz / ihr Teil jenseits des Intervalls |
| Rater-Triade | Die 3 Modell-Rater-Urteile zu einem Item (G7); keine Karten-Triade |
| Paar | Zwei Holdout-Karten (§7.2); Rater-Paar nur in G2/G3-Kontext so benannt |
| bestimmbar | Δ ≠ `null` (≥ 1 `CONTRIBUTING`-Kanal, inkl. Δ = 0) |
| UNKNOWN / NOT_RUN / FAIL | Nicht entscheidungsfähig / nicht gelaufen / Kriterium verfehlt — drei verschiedene Status, keiner ist PASS |

Dezimalkomma im Text, Dezimalpunkt nur in Code-/Hash-Kontexten;
Prozentangaben immer als Zähler/Nenner; „pp" = Prozentpunkte.

---

*Ende des Methodenfreeze-Vertrags v3.0.0. Nächster Schritt ist
Fresh-Eye-Review dieser Version, danach B0-Rest und B2 gegen diesen
Vertrag (§11) — nicht der Pilot und nicht die Produktion.
Produktion bleibt BLOCKED.*

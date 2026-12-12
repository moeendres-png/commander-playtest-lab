# CCER V3 — Phase-A-Bericht

**Methodenbericht + Quellen-Audit + verbindliche Entscheidungsvorlage**

| | |
|---|---|
| Stand | 2026-12-12 (Herkunft: Datierung der gelesenen Lane-Dateien) |
| Geltung | Phase-A-Bericht (Entwurf/Audit). Nichts aktiviert, nichts ersetzt, keine Produktion; Owner-Entscheid offen (§7). |
| Repo-Bezug | `moeendres-png/commander-playtest-lab` (Herkunft: Methodenvertrag, Quellen-Audit) |
| Grundlage | Alle Dateien in `~/workspace/cpl-ccer-v3/`: `methodenvertrag-entwurf.md`, `pilotvertrag-phase-b.md`, `datenvertrag-entwurf.md`, `quellen-audit-phase-a.md`, `nachrechnung-phase-a.md`, `variantenvergleich-deckfit-vs-ccer.md`, `lineage-audit-phase-a.md`, `datenabdeckung-tam.md`, `datenabdeckung-chulane.md`, `negativtests/README.md` |
| Entscheidung | Bleibt bei Hans. Ohne ausdrückliche Freigabe wird weder Phase B gestartet noch ein Gesamtscore berechnet, angezeigt oder neben den Stärke-Index gestellt. |

> **Grundsatz:** Unbekannt ist `null`, niemals `0`. Fehlende Evidenz wird
> ausgelassen und als Status `unbekannt` ausgewiesen. **NOT_RUN ist nicht
> PASS, UNKNOWN ist nicht PASS.** Keine erfundenen Zahlen: Jede Zahl in
> diesem Bericht trägt ihre Herkunft — *nachgerechnet* (aus den Dateien
> selbst neu berechnet), *verifiziert* (in einer Lane per MCP/Arithmetik/
> Testlauf geprüft), *README-/Register-belegt* (im Repo dokumentiert,
> nicht dateiweise nachgezählt), *Vertragsentwurf/Setzung* (vorgeschlagene
> Festlegung, kein Messwert) oder *Angabe, unverifiziert* (übernommen,
> hier nicht prüfbar). Keine personenbezogenen Daten; nur Aggregate.

---

## 0. Ehrlicher Gate-Status (vorab, nicht am Ende versteckt)

| Gate / Anspruch | Status | Beleg |
|---|---|---|
| V2-Bestand arithmetisch konsistent (Zeilen, Bänder, Raster, Deltas) | **PASS** (Nachrechnung) | §3, nachgerechnet |
| V2C = Korrekturschicht über V2, keine frische Blindbewertung | **Belegt** | §3.5, verifiziert (Blob-SHAs, Build-Skript) |
| Pilot-Gates V2 (ICC, Interrater, Retest, Human-Holdout) | **NOT PASSED / NOT_RUN** | TAM-ICC 0,751267 < 0,80 (Angabe, Rohdaten fehlen, §3.4); Einzel-Modellfamilie, kein Human-Holdout (PR-#2324-Text, verifiziert gelesen) |
| CCER-V3-Pilot Phase B | **NOT_RUN** | Nicht gestartet, keine Freigabe (§8) |
| Deck-Fit-Kalibrierung | **NOT_ESTABLISHED / Produktion BLOCKED** | Variantenvergleich §1 Nr. 20 (Angabe aus PR #2325, audit-konsistent) |
| P-Kanal (Playgroup-Spiele) scorefähig | **Nein — nirgends belegt** | §4.4: TAM 0 Karten (nachgerechnet/audit-belegt); Chulane: kein kartenbezogener Partien-Datensatz im Repo vorgefunden (Nicht-Vorhandensein im Repo, keine Nachrechnung) |
| Tischbezug 6–8P in externer Evidenz | **Nicht vorhanden (UNKNOWN)** | §4.4 |
| Owner-Erlaubnis für separaten Gesamtscore | **Liegt nicht vor** | §1.3 |
| Synthetische Negativtests | **72/72 pass** | §6, in dieser Konsolidierung lokal erneut ausgeführt |

Ein Gesamtscore G ist heute **nicht** durch Gates gedeckt — weder als
CCER V3 noch als Deck Fit. Was Phase A liefert, ist die geprüfte
Ausgangslage plus ein entscheidungsreifes Verfahren, kein verwendbarer
Score.

---

## 1. Source Truth

### 1.1 Repo- und PR-Stand

| Fakt | Herkunft |
|---|---|
| Main `7e24e108` (voll: `7e24e108254569dded323a5cbea520610f893d23`) | verifiziert (MCP-Listing-Ref im Quellen-/Lineage-Audit und in der Nachrechnung) |
| PR #2317 gemergt (V2-Bestand auf Main) | verifiziert (Nachrechnung Kopf) |
| PR #2311 gemergt | Angabe aus dem Lane-Auftrag; in den gelesenen Dateien nicht belegt — **unverifiziert** |
| PR #2324 offen, Draft, V2C, Head `166cea15` (`166cea15d911…`), Branch `data/v2-provisional-corrected-4to8p-2026-12-12`, Basis-Main `b03b2c72…` (älter als Audit-Main `7e24e108…`) | verifiziert (Variantenvergleich §2.1, MCP read-only). Achtung: Die Nachrechnung las einen früheren #2324-Head (`fb12a087…`); der Head ist danach weitergewandert. Zahlen aus der Nachrechnung beziehen sich auf den gelesenen Stand, der Head `166cea15` auf den späteren Checkpoint — beides ist als solches gekennzeichnet. |
| PR #2325 Deck Fit aktiv/offen („Model A bounded external-evidence delta (cap 4)“) | verifiziert (Variantenvergleich §2.1); Head bewegte sich während der Prüfung (`cc18c332…` → `f0241e17…`), PR-Body-Zahlen sind gegenüber der README im aktuellen Head veraltet — bei Zitaten gilt README/Summary des Heads, nicht der Body |
| Issues #2108 / #2272 offen | Angabe aus dem Lane-Auftrag; in den gelesenen Dateien nicht belegt — **unverifiziert** |
| CI-Farben von PR #2324 | **UNKNOWN** — Check-Runs per MCP nicht lesbar (403); jede Aussage „CI rot/grün“ wäre hier eine Angabe, kein Befund (Variantenvergleich §2.3) |

### 1.2 Index-Regel

- Die Index-Regel steht in `AGENTS.md` Z. 35–36, konkretisiert durch
  E15/Q1 (Herkunft: Lane-Auftrag; Wortlaut in den gelesenen
  Phase-A-Dateien nicht enthalten, daher hier nicht zitiert und nicht
  paraphrasiert — **Angabe, unverifiziert**).
- Inhaltlich deckt sich das mit dem Methodenvertrag §9.1: Es gilt ein
  **Verbot der Modellintegration in den Stärke-Index** — Modellurteile
  und externe Evidenz fließen nicht in den bestehenden Stärke-Index ein
  (Herkunft: Methodenvertrag, Vertragsentwurf).

### 1.3 Keine gültige Owner-Erlaubnis für einen separaten Gesamtscore

- Eine frühere Erlaubnis E6 ist durch E15 geändert worden; damit liegt
  **keine gültige Owner-Erlaubnis** für einen separaten,
  evidenzadjustierten Gesamtscore G neben H und neben dem Index vor
  (Herkunft: Lane-Auftrag; E6/E15-Wortlaut in den gelesenen Dateien
  nicht enthalten — **Angabe, unverifiziert**, aber als
  Entscheidungsvoraussetzung bindend zu behandeln, bis Hans sie
  bestätigt oder ersetzt).
- Konsequenz: Ob G überhaupt neben den Stärke-Index treten darf, ist
  genau die Entscheidung in §7. Dieser Bericht setzt sie nicht voraus,
  und keine Lane hat sie vorweggenommen: Alle Phase-A-Dateien sind
  Entwürfe/Audits ohne Aktivierung.

---

## 2. Methode (Entwurf, nichts davon ist erhoben)

Herkunft aller Festlegungen dieses Abschnitts: Methodenvertrag-,
Pilotvertrag- und Datenvertrag-Entwurf (Setzungen, keine Messwerte).

### 2.1 Sieben getrennte Ebenen

Regelfakten → Blindurteil H → externe Evidenz (U/P/E) → Gesamtscore G →
Slot-Priorität; Simulation sowie Preis + Besitz haben **0 Scoregewicht**
in H und G. Blindrater sehen niemals Usage, Preise, Besitz,
Altbewertungen, Guides oder Simulationsergebnisse — nur die Regelfakten
im Kontext (Commander, Karte, Bracket, Strategie, Tischgröße). Ein
Blindheitsbruch invalidiert das Urteil; er wird dokumentiert, nicht
still korrigiert.

### 2.2 Blindurteil H

```
H = clip(0, 100, 0.45·K1 + 0.25·K2 + 0.30·K4 + 0.30·K3)
```

K1 Rollenwirkung, K2 Ressourceneffizienz, K4 Floor/Robustheit (je
0–100), K3 Zusatz-Fit ohne Doppelzählung (−40 bis +40; `K3 = 0` heißt
begründet neutral, unbeurteilbar heißt `null` und H ist dann nicht
berechenbar). Anker je K, K1 immer innerhalb der Rolle verankert.
V2-Gewichtungen (TAM 0,50/0,25/0,25/0,25; Chulane
0,45/0,25/0,30/0,375) laufen nur als unsichtbare Kontrollmodelle mit.
Jeder Rater gibt zusätzlich ein unabhängiges, blindes holistisches
Gegenurteil ab — Konsistenzprüfung der Rubrik, kein H-Ersatz.

**Offene Auffälligkeit:** Die H-Koeffizienten summieren sich auf 1,30
(0,45+0,25+0,30+0,30; Arithmetik, verifiziert). Die Negativtests
implementieren die Formel wörtlich inkl. Clip (alle K = 100 → roh 130 →
H = 100, per Test gepinnt). Eine Normalisierung wäre eine inhaltliche
Entscheidung und wurde nicht still vorgenommen — sie gehört vor den
Freeze (§7.3).

### 2.3 Tischgrößen

H wird je Tischgröße getrennt erhoben (H4–H8). Fehlende Tischgröße =
`unbekannt`; **keine Interpolation, keine Übertragung** (kein H6 aus
H4/H8, keine 3–5P→6–8P-Übertragung bei P). Ein Profil ist nur mit vorab
eingefrorenen Profilgewichten zulässig; fehlt eine Komponente mit
Gewicht > 0, ist das Profil `unbekannt`.

### 2.4 Gesamtscore G und externe Evidenz (CCER-V3-Entwurf)

```
G = clip(0, 100, H + U + P + E)      U ±3, P ±4, E ±1, gesamt max. ±8
```

- Fehlende/nicht scorefähige Evidenz wird **ausgelassen** (Status
  `unbekannt`), nie als 0 eingesetzt. H fehlt ⇒ G fehlt, auch bei
  100 % Usage.
- **Offener G-Semantik-Widerspruch (nicht still aufgelöst):** Dieser
  Bericht/Methodenvertrag und die Negativtests definieren
  `G = clip(0, 100, H + U + P + E)`; fehlt jede Evidenz, folgt daraus
  `G = H` mit Status `unbekannt` (§6). Der Datenvertrag definiert G
  dagegen als aggregierten Evidenzwert aus U/P/E allein: kein
  verwertbarer Kanal ⇒ `g = null`, `g_evidence_status = MISSING`
  (V-09, §7.3 des Datenvertrags); Teil-Lage ⇒ `PARTIAL`, sofern G
  bildbar. Ob G also H enthält (`G = H` bei fehlender Evidenz) oder
  ein reiner Evidenzwert ist (`g = null`/`MISSING`), ist zwischen
  den Entwürfen widersprüchlich und offen — die U/P/E-Semantik ist
  im Datenvertrag §13 Punkt 1 ausdrücklich vor dem Pilot zu
  entscheiden. Entscheidung als Entweder-oder (d) in §7.3; bis dahin
  ist keine der beiden Lesarten als festgelegt zu zitieren.
- **U (Usage, ±3):** Beta-Binomial-Shrinkage κ = 50 auf Rollenprior p0,
  N_eff ≥ 30, Qualitätsstaffel q_U ∈ {1,0; 0,75; 0,5}, darunter nicht
  scorefähig. Keine Poolung überlappender Quellen/Brackets. Negatives U
  nur bei nachgewiesener Nichtauswahl (Karte stand im Nenner zur
  Auswahl und wurde nicht gewählt).
- **P (Playgroup, ±4):** ≥ 300 Spiele je Arm, ≥ 20 Piloten, ≥ 25
  Decks, ≤ 15 % der Spiele von einem Piloten; maßgeblich ist die
  konservative 95 %-Intervallgrenze d*, schließt das Intervall die 0
  ein, gibt es kein P; q_P ≤ 0,5, beobachtend, nicht kausal;
  Cast-Winrate ist als Grundlage unzulässig.
- **E (Guides, ±1):** ≥ 2 unabhängige, mechanisch begründete Guides;
  `E = clip(−1,+1, ((r+−r−)/(r++r−+2))·q_E)`.
- Statusmodell: `vorhanden / fehlend-unbekannt / neutral / unzulässig /
  widersprüchlich / negativ` sind getrennte Zustände und werden nie
  zusammengelegt (Datenvertrag: `MISSING / NEUTRAL / INADMISSIBLE /
  CONTRADICTORY / NEGATIVE / POSITIVE`, für G zusätzlich `PARTIAL`).

### 2.5 Daten- und Pilotvertrag (Kern)

- **Datenvertrag** (`ccer-v3`, Schema `1.0.0-draft.1`, Entwurf): Jeder
  Wert ist an genau einen Kontext gebunden (Commander × Bracket ×
  Tischgröße × Strategie × Snapshot); Oracle-IDs statt Namen,
  Facts-Digests, Record-/Source-/Evidence-Fingerprints, atomare
  Snapshot-Ersetzung per Compare-and-Swap, Historie unveränderlich
  (Korrektur = neue Version), Simulation/Preis/Besitz räumlich getrennt
  im `non_score`-Block, Rater nur als Pseudonym. Invarianten V-01…V-15,
  ergänzt um Lineage-Invarianten V-16…V-20 (§4.3). **Keine Übernahme
  von V2/V2C-Werten nach V3 ohne neuen Pilot** — höchstens als
  historisch markierte Vergleichssicht.
- **Pilotvertrag Phase B** (vorregistriert, einfrierbar vor der ersten
  Bewertung): je Commander 24 Regelkontrollen, 48 Methodenpilot, 120
  Kalibrierung, 120 unberührter Holdout, 60 Paare, ≥ 12 Retest;
  ≥ 3 Rater, ≥ 2 Modellfamilien, Human-Holdout, Retest ≥ 24 h.
  Gates unverändert: ICC(2,1) ≥ 0,80, Median-Differenz ≤ 10, Anteil
  Differenzen ≥ 15 ≤ 20 %, Retest-Median ≤ 5, Retest-Treffer 10/12
  innerhalb ±10, materielle Regel-Falschaussagen 0. Der Vergleich
  H vs. H+U+P+E erfolgt **ausschließlich im Holdout**; die
  Gewichtsvarianten Balanced/Robustness/Synergy werden vorab fixiert.
  **Poweranalyse: offen** — bis zum Freeze ist keine Aussage über
  statistische Power zulässig.

---

## 3. Nachrechnung des V2/V2C-Bestands

Herkunft: `nachrechnung-phase-a.md`. Jede heruntergeladene Datei wurde
gegen ihre Git-Blob-SHA verifiziert, zusätzlich SHA-256 gegen die
Manifeste (V2 8/8, V2C 11/11 ok; verifiziert). V2 = Main `7e24e108`
(PR #2317 gemergt), V2C = PR-#2324-Stand zum Lesezeitpunkt (s. §1.1).

### 3.1 Zeilen

| | Erwartung | Ist (nachgerechnet) |
|---|---|---|
| TAM | 1.649 | 1.649 (V2: 1.647 RATED + 2 HOLD_RULES; V2C: 1.649 RATED, 0 HOLD) |
| Chulane | 6.329 | 6.329 (V2: 6.324 RATED + 5 HOLD_RULES; V2C: 6.329 RATED, 0 HOLD) |
| **Gesamt** | **7.978 = 1.649 + 6.329** | **7.978** |
| Numerisches H | V2: 7.971 + 7 HOLD | V2: 7.971 numerisch + 7 HOLD ohne H; V2C: 7.978 numerisch, 0 HOLD |

Alle Erwartungen exakt getroffen.

### 3.2 Holistisches Urteil vs. H (V2)

| Deck | n (RATED) | holistic == H | Abweichungen | mittlere abs. Abweichung |
|---|---:|---:|---:|---:|
| TAM | 1.647 | **1.647/1.647 (100 %)** | 0 | 0,0 |
| Chulane | 6.324 | 5.175 | **1.149/6.324** (18,2 %) | **0,963** (nur Abweichende: 5,30) |

Nachgerechnet. Chulane-Differenzverteilung (holistic − H): −15: 2,
−10: 62, −5: 998, 0: 5.175, +5: 84, +10: 3. Formel-Check:
H == round5(clamp(Formel aus K1–K4)) bei 1.647/1.647 (TAM) und
6.324/6.324 (Chulane). Befund: Bei TAM ist das „holistische“ Urteil in
jeder Zeile identisch zum Formelwert — es ist dort kein unabhängiges
Gegenurteil im Sinne von §2.2. Bei Chulane weicht es in 18,2 % der
Zeilen ab (überwiegend −5).

### 3.3 Fatehold Charm: 65 vs. 70 — erklärt

V2C-JSONL final: **H = 65** (Band B; `H_base = 70`,
`delta_semantic = 0`, `delta_table_context = −5`). Der V2C-Bericht
nennt **70** — das ist der HOLD_RATED-Basiswert vor dem
Tischkontext-Delta. Bei den anderen 6 ehemaligen HOLD-Zeilen ist das
Tisch-Delta 0, daher fällt die Inkonsistenz nur hier auf. Dass
Summary/Bänder/Mittelwert mit 65 rechnen, ist belegt: nachgerechneter
TAM-V2C-Mittelwert 62,0346 → 62,03 wie im Bericht; mit 70 wäre er
62,0376 → 62,04 (nachgerechnet). Es ist ein Berichtsfehler in der
Einzelangabe, kein Datenfehler — aber er zeigt, warum Berichts- und
JSONL-Werte nie ungeprüft nebeneinander zitiert werden dürfen.

### 3.4 Bänder, Dubletten, Raster, Deltas, Korrekturen, ICC

Bänder (S 90–100, A 75–85, B 60–70, C 45–55, D 25–40, F 0–20),
nachgerechnet aus H, 0 Mismatches gegen das `band`-Feld:

| Deck/Version | S | A | B | C | D | F | Mittelwert H | Median | Range |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| TAM V2 (n=1.647) | 17 | 192 | 928 | 463 | 47 | 0 | 62,05 | 60 | 25–95 |
| TAM V2C (n=1.649) | 20 | 202 | 899 | 477 | 51 | 0 | 62,03 | 60 | 25–95 |
| Chulane V2 (n=6.324) | 9 | 303 | 2.727 | 2.744 | 534 | 7 | 56,56 | 55 | 0–95 |
| Chulane V2C (n=6.329) | 7 | 297 | 2.707 | 2.766 | 545 | 7 | 56,43 | 55 | 0–95 |

- **0 doppelte Oracle-IDs** in allen vier Datensätzen (nachgerechnet).
- **0 Raster-Verstöße** (Wert % 5 ≠ 0) für H, holistic, H_base und
  K1–K4; Komponenten- und H-Bereiche ohne Verstöße (nachgerechnet).
- **0 Delta-Arithmetik-Fehler** je Zeile (H == H_base + delta_semantic
  + delta_table_context; H_base == V2-H; Komponenten unverändert;
  Deltas == Summe der Korrektur-Einträge; nachgerechnet).
- **503 Korrektur-Einträge** = 342 TABLE_CONTEXT_DELTA (TAM 168:
  82× +5, 86× −5; Chulane 174: 174× −5) + 151 SEMANTIC_TEXT_FIX +
  3 SEMANTIC_SCORE_DELTA (je −5) + 7 HOLD_RATED (nachgerechnet).
  H geändert gegenüber Basis: TAM 169 Zeilen, Chulane 176 Zeilen.
- **ICC TAM 0,751267 / Chulane 0,903739: NOT_RUN, nicht PASS.** Die
  Pilot-Rohantworten (48 Karten × 3 Rater je Deck) liegen nicht im
  Repo; gefunden wurden nur die Aggregate (README, Manifest,
  `pilot-metrics.json`, Verifikations-Doku, die es explizit sagt:
  „Raw responses … are unavailable in this archive“). Die Werte sind
  damit **Angaben ohne reproduzierbare Grundlage** — und der TAM-Wert
  läge mit 0,751 ohnehin unter dem Gate 0,80.

### 3.5 V2C ist eine Korrekturschicht über V2 — belegt

- Alle 10 V2-Dateien auf dem gelesenen PR-#2324-Head haben identische
  Git-Blob-SHAs wie auf Main (0 geändert, 0 fehlend); V2C fügt
  ausschließlich 12 neue Dateien hinzu (verifiziert).
- Jede V2C-Zeile trägt Provenienz (`base_model_id`, `base_context`,
  `holistic_base`, `H_base`, beide Deltas); Komponenten und
  holistic_base sind zeilenweise identisch zu V2 (0 Abweichungen,
  nachgerechnet).
- Das Build-Skript übernimmt Basis-Komponenten und H_base, bewertet nur
  die 7 HOLD-Zeilen aus einer hartcodierten Tabelle und rechnet
  `H = clamp(H_base + delta_sem + delta_table)`. Der Bericht selbst
  deklariert: „not a fresh blind rating of 7,978 cards“.
- Einzige neu bewertete Zeilen sind die 7 ehemaligen HOLD_RULES; die
  übrigen 7.971 Zeilen sind Basis + dokumentierte Deltas.

**Fazit §3:** Der Bestand ist arithmetisch sauber und ehrlich als
provisorisch gekennzeichnet. Er ist **kein** gate-geprüftes Blindurteil:
TAM-holistic ist formelidentisch, die ICC ist nicht reproduzierbar,
V2C heilt weder Blindheit noch Rater-/Gate-Defizite.

---

## 4. Quellen, Lineage, Abdeckung

Herkunft: `quellen-audit-phase-a.md`, `lineage-audit-phase-a.md`,
`datenabdeckung-tam.md`, `datenabdeckung-chulane.md` (Main `7e24e108`).

### 4.1 Kernzahlen der Quellen (Erwartung vs. Ist)

| Prüfung | Ist | Herkunft |
|---|---|---|
| EDHREC TAM B2/B3/B4/B5/gesamt | N = 267 / **769** / 209 / 10 / 9.094 | nachgezählt |
| EDHREC Chulane gesamt/B2/B3/B4/B5 | N = 9.816 / 556 / **763** / **697** / 232 (Modal-Nenner) | nachgezählt |
| Archidekt TAM | 155 Einträge, 139 gültig+eindeutig, B3 61 (B1 1, B2 18, B4 24, B5 3, ohne 32) | nachgezählt, Fingerprints neu berechnet, 0 Abweichungen |
| Chandra B3: Archidekt 35/61 (57,4 %) vs. EDHREC 440/769 (57,2 %) | exakt so | nachgezählt — Konsistenzprobe, **keine** zwei unabhängigen N (§4.3) |
| Guides TAM | 7 Quellen, **301 Zeilen** nachgezählt (184 recommended auf 106 Karten, 50 conditional, 63 mention, 4 recommended_cut); 299 = eingefrorener Vor-Korrektur-Stand | nachgezählt; Versionsstand bei Verwendung benennen |
| Playgroup Card Atlas | 1.655 Records = **724 OK / 861 PARTIAL / 69 NO_DATA / 1 NOT_FOUND** | README-belegt, sammlungsbezogen, Inhalte nicht ausgewertet |
| Chulane-Listenkorpus | 10.551 Listen (EDHREC klassifiziert 2.300, unklassifiziert 7.528, Archidekt 723: B3 269, B4 263), 10.150 kanonisch, 401 Duplikate | README-belegt, nicht dateiweise nachgezählt |
| Playgroup-Commander-Seiten extern (Tam 690/421, Chulane 765/378) | **nicht reproduziert**; abgerufen 2026-12-12: Tam 785 Decks/471 mit Partie/1.417 Spiele, Chulane 803/394/2.192 (Repo-Stand TAM 2026-12-11: 778/468/1.404) | externe Angabe **unverifiziert**; Abruf verifiziert, aber kein Karten-Nenner |

Abweichende Nenner sind kartenbezogen (z. B. Tomik, Orzhov Lawmage:
TAM B3 272/763 statt /769; nachgezählt): Für U gilt der zeilenweise
Nenner, nie der Kohorten-Nenner darüber.

### 4.2 Was die Quellen leisten — und was nicht

- **EDHREC ist Aggregator, kein Ursprung.** Die Signale aggregieren
  Decklisten, die anderswo gehostet sind (Moxfield/Archidekt speisen
  EDHREC nachweislich in großem Maßstab; exakter Split unverifiziert).
  Kategorie-Kappung (max. 50 je Kategorie) + ~5 %-Inclusion-Floor:
  **fehlende Karte ≠ Inclusion 0**, Abwesenheit ist UNKNOWN.
  Bracket = EDHREC-Variantenklassifikation, nicht deklariert/
  verifiziert. Kein Tischbezug.
- **Archidekt** liefert vollständige Listen mit autor-deklariertem
  Bracket — Inclusion je Karte exakt rechenbar, inkl. echtem n = 0
  innerhalb der Kohorte. Auswahlbias dokumentiert (Suche bei 1.000
  gekappt, Abdeckung der Gesamtpopulation UNKNOWN). Kein Tischbezug.
- **Bracket-Abdeckung ist eine Minderheit:** TAM-Bracket-Kohorten
  summieren sich auf 1.255 von 9.094 Gesamtdecks (13,8 %,
  nachgerechnet), Chulane auf 2.248 von 9.816 (22,9 %, nachgerechnet).
  Bracket-Inclusion beschreibt eine klassifizierte Minderheit, nicht
  „die“ Population. Bracket-Semantik differiert je Quelle
  (Klassifikation vs. Autordeklaration vs. Guide-Angabe vs. null) und
  darf nicht ohne Kennzeichnung gemischt/gepoolt werden.
- **TAM B5 ist leer:** EDHREC N = 10 (< 30, 10-%-Schritte; der
  B5-Lift 161,84 bei 7/10 ist ein Kleinst-N-Artefakt gegenüber
  B3-Lift 11,53 bei 475/769, nachgezählt), Archidekt B5 gültig 3,
  keine verifizierte B5-Liste. Kein U/P für TAM B5 aus diesem Bestand.
  Chulane B5 ist dagegen tragfähig (EDHREC N = 232, nachgezählt).
- **Playgroup im Repo:** TAM 7 Partial-Listen, 0 vollständig
  (56–97/100 extrahiert), B3 nur für 3 per Snippet; Karten-Inclusion
  nur Untergrenze. Kuratierte/TopDeck-/Guide-Einzellisten sind
  qualitative Stütze, keine U/P-Nenner.

### 4.3 Lineage: eine Familie, ein Beitrag

Größtes Doppelzähl-Risiko ist die Architektur, nicht ein Duplikat:
EDHREC-Aggregat, EDHREC-Einzellisten, Archidekt-Listen und künftige
Moxfield-Listen sind **dieselbe Population mit Überlappung** — eine
Evidenz-Familie (`decklisten-usage`), keine unabhängigen Bestätigungen.
Belege: Archidekt-TAM ∩ EDHREC-Listenstichprobe = 1 exaktes
Fingerprint-Duplikat (nachgezählt); Chulane-Korpus 401 Duplikate, davon
222 nur über Oracle-ID-Fingerprint sichtbar (README-belegt) —
Namens-Fingerprints reichen nicht. Weiter: Bracket-/Theme-Kohorten sind
Teilmengen der Gesamtpopulation; Playgroup-Einzeldecks sind Teilmenge
des Commander-Aggregats und des Atlas (drei Sichten, eine Familie);
Guide-Empfehlung + eigene Guide-Liste + EDHREC-Inclusion sind drei
Sichten auf denselben Sachverhalt (45 der 106 recommended-Karten von
≥ 2 Quellen empfohlen, nachgezählt — Obergrenze unabhängiger Stimmen,
keine Zahl, weil Guides einander und EDHREC lesen; Größe der
Beeinflussung UNKNOWN).

Regeln R1–R12 (Lineage-Audit, validator-prüfbar): ein G-Beitrag pro
`evidence_family_id`; Aggregat und Listen-Inclusion nie doppelt;
Teilmenge nie addieren; kanonischer Oracle-ID-Fingerprint (volle
64 Hex); Near-Dupes clustern (Jaccard ≥ 0,95 = ein Cluster);
Deck-Identität familienübergreifend als korrelierte Evidenz
kennzeichnen; eine Guide-Quelle = eine Lineage; Combo-Varianten
deduplizieren (Spellbook = Existenz, keine Verbreitung; EDHREC-Combo
vorsorglich dieselbe Familie — Richtung Spellbook→EDHREC ist Angabe,
unverifiziert); Spiele/Turniere über Deck-Cluster zählen, nicht über
Partien; Snapshots ersetzen, addieren nie; Derivate erben, sie
bestätigen nicht; unbekannte Überlappung ist ein Status
(`overlap_status = UNKNOWN`), keine Null. Neue Invarianten V-16…V-20
ergänzen den Datenvertrag. Ohne Familien-/Lineage-IDs ist jede
G-Aggregation aus U/P/E eine mögliche Doppelzählung unbekannter Größe.

### 4.4 Abdeckung: TAM 16,3 % vs. 100 % bestimmbar; Chulane 5,94 %; P leer; kein 6–8P

**TAM** (Kandidatenmenge 1.649, B3-Kontext; nachgerechnet,
Namens-Matching — Oracle-IDs stehen in den Evidenzdateien nicht zur
Verfügung; Identitätsgleichheit V2C = V2 ist Annahme mit Stütze, nicht
bewiesen: UNKNOWN):

| Kanal/Kohorte (B3) | beobachtet | bestimmbar (inkl. echtem n = 0) | UNKNOWN |
|---|---:|---:|---:|
| EDHREC B3 (N = 769) | 269 (**16,3 %**) | 269 | 1.380 (83,7 %) |
| Archidekt B3 (N = 61) | 914 (55,4 %) | **1.649 (100 %)** | 0 |
| Guides (alle Zeilenarten) | **142 (8,6 %)** beobachtet, davon **106 recommended** (6,4 %) | E-Obergrenze 45 Karten ≥ 2 Quellen (B3-bezogen 7); Unabhängigkeit/Begründung nicht kodiert ⇒ strenge E-Scorefähigkeit UNKNOWN | **1.507 (91,4 %) ohne Guide-Zeile**; 142 + 1.507 = 1.649 |
| Playgroup P | Untergrenze 318 (19,3 %) aus Partial-Listen | **0 scorefähig** | Atlas-TAM-Anteil UNKNOWN |

Alle 269 EDHREC-B3-Karten kommen auch in Archidekt B3 vor;
Archidekt beobachtet 645 weitere jenseits von Kappung/Floor
(nachgerechnet). Deskriptiv kommen 1.586/1.649 Kandidaten (96,2 %)
irgendwo vor, 63 nirgends — Bestand, keine scorefähige Abdeckung.

**Chulane** (Bezugsmenge 6.329 V2C-Karten; EDHREC-Signale
nachgezählt, Korpus README-belegt): Nur **376/6.329 Karten (5,94 %)**
haben überhaupt ein Bracket-Signal (Union B2–B5; B3: 229/6.329 =
3,62 %, B4: 247/6.329 = 3,90 %); für 94,06 % ist EDHREC-Usage
unbekannt, nicht 0. Ob der Listen-Korpus (10.551 Listen) diese
Abdeckung wesentlich hebt, ist **UNKNOWN** — die dateiweise Zählung
(distinkte Korpus-Karten ∩ V2C) steht aus und darf nicht behauptet
werden, bevor sie gezählt ist.

**Schwellen-Effekt (der eigentliche Unterschied CCER ≥ 30 vs.
Deck Fit ≥ 100):** Bei TAM bestehen unter CCER 4 U-Kohorten (EDHREC
B2/B3/B4 + Archidekt B3), unter Deck Fit 3 (nur EDHREC). Der gesamte
Unterschied ist eine Kohorte — Archidekt B3 (N = 61), die einzige
vollständige B3-Listen-Kohorte über 30. Unter CCER ist im B3-Kontext
jede der 1.649 Karten bestimmbar (914 beobachtet, 735 echtes n = 0,
negatives U formal möglich); unter Deck Fit bleiben 269 Karten mit
Signal, 1.380 UNKNOWN und **kein einziger belegbarer Negativbefund**.
Bei Chulane sind die Schwellen nicht der Engpass (alle
Bracket-Kohorten B2–B5 über beiden Schwellen, auch B5), sondern die
Kartenabdeckung 5,94 %.

**P ist nirgends scorefähig.** Für TAM erfüllen 0 Karten die
P-Bedingungen (300/Arm, Piloten, Decks, Konzentration, Intervall);
für Chulane existiert kein kartenbezogener Partien-Datensatz im Repo.
Der Atlas (724/861/69/1) ist sammlungsbezogen ohne Commander-/
Bracket-/Tisch-Bezug zu TAM oder Chulane; PARTIAL/NO_DATA sind
UNKNOWN, nicht neutral. Cast-Winrate trägt 0 Punkte; die
Matched-Winrate ist die Haupt-Datenlücke.

**Kein Tischbezug 6–8P in externer Evidenz.** Kein Kanal trägt eine
Tischgröße: EDHREC/Archidekt/Korpus sind Listen ohne Partien, TopDeck
ohne dokumentierte Pod-Größe, Playgroup nur Aggregat ohne
Tischgrößen-Split und ohne Kartenebene. Der 6–8P-Bezug existiert
bisher nur im Blindurteil (V2C-Kontext), nicht in der Evidenz. U ist
heute ehrlich „Bracket-Usage, Tischgröße unbekannt“.

**Unerklärte Nenner-Differenzen (Angabe, unverifiziert):**
Chulane-EDHREC B3 755 / B4 695 (Deck-Fit-Angabe) gegen nachgezählte
763 / 697 (−8/−2, plausibel Snapshot-/Nennerartefakt, ohne Provenienz
nicht geschlossen); Archidekt B3 213 / B4 199 (Angabe) gegen
README-belegte 269 / 263 (−56/−64, plausibel gefilterte Teilmenge,
Filter nicht belegt). Bis zur Klärung gelten die datierten
Audit-/README-Nenner; die Angabe-Werte dürfen nicht als zweiter
Nenner danebenstehen. An der Scorefähigkeit ändert es nichts
(beide Stände > 100).

---

## 5. Variantenvergleich: CCER V3 (±8) vs. Deck Fit (±4)

Herkunft: `variantenvergleich-deckfit-vs-ccer.md` (dort 21 Parameter
verglichen; die Tabelle unten führt 16 davon als Zeilen — die übrigen
5 des Variantenvergleichs (Bracket-Scope, Statusmodell, Slot-Priorität,
Reproduzierbarkeit sowie die getrennte Mindest-n-Zeile für Spiele,
hier mit Mindest-n Nutzung zusammengeführt) sind nicht als eigene
Zeilen abgebildet; Bracket-Scope wird stattdessen als Entweder-oder
(e) in §7.3 geführt. Deck-Fit-Angaben von Hans 20:00 Uhr plus
PR-#2325-Prüfung).

**Kernunterschied in einem Satz:** Deck Fit ist die konservativere
externe Schicht (Kappe ±4 statt ±8, Mindest-n 100 statt 30, L95 statt
Punktschätzer, Kontext-Diskontierung, Lineage-Vertrag) auf einem
unveränderten, ungeprüften H; CCER V3 ist das vollständigere Verfahren
(neues blindes H, Datenvertrag, Pilot mit Holdout-Gates), dessen
externe Schicht mit ±8 und Mindest-n 30 großzügiger ist, als es das
Rauschgate 10 nahelegt.

| Parameter | CCER V3 | Deck Fit | Bewertung |
|---|---|---|---|
| Externe Gesamtkappe | ±8 (U ±3 + P ±4 + E ±1) | ±4, Δ = 1,5U + 2,0P + 0,5Q, \|Δ\| ≤ 4 | Deck Fit strenger und besser begründet: 2·4 < Rauschgate 10 — externe Evidenz allein kann einen Blindabstand ≥ 10 nie umkehren. Bei ±8 ist Umkehr möglich (16 Punkte Spannweite). |
| Familien-Gewichte | 3 / 4 / 1 | 1,5 / 2,0 / 0,5 | Gleiche Rangfolge P > U > Guides, exakt halbiert. Kein Konflikt. |
| U-Vorzeichen | symmetrisch ±3, negativ nur mit Nichtauswahl-Nachweis | **positive-only** (0 bis +1,5) | Entweder-oder (§7.3): Bonus-System mit Aufwärtsverzerrung vs. sauberer Symmetrie, deren Nachweis kategorie-gekappte Quellen oft nicht liefern. |
| U-Schätzung | Shrinkage κ = 50, Punktschätzer-Skala | Shrinkage 50, nur L95-übersteigender Teil | Deck Fit strenger; kombinierbar. |
| Mindest-n Nutzung / Spiele | 30 / 300 je Arm + ≥ 20 Piloten + ≥ 25 Decks + ≤ 15 % ein Pilot | 100 effektiv / 200 je Arm + Konzentration ≤ 15 % **und muss bekannt sein** | Gemischt; Hybrid kann 300/Arm + Bekannt-Pflicht + Pilot-/Deck-Floor kombinieren. Folge n = 100: Archidekt B3 (61) fällt heraus (§4.4). |
| P-Schätzung | d* (95 %-Grenze), CI enthält 0 ⇒ kein P, q_P ≤ 0,5 | d* mit Shrinkage 200, Skala /10 pp | Konzeptgleich; Shrinkage feiner, aber ein einzufrierender Parameter mehr. |
| Cast-vs-Library | Cast-Winrate unzulässig | nur deskriptiv, 0 Punkte; P nur aus Matched-Winrate | Deckungsgleich; Atlas trägt heute 0 Punkte. |
| Guides | E-Formel, ≥ 2 unabhängige mechanisch begründete | Q-Formel (formelgleich), ≥ 2 Quellen, Mention/Loop-only zählen nicht | Kombinierbar; Deck Fit expliziter. |
| Kontextfaktoren | q_U-Staffel, Zuordnung vor Phase B offen; Scope-Verbot binär | 1,0 / 0,5 / 0,25 / 0 plus Reliability | Deck Fit konkreter/strenger im Transfer; Faktoren sind unkalibrierte Hypothesen, gehören in den Freeze. |
| H-Formel | **neu**, Blind-Neuerhebung, ≥ 3 Rater, ≥ 2 Familien, Human-Holdout | **unverändert**, Δ auf vorhandenes H, H/Δ/G getrennt | Echtes Entweder-oder (§7.3). Deck Fit erbt die H-Schwächen (Einzelrater, Gates NOT PASSED, §3) und kann sie per Konstruktion nicht heilen; dafür sofort rechenbar. |
| Tischgrößen | H4–H8 getrennt, keine Übertragung | B3-Kohorte, 4–8P-Referenz, 4P-Evidenz per Faktor abgewertet | Entweder-oder in Reinform; Hybrid möglich (§7.3). 0,25-Diskont ist ungemessen. |
| Doppelzählung | Fingerprints, N-02/N-05 | Lineage-Vertrag: ein Signal je Familie/Lineage; Inclusion = Synergy = Lift = eine Familie | Deck Fit expliziter; in V3 übernehmbar (§4.3). |
| Fehlende Evidenz | ausgelassen, `unbekannt`, nie 0; Bericht/Methodenvertrag: fehlende Evidenz ⇒ `G = H` (Status `unbekannt`), Datenvertrag dagegen `g = null`/`MISSING` (V-09) — Widerspruch offen, §2.4/§7.3(d) | nicht renormiert, `null`, „Blind only“ | **Nicht deckungsgleich:** Einig nur bei „nie 0 / nicht renormieren“; was G bei fehlender Evidenz ist (`G = H` vs. `g = null`), ist offen (Entweder-oder (d)). |
| Rundung | vor Phase B einzufrieren, half-up vorgeschlagen | half-up aufs 5er-Raster festgelegt | Deck Fit entschieden; 283 Abweichungen bei ties-to-even = Angabe, unverifiziert. Rasterfrage im Freeze eindeutig festlegen. |
| Simulation/Preis/Besitz, Slot-Priorität | 0 Gewicht, getrennte Ebene | kein Eingabefeld / separate Ebene | Deckungsgleich. |
| Validierung | vorregistrierter Pilot, Gates, H vs. H+U+P+E nur im Holdout | Sensitivitätsgitter; Kalibrierung NOT_ESTABLISHED, Produktion BLOCKED | V3 strenger: echte Falsifikationschance. Sensitivität zeigt, dass Δ klein bleibt — nicht, dass Δ richtig ist. |

Zahlenprüfung (Stichproben, Variantenvergleich §2): 7.163 eindeutige
Oracle-IDs / 815 Überschneidungen aus 1.649 + 6.329 sind arithmetisch
exakt (1.649 + 6.329 − 815 = 7.163), empirisch hier aber nicht
nachgezählt (der PR-#2325-Test prüft sie an synthetischen IDs).
Δ-Werte im aktuellen PR-#2325-Head: Δ ≠ 0 bei TAM 115 / Chulane 1.028
Karten, Δmax 0,84/0,75, Δ nie negativ (README des Heads, verifiziert
gelesen; PR-Body-Zahlen 262/1.076 sind veraltet).

**Kombinierbar (Hybrid-Bausteine):** Kappe ±4 mit Gewichten
1,5/2,0/0,5; Lineage-Vertrag; Half-up; Mindest-n 100 + L95-U +
Kontextfaktoren als q-Staffel-Konkretisierung; Guide-Ausschlüsse und
Nicht-Renormierung; Cast deskriptiv; P-Bedingungen kombiniert
(300/Arm + Konzentration bekannt + ≥ 20 Piloten / ≥ 25 Decks);
V3-Governance (Datenvertrag, Statusmodell, Pilot, Gates,
Holdout-Vergleich) über jeder Δ-Parameterwahl.

---

## 6. Negativtests

Herkunft: `negativtests/README.md` plus eigener Lauf in dieser
Konsolidierung. Synthetisch, kein Produktionscode.

- **72/72 pass, 0 fail** — in dieser Konsolidierung lokal erneut
  ausgeführt (`python3 -m unittest discover`, 72 Tests, OK). Die
  README dokumentiert die CCER-Suite mit 40/40; die Deck-Fit-Variante
  (`test_deckfit_variante.py`) bringt die übrigen 32. Beide Suiten
  zusammen: 72/72.
- Abgedeckt u. a.: Shrinkage 8/10 vs. 800/1000 (30,00 % vs. 77,14 %
  bei p0 = 20 %); B5 10/10 gibt keinen B3-Bonus; fehlende
  EDHREC-Zeile = unbekannt; neue Karte ohne Abzug; abweichender
  Nenner = unbekannt; doppelte Quelle nicht doppelt; unbekanntes
  Bracket = unbekannt; Playgroup 4P ≠ 8P; Pilot-Dominanz blockiert;
  CI über 0 ⇒ P gerichtet 0; Regelfehler ⇒ HOLD, kein G; Preis/
  Besitz/Simulation ändern G nicht; Commander-Wechsel isoliert;
  Infinite-Loop-Flag ohne Bonus; Max-Delta ±8 (erreicht ±7,98,
  strikt < 8, da |E| < 1); fehlende Evidenz ⇒ G = H mit Status
  unbekannt; H fehlt + Usage 100 % ⇒ kein G; Reproduzierbarkeit;
  Rundung/Tie-Cases. Deck-Fit-Seite u. a.: Schwellen 99/100 und
  199/200, Kontextfaktoren, Lineage-Dedup.
- Grenzen: Synthetische Tests beweisen, dass die Referenzformeln die
  verbotenen Fehler nicht machen. Sie beweisen nichts über echte
  Daten, Kalibrierung oder Gate-Erfüllung — dafür ist Phase B da,
  und die ist NOT_RUN.

---

## 7. Entscheidungsvorlage an Hans (verbindlich)

Voraussetzung (§1): Keine gültige Owner-Erlaubnis für einen separaten
Gesamtscore; Index-Integration bleibt verboten, solange Hans nichts
anderes entscheidet. Jede Option unten respektiert das Index-Verbot —
unterschieden wird nur, ob und wie ein separater Score entsteht.

### 7.1 Optionen und Folgen

**Option 1 — CCER V3 wie entworfen.**
Neues blindes H (Formel §2.2), Δ-Kappe ±8 (3/4/1), Mindest-n 30/300,
voller vorregistrierter Pilot mit Holdout (§2.5).
*Folgen:* Methodisch vollständig, aber externe Schicht großzügiger als
das Rauschgate 10; längster Weg bis zu irgendeinem verwendbaren Wert;
H-Koeffizientensumme 1,30 muss vorher entschieden werden. Pilotaufwand
je Commander: 24 + 48 + 120 + 120 + 60 Paare + Retests, Rater- und
Human-Holdout-Organisation. Risiko: G wird trotz Kennzeichnung wie ein
Index gelesen — Namensgebung, Anzeige-Trennung und Statusfelder wirken
dem entgegen, beseitigen es nicht.

**Option 2 — Deck Fit wie in PR #2325.**
H unverändert, Δ-Kappe ±4 (1,5/2,0/0,5), Mindest-n 100/200,
Kontextfaktoren, Lineage, sofort auf 7.978 Karten gerechnet (Δmax
< 0,85, Δ nie negativ, Kalibrierung NOT_ESTABLISHED).
*Folgen:* Schnell, konservativ, ehrlich gekennzeichnet — aber Δ sitzt
auf einem H mit NOT-PASSED-Gates (§3), ist als positive-only Bonus
asymmetrisch, lässt TAM B3 zu 83,7 % UNKNOWN (§4.4) und ist ohne
Holdout nicht falsifizierbar. Als provisorische Schicht tragbar; als
„V3“ wäre es eine Umbenennung ohne Verfahrenswechsel.

**Option 3 — Hybrid (Empfehlung, §7.2).**
Deck-Fit-Δ-Schicht (Kappe ±4, Gewichte 1,5/2,0/0,5, Mindest-n 100,
L95-U, Kontextfaktoren, Lineage-Vertrag, Half-up, Cast deskriptiv)
**unter V3-Governance** (Datenvertrag inkl. V-16…V-20, Statusmodell,
Pilotvertrag mit Gates, H-vs.-H+Δ-Vergleich nur im Holdout);
P-Bedingungen kombiniert (300/Arm + Konzentration bekannt + ≥ 20
Piloten / ≥ 25 Decks).
*Folgen:* Die besser begründeten Parameter und die stärkere
Validierung kommen zusammen; verworfen werden nur die ±8-Kappe und
Mindest-n 30. Aufwand = V3-Pilot, falls die H-Frage (§7.3a) auf „neu“
fällt; falls sie auf „Kontrolle“ fällt, bleibt alles provisorisch und
der Holdout prüft nur Δ, nicht H.

**Option 4 — Kein Gesamtscore.**
Kein G, kein Δ als Score. H (ggf. nur als Blindurteil erhoben) und
externe Evidenz allenfalls getrennt als Roh-Evidenz mit Status
angezeigt; oder V3 gar nicht weiterverfolgen und V2C als
provisorischen Stand belassen.
*Folgen:* Kein Pilot, kein neuer Score, kein Aufwand, keine Berührung
des Index-Verbots. Die Frage, ob externe Evidenz die Bewertung
verbessert, wird nicht beantwortet; die bekannten Grenzen des
provisorischen Stands (keine Blindheitstrennung, keine Gate-Prüfung,
keine Holdout-Evidenz, TAM-holistic formelidentisch, ICC NOT_RUN)
bleiben bestehen und müssen bei jeder Verwendung von V2C als solche
benannt werden.

### 7.2 Empfehlung

**Empfehlung: Option 3 — Hybrid unter V3-Governance**, mit der
H-Frage als getrennter Entscheidung (§7.3a):

1. Die ±4-Kappe ist die besser begründete Schranke (2·4 < Rauschgate
   10); Mindest-n 100, L95-U, Kontextfaktoren und Lineage-Vertrag sind
   die strengeren, expliziteren Bausteine. Sie zu verwerfen, nur weil
   sie aus der Deck-Fit-Linie stammen, wäre schlechter als sie unter
   V3-Governance zu frieren und zu prüfen.
2. Nur der V3-Pilot macht die zentrale Behauptung — externe Evidenz
   verbessert die Bewertung — fair prüfbar: blindes H, gekappte Terme,
   Vergleich nur im unberührten Holdout, Gates vorab fixiert. Schlägt
   der Pilot fehl, ist das ein sauberer Befund und G wird nicht
   verwendet.
3. Die Hybrid-Empfehlung setzt keine der beiden G-Lesarten voraus:
   Sie gilt für die Δ-Schicht unter V3-Governance unabhängig davon,
   ob Hans bei Entweder-oder (d) `G = H` (Status `unbekannt`) oder
   `g = null`/`MISSING` (V-09) festlegt — festgelegt werden muss es
   aber vor dem Freeze, weil Anzeige, Statusmodell und
   Holdout-Vergleich (H vs. H+Δ) davon abhängen.
4. Deck Fit darf als provisorische, klar gekennzeichnete Schicht
   weiterlaufen (PR #2325), ersetzt aber weder den V3-Pilot noch heilt
   es H. Vor jeder Verwendung der Chulane-Nenner 755/695 bzw. 213/199
   ist deren Herkunft gegen die Audit-Stände 763/697 bzw. 269/263 zu
   klären (§4.4).

### 7.3 Offene Entweder-oder (Owner-Festlegungen vor dem Freeze)

Diese fünf Fragen sind keine Rechenfragen; der Pilot kann sie nicht
für Hans entscheiden, weil sie festlegen, was überhaupt gemessen wird:

**(a) H neu erheben (V3) vs. bestehendes H als Kontrolle weiterführen
(Deck Fit).** Beides gleichzeitig geht nicht. Neu: Blind-Neuerhebung
mit neuer Formel (inkl. Entscheidung zur Koeffizientensumme 1,30/Clip)
und Pilot — methodisch sauber, voller Aufwand. Kontrolle: Δ auf dem
vorhandenen H, das dessen Gate-Defizite erbt (Einzelrater, ICC 0,751
NOT_RUN, kein Retest/Human-Holdout). Mittelweg nur zeitlich: Deck Fit
jetzt provisorisch, V3-H später; dann ist Δ auf dem neuen H neu zu
rechnen und der Holdout-Vergleich entscheidet.

**(b) U symmetrisch (V3) vs. positive-only (Deck Fit).**
Positive-only ist ein Bonus-System und verzerrt gegen Karten ohne
Evidenz (Δ nie negativ, §5). Symmetrisch braucht den
Nichtauswahl-Nachweis, den kategorie-gekappte EDHREC-Daten oft nicht
liefern — für TAM B3 liefert ihn nur Archidekt B3 (735 echte n = 0),
und genau diese Kohorte fällt unter Mindest-n 100 heraus (§4.4).
Entscheidbar ist auch „symmetrisch, aber negativ nur mit
nachgewiesenem Nenner“ (= V3-Regel); dann ist positive-only der
Sonderfall „Nachweis liegt nie vor“. Die Kombination Mindest-n 100 +
symmetrisches U muss Hans bewusst wählen oder verwerfen — sie macht
negatives U für TAM B3 praktisch unmöglich.

**(c) Tisch-Trennung (V3) vs. diskontierter Transfer (Deck Fit).**
Reinformen schließen sich aus. Trennung: H4–H8 getrennt, keine
Übertragung — ehrlich, aber 5× Erhebungsaufwand und viele
`unbekannt`-Zellen, zumal externe Evidenz heute gar keinen
Tischbezug trägt (§4.4). Transfer: B3-Kohorte mit 4–8P-Referenz,
4P-Evidenz per Kontextfaktor (0,25) abgewertet — pragmatisch, aber der
Faktor ist eine ungemessene Annahme über Transferstärke. Hybrid: H je
Tischgröße getrennt, externe Evidenz diskontiert — muss als bewusster
Kompromiss registriert werden.

**(d) G-Semantik: `G = clip(H + U + P + E)` mit `G = H` bei fehlender
Evidenz (Bericht/Methodenvertrag/Negativtests) vs. reiner Evidenzwert
mit `g = null`/`MISSING` ohne verwertbaren Kanal (Datenvertrag V-09,
§7.3; U/P/E-Semantik §13 Punkt 1 offen).** Erste Lesart: Jede Karte
mit H hat einen G-Wert, fehlende Evidenz ist nur ein Status — Risiko,
dass `G = H` wie ein evidenzgeprüfter Wert gelesen wird. Zweite
Lesart: G existiert nur mit Evidenz, „Blind only“ bleibt sichtbar
getrennt — dafür hat die Mehrheit der Karten (heute: P nirgends
scorefähig, §4.4) gar keinen G-Wert. Die Hybrid-Empfehlung (§7.2)
bezieht sich auf beide Lesarten gleichermaßen und entscheidet sie
nicht; ohne Festlegung vor dem Freeze sind Datenvertrag,
Statusmodell und Holdout-Vergleich nicht einfrierbar.

**(e) Bracket-Scope: Primärkohorte B3 (Deck Fit) vs. alle Brackets
als eigene Kontexte (CCER V3).** Deck Fit verengt auf eine
Primärkohorte (B3), Kohorten nie gepoolt, falsches Bracket ⇒ Faktor 0;
V3 bindet jeden Wert an seinen Kontext (Commander × Bracket × Tisch
× Strategie × Snapshot, B5 ≠ B3) und lässt jeden Bracket als eigenen
Kontext zu. Einig sind beide nur im Pooling-Verbot. Folgen: B3-only
ist sofort rechenbar, lässt aber z. B. Chulane B5 (EDHREC N = 232,
tragfähig) ungenutzt und TAM B5 (N = 10, leer) ohnehin außen vor;
alle Brackets als Kontexte vervielfacht Erhebung, Zellen und
`unbekannt`-Anteile. (Parameter 13 des Variantenvergleichs; in der
§5-Tabelle nicht als eigene Zeile geführt.)

Ergänzend zu entscheiden (aus Methoden-/Pilotvertrag, vor Freeze):
Rundungsvertrag im
Detail (Raster vs. Dezimalstellen, half-up); Profilgewichte w4…w8;
q-Staffel-Zuordnung, q_P/q_E; Rollenprioren p0; Gewichtsvarianten
Robustness/Synergy; Gate-Differenzdefinitionen; Poweranalyse;
Anzeige-/Namensgebung für G zur Abgrenzung vom Stärke-Index.

**Die Entscheidung bleibt bei Hans.** Ohne ausdrückliche Freigabe wird
nichts aktiviert, gemergt, ersetzt oder als Score angezeigt.

---

## 8. Nächster Schritt: Phase B nur nach Hans-Entscheid

1. **Hans entscheidet** Option 1–4 (§7.1) und die Entweder-oder
   (§7.3). Vorher läuft nichts: kein Pilot, keine Bewertung, kein G.
2. Bei Option 1 oder 3 (und bei Option 2, falls Δ je mehr als
   provisorisch werden soll): **Freeze vor der ersten Bewertung** —
   Stichprobenrahmen und -umfänge, Schichtung, Seed/Determinismus,
   Rating-Pakete und Blindheitsvertrag, Rater-Set (≥ 3, ≥ 2
   Modellfamilien, Human-Holdout), Auswerteskripte, Rundungsvertrag,
   Gates unverändert, Gewichtsvarianten, Mehrwert-Metrik für
   H vs. H+Δ im Holdout, Poweranalyse. Freeze-Protokoll mit Hashes
   (Pilotvertrag Anhang A). Offene Punkte des Pilotvertrags §14 und
   des Datenvertrags §13 sind vorher zu schließen, nicht nach
   Einsicht in Bewertungen.
3. Phase B läuft dann als vorregistrierter Pilot; nach jeder Phase ein
   ehrlicher Gate-Status-Report (PASS / FAIL / NOT_RUN / UNKNOWN je
   Gate, Zähler/Nenner). Ein verfehltes Gate wird als FAIL berichtet,
   nicht durch Schwellenänderung geheilt. Der H-vs.-H+Δ-Vergleich
   erfolgt genau einmal, im unberührten Holdout.
4. Erst auf Basis des Pilotberichts entscheidet Hans über Verwendung,
   Revision (neue Rubrikversion, neuer Pilot) oder Abbruch. Bis dahin
   existiert kein V3-/Hybrid-Wert mit Produktionsanspruch, und V2C
   bleibt, was es belegt ist: eine provisorische Korrekturschicht
   (§3.5).

Parallel und unabhängig vom Entscheid sinnvoll, aber hier nur als
offene Punkte benannt (nicht beauftragt): Herkunft der Nenner
755/695 und 213/199 klären; dateiweise Zählung Korpus-Karten ∩ V2C
für Chulane; datierter Playgroup-Capture als Karten-Datensatz, falls P
je scorefähig werden soll; Guides ins Quellenregister aufnehmen.

---

## Anhang: Herkunfts- und Unsicherheitsliste

**Nachgerechnet/verifiziert (Kern):** 7.978 = 1.649 + 6.329;
V2 7.971 + 7 HOLD; TAM holistic = H bei 1.647/1.647; Chulane 1.149
Abweichungen, MAD 0,963; Fatehold 65 (JSONL) vs. 70 (Bericht,
Basiswert); Bänder/Mittelwerte/Mediane §3.4; 0 Dubletten, 0
Raster-, 0 Delta-Fehler; 503 Korrekturen; V2C = Korrekturschicht
(Blob-SHAs); EDHREC TAM B3 769, Chulane B3 763/B4 697; Archidekt TAM
139 gültig/B3 61; Guides 301 Zeilen (299 = Freeze-Stand); TAM-Abdeckung
16,3 % (EDHREC B3) vs. 100 % bestimmbar mit Archidekt B3; Chulane
5,94 %; Negativtests 72/72 (lokal erneut ausgeführt).

**README-/Register-belegt (nicht dateiweise nachgezählt):**
Chulane-Korpus 10.551/10.150/401 und Archidekt B3 269/B4 263;
Theme-Tabellen 27.139 Zeilen/147 Kohorten; Atlas 724/861/69/1;
TopDeck Chulane 7 Listen.

**Angabe, unverifiziert (nicht als Zahl verwenden):** PR #2311
gemergt; Issues #2108/#2272 offen; Index-Regel-Wortlaut
`AGENTS.md` Z. 35–36 + E15/Q1 und E6→E15-Änderung (Entscheidungs-
voraussetzung §1.3, Wortlaut hier nicht geprüft); ICC 0,751267/
0,903739 (Rohdaten fehlen, NOT_RUN); Playgroup-Seitenzahlen 690/421
und 765/378; Chulane-Nenner 755/695 und 213/199; Atlas-Aufschlüsselung
724/860/70 (summiert sich auf 1.654, widerspricht 724/861/69/1);
283 Rundungs-Abweichungen; Manifest 49/50; CI-Farben PR #2324;
empirische 815/7.163-Überschneidung (nur arithmetisch exakt);
Spellbook→EDHREC-Richtung; exakter Moxfield/Archidekt-Split hinter
EDHREC.

**UNKNOWN (ehrlich offen):** P-Scorefähigkeit (heute 0 Karten,
nirgends); Tischbezug 6–8P in externer Evidenz; Korpus-/Theme-
Kartenabdeckung Chulane; E-Scorefähigkeit im strengen Sinn
(Unabhängigkeit/Begründung nicht kodiert, Obergrenzen TAM 45/B3 7);
finale U-Scorefähigkeit vor Freeze von q-Staffel/p0; Poweranalyse;
Identitätsgleichheit V2C = V2 für die TAM-Abdeckung (Annahme mit
Stütze).

*Ende des Phase-A-Berichts. Nächster Schritt ist Hans' Entscheidung
(§7) — nicht Phase B.*

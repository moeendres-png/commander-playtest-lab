# Rating-Pipeline-Readiness — CPL-CCER-V3-HYBRID (2026-12-12)

**Status: Pilot NOT_RUN, Produktion BLOCKED, Kalibrierung
NOT_ESTABLISHED, alle echten Gates NOT_RUN.** Diese Lane bereitet das
Karten-Rating vor; sie bewertet keine Karte, zieht keine echte
Stichprobe und erfindet kein Rating. Produktion erst nach bestandenen
Gates je Zelle + vollständigem Human-Holdout je Zelle + gesondertem
ausdrücklichem Hans-Go.

**Scope (Hans 2026-12-12):** Brackets **BR3/BR4/BR5** (BR5 wichtig,
eigene Zelle), Tischgrößen **5P/6P**, Commander TAM + Chulane =
**12 Kontexte**. **BR2 raus/depriorisiert** (`OUT_OF_PILOT_SCOPE`,
UNKNOWN, keine Zelle/kein Budget/kein Claim; BR1 nie Scope).
4P/7P/8P bleiben UNKNOWN. **Keine Poolung** über Bracket, Tischgröße,
Commander, Strategie oder Snapshot. UNKNOWN ≠ PASS, NOT_RUN ≠ PASS,
fehlend = `null`, nie `0`. **Keine Scorekorrekturen, keine
Gate-Senkung.**

Quellen: `../phase-b-b5-scope-amendment.md` (Scope, verbindlich, nicht
aktiviert), `../phase-b-pilot-vorbereitung-b345.md`,
`../phase-b-datenvertrag-final.md`, `../b2-validator/`,
`../b3-tooling/`, `../b4-harness/`.

## Dateien dieser Lane

| Datei | Inhalt |
|---|---|
| `README.md` | End-to-End-Ablauf (diese Datei) |
| `CHECKLISTE.md` | Checkliste mit Verantwortlichkeit + Blockern je Schritt |
| `dry_run_synthetic.py` | Deterministischer Trockenlauf Validator→Sampler→Harness, klar SYNTHETIC |
| `test_dry_run_synthetic.py` | 7 Tests zum Trockenlauf |
| `dry-run-output.json` | Ausgabe des Trockenlaufs mit primärem Bootstrap B=10.000 |

## End-to-End-Ablauf

### 0. Freeze-Merge (Voraussetzung für alles Weitere)

Scope-Amendment ist **nicht aktiviert**: Aktivierung nur eingearbeitet
in eine neue Hauptversion **v4.0.0** (Kontextänderung = neue
Hauptversion) nach Fresh-Eye-Review ohne offene P1 + Hans-Go.
Einzuarbeiten: 12 Kontext-IDs
`<commander>|BR<3|4|5>|<5|6>P|<strategy>@<version>`, Rahmen je Zelle,
Rubrikwortlaut 5P/BR4/BR5 (heute 6P/BR3-kalibriert), Strategie/Snapshot
je Zelle, protokollarische Entscheidung zum sitz-unbekannten U,
Design-Festlegung (Amendment §3 setzt Stufen 24/48/120/120, Paare 60,
Retest 12 — Design A; das ältere Design B aus Pilot-Final ist damit
erst nach v4-Merge abgelöst, nicht vorher still). CI grün auf dem
exakten Freeze-Head (quality + security + infrastructure, soweit für
den PR-Typ anwendbar). **Vorher: keine Ziehung, kein Urteil.**

Offene Hans-Entscheide vor Welle 0 (Amendment §5.4): (a) volle Matrix
BR3/BR4/BR5 × 5P/6P vs. engere Lesart; (b) Rahmen-Neubau je Bracket
(Default) vs. Karten-Wiederverwendung mit Kontaminationsdesign vs.
kleinerer Umfang mit Power-Verlust; (c) Reihenfolge/Budget der
Staffelung.

### 1. Welle 0 — Feasibility (keine Urteile)

Je Zelle: Rahmen bauen/zählen + Hash, Δ-Klassen-Aggregate
(bestimmbar/Δ≠0/POS/NEG), `effective_n`-Machbarkeit (U nur
`effective_n ≥ 100`; P ≥ 300 Spiele/Arm; Q ≥ 2 unabhängige
quellenexakte Quellen), Strategie/Snapshot benennen, Power-Simulation
mit zelleneigener Δ-Verteilung (bisher NOT_RUN). Ergebnis je Zelle:
ziehbar / HOLD / UNKNOWN mit Grund.

Bekannte Ausgangslage (belegt, nicht geschönt): TAM BR5 evidenzleer
(EDHREC N=10, Archidekt N=3, 45 BR5-Karten außerhalb des
BR3-Kandidatenpools 1.649); Chulane BR5 roh EDHREC 232/Archidekt 46,
aber `effective_n`/Join/Provenienz offen; **keine U-Kohorte trägt eine
Tischgröße** → 5P-Δ und sitz-unbekanntes 6P-Δ heute UNKNOWN, kein
Transfer, kein Diskont im Primärmodell. Rahmen-Arithmetik: 1.872
disjunkte Items/Commander für 12 Kontexte = 113,5 % der
TAM-Bezugsmenge 1.649 — mit aktuellem Rahmen + Disjunktheit
**arithmetisch unerfüllbar**; Δ≠0-Holdout-Bedarf 288/Commander vs.
bekannte TAM-BR3-Δ≠0-Population 115. Quoten werden nicht gesenkt, um
es passend zu machen. Urteile gesamt volle Matrix: 15.984 (davon Human
4.320, plus Adjudikation UNKNOWN); Zeit/Kosten UNKNOWN.

### 2. Rahmen je Bracket

Jede Zelle eigener, datierter Rahmen mit Herkunft + Hash. TAM 1.649
und Chulane 6.329 sind BR3-Bezugsmengen, **keine** BR4-/BR5-Universen.
BR2-Evidenz füllt nichts. Gemeinsamer Ziehungsplan aller 12 Kontexte
**vor** dem ersten Urteil (Oracle-IDs global disjunkt über Stufen,
Zellen, Commander; wer zuerst nur BR3×6P zieht, verbrennt Karten für
die übrigen Zellen). Ausführung danach gestaffelt möglich, Claim nicht.

### 3. Ziehung + Blindheit

Deterministische Hash-Rang-Ziehung (HMAC-SHA256, Custodian-Geheimnis
≥16 Byte, nur Commitments im Protokoll), stratifiziert
Rolle/Flags/Δ-Klasse, Holdout-Δ-Quoten je Zelle exakt
UNKNOWN 30 / ZERO 42 / POS 24 / NEG 24 (=120); unerfüllbare Quote =
HOLD/UNKNOWN, keine Auffüllung aus anderer Klasse. Reihenfolge
Holdout→Kalibrierung→Methode→Regel, Ersatzlisten je Zelle (Ersatz nur
vor erster Bewertung, gleiche Zelle, Grundcode; Kalibrierungs-Ersatz
verboten), Reproduktionsprüfung (bitidentischer Ergebnis-Hash), kein
Seed-Shopping.

**Tooling-Lücke (heute):** Sampler erzwingt hart BR3 × 6P — BR4, BR5,
5P und BR2 enden in `HoldError` (Trockenlauf `scope_probe` belegt es).
Anpassung auf 12 Kontexte + BR2-Ausschluss + synthetische
Known-Positive-Tests je neuer Zelle ist Voraussetzung, kein
Workaround durch Poolung.

Blindheit: Rater sehen nur Commander, Kontext, Regelfakten,
Rubrik+Anker, Formular (K1/K2/K4 0–100, K3 −40…+40, holistisch 0–100,
Begründung, `null`+Grundcode). Niemals Usage/Preise/Besitz/Altwerte/
Δ-Wert oder -Klasse/Guides/Simulation/fremde Urteile/Schicht-/Stufen-/
Gate-Details. Erzwingung: Paket-Allowlist + Deny-Scan, pseudonyme
`item_id`s, Begründungsprüfung (Verweis auf Verbotenes =
Blindheitsvorfall/HOLD), ein Item/Sitzung, kein Retrieval.
Restleckage Kartenname/Trainingswissen ehrlich berichten. Verwahrung
≠ Analyse; Holdout versiegelt, Access-Log hash-verkettet,
Zustandsautomat bis einmaliger Entblindung.

### 4. Blindurteile (Wellen, je Zelle getrennt)

Regel 24 (Stopp-Gate G6: 0 materielle Regel-Falschaussagen; FAIL →
frische Items, verbrannte nie wieder) → Methode 48 → Kalibrierung 120
→ Retest exakt 12 (≥24 h Abstand, neue IDs/Reihenfolge) + Paare 60
(Partition des Holdouts, getrennte Sitzung, A/B randomisiert, Tie nie
halber Treffer). Rater: ≥3 Modell-Rater, ≥2 Familien, Versionen/
Prompt-Hash eingefroren. >5 % fehlende holistische Urteile = HOLD,
keine Imputation. H/Δ/G getrennt: ohne beitragenden Kanal
`Δ=null, G=null, BLIND_ONLY` (nie G=H); `CENSORED_ZERO` erzeugt allein
kein Δ/G.

### 5. Human-Holdout (versiegelt, je Zelle)

2 Experten + 1 Adjudicator je Zelle, blind, vollständig (120 Karten +
60 Paare als Teilmenge); fehlend ⇒ Zelle UNKNOWN, keine Imputation,
kein Modell-Ersatz. Holdout wird genau einmal entblindet; bei
Blindpilot-FAIL: versiegelt lassen vs. diagnostisch
entblinden+verbrauchen — Wahl vor Freeze (Empfehlung: versiegelt
lassen). HOLD/Abbruch bei Blindheitsbruch, berührtem Holdout,
Hash-Abweichung, nicht reproduzierbarer Ziehung, lückenhafter
Provenienz, Modellwechsel ohne Amendment, Kontext-Mismatch, offener
Regel-Adjudikation. Kein stiller Neustart.

### 6. Gates (je Zelle, unveränderte Schwellen)

| Gate | Schwelle |
|---|---|
| G1 ICC(2,1) holistisch, Kalibrierung | ≥ 0,80 |
| G2 Median paarweiser absoluter Differenzen | ≤ 10 |
| G3 Anteil Differenzen ≥ 15 | ≤ 20 % |
| G4/G5 Retest-Median / Retests ≤ 10 | ≤ 5 / ≥ 10/12 je Rater |
| G6 materielle Regel-Falschaussagen | 0 (offen = UNKNOWN, blockiert PASS) |
| G7 Rater-Triaden-Vollständigkeit Methode | ≥ 44/48 |
| MAE-Primärvergleich (einmalig, versiegelter Holdout) | M ≥ 1,0 **und** untere 95-%-Bootstrap-Grenze > 0; Floor n_c ≥ 72 und Δ≠0 ≥ 36, sonst UNKNOWN |

Bootstrap: Resampling-Einheit Item in der Zelle, B=10.000 primär, Seed
aus `contract_hash ‖ context_id ‖ analysis_id ‖ B`, jede Zelle eigener
Strom. Power ehrlich: bei wahrem μ=1,0 ≈50 % bei jedem n; Plan-Szenario
μ=1,25/σ=3/n_eff=90 → ≈0,79 je Zelle, alle 12 Kontexte ≈0,06. Preis
breiter Claims, kein Grund zur Senkung.

Claim-Ebenen: Zellen-Claim nur bei eigenem vollständigem PASS;
Bracket-/Tischgrößen-/Pilot-Scope-Claim nur, wenn **alle** zugehörigen
Zellen bestanden haben. Alle 12 Kontexte in einer Statustabelle
(PASS/FAIL/UNKNOWN/NOT_RUN je Gate mit Zähler/Nenner); gepoolte Werte
nur deskriptiv etikettiert, heilen kein FAIL/UNKNOWN.

**Harness-Lücken (heute):** Paar-Gates und G6 nicht gebaut
(NOT_BUILT/UNKNOWN im Trockenlauf), E7-±20-%-Gewichtssensitivität und
Paar-Konkordanz offen, BH-Familie offen, Median-Differenz-Definition
(B1 G2 vs. Pilot-Final) vor Freeze zu klären. Validator-Lücken:
Config-Form flach vs. verschachteltes Freeze-JSON §10.5 (Hash nicht
vergleichbar), Transfer-Sensitivität nicht implementiert (solche Läufe
nicht als `-TRANSFER-SENS` berichten), B1↔B2-Reconciliation offen.

### 7. Produktion (erst nach Gates + Hans-Go)

Auch bei 12/12 PASS bleibt Produktion BLOCKED bis zur gesonderten
ausdrücklichen Hans-Freigabe. Applied Run nur mit Generator, Eingaben,
Hashes, Freeze-/Config-Version (reproduzierbar, eine reine
Δ-Funktion); kein Eingang in einen Stärke-Index ohne eigenen
Entscheid; H/Δ/G getrennt anzeigen, `BLIND_ONLY` ehrlich statt G=H.

## Trockenlauf (SYNTHETIC, 2026-12-12 ausgeführt)

`dry_run_synthetic.py` verkettet die echten Module: Validator
klassifiziert 1.600 synthetische Records (Δ-Klassen POS 320 / NEG 320 /
ZERO 560 / UNKNOWN 400, BLIND_ONLY-Anteil 0,25) → Sampler zieht aus
diesem Rahmen 2 Kontexte BR3×6P à 24/48/120/120 + 60 Paare + 12 Retest
(624 gezogene, 624 distinkte Oracle-IDs, Ergebnis-Hash
`52d71ff5…`, Blindpaket-Allowlist PASS) → Harness wertet synthetische
Urteile auf den gezogenen IDs aus (B=10.000, primär): ICC 0,9961 PASS,
G2/G3 PASS (0/360 ≥15), G7 48/48, Retest 12/12 — **aber MAE UNKNOWN**
(n_c=90 ≥ 72, Δ≠0=48 ≥ 36, mean|Δ_eff|=0,1333 < Floor 1,0; Floor
nicht gesenkt). Paar-Gate/G6: NOT_BUILT/UNKNOWN. Scope-Probe:
BR4/BR5/5P/BR2 = HOLD im Sampler; ein BR5×5P-Record evaluiert im
Validator (Δ=0,25), begründet aber keine Ziehung und keinen Claim.
Zwei Läufe byte-identisch (Test). Diese Zahlen belegen nur die
Verkettung, nie echte Daten oder Bereitschaft der neuen Zellen.

Bestandssuiten frisch ausgeführt 2026-12-12: `b2-validator` 53/53,
`b3-tooling` 60/60, `b4-harness` 83/83, Trockenlauf-Tests 7/7 — alle
synthetisch.

```bash
cd rating-readiness-2026-12-12
python3 dry_run_synthetic.py            # B=10.000, JSON auf stdout
python3 -m unittest test_dry_run_synthetic -v
```

# Blind-Rating — Provenienz, Methode, Reproduzierbarkeit

| | |
|---|---|
| Gegenstand | Blind-Rating im Rahmen `CPL-CCER-V3-HYBRID` (Commander-Kartenrating, TAM + Chulane) |
| Stand | 2026-12-12 (Doku erstellt 2026-12-12, ~21:51 CET) |
| Arbeitsverzeichnis | `~/workspace/cpl-ccer-v3/`; diese Doku: `blind-rating-2026-12-12/` |
| Status | **Pilot NOT_RUN, Produktion BLOCKED, Kalibrierung NOT_ESTABLISHED, alle echten Gates NOT_RUN** |
| Grundsatz | **UNKNOWN ≠ PASS, NOT_RUN ≠ PASS, fehlend = `null`, nie `0`.** Keine Scorekorrekturen, keine Gate-Senkung, keine Poolung über Zellen. |

Zweck: Eine dritte Person soll allein aus diesem Dokument plus den
genannten Dateien prüfen können, (1) welche Quellen in welcher
Version verwendet wurden, (2) nach welcher Methode bewertet wird,
(3) dass die Blindheit gegenüber den Lead-Werten gewahrt blieb, und
(4) wie Ziehung, Validierung und Auswertung reproduziert werden.

---

## 1. Quellen mit Hash und Datum

Alle Hashes sind SHA-256 über die Datei auf Platte, erhoben
2026-12-12. Maschinell prüfbar über `quellen-sha256.txt` +
`verify_hashes.py` in diesem Verzeichnis (Pfade relativ zu
`~/workspace/cpl-ccer-v3/`). Weicht ein Hash ab, ist die Quelle
seit dem Doku-Zeitpunkt verändert — dann gilt nicht mehr diese
Doku, sondern eine neue Version ist zu erstellen (keine stillen
Edits, vgl. Freeze v3 §2).

### 1.1 Vertrag / Methode (maßgeblich)

| Datei | SHA-256 | Stand |
|---|---|---|
| `phase-b-b1-methodenfreeze-v3.md` | `a4da36f16b53058f2c6e7a4bd2f15b14c6aeebf9f613dd0920e1a82c16ed60b7` | 2026-12-12 |
| `phase-b-b5-scope-amendment.md` | `f3524f96fbde8761b17a53fec60b6ff1cca2e1161542a817ed03f501195aa527` | 2026-12-12 |
| `phase-b-datenvertrag-final.md` | `064c543d9f29594f37985298f235049a59b0b5267adbe9348179ebf6e0ef3297` | 2026-12-12 |
| `phase-b-pilot-final.md` | `0087502e4dce2e27b4bc7ee3af16c9362d30ad4c39259f702f0f172d7e1d812c` | 2026-12-12 |
| `phase-b-b3-zeichnung-blindheit-v2.md` | `10ec258a41caa60e0b77fbe9336f014630f95afe108683546f37c824f5969ebf` | 2026-12-12 |
| `phase-b-b4-statistik.md` | `7b5f58d2a9713b2ba2026b4966c172b97b226f647cdcef4811aefcdcf270f753` | 2026-12-12 |
| `phase-b-b1-methodenfreeze-v4-amendment-entwurf.md` | `45685faa8caf5e578d4ae4f21dad8dfba873a9cacd0862af0255033b3f32d421` | Entwurf, **nicht aktiviert** |
| `rating-readiness-2026-12-12/README.md` | `f1af910483dfb16c26e9f7bffc3959248d281abbfaec98fcf5ea830c85ff1e34` | 2026-12-12 |
| `rating-readiness-2026-12-12/CHECKLISTE.md` | `8d607320c62c148ed93aee05faf3ba28192f03717c918a8445880b5ac2008273` | 2026-12-12 |

Source-Lock laut Freeze v3 (Kopf): Main
`7e24e108254569dded323a5cbea520610f893d23`, #2325-Head
`6f4030ab60c5982338c9137771fe2a9683eb64d0`, #2330-Head
`d77e68537a91d47fa8fc46c7099790a9e2dce4fa`; Adjudikation
#2330-Kommentar `7658465809` (2026-12-12 19:36:46 UTC).
Vorgänger-Hashes (in Freeze v3 zitiert): v2
`94ccd83656cbcc8a148c92d55da1cf651d0eb316a033e5ee583a60e07cc1c5e4`,
v1 `bd15eaec9bf173fafd336d731cd8e4879260149a621f74f1ec5ced373d3e8904`.

### 1.2 Code (Validator, Sampler, Harness)

| Datei | SHA-256 |
|---|---|
| `b2-validator/ccer_validator.py` | `b70923b7074ae688d54aec2b0820435ae7bb6aed0d3ce59419c184b7c7b82e28` |
| `b2-validator/test_ccer_validator.py` | `55804f3647022a274554a5fa648ce002b371445b7f0402a737ee271ff29b3cbf` |
| `b3-tooling/sampler.py` | `20d8c94a8c95190115cdcb5459f1a1006f6453060bcd04675cef9bdc1230deae` |
| `b3-tooling/power.py` | `d008eb3efa4e73de315b293c90c7ac20cff2cb9b3b658ebadf1823b13e500603` |
| `b3-tooling/test_b3_tooling.py` | `a72cb1602eabe886ecaca5c509378ae2c99eff28e37371df67d3795e51beaa00` |
| `b4-harness/harness.py` | `931217d3043c9429e921e9a3b572eb52b39b6fdab8d1121923c9468def5be880` |
| `b4-harness/run_synthetic.py` | `dd9aa6a75a0be2a604165b6f2cd6656f4b1682ef479d4760cdf396a338cf754b` |
| `b4-harness/test_harness.py` | `7c9f0432f44735696224c4032d5d9f71ec08635369bb5291ce14014ad352369b` |
| `rating-readiness-2026-12-12/dry_run_synthetic.py` | `b632ecf25c6dc93048e670dd00f7437c716c0670b1d0429f31c13b2f880e100a` |
| `rating-readiness-2026-12-12/dry-run-output.json` | `4de49757bebeaf2b9ef3c663f316c0ba79ef1d7cf91a9128b280aff6df8433e2` |

### 1.3 Daten-Manifeste (Kontrolldaten, keine Lead-Werte)

| Datei | SHA-256 |
|---|---|
| `data/main/SHA256SUMS` | `e3be39f2e301a3b010ef696544c8308ceb73e83cf146fe4ce05c89d1d073f97e` |
| `data/main/manifest.json` | `fd0b7585285e0f7dab8ffe2694c40ebaab83a81ef9c13f18e3b9c355cc024f39` |
| `data/main/summary.json` | `69f0bd601b3db9ac40295d5b18cfff9c3036e0056e31ca82a436586e58b2fe83` |
| `data/pr2324/manifest-v2c.json` | `d0dfb467faf6f10ac8bf281f81cf83e8bf4694851484009677464f0784fa2da7` |
| `data/pr2324/summary-v2c.json` | `6405eac325240b2d229d14004ab16e733e8013b6dca134a54fa15eb7360bd3c6` |

`data/main/SHA256SUMS` enthält seinerseits die Hashes der
V2-Kontrolldateien (`chulane-provisional-v2.part00–03.jsonl`,
`tam-provisional-v2.jsonl`, `pilot-metrics.json`, `summary.json`,
`manifest.json`, `README.md`) — V2/V2c ist nur Kontrolle, kein
H-Ersatz und wird nie mit H gemittelt (Freeze v3 §1.1).

---

## 2. Freeze v3 — was gilt, was nicht

- **Vertrag:** `CPL-CCER-V3-HYBRID`, Methodenfreeze-Version
  **3.0.0** (`phase-b-b1-methodenfreeze-v3.md`), Stand 2026-12-12.
- **Status ehrlich:** Freeze-**Kandidat, nicht aktiviert**. Pilot
  `NOT_RUN`, Produktion `BLOCKED`, Kalibrierung
  `NOT_ESTABLISHED`, Gate `NOT PASSED / NOT_RUN`. Kein Merge ohne
  Fresh-Eye-Review + grüne Gates am exakten Head.
- **Ebenen:** Regelfakten → Blindurteil H → externe Evidenz
  (U/P/Q) → Δ → G. H, Δ, G stehen getrennt; **kein Eingang in den
  Stärke-Index, kein separater Gesamtscore in Produktion** (E15,
  Freeze v3 §1.2). Simulation, Preis, Besitz, Favoriten: 0
  Scoregewicht, kein Eingabefeld.
- **Formeln:** Δ = clip(−4, +4, 1,5·U + 2,0·P + 0,5·Q), nur
  beitragende Kanäle, keine Umverteilung, keine Zwischenrundung.
  Kein beitragender Kanal ⇒ `delta=null`, `g=null`,
  `g_status=BLIND_ONLY` (nie G=H). H = Median der raterweisen
  `H_r` aus **exakt 3 Modell-Ratern**, dann 5er-Raster.
  `CENSORED_ZERO` ist nie `CONTRIBUTING` und wird nie als 0
  eingesetzt.
- **Versionierung:** Nach Freeze unveränderlich; jede
  Parameteränderung (Formeln, Gewichte, Kappen, Schwellen,
  Mindest-n, Prioren, Skalen, Gates …) erzwingt eine neue
  Hauptversion als neue Datei mit Änderungsliste. Vorversionen
  bleiben zitierbar und werden nicht umgerechnet.
- **Aktivierung des Scope-Amendments** (BR3/BR4/BR5 × 5P/6P, §3)
  nur eingearbeitet in eine neue Hauptversion **v4.0.0** nach
  Fresh-Eye-Review ohne offene P1 + Hans-Go
  (`rating-readiness-2026-12-12/README.md` §0). Der vorhandene
  v4-Amendment-Entwurf ist **nicht** aktiviert. **Vorher: keine
  echte Ziehung, kein echtes Urteil** im erweiterten Scope.

---

## 3. Scope: BR3 / BR4 / BR5

Notation bindend (B5-Amendment): `BR2`–`BR5` = Bracket 2–5;
„BR5" ist nicht „5P" (Tischgröße). Eine Zelle ist erst durch
beide Angaben bestimmt.

- **In Scope (Hans 2026-12-12):** Brackets **BR3, BR4, BR5** ×
  Tischgrößen **5P, 6P** × Commander **TAM + Chulane** =
  **12 Kontexte/Zellen**. BR5 ist ausdrücklich wichtig und eigene
  Zelle; 5P ist ausdrücklich Scope. Beide Achsen unabhängig
  (BR5 auch bei 6P, 5P auch bei BR3/BR4).
- **Aus Scope:** BR2 (depriorisiert, `OUT_OF_PILOT_SCOPE`, UNKNOWN,
  keine Zelle/kein Budget/kein Claim), BR1 (nie Scope).
  4P/7P/8P bleiben UNKNOWN bis eigenes Design.
- **Keine Poolung** über Bracket, Tischgröße, Commander,
  Strategie oder Snapshot. Gepoolte Werte nur deskriptiv,
  etikettiert, heilen kein FAIL/UNKNOWN.
- **Design je Zelle** (B5-Amendment §3, Schwellen unverändert):
  Regel 24, Methode 48, Kalibrierung 120, Holdout 120
  (versiegelt), Paare 60 (Partition des Holdouts), Retest exakt
  12. Holdout-Δ-Quoten: `DELTA_UNKNOWN` 30, `DELTA_ZERO` 42,
  `DELTA_POS` 24, `DELTA_NEG` 24 (Summe 120); unerfüllbare Quote
  = HOLD/UNKNOWN, keine Auffüllung aus anderer Klasse.
- **Evidenzlage ehrlich** (B5-Amendment §2): TAM-Pool (1.649) ist
  BR3-zentriert; TAM BR5 ist im scorefähigen Sinn evidenzleer
  (EDHREC N=10; 45 BR5-Karten außerhalb des Pools) ⇒ TAM-BR5-Δ
  ist heute **UNKNOWN**, ein BR5-Rahmen muss neu gebaut werden.
  Chulane-Bezugsmenge 6.329 V2C-Karten (BR3-Modell), BR5 roh über
  den Schwellen, aber nicht automatisch scorefähig. Keine
  Heilung durch Nachbarzellen.
- **Claim-Ebenen:** Zellen-Claim nur bei bestandener Zelle;
  Bracket-Claim nur bei allen Zellen des Brackets; Tischgrößen-
  Claim nur bei allen BR3/BR4/BR5-Zellen dieser Größe;
  Pilot-Scope-Claim nur bei allen 12 Kontexten. Alle 12 Kontexte
  werden in einer Statustabelle berichtet (PASS/FAIL/UNKNOWN/
  NOT_RUN je Gate mit Zähler/Nenner).

---

## 4. Blind-Protokoll (inkl. Lead #2335 versiegelt)

### 4.1 Was Blindrater sehen / nie sehen

Blindrater sehen nur Regelfakten im eingefrorenen Kontext
(Commander, Karte, Bracket, Strategie, Tischgröße) plus
Rubrik/Anker. **Niemals:** Usage, Preise, Besitz,
Altbewertungen (inkl. V2/V2c), Guides, Δ-Werte/-Status/-Klasse,
Simulationsergebnisse, fremde Bewertungen, Stichprobenzugehörigkeit
(Freeze v3 §1.1). Das holistische Urteil wird in separater
Sitzung **vor** den Komponenten erhoben. Ein Blindheitsbruch
invalidiert das betroffene Urteil für H und alle Gates und ist
ein HOLD-Ereignis (Freeze v3 §8.5).

### 4.2 Lead #2335 — Versiegelung

- Die Lead-Bewertung **#2335 bleibt versiegelt**, bis die eigene
  Bewertung vollständig fertig, abgelegt und per Hash/Zeitstempel
  fixiert ist. Erst danach darf entsiegelt und verglichen werden.
- **Diese Dokumentations-Lane hat #2335 nicht geöffnet:** kein
  GitHub-Read, kein Kopieren von Lead-Werten in diese Doku oder
  sonstige Dateien. In dieser Doku stehen daher **keine**
  Lead-Werte.
- Jede Lane, die eigene Urteile erhebt, protokolliert vor
  Arbeitsbeginn: Zeitpunkt, dass #2335 nicht gelesen wurde, und
  nach Abschluss: Ablagepfad + SHA-256 der eigenen Bewertung +
  Zeitpunkt der Fixierung. Erst mit diesem Eintrag ist die
  Entsiegelung zulässig.
- Wird #2335 (oder ein anderer fremder Bewertungssatz) vor
  Fixierung der eigenen Bewertung gelesen, ist das ein
  Blindheitsbruch: betroffene Urteile ungültig, HOLD, im Bericht
  offen ausgewiesen — nicht still weiterbewerten.
- Vergleich nach Entsiegelung ist deskriptiv; er ändert keine
  eigenen Urteile nachträglich. Abweichungen werden berichtet,
  nicht wegkorrigiert (keine Scorekorrekturen).

### 4.3 Ziehung / Pakete / Access-Log

Spezifikation: `phase-b-b3-zeichnung-blindheit-v2.md` (§5 Seed/
Hash-Rang/Ersatzlisten, §6 Blindheit Pakete/Sitzungen/Prüfung,
§7 Versiegelung/Access-Log/Zustandsautomat, §8 HOLD fail-closed,
§9 Freeze-Checkliste). Umsetzung: `b3-tooling/sampler.py`
(Paket-Allowlist + Deny-Scan, pseudonyme `item_id`s,
hash-verkettetes Access-Log mit Head-Hash-Pin, Zustandsautomat:
HOLD-Ausgang nur zurück in den Herkunftszustand oder ABORT, nie
UNBLINDED/HOLDOUT_EVAL).

---

## 5. Rohdaten-Pfade

Alle Pfade relativ zu `~/workspace/cpl-ccer-v3/`. Zum
Doku-Zeitpunkt existiert **kein** echter Blind-Urteilssatz; echte
Ziehung/Urteile sind `NOT_RUN`.

| Pfad | Inhalt | Rolle |
|---|---|---|
| `blind-rating-2026-12-12/` | Diese Doku; `chulane/` Ablage eigene Bewertung (leer am 2026-12-12) | Blind-Rating-Artefakte |
| `data/main/` | V2-Kontrolldaten + `SHA256SUMS`, `manifest.json`, `summary.json`, `pilot-metrics.json` | Nur Kontrolle, kein H-Ersatz |
| `data/pr2324/` | V2c-4to8p-Kontrolldaten, `manifest-v2c.json`, `summary-v2c.json`, Report + Build/Validate-Skripte | Nur Kontrolle |
| `raw/` | Rohe Fetch-Antworten (Audit-/Main-/PR2324-JSON), Stand 2026-12-12 | Provenienz der Kontrolldaten |
| `audit-unwrapped/` | Entpackte Audit-Quellen (TAM Archidekt/EDHREC/Playgroup/Guides u. a.) | Quellen-Audit Phase A |
| `rating-readiness-2026-12-12/` | Readiness-README, Checkliste, synthetischer Trockenlauf + Output | Vorbereitung, SYNTHETIC |
| `b2-validator/`, `b3-tooling/`, `b4-harness/` | Validator / Sampler+Power / Auswertungs-Harness + Tests | Code (§6, §7) |
| `freeze-pr-staging*/` | Freeze-PR-Staging (Kopien der Freeze-Dateien) | Staging, nicht maßgeblich — maßgeblich sind die Dateien in §1 |

Regeln: Rohdaten werden nicht editiert; Korrekturen nur als neue
Datei/Version mit Begründung. Sammlungs-/Collection-Daten sind
nicht Teil dieser Doku und werden hier nicht zitiert.

Parallel zu dieser Doku sind im selben Verzeichnis weitere
Lane-Artefakte entstanden (nur Name + Hash, Inhalte von dieser
Lane nicht geöffnet — insbesondere `compare_lead.py` nicht, um
die Versiegelung §4.2 nicht zu berühren; Stand 2026-12-12
~21:52 CET, können sich noch ändern):

| Datei | SHA-256 |
|---|---|
| `blind_rating_validator.py` | `2a7cbae2f346ef6503f16e00e28c391b9b90fb29e563fbf823a991a1cf7a5786` |
| `compare_lead.py` | `84a9019f6875df1b3446d197c43e2a2f6d4c3c86d26c2ebdd479161ada19c11d` |
| `harness_check.py` | `a76a86b32666059c4ab4d7c90e5a0b0491554bf0058ccb7f65f1be3d7350b7a2` |
| `schema.json` | `55cf01e915741b36a050afe15d9448d358d613a55401c8e018ac70f535b85dce` |
| `test_blind_rating.py` | `29b2a997fa2ac8e607972acbb21465de25b04dcf1b946d5260521c6118de6fef` |

Außerdem existiert `tam/work/` (parallel angelegt). Wer diese
Artefakte gegenprüft, hasht sie erneut und vergleicht; Abweichung
= neuer Stand, keine stillschweigende Übernahme.

---

## 6. Skripte und Seeds (Reproduktion)

Umgebung: Python ≥ 3.12 (hier 3.12.3), nur Standardbibliothek
(Validator, Sampler, Harness). Keine Uhr, kein Zufall außerhalb
der unten genannten Seed-Ableitungen.

### 6.1 Validator (B2)

```bash
cd ~/workspace/cpl-ccer-v3/b2-validator
python3 -m unittest -v        # 53 Tests (Stand 2026-12-12, alle grün laut README)
```

`ccer_validator.evaluate(record, config, manifest) -> dict` ist
eine reine Funktion: kein I/O, keine Uhr, kein Zufall, keine
Eingabe-Mutation. Ergebnis trägt `freeze_id`, `config_hash`,
`manifest_hash`, `input_hash` (kanonisches JSON,
reihenfolgeinvariant). Unter der Primär-ID
`CPL-CCER-V3-HYBRID/3.0.0` sind alle Parameter exakt gepinnt;
jeder Override ist ein `ValidationError` — Parameterwechsel
brauchen eine eigene `freeze_id` (Sensitivität). Ehrlich offen
laut `b2-validator/README.md`: Fail-before auf #2325-Head
`NOT_RUN`, kein Applied Run/Generator, Schema-Divergenz
(flache Config vs. verschachteltes Freeze-JSON §10.5) und
Transfer-Sensitivität nicht implementiert — solche Läufe dürfen
nicht als Transfer-Sensitivität berichtet werden.

### 6.2 Sampler (B3) und Custodian-Seed

```bash
cd ~/workspace/cpl-ccer-v3/b3-tooling
python3 -m unittest test_b3_tooling -v   # 60 Tests, synthetisch
python3 sampler.py synthetic             # synthetischer Testlauf (SYN-IDs)
python3 power.py                         # Power-Tabellen als JSON
# Echte Ziehung erst nach Freeze + Design-Entscheidung:
python3 sampler.py draw --frame frame.json --config config.json \
    --seed-file custodian-secret.txt --out sealed-draw.json
```

- Deterministische HMAC-SHA256-Hash-Rang-Ziehung; Stufen-Seeds
  werden aus dem Custodian-Geheimnis abgeleitet. **Commitments
  sind öffentlich** (`seed_commitments`: SHA-256 je
  `context|stage`), **Seeds bleiben bei der Verwahrung** und
  werden nie ausgegeben. Kein Seed-Wechsel, kein stilles
  Auffüllen von Quoten; Ersatz nur nach den protokollierten
  Regeln, sonst HOLD unmutiert.
- Synthetischer Default-Seed (kein Geheimnis):
  `synthetic-test-seed-not-a-secret` (CLI), Tests:
  `synthetic-test-seed-0123456789`.
- Rahmen-JSON-Allowlist und Config-Umfänge (24/48/120/120, 60
  Paare, Retest ≥ 12) werden hart geprüft; alles andere ist HOLD.
  Hinweis: Das Tooling ist auf 6P/BR3-Design gebaut; die
  12-Kontexte-Erweiterung ist Checklisten-Punkt
  (`rating-readiness-2026-12-12/CHECKLISTE.md` C), nicht still
  angenommen.

### 6.3 Auswertungs-Harness (B4) und Bootstrap-Seed

```bash
cd ~/workspace/cpl-ccer-v3/b4-harness
python3 -m unittest discover   # 83 Tests, synthetisch
python3 run_synthetic.py       # Demo-Lauf, B=10.000, byte-identisch reproduzierbar
```

- Bootstrap primär **B = 10.000**, Resampling-Einheit Karte/Item
  innerhalb der Zelle, Perzentil-KI 95 % (lineare Interpolation,
  R-Typ 7). Seed-Ableitung ohne Seed-Shopping:
  `seed = uint64_le(SHA256(contract_hash ‖ 0x00 ‖ context_id ‖
  0x00 ‖ analysis_id ‖ … ‖ B)[0:8])` (Details:
  `harness.seed_material`/`derive_seed`, B4-Statistik §1.3);
  eigener PCG64 (State/Inc per SHA256 aus dem Seed-Material —
  **nicht** NumPy-SeedSequence; Abweichung in
  `b4-harness/README.md` offengelegt). Jede Zelle eigener Strom.
- Alle Harness-Zahlen bis heute sind synthetisch und belegen nur
  die Rechnung, nie echte Eingaben. Bindende Power-Simulation
  (B4-Statistik §5.3): `NOT_RUN`/`UNKNOWN`.

### 6.4 Trockenlauf (Readiness)

```bash
cd ~/workspace/cpl-ccer-v3/rating-readiness-2026-12-12
python3 dry_run_synthetic.py   # Validator→Sampler→Harness, SYNTHETIC
python3 -m unittest test_dry_run_synthetic -v   # 7 Tests
```

Fester synthetischer Seed `synthetic-readiness-seed-not-a-secret`
(kein Geheimnis), keine Uhr; zwei Läufe byte-identisch.
`dry-run-output.json` (Hash in §1.2) ist die Referenz-Ausgabe mit
B=10.000. G6 ist dort ehrlich `NOT_BUILT/UNKNOWN`.

### 6.5 Hash-Prüfung dieser Doku

```bash
cd ~/workspace/cpl-ccer-v3/blind-rating-2026-12-12
python3 verify_hashes.py   # Exit 0 = alle Quellen unverändert
```

---

## 7. Gates — Schwellen und UNKNOWN-Regeln

Je Zelle getrennt, Schwellen unverändert, keine Senkung
(Freeze v3 §8.1, B5-Amendment §3):

| Gate | Definition | Schwelle |
|---|---|---|
| G1 | ICC(2,1) absolut, holistisch, Kalibrierung 120×3; 95 %-Bootstrap-KI berichtet | ≥ 0,80 |
| G2 | Median absoluter paarweiser Rater-Differenzen, holistisch, Kalibrierung | ≤ 10 |
| G3 | Anteil paarweiser Differenzen ≥ 15, holistisch, Kalibrierung | ≤ 20 % |
| G4 | Median absoluter Retest-Differenzen, je Rater (12 Items) | ≤ 5 |
| G5 | Retests mit Differenz ≤ 10, je Rater | ≥ 10/12 |
| G6 | Materielle Regel-Falschaussagen nach Adjudikation, alle Stufen | 0 (offene Fälle ⇒ UNKNOWN, blockiert PASS) |
| G7 | Rater-Triaden-**Vollständigkeit**, Methode (Datenqualität, kein Genauigkeits-Gate) | ≥ 44/48 |
| MAE | Holdout, je Zelle einmal: Mehrwert M ≥ 1,0 **und** untere 95 %-Bootstrap-Grenze > 0; Floor `n_c ≥ 72` und Δ≠0 ≥ 36, sonst UNKNOWN | beide Teile |
| Human-Holdout | 2 Experten + 1 Adjudicator je Zelle, blind, vollständig | fehlend ⇒ Zelle UNKNOWN, keine Imputation |

**UNKNOWN-/NOT_RUN-Regeln (bindend):**

1. **UNKNOWN ist nie PASS. NOT_RUN ist nie PASS.** Ein Gate ohne
   Lauf, ohne ausreichende Daten oder mit offenen Fällen ist
   UNKNOWN/NOT_RUN und blockiert jeden breiteren Claim.
2. Fehlend ist `null`, nie `0`; `0` nur als gemessenes,
   qualifizierendes Neutrallergebnis. `CENSORED_ZERO` erzeugt
   allein kein Δ/G.
3. Keine Heilung durch Nachbarzellen, Poolung, Schwellen-,
   Stichproben- oder Ausschlussänderungen. Ein verfehltes Gate
   ist FAIL.
4. TAM-BR5-Δ ist heute UNKNOWN (§3); 4P/7P/8P und BR2 sind
   UNKNOWN/außer Scope. Sensitivitäten sind deskriptiv und
   heilen kein Gate.
5. Produktion bleibt BLOCKED, bis alle Pilot-Gates je Zelle
   bestanden sind, der Human-Holdout je Zelle vollständig
   vorliegt **und** Hans gesondert ausdrücklich freigibt.

Aktueller Gate-Stand: **alle echten Gates NOT_RUN** (keine echte
Ziehung, keine echten Urteile). Synthetische PASS-Werte aus
Trockenlauf/Harness sind als SYNTHETIC etikettiert und zählen
für kein Gate.

---

## 8. Gegenprüfung durch Dritte (Checkliste)

1. `python3 verify_hashes.py` in diesem Verzeichnis — alle
   Quellen-Hashes müssen stimmen; sonst ist der Stand ein
   anderer als dokumentiert.
2. Freeze v3 + B5-Amendment lesen; Status „Kandidat, nicht
   aktiviert" und Scope BR3/BR4/BR5 × 5P/6P (12 Zellen) gegen
   §2/§3 dieser Doku abgleichen.
3. Test-Suiten laufen lassen (§6.1–6.4) und Testzahlen mit den
   README-Angaben vergleichen (53 / 60 / 83 / 7).
4. Trockenlauf zweimal ausführen und byte-identische Ausgabe
   gegen `dry-run-output.json`-Hash prüfen.
5. Blind-Protokoll prüfen: Liegt für jede Bewertungs-Lane der
   Vermerk „#2335 vor Fixierung nicht gelesen" plus Hash/
   Zeitstempel der eigenen Bewertung vor? Fehlt er, ist die
   Blindheit **UNKNOWN**, nicht PASS.
6. Gate-Tabelle je Zelle (12 Kontexte, Zähler/Nenner) gegen §7
   prüfen; jeder Claim über Zellen-Ebene hinaus braucht alle
   darunterliegenden Zellen PASS.

## 9. Offene Punkte / Blocker (ehrlich)

- Freeze v3 nicht aktiviert; Scope-Amendment braucht v4.0.0 +
  Fresh-Eye-Review + Hans-Go vor echter Ziehung im
  12-Zellen-Scope. Offene Hans-Entscheide: volle Matrix vs.
  engere Lesart, Rahmen-Neubau je Bracket vs. Alternativen,
  Reihenfolge/Budget (Readiness-README §0).
- Rahmen je Bracket (v. a. TAM BR5) nicht gebaut; Rubrikwortlaut
  5P/BR4/BR5 nicht gefroren; Tooling-Erweiterung auf 12 Kontexte
  offen (Checkliste C).
- Validator: Fail-before auf #2325 `NOT_RUN`, Schema-Divergenz
  und Transfer-Sensitivität offen (§6.1).
- Bindende Power-Simulation `NOT_RUN`; Human-Holdout nicht
  erhoben; G6 im Harness nicht gebaut (`UNKNOWN`).
- Eigene Blind-Bewertung: zum Doku-Zeitpunkt nicht abgelegt
  (`chulane/` leer); Lead #2335 versiegelt (§4.2).

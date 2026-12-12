# Blind-Neubewertung Chulane — Bericht (2026-12-12)

**Ergebnis: 6.329/6.329 Karten blind bewertet, je BR3/BR4/BR5
(18.987 Bracket-Zellen, alle `RATED`, 0 UNKNOWN/HOLD im H-Urteil),
plus Pod-Aufschlüsselung 5P/6P (37.974 Zellen). Δ/G ehrlich
`null`/`BLIND_ONLY` für alle 37.974 Kontexte. Alle Pilot-Gates
NOT_RUN/UNKNOWN, Produktion BLOCKED, Kalibrierung NOT_ESTABLISHED.**

Vertrag: `CPL-CCER-V3-HYBRID` Methodenfreeze v3 (3.0.0,
`phase-b-b1-methodenfreeze-v3.md`) + Scope-Amendment
(`phase-b-b5-scope-amendment.md`: BR3/BR4/BR5 × 5P/6P, BR2
`OUT_OF_PILOT_SCOPE`, nicht bewertet).

## Blindheit (Attestierung)

- Lead-Bewertung (PR #2335) wurde **nicht geöffnet**, keine Werte
  gesehen. V2/V2c-Scores wurden **nicht als Anker** verwendet: aus
  `data/main/chulane-provisional-v2.part00–03.jsonl` wurden per
  Skript nur `oracle_id` + `name` extrahiert (Universum), alle
  übrigen Felder verworfen, ohne sie auszugeben.
- Urteils-Eingaben ausschließlich Regelfakten aus Scryfall Oracle
  Cards (Bulk `oracle-cards-20261212100236.jsonl.gz`, SHA-256
  `789a56c0d1e454e811cf0751afaf9925859d48d7d60a6a4862cd8215500f69a1`):
  Name, Manakosten, Typ, Oracle-Text, P/T, Keywords, Farbidentität,
  Legalität. Join exakt per Oracle-ID: **6.329/6.329 gematcht,
  0 fehlend**, alle Commander-legal, Farbidentität ⊆ Bant.
- Keine Usage-/Preis-/Besitz-/Guide-/Simulations-Eingaben (0 Gewicht,
  kein Eingabefeld). Restleckage Kartenname/Trainingswissen besteht
  wie im Freeze (§1.1) benannt.

## Methode (ehrlich, Grenzen benannt)

- **Einzel-Rater-H_r**, kein Freeze-H: Freeze v3 §4.2 verlangt exakt
  3 Modell-Rater und H = Median der H_r (5er-Raster). Hier liegt
  genau ein Rater vor; `h` ist dessen
  `clip(0,100, 0,45·K1+0,25·K2+0,30·K4+0,30·K3)` (K1/K2/K4 0–100,
  K3 −40…+40), `h_round5` in der CSV ist die Raster-Anzeige.
  Kein Median aus <3 Ratern wird behauptet.
- Das Urteil ist als **dokumentierte Merkmalsrubrik** kodiert
  (`rate_chulane_blind.py`, Hash unten = `prompt_hash` in jeder
  Zeile): Merkmalsextraktion aus dem Oracle-Text (Draw/Removal/
  Counter/Tutor/Ramp/Mana/Schutz/Bounce/Token/Rekursion/Stax/
  Combo/Finisher/Engine/ETB/Landfall/Self-Bounce …) mit
  abnehmendem Grenznutzen bei Stapelung, Land-Sonderpfad (kein
  Fetch-Stacking), Chulane-K3 (Kreatur = Cast-Trigger, Self-Bounce,
  Landfall, Extra-Länder positiv; Nichtkreatur/Stax gegen den
  eigenen Plan negativ) und benannten Rater-Overrides für 265
  Karten, deren Wirkung Merkmale systematisch verfehlen
  (Combo-Teile, Free Spells, Staples; `confidence=high`).
  Übrige: `medium` 5.999, `low` 65 (langer/komplexer Text).
  Das ist reproduzierbar und auditierbar, aber **kein Ersatz für
  3 unabhängige Rater-Sitzungen**; Reliabilität ist UNKNOWN.
- Bracket-Trennung: BR3 = Wert/Synergie; BR4 = Effizienz-/Combo-/
  Schutz-Prämie, klobiger Wert abgewertet; BR5 = Tempo-/Free-
  Interaction-/Tutor-/Stax-Prämie, MV ≥ 4 ohne Combo/Finisher/
  Engine/Free Spell stark abgewertet, getappte Länder abgewertet.
  Keine Poolung, kein Transfer zwischen Brackets.
- Pod: Das kanonische JSONL führt `pod_size=null` (Validator-
  Warnung je Zelle, 18.987 Warnungen, 0 Fehler — bewusst: das
  Bracket-Urteil allein lizenziert keinen 5P-/6P-Claim).
  `chulane-blind-rating-pod5-pod6.csv` enthält zusätzlich das
  getrennte 5P- und 6P-Urteil je Bracket (kleine, dokumentierte
  Pod-Adjustierung: 6P belohnt Each-Opponent/Wipe/Stax, bestraft
  Single-Target-Removal leicht; 5P umgekehrt; Combo unverändert).
- Strategie: Freeze verlangt je Zelle eingefrorene Strategie
  id+version; sie ist UNKNOWN (Amendment §1.1). Bewertet wurde
  gegen den generischen Chulane-Plan (kreaturendicht, Landfall/
  Extra-Länder, Bounce/ETB-Wert, Schutz des Commanders, in BR4/BR5
  Combo). Das ist eine offengelegte Annahme, kein eingefrorener
  Kontext — Zellen-Claim daher nicht möglich.
- Holistisches Urteil: ganzzahlig 0–100 je Zelle, vom selben Rater
  abgeleitet (nicht separate Sitzung vor den Komponenten wie
  Freeze §1.1 verlangt) — für G1–G5 daher **nicht gatefähig**.

## Zahlen je Bracket (H_r, n = 6.329 je Bracket)

| Bracket | Mean | Median | p10 | p90 | p99 | Min | Max | ≥80 | ≥70 | <40 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BR3 | 53,88 | 53,3 | 41,9 | 65,5 | 82,8 | 18,0 | 92,1 | 128 | 331 | 382 |
| BR4 | 53,63 | 53,3 | 40,7 | 65,6 | 84,3 | 14,4 | 93,25 | 139 | 358 | 534 |
| BR5 | 50,25 | 50,7 | 33,3 | 65,5 | 83,9 | 6,9 | 94,3 | 114 | 338 | 1.223 |

Top-10 BR3: Gaea's Cradle 92,1; Tundra/Tropical Island/Savannah/
Aluren 90,7; Swords to Plowshares/Force of Will 88,9; Fierce
Guardianship 88,6; Windswept Heath/Misty Rainforest 88,4.
Top-10 BR4: Aluren 93,25; Gaea's Cradle 92,1; Force of Will 91,45;
Fierce Guardianship 91,15; Fetchländer 90,95; Duals 90,7.
Top-10 BR5: Aluren 94,3; Force of Will 93,05; Fierce Guardianship
92,75; Gaea's Cradle 92,1; Shrieking Drake 91,4; Fetchländer 91,1.
Lesart: BR5-Median −2,6 gegen BR3 und <40-Anteil 19,3 % (BR3 6,0 %)
— der klobige Wertanteil des Pools ist in BR5 ehrlich chaff;
die Spitze wird in BR4/BR5 von Combo/Free Interaction getragen.

## Δ und G: UNKNOWN/null, BLIND_ONLY (alle Kontexte)

`chulane-delta-g.csv`: 37.974 Zeilen (6.329 × BR3/BR4/BR5 × 5P/6P),
überall `delta` leer (= null), `g` leer (= null), `g_status=
BLIND_ONLY`. Begründung je Kanal (Freeze §5/§6, Amendment §2/§4):

- **U**: Keine Kohorte trägt `pod_size`/Strategie; `effective_n`
  nach Dedup, `p_role`-Tabelle mit Provenienz und Auswahlbeleg
  fehlen; EDHREC-Signale sind kategorie-gekappt (Abwesenheit =
  UNKNOWN, nie 0; höchstens `CENSORED_ZERO`, das allein kein Δ/G
  erzeugt, §5.5). Roh-N (BR3 763/BR4 697/BR5 232) ist kein
  CONTRIBUTING-Beweis. → U nicht CONTRIBUTING.
- **P**: Kein kartenbezogener Playgroup-Datensatz mit ≥300 Spielen
  je Arm, Decks/Piloten/Konzentration, 5P/6P-exakt. → P fehlt.
- **Q**: Keine ≥2 unabhängigen, kontextexakten (Commander/Bracket/
  Strategie/Tischgröße) Guide-Quellen mit Lineage-Nachweis
  dokumentiert. → Q fehlt.
- Damit kein CONTRIBUTING-Kanal ⇒ `Δ=null`, `G=null`, Anzeige
  BLIND_ONLY mit H getrennt — niemals G=H, niemals Δ=0.

## Gates (je Zelle BR3/BR4/BR5 × 5P/6P, unveränderte Schwellen)

| Gate | Schwelle | Status alle 6 Zellen |
|---|---|---|
| G1 ICC(2,1) holistisch | ≥0,80 | NOT_RUN (nur 1 Rater) |
| G2 Median paarw. Differenzen | ≤10 | NOT_RUN |
| G3 Anteil Differenzen ≥15 | ≤20 % | NOT_RUN |
| G4/G5 Retest | ≤5; ≥10/12 | NOT_RUN (kein Retest, keine 24 h) |
| G6 Regel-Falschaussagen | 0 | UNKNOWN (keine Adjudikation) |
| G7 Triaden-Vollständigkeit | ≥44/48 | NOT_RUN (keine Methodenstufe) |
| MAE-Primärvergleich | M≥1,0 + untere 95-%-Grenze >0; Floor n_c≥72, Δ≠0≥36 | UNKNOWN (Δ bestimmbar 0/6.329 je Zelle, kein Human-Holdout) |
| Human-Holdout | 2 Experten + 1 Adjudicator je Zelle | NOT_RUN / unbesetzt |

Kein Zellen-, Bracket-, Tischgrößen- oder Pilot-Scope-Claim.
Produktion BLOCKED bis bestandene Gates je Zelle + vollständiger
Human-Holdout je Zelle + gesonderte Hans-Freigabe (Freeze §1.2).
Keine Scorekorrekturen, keine Gate-Senkung, BR2 nicht bewertet.

## Dateien + Hashes (SHA-256)

| Datei | Zeilen | SHA-256 |
|---|---:|---|
| `chulane-blind-rating.jsonl` (kanonisch, 1 Zeile/Karte, BR3/4/5) | 6.329 | `cc31944d2f5a7d545ab97319bd37a334ae2db01d846b9f403c42ecdf2e1bc9e2` |
| `chulane-blind-rating.csv` (flach, + `h_round5`) | 18.987 | `8d6c270ab67e0da34bc76d1e021c383747ce40861cb8184dc0e2f3e6e7d385f6` |
| `chulane-blind-rating-pod5-pod6.csv` | 37.974 | `51a65341b99ee90e14c38819cc531f504d1c826204ba8d2d8d3053a8505b08f7` |
| `chulane-delta-g.csv` (Δ/G null, BLIND_ONLY) | 37.974 | `1dfa6fce678f59ff9e42a24ace0e27897cb8c6b90d1860fd4c806834142cf4c2` |
| `chulane-universe.jsonl` (nur commander/oracle_id/card_name) | 6.329 | `ac8dcc4dbd0f58934843387e1bb0572101bea7cf5b1775394a7f151c49573fbf` |
| `rate_chulane_blind.py` (Rubrik = prompt_hash) | — | `6fd884b5dfd4deed80fc9be9bf3bf8e36689af2e7ada6138b2fa9c14034bbd41` |

Validierung: `blind_rating_validator.validate_rows` mit
`expected={"CHULANE":6329}` + Universum → **valid, 0 Fehler,
Identität EXACT** (6.329/6.329, keine Duplikate, H nachgerechnet,
Deny-Scan sauber); 18.987 Warnungen ausschließlich `pod_size=null`
(s. o.). Der Gesamt-Validator erwartet zusätzlich TAM 1.649
(Teil 1/2, andere Lane) — erst die Vereinigung kann VALID im
Gesamtsinn sein. Reproduktion: Scryfall-Bulk nach `/tmp/
oracle-cards.jsonl.gz` laden, dann `python3 rate_chulane_blind.py`
(deterministisch, byte-identisch).

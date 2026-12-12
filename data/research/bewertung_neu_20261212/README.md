# Neubewertung TAM + Chulane (blind, B3, 4–8 Spieler) — 2026-12-12, Stand 3

Owner-Auftrag: **alles neu machen** — keine Altwerte. Alle 7.978 Kontextzeilen
(TAM 1.649 + Chulane 6.329) wurden blind neu bewertet (56 parallele Rater,
333 Wellen à ~24 Karten; Blind-Inputs ohne Score-/Usage-/Price-/Guide-Felder),
danach Deck-Fit-Δ auf die **neuen** H-Werte und **neuen** Primärrollen angewendet.

## Methode (RATER.md)

- Kontext beide Decks: Bracket 3, 4–8 Spieler, Referenz Mitte,
  `table_sensitivity` getrennt 4P/6P/8P.
- TAM (`TAM-FUNCTION-B3-4TO8P-V3NEU`):
  `H = round5_half_up(0,50·K1 + 0,25·K2 + 0,25·K4 + 0,25·K3)`
- Chulane (`CHULANE-LANDVALUE-B3-4TO8P-V3NEU`):
  `H = round5_half_up(0,45·K1 + 0,25·K2 + 0,30·K4 + 0,375·K3)`
- K1 Rolle/Effektivität, K2 echte Kosten/Tempo, K4 Floor ohne Commander:
  0–100 in 5er-Schritten. K3 nur zusätzlicher Deckplan-Nutzen −40…+40,
  0 = neutrale gute Karte, kein Double Counting.
- Unbekannte materielle Regel ⇒ `HOLD_RULES`, Components/Holistic `null`,
  niemals 0, nicht mit Altwerten gefüllt.
- Deck Fit (Modell A / V3): `Δ = 1,5·U + 2,0·P + 0,5·Q`,
  `G = clamp(H+Δ, 0, 100)`, `|Δ| ≤ 4`, keine Renormierung fehlender Familien
  (fehlend = unbekannt, nicht gemessene Neutralität). U positive-only.
  Bracket-Gewichtung (Owner 2026-12-12): **B2 = 0** (egal, nicht geladen,
  nicht im Nenner), **B3 = 1,0** (Basis), **B4 = 2,0** (am wichtigsten),
  **B5 = 1,5** (wichtig). Jede Bracket-Kohorte wird getrennt gerechnet
  (eigene Zähler, Shrinkage, Rollenreferenz, Mindest-n; nie gepoolt);
  innerhalb einer Evidenzfamilie `F = Σ w_b·v_b / Σ w_b` über die
  qualifizierenden Brackets. Gewicht schlägt kein Gate (z. B. TAM-B5 mit
  10 Decks bleibt `INSUFFICIENT_N`, 0 Punkte). Blindurteil H bleibt
  B3-Basis. P nur qualifizierte Matched-Winrate (vorhandener
  Playgroup-Atlas ist Cast-vs-Library ⇒ `DESCRIPTIVE_ONLY`, 0 Punkte),
  Q ≥2 unabhängige Guide-Quellen je Bracket-Kohorte, Kontextfaktor 0,25.
  Simulation/Preis/Besitz nie Eingabe.

## Ergebnis (Validator: 0 Fehler)

| Deck | Zeilen | RATED | HOLD | Mittel H | Median H | Bänder S/A/B/C/D/F |
|---|---:|---:|---:|---:|---:|---|
| TAM | 1.649 | 1.645 | 4 | 61,85 | 60 | 18/206/878/488/54/1 |
| Chulane | 6.329 | 6.321 | 8 | 56,67 | 55 | 17/409/2.633/2.618/635/9 |

HOLDs (materielle Mechanik im Input nicht ausreichend erklärt):
TAM: Skycoach Waypoint, Sphere Grid, Invasion of Tolvada // The Broken Sky,
Infinite Coursework. Chulane: Feywild Caretaker, Court of Ardenvale,
Slip On the Ring, Shaun & Rebecca, Agents, Carnivorous Cultivator // Enroot,
Airbender Ascension, Struggle for Project Purity, Hexhaven Dueling Arena.

Deck-Fit-Δ auf neuen H/Rollen:

| Deck | OK | BLIND_ONLY | Δ≠0 | Δ min/max | Δ Mittel |
|---|---:|---:|---:|---|---:|
| TAM | 304 | 1.341 | 119 | 0,0 / 0,8393 | 0,0308 |
| Chulane | 6.104 | 217 | 1.145 | 0,0 / 0,75 | 0,0216 |

Δ ist nie negativ (U positive-only, P ohne qualifizierende Daten) — diese
Asymmetrie ist bekannt und wird nicht weggerenormiert. Qualifizierende
Familien: TAM U 270, U+Q 34; Chulane U 6.104; P qualifiziert nirgends.
(OK + BLIND_ONLY + HOLD = Zeilen: TAM 304+1.341+4=1.649,
Chulane 6.104+217+8=6.329; Δ-Mittel über RATED-Zeilen.)
Effektiv Δ ≈ 0,75·U (+0,125·Q bei TAM) durch Kontextfaktoren U 0,5 / Q 0,25
(4P-Evidenz für 4–8P-Ziel), Maximum beobachtet 0,8393 — die ±4-Kappe ist
theoretisch und wird mit vorliegender Evidenz nicht erreicht. DFC-Matching
über Frontface-Namen, Guide-Votes über Oracle-ID je gemeldetem Bracket
(unbekanntes Bracket ⇒ B3-Basiskohorte, Kontext 0,25; B2-Guide-Votes
mit Gewicht 0 ohne Punkte). Jede bewertete Deckfit-Zeile trägt `bracket_weights`
und `family_aggregates` zur Nachrechnung.

## Gates — ehrlich

**NOT PASSED / Kalibrierung NOT_ESTABLISHED / Produktion BLOCKED.**
Eine Modellfamilie, ein Rater je Karte, kein unabhängiger Pilot, kein
Retest, kein Human-Holdout. Research-Prototyp, keine Produktions-Tierliste;
Usage Tier List unverändert.

## Dateien

- `RATER.md` — Bewertungsregeln (Blind-Protokoll)
- `finalize.py` — Validator + Deck-Fit-Anwendung (externe Datenquellen lokal)
- `reports/validation.json`, `reports/summary.json`
- `reports/tam-neu-deckfit.jsonl`
  (SHA-256 `1bd663074098ad8268f6d86565b7e1b2454f76c42808b2021027008b501e8e25`),
  `reports/chulane-neu-deckfit.jsonl`
  (SHA-256 `3cfe56f8aa297b09fa34bfe458165696d205eb2b1b13164c0ef868a62c83a17f`)
- `reports/tam-raw-neu.jsonl`, `reports/chulane-raw-neu.jsonl` — Rohurteile
  aller 333 Wellen (K1–K4, Rolle, Begründung, Rule-Claims, Risk, Table)
- `input/` + `raw/` — 333 Blind-Pakete und Wellen-Rohdateien (nur im ZIP-Paket)
- `MANIFEST.sha256` — Hashes aller Paketdateien

Keine sensiblen Daten: keine E-Mails, Profile oder Sammlungsaggregate;
Guide-Quellen nur als öffentliche Source-IDs in der Evidenz.

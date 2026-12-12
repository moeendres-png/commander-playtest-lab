# Neubewertung TAM + Chulane (blind, B3, 4–8 Spieler) — 2026-12-12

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
  (fehlend = unbekannt, nicht gemessene Neutralität). U positive-only B3,
  P nur qualifizierte Matched-Winrate (vorhandener Playgroup-Atlas ist
  Cast-vs-Library ⇒ `DESCRIPTIVE_ONLY`, 0 Punkte), Q ≥2 unabhängige
  Guide-Quellen, Kontextfaktor 0,25. Simulation/Preis/Besitz nie Eingabe.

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
| TAM | 269 | 1.376 | 111 | 0,0 / 0,8393 | 0,0367 |
| Chulane | 5.337 | 984 | 1.057 | 0,0 / 0,75 | 0,0228 |

Δ ist nie negativ (U positive-only, P ohne qualifizierende Daten) — diese
Asymmetrie ist bekannt und wird nicht weggerenormiert. Qualifizierende
Familien: TAM U 235, U+Q 34; Chulane U 5.337; P qualifiziert nirgends.
Effektiv Δ ≈ 0,75·U (+0,125·Q bei TAM) durch Kontextfaktoren U 0,5 / Q 0,25
(4P-Evidenz für 4–8P-Ziel), Maximum beobachtet 0,8393 — die ±4-Kappe ist
theoretisch und wird mit vorliegender Evidenz nicht erreicht. DFC-Matching
über Frontface-Namen, Guide-Votes über Oracle-ID, reine B4-Guide-Quelle
ausgeschlossen (falsches Bracket = kein B3-Beitrag).

## Gates — ehrlich

**NOT PASSED / Kalibrierung NOT_ESTABLISHED / Produktion BLOCKED.**
Eine Modellfamilie, ein Rater je Karte, kein unabhängiger Pilot, kein
Retest, kein Human-Holdout. Research-Prototyp, keine Produktions-Tierliste;
Usage Tier List unverändert.

## Dateien

- `RATER.md` — Bewertungsregeln (Blind-Protokoll)
- `finalize.py` — Validator + Deck-Fit-Anwendung (externe Datenquellen lokal)
- `reports/validation.json`, `reports/summary.json`
- `reports/tam-neu-deckfit.jsonl` (SHA-256 `f308dd22…`), 
  `reports/chulane-neu-deckfit.jsonl` (SHA-256 `6e04a8be…`)
- `reports/tam-raw-neu.jsonl`, `reports/chulane-raw-neu.jsonl` — Rohurteile
  aller 333 Wellen (K1–K4, Rolle, Begründung, Rule-Claims, Risk, Table)
- `input/` + `raw/` — 333 Blind-Pakete und Wellen-Rohdateien (nur im ZIP-Paket)
- `MANIFEST.sha256` — Hashes aller Paketdateien

Keine sensiblen Daten: keine E-Mails, Profile oder Sammlungsaggregate;
Guide-Quellen nur als öffentliche Source-IDs in der Evidenz.

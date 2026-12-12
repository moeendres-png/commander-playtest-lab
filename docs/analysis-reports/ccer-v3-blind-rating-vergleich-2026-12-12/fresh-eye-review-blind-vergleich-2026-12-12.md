# Fresh-Eye-Review eigene Blind-Bewertung + Vergleich vs. Lead #2335 — 2026-12-12

Frischer Kontext, adversarial. Geprüft: `blind-rating-2026-12-12/`
(Tam + Chulane) und `reviews-2026-12-12/pr2335-vergleich/`.
**Produktion BLOCKED, Gates NOT PASSED/NOT_RUN, Kalibrierung
NOT_ESTABLISHED. Scope BR3/BR4/BR5 × 5P/6P; BR2/B2 ist raus**
(eigene Daten: 0 BR2-Zeilen; Lead: Bracket-Gewicht B2=0 in jeder
Zeile). Keine Scorekorrektur, keine Gate-Senkung aus diesem Review.

## Unabhängig nachgerechnet (0 Abweichungen)

- Hashes: Tam-JSONL SHA-256 `a82ec385…a1dd2` (9.894 Zeilen =
  1.649 × 6 Kontexte, je Kontext exakt 1.649, IDs eindeutig),
  Chulane-JSONL `cc31944d…9e2` (6.329 Karten, 18.987 Zellen,
  Pod-CSV 37.974 Zeilen) — beide stimmen mit Attestierung und
  Berichten überein. `verify_hashes.py`: 24/24 OK.
- H-Formel eigene Bewertung `0,45K1+0,25K2+0,30K4+0,30K3`:
  0 Fehler in 9.894 Tam- und 18.987 Chulane-Zellen.
  Tam Δ/G durchgehend `null` (nie 0), Status BLIND_ONLY.
- Vergleichsstichprobe exakt reproduziert: Tam BR3 5P n=1.645,
  Bias −4,56, MAE 12,18 — identisch zur Vergleichstabelle.
  Lead-Nachrechnung (7.978 Zeilen, 0 Fehler) stichprobenartig
  gegen `analysis.json` geprüft, konsistent.
- Validator-Tests: `test_blind_rating.py` 30 passed.
- Deny-Scan eigene JSONL (price/edhrec/usage/collection): 1 Treffer
  = Kartenname, kein verbotenes Feld. Keine Sammlungsdaten.

## Funde (gefixt als Delta in diesem Dokument, keine Scores geändert)

- **P2 Chulane-Differenzierung schwach:** 2.581/6.329 Karten
  (40,8 %) haben identische K-Werte über BR3/BR4/BR5;
  Pod-Adjustment 0,0 in 33.234/37.974 Zellen (87,5 %).
  BR-/Pod-Unterschiede der eigenen Chulane-Bewertung sind damit
  weitgehend rubrikbedingt flach — deskriptiv, kein Bracket-/
  Pod-Effekt-Beleg. Im Vergleichsbericht so zu lesen.
- **P2 Tam-Strategie angenommen, nicht eingefroren**
  (`superfriends-proliferate@v1-blind`, im Bericht offengelegt):
  begrenzt Vergleichbarkeit mit Lead (B3, 4–8P) zusätzlich zur
  Formel-/Ankerdifferenz (K1-Länderanker, Bias K1 −11,4/−11,7).
- **P2 Komponenten-Raster verschieden:** eigene K-Werte liegen
  überwiegend nicht im 5er-Raster (Tam K1: 7.946/9.894 nicht
  durch 5 teilbar; Chulane BR3: 5.405/6.329), Lead rastert auf 5.
  H-Vergleich (5er) ist sauber; Komponenten-Bias/MAE ist durch
  Rasterdifferenz mitkonfundiert.
- **P3 Attestierung beweist Hash/ Reihenfolge, nicht Blindheit:**
  `attestierung-vergleich-2026-12-12.json` belegt, dass die
  eigenen Dateien vor dem Öffnen von #2335 in dieser Form
  existierten; der Blind-Prozess selbst bleibt Prozess-Claim.
- **P3 Veraltete README-Angabe** (`chulane/` „zum Doku-Zeitpunkt
  leer") — durch die mitgelieferten Berichte/Daten überholt;
  hiermit korrigiert, Altdatei nicht editiert (neue Dateien).
- **P3 Lead-Grenzen bleiben:** Blind-Inputs/`external_evidence`
  nicht in #2335, CI auf Head `553980e5` rot — Vergleich ist
  Nachrechnung der gelieferten Felder, keine Vollreproduktion.

## Urteil

**Review PASS für ein Research-/Doku-Paket** (Arithmetik, Hashes,
Scope BR3–BR5 ohne B2, ehrliche Etiketten geprüft; P2/P3 oben als
Grenzen deklariert). **Kein Gate-PASS:** Reliabilität/Validität
UNKNOWN/NOT_RUN (ein Rater je Karte, kein Retest, kein
Human-Holdout, Pearson 0,23/0,33 ist Konstruktbefund, kein
Reliabilitätsmaß). Produktion bleibt **BLOCKED**, Gates
**NOT PASSED**. Merge dieses PR nur bei grünen Required Checks
(quality+security+infrastructure) auf exaktem Head.

# Pilot-Readiness (geprüft 2026-12-12, vor Einsicht in Sealed-Werte)

- Blind-Pakete: je Deck 6 Wellen à 20 = 120 Ratings, 3 Pair-Pakete à 20 = 60 Paare;
  IDs je Deck eindeutig, Pilot ∩ Paare = ∅, Paarkarten 120 eindeutig/Deck.
- Forbidden-Key-Scan (rekursiv) über alle 18 Blind-Pakete: 0 Treffer für
  holistic/H/G/delta/primary_role/band/components/reason/usage/price/guide/
  simulation/edhrec/playgroup/inclusion/score/rating/risk/confidence/deck_fit/evidence.
  Kartenfakten vollständig: oracle_digest, faces mit oracle_text, Name — 0 fehlend.
- MANIFEST.sha256: 23/23 OK. validation.json: 11/11 PASS, receipt_sha256 stimmt
  mit sealed/draw-receipt.json überein (2bb71187…3099).
- Draw-Reproduzierbarkeit: draw.py in leerem Verzeichnis erneut ausgeführt →
  20/20 generierte Dateien byte-identisch (Blind-Pakete, Sealed-Receipt,
  validation.json); nur README.md/RATER_PILOT.md/MANIFEST werden nicht generiert.
- Stratifizierung: 43/43 nicht-leere Rolle×Band-Zellen je Deck abgedeckt;
  Bänder TAM S5/A19/B52/C33/D10/F1, Chulane S4/A12/B42/C41/D16/F5.
  Paare: gleiche Primärrolle, exakter H-Abstand 5/10/15 je 20/Deck.
- Gates vorregistriert in pilot/README.md (MAE ≤8, |Bias| ≤3, ±10 ≥85 %,
  Spearman ≥0,85, Band ≥55 %/≥90 %, Rolle ≥70 %, Paare ≥75 % gesamt,
  85/75/60 % je Abstand, HOLD ≤5 %, Vollständigkeit 120/120 + 60/60).
  Keine Schwelle gesenkt, UNKNOWN/HOLD ≠ 0, keine Poolung Brackets/Tischgrößen
  (Pilot ist B3, 4–8P Referenz Mitte; Deck-Fit-Gewichte B2=0/B3=1/B4=2/B5=1,5
  bleiben unverändert und sind nicht Teil des Pilots).

## Familien-Status (entscheidend)

Die Neubewertung (7.978 Zeilen, PR #2335) wurde von intra-family bewertet
(56 parallele intra-family-Rater). Ein intra-family-Pilot ist daher ein **Intra-Familien-
Retest** (Reliabilität/Test-Retest), **kein** unabhängiges Familien-Gate.
Die vorregistrierten Gates verlangen eine unabhängige Modellfamilie
(external session/independent family) plus Human-Holdout; sie bleiben **NOT PASSED /
NOT_ESTABLISHED**, Produktion **BLOCKED**, auch wenn die Retest-Metriken
die Schwellen deskriptiv erreichen sollten.

## Kontamination / Ehrlichkeit

- Rater (einzelner intra-family-Agent, Tiefe 2, keine Subagenten möglich) sah vor
  dem Rating: Paket-README (Band-/Rollen-Aggregate), RATER_PILOT.md,
  K2/other-Analyse (Subrollen-Aggregate mit Beispielkarten), PR-Body-Aggregate.
  Keine per-Karte Altwerte, kein Sealed-Inhalt, keine Nutzung/Preise/Guides.
- draw.py-Repro-Lauf druckte Aggregate inkl. höherer Paar-Seite A/B
  (TAM 33/27, Chulane 27/33) — aggregiert, keine per-Paar-Info.
- Alle 360 Urteile wurden vor dem Unsealing eingefroren (FREEZE.sha256),
  Validator 0 Fehler (IDs/Digests/Reihenfolge/Raster/Formel/Quote-Substring).
- Notes/table_sensitivity sind formelhaft knapp; reason + rule_claim je Karte
  sind die eigentliche Audit-Spur. Ein Rater, keine Parallel-Rater wie im Voll-Lauf.

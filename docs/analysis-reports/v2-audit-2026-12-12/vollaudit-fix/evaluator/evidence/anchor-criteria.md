# Ankerkriterien Pilot-V3 — final (Freeze-Punkt 9)

Status: `CRITERIA_FROZEN_HASHED` — Auswahl erst Stage 2 aus dem
Restpool, disjunkt zu Preflight/Pilot/Task-Karten, deckuebergreifend.
Kriterienfilter vor SHA-Ordnung (DRAW-SPEC). Keine Wellenwerte, keine
Soll-Scores, keine Nutzung, kein Preis als Auswahlgrund. Labels nie in
Rater-Pakete; Anker blind im Pilot-Kartenpaket (60), kein Pilot-Nenner.

## Schwach (6 je Deck) — Kriterien-Codes

- `W1_NO_REPEATABLE_ADVANTAGE`: Oracle-Text ohne wiederholbaren Vorteil
  im Deckplan.
- `W2_ONE_SHOT_NARROW`: nur einmaliger, eng bedingter Effekt ohne
  Karten-/Mana-/Board-Vorteil.
- `W3_OFTEN_EMPTY`: Effekt laeuft im Referenzkontext regelmaessig ins
  Leere.
- `W4_NO_ENGINE`: keine relevante Keyword-/Trigger-Engine.
Mindestens ein W-Code je schwachem Anker, Mechanismus-Begruendung im
Auswahl-Log (ohne Score).

## Stark (6 je Deck) — Kriterien-Codes

- `S1_TAM_WALKER_ENGINE` (TAM): wiederholbarer Walker-Wert bzw.
  Loyalty-Engine.
- `S2_TAM_RAMP_ADVANTAGE` (TAM): Ramp plus Advantage in einer Karte.
- `S3_CHULANE_LANDFALL_REPLAY` (Chulane): Landfall- bzw.
  Kreaturen-Wiederholung.
- `S4_CHULANE_RAMP_ADVANTAGE` (Chulane): Ramp-plus-Advantage-Engine.
- `S5_SELF_CONTAINED`: jeweils ohne Zusatzkarte funktionsfaehig
  (Pflicht fuer jeden starken Anker zusaetzlich zu S1-S4).

## Auswahl-Log-Format (Stage 2, vor Dispatch zu hashen)

Je Anker genau: `oracle_id, deck, label(weak|strong), criteria_codes[],
selector, checker, timestamp_utc` — **kein Score-Feld**. Log plus diese
Kriterien werden vor Dispatch gehasht; Audit attestiert, dass keine
Score-Liste im Log steht (Phase A/B). Diese Datei ist der
Kriterien-Nachweis; ihr SHA-256 steht im Evidence-Index. Externe
Festhaltung des Hashs: Vorlage `freeze-manifest-external-comment.md`
(noch nicht gepostet).

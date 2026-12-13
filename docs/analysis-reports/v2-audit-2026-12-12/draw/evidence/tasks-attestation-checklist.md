# Tasks-Attestierung — Vorbereitung (NICHT attestiert)

Status: `AUTHORED_NOT_ATTESTED`. Autoriert 2026-12-12T15:42:21Z durch Lane EVIDENCE
(Koordinator-Seite), 112 Aufgaben: Preflight je Deck 6 Mechanik /
8 Paare (4 gerichtet L/R 2/2, 2 TIE, 2 OPEN), Pilot je Deck 12
Mechanik / 24 Paare (12 gerichtet L/R 6/6, 6 TIE, 6 OPEN), Chulane 12
Edges (6/8 Spieler). Design = TASK_DESIGN der Freeze-Pipeline.

Maschinelle Pruefung `validate_tasks_key` auf `tasks-key.json`:
Fehler = ['TASKS_NOT_ATTESTED'] — erwartet genau `TASKS_NOT_ATTESTED`, alles
andere (Zaehlungen, Balance, Dominanz-Flag, a_side identisch,
Expected/Spec-Schluessel, keine Platzhalter) ist damit geprueft.

## Was unabhaengige Attestierung noch braucht (Blocker bleibt offen)

1. Frische Audit-Sitzung (nicht Autor, danach kein Rater in diesem
   Pilot) prueft inhaltlich: strikte Dominanz jedes gerichteten Paars,
   TIE-Gleichheit, OPEN als echter Tradeoff, Mechanik-/Edge-Expected
   gegen die in den Fragen stehenden Fakten, keine V1/V2-Aufgaben,
   keine Scores/echten Karten-IDs in Fragen.
2. Aufgaben sind faktvollstaendige Szenarien ohne echte Karten; falls
   der Attestierer echte Karten verlangt, ersetzen + neu hashen +
   erneut attestieren (kein stiller Austausch).
3. Erst danach `attested_by` + `attestation_sha256` in
   `tasks-key.json` setzen, Hash ins Freeze-Manifest-Update und in den
   externen Kommentar binden. Selbst-Attestierung durch diese Lane ist
   ausdruecklich keine unabhaengige Attestierung.

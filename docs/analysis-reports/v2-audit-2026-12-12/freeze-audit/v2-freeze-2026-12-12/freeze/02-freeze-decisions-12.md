# Freeze-Entscheidungen — 12 Punkte (Pilot-V3-Checkliste)

Status je Punkt: `CLOSED` = Entscheidung + Umsetzung fertig;
`CLOSED_OWNER_PENDING` / `CLOSED_INPUT_PENDING` = Entscheidung eingefroren,
aber eine externe Eingabe fehlt noch und wird vom Draw-Guard erzwungen.
Nichts davon ist eine Ziehung; Schwellen werden nirgends gesenkt.

## 1. Wellen-Exposition — `CLOSED_OWNER_PENDING`
Entscheidung: „frisch" heißt ausschließlich **pilot-frisch** (V1∪V2-Pilot-IDs
ausgeschlossen) + **rater-blind zu Wellenwerten**, bei praktisch vollständiger
Wellen-Exposition des Pools (7.978 Kandidaten, 7.971 numerisch). Vollständige
Grenze + Claim-Wortlaut: `04-pilot-frisch-grenze.md`. Registry führt
`wave_exposed` je Kandidat (ohne Score), Report weist die Quote je gezogener
Menge aus. **Rest:** schriftliche Owner-/Audit-Akzeptanz, dass diese
Diagnostik so läuft; ohne sie kein Draw und keine „vertragsfrisch"-Behauptung.

## 2. Rollen-Enum — `CLOSED`
Kanonisch **`land/fixing`** (Validator + alle Guides). Vertragsform
`land_fixing` ist nur noch dokumentierter Alias; in Rückgaben ist sie ein
Fehler, keine stille Konversion. Code: `REJECTED_ROLE_ALIASES`,
Self-Test `enum_aliases_rejected`.

## 3. HOLD-Enum — `CLOSED`
Kanonisch **`HOLD_RULES` / `HOLD_FACTS`** (Validator + Guides).
Vertragsform `HOLD_INPUT` wird in Rückgaben abgelehnt
(`REJECTED_HOLD_ALIASES`). HOLD trägt Begründung + Uncertainty, keine
Score-Felder; unbekannt ist nie 0.

## 4. Claim-Schema — `CLOSED`
Kanonisch die Technik-Form: `{claim_id, text, evidence}` mit Evidence exakt
`{source_id, face_id, field, span}` oder `{fact_id, span}`, Span wörtlich,
≥8 Zeichen, alphanumerisch. Vertragsform `span_start/span_end/span_sha256`
ist superseded (Span-Text + Source-Hash binden dieselbe Stelle prüfbar).
Zusätzlich geschlossen (Restlücken `strict-pipeline.md`):
(a) card-Claim-Quelle muss `oracle_id == Zeilen-oracle_id` haben,
RATED braucht ≥1 eigene Karten-Claim-Quelle (`FOREIGN_CARD_CLAIM`,
`NO_OWN_CARD_CLAIM`); (b) Erwartungswerte (model/deck/kind/context) sind
Pflicht — eine bare CLI ohne Bindung ist kein Gate. Semantik bleibt
separate Adjudikation (`semantic_state: NOT_RUN` ist kein PASS);
Negativfälle: kurzer/inhaltsfremder Span (Tech-Suite), fremde Karte,
falsches Modell, 0 Zeilen (Self-Test).

## 5. Paketarten / `context_id` / Holistic — `CLOSED`
Validator-Arten bleiben `pilot|retest|pairs|mechanics|edges`.
Abbildung eingefroren: Preflight-Karten = `pilot` (Stage nur im
Koordinator-Envelope), Anker blind im Pilot-Kartenpaket (60, Koordinator
trennt nach Sperre, kein Pilot-Nenner), Retest = `retest` (Rater sieht ein
normales Kartenpaket), **G_hol = eigenes Format außerhalb des Validators**
mit striktem eigenem Validator (`validate_ghol_rows`: exakte ID-Menge,
keine Duplikate, Rollen-Enum, Raster/null+Grund). `context_id`
(TAM `TAM-CTX-B3-4P-2026-12-12`, Chulane `CHULANE-CTX-B3-7P-REF-2026-12-12`)
lebt im **Envelope/Receipt**, nicht im Paket (exakte Feld-Allowlist) und
wird je Sitzung gegen Deck/Modell/Art/Slot/Familie geprüft
(`validate_envelope`). Hauptzeilen-`holistic` = abhängige Diagnostik,
nie Gate; Gate-G_hol nur separat blind nach Hauptlauf-Sperre.

## 6. Draft-Status / Regelfakten — `CLOSED` (Freeze per Hash + HOLD-Pfad)
Vertrag (`DRAFT_FOR_FREEZE`) und Regelfakten (`2.0.0-draft`, 14 Fakten)
werden **per SHA-256 eingefroren** (`freeze-manifest.json`), Originale
unverändert; jede inhaltliche Änderung = neue Version + neues
Seed-Commitment + neue Stichprobe. Fehlende Fakten (u. a. Airbend,
Earthbend, Empower, Eintritts-Ersatzwirkungen bei Land-Suche/Fetch) werden
**nicht erfunden**, sondern als HOLD-Pfad eingefroren: fehlt ein
materieller Regelbeleg im Paket → `HOLD_RULES` statt Score. Prepare-Fakten
sind vorhanden (RF-PREPARE-*), Fetch-/Suchland-Claims („ungetappt")
sind Adjudikations-Gegenstand, kein Freibrief.

## 7. Pipeline — `CLOSED`
Echte V2-Toolchain (Validator/Evaluator/Freeze) + diese Wrapper-Pipeline;
Wellen-Checker ist kein Gate. Nachgewiesen (Details `TEST-REPORT.md`):
Tech-Suite 51/51 (inkl. 8 auditierter Checker-Negativfälle in strikter
Form, 0-Karten fail-closed, HOLD-Felder, gleiche Primär-/Sekundärrolle,
Alias-Familie, Retest-Zeit), Preflight-Self-Test ok, Lane-Self-Test
synthetisch grün (inkl. V1-Pilot-Ausschluss-Mechanik über Registry-Recount
und Draw-Guard-Verweigerung). Evaluator-Anschluss: Schwellen/Gate-Nenner
in `05-evaluation-contract.frozen.json`; G_hol über eigenen Validator.
ZIP-Layout-Test der Tech-Suite ist Teil der 51 Tests (CLI aus fremdem cwd).

## 8. Tasks autorieren + attestieren — `CLOSED_INPUT_PENDING`
Design eingefroren und maschinell erzwungen (`validate_tasks_key`):
Preflight je Deck 6 Mechanik / 8 Paare (4 gerichtet, 2 TIE, 2 OPEN),
Pilot je Deck 12 / 24 (12 gerichtet, L/R 6/6, 6 TIE, 6 OPEN), Chulane
12 Edges; typisierte Antwortvektoren, gerichtete Paare nur mit
`strict_dominance`, `a_side` für alle Rater identisch, keine doppelten
Task-IDs, Mechanik-`expected` exakt auf `answer_spec`.
`synthetic_example=true`, Platzhalter (`<…>`) oder fehlende Attestierung
(`attested_by` + `attestation_sha256`) = harter Stopp. **Rest:** echte neue
Aufgaben (keine V1/V2-Aufgaben) durch Koordinator autorieren und durch
eine frische Audit-Sitzung attestieren, die danach nicht ratet;
Schlüssel nur Koordinator, Hash ins Freeze-Manifest-Update.

## 9. Anker-Kriterien — `CLOSED` (Kriterien + Log-Format; Auswahl erst Stage 2)
Mechanismus-Kriterien, ohne Wellenwerte/Soll-Scores/Nutzung/Preis:
- **Schwach (6/Deck):** Oracle-Text ohne wiederholbaren Vorteil im
  Deckplan — z. B. nur einmaliger, eng bedingter Effekt ohne
  Karten-/Mana-/Board-Vorteil, oder Effekt, der im Referenzkontext
  regelmäßig ins Leere läuft; keine relevante Keyword-/Trigger-Engine.
- **Stark (6/Deck):** wiederholbarer, deckplanzentraler Mechanismus —
  TAM: wiederholbarer Walker-Wert/Loyalty-Engine oder Ramp+Advantage in
  einer Karte; Chulane: Landfall-/Kreaturen-Wiederholung oder
  Ramp+Advantage-Engine; jeweils ohne Zusatzkarte funktionsfähig.
Auswahl erst in Stage 2 aus dem Restpool (disjunkt zu Pilot/Preflight/
Task-Karten, deckübergreifend), Kriterienfilter vor SHA-Ordnung.
Auswahl-Log je Anker: `oracle_id, deck, label(weak|strong),
criteria_codes[], selector, checker, timestamp_utc` — **kein Score-Feld**;
Log + Kriterien werden vor Dispatch gehasht, Audit attestiert, dass keine
Score-Liste im Log steht. Labels nie in Rater-Pakete.

## 10. Pool-Recount + Registry — `CLOSED_INPUT_PENDING`
Verfahren + Code eingefroren (`registry_recount`): Kandidaten-Ledger,
V1∪V2-Pilot-IDs (48/Deck erwartet, Union nachrechnen), Dispositionen,
`wave_exposed` ohne Score (Score-Feld in Registry = Fehler), Pool je
Deck/Schicht, deckübergreifende ID-Überlappung zählen. Mindestpool:
≥15 je Schicht (Preflight 3 + Pilot 12); Anker/Task-Karten zusätzlich
disjunkt aus dem Gesamtpool — Reservierung schlägt fehl ⇒ Freeze-Stopp,
keine stille Umverteilung. Bekannte Ausgangszahlen (Audit): TAM 1.649 /
Chulane 6.329 Kandidaten vor Ausschlüssen; alte Preflight-Poolzahlen
(1.477/6.122) sind verworfen. **Rest:** Registry aus den eingefrorenen
Quelldateien bauen, Schichtpools ausweisen, Hash festhalten — die
Quelldateien liegen nicht in den zwei Basis-Ordnern dieser Lane und
wurden daher nicht geraten.

## 11. Isolation / Adjudikation — `CLOSED` (als Grenze akzeptiert + besetzt)
Isolation ist **attestiert, nicht technisch erzwungen** (Claude-Subagenten
mit Standing-Context/Toolzugriff; ChatGPT/Gemini nur mit
Temporary-Chat-/Memory-aus-Attest). Mitigation eingefroren: frische
Sitzung, genau ein Paket, kein Projektkontext, Web-/Tool-Verbot im
Prompt, Stopp+Melden bei erkannter Vor-Exposition, Provenienz je Sitzung
(Modell/Version/Effort wie angezeigt, sonst `unknown`; echte UTC-Zeiten).
Adjudikation: nie Blindrater dieser Stage/Deck; Stufe 1 blind zu
Komponenten/H/Rater-Identität, Stufe 2 Materialität (Vertrag §7,
hash-gebunden); Zweitprüfung Pflicht bei FAIL/AMBIGUOUS/Shared-Error und
H≥85/H≤20; Adjudikator-Familie ≠ Rater-Familie der Zeile (wo möglich),
Zweitprüfer-Familie ≠ Erst-Adjudikator; Koordinator adjudiziert keine
Slot-A-Zeilen allein. Dissens dokumentieren, nicht wegmitteln.
Besetzung: `03-staffing-cross-model.md`.

## 12. Klassifikations-Kappe — `CLOSED_OWNER_PENDING`
Mit der modellübergreifenden Besetzung ist **G1 (≥2 Familien) erfüllbar**
(3 Familien je Deck geplant), bleibt aber an Familien-Evidenz gebunden —
Alias/unbekannt zählt nie, sonst fällt die Kappe automatisch zurück.
**G12 bleibt `NOT_ESTABLISHED`** (kein Mensch, Owner entfallen, kein
synthetischer Ersatz) ⇒ kein `FULL_RELEASE_PASS`, keine Kalibrierung,
keine Tischmessung, kein Import/Promotion. Maximal erreichbar:
Pilot-Reliabilitäts-Diagnostik unter der pilot-frisch-Grenze (Punkt 1).
**Rest:** Owner-Entscheidung schriftlich, dass die Diagnostik unter
diesen Kappen läuft; keine nachträgliche Umdeklarierung.

# V2-Schema-Vertrag (Technik)

Kanonische, pfadunabhängige Toolchain. Alle Formate sind strikt: exakte
Feld-Allowlists, keine stillen Typkonversionen (`"50"`, `50.0`, `true` sind
niemals `int`), doppelte JSON-Keys werden abgelehnt, alle Fehler werden mit
IDs gesammelt. Schichten bleiben getrennt: `SCHEMA` ≠ `REFERENCE` ≠
`SEMANTIC` ≠ `PROVENANCE` ≠ `MANIFEST`/`RECEIPT`. Der Validator entscheidet
nie Semantik (`semantic_state: NOT_RUN`).

## Paket (`COMMANDER_BLIND_PACKET_V2`)

`schema, packet_id, deck (tam|chulane), model_id, packet_kind
(pilot|retest|pairs|mechanics|edges), oracle_source_date, guide,
guide_sha256, sources[]` plus `cards[]` (pilot/retest) oder `tasks[]`.

**Source-Registry** — jede Quelle: `source_id, kind
(card|commander|guide|rule_fact), oracle_id, fact_id, authority,
faces[{face_id, fields{feld: text}}], source_sha256` (Hash über den Rest).
Karten-Quellen tragen die Oracle-ID; Regel-Fakten eine `fact_id`. Guide- und
Oracle-Digests werden nachgerechnet.

**Claims** — `{claim_id, text, evidence}` mit Evidence exakt einer Form:
`{source_id, face_id, field, span}` oder `{fact_id, span}`. Der Span muss
wörtlich im gebundenen Feld stehen, ≥ 8 Zeichen (oder das ganze Feld) und
alphanumerisch sein. Freie `basis`-Strings und Zitate auf Karten ausserhalb
des Pakets sind Referenzfehler. In einer Rating-Zeile muss jeder Claim an
eine `kind="card"`-Quelle die bewertete Karte selbst zitieren
(`source.oracle_id == row.oracle_id`, sonst `CLAIM_CARD_MISMATCH`) — auch
zusätzlich zu einem gültigen Eigen-Claim und auch bei HOLD/EXCLUDED;
eine zweite Card-Quelle zur selben Oracle-ID ist
`DUPLICATE_CARD_SOURCE`. Commander-/Guide-/Regelfakt-Claims sind nur
Zusatzevidenz. Task-Antworten (pairs/mechanics/edges) haben keine
bewertete Kartenidentität und sind von der Identitätsbindung ausgenommen.
Bewertet wird zusätzlich fachlich im Semantik-Audit; die Bindung allein
beweist keine Richtigkeit.

**Bindung (zwingend, fail-closed)** — Jeder Validator-Einstieg
(`validate_answers`/`validate_packet`/`validate_rating_rows`/
`validate_task_rows`, CLI) verlangt die eingefrorene Erwartung
`expected_model_id` + `expected_deck` + `expected_kind` ohne Default;
CLI-Flags `--expected-model-id/--expected-deck/--expected-kind` sind
Pflicht. Fehlende/ungültige Erwartung ist ein Referenzfehler
(`EXPECTED_MODEL_ID_INVALID`/`EXPECTED_DECK_INVALID`/
`EXPECTED_KIND_INVALID`), Abweichung `MODEL_VERSION`/`DECK_MISMATCH`/
`PACKET_KIND_MISMATCH`. Die Erwartung stammt aus Vertrag/Laufplan, nie
aus dem geprüften Paket (sonst zirkulär). Der Report weist `binding`
(Erwartung + Paketwerte) und `binding_ok` aus; `STRUCTURE_OK` gibt es
nur bei Schema + Referenz + Bindung, Semantik bleibt `NOT_RUN`.

## Rating-Zeilen (JSONL)

Exakt: `model_id, oracle_id, oracle_digest, status, primary_role,
secondary_role, reason, notes{K1..K4}, claims, confidence, uncertainty,
components{K1,K2,K3,K4}, holistic, risk, table_sensitivity`.
Status `RATED|HOLD_RULES|HOLD_FACTS|EXCLUDED`; Nicht-RATED trägt **kein**
Score-Feld (alles `null`, Confidence `low`). RATED: K1/K2/K4 Vielfache von 5
in [0,100], K3 in [−40,40], Holistic dito, ≥ 1 Claim an die eigene Karte,
Rollen je Deck, TAM ohne Risk/Table, Chulane mit Risk + Six/Eight-Notizen.
Score = gewichtete Summe (TAM K1 .50/K2 .25/K4 .25/K3 .25; Chulane
.45/.25/.30/.375), Clamp [0,100], Half-up auf 5er-Raster. Abdeckung exakt:
fehlende/doppelte/zusätzliche Oracle-IDs sind Fehler. RATED verlangt
≥ 1 Claim an die eigene Karte (siehe Claims); HOLD/EXCLUDED dürfen
`claims=[]` tragen, vorhandene Card-Claims müssen aber die eigene
Karte zitieren.

## Task-Antworten (typed Vektoren)

- **pairs**: `{task_id, choice (A|B|TIE|CONTEXT|UNKNOWN), reason, claims}`.
  Die A/B-Position steht nur im Key (`a_side` je Rater); der Evaluator
  kanonisiert auf L/R. Gerichtete Fälle, TIE-Fälle und offene Trade-offs
  werden getrennt gezählt; TIE-only scheitert am Richtungs-Gate.
- **mechanics**: `{task_id, status (ANSWER|HOLD), answer, reason, claims}`;
  `answer` ist ein Objekt exakt nach dem eingefrorenen `answer_spec` des
  Tasks mit Typen `bool|int|cost|enum|condition_codes` (Kosten-Grammatik
  z. B. `{2}{R}{R}`). HOLD ⇒ `answer: null`.
- **edges**: `{task_id, status, answers, reason, claims}`; `answers` ist ein
  Objekt je Kontext (`"6"`, `"8"`), jeder Wert ein typed Vektor. String statt
  Objekt (V1-Fehler E01–E12) ist ein harter Schemafehler.

## Key (`REFERENCE_KEY_V2`, nur Koordinator, nie an Rater)

Je Deck: `pairs{task_id:{expected L|R|TIE|OPEN, strict_dominance,
a_side{rater_id:L|R}}}`, `mechanics{task_id:{expected: Vektor|null}}`,
`edges{task_id:{expected:{kontext: Vektor}|null}}`. `null` = undeterminiert:
getrennt berichtet, blockiert das Gate, solange der Vertrag es nicht
ausdrücklich erlaubt. Der Evaluator rechnet typisierte Antworten gegen den
Key nach; ein Audit-`PASS` auf falschem Wert ist selbst ein Semantikfehler.

## Run (`RATING_RUN_V2`) und Vertrag

`run_id, contract, key{file,sha256}, raters{deck:[…]}, adjudication{}`.
Rater: `rater_id, model_name, model_version, family, family_evidence,
effort, isolation_attested, independence_attested, outputs{tag:{file,
sha256, packet_file, packet_sha256, session_id, started_utc, ended_utc}},
semantic_audit{file,sha256}`. Alle Dateien liegen im Run-Verzeichnis
(Pfad-Escape = Fehler) und sind hashgebunden. Sitzungs-IDs global eindeutig;
echte UTC-Start-/Endzeiten Pflicht (mtime zählt nicht); Retest startet erst
nach Ende aller Haupt-Outputs plus Vertragsabstand (Default 24 h).
Familien werden normalisiert (Claude=Anthropic, GPT/ChatGPT=OpenAI,
Gemini=Google, …); ein Alias ist keine zweite Familie, unbekannte Familie
zählt nicht. Default-Vertrag = strenge V1-Minima (48 Pilot, ≥ 44 vollständige
Triaden, ICC(2,1) ≥ 0.80, Median ≤ 10, ≥15-Anteil ≤ 20 %, Retest-Median ≤ 5
und ≥ 10/12 innerhalb 10, Paar-Richtung/TIE je ≥ 80 %, ≥ 2 Familien);
kleinere Preflight-Grössen müssen vorab im Vertrag stehen und sind dann
sichtbar kein Vollpilot. `model_ids` je Deck muss der Vertrag einfrieren.

## Semantik-Audit und Adjudikation

Audit je Rater: `reviewer` (≠ Rater), `bound_output_sha256` exakt auf die
Rohdateien, `labels{tag:{id:PASS|HOLD|FAIL}}` und `details` mit Grund,
Quellen und `material_claims_checked ≥ Claim-Anzahl` bei PASS. Vollständige
Triade = alle RATED + alle PASS. Geflaggte Triaden (Spanne ≥ 15 oder
Adjudikations-Flags) brauchen ein gebundenes Adjudikationsfile, das exakt
diese IDs mit PASS + Grund auflöst.

## Gates (fail-closed)

Je Deck: `family_diversity, semantic_no_fail, mechanics, edges (Chulane),
pairs, agreement (vollständige + alle bewerteten Triaden), retest
(semantisch nutzbar; roh getrennt berichtet), sensitivity (OAT ±20 %),
adjudication`. Jeder Issue in irgendeiner Schicht, fehlender Nenner oder
fehlende Freeze-Bindung ⇒ kein Gate-PASS. Klassifikation:
`GATE_PASS_MANUAL_RELEASE_REQUIRED | HOLD_GATES_NOT_MET |
SINGLE_FAMILY_DIAGNOSTIC | FAIL_CLOSED`. Release bleibt immer
`BLOCKED_MANUAL_RELEASE_REVIEW`; Kalibrierung `NOT_ESTABLISHED`.

## Freeze und Receipt

`freeze-manifest.json` (`FREEZE_MANIFEST_V2`): relative POSIX-Pfade +
SHA-256 + Bytes aller Dateien (ausser Manifest selbst, `__pycache__`, `*.zip`)
plus Digest über die Eintragsliste. Verify meldet geändert/fehlend/extra/
Duplikat/unsicherer Pfad/Digest-Bruch. Das Receipt (`EVALUATION_RECEIPT_V2`)
bindet Run-ID, Freeze-Manifest-Hash, Vertrags- und Key-Hash, alle Paket-/
Roh-/Audit-Hashes und Sitzungen je Rater sowie das Ergebnis; Verify rechnet
die Bindung aus einer frischen Evaluation nach.

## Vollaudit-Fixes F01–F14 (2026-12-12, Lane A)

- **Facts/Source-Bindung (F01/F02):** `cards[].facts.oracle_id` muss exakt
  die äußere `oracle_id` sein. Card-Source-Faces werden aus den Facts
  abgeleitet: exakte `face_id`- und Feld-Gleichheit (`name, oracle_text,
  mana_cost, type_line, power, toughness, loyalty, defense`); erfundener
  Oracle-Text mit neu berechnetem `source_sha256` ist
  `SOURCE_FACTS_MISMATCH`. Guide-Source-Text muss exakt `packet.guide`
  sein. Keine Card-Source ausserhalb von `cards[]`
  (`SOURCE_CARD_NOT_IN_PACKET`). Extern registrierte Digests
  (`expected_oracle_digests`, `expected_source_sha256`, CLI
  `--expected-oracle-digests/--expected-source-sha256`) binden gegen
  Registry-/Freeze-Receipt; selbst neu berechnete Hashes sind keine
  Provenienz.
- **Blind-Allowlist (F03):** Facts nur objektive Kartendaten
  (`oracle_id, name, oracle_text, mana_cost, type_line, colors,
  color_identity, mana_value, power, toughness, loyalty, defense,
  keywords, layout, faces, produced_mana, legalities, hand/life_modifier`).
  Rekursiv verboten u. a. `previous_score`, Score/Rating/Band/Tier,
  Preis, Usage/Inclusion, Simulation, Owner, Wave. Unbekannte Facts-Keys
  werden abgelehnt (Allowlist statt Denylist).
- **Envelope/Session/Hash (F04–F07):** `session_key` muss eine der exakt
  57 eingefrorenen Sitzungen sein; Deck/Stage/Kind/Slot/Familie/Context/
  Model/Packet-Kind feldgenau gleich, Item-Anzahl = `n_items`.
  `packet_sha256` (kanonischer Paket-Digest) ist Pflicht und muss
  stimmen; `packet_bytes_sha256` bindet zusätzlich die Dateibytes.
  `verify_session_plan` vergleicht alle 57 Sitzungen feldgenau (kein
  `assert`, wirkt auch unter `python -O`) und liefert
  `content_sha256` des Plans.
- **G_hol (F08/F09):** Erwartungsmenge nicht leer, UUIDs, optional
  `expected_n` (6 Preflight / 24 Pilot); `reason`/`uncertainty` echte
  Strings, kein `str(None)`; `holistic: null` nur mit Grund +
  Uncertainty.
- **Tasks (F10/F11):** Attestierung extern gebunden
  (`expected_attestation_sha256` Pflicht, sonst fail closed; optional
  Attest-Bytes). Mechanics/Edges: nichtleere typed `expected`-Vektoren
  gegen gültige `answer_spec`; Paare: `expected` L/R/TIE/OPEN,
  `strict_dominance` echter Bool, `a_side` A/B/C identisch L oder R.
  Task-IDs und normalisierte Fragen global eindeutig über
  Decks/Stages/Kinds — keine Aufgabe doppelt in Preflight und Pilot.
- **Registry (F12):** Zeilen-Allowlist exakt `{deck, oracle_id, stratum,
  eligible, wave_exposed, exclusion_reason}`; UUID, echte Bools, Enums,
  Ausschluss-Konsistenz, Duplikate je Deck = Fehler. Vollständigkeit nur
  mit externem Ledger (`expected_ids_by_deck`), sonst
  `REGISTRY_LEDGER_UNBOUND` und Mindestmenge nicht erfüllt.
- **Familien (F13/F14):** Nur Registry-Familien zählen; erfundene
  Familien = unbekannt (0). Provider/Modell-Konflikt (z. B. Familie
  OpenAI, Modell „Claude X") = unbekannt/STOP, nie still die
  Modellfamilie. Unabhängigkeit wird nie aus Textlabels abgeleitet.

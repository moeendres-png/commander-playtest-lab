# Delta-Review Freeze-Staging v2 nach Fix-Lane (2026-12-12 21:36 CET)

Geprüft adversarial gegen Fresh-Eye
`fresh-eye-freeze-staging-2128.md` (FAIL, P1-1/P1-2, P2-1–P2-5,
P3-1–P3-3): `freeze-pr-staging-v2/` (repo-tree, paths.nul,
dateiliste-und-mapping.md, pr-body-entwurf.md, README.md).
Kein Push ausgeführt.

## Verdict: FAIL (eng — 2 Vor-Push-Punkte offen, Rest pushfertig)

Als **nicht aktivierter Freeze-Kandidat** ist das Paket inhaltlich
ehrlich und konsistent; offene v4-/Hans-Punkte sind benannt,
Merge erst nach Gates. Nicht pushfertig ist es nur, weil die
Disposition selbst zwei Punkte als „vor Push" offen markiert
(P2-2-Rest, P2-3) und der PR-Body diese Vor-Push-Bedingung
nicht nennt. Sobald Hans beide freigibt (oder redigiert wird)
+ frischer Claim-Check, ist das Paket ohne weitere Änderung
pushfertig.

## Blocker (vor Push, nicht erst vor Merge)

- **B-1 P2-2-Rest: Branch-Name mit Agentennamen.**
  Modellnamen sind entfernt (Scan: ChatGPT/Claude/Gemini/Codex
  0 Treffer; „…-Finalwahl" → „Finalwahl" in Pilot-Final +
  U-Pipeline, Diff gegen Quellen exakt nur Banner +
  Namensentfernung + Referenzkorrektur). Aber
  `phase-b-claim-check-2039.md:56` nennt weiter einen realen
  Branch mit Agentennamen; Disposition §5: „vor Push braucht
  es dafür eine ausdrückliche Freigabe oder eine redigierte
  Fassung — offen". Zweiter Treffer ist die Disposition
  selbst (§5, Zeile ~120), die den Namen zur Benennung
  wiederholt — bei Redaktion beide Stellen.
- **B-2 P2-3: Karten-Einzelnamen ohne Provenienz-Beleg.**
  Crosswalk nennt weiter konkrete Kartennamen mit
  Bracket-Zuordnung (u. a. 2 NOT_IN_CANDIDATES, 10
  Vorderseiten-, 2 Split-Vollnamen; Namen hier bewusst nicht
  wiederholt). Disposition §5: Herkunft (Signal-Union/
  Kandidatenmenge, nicht Sammlung) aus der Datei nicht
  belegt, „Vor Push: Provenienz belegen oder Namen
  redigieren — offen, Hans-/Provenienz-Entscheid nötig".
  Ein Paket, das selbst „vor Push nötig" schreibt, ist
  nicht pushfertig.
- **B-3 PR-Body nennt B-1/B-2 nur verharmlosend.**
  „belassene Karten-/Branch-Namen sind in der Disposition
  (§4/§5) ehrlich benannt" — verschweigt, dass dort eine
  Vor-Push-Freigabe/ein Hans-Entscheid verlangt wird.
  Fix ohne Paketänderung möglich: PR-Body um einen Satz
  ergänzen („Push erst nach Hans-Freigabe Branch-Name +
  Karten-Provenienz oder Redaktion, Disposition §5") —
  oder Freigabe einholen, dann ist der Satz hinfällig.

## Fresh-Eye-Disposition je Fund

- **P1-1 (Scope BR4/BR5/BR2): dispositioniert als offen,
  ehrlich.** Scope-Amendment (neu im Paket) setzt
  BR3/BR4/BR5 × 5P/6P = 12 Kontexte, BR2 raus
  (OUT_OF_PILOT_SCOPE/UNKNOWN, Evidenz nur archiviert,
  kein Budget/keine Poolung), BR1 nie, 4P/7P/8P UNKNOWN;
  Vorbereitung B3/B4/B5 + Disposition §1/§6 sagen klar:
  kein aktiviertes Design für BR4/BR5/5P (kein Rahmen,
  keine Δ-Verteilung, Power NOT_RUN, Sampler erzwingt
  weiter hart Bracket 3/6P — `sampler.py:198-202`
  verifiziert — Validator generisch Bracket 1–5,
  `ccer_validator.py:441,472,498`). Aktivierung nur
  v4.0.0 + Welle 0 + Hans-Go. Das ist genau die
  „nicht aktivierter Kandidat"-Lesart; P1-1 bleibt bis
  v4 offen und wird nirgends als geschlossen behauptet.
- **P1-2 (PR-Body): behoben.** PR-Body nennt Scope-Konflikt,
  offene P1 (Fresh-Eye FAIL, B1-Review FAIL mit 2 P1 nur
  als nicht aktivierter v4-Amendment-Entwurf), offene
  Hans-Entscheide (Matrix/Rahmen/Staffelung §5.4),
  Merge nur als Archivierung nicht aktivierten Stands
  oder nach v4, Gates NOT_RUN (nicht „CI-blockiert"),
  phase-b-tests 82/82 jetzt genannt (P3-2 mit behoben).
  Ausnahme nur B-3 oben.
- **BR5 wichtig / BR2 nicht wichtig: explizit, dreifach.**
  PR-Body §„Scope-Entscheid Hans 21:27/21:28" wörtlich:
  „Bracket 5 (BR5) ist wichtig … Bracket 2 (BR2) ist beim
  Karten-Rating nicht wichtig … Fokus BR3, BR4, BR5",
  inkl. 5P ausdrücklich Pilot-Scope. Amendment Kopf +
  §1.1/§1.2 gleichlautend („BR5 ist wichtig und
  ausdrücklich Pilot-Scope", „BR2 ist … nicht wichtig
  und wird aus dem Pilot-Scope genommen"). Disposition
  §1: „BR5 und 5P ausdrücklich wichtig/in Scope, BR2
  nicht wichtig, depriorisiert". Vorbereitung: B5
  ausdrücklich, B2 aus Pilot-Scope (Wort „wichtig" und
  5P-Scope fehlen dort, s. P3 unten).
- **P2-1 (Superseded-Banner): behoben.** Pilot-Final und
  Datenvertrag-Final tragen Banner im Kopf (Design B
  48/24/≥48/1.506 nur Historie, v3 §10.2 + Amendment
  maßgeblich; 2.0.0/q_P ≤ 0,5 inkl. 0 durch v3 3.0.0
  q_P ∈ (0; 0,5] ersetzt). Diff gegen Quelldateien:
  nur Banner + Modellname + Referenzkorrektur, keine
  stille Inhaltsänderung.
- **P2-2: teilweise** (Modellnamen raus, Branch-Name
  offen = B-1). „Lane D" im Vorbereitungstitel als
  Lane-Bezeichnung benannt, Umbenennung offen (P3).
- **P2-3: benannt, nicht geschlossen** (= B-2).
- **P2-4 (fehlende Referenzen): behoben als ehrlich
  extern.** Disposition §4 listet alle nicht enthaltenen
  Dateien (Vorregistrierung, Phase-A-Bericht,
  Datenvertrag-Entwurf, Entscheidungsvorlage, v1/v2,
  Datenabdeckung TAM/Chulane, Lane2-Datei); Pilot-Final-
  Kopf korrigiert („nicht in diesem Verzeichnis").
- **P2-5 (Notation): behoben.** PR-Titel/-Body,
  Amendment, Disposition §3: BR2–BR5 = Brackets,
  „Freeze B0–B4" = Arbeitspakete, BR5 ≠ 5P. Alttext mit
  bloßem B3/B4/B5 über Disposition lesbar.
- **P3-1 (Mapping-Summe): behoben.** 40 Dateien,
  823.937 B; Altfehler 777.481 (112 B zu niedrig)
  benannt. Eigene Nachrechnung: Summe exakt 823.937.
- **P3-3 (Claim-Check altert): benannt** (Disposition
  §4, PR-Body Merge-Bedingung frischer Claim-Check);
  vor Push ohnehin frisch zu fahren, kein Paketfehler.

## Konsistenz Amendment / Vorbereitung / Disposition

- Zahlen Amendment gegen Quellen (Datenabdeckung, nicht
  im Paket) verifiziert: TAM EDHREC BR2/BR3/BR4/BR5 =
  267/769/209/10, Archidekt 18/61/24/3, Kandidaten
  1.649, BR5 45 Karten außerhalb des Pools (330−285);
  Chulane EDHREC 556/763/697/232, Bezugsmenge 6.329,
  376/6.329 = 5,94 %. TAM BR5 evidenzleer (N = 10/3
  unter jeder Schwelle), alle 5P-Δ UNKNOWN — in
  Amendment §2/§4, PR-Body und Disposition gleich.
- Arithmetik nachgerechnet: 312 Items/Zelle/Commander,
  6 Zellen → 1.872 Items/Commander = 113,5 % der
  TAM-Bezugsmenge 1.649 (mit aktuellem Rahmen +
  Disjunktheit unerfüllbar, ehrlich benannt), Chulane
  29,6 %; Urteile 1.332/Zelle → 15.984 gesamt, Human
  4.320; Power 0,79^2/^6/^12 ≈ 0,62/0,24/0,06. Gates
  je Zelle unverändert aus v3 (G7 ≥ 44/48 =
  Triaden-Vollständigkeit, nicht Platzierung — gegen
  v3 §8.1 geprüft), keine Poolung, keine Gate-Senkung,
  keine Scorekorrektur.
- Vorbereitung ist älter als der 5P-Scope (Kopf ohne
  5P, Matrix 4P–8P UNKNOWN, Sitz-Option A „nur 6P"
  als Quellenempfehlung). Disposition §1.3 versöhnt
  das ausdrücklich (Scope = Amendment, Vorbereitung =
  Evidenz-/Design-Stand). Kein Widerspruch im Paket,
  aber die Vorbereitung allein gelesen verengt den
  Scope — P3, kein Blocker, weil Leseordnung bindend
  vorangestellt ist.
- Crosswalk „Union B2–B5, 380 distinkt" bleibt als
  historische Zählung stehen; Amendment §1.2 deckt das
  (BR2-Evidenz archiviert/deskriptiv, nie gepoolt).

## Mechanik / Secrets (eigene Prüfung)

- **paths.nul 40/40 deckungsgleich:** 40 Pfade, 3.466 B,
  NUL-delimitiert mit abschließendem NUL, keine
  Duplikate, Menge = repo-tree exakt, Reihenfolge =
  Mapping-Reihenfolge; alle Pfade nur unter
  `docs/analysis-reports/ccer-v3-phase-b-freeze-2026-12-12/`,
  nur neue Dateien.
- **Mapping:** 40/40 SHA-256 + Einzelgrößen verifiziert,
  Summe 823.937 B.
- **Dateigrößen:** max. 67.889 B (Methodenfreeze v3),
  alle 40 < 128 KB, alle UTF-8-Text (push-files-tauglich).
- **Tests auf gestagter Kopie (/tmp) ausgeführt:**
  b2-validator 53 passed (+95 Subtests), b3-tooling
  60 passed, b4-harness 83 passed, phase-b-tests
  82 passed — exakt PR-Body-Zahlen, synthetisch.
- **Secrets/PII-Scan:** 0 E-Mails, 0 Token-/Key-Muster,
  0 Private Keys, 0 lokale Pfade; custodian_secret/
  seed_file sind Parameter-/Dateinamen ohne Werte.
  „Hans" als Entscheider, Repo-/Branch-Namen (B-1).

## P3 (nicht blockierend)

- Staging-README nicht auf neuen Stand gebracht (kein
  Scope/Disposition/40 Dateien; Claim-Stand ~21:10).
  Wird nicht gepusht, kann die Push-Lane aber
  fehlleiten — vor Push aktualisieren oder ignorieren
  vermerken.
- Vorbereitungstitel „(Lane D)" + B3/B4/B5-Notation
  statt BR3/BR4/BR5; über Disposition §3/§5 gedeckt.

## Fazit

Inhaltlich PASS-reif als nicht aktivierter Freeze-
Kandidat: P1-1/P1-2 ehrlich dispositioniert, BR5
wichtig/BR2 nicht wichtig explizit in PR-Body,
Amendment und Disposition, Mechanik 40/40 sauber.
FAIL nur wegen B-1/B-2/B-3: Hans-Freigabe Branch-Name
+ Karten-Provenienz (oder Redaktion beider) und ein
ehrlicher Vor-Push-Satz im PR-Body, dazu frischer
Claim-Check — dann pushfertig, Merge weiter erst nach
quality+security+infrastructure grün am exakten Head.

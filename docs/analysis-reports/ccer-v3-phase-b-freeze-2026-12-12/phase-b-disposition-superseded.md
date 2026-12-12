# CCER Phase B — Disposition: Superseded, Notation, Referenzen, Namen

Stand 2026-12-12, nach Fresh-Eye-Review des Freeze-Staging v2
(FAIL, P1-1/P1-2, P2-1 bis P2-5). Diese Datei ist die
verbindliche Leseordnung für dieses Paket. Sie aktiviert nichts:
**Pilot NOT_RUN, Produktion BLOCKED, Kalibrierung
NOT_ESTABLISHED, alle Gates NOT_RUN, UNKNOWN ≠ PASS.** Keine
Scorekorrekturen, keine Gate-Senkung, keine Poolung.

## 1. Leseordnung / Geltungsschichten

1. **Scope-Schicht (verbindlich, nicht aktiviert):**
   `phase-b-b5-scope-amendment.md` — Hans-Scope 2026-12-12
   21:27/21:28: Pilot-Scope **BR3/BR4/BR5 × 5P/6P** (12 Kontexte,
   2 Commander), **BR5 und 5P ausdrücklich wichtig/in Scope**,
   **BR2 nicht wichtig, depriorisiert und aus dem Pilot-Scope**
   (`OUT_OF_PILOT_SCOPE`/UNKNOWN, Evidenz nur archiviert),
   BR1 nie in Scope, 4P/7P/8P UNKNOWN. Ersetzt die
   Scope-Festlegungen in Methodenfreeze v3 §3/§7/§8 und
   Pilot-Final §1.2/§2.1, soweit sie den Piloten auf
   Bracket 3 × 6P begrenzen. Formeln/Schwellen unverändert.
2. **Methoden-Schicht (nicht aktiviert):**
   `phase-b-b1-methodenfreeze-v3.md` (3.0.0) — Design-A-Umfänge,
   Gates, Missing-/Blindheitsregeln. Sein Pilot-Scope
   (nur Bracket 3 × 6P) ist durch Schicht 1 ersetzt, nicht
   mehr allein maßgeblich.
3. **Vorbereitung (kein Amendment, keine Freigabe):**
   `phase-b-pilot-vorbereitung-b345.md` — Checklisten je
   Bracket 3/4/5. Wo sie 5P/Bracket 4/Bracket 5 als UNKNOWN
   führt, ist das der **Evidenz-/Design-Stand**, keine
   Scope-Ausschließung: Scope ist Schicht 1, belegt ist heute
   nur Bracket 3 × 6P. Ihre B2-Zeile („aus Pilot-Scope")
   deckt sich mit Schicht 1.
4. **Historie/Herkunft:** alle übrigen Dateien, soweit unten
   nicht als superseded markiert. Tooling
   (`b2-validator/`, `b3-tooling/`, `b4-harness/`,
   `phase-b-tests/`) ist synthetisch getestet, bildet aber
   den neuen Scope noch **nicht** ab (Sampler erzwingt hart
   Bracket 3/6P, Validator lässt generisch Bracket 1–5 zu) —
   Anpassung ist v4-Arbeit, kein Beleg für BR4/BR5/5P.

**Aktivierung** des Gesamtstands nur eingearbeitet in eine
neue Hauptversion **v4.0.0** (v3 §2: Kontext-/Parameteränderung
= neue Hauptversion) nach Fresh-Eye-Review ohne offene P1 +
grünen Pflicht-Gates am exakten Head + **ausdrücklichem
Hans-Go**. Dieses Paket allein startet keinen Piloten und
hebt BLOCKED nicht auf.

## 2. Superseded Dokumente (P2-1)

| Dokument | Superseded in | Ersetzt durch | Verbleib |
|---|---|---|---|
| `phase-b-pilot-final.md` („Pilot Finalwahl", Design B: 48/24/≥48, Triaden-Gate ≥44/48, 1.506 Einheiten, nur 6P) | Umfänge + Scope | v3 §10.2 (Design A) + Scope-Amendment (BR3/BR4/BR5 × 5P/6P, BR2 raus) | Historie/Herkunft der Design-B-Zahlen; Banner im Dateikopf |
| `phase-b-datenvertrag-final.md` (Freeze-ID `CPL-CCER-V3-HYBRID/2.0.0`, `q_P ≤ 0,5` inkl. 0) | Version + `q_P`-Detail | v3 3.0.0 mit `q_P ∈ (0; 0,5]`; Scope: Scope-Amendment | Herkunft des Datenvertrags; Banner im Dateikopf; allein kein aktivierter Vertrag |
| Methodenfreeze v1/v2 (nicht im Paket) | vollständig | v3 (3.0.0) | nur externe Historie (§4) |
| Scope „nur Bracket 3 × 6P" in v3/Pilot-Final/Tooling | Scope | Scope-Amendment §1 | als Altstand lesbar, nicht maßgeblich |

Nicht superseded, aber **offen**: die 2 B1-P1 aus
`reviews-2026-12-12/review-b1-v3.md` (FAIL) sind nur in
`phase-b-b1-methodenfreeze-v4-amendment-entwurf.md`
dispositioniert — **Entwurf, nicht aktiviert**, keine
v4-Vollversion. Ebenso offen: Hans-Bestätigung der
Matrix-Lesart/Rahmen-Weg/Staffelung (Scope-Amendment §5.4),
Welle-0-Feasibility je Zelle inkl. Power-Simulation
(NOT_RUN), Tooling-Anpassung auf 12 Kontexte + BR2-Ausschluss,
Roster. TAM BR5 (EDHREC N = 10, Archidekt N = 3) und alle
5P-Δ sind heute UNKNOWN/INSUFFICIENT — nicht durch
Nachbarzellen geheilt.

## 3. Notation: BR ≠ Arbeitspaket (P2-5)

- **`BR2`–`BR5` = Bracket 2–5.** In neuem Text immer so
  schreiben; Alttext mit bloßem „B3/B4/B5" meint je nach
  Datei Bracket oder Arbeitspaket und ist im Zweifel über
  diese Disposition zu lesen.
- **Arbeitspakete „Freeze B0–B4"** (B0 Ledger/Export,
  B1 Methodenfreeze, B2 Datenvertrag/Validator,
  B3 Zeichnung/Blindheit/Tooling, B4 Statistik/Harness)
  sind **keine Brackets**: „Freeze B3" ≠ Bracket 3,
  „Freeze B4" ≠ Bracket 4. Dateinamen `phase-b-b3-*`/
  `phase-b-b4-*` und PR-Titel „B0–B4" meinen Arbeitspakete.
- **`4P`–`8P` = Tischgröße** (Spielerzahl), eigene Achse:
  BR5 ≠ 5P. Eine Zelle ist erst durch Commander + Bracket +
  Tischgröße + Strategie + Snapshot definiert; keine Poolung
  über irgendeine Achse.

## 4. Fehlende Referenzen — ehrlich extern (P2-4)

Folgende in Paketdateien zitierte Dateien sind **nicht** in
diesem Paket enthalten; Verweise darauf laufen im
Zielverzeichnis ins Leere und sind als externe Historie/
Eingabe zu lesen, nicht als Paketbestandteil:

- `phase-b-pilot-vorregistrierung.md`, `phase-a-bericht.md`
  (Pilot-Final nannte fälschlich „in diesem Verzeichnis" —
  im Kopf korrigiert), `datenvertrag-entwurf.md`,
  `phase-b-entscheidungsvorlage.md`, Methodenfreeze v1/v2.
- `datenabdeckung-tam.md`, `datenabdeckung-chulane.md`
  (Quellen des Scope-Amendments, nicht im Paket) sowie
  `lane2-chulane-uok-diskrepanz.md` (U-Pipeline-Grundlage).
- Claim-Check-Dateien (`phase-b-claim-check-2039.md`,
  `reviews-2026-12-12/claim-check-live-2026-12-12-2110.md`)
  frieren PR-Stände von ~21:10 CET ein und altern; vor
  jedem Push ist ein frischer Claim-Check nötig (P3-3).

Ob diese externen Dateien in einem Folgepaket mitgeliefert
werden, ist offen und wird hier nicht unterstellt.

## 5. Karten-Einzelnamen / Namens-Redaktion (P2-2, P2-3)

- **Frühere Modellbezeichnung entfernt:** Die modellbenannte
  „…-Finalwahl" in
  `phase-b-pilot-final.md` und `phase-b-u-pipeline-final.md`
  durch „Finalwahl" ersetzt (0 Treffer im Paket, ohne
  Sinnverlust). „Lane D" im Titel der Pilot-Vorbereitung
  ist eine Lane-, keine Modellbezeichnung; Datei wurde
  wortgleich übernommen, Umbenennung offen.
- **Branch-Name redigiert (bewusste Redaktion, keine
  wortgleiche Übernahme):** `phase-b-claim-check-2039.md`
  nennt den realen Branch nur noch neutral als
  „Audit-Branch" (SHA `e55fbfe9` unverändert); der
  ursprüngliche Branch-Name mit Namensbestandteil ist
  entfernt. Die Claim-Aussage des Checks (kein
  CCER-Phase-B-Claim durch diesen Branch) bleibt
  unverändert; der Originalname ist in diesem Paket
  bewusst nicht mehr nachlesbar.
- **Karten-Einzelnamen im Crosswalk redigiert (bewusste
  Redaktion, keine wortgleiche Übernahme):**
  `phase-b-b0-rest-229-230-crosswalk.md` enthielt konkrete
  Kartennamen mit Bracket-Zuordnung (u. a. die 2
  `NOT_IN_CANDIDATES`-Fälle der Signal-Union, 10
  Vorderseiten-Fälle, 2 Split-Vollnamen,
  Quarantäne-/Whole-and-Face-Namen, 7 weitere
  `NOT_IN_CANDIDATES`-Fälle des Inclusion-Slice). Herkunft
  (Signal-Union/Kandidatenmenge, nicht Sammlung) ist aus
  der Datei nicht belegt; deshalb sind alle
  Karten-Einzelnamen dort durch neutrale Platzhalter-IDs
  ersetzt (`S-…`/`F-…`/`Q-…`/`N-…`, Einzel-IDs als
  `OID-…`/`SID-…`). Zahlen, Join-Klassen, Zähler und
  num/potential-Werte sind unverändert. Ehrliche Grenze:
  Einzelkarten-Nachrechnung ist in dieser Fassung bewusst
  nicht möglich; sie braucht die unredigierte Quelle mit
  Provenienz-Beleg außerhalb dieses Pakets. Die Zuordnung
  Platzhalter → Kartenname ist nicht Teil des Pakets.
  Derselbe Split-Platzhalter `S-01` steht in
  Methodenfreeze v3 §9.1 (Crosswalk-Zitat).
  Commander-Kürzel TAM/Chulane sind Scope und bleiben.
  Nicht Teil dieser Redaktion: die
  Quarantäne-Konfigurationsnamen der
  Ledger-/Pipeline-Definition (§6.4-Initialliste in
  `phase-b-b0-ledger-schema.md`,
  `phase-b-u-pipeline-final.md`,
  `phase-b-b0-neuexport-spezifikation.md`) bleiben als
  definierte Konfiguration bestehen.
- Keine Secrets/PII im Paket (Fresh-Eye-Scan); „Hans" kommt
  als Entscheider vor.

## 6. Offene P1 (nicht durch diese Datei geschlossen)

- **P1-1 (Scope-Design):** BR4/BR5/5P haben Scope
  (Amendment) und Vorbereitung, aber kein aktiviertes
  Design: kein Rahmen, keine Δ-Verteilung, keine Power,
  Sampler/Validator nicht angepasst. Schließung nur per
  v4.0.0 + Welle 0 + Hans-Entscheiden (Amendment §5.4/§7).
- **P1-2 (PR-Text):** durch ehrlichen PR-Body adressiert
  (Scope-Konflikt + offene B1-P1 benannt, kein
  Selbstwiderspruch); Merge nur als ausdrücklich nicht
  aktivierter Stand oder nach v4 — Entscheid offen.
- B1-P1-1/B1-P1-2: nur v4-Amendment-Entwurf, nicht aktiviert.

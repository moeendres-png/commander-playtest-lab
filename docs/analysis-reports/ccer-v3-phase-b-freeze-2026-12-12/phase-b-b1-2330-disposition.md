# CCER Phase B / B1 — Claim-Check (live) + #2330-Review und Disposition

Stand: 2026-12-12 20:49 CET. Repo `moeendres-png/commander-playtest-lab`
(privat). Weg: Token-Helper `gh.py`, nur Reads (keine Kommentare,
kein Code, kein Merge). Kein 429 aufgetreten; Regel Pause+Retry
wäre angewendet worden. Produktion BLOCKED, Pilot NOT_RUN.

## 1. Live-Claim-Check PRs #2320–#2333+

Gegenüber `phase-b-claim-check-2039.md` (20:46 CET) **unverändert**:

| Größe | Stand (live gelesen 20:47–20:49 CET) |
|---|---|
| Main | `7e24e108254569dded323a5cbea520610f893d23` |
| Offene PRs | **11**: #2320, #2322, #2324 (Draft), #2325, #2326, #2327, #2328, #2329, #2330, #2331, #2332 — alle Basis `main@7e24e108`, nur #2324 auf älterer Basis `b03b2c72` |
| #2333 | Geschlossen, nicht gemergt (Draft, Head `87a497d4`, Duplikat von #2331) |
| #2334/#2335 | Existieren nicht (404) — kein neuer PR seit dem Claim-Check |
| #2330 | Offen, Head `d77e6853`, Branch `docs/ccer-v3-phase-a`, `mergeable=true / mergeable_state=blocked`, 14 Dateien, +5.523/−0, 1 Kommentar (Adjudikation `7658465809`), 0 Review-Kommentare |
| Checks | Kein offener PR grün (Claim-Check 20:46; Check-Runs per Token nicht lesbar, 403 — nicht als grün gewertet). Bis #2331 (Self-hosted-Runner) gemergt ist, bekommt kein Phase-B-PR grüne Pflicht-Checks |

Claim-Konsequenz für B1: Der B1-Freeze-Raum ist **frei** (kein
Branch/PR/Issue mit B1-Freeze), aber der Entwurfsraum ist durch
#2330 geclaimt. Deshalb: neue Dateien (`phase-b-b1-*.md`), keine
Edits in #2330-Dateien, kein Doppelbau. Lokal existierte bereits
`phase-b-b1-methodenfreeze-v1.md` (19:42); diese Lane hat sie
**reviewt statt gedoppelt** und die Abweichungen zur Adjudikation
als neue Version `phase-b-b1-methodenfreeze-v2.md` (2.0.0)
geschlossen (Änderungsliste dort §11).

## 2. Review #2330 (statt Doppelung)

**Inhalt:** 14 neue Dateien unter
`docs/analysis-reports/ccer-v3-phase-a/` (+5.523/−0, nur
Hinzufügungen): Phase-A-Bericht, Methoden-/Datenvertrag-Entwürfe,
Pilotvertrag Phase B, Datenabdeckung TAM/Chulane, Lineage-/
Quellen-Audit, Nachrechnung, Variantenvergleich, Negativtests
(3 Code-Dateien). Lokale Kopien liegen in diesem Verzeichnis.

**Stärken:** Vollständige Phase-A-Historie mit Provenienz;
Negativtests als ausführbarer Anker; PR-Text benennt ehrlich
„Owner-Entscheid offen, keine Produktion".

**Befunde (P1 = merge-blockierend für eine Übernahme als Stand):**

1. **P1 — Inhaltlich durch die Adjudikation überholt.** Der
   PR-Stand enthält die offenen Optionen (Δ-Kappe ±8, U
   positive-only vs. symmetrisch, `G = H` vs. `G = null`,
   P-Minimum 200, Tisch-Transfer-Faktoren). Die Adjudikation im
   eigenen PR-Kommentar `7658465809` entscheidet sie alle anders
   (Δ-Clip ±4, U bedingt symmetrisch, `G = null`/BLIND_ONLY,
   P ≥ 300/Arm + Qualitätsdeckel 0,5, strikte Tischtrennung,
   H Balanced 0,45/0,25/0,30/0,30). Ein Merge ohne
   Superseded-Kennzeichnung würde überholte Verträge als
   Repo-Stand etablieren, die später zitiert werden.
2. **P1 — Keine grünen Gates.** `mergeable_state=blocked`, CI am
   exakten Head `d77e6853` nicht grün (Claim-Check: failure,
   Minuten erschöpft). Kein Merge ohne Fresh-Eye + grüne
   Pflicht-Checks (quality, security, infrastructure) am exakten
   Head — gilt auch für reine Doku-PRs.
3. **P2 — Kein Fresh-Eye-Review.** 0 Review-Kommentare; der einzige
   Kommentar ist die Adjudikation, ausdrücklich „NOT a review
   PASS or release".
4. **P2 — Negativtests kodieren den alten Stand** (u. a.
   `G = H`-Lesart); als Historie wertvoll, als B2-Grundlage nur
   nach Anpassung an B1 v2 verwendbar.

Kein Befund gegen die Phase-A-Arbeit selbst: Als Bericht ist #2330
solide; das Problem ist allein sein Status als unmarkierter,
überholter Vertragsstand.

## 3. Disposition — Optionen und Empfehlung

| Option | Wirkung | Bewertung |
|---|---|---|
| **A. Jetzt mergen** | Phase-A-Archiv in Main | **Abgelehnt.** Gates rot/blocked, kein Fresh-Eye, überholte Optionen ohne Kennzeichnung in Main (Befunde 1–3) |
| **B. Offen halten als Anker, später als überholt schließen** | #2330 bleibt Referenz für Adjudikation + Phase-A-Historie; Nachfolger-PR (B1 v2 + B2) zitiert Kommentar `7658465809` und Source-Lock; nach dessen Merge wird #2330 mit Verweis geschlossen, nicht gemergt | **Empfehlung** |
| **C. Als Historie mergen mit Superseded-Banner** | Wie A, aber jede Vertragsdatei mit „überholt durch B1 v2 / Adjudikation"-Kopf und PR-Text aktualisiert | Nur falls Hans das Phase-A-Archiv in Main will; dann erst nach Banner-Amendment durch die #2330-Lane, Fresh-Eye und grünen Gates am neuen Head |
| **D. Sofort schließen** | Claim-Raum frei | Abgelehnt: verliert den sichtbaren Anker der Adjudikation, solange kein Nachfolger gemergt ist; Schließen ist später jederzeit möglich |

**Empfehlung: Option B.** Konkret:

1. #2330 jetzt **nicht mergen, nicht editieren, nicht schließen**
   (Claim der Phase-A-Lane respektieren; diese Lane hat nur
   gelesen).
2. B1 v2 (`phase-b-b1-methodenfreeze-v2.md`) geht ins
   Fresh-Eye-Review; danach B0-Rest und B2 als neue Dateien/PR,
   der Kommentar `7658465809` und den Source-Lock (Main
   `7e24e108`, #2325 `6f4030ab`, #2330 `d77e6853`) zitiert.
3. Sobald der Nachfolger mit grünen Gates gemergt ist, #2330 mit
   Schließ-Kommentar („Phase A, durch Adjudikation + B1 v2
   überholt, Nachfolger #NNNN") schließen. Die Phase-A-Dateien
   bleiben über den geschlossenen PR und die lokalen Kopien
   zitierbar.
4. Falls Hans stattdessen Option C wählt: Banner-Amendment ist
   Sache der #2330-Lane (kein Fremd-Edit in geclaimte Dateien),
   danach Fresh-Eye + Gates am neuen Head, serieller Merge.

Entscheid liegt bei Hans; diese Datei ist die Empfehlung, keine
ausgeführte Aktion. Es wurde nichts an GitHub verändert.

## 4. Merge-Gate-Checkliste (für #2330 wie für jeden B1-PR)

- [ ] Fresh-Eye-Review (frischer Kontext, adversarial) ohne offene P1
- [ ] quality + security + infrastructure grün am **exakten** Head
      (Shadow ist kein Gate; `in_progress` zählt nicht)
- [ ] Base-Drift geprüft (Main seit Branch-Erstellung bewegt?)
- [ ] Guard-Tests für geänderte Dateien gelaufen und benannt
- [ ] Kein Produktions-/Score-Anspruch im PR-Text; Produktion BLOCKED

Aktueller Stand aller Punkte für #2330: **nicht erfüllt** (Head
`d77e6853`, blocked, 0 Reviews). Für B1 v2: lokal, noch kein PR,
Fresh-Eye ausstehend.

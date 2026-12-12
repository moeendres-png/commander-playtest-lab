# Checkliste Rating-Readiness — Verantwortlichkeit + Blocker

Stand 2026-12-12. **Pilot NOT_RUN, Produktion BLOCKED.** Kein Schritt
wird als erledigt markiert, der nicht belegt ist; UNKNOWN bleibt
UNKNOWN. Verantwortlichkeiten, die noch niemand übernommen hat, stehen
als **UNBESETZT/UNKNOWN** — sie werden hier nicht still zugewiesen.

Rollen: **Hans** (Scope, Go/No-Go, Produktion) · **Freeze-Autor/Lane**
(v4, Rahmen, Tooling) · **Fresh-Eye-Reviewer** (unabhängig, frischer
Kontext) · **Custodian** (Seed/Holdout-Verwahrung, ≠ Analyse) ·
**Analyse** (Auswertung, ≠ Custodian) · **Rater** (≥3 Modelle, ≥2
Familien) · **Human-Experten** (2 + 1 Adjudicator je Zelle).

## A. Freeze-Merge

- [ ] Hans-Entscheide Amendment §5.4: (a) Matrix-Lesart
      BR3/BR4/BR5 × 5P/6P, (b) Rahmen-Weg, (c) Staffelung/Budget
      — **Verantwortlich: Hans. Blocker für alles Weitere.**
- [ ] v4.0.0-Vollversion: 12 Kontext-IDs, Rahmen je Zelle,
      Rubrikwortlaut 5P/BR4/BR5, Strategie/Snapshot je Zelle,
      sitz-unbekanntes U protokollarisch entschieden, Design A/B
      endgültig, Human-Variante (2+Adjudicator), Paare-Partition- und
      Median-Differenz-Widerspruch geklärt
      — Freeze-Autor. Blocker: §5.4-Entscheide.
- [ ] B1↔B2-Reconciliation + Validator-Config-Form (§10.5) kanonisch
      entschieden (Hash-Vergleichbarkeit) — Freeze-Autor.
- [ ] Fresh-Eye-Review v4 ohne offene P1 — Reviewer (unbesetzt).
- [ ] CI grün auf exaktem Freeze-Head (quality/security/
      infrastructure, soweit anwendbar) + Tooling-Tests grün am
      eingefrorenen Skript-Hash — Freeze-Autor/CI.
- [ ] **Hans-Go für genau diese Zellen/Design** — Hans. Ohne Go kein
      Start, auch bei grüner CI. Produktions-Go getrennt.

## B. Welle 0 — Feasibility je Zelle (keine Urteile)

- [ ] Rahmen je Bracket/Zelle gebaut, gezählt, gehasht (BR5-Rahmen
      neu; TAM 1.649/Chulane 6.329 sind BR3-Mengen, keine
      BR4/BR5-Universen) — Freeze-Autor. Blocker: TAM-BR5-Δ heute
      UNKNOWN (EDHREC N=10, Archidekt N=3).
- [ ] Δ-Klassen-Aggregate + `effective_n`-Machbarkeit je Zelle
      (U ≥100, P ≥300/Arm, Q ≥2 unabhängig; exakter Join inkl.
      `pod_size`) — Analyse. Blocker: keine U-Kohorte trägt
      Tischgröße → 5P-Δ UNKNOWN; Chulane-BR5-Provenienz offen.
- [ ] Disjunktheits-Arithmetik geschlossen: 1.872 Items/Commander
      vs. TAM-Rahmen 1.649 (113,5 %) — Rahmen-Neubau oder
      Scope-/Staffelungsentscheid mit engerem Claim; **keine
      Quoten-/Gate-Senkung** — Hans + Freeze-Autor.
- [ ] Power-Simulation je Zelle mit eigener Δ-Verteilung
      (NOT_RUN) inkl. Mindest-n_eff + Eskalationsweg bei
      Nicht-Entscheidbarkeit — Analyse.
- [ ] Ergebnis je Zelle protokolliert: ziehbar / HOLD / UNKNOWN
      mit Grund — Analyse. Nicht ziehbare Zelle bleibt UNKNOWN und
      wird von Nachbarzellen nicht geheilt.

## C. Tooling auf 12 Kontexte

- [ ] Sampler: BR4/BR5/5P ziehbar, BR2 ausgeschlossen; heute hart
      BR3×6P (Trockenlauf-Scope-Probe: BR4/BR5/5P/BR2 = HOLD)
      — Freeze-Autor. Known-Positive-Tests je neuer Zelle Pflicht.
- [ ] Blindpaket-Allowlist/Deny-Scan, `item_id`, Access-Log,
      Zustandsautomat auf neue Kontexte geprüft — Freeze-Autor.
- [ ] Harness: Paar-Gates + G6 gebaut oder als UNKNOWN berichtet;
      E7-±20 %, Paar-Konkordanz, BH-Familie entschieden/gebaut
      — Freeze-Autor. Heute NOT_BUILT/UNKNOWN (Paare, G6).
- [ ] Validator: Transfer-Sensitivität implementiert+etikettiert
      oder Läufe ausdrücklich nicht als `-TRANSFER-SENS` berichtet
      — Freeze-Autor.
- [ ] Trockenlauf Validator→Sampler→Harness je neuer Zelle
      synthetisch grün + deterministisch (Vorbild:
      `dry_run_synthetic.py`, heute nur BR3×6P) — Freeze-Autor.

## D. Ziehung + Blindheit (erst nach A–C je Zelle)

- [ ] Gemeinsamer Ziehungsplan aller 12 Kontexte vor erstem Urteil;
      Oracle-IDs global disjunkt, Overlap am echten Rahmen
      nachgezählt — Custodian + Analyse (getrennt).
- [ ] Custodian benannt (≠ Analyse), Seed-Geheimnis ≥16 Byte,
      nur Commitments im Protokoll — **Custodian UNBESETZT**.
- [ ] Ziehung reproduziert (bitidentischer Ergebnis-Hash),
      Ersatzlisten versiegelt, Holdout-Δ-Quoten 30/42/24/24 je
      Zelle erfüllt oder HOLD — Custodian.
- [ ] Rater-Set eingefroren (≥3, ≥2 Familien, Versionen,
      Prompt-/Rubrik-Hash), Sitzungsstruktur, kein Retrieval
      — **Rater UNBESETZT**.
- [ ] Preflight-/Regel-Items + Antwortschlüssel versiegelt;
      HOLD-/Abbruch-Kriterien bestätigt — Custodian + Analyse.

## E. Blindurteile + Human-Holdout

- [ ] Wellen je Zelle: Regel 24 → Methode 48 → Kalibrierung 120 →
      Retest 12 (≥24 h) + Paare 60; >5 % fehlend = HOLD, keine
      Imputation — Rater, Aufsicht Analyse.
- [ ] Human-Holdout je Zelle: 2 Experten + 1 Adjudicator, blind,
      vollständig (120 + 60 Paare) — **Experten UNBESETZT**;
      fehlend ⇒ Zelle UNKNOWN.
- [ ] Holdout-Versiegelung/Access-Log lückenlos; Entblindung
      genau einmal aus festem Zustand — Custodian.
- [ ] Blindheitsvorfälle/HOLDs je Zelle berichtet, nicht
      weggepoolt — Analyse.

## F. Gates + Bericht

- [ ] G1–G7 + MAE je Zelle mit unveränderten Schwellen/Floors
      (ICC ≥0,80; Median ≤10; ≥15-Anteil ≤20 %; Retest ≤5 und
      ≥10/12; G6=0; G7 ≥44/48; MAE M≥1,0 + untere 95-%-Grenze >0,
      Floors n_c≥72, Δ≠0≥36) — Analyse, Skripte versioniert+Hash,
      vor erster Bewertung synthetisch geprüft.
- [ ] Statustabelle aller 12 Kontexte (PASS/FAIL/UNKNOWN/NOT_RUN
      je Gate, Zähler/Nenner); gepoolte Werte nur deskriptiv
      etikettiert; Negativ-/Null-Ergebnisse mit denselben Zahlen
      — Analyse.
- [ ] Claim-Ebene eingehalten (Zelle/Bracket/Tischgröße/Scope nur
      bei vollständigem PASS der zugehörigen Zellen) — Analyse +
      Fresh-Eye-Reviewer.

## G. Produktion

- [ ] **Gesondertes Hans-Go** nach bestandenen Gates +
      vollständigem Human-Holdout je Zelle — Hans. Vorher BLOCKED,
      auch bei 12/12 PASS.
- [ ] Applied Run reproduzierbar (Generator, Eingaben, Hashes,
      Freeze-/Config-Version, eine reine Δ-Funktion); H/Δ/G
      getrennt, `BLIND_ONLY` statt G=H; keine Scorekorrekturen
      — Freeze-Autor/Analyse.

## Blocker-Kurzliste (heute)

1. Hans-Entscheide §5.4 + v4.0.0 + Fresh-Eye + CI + Hans-Go (A).
2. TAM-BR5-Rahmen/Δ UNKNOWN; 5P-Δ UNKNOWN (keine Tischgrößen-
   Evidenz); TAM-Rahmen-Arithmetik 1.872 > 1.649 (B).
3. Sampler nur BR3×6P; Paar-Gates/G6 nicht gebaut (C).
4. Custodian, Rater, Human-Experten unbesetzt (D/E).
5. Power-Simulation NOT_RUN (B). Zeit/Kosten UNKNOWN.

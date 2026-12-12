# CCER Phase B / Lane B4 — Auswertungs-Harness

**Status: Pilot NOT_RUN, Produktion BLOCKED, kein Merge ohne Fresh-Eye.**
Nur neue Dateien in diesem Verzeichnis; kein Produktionscode, kein Push,
keine echten Bewertungen. Alle Zahlen unten sind synthetisch.

Maßstab: `../phase-b-b4-statistik.md`, `../phase-b-pilot-final.md`
(§4.2, §5, §7.1, §7.3, §8), `../phase-b-b1-methodenfreeze-v1.md`
(Kappe ±4, Prior κ=50), `../phase-b-b2-p1-fixes.md` §6.2
(Sensitivitätsgitter). Der Harness senkt kein Gate und definiert
H/Δ/G nicht neu.

## Dateien

- `harness.py` — stdlib-only Auswertung (keine numpy/scipy-Dependency,
  weil die Projekt-Venv sie nicht hat)
- `test_harness.py` — 83 synthetische Known-Answer-Tests (unittest)
- `run_synthetic.py` — synthetischer Demo-Lauf in Pilot-Größenordnungen,
  JSON-Ausgabe, B=10.000

## Umfang (Lane-Auftrag)

| Baustein | Umsetzung |
|---|---|
| ICC(2,1) | absolut, Einzelmessung, Gate Punktschätzer ≥ 0,80, Bootstrap-KI berichtet (kein Gate), Varianzkomponenten ungeklemmt, negativ berichtet, 0/0 = UNKNOWN, > 5 % fehlend (gesamt/je Rater) = HOLD, vollständige Karten + Ausschlusszählung; geplanter Nenner `planned_rows`×`k` (Default 24×3) erzwungen, Abweichung = HOLD, leere Matrix = UNKNOWN, doppelte `row_ids` fail-closed |
| Median-Differenz / ≥15-Anteil | Median der paarweisen Differenzen (24·3 = 72 geplant) ≤ 10; Anteil ≥ 15 ≤ 20 % (14/72 PASS, 15/72 FAIL); geplanter Nenner erzwungen (`planned_denominator`, Default 72; `agreement_gates_from_matrix(planned_rows, k)`), Schrumpfung nur mit dokumentiertem Missing-Anteil ≤ 5 %, sonst HOLD; Missing-Anteil gegen Schrumpfung geprüft (Schrumpfungsanteil ∈ [missing, 2·missing], sonst HOLD); an Missing-HOLD gekoppelt (> 5 % fehlend = HOLD) |
| Retest | Median \|Diff\| ≤ 5 über Verwertbare, ≥ `required=ceil(planned·10/12)` mit \|Diff\| ≤ 10 (12 → 10, ausgewiesen), Abstand ≥ 24 h Pflicht, fehlend/ungültig (inkl. NaN/inf) zählt nicht als innerhalb, Nenner geplant (Default 12, nicht len(entries); Abweichung nur explizit), planned=0 = UNKNOWN (alle Teilstatus) |
| Triaden | `triaden_gate` je Rater+Kontext: korrekte Platzierungen ≥ 44/48 (required=ceil(planned·44/48), Preflight 11/12), Nenner geplant 48, fehlend/unvollständig = nicht korrekt, Rater-Ordnung Länge ≠ 3 = kein Korrekt-Kredit (fail-closed, Fremdkarte als 4. Element zählt 0/3), exakt korrekte Triaden (x/16) berichtet, Überschuss = HOLD, doppelte Karten-ID fail-closed |
| Bland–Altman | je Rater-Paar aufrufbar: Bias (x−y, Reihenfolge deklariert), sd (ddof=1), LoA Bias ± 1,96·sd, ohne Schwelle |
| Kendall Tau-b / Spearman | Ties: Tau-b mit getrennter Tie-Zählung, Spearman mittlere Ränge; konstant/n<2 = None (UNKNOWN), keine Imputation |
| MAE H-vs-G (E6) | je Kontext getrennt (keine Poolung): Primärpopulation Δ bestimmbar ∧ R ∧ H; PASS ⇔ Mehrwert ≥ 1,0 **und** untere 95-%-Bootstrap-Grenze > 0 (strikt, ungerundet); Zähler/Nenner bestimmbar x/N, Δ≠0 y/N, n_c, Ausschlussgründe; Diagnostik sd(d), Quartile, Vorzeichen-Anteile, mean\|Δeff\|, Clip-Anteil, p_nz, Hebel, Leave-one-card-out; Sensitivitäten Δ≠0-Teilmenge und verdünnt (unbekannt als 0, gekennzeichnet); \|Δ\| ≤ cap (Default 4) geprüft, Verletzung fail-closed; doppelte card_id je Kontext fail-closed |
| Cluster-Bootstrap | Resampling-Einheit Karte, B = 10.000 primär (B ≠ 10.000 als `primary=False` ausgewiesen), Perzentil-KI 95 % lineare Interpolation (R-Typ 7), Seed per Hash-Ableitung (Vertragshash‖Kontext‖Analyse-ID‖B), eigener PCG64; Resampling-Einheit Oracle-ID (`cluster_ids` eindeutig, Duplikat fail-closed, n = IDs), B=True abgelehnt |
| BH q = 0,05 | adjustierte p-Werte + Reject-Flags in Originalreihenfolge, korrigiert und unkorrigiert; nur sekundäre Testfamilie, nie Gates/E6; ungültige p-Werte fail-closed |
| Sensitivität Kappe/Prior/LOSO | Gitter Kappe 0/2/4/4,5 · Prior κ 25/50/100 · LOSO je `source` und je `lineage`; **Δ wird nicht nachgebaut** (P1-5): die eine reine B2-Funktion wird injiziert, Harness variiert nur deklarierte Configs; Baseline-Äquivalenz zeilenweise exakt gegen gespeichertes Primär-Δ (sonst FAILED); ungültige Zeile ⇒ Variante FAILED mit Grund + Gesamt FAILED (fail-closed, Variante berichtet statt entfernt); Populationswechsel über Karten-IDs (nicht nur n)/Vorzeichenwechsel je Variante geflaggt; \|Δ\| ≤ Config-cap geprüft (ohne eigene cap: Primär-Kappe aus baseline_config/Baseline, sonst Default 4); Baseline-n=0 = UNKNOWN statt COMPLETE; deskriptiv, heilt kein E6 |

## Laufzahlen (2026-12-12, synthetisch)

- `python3 -m unittest discover`: **83 Tests, 83 pass, 0 fail**;
  zusätzlich Venv-pytest (`TMPDIR=~/workspace/tmp/pytest-tmp`):
  **83 passed**. (76 vor der Delta-P2/P3-Fixrunde 2026-12-12, +4 neue
  Tests: Triaden Länge≠3/Fremdkarte kein Kredit, Retest-Default 12
  bei 19 Einträgen, Agreement-Missing-Anteil vs. Schrumpfung,
  Sensitivitäts-Cap an Primär-Config gebunden.)
- `python3 run_synthetic.py` (2 Kontexte, je ICC- + MAE-Bootstrap
  B = 10.000): ~4,9 s, zwei Läufe **byte-identisch** (diff leer).
  Synthetische Eingaben: 24×3 holistisch, 12 Retest, 48 Holdout
  (Δ bestimmbar 32/48, Δ≠0 16/48, n_c = 32) je Kontext.
  Ergebnis u. a.: ICC 0,9950, KI95 ≈ [0,9919; 0,9963], degenerierte
  Replikate 0/10.000; Median-Differenz 1,0, ≥15-Anteil 0/72;
  Retest Median 2,0, 12/12 (required 10); Triaden 48/48 (required 44, exakt 16/16); MAE-Mehrwert 1,0, KI95 [0,625; 1,3125]
  (E6 synthetisch PASS); BH m = 5, 2 Reject bei q = 0,05;
  Sensitivität 12 Varianten COMPLETE, Baseline-Äquivalenz EXACT.
  Diese Zahlen belegen nur die Rechnung, nie echte Eingaben.
- PCG64-Rohalgorithmus (XSL RR 128/64, advance-then-output) in der
  Entwicklung gegen NumPy 1.26 PCG64 bei gleichem State/Inc verifiziert
  und als Regression-Pin im Test; Spearman/Kendall-Tie-Beispiele gegen
  scipy verifiziert (0,9210526… bzw. 8/9), ICC-Handbeispiel 684/691,
  Offset-Beispiel exakt 5/6.

## Freeze-Entscheide (Empfehlung umgesetzt, vor erster Bewertung zu bestätigen)

1. Perzentildefinition R-Typ 7; Seed-Ableitung wie B4-Statistik §1.3.
   Abweichung ehrlich: State/Inc werden per SHA256 aus dem Seed-Material
   abgeleitet (eigene gepinnte PCG64-Implementierung), **nicht** NumPys
   SeedSequence — wer NumPy-PCG64(seed) will, braucht einen anderen
   Freeze und neue Test-Pins.
2. Degenerierte ICC-Replikate: KI nur bei Anteil ≤ 5 %, sonst KI = None
   (Gate-Punktschätzer unberührt).
3. MAE n_c ≤ 1 = UNKNOWN (Punktwert nur deskriptiv); Mindest-n_c aus der
   Power-Simulation ist weiterhin offen (B4-Statistik §5.3, NOT_RUN).
4. Sensitivität bei ungültiger Zeile: Variante FAILED + Gesamt FAILED,
   übrige Varianten werden zur Diagnose weiter berichtet (keine
   Robustheitsaussage) — engere Lesart „Lauf sofort abbrechen" ist ein
   möglicher Freeze-Entscheid.
5. Median-Differenz folgt Pilot-Final §4.2 / B4-Statistik §2.3 (Median
   der 72); B1 G2 formuliert „Median über Items des Item-Medians" —
   Widerspruch vor Freeze klären, hier nicht still entschieden.

## Nicht in dieser Lane / offen

- Paar-Gates, Preflight (ausser Triaden-Nenner 12), E7-Gewichtssensitivität ±20 %,
  Paar-Konkordanz: nicht beauftragt, nicht gebaut.
- BH-Familie (welche sekundären Tests, welche p-Wert-Verfahren):
  Freeze-Festlegung offen; Harness nimmt p-Werte entgegen.
- Bindende Power-Simulation (B4-Statistik §5.3): NOT_RUN/UNKNOWN.
- Echte Δ-Funktion (B2) ist nicht Teil dieses Verzeichnisses; der
  synthetische Stand-in in den Tests ist kein Produktions-Δ.
- Kein Merge ohne Fresh-Eye-Review; Produktion bleibt BLOCKED.

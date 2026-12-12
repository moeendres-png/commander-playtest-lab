# CCER Phase B — B3 v2 Powerplanung (24/48/120/120/60/≥12)

**Status:** Planungsrechnung unter expliziten Annahmen, **kein
Messwert, keine Piloturteile, Produktion BLOCKED.** Alle Zahlen
sind analytische Referenzwerte aus `b3-tooling/power.py`
(nachgerechnet, Tests `TestPower`, Abgleich mit
`phase-b-b4-statistik.md` §5.1 an der n=48-Zeile). Die bindende
Freeze-Power-Simulation mit der B0–B2-Δ-Verteilung am Rahmen ist
**NOT_RUN / UNKNOWN** (§6) — diese Datei ersetzt sie nicht, sie
zeigt, wovon die Entscheidungsfähigkeit abhängt und wo die
Umfänge scharf bzw. stumpf sind.

---

## 1. Primärkriterium: MAE-Mehrwert im Holdout (je Commander)

```text
d_i = |H_i − R_i| − |G_i − R_i|     (Primärpopulation: Δ bestimmbar, R vorhanden)
M = mean(d_i),  PASS iff  M ≥ 1,0  und  untere 95-%-Bootstrap-Grenze L > 0
Normalnäherung: L ≈ M − 1,96·σ/√n_eff,  μ = E[d], σ = sd(d)
Power(n,μ,σ) ≈ 1 − Φ((max(1,0; 1,96σ/√n) − μ)/(σ/√n))
```

`n_eff` ist **nicht** 120: Mit den Quoten-Vorschlägen aus
`phase-b-b3-zeichnung-blindheit-v2.md` §4.3 sind 90/120 Karten
Δ-bestimmbar, davon 48 mit Δ≠0. Ohne Substratifizierung wären
es erwartungsgemäß nur ≈ 8 (TAM) bzw. ≈ 19 (Chulane) Δ≠0-Karten
in 120 — die Substratifizierung ist keine Kosmetik, sie ist die
Bedingung dafür, dass das Kriterium überhaupt entscheidbar ist.

Power (Normalnäherung, σ als bekannt behandelt):

| n_eff | μ=1,0 (σ=3) | μ=1,25 (σ=2/3/4) | μ=1,5 (σ=2/3/4) | μ=2,0 (σ=3) |
|---:|---:|---:|---:|---:|
| 36 | 0,50 | 0,77 / 0,69 / 0,47 | 0,93 / 0,84 / 0,61 | 0,98 |
| 48 | 0,50 | 0,81 / 0,72 / 0,58 | 0,96 / 0,88 / 0,74 | 0,99 |
| 60 | 0,50 | 0,83 / 0,74 / 0,68 | 0,97 / 0,90 / 0,83 | >0,99 |
| **90 (Plan)** | **0,50** | **0,88 / 0,79 / 0,72** | **0,99 / 0,94 / 0,88** | **>0,99** |
| 120 | 0,50 | 0,91 / 0,82 / 0,75 | >0,99 / 0,97 / 0,91 | >0,99 |

Benötigtes n_eff für 80 % Power: μ=1,25 → 46 (σ=2) / 102 (σ=3)
/ 182 (σ=4) / 284 (σ=5); μ=1,5 → 14/32/56/88; μ=2,0 →
8/18/32/50; μ=1,1 → 284/638/1.134/1.771; **μ=1,0 → kein n**
(s. u.).

Strukturelle Folgen, vor Freeze zur Kenntnis zu nehmen:

1. **Bei wahrem μ = 1,0 ist die Power ≈ 50 %, egal wie groß n.**
   Die Punktschwelle M ≥ 1,0 wird dann in der Hälfte der Fälle
   verfehlt. „Genau 1 Punkt besser" ist mit diesem Kriterium
   nicht nachweisbar — Eigenschaft des Kriteriums, kein
   Rechenfehler, kein Grund zur Schwellen-Senkung nach
   Ergebniseinsicht. Entscheidungsfähig ist der Pilot nur bei
   wahrem Mehrwert deutlich über 1,0 auf der angereicherten
   Population.
2. **Verdünnung durch Δ=0-Karten:** Verbessert Δ auf
   Δ≠0-Karten im Mittel um m, ist μ auf der bestimmbaren
   Population ≈ m·48/90 = 0,53·m. Für μ = 1,25 braucht es
   m ≈ 2,3 Punkte je Δ≠0-Karte; für μ = 1,0 schon m ≈ 1,9.
   Ob Δ (Kappe ±4 bzw. ±8, B0–B2-Freeze) das hergibt, hängt an
   mean|Δ_eff| und der Korrelation von Δ mit dem H-Fehler —
   beides **UNKNOWN** bis zur B0–B2-Δ-Verteilung. Harte
   Machbarkeits-Schranke für die Freeze-Simulation:
   mean|Δ_eff| auf der Primärpopulation muss ≥ 1,0 sein, sonst
   ist μ ≥ 1,0 arithmetisch unmöglich.
3. **Beide Commander:** Soll die Aussage „G in beiden
   übernommen" lauten, ist die gemeinsame Power näherungsweise
   das Produkt (Unabhängigkeit; globale Disjunktheit hilft
   hier): 0,79² ≈ 0,62 im Plan-Szenario μ=1,25/σ=3. Je
   Commander getrennt berichtet bleibt die Einzel-Power
   maßgeblich; ein Kontext-FAIL wird nicht weggepoolt.
4. **Fehlübernahme ist klein:** Bei μ=0 ist die
   PASS-Wahrscheinlichkeit bei n_eff=90 ≈ 0,1 % (σ=3) bis
   ≈ 0,9 % (σ=4, dort bindet die KI-Bedingung); bei μ=0,5
   (halber geforderter Mehrwert) ≈ 6–12 %. Das Kriterium ist
   konservativ gegen Fehlübernahme und teuer bei kleinem
   wahren Effekt.
5. Fehlende Human-Referenzen/H-Urteile senken n_eff weiter;
   > 5 % fehlend ist HOLD, nicht stiller Nenner-Verlust.

## 2. ICC-Gate (Kalibrierung und Holdout, je n=120, k=3 Rater)

Gate: ICC(2,1) ≥ 0,80 (Punktschätzer), 95-%-KI berichtet.
Planungs-KI (Bonett-Näherung, `power.icc_ci_bonett`; die
eingefrorene Auswertung nutzt Shrout–Fleiss/Bootstrap nach B4):

| wahres ρ | n=24 (Design B, holistisch) | n=48 | **n=120 (diese Lane)** |
|---:|---:|---:|---:|
| 0,70 | [0,53; 0,87] | [0,58; 0,82] | [0,63; 0,78] |
| 0,80 | [0,68; 0,92] | [0,71; 0,89] | [0,75; 0,85] |
| 0,85 | [0,75; 0,95] | [0,78; 0,92] | [0,81; 0,89] |
| 0,90 | [0,83; 0,97] | [0,85; 0,95] | [0,87; 0,93] |

Lesart: n=120 trennt ρ=0,70 (KI klar unter 0,80) von ρ=0,85
(KI klar über 0,80); im Band 0,78–0,83 entscheidet weiterhin
weitgehend der Zufall (bei ρ=0,80 liegt der Schätzer mit
≈ 50 % über der Schwelle). Ein ICC von z. B. 0,81 mit KI
[0,73; 0,87] ist als „Gate bestanden, Präzision begrenzt" zu
berichten. Gegenüber Design B (n=24 holistisch) ist die
KI-Breite bei ρ=0,80 von ≈ 0,25 auf ≈ 0,11 mehr als halbiert —
das ist der statistische Gegenwert der 120er-Umfänge, erkauft
mit der in §7 bezifferten Urteilsmenge.

## 3. Differenz-Gates (n=120 Items, 360 Rater-Paare)

- Anteil paarweiser |Differenz| ≥ 15 ≤ 20 % (≤ 72/360):
  Pass-Wahrscheinlichkeit (Binomial, Unabhängigkeits-Näherung;
  geteilte Items/Rater machen die wahre Streuung größer) bei
  wahrer Quote 10 % ≈ 1,00; 15 % ≈ 1,00; 20 % ≈ 0,53;
  25 % ≈ 0,02. Das Gate trennt 15 % vs. 25 % scharf und ist
  an der Schwelle selbst ein Münzwurf — wie jedes
  Punktschwellen-Gate.
- Median-Differenz ≤ 10: keine geschlossene Power ohne
  Verteilungsannahme; in der Freeze-Simulation mit
  Fehlerform-Sensitivität (Laplace/Normal) zu rechnen (§6).

## 4. Regelkontrollen (24 je Commander, Gate: 0 materielle Fehler)

Entdeckungswahrscheinlichkeit für mindestens einen materiellen
Fehler, wenn er je Urteil mit Wahrscheinlichkeit q auftritt
(3 Rater × 24 = 72 Urteile je Commander):

| q | 24 Urteile (1 Rater) | 72 Urteile (3 Rater) |
|---:|---:|---:|
| 0,5 % | 0,11 | 0,30 |
| 1 % | 0,21 | 0,52 |
| 2 % | 0,38 | 0,77 |
| 5 % | 0,71 | 0,98 |

Ehrlich: 24 Items sind ein Grobfilter gegen systematische
Regelfehler (q ≥ 5 % wird fast sicher gesehen), kein Nachweis
seltener Fehler. Ein bestandener Regel-Block lizenziert
„kein grober Verfahrensfehler gefunden", nicht „Regelfehler
ausgeschlossen". Die Adjudikation aller Begründungen aus allen
Stufen (nicht nur der 24) ist deshalb Teil des Designs.

## 5. Paare (60) und Retest (≥ 12)

**Paare:** Sekundäre Konkordanz H-Ordnung vs. (H+Δ)-Ordnung,
kein Gate. Als Vorzeichen-Test gelesen: kritischer Wert bei
α=0,05 (einseitig) ist 37/60 (P(X≥37|p=0,5)=0,046).
Power gegen wahre Konkordanz p: 0,55 → 0,18; 0,60 → 0,45;
0,65 → 0,75; 0,70 → 0,94. 60 Paare erkennen also nur deutliche
Ordnungsverbesserungen; ein Null-Ergebnis bei den Paaren
widerlegt einen kleinen Δ-Effekt nicht und darf nicht als
solches berichtet werden. Ties getrennt ausweisen, Nenner
dadurch kleiner, Power entsprechend geringer.

**Retest:** Gate ≥ 10/12 je Rater (bzw. ≥ 30/36 gepoolt,
Ausformulierung vor Freeze zu bestätigen) plus Median
|Retest − Erst| ≤ 5. Pass-Wahrscheinlichkeit bei wahrer
In-±10-Quote p je Retest:

| p | je Rater (≥10/12) | gepoolt (≥30/36) |
|---:|---:|---:|
| 0,70 | 0,25 | 0,05 |
| 0,80 | 0,56 | 0,40 |
| 0,85 | 0,74 | 0,71 |
| 0,90 | 0,89 | 0,94 |
| 0,95 | 0,98 | >0,99 |

12 Retests sind stumpf: Selbst ein Rater mit wahrer Quote
0,85 fällt je Rater mit ≈ 26 % durch. Wer das Retest-Gate
schärfen will, erhöht die Retest-Zahl per Freeze-Entscheid
(Config erlaubt ≥ 12, z. B. 24 mit entsprechend skaliertem
Gate ≥ 20/24 — Ausformulierung dann Teil des Amendments),
senkt aber nicht die Schwelle. Empfehlung: 24 Retests je
Commander prüfen; Kosten +36 Urteile je Commander
(12 Items × 3 Rater), Power je Rater bei p=0,85 dann
P(X≥20|n=24) ≈ 0,71 bei schärferer Trennung gegen p=0,70
(≈ 0,11 statt 0,25). (Nachgerechnet mit `power.binom_ge`.)

## 6. Bindende Freeze-Power-Simulation (NOT_RUN, Pflicht vor Ziehung)

Vor der Ziehung, protokolliert, eingefrorene Annahmen, ohne
Holdout-R-Werte (existieren für die Analyse nicht) und ohne
Δ-Gewichtsauswahl:

```text
Eingaben (B0–B2 / Rahmen-Aggregate):
  Δ-Verteilung je Commander: Abdeckung, p_nz, mean|Δ|, mean|Δ_eff|,
  POS/NEG-Split, Kappe C, geplante Δ-Quoten (n_eff, Zusammensetzung)
Annahmen je Szenario (explizit, als Annahmen gekennzeichnet):
  MAE_H ∈ {5, 8, 12}; Fehlerform Laplace und Normal;
  α = korrigierter Anteil des H-Fehlers ∈ {0; 0,1; 0,2; 0,3; 0,4};
  Δ-Rauschen sd ∈ {0,5; 1; 2}; Human-Referenz-Rauschen je Urteil
  sd ∈ {0, 3, 5} (Referenzbildung exakt nach Freeze-Variante §0)
Verfahren je Szenario × Commander:
  S = 2.000 simulierte Holdouts der geplanten Zusammensetzung;
  M und Bootstrap-L exakt nach Auswertungsvertrag
  (verschachtelt, B_sim = 2.000 nur mit gezeigter Äquivalenz zu 10.000);
  Power = Anteil M ≥ 1,0 ∧ L > 0; dazu E[M], sd(d), n_eff-Verteilung;
  ICC-/Differenz-/Retest-Gate-Power unter denselben Szenarien
Bericht:
  Power-Tabelle Szenario × Commander, gemeinsame Power,
  Machbarkeits-Schranke mean|Δ_eff| ≥ 1,0 ja/nein,
  benötigte Holdout-Größe für Power-Ziel 80 % im Hauptszenario
```

Freeze-Entscheide dazu (Empfehlungen): Power-Ziel **80 % im als
plausibel benannten Hauptszenario**, nicht im günstigsten;
Mindest-n_eff je Commander als Entscheidungsfähigkeits-
Bedingung; Eskalation vor der Ziehung (Umfang per Amendment
erhöhen oder Pilot als nicht entscheidungsfähig berichten),
wenn das Ziel mit 120 nicht erreichbar ist. Schwelle senken
und Holdout nach Entblindung aufstocken sind verboten.
`b3-tooling/power.py` liefert die analytischen Grenzwerte, an
denen die Simulation zu validieren ist (μ=1,0 ⇒ ≈ 50 %;
n=48-Zeile gegen B4 §5.1; Binomial-Gates exakt).

## 7. Mengengerüst und ehrliche Kostenfolge

Urteile (Arithmetik aus den Umfängen, 2 Commander, 3 Modell-Rater):

| Posten | Rechnung | Menge |
|---|---|---:|
| Einzelbewertungen Modell | 312 × 3 × 2 | 1.872 |
| Paarurteile Modell | 60 × 3 × 2 | 360 |
| Retest Modell | 12 × 3 × 2 | 72 |
| Human-Holdout | 120 × 2 (1 Prüfer) bzw. × 4 (2 Prüfer) | 240 / 480 |
| **Gesamt** | ohne Adjudikation/Konflikte | **2.544 / 2.784** |

Dazu ohne Mengenangabe: Adjudikation (Anzahl beanstandeter
Aussagen UNKNOWN), Konfliktfälle des Adjudikators (UNKNOWN),
Rahmen-/Ziehungs-/Paketbau, Berichte je Stufe. Zeit und Kosten
je Urteil sind **UNKNOWN**, bis Methodenpilot-Zeiten und
Rater-Festlegung vorliegen; Formel statt Scheinzahl:
Kalenderzeit ≈ Σ (Urteile je Rater × Zeit je Urteil) über die
sequenziellen Wellen + Adjudikation/Auswertung; einzige harte
Zeitbedingung Retest-Abstand ≥ 24 h. Zum Vergleich Design B:
1.506 Entscheidungseinheiten (Pilot-Final §10.1) bei deutlich
breiteren ICC-KIs und n_eff ≤ 48 im Holdout. Die
Freeze-Entscheidung §0 ist damit auch eine Kosten- gegen
Präzisions-Entscheidung und als solche zu protokollieren.

---

*Ende Powerplanung B3 v2. Nächster Schritt: B0–B2-Δ-Verteilung
als Rahmen-Aggregat + Freeze-Simulation §6 — nicht die Ziehung.*

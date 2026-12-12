# CCER B4 Zusatzlane — Auswertungsstatistik

**Status:** Spezifikation zur Vorregistrierung. **NOT_RUN** — keine
Bewertung erhoben, kein Pilot gestartet, keine Produktion, kein Push.
**Quelle der Schwellen:** `phase-b-pilot-final.md` (Freeze B3 + B4),
insbesondere §1.3 (E6), §4.2, §7.1, §7.3, §8. Diese Datei senkt keine
Schwelle, ersetzt kein Gate und definiert H/Δ nicht neu. Wo sie eine
noch offene Festlegung braucht (RNG-Implementierung, Power-Zielwert,
Umgang mit degenerierten Bootstrap-Replikaten), ist das ausdrücklich
als **Freeze-Entscheid** markiert — zu treffen **vor** der ersten
Bewertung, nie nach Einsicht in Ergebnisse.

**Herkunftsdisziplin:** Schwellen sind Finalwahl/Setzung. Tabellen in
§5 sind nachgerechnete Arithmetik bzw. illustrative Szenario-Simulation
dieser Lane (Annahmen und Seed jeweils angegeben) — keine Messwerte
und **nicht** die in Pilot-Final §7.3 geforderte Freeze-Power-Simulation.
**UNKNOWN ≠ PASS, NOT_RUN ≠ PASS.** Alle Gate-Vergleiche ungerundet,
volle Präzision, Prozentangaben als Zähler/Nenner.

---

## 0. Notation und Populationen

Kontexte `c ∈ {TAM-6P, Chulane-6P}` werden **getrennt** ausgewertet.
Keine Poolung über Kontexte, Tischgrößen, Commander, Bracket, Strategie
oder Snapshot. Ein Kontext-FAIL wird durch den anderen nicht geheilt.

Je Holdout-Karte `i` im Kontext `c`:

```text
H_i      H Balanced nach Pilot-Final §1.1 (Median der drei H_r)
Δ_i      Δ aus der in B0–B2 eingefrorenen Spezifikation, oder UNKNOWN
G_i      clip(0, 100, H_i + Δ_i)          nur falls Δ_i bestimmbar
Δeff_i   G_i − H_i                        effektives Δ nach Clip
R_i      Human-Referenz nach Pilot-Final §6 (Mittel der beiden
         holistischen Urteile, bei Konflikt Median der drei)
```

Primärpopulation des MAE-Vergleichs je Kontext (Pilot-Final §7.3):

```text
P_c = { i im Human-Holdout von c : Δ_i bestimmbar ∧ R_i vorhanden ∧ H_i vorhanden }
n_c = |P_c|        effektives n des Vergleichs
```

Zu berichten je Kontext: Δ bestimmbar `x/N` (N ≥ 48 Holdout-Karten),
Δ ≠ 0 `y/N`, `n_c`, ausgeschlossene Karten mit Grund je Grundcode.
Δ-unbekannt wird **nie** als Δ = 0 in die Primärrechnung eingesetzt;
die verdünnte Rechnung (Δ-unbekannt als 0) ist nur gekennzeichnete
Sensitivität (§1.5). Δ = 0 bei bestimmbarem Δ bleibt in `P_c`
(dann `G_i = H_i`, Beitrag 0 — Verdünnung ist Teil der Zielpopulation,
kein Ausschlussgrund).

Fehlende Werte: keine Imputation, nirgends. Fehlendes holistisches
Urteil ist fehlend, keine 0.

---

## 1. MAE-Mehrwert von G gegenüber H (E6)

### 1.1 Gepaarate Fehlerdifferenz

```text
a_i = |H_i − R_i|            absoluter Fehler von H
b_i = |G_i − R_i|            absoluter Fehler von G
d_i = a_i − b_i              gepaarte Differenz, positiv = G hilft

MAE_H    = (1/n_c) · Σ a_i
MAE_G    = (1/n_c) · Σ b_i
Mehrwert M_c = MAE_H − MAE_G = (1/n_c) · Σ d_i = mean(d)
```

Die Paarung ist der Kern: `H` und `G` werden an denselben Karten gegen
dieselbe Referenz gemessen. Jede Unsicherheitsrechnung resampelt
**Karten** und nimmt `(H_i, Δ_i, R_i)` bzw. `d_i` als Einheit mit —
niemals `a_i` und `b_i` unabhängig, niemals Rater-Urteile als
Resampling-Einheit.

Zwei Schranken, die vor jeder Erhebung prüfbar sind (Dreiecksungleichung):

```text
|d_i| ≤ |Δeff_i| ≤ |Δ_i| ≤ Kappe_C        (Kappe aus B0–B2)
M_c   ≤ mean|Δeff| über P_c  ≤  p_nz · Kappe_C
        mit p_nz = Anteil Δ ≠ 0 in P_c
```

Folge: Ist `mean|Δeff| < 1,0` in der Zielpopulation, ist das
Kriterium **mathematisch unerfüllbar**, egal wie gut Δ ist. Diese
Größe hängt nur an der Δ-Verteilung (Rahmen/Holdout-Ziehung), nicht an
`R` — sie ist vor Entblindung und vor der Ziehung am Rahmen prüfbar
und gehört in die Power-Prüfung (§5.3). Ebenso begrenzt sie die
Streuung: `sd(d) ≤ sqrt(mean(d²)) ≤ sqrt(p_nz) · Kappe_C`.

### 1.2 Kriterium (beide Teile, je Kontext)

```text
E6_c  ⇔  M_c ≥ 1,0   ∧   L_c > 0
L_c   = untere Grenze des 95%-Bootstrap-KI für M_c (§1.3)
```

- `≥ 1,0` schließt die Grenze ein; `> 0` ist strikt. `L_c = 0` ist
  **FAIL**, `M_c = 0,9999…` ist FAIL. Vergleich ungerundet.
- Wahrheitstafel: beide Teile erfüllt → E6 PASS (für diesen Kontext).
  Mindestens ein Teil verfehlt bei vollständig erhobenen Daten → FAIL.
  `n_c = 0`, Holdout unvollständig/berührt, Freeze nicht geschlossen
  oder Bootstrap nicht spezifikationsgemäß rechenbar → **UNKNOWN**,
  nicht FAIL und nicht PASS. „Nicht schlechter“ (`M_c ≈ 0`, `L_c > 0`
  ohne `M_c ≥ 1`) ist kein Mehrwert.
- E6 ist ein Schwellenentscheid, kein Signifikanztest: keine
  BH-Korrektur auf E6 (Pilot-Final §7.1). BH (q = 0,05) gilt nur für
  die Familie der sekundären Tests, korrigiert und unkorrigiert
  berichtet.

### 1.3 Bootstrap-KI (bindende Festlegung)

Cluster-Bootstrap, Resampling-Einheit Karte innerhalb des Kontexts,
`B = 10.000` Replikationen, Perzentil-KI 95 % (Pilot-Final §7.1).
Präzisierung, die vor Freeze zu bestätigen ist:

```text
für b = 1..B:
    ziehe n_c Indizes i*_1..i*_n_c mit Zurücklegen, uniform aus P_c
    M*_b = mean(d_{i*_1}, …, d_{i*_n_c})
KI = [ q_0.025(M*), q_0.975(M*) ],   L_c = q_0.025(M*)
```

- Perzentildefinition (Freeze-Entscheid, Empfehlung): lineare
  Interpolation auf den sortierten `M*_(1) ≤ … ≤ M*_(B)`,
  `h = (B−1)·p + 1`, `q_p = M*_(⌊h⌋) + (h−⌊h⌋)·(M*_⌊h⌋+1 − M*_⌊h⌋)`
  (entspricht NumPy `method="linear"` / R-Typ 7). Für `B = 10.000`:
  `L_c` interpoliert zwischen dem 250. und 251. sortierten Wert.
  Eine andere Perzentildefinition ist zulässig, wenn sie vor Freeze
  festgeschrieben und im synthetischen Test (§6) verankert wird;
  Wechsel nach Einsicht ist verboten.
- Seed per Hash-Ableitung (Empfehlung, exakt so oder gleichwertig
  einzufrieren):

```text
seed_material = contract_hash ‖ 0x00 ‖ context_id ‖ 0x00 ‖
                "mae-bootstrap-v1" ‖ 0x00 ‖ str(B)
seed          = uint64_le(SHA256(seed_material)[0:8])
RNG           = PCG64(seed)   (Implementierung + Bibliotheksversion
                               im Freeze-Protokoll pinnen)
```

  Je Kontext und je Analyse eigener `analysis_id`-String, damit
  MAE-, ICC- und Paar-Bootstraps unabhängige Ströme nutzen und ein
  Kontext den anderen nicht verschiebt. Kein Seed-Shopping: Seed ist
  Funktion des Vertragshashs; wer den Vertrag ändert (Amendment),
  ändert den Seed und muss das ausweisen.
- Monte-Carlo-Fehler: Bei `B = 10.000` hat die 2,5-%-Perzentilgrenze
  eine MC-Streuung von grob `sqrt(0,025·0,975/B) / f(L_c)` in
  Dichte-Einheiten. Liegt `L_c` nahe 0, entscheidet MC-Rauschen mit.
  Deshalb: `B` und Seed sind Teil des Vertrags; ein zweiter Lauf mit
  anderem Seed ist Sensitivität, ersetzt den Primärlauf nie. Im
  Bericht stehen `B`, Seed-Ableitung, RNG, Bibliotheksversion und
  zusätzlich der Anteil der Replikationen mit `M*_b ≤ 0`
  (Bootstrap-„p-Wert“ deskriptiv, kein Gate).
- Degenerierte Fälle: `n_c = 1` → KI ist ein Punkt; E6 ist dann nicht
  entscheidungsfähig → UNKNOWN (Freeze-Festlegung, Empfehlung:
  Mindest-`n_c` aus der Power-Simulation, §5.4, als
  Entscheidungsfähigkeits-Bedingung vor der Ziehung festschreiben —
  nicht als nachträgliche Gate-Senkung/-Hürde). Alle `d_i` gleich →
  KI entartet auf diesen Wert; das ist korrekt zu berichten, nicht zu
  „reparieren“.
- Bekannte Grenze des Perzentil-Bootstraps: `d_i` ist null-inflationiert
  (alle Δ = 0 und alle Clip-Fälle mit `Δeff = 0` geben `d_i = 0`),
  schief und diskret. Das Perzentil-KI kann bei kleinem `n_c`
  unterdecken. Das Kriterium bleibt trotzdem das eingefrorene;
  BCa-, studentisiertes Bootstrap-, Vorzeichen-Permutations- und
  Wilcoxon-Ergebnisse sind vorregistrierte **Sensitivitäten** (§1.5)
  und heilen ein verfehltes Primärkriterium nicht.

### 1.4 Was zusätzlich zu berichten ist (ohne eigenes Gate)

Je Kontext: `MAE_H`, `MAE_G`, `M_c`, KI, `sd(d)`, Median und
Quartile von `d`, Anteil `d_i > 0 / = 0 / < 0`, `mean|Δeff|`,
Verteilung von `Δeff` (inkl. Clip-Anteil `|Δeff| < |Δ|`),
`p_nz`, größter Einzelbeitrag `max|d_i| / Σ|d_i|` (Hebel einer
einzelnen Karte), Leave-one-card-out-Spannweite von `M_c`.

### 1.5 Sensitivitäten (vorregistriert, deskriptiv)

Aus Pilot-Final §7.3/§8, hier nur rechnerisch präzisiert; keine davon
wählt Gewichte aus oder ersetzt E6:

1. Mehrwert nur auf Karten mit `Δ ≠ 0` (gleiche Formel, Teilpopulation).
2. Verdünnt über alle Holdout-Karten mit Δ-unbekannt als Δ = 0 —
   ausdrücklich als solche gekennzeichnet; Nenner = alle Karten mit
   `R_i` und `H_i`.
3. Paar-Konkordanz: H-Ordnung vs. G-Ordnung gegen Human-Paar-Referenz,
   Differenz mit Bootstrap-KI (Resampling-Einheit: Paar), Ties der
   Referenz und Ties in H/G getrennt ausgewiesen, nie als halber
   Treffer im Primärwert.
4. Spearman (mittlere Ränge bei Ties) und Kendall Tau-b von H und G
   gegen `R`.
5. Referenz-Varianten: je Human-Prüfer einzeln, Mittel statt
   Median-bei-Konflikt, 5er-Raster (half-up). Begründung: `R` ist
   selbst gemessen (2–3 Urteile); Messrauschen in `R` bläht beide
   MAEs auf und dämpft `M_c` über die Betragsfunktion, obwohl die
   Paarung einen Teil herauskürzt. Inter-Human-Übereinstimmung wird
   berichtet (Pilot-Final §6), ist aber kein nachträgliches Gate.
6. Stratifizierter Bootstrap nach Primärschicht (Besetzung fest) als
   Gegenprobe zum unstratifizierten Primär-Bootstrap; die Ziehung ist
   stratifiziert, der Primär-Bootstrap nach Pilot-Final §7.1 ist es
   nicht — Abweichungen werden berichtet, nicht weggewählt.
7. Gewichts-Robustheit ±20 % nach Pilot-Final §8 (eigenes Gate E7):
   je Variante `M_c` mit KI; PASS nur, wenn der Punktschätzer unter
   jeder Einzelvariation `> 0` bleibt und kein Blindpilot-Gate kippt.

### 1.6 Pseudocode

```python
def mae_mehrwert(karten, context_id, contract_hash, B=10_000):
    # karten: Holdout-Karten des Kontexts mit H, delta_status, delta, R
    P = [k for k in karten
         if k.delta_status == "bestimmbar" and k.R is not None
         and k.H is not None]
    n = len(P)
    bericht = zaehler_nenner(karten, P)   # x/N bestimmbar, y/N delta!=0, n
    if n == 0 or holdout_unvollstaendig(karten):
        return Status.UNKNOWN, bericht    # kein PASS, kein FAIL
    d = [abs(k.H - k.R) - abs(clip(0, 100, k.H + k.delta) - k.R)
         for k in P]
    M = mean(d)
    rng = pcg64(seed_aus_hash(contract_hash, context_id,
                              "mae-bootstrap-v1", B))
    M_star = [mean(d[rng.integers(0, n, size=n)]) for _ in range(B)]
    L, U = perzentil(M_star, 0.025), perzentil(M_star, 0.975)
    e6 = (M >= 1.0) and (L > 0)           # ungerundet, strikt bei L
    return (Status.PASS if e6 else Status.FAIL), {
        **bericht, "MAE_H": mean(abs(k.H - k.R) for k in P),
        "MAE_G": mean(abs(clip(0,100,k.H+k.delta) - k.R) for k in P),
        "M": M, "KI95": (L, U), "sd_d": sd(d),
        "anteil_M_star_le_0": mean(m <= 0 for m in M_star),
        "mean_abs_delta_eff": mean(abs(clip(0,100,k.H+k.delta) - k.H)
                                   for k in P)}
```

`holdout_unvollstaendig` und die Mindest-`n_c`-Bedingung sind
Freeze-Festlegungen (§5.4); ohne sie ist der Rückgabewert bei kleinem
`n` nicht entscheidungsfähig und als UNKNOWN zu berichten.

---

## 2. ICC(2,1) und Begleit-Gates (Blindpilot, je Kontext)

### 2.1 Definition

Holistisches Urteil, `n = 24` Karten × `k = 3` Rater, Zwei-Wege-
Zufallseffekte, absolute Übereinstimmung, Einzelmessung. Gate:
Punktschätzer `≥ 0,80`, 95%-KI berichtet (Pilot-Final §4.2). Das KI
ist **kein** Gate; ein bestandener Punktschätzer ist kein
Präzisionsbeweis.

Zwei-Wege-ANOVA ohne Wiederholung, `x_ij` = Urteil von Rater `j` zu
Karte `i`, `x̄_i·` Kartenmittel, `x̄_·j` Ratermittel, `x̄` Gesamtmittel:

```text
SSR = k · Σ_i (x̄_i· − x̄)²          df_R = n − 1        MSR = SSR/df_R
SSC = n · Σ_j (x̄_·j − x̄)²          df_C = k − 1        MSC = SSC/df_C
SST = Σ_ij (x_ij − x̄)²
SSE = SST − SSR − SSC               df_E = (n−1)(k−1)   MSE = SSE/df_E

ICC(2,1) = (MSR − MSE) / (MSR + (k−1)·MSE + (k/n)·(MSC − MSE))
```

Äquivalente Varianzkomponenten (berichten, **nicht klemmen** —
negative Schätzwerte bleiben stehen):

```text
σ²_Karte = (MSR − MSE)/k
σ²_Rater = (MSC − MSE)/n
σ²_Fehler = MSE
ICC = σ²_Karte / (σ²_Karte + σ²_Rater + σ²_Fehler)
```

„Absolut“ heißt: Ein konstanter Rater-Offset (Rater B immer +10)
senkt den ICC über `MSC`, obwohl die Rangfolge perfekt ist. Das ist
gewollt (Skalenkalibrierung zählt) und im synthetischen Test zu
verankern (§6). ICC der Komponenten K1–K4 und der berechneten `H_r`
wird zusätzlich berichtet, ohne Schwelle.

### 2.2 KI und fehlende Werte

- KI per Cluster-Bootstrap über Karten: Resampling der 24 Karten mit
  Zurücklegen, je Replikat alle 3 Rater-Urteile der gezogenen Karte
  als Block, ICC neu rechnen, `B = 10.000`, Perzentil-KI wie §1.3,
  eigener `analysis_id`-String (`"icc-bootstrap-v1"`). Das ist die
  zu Pilot-Final §7.1 konsistente Festlegung; ein F-basiertes
  McGraw–Wong-KI ist zulässige Sensitivität, wenn vor Freeze benannt.
- Degenerierte Replikate (Nenner `≤ 0`, z. B. alle gezogenen Karten
  identisch): zählen und berichten. Freeze-Entscheid (Empfehlung):
  KI aus gültigen Replikaten nur, wenn der Anteil degenerierter
  Replikate `≤ 5 %`; darüber KI = UNKNOWN (Gate-Punktschätzer bleibt
  davon unberührt, wird aber mit dem Vermerk berichtet).
- Fehlende Urteile: keine Imputation. ICC auf Karten mit vollständigen
  Urteilen; ausgeschlossene Karten zählen. Mehr als 5 % fehlende
  holistische Urteile je Kontext oder Rater = HOLD (Pilot-Final §4.2),
  nicht PASS durch Ausschluss. Berichtet wird das tatsächliche `n`
  des ICC neben dem geplanten 24.
- Sonderfall `MSR = MSE = MSC = 0` (alle Urteile identisch): ICC ist
  `0/0`, also **undefiniert → UNKNOWN**, nicht 1. `MSE = 0` bei
  `MSR > 0` und `MSC = 0` gibt ICC = 1, korrekt.

### 2.3 Begleit-Gates derselben Urteile (je Kontext)

```text
paarweise Differenzen:  für jede Karte die 3 Rater-Paare,
                        |x_ij − x_ij'|  →  24·3 = 72 Werte
Median-Abweichung:      Median der 72 Werte (gerade Anzahl:
                        Mittel des 36. und 37. sortierten Werts)  ≤ 10
Große Differenzen:      #{Differenzen ≥ 15} / 72  ≤ 20 %,
                        d. h. ≤ 14/72; 15/72 = 20,8 % ist FAIL
```

Bei fehlenden Urteilen schrumpft der Nenner entsprechend; Zähler/
Nenner und die 5-%-HOLD-Regel werden ausgewiesen — der Nenner wird
nicht still auf 72 „aufgefüllt“. Zusätzlich ohne Schwelle:
Bland–Altman je Rater-Paar (Bias = Mittel der vorzeichenbehafteten
Differenz, Limits of Agreement = Bias ± 1,96·sd), Spearman/Kendall
Tau-b je Rater-Paar, Anker-Drift je Rater.

### 2.4 Pseudocode

```python
def icc_2_1(X):                      # X: n x k, keine fehlenden Werte
    n, k = shape(X)
    grand = mean(X)
    SSR = k * sum((row_mean(X, i) - grand)**2 for i in range(n))
    SSC = n * sum((col_mean(X, j) - grand)**2 for j in range(k))
    SST = sum((x - grand)**2 for x in flatten(X))
    SSE = SST - SSR - SSC
    MSR, MSC, MSE = SSR/(n-1), SSC/(k-1), SSE/((n-1)*(k-1))
    nenner = MSR + (k-1)*MSE + (k/n)*(MSC - MSE)
    if nenner <= 0:
        return None                  # undefiniert -> UNKNOWN
    return (MSR - MSE) / nenner      # negativ wird berichtet

def icc_gate(urteile, context_id, contract_hash, B=10_000):
    X, ausgeschlossen = vollstaendige_karten(urteile)   # keine Imputation
    if fehlanteil(urteile) > 0.05:
        return Status.HOLD, {...}    # Pilot-Final §4.2/§9
    punkt = icc_2_1(X)
    if punkt is None:
        return Status.UNKNOWN, {...}
    rng = pcg64(seed_aus_hash(contract_hash, context_id,
                              "icc-bootstrap-v1", B))
    reps, degeneriert = [], 0
    for _ in range(B):
        idx = rng.integers(0, len(X), size=len(X))
        v = icc_2_1(X[idx])          # Karten als Block
        if v is None: degeneriert += 1
        else: reps.append(v)
    ki = (perzentil(reps, 0.025), perzentil(reps, 0.975)) \
         if degeneriert / B <= 0.05 else None   # Freeze-Entscheid
    return (Status.PASS if punkt >= 0.80 else Status.FAIL), \
           {"ICC": punkt, "KI95": ki, "n": len(X),
            "ausgeschlossen": ausgeschlossen,
            "degenerierte_replikate": degeneriert}
```

---

## 3. Paar-Gates (je Rater, beide Kontexte)

### 3.1 Zählweise

Gerichtete Paare: 36 je Rater (12 TAM-Allgemein + 12
Chulane-Allgemein + 12 Chulane-Interaktion), versiegelte
Referenzrichtung mit Mindestabstand. Tie-Paare: 18 je Rater
(9 je Kontext), in der eingefrorenen Äquivalenzbandbreite.
A/B-Position je Paar und Rater randomisiert.

Jedes gerichtete Paar fällt in genau eine Kategorie:

```text
korrekt           stärkere Karte gewählt
Tie-Antwort       Gleichstand gewählt        (nicht korrekt)
falsch            schwächere Karte gewählt, kein Mindestabstand-Fall
harte Inversion   klar schwächere Karte entgegen der versiegelten
                  Referenz mit Mindestabstand gewählt
korrekt + Tie-Antwort + falsch + harte Inversion = 36
```

Gates je Rater (Pilot-Final §4.2), alle drei Rater müssen bestehen:

```text
gerichtete Paare:  korrekt ≥ 29/36        (80,6 %)
harte Inversionen: = 0                    (in jeder Teilmenge)
Tie-Paare:         als Gleichstand erkannt ≥ 15/18   (83,3 %)
```

- Tie-Antwort auf ein gerichtetes Paar ist kein halber Treffer;
  Richtungsantwort auf ein Tie-Paar ist nicht „halb korrekt“. Die
  Halber-Treffer-Rechnung ist nur Sensitivität (Pilot-Final §8).
- Berichtet wird zusätzlich je Kontext (12/12 bzw. 9/9 Nenner) und für
  die 12 Chulane-Interaktionspaare getrennt als Zähler/Nenner — ohne
  eigene Schwelle; eine kontextspezifische Paar-Aussage ist damit
  nicht lizenziert. 0 harte Inversionen gilt in jeder Teilmenge,
  auch im Preflight (dort HOLD-Prüfung, Pilot-Final §3).
- Fehlende Paarurteile: keine Imputation; sie zählen nicht als
  korrekt/erkannt, Nenner bleibt der geplante (36 bzw. 18), Fehlzahl
  ausgewiesen. (Abweichung hiervon wäre ein Freeze-Entscheid vor
  Start, keine Auswertungsentscheidung.)
- Unsicherheit berichten: Wilson-95%-KI je Anteil. An den Schwellen:
  29/36 → KI ≈ [0,65; 0,90]; 15/18 → [0,61; 0,94]. Die Gates sind
  Punktschwellen; das KI zeigt, dass ein knapp bestandenes Gate mit
  einer wahren Quote deutlich unter der Schwelle verträglich ist.
  Binomial-KIs setzen unabhängige Paare voraus; Paare teilen Karten
  und Rater, also ist das KI eine Untergrenze der Unsicherheit
  (Referenzrechnung, keine exakte Überdeckung).

### 3.2 Pseudocode

```python
def paar_gates(antworten, referenz):     # je Rater
    gerichtet = [a for a in antworten if a.typ == "gerichtet"]   # 36
    ties      = [a for a in antworten if a.typ == "tie"]         # 18
    korrekt   = sum(a.wahl == referenz[a.id].staerker
                    for a in gerichtet)
    hart      = sum(ist_harte_inversion(a, referenz[a.id])
                    for a in gerichtet)
    tie_ok    = sum(a.wahl == "gleichstand" for a in ties)
    # fehlende Antworten: wahl is None -> nirgends mitgezaehlt,
    # Nenner bleibt 36/18, Fehlzahl getrennt berichtet
    return {
        "gerichtet": (korrekt, 36, korrekt >= 29),
        "harte_inversionen": (hart, 36, hart == 0),
        "tie": (tie_ok, 18, tie_ok >= 15),
        "je_kontext": zaehler_nenner_je_kontext(antworten, referenz),
        "chulane_interaktion": zaehler_nenner(
            [a for a in gerichtet if a.klasse == "chulane_interaktion"],
            referenz),                    # Nenner 12, ohne Schwelle
        "wilson95": (wilson(korrekt, 36), wilson(tie_ok, 18))}
```

---

## 4. Reihenfolge und Statuslogik

Auswertung strikt in Stufen (Pilot-Final §1.3, §9): Freeze B0–B4 →
Preflight-Gates → Blindpilot-Gates (Triaden, ICC, Abweichungen,
Paare) → Retest-Gates → Human-Holdout vollständig/blind/unberührt →
E6 je Kontext → Robustheit E7. Ein FAIL/HOLD in einer Stufe stoppt den
Übergang für den betroffenen Kontext; der Holdout bleibt dann
versiegelt oder wird nur diagnostisch entblindet und ist verbraucht
(Wahl vor Freeze, Pilot-Final §4.2). Jeder Status ist einer von
PASS / FAIL / NOT_RUN / UNKNOWN / HOLD, mit Zähler/Nenner bzw.
Schätzer + KI im Status-Report (Pilot-Final §7.4). Negative und
Null-Ergebnisse mit denselben Zahlen wie positive.

---

## 5. Power — ehrliche Rechnung vor Freeze

Pilot-Final §7.3 verlangt die Power-Simulation unter expliziten
Annahmen **vor Freeze**; ist das Kriterium mit ≥ 48 Karten je Kontext
nicht entscheidbar, wird vor der Ziehung eskaliert (Umfang per
Amendment erhöhen oder Pilot als nicht entscheidungsfähig berichten).
Schwelle senken und Holdout nach Entblindung aufstocken sind verboten.
Dieser Abschnitt liefert die Rechenvorschrift und Referenzwerte; die
bindende Simulation mit den B0–B2-Eingaben (Δ-Kappe, Δ-Verteilung am
Rahmen, Abdeckung) ist noch **NOT_RUN / UNKNOWN**.

### 5.1 Analytische Näherung für E6

Mit wahrem Mittelwert `μ = E[d]`, Streuung `σ = sd(d)`, effektivem
`n` und der Normalnäherung `L ≈ M − 1,96·σ/√n` für die
Bootstrap-Untergrenze:

```text
Power(n, μ, σ) ≈ P( M ≥ max(1,0; 1,96·σ/√n) )
               = 1 − Φ( (max(1,0; 1,96·σ/√n) − μ) / (σ/√n) )
```

Zwei strukturelle Folgen:

1. **Bei `μ = 1,0` exakt ist die Power ≈ 50 %** (für `σ ≤ ~3,5` bei
   `n = 48`), und mehr Karten ändern daran fast nichts: Die
   Punktschwelle `M ≥ 1,0` wird bei wahrem `μ = 1,0` in der Hälfte
   der Fälle verfehlt. Entscheidungsfähig ist der Pilot nur, wenn
   der wahre Mehrwert **deutlich über 1,0** liegt. „Genau 1 Punkt
   besser“ ist mit diesem Kriterium nicht nachweisbar — das ist eine
   Eigenschaft der Finalwahl, kein Rechenfehler.
2. Die KI-Bedingung bindet erst bei großer Streuung: Bei `n = 48`
   ist `1,96·σ/√48 > 1,0` genau für `σ > 3,54`. Darunter entscheidet
   praktisch allein die Punktschwelle.

Referenzwerte (Normalnäherung, `σ` als bekannt behandelt;
nachgerechnet, keine Messwerte):

Power bei `n = 48` (effektiv, nach Δ-Abdeckung):

| μ \ σ | 2 | 3 | 4 | 5 |
|---|---:|---:|---:|---:|
| 1,00 | 0,50 | 0,50 | 0,41 | 0,28 |
| 1,25 | 0,81 | 0,72 | 0,58 | 0,41 |
| 1,50 | 0,96 | 0,88 | 0,74 | 0,55 |
| 2,00 | >0,99 | 0,99 | 0,93 | 0,79 |

Benötigtes effektives `n` für 80 % Power (dieselbe Näherung;
bei `μ = 1,0` existiert kein solches `n`):

| μ \ σ | 2 | 3 | 4 | 5 |
|---|---:|---:|---:|---:|
| 1,25 | 46 | 102 | 182 | 284 |
| 1,50 | 14 | 32 | 56 | 88 |
| 2,00 | 8 | 18 | 32 | 50 |

Fehlübernahme: Bei `μ = 0` ist die PASS-Wahrscheinlichkeit bei
`n = 48` je nach `σ` 0,03 % (`σ = 2`) bis 2,5 % (`σ ≥ 4`, dort
bindet die KI-Bedingung bei ihrem nominalen Niveau). Bei `μ = 0,5`
(halber geforderter Mehrwert) sind es 4–14 %. Das Kriterium ist also
konservativ gegen Fehlübernahme und teuer bei kleinem wahren Effekt.

Beide Kontexte: Soll die Aussage „G in beiden Kontexten übernommen“
lauten und sind die Kontexte näherungsweise unabhängig, ist die
gemeinsame Power das Produkt der Einzel-Power (z. B. 0,8 · 0,8 =
0,64). Je Kontext getrennt berichtet bleibt die Einzel-Power maßgeblich;
das Produkt gehört in die Eskalationsentscheidung, wenn eine
Gesamtaussage angestrebt wird.

Effektives `n` statt geplanter 48: `n_c ≈ 48 · Abdeckung_bestimmbar ·
Anteil_mit_R_und_H`. Bei 70 % Δ-Abdeckung ist `n_c ≈ 34`, nicht 48 —
die Tabellen sind mit `n_c` zu lesen, und die Substratifizierung nach
Δ-Status (Pilot-Final §2.1) muss die geplante Zahl Δ-bestimmbarer
Karten sicherstellen, nicht nur die Gesamtzahl.

### 5.2 Generatives Szenario-Modell (für die Freeze-Simulation)

`μ` und `σ` sind nicht frei wählbar; sie folgen aus Fehler- und
Δ-Verteilung. Illustratives Modell dieser Lane (Annahmen, keine
Messwerte): `e = H − R` Laplace-verteilt mit `E|e| = MAE_H = 8`;
mit Wahrscheinlichkeit `p_nz` ist `Δ = clip(−α·e + ε, −C, C)`,
`ε ~ N(0, 1)`, sonst `Δ = 0`; `α` = Anteil des H-Fehlers, den Δ im
Mittel korrigiert; Kappe `C` als reiner Szenariowert (B0–B2-Wert ist
einzusetzen). 4.000 Replikationen je Zelle, Seed 2, KI-Bedingung per
Normalnäherung statt verschachteltem Bootstrap (Screening-Genauigkeit):

| C | α | p_nz | E[d] = μ | sd(d) ≈ σ | Power bei n = 48 |
|---:|---:|---:|---:|---:|---:|
| 4 | 0,1 | 0,5 | 0,36 | 0,93 | <0,01 |
| 4 | 0,2 | 0,5 | 0,68 | 1,26 | 0,05 |
| 4 | 0,2 | 0,8 | 1,10 | 1,46 | 0,67 |
| 4 | 0,3 | 0,5 | 0,91 | 1,46 | 0,33 |
| 4 | 0,3 | 0,8 | 1,46 | 1,63 | 0,97 |
| 8 | 0,2 | 0,5 | 0,76 | 1,48 | 0,13 |
| 8 | 0,2 | 0,8 | 1,21 | 1,74 | 0,79 |
| 8 | 0,3 | 0,5 | 1,11 | 1,94 | 0,63 |
| 8 | 0,3 | 0,8 | 1,78 | 2,24 | >0,99 |

Lesart: Unter diesen Annahmen entscheidet vor allem `p_nz` (Anteil
Karten mit Δ ≠ 0 unter den Δ-bestimmbaren) und `α`. Korrigiert Δ nur
10–20 % des H-Fehlers und wirkt auf der Hälfte der Karten, liegt `μ`
unter 1,0 und der Pilot kann E6 praktisch nicht bestehen — unabhängig
von der KI-Bedingung. Ob die realen `α`/`p_nz`/`MAE_H` so liegen, ist
**UNKNOWN**, bis B0–B2 die Δ-Verteilung am Rahmen liefern und eine
begründete Annahme für `MAE_H` (z. B. aus Blindpilot-Ankern oder
Literatur-Annahme, als Annahme gekennzeichnet) eingefroren wird.

### 5.3 Vorgeschriebene Freeze-Power-Simulation

Vor der Ziehung, protokolliert, mit eingefrorenen Annahmen:

```text
Eingaben (aus B0–B2 / Rahmen, ohne R):
  Δ-Verteilung am Rahmen je Kontext: Abdeckung, p_nz, mean|Δ|,
  mean|Δeff| (mit H-Verteilung bzw. konservativ ohne Clip),
  Kappe C, geplante Holdout-Größe und Δ-Substratifizierung
Annahmen (explizit, je Szenario):
  MAE_H ∈ {5, 8, 12} (oder begründeter engerer Satz),
  Fehlerform: Laplace und Normal (Sensitivität),
  α ∈ {0; 0,1; 0,2; 0,3; 0,4}, Δ-Rauschen sd ∈ {0,5; 1; 2},
  R-Messrauschen: sd je Human-Urteil ∈ {0, 3, 5} (Referenz = Mittel
  aus 2, Konfliktregel vereinfacht oder exakt nachgebildet)
Verfahren je Szenario und Kontext:
  S = 2.000 simulierte Holdouts der geplanten Größe
  je Holdout: d_i erzeugen, M und Bootstrap-L exakt nach §1.3
              (verschachtelt; B_sim = 2.000 zulässig, wenn der
              Unterschied zu B = 10.000 an einem Szenario gezeigt wird)
  Power = Anteil mit M ≥ 1,0 ∧ L > 0; dazu E[M], sd(d), n_c-Verteilung
Bericht:
  Power-Tabelle je Szenario × Kontext, gemeinsame Power beider
  Kontexte, Machbarkeits-Schranke mean|Δeff| ≥ 1,0 ja/nein,
  benötigte Holdout-Größe für das eingefrorene Power-Ziel
```

Freeze-Entscheide dazu (Empfehlungen, vor Ziehung zu bestätigen):
Power-Ziel 80 % im als „plausibel“ benannten Hauptszenario (nicht im
günstigsten); Mindest-`n_c` je Kontext als
Entscheidungsfähigkeits-Bedingung; Eskalationsweg nach Pilot-Final
§7.3, wenn das Ziel mit ≥ 48 Karten nicht erreichbar ist. Die
Simulation darf keine Holdout-`R`-Werte verwenden (sie existieren vor
Entblindung für die Analyse nicht) und keine Δ-Gewichte auswählen.

### 5.4 Power der übrigen Gates (Referenzrechnung)

Binomial-Referenz (unabhängige Items; geteilte Karten/Rater machen
die wahre Streuung größer — Untergrenze der Unsicherheit):

| wahre Quote p | gerichtet ≥29/36 | Tie ≥15/18 | beide, je Rater | alle 3 Rater* |
|---:|---:|---:|---:|---:|
| 0,50 | <0,001 | 0,004 | <0,001 | <0,001 |
| 0,70 | 0,11 | 0,16 | 0,02 | <0,001 |
| 0,80 | 0,57 | 0,50 | 0,28 | 0,02 |
| 0,85 | 0,84 | 0,72 | 0,60 | 0,22 |
| 0,90 | 0,98 | 0,90 | 0,88 | 0,68 |
| 0,95 | >0,99 | 0,99 | 0,99 | 0,97 |

\* Produkt unter Unabhängigkeit der Rater; gemeinsame Items und
Referenz erzeugen positive Abhängigkeit, der wahre Wert liegt
zwischen „je Rater“ und dem Produkt. Lesart: Die Paar-Gates sind als
Verfahrensprüfung scharf — ein Rater mit wahrer Trefferquote 0,85
besteht beide Gates nur mit ~60 % Wahrscheinlichkeit, alle drei
Rater zusammen (unabhängig gerechnet) mit ~22 %. Das ist kein Grund,
die Schwelle zu senken; es ist vor Freeze zur Kenntnis zu nehmen,
damit ein FAIL nicht als Überraschung oder als Messfehler fehlgedeutet
wird. Harte Inversionen: schon eine wahre Rate von 2 % je Paar gibt
`1 − 0,98^36 ≈ 52 %` Wahrscheinlichkeit für mindestens eine je Rater.

ICC bei `n = 24, k = 3` (Simulation dieser Lane: Normalmodell,
8.000 Replikationen, Seed 1, Rater-Varianzanteil 0–5 %): Bei wahrem
ICC 0,80 liegt der Schätzer median bei ≈ 0,80, 5–95-%-Spanne etwa
[0,65; 0,89], `P(Schätzer ≥ 0,80) ≈ 0,48–0,51`. Bei wahrem ICC 0,85:
`P ≈ 0,79`; bei 0,90: `P ≈ 0,93–0,98`; bei 0,70: `P ≈ 0,08–0,10`.
Das Gate trennt also grob „0,70 vs. 0,85+“, entscheidet aber im
Bereich 0,78–0,83 faktisch per Münzwurf. KI-Bericht ist deshalb
Pflicht, und ein ICC von z. B. 0,81 mit KI [0,62; 0,91] ist als
„Gate bestanden, Präzision gering“ zu berichten — nicht als Beleg
für hohe Übereinstimmung.

---

## 6. Synthetische Tests (vor erster Bewertung, Pilot-Final §7.1)

Die Auswerteskripte sind an synthetischen Daten mit bekanntem
Ergebnis zu prüfen, inkl. Tie-/Grenzfällen. Mindestfälle:

```text
MAE:
  d = [2, 0, −1, 3]            → M = 1,0 exakt (Punktteil erfüllt),
                                  L aus Bootstrap < 1, reproduzierbar
                                  bei gleichem Seed/Hash, verschieden
                                  bei anderem context_id
  alle d_i = 0 (Δ = 0 überall) → M = 0, KI = [0, 0], E6 FAIL (L nicht > 0)
  alle d_i = 2                 → M = 2, KI = [2, 2], E6 PASS
  Δ unbekannt bei der Hälfte  → n_c halbiert, keine 0-Einsetzung;
                                  verdünnte Sensitivität getrennt
  H = 99, Δ = +8, R = 100      → G = 100 (Clip), Δeff = 1, d = 1 − 0 = 1
  n_c = 0                      → UNKNOWN, kein Absturz, kein PASS
ICC:
  perfekte Übereinstimmung, Karten verschieden → ICC = 1
  Rater B = Rater A + 10 konstant              → ICC < 1 (absolut!),
                                  Konsistenz-ICC wäre 1 — Test trennt beides
  alle Urteile identisch                       → UNKNOWN (0/0), nicht 1
  handgerechnetes 4×3-Beispiel gegen ANOVA-Formel §2.1 (Toleranz 1e-12)
  2 fehlende Urteile                           → n sinkt, Ausschluss gezählt;
                                  > 5 % fehlend → HOLD
Paare:
  29/36 korrekt, 0 hart, 15/18 Tie             → PASS (Grenze inklusiv)
  28/36 bzw. 14/18                             → FAIL
  36/36 korrekt, aber 1 harte Inversion        → FAIL (unmöglich nach
                                  Zählweise §3.1 — Test prüft genau das:
                                  Kategorien summieren sich auf 36)
  Tie-Antwort auf gerichtetes Paar             → nicht korrekt, nicht hart
Bootstrap:
  gleicher Vertragshash → bitidentische KI in zwei Läufen/Umgebungen
  Resampling-Einheit Karte: künstlich korrelierte a_i/b_i dürfen die
  KI-Breite nicht wie unabhängiges Resampling verändern
```

---

## 7. Offene Freeze-Entscheide aus dieser Lane

1. Perzentildefinition, RNG-Implementierung + Bibliotheksversion,
   Seed-Ableitung (§1.3) — Empfehlungen stehen, Bestätigung fehlt.
2. Mindest-`n_c` je Kontext und Power-Ziel (Empfehlung 80 % im
   Hauptszenario) samt Eskalationsweg (§5.3).
3. Umgang mit degenerierten ICC-Bootstrap-Replikaten (Empfehlung
   5-%-Regel, §2.2) und mit fehlenden Paarurteilen (Empfehlung:
   Nenner bleibt geplant, §3.1).
4. B0–B2-Eingaben für die bindende Power-Simulation: Δ-Kappe,
   Δ-Verteilung/Abdeckung am Rahmen je Kontext, begründete
   `MAE_H`-Annahme. Bis dahin ist die Entscheidungsfähigkeit des
   Piloten für E6 **UNKNOWN** — die Referenzrechnung (§5.1/§5.2)
   zeigt, dass sie wesentlich an `p_nz`, `α` und `mean|Δeff|` hängt
   und bei wahrem Mehrwert nahe 1,0 strukturell bei ~50 % Power liegt.

*Ende der B4-Statistik-Spezifikation. Nächster Schritt ist der Freeze
B0–B4 inkl. Power-Simulation — nicht die erste Bewertung.*

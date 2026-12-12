# CCER Phase B / B2 — Datenvertrag Finalwahl `CPL-CCER-V3-HYBRID`

> **SUPERSEDED IN VERSION/DETAIL (Disposition 2026-12-12,
> `phase-b-disposition-superseded.md`):** Freeze-ID
> `CPL-CCER-V3-HYBRID/2.0.0` und `q_P ≤ 0,5` (inkl. 0) dieser
> Datei sind durch Methodenfreeze v3 (3.0.0, `q_P ∈ (0; 0,5]`)
> ersetzt; bei Widerspruch gilt v3, im Scope zusätzlich
> `phase-b-b5-scope-amendment.md`. Diese Datei bleibt als
> Herkunft des Datenvertrags im Paket, ist aber allein kein
> aktivierter Vertrag. Aktivierung erst als v4.0.0 nach
> Fresh-Eye + Hans-Go. Pilot NOT_RUN, Produktion BLOCKED.

| | |
|---|---|
| Stand | 2026-12-12 |
| Arbeitspaket | **B2 — Datenvertrag inkl. Schließung der 5 P1 aus dem #2325-Review** |
| Status | **Versionierter Freeze-Vertrag (Spezifikation), nicht aktiviert, keine Produktion, kein Repo-Push** |
| Formel-/Freeze-ID | `CPL-CCER-V3-HYBRID/2.0.0` |
| Schema-ID / -Version | `ccer-v3-hybrid` / `2.0.0` |
| Grundlage | `phase-a-bericht.md`, `phase-b-entscheidungsvorlage.md`, `phase-b-pilot-vorregistrierung.md`, `datenvertrag-entwurf.md`, `phase-b-datenvertrag-review.md` (PR #2325, 5 P1) |
| Geltung | Bei Widerspruch ersetzt diese Datei die Entwürfe und frühere Hybrid-Parameterstände in Formel, Vorzeichen, Mindest-n, Kontext, Null-Semantik, Lineage und Rundung. Sie aktiviert keinen Score. |

> **Grundsatz:** Unbekannt ist `null`, niemals `0`. `0` ist nur ein
> gemessenes qualifizierendes Neutrallergebnis oder ein ausdrücklich
> zensiertes U-Ergebnis (§5.4). **NOT_RUN ist nicht PASS, UNKNOWN ist
> nicht PASS.** Die Negativtests in §12 sind spezifiziert, hier **nicht
> ausgeführt** (keine Implementierung beauftragt). Kalibrierung:
> **NOT_ESTABLISHED**. Kein Eingang in den Stärke-Index; H, Δ, G getrennt.

---

## 1. Finale Festlegungen (verbindlich, Freeze-Parameter)

| Punkt | Festlegung |
|---|---|
| H | `H_roh = 0,45·K1 + 0,25·K2 + 0,30·K4 + 0,30·K3`, `K1/K2/K4 ∈ [0,100]`, `K3 ∈ [−40,+40]`; `H = round5_half_up(clip(0,100,H_roh))` (§4). |
| Δ | `Δ = clip(−4,+4, 1,5·U + 2,0·P + 0,5·Q)`. Keine Renormierung, keine Gewichts-Umverteilung. |
| U | **Bedingt symmetrisch**, `U ∈ [−1,1]`. `n_eff ≥ 100`, Priorstärke 50 auf `p_role`, konservatives 95 %-Intervall, Sättigung ±20 pp. **Negativ nur bei belegter Auswahlmöglichkeit** (§5). |
| P | **Symmetrisch**, nur Matched-Winrate. **≥ 300 Spiele je Arm**, ≥ 25 Decks, ≥ 20 Piloten, Pilotkonzentration ≤ 15 % und bekannt. **Qualitätsdeckel `q_P ≤ 0,5`** (§6). Cast-vs-Library nur deskriptiv, 0 Punkte. |
| Q | Symmetrisch, ≥ 2 unabhängige Quellen, `Q = t·Σq_i/(n+2)`; im Primärmodell ist `t = 1` (exakter Kontext, §3), die Formel bleibt für deklarierte Sensitivität allgemein (§7). |
| Tisch/Kontext | **Strikte Tischtrennung ohne Transfer im Primärmodell**: Commander, Bracket, Strategie (id+Version) und `pod_size` müssen exakt übereinstimmen, sonst ist das Signal nicht `JOINED` und trägt nichts bei. Keine Kontextfaktoren 0,5/0,25 im Primärmodell. |
| Bracket | **B3 wird nie gepoolt** — kein Bracket wird gepoolt. Nenner aus mehreren Brackets ohne Split sind unzulässig. |
| G | Ohne beitragenden Kanal: **`G = null`, Status `BLIND_ONLY`** (H getrennt anzeigen). Kein `G = H` bei fehlender Evidenz. |
| Zustände | **`OBSERVED` / `JOINED` / `ADMISSIBLE` / `CONTRIBUTING`** sind getrennte, geschachtelte Zustände je Signal (§2). Abdeckung wird je Zustand getrennt gezählt. |
| Lineage | Jedes Signal trägt: `oracle_id`, `digest`, `source`, `snapshot`, `family`, `lineage`, `commander`, `bracket`, `strategy`, `pod_size`, `num`, `den`, `effective_n`, `retrieved_at`, `eligibility` (§9.2). |
| Rundung | H und G-Anzeige: **Half-up aufs 5er-Raster**. **Δ ohne Zwischenrundung** (§8.3). |
| Eine Funktion | Genau eine reine Berechnungsfunktion (§11) ist die einzige Wahrheit für Primärmodell, Sensitivität und Applied Run. |

**Ersetzte Alt-Parameter (ausdrücklich nicht mehr gültig):** U
positive-only; P-Mindest-n 200/Arm; P-Shrinkage `n/(n+200)` als
Primärformel (ersetzt durch `q_P ≤ 0,5`, §6.3 — kein doppelter
Abschlag); Kontextfaktoren 1,0/0,5/0,25 als Primärmodell-Transfer
(nur noch deklarierte Sensitivität, §3.3); `G = H` bei fehlender
Evidenz; Aggregat-Kontext „4–8P“.

### 1.1 Strukturelle Schranken (Arithmetik)

`|U| ≤ 1`, `|P| ≤ 0,5` (wegen `q_P ≤ 0,5` und Skalenclip),
`|Q| < 1` ⇒ `|Δ| < 1,5 + 1,0 + 0,5 = 3,0`. Die ±4-Kappe ist ein
Sicherheitsnetz, strukturell nie bindend; Kappen-Sensitivität stützt
die Kappenwahl nicht (Review P2-2). Zwei Karten können sich extern um
höchstens knapp 6 Punkte unterscheiden — unter dem Rauschgate 10.

### 1.2 Schließung der 5 P1 aus dem #2325-Review (spezifiziert)

| P1 | Schließung |
|---|---|
| P1-1 Kontext-/Herkunftsbindung fehlt | Ziel- und Signalkontext Pflicht (§3, §9); Caller-Felder `context_factor`/`quality`/`reliability_factor` verboten (§9.4); Snapshot-Manifest + CAS (§10.2); Aggregat-Kontexte verboten. |
| P1-2 Null-Semantik bricht aggregiert | `Δ = null`, `G = null`, `BLIND_ONLY` ohne `CONTRIBUTING`-Kanal (§8); U-Null ohne Auswahlbeleg ist `CENSORED_ZERO`, nicht neutral-qualifizierend (§5.4). |
| P1-3 Applied Run nicht reproduzierbar | §10.3: Generator, Eingaben, Hashes, Freeze-/Config-Version sind Pflichtbestandteil jedes Laufs. |
| P1-4 Dedup fehlerhaft/unauditierbar | §10.1: Suffizienz schlägt Insuffizienz, Widerspruch ⇒ `CONTRADICTORY` statt `quality`-Sieger, ID-Kanonisierung, namensraum-qualifizierte Familien, jeder verworfene Datensatz mit Grund. |
| P1-5 Sensitivität = zweite Implementierung | §11 + §10.4: eine reine Funktion; Sensitivität nur über versionierte Config-Objekte, fail-closed. |

---

## 2. Zustandsmodell: OBSERVED / JOINED / ADMISSIBLE / CONTRIBUTING

Vier getrennte Zustände je Signal, strikt geschachtelt:
`CONTRIBUTING ⊆ ADMISSIBLE ⊆ JOINED ⊆ OBSERVED`. Kein Zustand darf aus
einem anderen geschlossen oder mit ihm zusammengezählt werden.

| Zustand | Bedeutung | Prüfung |
|---|---|---|
| `OBSERVED` | Die Signalzeile existiert in einer Quelle/einem Snapshot mit vollständigen Lineage-Feldern (§9.2). Sagt nichts über Zielpassung. | Schema-valid, Snapshot referenziert. |
| `JOINED` | Das Signal gehört exakt zum Zielkontext: `oracle_id` + `digest` der Karte, Commander-Menge, `bracket`, `strategy` (id+Version), `pod_size` stimmen exakt überein. | Join-Schlüsselvergleich, kein Transfer, kein Pooling. |
| `ADMISSIBLE` | Zusätzlich zulässig: Quelle/Snapshot im Freeze-Manifest (Seq/Digest ok), Methode zulässig (z. B. P nur matched, U-Nenner vollständig), Mindest-n/Gates erfüllt, `eligibility` vom Validator nachgerechnet und bestätigt. | §5–§7, §10.2. |
| `CONTRIBUTING` | Zusätzlich ausgewählt und qualifizierend: Dedup/Widerspruchsprüfung bestanden (§10.1) und der Kanal geht mit seinem Wert (auch gemessener 0 bei P/Q bzw. neutralem U mit Auswahlbeleg) in Δ ein. | §8.1. |

Regeln:

- Jedes Signal im Ergebnis trägt vier Booleans
  (`observed/joined/admissible/contributing`), den erreichten
  Höchstzustand und bei Stopp einen Grundcode (z. B.
  `NOT_JOINED_POD`, `INADMISSIBLE_SNAPSHOT`, `INSUFFICIENT_N`,
  `CENSORED_ZERO`, `CONTRADICTORY_DUPLICATE`).
- Abdeckung wird immer als vier getrennte Zähler/Nenner berichtet
  (beobachtet / gejoint / zulässig / beitragend). „Vorhanden“ ist nie
  ein Synonym für „beitragend“ — genau die Verwechslung hinter den
  4.160 U-„OK“-Δ=0-Fällen im #2325-Applied-Run (Review P1-2).
- Q: Jede Guide-Quelle hat eigene Zustände; eine Quelle ist erst
  `CONTRIBUTING`, wenn mindestens 2 unabhängige Quellen `ADMISSIBLE`
  sind und Q gebildet wird. Eine einzelne zulässige Quelle bleibt
  `ADMISSIBLE`, nicht beitragend.
- U mit `CENSORED_ZERO` (§5.4) ist höchstens `ADMISSIBLE`.
- Kanalstatus (Richtung) ist eine **andere Achse** als der Zustand:
  `POSITIVE / NEGATIVE / NEUTRAL / CENSORED_ZERO / CONTRADICTORY /
  MISSING` (§8.2). Zustand sagt „wie weit kam das Signal“, Status sagt
  „was sagt es“.

---

## 3. Zielkontext und strikte Trennung (Primärmodell)

### 3.1 Zielkontext

```
Zielkontext = (card_oracle_id, card_digest,
               commander_oracle_ids, commander_digest,
               bracket, strategy{id, version}, pod_size)
```

- Oracle-IDs (UUID), keine Namen als Schlüssel. `commander_oracle_ids`:
  sortierte Liste (1 ID, bei Partnern 2); die Kombination ist der
  Kontext, nicht jede ID einzeln.
- `bracket`: Integer 1–5, Pflicht, kein Default.
- `strategy`: `{id, version}`, beide Pflicht. Versionswechsel = neuer
  Kontext.
- `pod_size`: Integer 4–8, Einzelwert. `"4-8"`, `"6–8"`, Bereiche und
  Listen sind Validierungsfehler. Keine Interpolation.

### 3.2 Join-Regel (kein Transfer)

Ein Signal ist genau dann `JOINED`, wenn **alle** Schlüssel exakt
passen: Karten-`oracle_id` und -`digest`, Commander-Menge, `bracket`,
`strategy` (id+Version), `pod_size`. Abweichung oder `null` in einem
Schlüssel ⇒ nicht `JOINED`, Beitrag `null`, Grundcode im Ergebnis.
Insbesondere:

- **B3 nie poolen:** B3-Ziel nimmt nur B3-Signale; ein Nenner mit
  `cohort_brackets ≠ {3}` (allgemein `≠ {bracket}`) ist unzulässig,
  auch wenn er „überwiegend B3“ wäre.
- Tischgrößen werden nie übertragen: 4P-Evidenz sagt im Primärmodell
  nichts über 8P — auch nicht diskontiert.
- Strategie unverifiziert (`strategy = null` im Signal) ist im
  Primärmodell nicht `JOINED`. Ehrliche Folge: Evidenz ohne
  Strategie-/Tischbezug trägt primär nichts bei; ihre Menge wird als
  `OBSERVED`-aber-nicht-`JOINED` berichtet statt still diskontiert.

### 3.3 Sensitivität mit Transfer (nicht Primärmodell)

Eine deklarierte Sensitivitäts-Config darf Kontextfaktoren
1,0/0,5/0,25 (exakt / Strategie unverifiziert / Pod unbekannt oder
abweichend) definieren. Solche Läufe tragen eine eigene
Config-/Freeze-ID mit Suffix `-TRANSFER-SENS`, werden nie mit
Primär-Ergebnissen gemischt, erzeugen kein primäres G und werden als
„Transfer-Annahme, unkalibriert“ etikettiert. Bracket-Pooling bleibt
auch dort verboten (falscher Bracket = ausgeschlossen).

### 3.4 Nicht-Score-Felder

Simulation, Preis, Besitz, Salt, Views und Caller-Qualitätsbehauptungen
haben kein Eingabefeld und werden als unbekannte Zusatzfelder
abgelehnt (`additionalProperties: false`, §9.4), nicht ignoriert.

---

## 4. Blindurteil H

```
H_roh = 0,45·K1 + 0,25·K2 + 0,30·K4 + 0,30·K3
H     = round5_half_up(clip(0, 100, H_roh))
```

- `K1` Rollenwirkung, `K2` Ressourceneffizienz, `K4` Floor/Robustheit:
  je Zahl in [0, 100]. `K3` Zusatz-Fit ohne Doppelzählung: Zahl in
  [−40, +40]; `K3 = 0` heißt begründet neutral, `K3 = null` heißt
  unbeurteilbar.
- Fehlt eine Komponente (`null`), ist `H = null` — keine Teilformel,
  kein Imputieren. Dann ist auch `G = null` (Status `H_MISSING`, §8.2),
  Δ bleibt getrennt berechenbar.
- Koeffizienten werden **nicht normiert**: K1=K2=K4=100, K3=0 ⇒
  `H_roh = 100`; K3=+40 ⇒ `H_roh = 112` ⇒ Clip 100; K3=−40 bei sonst 0
  ⇒ `H_roh = −12` ⇒ Clip 0. Diese Sättigung ist Vertragsbestandteil und
  wird nicht still „korrigiert“; eine Normalisierung wäre eine neue
  Freeze-Major-Version.
- `round5_half_up(x) = 5 · floor(x/5 + 0,5)` für `x ∈ [0,100]`
  (62,5 → 65; 57,5 → 60). Kein Banker's Rounding.
- Beispiel: K1=70, K2=55, K4=60, K3=0 ⇒
  `H_roh = 31,5 + 13,75 + 18 + 0 = 63,25` ⇒ `H = 65`.
- H ist Eingabe der Δ-Funktion als fertiger Rasterwert; die Funktion
  validiert `H ∈ {0,5,…,100}` oder `null` und lehnt Rasterverstöße ab
  statt sie zu runden. Die K-Komponenten gehören zum H-Datensatz
  (Rubrikversion, Rater-Pseudonym, Blind-Flag), nicht zum Evidenzsignal.
- Das holistische Gegenurteil ist eine eigene Aussage neben H, nie
  Eingang in H, Δ oder G.

---

## 5. U — bedingt symmetrische Usage

### 5.1 Eingaben (zusätzlich zu §9.2)

`num` = Zahl verschiedener Decks der Kohorte mit der Karte,
`den` = Zahl verschiedener Decks der Kohorte, `effective_n` = Den
nach Duplikat-/Near-Dupe-Cluster-Kollaps (`effective_n ≤ den`),
`p_role ∈ (0,1)` = Rollenreferenz desselben Kontexts aus demselben
Snapshot (mit eigener Lineage: Rollentaxonomie-Version, Quelle,
Snapshot — ein `p_role` ohne Provenienz macht U unzulässig),
`selection_opportunity`-Block (§5.3).

### 5.2 Zulässigkeit (`ADMISSIBLE`)

- `JOINED` (§3.2) und Snapshot im Manifest (§10.2).
- **`effective_n ≥ 100`**, sonst `INSUFFICIENT_N` (nicht 0).
  `0 ≤ num ≤ den`, `den ≥ effective_n ≥ 100`.
- Nenner vollständig und zeilenweise: Die Karte hat eine explizite
  Zeile (`num` darf echtes 0 sein). Fehlende Zeile in einer
  kategorie-gekappten Quelle (z. B. EDHREC-Top-50/Floor) ist
  `MISSING`, nie `num = 0`.
- `cohort_brackets = {bracket}` (kein Pooling, §3.2).
- Skalierung auf effektive Zählung: `num_eff = num · effective_n/den`
  (Rate bleibt, Präzision sinkt mit Duplikaten).

### 5.3 Belegte Auswahlmöglichkeit (Gate für negatives U)

`selection_opportunity.proven` ist nur dann `true`, wenn der Validator
alle Bedingungen aus den Feldern nachrechnet (Caller-Behauptung allein
genügt nicht):

1. `denominator_complete = true`: vollständige Listen-Kohorte, jede
   Karte der Kandidatenmenge ist im Nenner bestimmbar (beobachtet oder
   echtes 0), keine Kategorie-Kappung, kein Inclusion-Floor.
2. `card_was_selectable = true`: Karte war im Snapshot-Zeitraum legal
   und für diesen Commander/Bracket/Strategie/Pod überhaupt wählbar
   (nicht erst später erschienen, nicht gebannt, Farbidentität passt).
3. `absence_is_observed_zero = true`: Nichtwahl ist beobachtet
   (explizite 0-Zeile aus vollständigen Listen), nicht aus Abwesenheit
   in einem Aggregat erschlossen.
4. Quelle ist im Manifest als `COMPLETE_LIST_COHORT` registriert.

Fehlt ein Beleg, ist negatives U verboten — positives U bleibt möglich.

### 5.4 Formel und Status

Beta-Posterior mit Priorstärke 50 auf `p_role`:

```
α = num_eff + 50·p_role
β = (effective_n − num_eff) + 50·(1 − p_role)
p̃ = α / (α + β) = (num_eff + 50·p_role) / (effective_n + 50)
[L, U95] = [Beta-Quantil(0,025; α, β), Beta-Quantil(0,975; α, β)]
```

`[L, U95]` ist das zweiseitige 95 %-Kredibilitätsintervall; die
verwendete Grenze ist damit konservativ (2,5 % je Seite). Keine
Normalapproximation. Dann:

```
wenn L > p_role:        U = +min(1, (L − p_role) / 0,20)     POSITIVE
sonst wenn U95 < p_role
     und Auswahl belegt: U = −min(1, (p_role − U95) / 0,20)   NEGATIVE
sonst wenn U95 < p_role
     ohne Auswahlbeleg:  U = 0, Status CENSORED_ZERO,
                          ADMISSIBLE, aber nicht CONTRIBUTING
sonst (Intervall enthält p_role):
     Auswahl belegt:     U = 0, Status NEUTRAL, CONTRIBUTING
     ohne Auswahlbeleg:  U = 0, Status CENSORED_ZERO,
                          ADMISSIBLE, aber nicht CONTRIBUTING
```

Begründung der Zensur: Ohne Auswahlbeleg ist U=0 kein Neutrallergebnis,
sondern „kein positiver Überschuss nachgewiesen; negativer Befund
nicht prüfbar“. Es darf allein kein Δ/G erzeugen (P1-2). Mit
Auswahlbeleg ist das Intervall beidseitig interpretierbar, U=0 ist
gemessen neutral und beitragend.

Beispiele (`p_role = 0,20`, exakter Kontext; nachgerechnet):

| num/den | L | U95 | U | Status |
|---|---:|---:|---:|---|
| 440/769 | 0,5153 | 0,5834 | **+1,000** (Sättigung) | POSITIVE |
| 100/200 | 0,3791 | 0,5018 | **+0,895** | POSITIVE |
| 20/200 | 0,0828 | 0,1630 | **−0,185** nur mit Auswahlbeleg, sonst `CENSORED_ZERO` | NEGATIVE / zensiert |
| 0/1000 | 0,0046 | 0,0162 | **−0,919** nur mit Auswahlbeleg, sonst `CENSORED_ZERO` | NEGATIVE / zensiert |

---

## 6. P — symmetrische Matched-Winrate mit Qualitätsdeckel

### 6.1 Eingaben

Zwei Arme desselben Kontexts: mit Karte (`wins_with`, `games_with`)
und ohne Karte (`wins_without`, `games_without`), gematcht nach der
im Manifest registrierten Matching-Methode; dazu
`distinct_decks`, `distinct_pilots`, `max_pilot_share`
(größter Anteil eines Piloten an allen Spielen beider Arme) und
`quality_class` (Registry-Schlüssel, §6.3). In den generischen
Lineage-Feldern gilt `num = wins_with + wins_without`,
`den = games_with + games_without`, `effective_n = min(games_with,
games_without)`; die Arm-Felder sind zusätzlich Pflicht.

### 6.2 Zulässigkeit (`ADMISSIBLE`) — alle Bedingungen

- `JOINED` inkl. exakter `pod_size` (kein Tisch-Transfer für P).
- **`games_with ≥ 300` und `games_without ≥ 300`**, sonst
  `INSUFFICIENT_N`.
- `distinct_decks ≥ 25`, `distinct_pilots ≥ 20` (gesamt; Arm-Werte
  werden berichtet).
- `max_pilot_share` bekannt und `≤ 0,15`. Unbekannt = unzulässig,
  nicht „vermutlich ok“.
- Methode = `MATCHED_WINRATE` aus dem Manifest. Cast-vs-Library,
  Cast-Winrate, Library-Winrate: `DESCRIPTIVE_ONLY`, 0 Punkte, nie
  `ADMISSIBLE` als P.
- `0 ≤ wins ≤ games` je Arm; keine Poolung über Brackets/Pods/
  Commander; Spiele zählen über Deck-Cluster, nicht über Partien
  doppelt (Lineage-Regel R9 des Phase-A-Audits).

### 6.3 Formel, `d*` und Qualitätsdeckel

```
d = wins_with/games_with − wins_without/games_without
[lo, hi] = Newcombe-Wilson-95%-Intervall für die Differenz
           zweier Anteile (Wilson-Score je Arm, z = 1,959964)
d* = lo, wenn lo > 0;  hi, wenn hi < 0;  sonst 0
P  = q_P · clip(−1, +1, d* / 0,10)
```

- Skala: 10 Prozentpunkte konservative Differenz (`d* = ±0,10`)
  sättigen den Klammerterm bei ±1.
- **`q_P ∈ [0, 0,5]`** ist der Qualitätsdeckel: Er wird nicht vom
  Caller gesetzt, sondern aus der eingefrorenen Registry-Tabelle
  `quality_class → q_P` abgeleitet (Matching-Güte, Beobachtungsdesign;
  P ist beobachtend, nicht kausal — daher der Deckel 0,5 statt 1).
  Fehlt die Klasse in der Tabelle oder ist `q_P > 0,5`, ist P
  unzulässig. Kein zusätzliches Shrinkage `n/(n+200)` im Primärmodell
  (ersetzt, kein Doppelabschlag).
- Enthält das Intervall die 0, ist `P = 0`, Status `NEUTRAL`,
  beitragend (gemessen, nicht fehlend) — sofern alle Gates erfüllt
  sind. `d*` statt Punktschätzer: Gezählt wird nur der Teil der
  Differenz, der das Unsicherheitsband übersteigt.

Beispiele (`q_P = 0,5`, exakter Kontext; nachgerechnet):

| mit | ohne | d | [lo, hi] | d* | P |
|---|---|---:|---|---:|---:|
| 180/300 | 120/300 | +0,200 | [+0,120, +0,276] | +0,120 | **+0,500** (Deckel) |
| 165/300 | 135/300 | +0,100 | [+0,020, +0,178] | +0,020 | **+0,100** |
| 120/300 | 180/300 | −0,200 | [−0,276, −0,120] | −0,120 | **−0,500** (Deckel) |

---

## 7. Q — Guide-Evidenz, symmetrisch, ≥ 2 Quellen

### 7.1 Quellen und `q_i`

Jede Guide-Quelle ist ein eigenes Signal mit eigenen Lineage-Feldern
und Zuständen (§2). `q_i` wird aus der eingefrorenen Bewertungsart
abgeleitet, nicht frei vom Caller gesetzt:

| `assessment` | `q_i` | zählt? |
|---|---:|---|
| `RECOMMENDED` (mechanisch begründet) | +1,0 | ja |
| `CONDITIONAL` (bedingt empfohlen, Begründung vorhanden) | +0,5 | ja |
| `NEUTRAL_EXPLICIT` (ausdrücklich neutral bewertet) | 0,0 | ja |
| `CONDITIONAL_CUT` | −0,5 | ja |
| `RECOMMENDED_CUT` | −1,0 | ja |
| `MENTION` (nur erwähnt) | — | **nein** |
| `LOOP_ONLY` (nur Combo-/Loop-Erwähnung ohne Deck-Fit-Urteil) | — | **nein** |

In den generischen Feldern gilt je Q-Signal: `num = 2·q_i ∈
{−2,−1,0,+1,+2}`, `den = 2`, `effective_n = 1` (eine Quelle). Der
Validator rechnet `q_i` aus `assessment` nach und prüft `num`
dagegen; maßgeblich für Q sind die Einzel-`q_i` der gezählten
Quellen, die im Ergebnis auditierbar bleiben.

### 7.2 Zulässigkeit und Unabhängigkeit

- Quelle muss `JOINED` sein (exakter Commander/Bracket/Strategie/Pod).
  Ein Guide ohne Kontextbindung ist `OBSERVED`, nicht beitragend.
- Unabhängigkeit über Registry: verschiedene `source`-Registry-IDs,
  verschiedene kanonisierte `lineage`, verschiedene
  `independence_group`. Zwei Pseudonyme derselben Lineage/Gruppe zählen
  einmal; widersprechen sie sich, ist die Gruppe `CONTRADICTORY` und
  zählt nicht (§10.1).
- **Mindestens 2 gezählte unabhängige Quellen**, sonst Q = `null`
  (Status `MISSING` bei 0, `INSUFFICIENT_SOURCES` bei 1; die eine
  Quelle bleibt `ADMISSIBLE`, nicht `CONTRIBUTING`).

### 7.3 Formel

```
Q = t · Σq_i / (n + 2),   n = Zahl gezählter unabhängiger Quellen
```

- Primärmodell: `t = 1` (alle gezählten Quellen exakt gejoint).
  Sensitivität (§3.3): `t = min` der Kontextfaktoren der gezählten
  Quellen.
- Der `+2`-Term ist die Shrinkage gegen Kleinst-`n`: Zwei volle
  Empfehlungen geben `Q = 2/4 = 0,5`, nicht 1; erst viele Quellen
  nähern sich ±1, erreichen es nie.
- Status nach Vorzeichen von Q (`POSITIVE/NEGATIVE/NEUTRAL`);
  `mixed_sign = true`, wenn positive und negative `q_i` zugleich
  vorliegen (Widerspruch wird ausgewiesen, aber formelgemäß verrechnet,
  nicht durch einen Sieger ersetzt).

Beispiele (`t = 1`): `[+1,+1] → Q = +0,500`; `[+1,−1] → Q = 0`
(neutral, `mixed_sign`); `[+1,+0,5] → Q = +0,375`;
`[−1,−1] → Q = −0,500`; `[+1,+1,+1] → Q = 0,600`.

---

## 8. Aggregation: Δ, G, BLIND_ONLY, Rundung

### 8.1 Beitragende Kanäle

Ein Kanal ist beitragend, wenn er mindestens ein `CONTRIBUTING`-Signal
hat (Q: mindestens 2 beitragende Quellen) und einen Wert liefert:

- U beitragend: `U ≠ 0` (positiv oder belegt negativ) oder `U = 0`
  neutral **mit** Auswahlbeleg.
- P beitragend: alle Gates erfüllt, inkl. `P = 0` neutral.
- Q beitragend: `n ≥ 2`, inkl. `Q = 0` neutral/gemischt.

Nicht beitragend: fehlend, nicht gejoint, unzulässig, insuffizient,
`CENSORED_ZERO`, widersprüchlich verworfen, nur 1 Guide-Quelle.

### 8.2 Δ/G und Status

```
wenn kein Kanal beitragend:
    Δ = null;  G = null;  g_status = BLIND_ONLY
sonst:
    Δ_roh = 1,5·U_beitrag + 2,0·P_beitrag + 0,5·Q_beitrag
            (nicht beitragende Kanäle fehlen in der Summe;
             ihre Gewichte werden nicht umverteilt)
    Δ = clip(−4, +4, Δ_roh)
    wenn H == null:  G = null;  g_status = H_MISSING
    sonst:           G_roh = clip(0, 100, H + Δ)
                     G = round5_half_up(G_roh)
                     g_status = COMPLETE, wenn alle 3 Kanäle beitragend
                                PARTIAL sonst
```

- `BLIND_ONLY` heißt: H darf getrennt angezeigt werden, es existiert
  kein evidenzadjustierter Wert. Der Detailgrund (alle `MISSING` vs.
  nur insuffizient vs. nur `CENSORED_ZERO` vs. nur nicht gejoint) steht
  in den Signal-Grundcodes und in der Zustandszählung (§2), wird aber
  nicht zu einem G-Wert verdichtet.
- Kanalstatus je Kanal: `POSITIVE / NEGATIVE / NEUTRAL /
  CENSORED_ZERO / CONTRADICTORY / INSUFFICIENT / MISSING`, getrennt
  vom Zustand (§2) und vom `g_status`.
- Beispiel: H = 65, nur U = +0,895 beitragend ⇒ `Δ = 1,343`,
  `G_roh = 66,343`, `G = 65`, `PARTIAL`. Die Anzeige bleibt 65; Δ ist
  der informative Wert und wird ungerundet mitgeführt.

### 8.3 Rundungsvertrag

- **Keine Zwischenrundung:** `q_i`, `d*`, Intervallgrenzen, U, P, Q,
  Beiträge, `Δ_roh`, `Δ`, `G_roh` werden mit voller Präzision
  gerechnet und im Ergebnis als Zahlen (nicht als gerundete Strings)
  ausgegeben. Anzeigeformatierung außerhalb der Funktion darf runden,
  verändert aber keine gespeicherten Werte.
- Gerundet wird nur: H aus den Komponenten (§4) und G aus `G_roh`,
  jeweils Half-up aufs 5er-Raster. Ties: 62,5 → 65, 57,5 → 60.
  Kein Banker's Rounding, kein `round()` auf 4 Dezimalstellen im
  Rechenpfad (Review P2-1).
- `−0,0` wird zu `0,0` normalisiert; `Δ = 0` aus beitragenden neutralen
  Kanälen ist ein gemessener Wert und von `Δ = null`/`BLIND_ONLY`
  strikt zu unterscheiden.

---

## 9. Datensatz- und Signal-Schema

### 9.1 Zieldatensatz (Eingabe der Funktion)

| Feld | Typ | Regel |
|---|---|---|
| `schema_id`, `schema_version` | const / SemVer | `ccer-v3-hybrid`, Major muss unterstützt sein, sonst Ablehnung. |
| `freeze_id` | string | Muss zur Config passen (§10.5), sonst Ablehnung. |
| `card_oracle_id`, `card_digest` | UUID, `sha256:…` | Pflicht. |
| `commander_oracle_ids`, `commander_digest` | sortierte UUID-Liste, `sha256:…` | Pflicht. |
| `bracket`, `strategy{id,version}`, `pod_size` | int 1–5, Objekt, int 4–8 | Pflicht, §3.1. |
| `h` | Zahl im 5er-Raster 0–100 oder `null` | §4; Rasterverstoß = Ablehnung. |
| `signals` | Liste von Signal-Objekten (§9.2) | Darf leer sein ⇒ `BLIND_ONLY`. |

### 9.2 Signal-Objekt (alle Felder Pflicht, `null` nur wo erlaubt)

| Feld | Typ | Regel |
|---|---|---|
| `channel` | enum `U/P/Q` | Bestimmt Familie-Namensraum und Zusatzfelder. |
| `oracle_id` | UUID | Karte, auf die sich das Signal bezieht. |
| `digest` | `sha256:…` | Facts-Digest der Karte im Signal-Snapshot. |
| `source` | Registry-ID (kanonisch, §10.1) | Muss im Freeze-Manifest stehen. |
| `snapshot` | `{id, seq, digest}` | `seq` monoton je Quelle; CAS §10.2. |
| `family` | Registry-ID, kanal-qualifiziert | Muss zur Registry-Familie des Kanals gehören (U: `usage`, P: `playgroup-matched`, Q: `guide`); ein U-Signal mit `family = "P"` ist ein Validierungsfehler, keine Kollision. |
| `lineage` | Registry-ID (kanonisch) | Herkunftslinie; gleiche Lineage = eine Stimme (§10.1). |
| `commander` | sortierte UUID-Liste | Commander-Menge des Signals. |
| `bracket` | int 1–5 oder `null` | `null` ⇒ nicht `JOINED`. |
| `strategy` | `{id,version}` oder `null` | `null` ⇒ nicht `JOINED` (Primärmodell). |
| `pod_size` | int 4–8 oder `null` | `null`/abweichend ⇒ nicht `JOINED`. |
| `num`, `den`, `effective_n` | Zahlen (kanalspezifisch §5–§7) | Konsistenz wird nachgerechnet. |
| `retrieved_at` | RFC 3339 UTC | Abruf-/Extraktionszeitpunkt des Snapshots. |
| `eligibility` | `{declared, reason_code}` | Deklaration des Imports; maßgeblich ist die Nachrechnung (§9.3). |
| Kanal-Zusatzfelder | U: `p_role` + Provenienz, `cohort_brackets`, `selection_opportunity`; P: Arm-Felder, `distinct_decks/pilots`, `max_pilot_share`, `method`, `quality_class`; Q: `assessment`, `independence_group` | Pflicht je Kanal, sonst Ablehnung. |

### 9.3 Eligibility wird nachgerechnet

`eligibility.declared` ist eine Import-Behauptung. Die Funktion
rechnet Zulässigkeit aus Kontext, Manifest, Gates und Methode neu und
vergleicht: Abweichung zwischen deklariert und nachgerechnet ⇒ Signal
`INADMISSIBLE` mit Grund `ELIGIBILITY_MISMATCH` (fail closed), nie
stilles Übernehmen der Behauptung. Dasselbe gilt für `q_P` (aus
`quality_class` abgeleitet), `q_i` (aus `assessment`) und jeden
Kontextfaktor (existiert als Feld nicht).

### 9.4 Strikte Typ- und Feldregeln

- `additionalProperties: false` auf jeder Ebene. Unbekannte Felder —
  insbesondere `price`, `ownership`, `simulation`, `salt`, `views`,
  `context_factor`, `quality`, `reliability_factor` — sind
  Validierungsfehler (Ablehnung des Datensatzes), keine ignorierten
  Anhängsel.
- Booleans sind keine Zahlen (`true` ist kein `1,0`). `NaN`, `Inf`,
  Strings in Zahlenfeldern, negative Zähler, `num > den`,
  `effective_n > den`, Intervall `lo > hi`: Validierungsfehler bzw.
  Signal unzulässig mit Grundcode — nie Clamping als Reparatur.
- IDs werden kanonisiert (§10.1); leere Strings sind fehlende Werte
  und damit Fehler, wo Pflicht.
- Ergebnis-Objekt: `h`, `u/p/q` (Wert oder `null`), Beiträge,
  `delta` (oder `null`), `g_roh`, `g`, `g_status`, Kanalstatus,
  Zustandszählung (4 Zähler), alle Signale inkl. verworfener mit
  Zustand + Grundcode, `freeze_id`, `config_hash`, `input_hash`.
  Kein Ergebnis ohne Audit-Trail der verworfenen Signale.

---

## 10. Dedup, Snapshot, Reproduzierbarkeit, Freeze

### 10.1 Dedup und Widerspruch (P1-4)

- **Kanonisierung:** Registry-IDs (`source`, `family`, `lineage`,
  `independence_group`) werden vor jedem Vergleich kanonisiert:
  trimmen, Casefold, interne Whitespace-/Unterstrich-Folgen zu `-`,
  nur `[a-z0-9][a-z0-9._-]*`. `"LIN-U"`, `"lin_U"` und `" lin-u "`
  sind dieselbe Lineage. Nicht kanonisierbare IDs = Validierungsfehler.
- **Ein Beitrag je Familie/Lineage:** U und P haben je genau einen
  Familien-Slot; Q zählt je `independence_group` einmal.
  Inclusion/Synergy/Lift derselben Population sind eine Usage-Familie;
  Aggregat und Listen-Inclusion derselben Decks nie doppelt;
  Teilmenge nie addieren (Lineage-Regeln Phase A).
- **Auswahl ohne `quality`:** Zuerst werden Zustände bestimmt.
  Insuffiziente/unzulässige Signale verdrängen nie zulässige: Ein
  U-Signal mit `effective_n = 50` neben einem mit 769 ⇒ das suffiziente
  zählt, das insuffiziente steht mit `INSUFFICIENT_N` im Audit-Trail.
- **Widerspruch statt Sieger:** Zwei `ADMISSIBLE`-Signale desselben
  Slots mit verschiedenen Werten/Fingerprints ⇒ Kanal
  `CONTRADICTORY`, Wert `null`, nicht beitragend, beide Signale mit
  Grund im Ergebnis. Identische Evidenz (gleicher
  `evidence_fingerprint` aus Snapshot + Zählern) zählt einmal.
  Kein `quality`-Vergleich, kein „neueres gewinnt“ ohne Snapshot-CAS.
- **Kanalübergreifende Lineage:** Dieselbe kanonisierte `lineage` in
  zwei Kanälen (z. B. Guide-Liste als Q und als U-Kohorte) ⇒ alle
  betroffenen Signale `CONTRADICTORY`/`INADMISSIBLE`, bis die Registry
  eine disjunkte Partition deklariert. Doppelzählung über Kanäle ist
  verboten.
- Jeder verworfene Datensatz erscheint im Ergebnis mit `source`,
  `family`, `lineage`, Zustand und Grundcode — nie nur als nackte ID.

### 10.2 Snapshot-Bindung und CAS (P1-1)

- Das Freeze-Manifest (§10.5) fixiert je `source`: erlaubte
  `snapshot.id`, `snapshot.seq`, `snapshot.digest`, Kanal, Familie,
  Methode, `quality_class`-Tabelle (P), Quellenart (U:
  `COMPLETE_LIST_COHORT` ja/nein).
- Signal-Snapshot nicht im Manifest, `seq` älter als Manifest-Stand
  oder gleicher `seq` mit anderem Digest ⇒ `INADMISSIBLE_SNAPSHOT`.
  Maßgeblich ist die Sequenz, nicht die Ankunftsreihenfolge; veraltete
  Antworten überschreiben nie den aktuellen Kontext.
- Neuer Snapshot ersetzt den alten atomar (alle Werte oder keine) und
  erzeugt neue Datensatz-Versionen; Historie wird nie editiert.
  Korrektur = neue Version mit `supersedes`-Verweis und Grundcode.

### 10.3 Reproduzierbarkeit (P1-3)

Jeder Applied Run / jede Sensitivität liefert als Paket: Generator-
Skript (Version + Hash), Eingabe-Snapshots (IDs, Seq, Digests,
Hashes), Freeze-ID + Config-Hash, Funktionsversion, Ergebnisdateien
mit `input_hash` je Datensatz. Aggregatzahlen ohne dieses Paket sind
**nicht zitierbar** (CODE_DERIVED ≠ RUNTIME_VERIFIED). Synthetische
Testzählungen belegen die Funktion, nie die echten Eingaben.

### 10.4 Sensitivität (P1-5)

Sensitivität ist ausschließlich Parametervariation der einen Funktion
(§11) über deklarierte Config-Objekte mit eigener ID (z. B.
`-TRANSFER-SENS`, Prior 25/50/100, Mindest-n-Gitter, LOSO
leave-one-source-out je `source`/`lineage`). Ungültige Zeile ⇒
fail-closed Abbruch des Laufs mit Fehlerbericht, nie stilles
Überspringen. Mindest-n-Gitter, die degeneriert sind (Kohorten-`n` je
Deck konstant), werden als wirkungslos ausgewiesen, nicht als
Robustheit verkauft. Die ±4-Kappe ist strukturell nicht bindend
(§1.1); Kappen-Variation ist nur gegen Gewichts-/Skalenänderungen
aussagekräftig.

### 10.5 Versionierter Freeze-Vertrag (B2)

Die Config ist ein unveränderliches, versioniertes Objekt; es gibt
keine öffentlichen Parameter-Kwargs, kein mutierbares Gewichts-Dict,
keinen Override ohne neue ID.

```json
{
  "freeze_id": "CPL-CCER-V3-HYBRID/2.0.0",
  "schema_id": "ccer-v3-hybrid",
  "schema_version": "2.0.0",
  "weights": {"u": 1.5, "p": 2.0, "q": 0.5},
  "cap": 4.0,
  "h_coefficients": {"k1": 0.45, "k2": 0.25, "k4": 0.30, "k3": 0.30},
  "u": {"min_effective_n": 100, "prior_strength": 50,
        "saturation_pp": 0.20, "interval": "beta-posterior-95"},
  "p": {"min_games_per_arm": 300, "min_distinct_decks": 25,
        "min_distinct_pilots": 20, "max_pilot_share": 0.15,
        "scale_pp": 0.10, "quality_cap": 0.5,
        "interval": "newcombe-wilson-95"},
  "q": {"min_sources": 2, "shrinkage": 2},
  "context": {"primary": "exact-match-only", "transfer": "none"},
  "rounding": {"raster": 5, "mode": "half-up", "delta": "unrounded"},
  "registry_hash": "sha256:<…>",
  "manifest_hash": "sha256:<…>",
  "function_version": "<…>",
  "test_suite_version": "<…>"
}
```

- `config_hash` = SHA-256 über das kanonische JSON der Config inkl.
  Registry-/Manifest-Hashes. Die Funktion lehnt Datensätze mit
  abweichender `freeze_id` ab.
- Änderungsregeln: Formel, Gewichte, Gates, Skalen, Kontextregel oder
  Status-Semantik ändern ⇒ **Major**-Version (neue Freeze-ID, neuer
  Pilot/Holdout-Anteil, alte Ergebnisse bleiben unter alter ID
  lesbar). Neue Quelle/Snapshot im Manifest ⇒ Manifest-Version +
  neuer `config_hash`, gleiche Formel-ID nur bei unveränderten
  Parametern. Reine Dokumentationsklärung ohne Bedeutungsänderung ⇒
  Patch. Kein stilles Nachjustieren nach Einsicht in Ergebnisse;
  Amendments werden mit Begründung und Vorgeschichte protokolliert.
- Freeze erfolgt **vor** der ersten Bewertung / dem ersten Applied
  Run, inkl. Poweranalyse-Ergebnis und Negativtest-Suite (§12) in der
  eingefrorenen Version. Bis dahin: `NOT_RUN`, keine Produktion.

---

## 11. Reine Berechnungsfunktion (Pseudocode, einzige Wahrheit)

```
funktion berechne(datensatz, config) -> ergebnis | ValidierungsFehler
  # rein: kein I/O, keine Uhr, kein Zufall, deterministisch,
  # gleiche Eingabe + gleiche Config => bitgleiches Ergebnis

  1. validiere_schema(datensatz, config)
       - freeze_id == config.freeze_id, Schema-Major unterstützt
       - additionalProperties=false auf jeder Ebene (§9.4)
       - Typen strikt: bool ist keine Zahl, keine NaN/Inf,
         H im 5er-Raster oder null, pod_size int 4..8,
         bracket int 1..5, Digests sha256:<64 hex>
       - Fehler => ValidierungsFehler, kein Teilergebnis

  2. für jedes signal in datensatz.signals:
       signal.zustand = {observed: true, joined: false,
                         admissible: false, contributing: false}
       # JOINED: strikter Kontextvergleich (§3.2)
       wenn signal.oracle_id != karte.oracle_id
          oder signal.digest != karte.digest
          oder signal.commander != ziel.commander_menge
          oder signal.bracket != ziel.bracket
          oder signal.strategy != ziel.strategy
          oder signal.pod_size != ziel.pod_size:
            grund = NOT_JOINED_*; weiter
       signal.joined = true
       # ADMISSIBLE: Manifest, Methode, Gates, Eligibility (§9.3)
       wenn snapshot nicht im manifest oder seq/digest falsch:
            grund = INADMISSIBLE_SNAPSHOT; weiter
       wenn eligibility nachgerechnet != deklariert:
            grund = ELIGIBILITY_MISMATCH; weiter
       kanalprüfung:
         U: effective_n >= 100, num<=den, cohort_brackets={bracket},
            p_role mit Provenienz, explizite Zeile
         P: method=MATCHED_WINRATE, arme>=300, decks>=25,
            piloten>=20, max_pilot_share bekannt und <=0.15,
            quality_class in tabelle und q_P<=0.5
         Q: assessment zählt (§7.1), independence_group registriert
       wenn prüfung fehlschlägt: grund = <code>; weiter
       signal.admissible = true

  3. dedup_und_widerspruch(signale)            # §10.1
       kanonisiere alle registry-ids
       gleiche lineage in >1 kanal => alle CONTRADICTORY
       U/P-slot: >1 admissible mit verschiedenem fingerprint
                 => kanal CONTRADICTORY, wert=null
                 identischer fingerprint => einer zählt
       Q: je independence_group einer; widerspruch in gruppe
          => gruppe zählt nicht, grund=CONTRADICTORY

  4. kanalwerte:
       U: wenn genau ein admissible U-signal:
            alpha = num_eff + 50*p_role
            beta  = (effective_n-num_eff) + 50*(1-p_role)
            L = beta_quantil(0.025, alpha, beta)
            U95 = beta_quantil(0.975, alpha, beta)
            wenn L > p_role:  u = +min(1,(L-p_role)/0.20); status=POSITIVE
            sonst wenn U95 < p_role und auswahl_belegt(signal):
                              u = -min(1,(p_role-U95)/0.20); status=NEGATIVE
            sonst wenn auswahl_belegt(signal) und L<=p_role<=U95:
                              u = 0; status=NEUTRAL
            sonst:            u = 0; status=CENSORED_ZERO  # nicht beitragend
          sonst u = null
       P: wenn genau ein admissible P-signal:
            d = wins_with/games_with - wins_without/games_without
            (lo,hi) = newcombe_wilson_95(arme)     # §6.3
            d_stern = lo wenn lo>0 sonst hi wenn hi<0 sonst 0
            q_p = registry_tabelle[quality_class]  # <= 0.5
            p = q_p * clip(-1,1, d_stern/0.10)
            status = POSITIVE/NEGATIVE/NEUTRAL nach vorzeichen(p)
          sonst p = null
       Q: quellen = admissible Q-signale, je gruppe eines
          wenn anzahl(quellen) >= 2:
            q = 1.0 * summe(q_i) / (anzahl+2)      # t=1 primär
            status nach vorzeichen; mixed_sign flag
            alle quellen.contributing = true
          sonst q = null

  5. beitragend markieren (§8.1):
       U-signal.contributing = (u != null und status != CENSORED_ZERO)
       P-signal.contributing = (p != null)
       # Q bereits in 4

  6. aggregation (§8.2), ohne zwischenrundung:
       beiträge = [1.5*u wenn U beitragend,
                   2.0*p wenn P beitragend,
                   0.5*q wenn Q beitragend]
       wenn beiträge leer:
            delta=null; g=null; g_status=BLIND_ONLY
       sonst:
            delta = clip(-4,4, summe(beiträge))
            wenn h == null: g=null; g_roh=null; g_status=H_MISSING
            sonst: g_roh = clip(0,100,h+delta)
                   g = round5_half_up(g_roh)
                   g_status = COMPLETE/PARTIAL

  7. ergebnis = {h, u, p, q, beiträge, delta, g_roh, g, g_status,
                 kanalstatus, zustandszählung(4 zähler),
                 alle signale mit zustand+grund,
                 freeze_id, config_hash, input_hash}
     normalisiere -0.0 -> 0.0; keine rundung außer H/G-raster
```

Hilfsfunktionen sind Teil des Vertrags: `beta_quantil` (deterministisch,
Toleranz ≤ 1e-12, keine Normalapproximation), `newcombe_wilson_95`
(Wilson-Score je Arm mit `z = 1,959964`, Differenz-Intervall nach
Newcombe), `round5_half_up`, `kanonisiere_id`, `clip`. Sensitivität
ruft `berechne` mit anderer Config-ID; es existiert keine zweite
Formelimplementierung.

---

## 12. Negativtests (spezifiziert, 24 Fälle; Ausführung NOT_RUN)

Jeder Fall mutiert genau eine Eigenschaft eines gültigen
Referenzdatensatzes (H = 65, Ziel B3/Strategie S v1/Pod 4, je ein
beitragendes U/P- und zwei Q-Signale). Erwartung ist Teil des
Freeze-Vertrags; ein Test, der die mutierte Zeile nicht ausführt,
zählt nicht als bestanden.

| # | Fall | Erwartung |
|---|---|---|
| N01 | Keine Signale | `Δ=null`, `G=null`, `BLIND_ONLY`; H getrennt 65. Nicht Δ=0. |
| N02 | Nur U `CENSORED_ZERO` (0/1000 ohne Auswahlbeleg) | `ADMISSIBLE`, nicht `CONTRIBUTING`; `Δ=null`, `G=null`, `BLIND_ONLY`. |
| N03 | U negativ ohne Auswahlbeleg (20/200, `p_role=0,20`, Aggregatquelle) | Kein negatives U; `CENSORED_ZERO`. Dieselbe Zeile mit vollständigem Listen-Nenner + Belegen ⇒ U = −0,185, `CONTRIBUTING`. |
| N04 | Fehlende EDHREC-Zeile als `num=0` deklariert | `MISSING`/unzulässig, kein Negativbefund, kein `CENSORED_ZERO` aus Abwesenheit. |
| N05 | U `effective_n=99` (sonst maximal) | `INSUFFICIENT_N`, nicht beitragend; `effective_n=100` ist die inklusive Grenze. |
| N06 | P 299 Spiele in einem Arm (anderer 1000) | `INSUFFICIENT_N`; 300/300 ist die inklusive Grenze. |
| N07 | P `max_pilot_share=null` bzw. 0,16 | Unzulässig; 0,15 exakt ist zulässig. Unbekannt wird nie als ok angenommen. |
| N08 | P aus Cast-vs-Library mit riesigem n | `DESCRIPTIVE_ONLY`, 0 Punkte, nie `ADMISSIBLE`. |
| N09 | P `quality_class` fehlt oder Tabelle liefert `q_P=0,51` | Unzulässig; kein Caller-`q_P`, kein Clamping auf 0,5 als Reparatur. |
| N10 | B3-Ziel, U-Kohorte B4 oder `cohort_brackets={3,4}` | Nicht `JOINED` bzw. `INELIGIBLE_POOLED_BRACKET`; kein Pooling, kein Diskont. |
| N11 | Pod-Mismatch: Ziel 8P, Signal 4P (U, P und Q je einzeln) | Nicht `JOINED`, Beitrag `null` in allen Kanälen (kein Transfer). `pod_size="4-8"` ⇒ Validierungsfehler. |
| N12 | Strategie `null` oder Version abweichend | Nicht `JOINED` im Primärmodell; nur `-TRANSFER-SENS`-Config darf diskontieren, eigenes Ergebnis, kein primäres G. |
| N13 | Nur 1 Guide-Quelle `RECOMMENDED` | Q=`null`, Quelle `ADMISSIBLE` nicht `CONTRIBUTING`; Δ nur aus anderen Kanälen oder `BLIND_ONLY`. |
| N14 | Zwei Guides, gleiche Lineage, `+1` und `−1` (Pseudonyme, Case/Space-Varianten) | Eine Gruppe, `CONTRADICTORY`, zählt nicht; kein `quality`-Sieger, Q aus dieser Gruppe `null`. |
| N15 | Insuffizientes U (`effective_n=50`) + suffizientes U (769) gleicher Familie | Suffizientes zählt; insuffizientes mit Grund im Audit-Trail; keine Verdrängung. |
| N16 | Zwei suffiziente U-Signale, verschiedene Werte, gleiche Familie | Kanal `CONTRADICTORY`, U=`null`, beide auditiert; kein Mittelwert, kein Sieger. |
| N17 | `lineage="LIN-U"` vs. `"lin_U"` in U und Q | Kanonisch gleiche Lineage ⇒ kanalübergreifend `CONTRADICTORY`, kein Doppelbeitrag. |
| N18 | U-Signal mit `family="P"` | Validierungsfehler (Namensraum), blockiert nicht das echte P-Signal. |
| N19 | Snapshot-Seq älter als Manifest; gleicher Seq, anderer Digest | `INADMISSIBLE_SNAPSHOT` in beiden Fällen; Ankunftsreihenfolge irrelevant. |
| N20 | Zusatzfelder `price` / `simulation` / `context_factor=1.0` / `quality=0.9` | Validierungsfehler, kein Ergebnis; Felder werden nicht ignoriert. |
| N21 | `true` als Zahl, `NaN`, `Inf`, `num>den`, `effective_n>den` | Validierungsfehler bzw. Signal unzulässig mit Grund; kein Clamping, kein Bool als 1,0. |
| N22 | H = 62,5 (Rasterverstoß) bzw. K3 = 41 | Ablehnung; H wird nicht still auf 65 gerundet, K3 nicht geclippt. |
| N23 | Parameter-Override ohne neue Freeze-ID (Gewicht/Kappe/Mindest-n als Kwarg) | Unmöglich/Ablehnung; Sensitivität nur als Config mit eigener ID über dieselbe Funktion, ungültige Zeile ⇒ fail-closed Abbruch. |
| N24 | Nur neutrale beitragende Kanäle (P-Intervall enthält 0, Q `[+1,−1]`) | `Δ=0,0` gemessen, `G=H` über `G_roh`, Status `PARTIAL/COMPLETE` — strikt verschieden von N01 `BLIND_ONLY`. Kein `−0,0`. |

Ergänzende Grenz-/Positivkontrollen (ebenfalls Freeze-Bestandteil):
H-Tie 62,5→65 und 57,5→60 über Komponenten; U-Sättigung bei
L−`p_role` ≥ 0,20 ⇒ U=1; P-Sättigung `d* ≥ 0,10` bei `q_P=0,5` ⇒
P=0,5; Q `[+1,+1]` ⇒ 0,5; Permutation der Signalreihenfolge ändert
das Ergebnis nicht; identische Eingabe + Config ⇒ bitgleiches
Ergebnis inkl. `input_hash`.

---

## 13. Offene Punkte vor Freeze (ehrlich, nicht still entschieden)

1. `p_role`-Definition je Rolle/Kontext inkl. Taxonomie-Version und
   Provenienz-Registry; ohne sie ist kein U `ADMISSIBLE`.
2. `quality_class → q_P`-Tabelle (Werte ≤ 0,5) und Matching-Methoden-
   Registry für P; heute existiert kein scorefähiges P (Phase A:
   0 Karten) — P bleibt bis zum Datensatz `MISSING`, nicht 0.
3. Guide-Registry: `independence_group`-Vergabe und
   `assessment`-Kodierung inkl. Begründungsnachweis.
4. Facts-Digest-Feldliste/Kanonisierung, Partner-Commander-Digest,
   Korrektur-Grundcodes, Aufbewahrung der Historie (aus
   Datenvertrag-Entwurf §13 übernommen).
5. Poweranalyse und Holdout-Mindestabdeckung (Pilot-Vorregistrierung
   §7.6); strikte Tisch-/Strategie-Trennung wird die
   `CONTRIBUTING`-Abdeckung weiter senken als die Phase-A-Zahlen
   (TAM B3 EDHREC 269/1.649 beobachtet; Chulane Bracket-Signal
   376/6.329) — diese Folge ist vor dem Freeze zu beziffern, nicht
   nachträglich durch Transfer zu heilen.
6. Implementierung + Ausführung der 24 Negativtests und der
   Grenz-Kontrollen in der eingefrorenen Test-Suite-Version;
   bis dahin ist jede Konformitätsaussage `NOT_RUN`.

*Ende B2-Datenvertrag Finalwahl. Nächster Schritt ist der Freeze
(§10.5) inkl. Registry/Manifest und Poweranalyse — nicht die erste
Bewertung und keine Aktivierung.*

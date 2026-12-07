# Methoden-Prüfung Rating v4 Final — Phase-1-Arbeitsnotizen (blind vor Sichtung von #2108 und Vor-Gutachten)

- **Stand:** 2026-12-07 | `Refs #2108`
- **Branch:** `methodenpruefung/rating-v4-synthese-20261207` (abgezweigt von `origin/rating-v4/final-pilot-run` @ `bb557c6b`; eingefrorene Rating-Daten unverändert @ `0fd9dcff` / `7d34a780`)
- **Blindheits-Marke (Phase 1):** Dieser Commit wurde **vor** dem Lesen der Kommentare auf `#2108` und **vor** dem Lesen der drei am 2026-12-07 committeten Vor-Berichte (`rating_v4_einarbeitung_20261207.md`, `rating_v4_methodenrecherche_20261207.md`, `rating_v4_verdikt_20261207.md`) sowie von `rating_v4_verdikt_audit_20261207/` erstellt und gepusht.
- **Evidenzklassen (`AGENTS.md` §4):** Rohdaten-Nachrechnungen = `DIRECTLY_VERIFIED`; Formel-/Quellcode-Befunde = `CODE_DERIVED`; Literaturbelege = externe Quellen mit URL/arXiv-ID; Stichproben ausdrücklich als `Stichprobe` markiert.

---

## 1. Vorgesehener Zweck im Projekt & MTG-Commander-Kontext (`CODE_DERIVED`)

Laut `docs/OWNER_DECISIONS_STUDIO_20261118.md` (E6, E15 Q1, E19), `docs/STUDIO_CHARTA_V2.md`, `docs/OWNER_DECK_FOCUS_CURRENT.md` und `src/commander_lab/studio/understanding_field.py` gilt:
- „Kartenverständnis (Modellurteil)“ ist ein **additives, als `URTEIL` gekennzeichnetes Feld** (`kartenverstaendnis`) ausschließlich für **Chulane, Teller of Tales** (922-Karten-Sammlungspool, **Bracket 3 / upgraded**, 4-Spieler-Tisch, ohne Preise, kein Zukauf).
- Es ist **kein** Tierlisten-Indexgewicht, **nicht** sortierbar in der Tierliste, **kein** Rang und **kein** Ersatz für objektive Nutzungsdaten oder XMage-Simulationen (Reifegrad R0–R3).
- Operativer Deckbau-Nutzen im Commander-Kontext: (a) 922 eigene Karten schnell in unspielbares Füllmaterial vs. echte Kandidaten vortrennen, (b) **neue/unterspielte Karten** ohne EDHREC-Datenlage („Cold Start“) sichtbar machen, (c) funktionale Stärken/Schwächen und Regelinteraktionen (`reason`, `notes`, wörtliche `rule_claims`) lesbar begründen, (d) Kandidaten für **Slot-/Paket-Entscheidungen** und anschließende XMage-Experimente (5.400 Partien/Nacht lösen ±4,5 pp je Karte bzw. 2–5 pp im gepaarten Vergleich auf) vorselektieren.

---

## 2. Unabhängiges Phase-1-Ergebnis (Rohdaten-Nachrechnung, `DIRECTLY_VERIFIED`)

Geprüft wurden alle `3 × 58 = 174` Vollauf-Dateien (`922` Karten × 3 Rater = `2.766` Einzelurteile), alle `18` Retest-Dateien (`n = 93` × 3 Rater), `result_fullrun.json`, `family_session_splits.json`, `claim_audit_fullrun_80.json`, `manifest_arbitration.json`, `pilot_a`/`pilot_b`, `data/decks/chulane_current.txt` und `data/research/chulane_decklist_inclusion_20261112.csv`.

### 2.1 Integrität & starke Seiten des v4-Rohdatensatzes
- **Exakte Nachrechnung:** `0` Abweichungen zwischen `result_fullrun.json::G_ref` und selbst berechneter `calc_g_ref` aus den rohen Kriterien-Medianen (`922/922`). Median-of-`G_ref` vs. `G_ref`-of-Medians: mittlere Differenz `0,477`, max `4,900` (`43` Karten `> 2` Pkt). Mean-of-`G_ref` vs. `G_ref`-of-Medians: mittlere Differenz `0,810`, max `4,050` (`0` Karten `> 5` Pkt).
- **Wesentlicher Sprung gegenüber `v2.1` im spielbaren oberen Bereich** (Spearman gegen `chulane_decklist_inclusion_20261112.csv`, Hinweis: Nutzungsanteil ist Popularitäts-/Inklusions-Proxy, keine Gewinnrate):
  - EDHREC B3 gematcht (`n = 414`): `v4 G_ref = 0,6159`, `v4 G_hol = 0,6608` vs. `v2.1 H_pooled = 0,4825` (`+0,133` bzw. `+0,178`).
  - EDHREC B3 `gematcht ∩ Top 150` (`n = 146`): `v4 G_ref = 0,6640`, `v4 G_hol = 0,7068` vs. `v2.1 H_pooled = 0,4422` (`+0,222` bzw. `+0,265`).
  - EDHREC B4 `gematcht ∩ Top 150` (`n = 134`): `v4 G_ref = 0,6506`, `v4 G_hol = 0,6997` vs. `v2.1 H_pooled = 0,3773` (`+0,273` bzw. `+0,322`).
- **Fachliche Ordnung innerhalb funktionaler Rollen (Stichprobe: 27 zusätzliche Strictly-Better-/Fachpaare neben den 16 Dominanz-Paaren):** `27/27` (`100 %`) korrekt geordnet (z. B. `Swords to Plowshares 95,70 > Path to Exile 88,65`, `Shrieking Drake 100,00 > Whitemane Lion 95,20 > Kor Skyfisher 89,65`, `Sol Ring 98,10 > Arcane Signet 86,35 > Talisman 70,20–72,45 > Signet 65,20 > Mind Stone 64,45`, `Nature's Lore 83,85 > Farseek 76,70`, `Fabled Passage 76,15 > Escape Tunnel 51,45 > Evolving Wilds 48,95`, `Temple of * 40,55 > Tranquil Cove 34,80 > Azorius Guildgate 28,80`, `Dovin's Veto 78,80 > Negate 72,20`, `Loran 80,40 > Reclamation Sage 71,05`).
- **Cold-Start- & Popularitäts-Falle gelöst (MTG-Mehrwert):** Erkennt EDHREC-Precon-/Fallen-Karten kritisch (`Reliquary Tower` 55,5 % EDHREC B3 → `G_ref = 36,65`; `Temple of the False God` 12,8 % → `19,70`; `Myriad Landscape` 7,4 % → `34,25`) und hebt starke unterspielte/neue Karten hervor (`Slip Out the Back 74,45` bei 0,53 %; `Wash Away 73,65` bei 0,93 %; `Loot, the Nexus 73,20` bei 0,13 %; `Springleaf Drum 72,40` bei 0,66 %; `Walking Atlas 72,00` bei 0,66 %; `Teyo, Lightshield Expert 71,40` ohne EDHREC-Eintrag; `Pest Infestation 67,05` bei 0,26 %).
- **Regelzitate (`G10` & 80er Claim-Audit, Stichprobe `n = 80` aus `6.053` Claims):** `6.053/6.053` (`100 %`) wörtlich gematcht; im Audit `76/80` korrekt (`95,0 %`, Wilson-95-%-KI `[87,8 %, 98,0 %]`), `2/80` unpräzise (`2,5 %`), `2/80` falsch (`2,5 %`, Wilson-95-%-KI `[0,7 %, 8,7 %]`: `Refute` uncounterable ≠ illegal target; `Spirit Mantle` protection from creatures verhindert Chulanes `{3},{T}`-Ziel).

### 2.2 Sieben identifizierte strukturelle Schwächen (`DIRECTLY_VERIFIED` / `CODE_DERIVED`)

1. **Formel-Doppelbestrafung in `G_ref` (`K3 < 0` × `0,80` + `N_risk` × `−0,18`) verschlechtert durchgängig die externe Rangkorrelation:**
   - Ablation (Spearman gegen EDHREC B3 all / B3 mat `n=414` / B4 mat `n=323` / Archidekt B3 mat / Archidekt B4 mat):
     - `v4 G_hol`: **`0,6962` | `0,6608` | `0,6651` | `0,5983` | `0,6835`** (Bestwert auf allen 5 Proxys!)
     - `core` (nur `K1,K2,K4,K5`): `0,6872` | `0,6413` | `0,6645` | `0,5925` | `0,6666`
     - `core + 0,45·K3_pos`: `0,6906` | `0,6418` | `0,6501` | `0,5798` | `0,6573`
     - `core + 0,45·K3_sym`: `0,6751` | `0,6399` | `0,6453` | `0,5762` | `0,6556`
     - `core + asym_K3`: `0,6624` | `0,6374` | `0,6415` | `0,5728` | `0,6534`
     - `core − 0,18·N_risk`: `0,6679` | `0,6144` | `0,6405` | `0,5572` | `0,6422`
     - `v4 G_ref` (veröffentlichtes `H`): **`0,6483` | `0,6159` | `0,6273` | `0,5513` | `0,6387`** (schlechtester Wert; zudem unterliegt `G_ref` auf `B3_all` sogar `v2.1 H_R2 = 0,6597`!)
     - `−N_risk` allein: `0,0277` | `0,0067` | `0,1233` | `0,0206` | `0,1415` (nahe Null).
   - **Commander-Schadbilder durch die Formel:**
     - **Board Wipes** (obwohl `GUIDE_v4_final.md` 2 Board Wipes im Referenzdeck ansetzt!): `Fumigate = 1,95` (`K1=55`, `K3=−35`, `N=85`, `G_hol=30` — unter `Storm Crow = 9,55`!), `Winds of Rath = 0,00` (`G_hol=20`), `Slash the Ranks = 9,00` (`G_hol=35`), `Farewell = 51,80` (`G_hol=65`). In jeder einzelnen Gewichtsvariante trägt `Fumigate` den maximalen Rangsprung (`248` bis `649` Plätze!).
     - **Symmetrische Value-/Ramp-Karten & Game Changers:** `Selvala, Explorer Returned = 38,65` (`G_hol=55`, `N=70`), `Narset, Parter of Veils = 42,25` (`G_hol=55`, `N=50`), `Kederekt Leviathan = 17,55` (`G_hol=35`, `N=65`).
     - **Überbewertung risikoarmer 1-für-1-Cantrips/Schmalspuren** (`N_risk = 5`): `Preordain = 67,35` (`G_hol=55`) schlägt `Farewell` (`51,80`) und `Rampaging Baloths` (`57,10`); `Unsummon = 51,10` (`G_hol=40`), `Naturalize = 52,10` (`G_hol=40`), `Consider = 51,85` (`G_hol=40`).
     - **Boden-Stauung (Clipping):** **`60` Karten (`6,5 %`) kleben bei `G_ref = 0,00`** (`unclipped min = −46,40`), was mechanisch unspielbare Fehlfarben-Länder (`Rocky Tar Pit`) mit spielbaren Wipes/Subpaket-Karten (`Winds of Rath`, `Mechanized Production`, `Tangletrove Kelp`, `Shimmer Dragon`, `Rites of Flourishing`, `Stormtide Leviathan`) vermengt. Beide deterministischen Vetos (`V1`, `V2`) lösen im Vollauf **`0`-mal** aus, weil die Formelstrafen und Guide-Kappen bereits härter greifen.

2. **Schein-Orthogonalität / Kollinearität (Halo-Effekt im Einmal-Durchlauf):**
   - `K1, K2, K4, K5` werden gemeinsam im selben Aufruf vergeben und korrelieren paarweise mit `r = 0,824–0,945` (`K5` vs. `G_hol`: `r = 0,981`!).
   - PCA (standardisiert, `n = 922`):
     - Über `(K1, K2, K4, K5)`: **PC1 erklärt `91,5 %`** der Varianz (`λ = [3,661, 0,212, 0,092, 0,035]`).
     - Über alle 6 Kriterien: **PC1 = `67,7 %`**, PC2 = `16,6 %`, PC3 = `10,6 %` (`94,9 %` in 3 Komponenten; Top 200: `47,9 % / 26,9 % / 13,3 %`).
   - Effektiv existieren ~2–3 Dimensionen (Kernqualität, Chulane-Synergie `K3`, Risiko `N_risk`), nicht 6 orthogonale Achsen; `N_risk` zählt zudem Kosten/Verzögerung/Anti-Synergie doppelt, die bereits `K2`, `K3` und `K4` drücken.

3. **Range-Restriction-Illusion: globaler `ICC = 0,984` vs. lokale Trennschärfe an der Cut-Linie:**
   - `489/922` Karten (`53,0 %`) liegen im F-Band (`H < 25`), `691/922` (`74,9 %`) unter `45` (Median `G_ref = 22,20`, `SD = 23,60`).
   - In den tatsächlich entscheidenden Deckbau-Zonen fällt die Inter-Rater-Reliabilität stark ab:
     - `Top 150`: `ICC = 0,925`, `ρ = 0,901`, `MAD = 3,48`
     - `Band B (60–74, n = 62)`: **`ICC = 0,574`**, `ρ = 0,580`, `MAD = 3,92`
     - `Band C (45–59, n = 121)`: **`ICC = 0,489`**, `ρ = 0,562`, `MAD = 4,00`
     - **`Ränge 70–130 (enge Cut-Linie, n = 61)`**: **`ICC = 0,447`**, **`ρ = 0,494`**, `MAD = 4,48`, mittlere Spannweite `6,72`!
     - `Ränge 50–150 (n = 101)`: `ICC = 0,726`, `ρ = 0,731`; gegen EDHREC B3 (`n = 97`): `G_ref ρ = 0,3289` (`G_hol = 0,4132`, `K1 = 0,4710`).
   - Im Retest (`n = 93`): global `ρ = 0,9816` (`τ_b = 0,8996`), für `G_ref ≥ 50` (`n = 19`, kleine Stichprobe!) `ρ = 0,8509` (`τ_b = 0,7427`, `MAD = 2,34`).
   - **Pseudo-Präzision:** `H ∈ 0..100` suggeriert 1-Punkt-Auflösung bei realer Rater-MAD von `3,5–4,5` Punkten im Entscheidungsband; in den Top 150 gibt es nur `40` verschiedene `H`-Werte (bis zu `11` Karten teilen `H = 57`).

4. **Reliabilität ≠ Validität, deskriptives Anker-Spiegeln & fehlende Spiel-Erdung:**
   - Der ungeplante Familienwechsel ab `R3:24` (`n = 554`) und im Retest (`n = 93`) liefert ein wertvolles natürliches Experiment: `B − A`-Mittelwertdifferenz je Kriterium liegt bei nur `−0,73` bis `+0,11` Punkten (`ICC` `0,983–0,989`). Das beweist hohe *Instruktionstreue* über zwei starke Modellfamilien — aber **keine** externe Spiel-Validität: Teilen sich Modelle denselben detaillierten Guide und ähnliche Trainingsdaten, reproduzieren sie auch gemeinsame Fehler.
   - `GUIDE_v4_final.md` enthält zwar `0` Pool-Kartennamen, beschreibt aber zahlreiche der 16 „verdeckten“ Anker mechanisch nahezu eindeutig (`unconditional untapped land producing all three deck colours` → `Command Tower`; `net-positive 1-mana rock producing 2 mana` → `Sol Ring`; `1-mana unconditional instant exile` → `Swords to Plowshares`; `always-tapped dual + 1 life` → `Tranquil Cove`; `only taps one opponent's creatures for one turn` → `Sleep`; `prevents casting multiple spells per turn` → `Rule of Law`; `1-mana self-bounce loop creature` → `Shrieking Drake`). `G6` (`MAE = 2,97`) misst daher stark Regel-Zuordnung, nicht unabhängige Kalibration.
   - **Fehlende menschliche/Engine-Referenz:** Weder blinde Experten-/Owner-Urteile noch XMage-Partiedaten validieren die Skala.

5. **Kontextfreie Einzelkarten-Zahl vs. MTG-Commander als kombinatorisches 99-Karten-System:**
   - **Sub-Pakete werden systematisch vernichtet:** Das aktive Owner-Deck (`data/decks/chulane_current.txt`) enthält ein explizites Clue-/Token-Paket (`OWNER_DECK_FOCUS_CURRENT.md`). Regel A2 straft dessen Payoffs auf `0–14` ab (`Tangletrove Kelp = 0,00`, `Mechanized Production = 0,00`, `Shimmer Dragon = 0,00`, `Tezzeret, Betrayer of Flesh = 3,05`, `Erdwal Illuminator = 8,30`, `Academy Manufactor = 13,85`, `Adrix and Nev = 25,20`), obwohl `chulane_current.txt` `Lonis`, `Tireless Tracker`, `Tireless Provisioner` usw. führt. Umgekehrt darf ein universelles Rating Paketkarten nicht unkonditioniert aufblasen — es braucht eine **Trennung zwischen Standalone-Wert und Paket-/Archetyp-Wert** (z. B. `Basis-Chulane` vs. `mit Subpaket X`).
   - **Top-79-Nichtstandard-Karten ≠ spielbares Deck:** Nimmt man die 79 höchsten `G_ref`-Karten (neben 20 Standardländern), erhält man `10` Länder (Referenz: `16`), `34` Kreaturen (Referenz: `41`), `35` Nicht-Kreaturen (Referenz: `22`), **`0` Board Wipes** (Referenz: `2`), **`1` Token/Payoff** (Referenz: `6`), aber **`29` Ramp-Karten** (Referenz: `19`). Ein einziger Skalar taugt nicht zum rollenübergreifenden Vergleichen (`Command Tower` vs. `Swords to Plowshares` vs. `Farewell` vs. `Craterhoof`-Äquivalent).

6. **Statistisch signifikanter Chargen-Kontrasteffekt & Positionsdrift trotz Verbot:**
   - Leave-one-out-Regression der Rater-Abweichung auf das Chargen-Mittel (berechnet aus den *anderen beiden* Ratern):
     - `R1`: `−0,721` Pkt je `+10` Pkt Chargen-Mittel (`t = −3,54`, `r = −0,116`)
     - `R2`: **`−1,159` Pkt** je `+10` Pkt Chargen-Mittel (**`t = −6,12`**, `r = −0,198`)
     - `R3`: `−0,047` Pkt (`t = −0,24`; Fam. A `1–23`: `+0,082`, `t = +0,32`; Fam. B `24–58`: `−0,271`, `t = −0,89`)
   - Positionsdrift innerhalb der 15–16er Charge: `R3` gesamt `+0,924`/10 Pos. (`t = +3,55`, getrieben durch `R3 1–23` Fam. A `+1,370`/10 Pos., `t = +3,46`; Fam. B `+0,617`, `t = +1,79`). Effektgrößen absolut klein (~1 Pkt, gemittelt durch 3 zufällige Chargen), aber methodisch reales Zeichen gegen perfekte Einzelkarten-Unabhängigkeit.

7. **Offene Protokoll-/Restfehlerpunkte:**
   - `passed = false`, `decision = "kein Schluss (Sperre: A8)"` (7 dokumentierte Infrastruktur-/Session-/Familienwechsel-Ereignisse; alle inhaltlichen Gates `G1–G11` numerisch bestanden).
   - Der blinde Schieds-Lauf für `13` Karten (`11` mit `spannweite_pre ≥ 15` + `2` falsche Claims `Refute`, `Spirit Mantle`) ist eingefroren, aber noch nicht ausgeführt.
   - Im 80er Claim-Audit lagen beide falschen Claims in Familie B (`2/14 = 14,3 %`, Wilson-KI `[4,0 %, 39,9 %]`) vs. Familie A (`0/66 = 0,0 %`, Wilson-KI `[0,0 %, 5,5 %]`; plus `2/66` unpräzise). Kleine Stichprobe (`n = 14`), daher kein harter Schluss, aber auffälliges Prüfsignal für Regelgenauigkeit!

---

## 3. Eigene Literatur-Recherche (Phase 1, offene Quellen)

1. **LLM-as-a-Judge & Paradigmenvergleich (Pointwise vs. Pairwise vs. Listwise):**
   - *A Survey on LLM-as-a-Judge* (2024, `arXiv:2411.15594`, https://arxiv.org/html/2411.15594v4): Überblick über Pointwise, Pairwise (2/3/4-Optionen, Positionsbias), Listwise und Kalibration.
   - *The Role of Pairwise Preference in Large Language Model Evaluators (PAIRS)* (2024, `arXiv:2403.16950`, https://arxiv.org/abs/2403.16950): Unsicherheitsgeführte lokale Paarvergleiche reduzieren globale Kalibrationsprobleme gegenüber direktem Scoring.
   - *PRePair: Pointwise Reasoning Enhance Pairwise Evaluating* (2024, `arXiv:2406.12319`, https://arxiv.org/html/2406.12319v1): Reine Paarvergleiche sind anfälliger für oberflächliche Biases; **erst unabhängige Pointwise-Analyse je Item, dann Paarvergleich** (Hybrid) liefert höchste Robustheit.
   - *Likert or Not: LLM Absolute Relevance Judgments on Fine-Grained Ordinal Scales* (2025, `arXiv:2505.19334`, https://arxiv.org/abs/2505.19334): Auf hinreichend feinen Ordinalskalen (z. B. 11 Stufen) schrumpft die Lücke zwischen Pointwise und Listwise oft auf statistische Insignifikanz; Listwise verschlechtert absolute Label-Qualität (AUROC/AUPRC) häufiger als es sie verbessert.
   - *Measuring Scalar Constructs in Social Science with LLMs* (EMNLP 2025, https://aclanthology.org/2025.emnlp-main.1635.pdf): Ungewichtete diskrete Direktscores klumpen („bunching“); Paarvergleiche (Bradley-Terry) schlagen simples Direkt-Prompting, token-wahrscheinlichkeitsgewichtete Pointwise-Scores (wo Logprobs verfügbar) schlagen beides.
   - *Comparative Evaluation of LLM-Based Review Paradigms* (Okt. 2026, `arXiv:2610.41391`, https://arxiv.org/html/2610.41391): Direct Rating erreicht vergleichbare Rangkorrelation wie Elo (`ρ = 0,422` vs. `0,410`), nach Rekalibration sogar bessere Übereinstimmung bei nur **24 % der API-Aufrufe**; Swiss-Turnier schnitt signifikant schlechter ab. Vergleichende Verfahren liefern primär **Platzierung/Kalibration**, nicht automatisch bessere Ordnung.

2. **Rubriken, Konsens-Illusion & Multi-Modell-Panels:**
   - *Beyond the Illusion of Consensus: From Surface Heuristics to Knowledge-Grounded Evaluation in LLM-as-a-Judge* (März 2026, `arXiv:2603.11027`, https://arxiv.org/abs/2603.11027): 105.600 Instanzen — hohe aggregierte Einigkeit (`ρ = 0,99`) verdeckt fragile Item-Einigkeit (`ICC = 0,67`); allein geteilte Rubrik-Struktur stellt `62 %` der Einigkeit wieder her; **gute Items werden paradoxerweise am inkonsistentesten bewertet**.
   - *Nine Judges, Two Effective Votes: Correlated Errors Undermine LLM Evaluation Panels* (Mai 2026, `arXiv:2605.29800`, https://arxiv.org/abs/2605.29800): 9 Frontier-Modelle aus 7 Familien liefern wegen korrelierter Fehler nur ~**2 effektive unabhängige Stimmen** (Kish `n_eff`); größere Panels oder andere Aggregatoren lösen korrelierte Blindstellen nicht.
   - *Replacing Judges with Juries (PoLL)* (2024, `arXiv:2404.18796`, https://arxiv.org/abs/2404.18796): Diversifizierte Multi-Familien-Panels schlagen oft Einzelrichter und reduzieren Self-Preference.
   - *LLM Judges as Raters: A Pre-Registered Audit of Severity, Halo, Reliability, and Version Instability* (Aug. 2026, `arXiv:2608.29517`, https://arxiv.org/abs/2608.29517): Replikation liefert Selbstkonsistenz, aber keine menschliche Validität; Versionswechsel verschieben die Strenge massiv; auf demselben Instrument entspricht LLM-Halo aber in etwa trainierten menschlichen Ratern.
   - *Autorubric: A Unifying Framework for Rubric-Based LLM Evaluation* (Aug. 2026, `arXiv:2603.00077`, https://arxiv.org/html/2603.00077v3): Separate Aufrufe je Kriterium mindern Kriterien-Vermischung/Halo.
   - *Rubrics Carry the Standard: Shapley Attribution for Checklist-Based LLM Judges* (Okt. 2026, `arXiv:2610.24971`, https://arxiv.org/abs/2610.24971): Der **Rubrikinhalt** dominiert die Strenge massiv gegenüber Modellwahl; **Selbst-Revision von Rubriken durch Modelle driftet** weg von externen Labels (Beleg dafür, warum v4-Rubrik-Iterationen ohne externe Validierung riskant sind).
   - *Decomposed Criteria-Based Evaluation (DeCE)* (2025, `arXiv:2509.16093`, https://arxiv.org/html/2509.16093v1): Getrennte Domänen-Präzision/Recall schlagen generische Skalarwerte in Fachexperten-Domänen.

3. **Psychometrie, Comparative Judgement, BWS & MCDA:**
   - *Best-Worst Scaling More Reliable than Rating Scales* (ACL 2017, https://aclanthology.org/P17-2074/): BWS erzielt höhere Split-Half-Reliabilität als Ratingskalen und vermeidet Skalenverzerrung.
   - *Adaptive Comparative Judgement (ACJ)* Meta-Befunde (https://www.tandfonline.com/doi/full/10.1080/02602938.2025.2511787; https://www.frontiersin.org/journals/education/articles/10.3389/feduc.2021.772832/full): Typisch ~12 Vergleiche pro Item für hohe Reliabilität (bei `N = 922` wären das ~5.500+ Paarvergleiche, bei einer Shortlist `N = 120` nur ~720!).
   - *Multiple Criteria Decision Analysis (MCDA)* (https://en.wikipedia.org/wiki/Multiple-criteria_decision_analysis; https://www.smartgecko.academy/en/tools/techniques-toolbox/multi-criteria-decision-analysis/): Additive Gewichtung erfordert weitgehende Präferenz-Unabhängigkeit; überlappende Kriterien führen zu **Double Counting** (genau das Problem von `K2/K3/K4` + `N_risk`).
   - *ICC & Range Restriction* (https://pmc.ncbi.nlm.nih.gov/articles/PMC4913118/; https://pmc.ncbi.nlm.nih.gov/articles/PMC12968523/): `ICC` hängt direkt von der Zwischen-Item-Varianz ab — ein stark heterogener Pool (53 % F-Band) bläht `ICC` künstlich auf, während homogene Subgruppen (Cut-Linie) die reale Messschärfe zeigen.

4. **MTG & Commander-spezifische Kartenbewertung:**
   - *Predicting Drafted Deck Strength for "Magic: the Gathering"* (IEEE CoG 2026, `arXiv:2607.04782`, https://arxiv.org/abs/2607.04782) & *Predicting Human Card Selection in MTG with Contextual Preference Ranking* (2021, `arXiv:2105.11864`, https://arxiv.org/pdf/2105.11864): Der Wert einer Magic-Karte ist **kontextabhängig** (Menge der bereits gewählten Karten, Synergie-Graph), nicht additiv im Vakuum.
   - *Using Win Rate Data (17Lands)* (https://blog.17lands.com/posts/using-win-rate-data/): Selbst echte Spiel-Siegquoten (`GIH WR`) unterliegen Deck-, Archetyp-, Spiellängen- und Spieler-Confounding (Simpson-Paradox) — in Commander fehlen solche Massendaten ganz, außer für den eigenen Pool per Simulator!
   - *Commander Brackets Beta System* (Feb. 2025 / Okt. 2025 / Feb. 2026, https://magic.wizards.com/en/news/announcements/commander-brackets-beta-update-february-9-2026): Bracket 3 erlaubt bis zu 3 „Game Changers“ (53 Karten Stand Feb. 2026) und schließt frühe 2-Karten-Infinite-Combos aus.
   - *Hypergeometrische Mana-Mathematik für Commander* (https://www.tcgplayer.com/content/article/How-Many-Sources-Do-You-Need-to-Consistently-Cast-Your-Spells-A-2022-Update/dc23a7d2-0a16-4c0b-ad36-586fcca03ad8/): On-time Castability ist deterministisch exakt berechenbar (im v4-Kartenblock bereits löblich genutzt!).

---

## 4. Vorläufiges Phase-1-Verdikt (vor Sichtung von #2108)

- **Antwort auf die Leitfrage:** **Nein — das unveränderte `G_ref`-Rating ist nicht die bestmögliche Gesamtmethode**, *aber* **der eingefrorene 922-Karten-Rohdatensatz von v4 Final ist als Stufe-1-Triage- und Erklärungsbasis sehr stark und sollte NICHT weggeworfen oder blind komplett neu gefahren werden.**
- **Beste Methode („Best of All Worlds“ für MTG Commander im Studio):** Ein **mehrstufiges Hybrid-Verfahren**, das die vorhandenen v4-Rohdaten maximal weiterverwendet:
  1. **Stufe 0 (Deterministische Fakten, `EXAKT`/`GEZÄHLT`, kein LLM):** Oracle-Text, Castability, Scryfall/Tagger-Rollen, Game-Changer-Status, Commander-Spellbook-Combos, Nutzungsanteile (strikt getrennt von `URTEIL`).
  2. **Stufe 1 (Grobtriage & Textverständnis über alle 922 Karten = vorhandenes v4 behalten!):** Die 922 v4-Kartenprofile (`K1–K5`, `N_risk`, `G_hol`, `reason`, `notes`, `rule_claims`) trennen zuverlässig ~700 unspielbare/schwache Karten ab und lösen das Cold-Start-Problem. **Sofort-Korrektur ohne neuen Vollauf:** (a) Doppelbestrafung in der Aggregation entschärfen (z. B. `G_hol` oder entkoppelte `core`/symmetrische Formel statt `0,80·K3_neg + 0,18·N_risk`; keine Boden-Stauung von Wipes auf `0–2`), (b) **Bänder (`S/A/B/C/D/F`) + Unsicherheitsmarke** primär zeigen statt trügerischer 1-Punkt-Ganzzahl `H`, (c) `K1–K5`/`N_risk` **rollenbezogen** (und Länder/Board-Wipes in eigener Klasse) darstellen statt ein globales Top-99-Ranking zu suggerieren.
  3. **Stufe 2 (Gezielte Kontext- & Paarvergleichs-Verfeinerung nur im Entscheidungsband, ~120–180 Karten — `PRePair` / rolleninterne BWS/Bradley-Terry):** Nur für **reale Deckbau-Slots** (z. B. innerhalb `Ramp`, `Removal`, `Counterspells`, `Wipes`, `Bounce-Engines`, `Draw`, `Finisher`, `Länder`) und nur in der Cut-Zone (`Band C/B/A`), gestützt auf die vorhandenen Pointwise-Notizen (`PRePair`-Muster), mit Positions-Swap und (wenn verfügbar) 2 Modellfamilien. Dazu **Schieds-Lauf der 13 Karten** abschließen.
  4. **Stufe 3 (Sub-Paket- & Deck-Kontext-Schicht — MTG-Kern!):** Explizite Kennzeichnung von **Paket-/Build-Around-Karten** (`Standalone-Wert` vs. `Kontext-Wert im aktiven Deck / Subpaket`, z. B. Clue-/Token-Paket in `chulane_current.txt`, Elf-Dichte für `Priest of Titania`, Fetch-Dichte für `Ramunap Excavator`), statt sie pauschal über Regel A2 zu nullen.
  5. **Stufe 4 (Externe Erdung — statt weiterem Rubrik-Polieren):** (a) Kleiner blinder **Mensch-/Owner-Kalibrationssatz** (z. B. 30–40 Karten oder 40–60 Paarvergleiche in der Cut-Zone), (b) für echte Top-vs.-Cut-Kandidaten und **Paket-Täusche** die hauseigene **XMage-Simulation (R0–R3)** als einzige echte Spiel-Evidenz!

*Nächster Schritt (Phase 2): Jetzt erst Kommentare auf `#2108` sowie die bisherigen Prüfberichte lesen, jede Abweichung prüfen, Zahlen gegenrechnen und die finale Synthese erstellen.*

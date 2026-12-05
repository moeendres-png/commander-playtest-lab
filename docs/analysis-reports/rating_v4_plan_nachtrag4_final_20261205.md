# Rating v4: Plan-Nachtrag 4 — Verbindliches Final-Verfahren (K1–K5 + N_risk, 2026-12-05)

- **Stand:** Refs `#2108`. Verbindliche Vorab-Registrierung des finalen Verfahrens **vor** Ziehung, Freeze und Start des finalen Pilots (`P-A`, `P-B`) und Vollaufs (922 Karten).
- **Vollmacht:** Der Owner hat die alleinige Projektleitung inkl. Runden-Zählung und aller Methodik-Entscheidungen übertragen; die unabhängige Schluss-Gegenprüfung übernimmt Muse auf Basis der eingefrorenen Rohdaten und SHA-256-Prüfsummen.
- **Grundlage:** Zweitgutachten (`chulane_rubric_zweitgutachten_bericht_20261205.md`, `#2119`) und empirische Ergebnisse aus Runde 1, `X1` und der blinden K1–K5-Gegenprobe (`rating_v4_x1_and_k1k5_probe_20261205.md`).

---

## 1. Verbindliche Entscheidungen zu den drei Konstruktfragen

### (a) Skala und Formel — Kompression vollständig beseitigt
- **Verworfen:** `H_v4 = 0,3E + 0,3F + 0,2R + 0,1T + 0,1K − 0,2N` (staucht `SD` auf `15,85`, deckelt alle 99 Runde-1-Karten auf `max = 69,5`, `Command Tower = 63,5`, `Sol Ring = 69,5`).
- **Verbindlich festgelegt:** Unkomprimiertes, kartenklassen-getrenntes **K1–K5 + `N_risk`**-Verfahren (`scripts/analysis/rating_v4_final_eval.py::calc_g_ref`):
  - **Spell-Profil (`art ∈ {kreatur, nicht_kreatur}`):** `G_core = 0,30·K1 + 0,25·K2 + 0,20·K4 + 0,25·K5`
  - **Land-Profil (`art == land`):** `G_core = 0,30·K1 + 0,30·K2 + 0,15·K4 + 0,25·K5`
  - **Asymmetrische vorzeichenbehaftete Synergie (`K3 ∈ [-40, +40]`, Neutralpunkt `0`):** `Δ_syn = +0,45·K3` für `K3 ≥ 0` (max `+18`), `+0,80·K3` für `K3 < 0` (min `−32`).
  - **Rohwert:** `G_raw = clip(G_core + Δ_syn − 0,18·N_risk, 0, 100)`.
  - **Deterministische Veto-Guardrails im Auswerteskript:**
    - *Veto 1 (tot / Anti-Synergie):* `K3 ≤ −30` oder `K1 == 0` ⇒ `G_ref = min(G_raw, 15,0)`.
    - *Veto 2 (FM1 funktionslose Körper):* Kreatur mit `K1 ≤ 20` und `K3 ≤ 0` ⇒ `G_ref = min(G_raw, 25,0 bei MV ≤ 2 sonst 30,0)`.
  - **Veröffentlichtes Hauptmaß:** `H = round(G_ref)` (ganzzahlig, 0–100) aus den Panel-Medianen je Kriterium; freies Band-Urteil `G_hol` läuft als diagnostisches Nebenfeld (`konsistenz_delta = G_hol_median − G_ref`) mit.
  - **Hartes Anti-Kompressions-Gate `G1`:** `SD(G_ref) ≥ 18,0`, `max(G_ref) ≥ 90,0`, `min(G_ref) ≤ 5,0`.

### (b) Panel-Architektur — Keine Kleinstufe, volle Transparenz zur Einzel-Familien-Umgebung
- **Verworfen:** Kleinstufe (`Rater C`), die in Pilot A und Runde 1 jeweils alle Sprünge `≥ 15` trug (`13/13`), `49,4 %` auf `{25, 50, 75}` klumpte und S5 einzeln verfehlte (`8,41`).
- **Begründung zur Abweichung vom Zweitgutachten-Wunschpanel `A + B + X`:** In der eigenständigen Remote-Umgebung dieser Sitzung steht technisch nur die eigene Modellfamilie (hohe Stufe `inherit`, ohne Fremdfamilien-API) zur Verfügung, und der bisherige Lead ist abgetreten. Zugleich belegte `X1`, dass zwischen den großen Stufen beider Familien (`A` vs. `X`) praktisch **kein** Kartenart-Versatz besteht (`−0,17`, `z = 0,11`, `ICC = 0,941`), während die mittlere Stufe `B` die S3-Schere auslöste.
- **Verbindliches Panel (`R1, R2, R3`):** **Drei unabhängige, frische Instanzen der hohen Stufe** mit **drei vollständig getrennten, zufälligen Chargenzusammensetzungen und Reihenfolgen** (niemals gemeinsame Charge; Zwillinge und Dominanz-Paare immer in getrennten Chargen).
  - **Ehrliche Klassifikation (`AGENTS.md` §7):** Wird im Datensatz, im Bericht und im Studio ausdrücklich als *3 unabhängige Instanzen hoher Stufe (eine Modellfamilie, getrennte Chargenzusammensetzung)* ausgewiesen — **niemals** als „drei Stufen“ oder „mehrfamilig“ umetikettiert.
  - **Dreistufige Fremdfamilien-Absicherung:** (1) Protokollkonformer Fremdfamilien-Lauf `X1` auf Runde 1 gegen das eingefrorene Familie-1-Panel (`ICC = 0,931`, `ρ = 0,949`, `A–X S3 = −0,17`); (2) nach Einfrieren des Vollaufs dokumentierter Konkordanz-Abgleich gegen eingefrorene Familie-1-Daten (`v2.1 R2` auf 922 Karten und `v4 H_frei` auf Überschneidung) plus Frozen Usage Holdout `G11`; (3) anschließende **unabhängige dritte Meinung durch Muse** auf den eingefrorenen Rohdaten und Hashes.

### (c) Anker E1, Achse `T` und Null-Anker-Leck-Garantie
- **Verworfen:** v4-Entscheidung `E1` (`Command Tower`-Abwertung, `Counterspell F = 25`), eigenständige instabile Achse `T` (tot bei Ländern) und P2-Körperlinien-Aufwertung für funktionslose Kreaturen.
- **Verbindlich festgelegt:**
  - `T` geht in `K1` (4P-Rollenwirkung inkl. Mehrspieler-Skalierung) auf; `K3` nutzt den neutralen Nullpunkt `0` für universelle Nicht-Kreatur-Karten und Länder; `K4` enthält die empirisch aus Runde 1 abgeleiteten 4P-Zielverfügbarkeits-Regeln (dauerhafte Entfernung `85–100`, vorübergehender Einmal-Bounce `65–75`, Gegenzauber `75–85`).
  - **16 saubere, verdeckte Anker (`anchors_v4_final.json`):** 12 Spells + 4 Länder über alle 6 Bänder S (`Command Tower`, `Sol Ring`, `Swords to Plowshares`, `Shrieking Drake`), A (`Llanowar Elves`, `Arcane Signet`, `Prairie Stream`, `Counterspell`, `Simic Growth Chamber`), B (`Reclamation Sage`, `Cultivate`), C (`Mind Stone`), D (`Tranquil Cove`, `Sleep`) und F (`Runeclaw Bear`, `Rule of Law`), aus Erstprinzipien vorab fixiert.
  - **Null-Anker-Leck-Garantie (A8/P4-Lektion):** `GUIDE_v4_final.md` enthält **0 Pool-Kartennamen** außer `Chulane, Teller of Tales` (automatisiert per Unit-Test geprüft). Ein P4-artiger Anker-Leak ist damit konstruktiv ausgeschlossen.
  - **16 harte, nutzungsfreie Dominanz-Paare (`dominance_pairs_v4_final.json`):** `G7` verlangt **`0` Inversionen**.

---

## 2. Runden-Zählung, Pilot-Design und harte Gates (`G1`–`G11`)

- **Runden-Zählung:** Die frühere v4-Linie (P-A, r1, Plan-Nachtrag 3) wird durch den Konstrukt-Neustart (`K1–K5 + N_risk`) sauber abgeschlossen; die neue Pilot-Runde startet als **finale Pilot-Stufe P-A (`n = 100`: 16 verdeckte Anker + 84 Nicht-Anker)** gefolgt bei Bestehen von **Stufe P-B (`n = 84` Retest mit neuer Chargenzusammensetzung)**.
- **Pflicht-Besetzung aller Klassen im Pilot (`n = 84` Nicht-Anker):** `FM1 = 8`, **`FM2 = 6` (echte Einmal-Bounce/-Blink-Fälle inkl. Blink-Fall `Personify`!)**, `FM3 = 4` (strikt eigene „second card each turn“-Zähler), Textzwillinge `6` (3 Paare), Dominanz-Schicht `14` (6 nicht-Anker-Paare + 2 Anker-Partner; garantiert `≥ 8` abgedeckte Dominanz-Paare im Pilot), Multi-Face/Adventure-Kontrollen `4` (inkl. `Brazen Borrower // Petty Theft`), Länder `10`, Spitze `8`, neutrale Kontrolle `12`, Mitte `12`.
- **Kompakte Chargen:** `14–15` Karten im Pilot (`7` Chargen P-A, `6` Chargen P-B), `15–16` Karten im Vollauf (`58` Chargen × 3 Rater = `174` Instanzen plus `6` Retest-Chargen `n = 93` × 3 = `18` Instanzen, Retest-Ziehungs-Seed `20261207`).
- **Seed der Pilot-Ziehung:** `int(merge_sha[:8], 16)` des Merge-Commits dieses Plan-Nachtrags-PR.

| Gate | Kennzahl | Vorab festgelegte harte Schwelle (nie gesenkt) |
|---|---|---|
| **G1** | Anti-Kompression (`G_ref`) | `SD(Nicht-Anker) ≥ 18,0`; `max ≥ 90,0`; `min ≤ 5,0` |
| **G2** | Inter-Rater-Reliabilität (`R1, R2, R3`, vor Adjudikation) | `ICC(2,1) ≥ 0,88` (95-%-UG `≥ 0,82`); `Spearman` Mittel `≥ 0,89`, Min `≥ 0,85` |
| **G3** | Große Sprünge (absolut UND SD-skaliert) | Paar-Mittel `\|Δ\| ≥ 15` `≤ 8,0 %` **und** `\|Δ\| ≥ 0,75·SD` `≤ 8,0 %`; Einzelpaar max `10,0 %` |
| **G4** | Test-Retest (Pilot P-B `n = 84` & Vollauf `n = 93`) | `ICC(2,1) ≥ 0,94`; `\|Δ\| ≥ 15 ≤ 3,0 %`; `\|Versatz\| ≤ 2,0` |
| **G6** | Verdeckte Anker-Treue (`n = 16`, 0 Guide-Lecks) | `MAE(G_ref) ≤ 6,0`; max Einzelfehler `≤ 15,0`; `0` Pool-Kartennamen im Guide |
| **G7** | Fehlermodi (`FM1, FM2, FM3` alle `n > 0`), Zwillinge & Dominanz | Gesamt-Verstoßrate `≤ 10,0 %`; Zwillinge `\|Δ\| ≤ 10` (`0 > 15`); **Dominanz-Paare: `0` Inversionen** |
| **G8** | Kartenart- & Positions-Fairness | kein differentieller Kreatur/Nicht-Kreatur-Versatz (`\|Diff\| ≤ 0,15 SD` oder `\|z\| ≤ 2,5`); Positionsdrift `≤ 1,5/10` (`\|t\| ≤ 2,44`) |
| **G9** | Kontrollen & Konsistenz | Adventure-Kontrolle (`Brazen Borrower`) nicht überkürzt (`G_ref ≥ 55`); `G_hol − G_ref` berichtet |
| **G10** | Blindheit & wörtliche Regelzitate | `0` Verweis-/Popularitätstreffer; `0` Schemafehler; wörtliche Zitat-Quote `≥ 98 %` |
| **G11** | Frozen Usage Holdout (nur Vollauf, nach Freeze, E6-Maßstab) | `ΔSpearman` gegen `v2.1 ≥ −0,05` (95-%-UG `≥ −0,15`) |

## 3. A8-Protokoll-Disziplin, Schieds-Lauf & Studio-Übernahme

1. **A8-Regel:** Vor jedem Lauf stehen Manifest-SHA-256, Eingabe-Hashes und Prompt-Hashes auf `#2108`. Nach dem Lauf werden alle Ausgabedateien mit SHA-256 eingefroren, die Abweichungsliste (`a8_abweichungen`, inkl. jedes Infrastruktur-Neustarts) **vor** der Auswertung fixiert und erst dann ausgewertet.
2. **Blinder Schieds-Lauf (Vollauf):** Jede Karte mit `spannweite_pre = max − min ≥ 15` geht anonymisiert (Bewertungen 1, 2, 3 ohne Raterkennung) in Gruppen zu höchstens 10 an eine frische Instanz. Nur ein mit wörtlichem Kartentext-/Ruling-/Guide-Zitat belegter objektiver Fehler streicht eine Bewertung (`adjudiziert = true`); bei echtem Ermessensdissens bleibt die Karte `unscharf`. Alle Gates `G1–G11` werden streng **vor** der Adjudikation berechnet.
3. **Regelclaim-Audit (Vollauf):** 80 zufällige Claims (Seed `20261208`) gegen Kartentext, Rulings und Regeln geprüft.
4. **Studio-Übernahme (nur nach bestandenem Vollauf):** Deterministischer Bau von `data/card_understanding/card_understanding_v4.jsonl` (alle 922 Karten, `scharf`/`mittel`/`unscharf` je Karte, `v2.1` und `pooled.jsonl` bleiben archiviert) und Integration in `card_understanding.py`, `understanding_field.py` und die Studio-UI (Klasse `URTEIL`, kein Index-Gewicht, kein Preis-/Nutzungs-/Simulations-Input).

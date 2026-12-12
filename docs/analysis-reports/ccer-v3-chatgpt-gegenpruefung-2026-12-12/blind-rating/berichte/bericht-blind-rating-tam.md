# Blind-Neubewertung TAM — CPL-CCER-V3-HYBRID Freeze v3 + Scope-Amendment BR3/BR4/BR5 × 5P/6P

Stand 2026-12-12. **Pilot NOT_RUN, Produktion BLOCKED, Kalibrierung
NOT_ESTABLISHED, alle Gates NOT_RUN/UNKNOWN.** Dieses Artefakt ist ein
blindes Einzel-Rater-Urteil über den vollen TAM-Pool, kein Freeze-H,
kein Gate-PASS und kein Produktions-Score.

## Ergebnis in Zahlen

- **1.649 Karten × 6 Kontexte (BR3/BR4/BR5 × 5P/6P) = 9.894 Urteile**,
  je Kontext exakt 1.649, keine Karte fehlend, BR2 nicht bewertet
  (`OUT_OF_PILOT_SCOPE`).
- Commander: **Tam, the Possibility** ({1}{G}{U}, 2/4; Planeswalker-
  Spells kosten {1} weniger; {W}{U}{B}{R}{G},{T}: Proliferate X-mal,
  X = Zahl der Planeswalker-Typen). Strategie angenommen
  `superfriends-proliferate@v1-blind` — in v4 nicht eingefroren,
  daher als Annahme etikettiert, nicht als Freeze-Fakt.
- Oracle-Fakten: 1.649/1.649 per Scryfall-Collection-API über
  Oracle-IDs geholt (nur Name/Kosten/Typ/Oracle-Text/P/T/Loyalty/
  Farbidentität; Preise/EDHREC-Rank verworfen, nicht gespeichert).

| Kontext | Mittel H_r | Median (5er) | P10 | P90 | ≥75 | ≤25 |
|---|---:|---:|---:|---:|---:|---:|
| BR3 5P | 57,5 | 60 | 40 | 75 | 233 | 7 |
| BR3 6P | 57,1 | 60 | 40 | 75 | 198 | 7 |
| BR4 5P | 56,6 | 60 | 30 | 75 | 256 | 33 |
| BR4 6P | 56,2 | 60 | 30 | 75 | 222 | 32 |
| BR5 5P | 48,8 | 55 | 10 | 70 | 157 | 318 |
| BR5 6P | 48,5 | 55 | 10 | 70 | 147 | 315 |

Rollen (blind aus Oracle-Text, BR3/6P): Land 385, Planeswalker 265,
Utility 183, Ramp 158, Creature 149, Removal 87, Draw-Engine 73,
Draw 72, Proliferate-Synergie 52, Wipe 49, Tutor 45, Recursion 34,
Protection 34, Counterspell 26, Stax 20, Finisher 17 (Summe 1.649).

Top BR3/6P (5er): Valki/Tibalt, Way of the Paradox, Nicol Bolas
Ravager, Deathrite Shaman (je 90); Jace Vryn's Prodigy, Tamiyo
Inquisitive Student, Countersculpt, Rowan/Will, Nahiri Unforgiving
(85). Top BR5/6P: Countersculpt, Deathrite Shaman, Thirsting Roots,
Theorist's Proxy (90) — billige Interaktion/Ramp dominiert, wie im
cEDH-Kontext zu erwarten; 315 Karten ≤25 (v. a. Taplands/langsame
Value-Karten). Bottom BR3/6P: Rise of the Dark Realms (20),
9-Mana-Finisher (25) — K2/K4 bestrafen die Kosten ehrlich.

## Methode (blind)

- **Nicht geöffnet:** Lead-Bewertung PR #2335, V2/V2c-Scorewerte.
  Aus `data/main/tam-provisional-v2.jsonl` wurden nur `oracle_id` +
  `name` gelesen (Identitätsmenge 1.649). Kein Usage-, Preis-,
  Besitz- oder Guide-Wert ging in H ein.
- **Ein Rater, regelbasierte Rubrik-Engine** (`work/rate_tam.py`,
  deterministisch, reproduzierbar): Effekt-Merkmale aus dem
  Oracle-Text (Wipe/Removal/Tutor/Draw/Ramp/Proliferate/Loyalty-
  Referenz/Counter-Verdopplung/Alt-Cost/Stax/…) + Mana-Wert/Typ/
  Loyalty → K1 (Rollenwirkung, rollenintern verankert), K2
  (Ressourceneffizienz), K4 (Floor/Robustheit), K3 (Tam-Zusatz-Fit
  ohne Doppelzählung: PW-Typ für Proliferate-X, Proliferate,
  Loyalty-Aktivierung, WUBRG-Fixing für Tams Aktivierung) auf den
  Freeze-Ankern 0/25/50/75/100 bzw. −40…+40.
- **Formel exakt Freeze v3 §4.1:** `H_r = clip(0,100, 0,45·K1 +
  0,25·K2 + 0,30·K4 + 0,30·K3)`, 5er-Raster half-up; holistisches
  Gegenurteil je Urteil mitgeführt. Formel-Nachrechnung über alle
  9.894 Zeilen: OK.
- **Kontext-Transformationen:** BR4 = Effizienz-Prämie (billig +,
  ≥6 Mana −, Tapland −); BR5 = cEDH-Schnitt (nur billige/free
  Interaktion, Ramp, Tutoren, Stax oben; PW ≥4 Mana und Taplands
  stark abgewertet; K3 ×0,6); 6P vs. 5P = Each-Opponent/Wipe +,
  Single-Target-Removal −, PW-Floor − (mehr Angreifer). Keine
  Poolung: jede Zelle eigenes Urteil.
- Kalibrierung der Engine nur an Verteilungs-/Staple-Plausibilität
  aus eigenem Kartenwissen (z. B. Cyclonic Rift, Force of Will,
  Doubling Season, Teferi Time Raveler), nie an Fremdwerten.

## Ehrliche Grenzen / Gates

- **Freeze-H = `null` für alle 9.894 Zeilen:** Freeze v3 §4.2
  verlangt exakt 3 unabhängige Modell-Rater (≥2 Familien), H =
  Median der H_r. Hier liegt **1 Rater** vor; `H_r` +
  `H_single_rater_raster5` sind als Einzelurteil etikettiert
  (`SINGLE_RATER_ONLY_FREEZE_H_NULL`), kein Median aus einem Wert
  vorgetäuscht. Zwei weitere unabhängige Rater-Lanes sind der
  nächste Schritt, bevor H überhaupt definiert ist.
- **Δ = `null`, G = `null`, `BLIND_ONLY` für alle 9.894 Zeilen.**
  Kein Kanal ist CONTRIBUTING (Freeze v3 §5/§6, Amendment §4):
  U — keine `effective_n ≥ 100` nach Dedup belegt, keine eingefrorene
  `p_role`-Tabelle, Evidenz nur Namens-Matching statt Oracle-ID-Join,
  keine Kohorte trägt `pod_size`/Strategie exakt (TAM BR5: EDHREC
  N=10/Archidekt N=3, unter jeder Schwelle; BR4 EDHREC roh 209,
  `effective_n` UNKNOWN; BR3 EDHREC 769/Archidekt 61, aber
  sitz-unbekannt). P — 0 Karten mit ≥300 Spielen/Arm dokumentiert.
  Q — Unabhängigkeit/mechanische Begründung der Guides nicht kodiert,
  keine 2 kontextexakten Quellen belegt (Obergrenze B3-bezogen 7).
  Fehlend wurde nirgends als 0 gelesen; `CENSORED_ZERO` erzeugt
  allein kein Δ/G. Damit ist auch der MAE-Mehrwert je Zelle UNKNOWN
  (Floor n_c ≥ 72 / Δ≠0 ≥ 36 nicht belegbar).
- **Gates G1–G7 + MAE + Human-Holdout: NOT_RUN** je Zelle (keine
  Kalibrierungs-/Holdout-Ziehung, kein Human-Holdout, keine
  Retests/Paare). Kein Zellen-/Bracket-/Tischgrößen-Claim.
- **Rahmen-Ehrlichkeit:** 1.649 ist der BR3-zentrierte Pool, kein
  BR4/BR5-Universum (45 in EDHREC BR5 beobachtete Karten liegen
  außerhalb und sind hier **nicht** bewertet/abgedeckt).
- **Restleckage:** Kartennamen sind sichtbar; Trainingswissen über
  Kartenstärke ist nicht eliminierbar. Zusätzlich wurde beim
  Commander-Identitäts-Check versehentlich eine Archidekt-
  `inclusion_top30`-Liste im Tool-Output sichtbar (Usage-Aggregat);
  sie wurde für kein Urteil verwendet (Engine liest nur Oracle-
  Fakten), wird hier aber offen deklariert statt verschwiegen.
- Engine-Grenzen: Regex-Merkmale verfehlen seltene Mechaniken
  (Utility-Topf 183), DFC-Rückseiten nur über Text, keine
  Combo-Paar-Erkennung, Land-K1 gedeckelt (74). Werte sind
  Rubrik-Urteile eines Raters, keine Messung.

## Dateien

- `tam-blind-rating.jsonl` (9.894 Zeilen, SHA-256
  `a82ec38563f6c32757af1870e5d5e4633b467309b0fa729e2a654b332a2a1dd2`)
- `tam-blind-rating.csv` (gleicher Inhalt, SHA-256
  `15d33107660fb146bec2432ed7099845ae20836563789ef00eaf230365ce6490`)
- `work/rate_tam.py` (Engine, SHA-256
  `ca33ee1c1b035a775687afcf5b446512d134d99b6f6ac9d0465324568d0b9e4f`),
  `work/oracle_facts.json` (Fakten-Snapshot), `work/summary.json`

Felder je Zeile: oracle_id, name, context_id, commander, bracket,
pod_size, strategy, role_primary_blind, mana_value, type_line,
color_identity, rater_id/count, K1/K2/K4/K3, holistic, H_r,
H_single_rater_raster5, H_freeze_median3=null, U/P/Q=null,
delta=null, G=null, G_status=BLIND_ONLY, delta_reason, contract.

# K2 / `other` — Analyse und Verbesserungsvorschlag (2026-12-12)

**Scope:** `reports/*deckfit.jsonl` aus `bewertung-neu-2026-12-12`
(TAM 1.649 Zeilen, SHA-256 `1bd66307…`; Chulane 6.329 Zeilen,
SHA-256 `3cfe56f8…`), gejoint mit den Rohurteilen
(`*-raw-neu.jsonl`: Begründung, Sekundärrolle, Notes) und den
Blind-Inputs (`input/*.json`: Manakosten, CMC, Typ, Oracle-Text).
**Keine Scoreänderung.** Alles unten ist Diagnose + Vorschlag;
Anwendung erst nach dem Validierungs-Pilot in §5.

## 0. Datenintegrität / Export-Lücke

- Join deckfit ↔ raw über `oracle_id`: 0 fehlende IDs, 0 Abweichungen
  bei Primärrolle, Components und H (beide Decks).
- **DeckFit exportiert `secondary_role` nicht** (alle 7.978 Zeilen
  `null`), obwohl raw sie enthält. Für `other`-Analysen ist der Join
  Pflicht; der Export sollte `secondary_role`, `reason` und `notes`
  mitführen, sonst ist `other` im DeckFit-Datensatz unerklärbar.

## 1. Wie groß ist `other`, und was ist das Problem daran?

| | TAM | Chulane |
|---|---:|---:|
| `other` primär | 96 / 1.649 (5,8 %), davon 95 RATED, 1 HOLD (Sphere Grid) | 659 / 6.329 (10,4 %), davon 658 RATED, 1 HOLD (Shaun & Rebecca, Agents) |
| `other` nur sekundär (primär ≠ other) | 40 | 343 |
| H Mittel / Median (`other` vs. Rest) | 47,4 / 45 vs. 62,7 / 65 | 44,7 / 45 vs. 58,1 / 60 |
| K1 Mittel | 44,0 vs. 62,4 | 37,6 vs. 56,8 |
| K2 Mittel | 55,6 vs. 58,5 | 58,6 vs. 55,3 |
| K3 Mittel | +2,4 vs. +9,3 | +5,3 vs. +8,8 |
| K4 Mittel | 40,8 vs. 55,8 | 36,9 vs. 51,1 |
| CMC Mittel (Nichtland-Vorderseite) | 3,31 vs. 3,52 | 2,84 vs. 3,45 |
| Deck-Fit Δ ≠ 0 | 0 / 95 (alle `BLIND_ONLY`) | 49 / 658 (7,4 %) vs. 19,4 % Rest |
| Confidence high / Risk high | 85 % / 19 % (Rest 90 % / 8 %) | 86 % / 25 % (Rest 90 % / 11 %) |
| `other` mit H ≥ 55 / H ≥ 60 | 31 / 10 | 125 / 52 |
| `other` mit H < 40 | 12 | 132 |
| K3 < 0 / K3 ≤ −10 / K3 ≥ 15 | 12 / 6 / 11 | 34 / 12 / 36 |

**Kernbefund:** `other` ist kein K2-Problem. Die Lücke zu den übrigen
Rollen liegt in K1 (−18 bzw. −19 Punkte) und K4 (−15 bzw. −14),
also Effekt/Slot und Floor — nicht in den Kosten. Roh ist K2 bei
Chulane-`other` sogar höher (billigere Karten); CMC-bereinigt liegt
`other` nur leicht darunter (Chulane ca. −0,4…−2,1 je CMC-Bucket,
TAM ca. −2…−6). Eine K2-Rubrik-Reparatur allein macht `other` nicht
aussagekräftig — dafür braucht es Unterrollen (§2). Umgekehrt darf
man `other`-Karten nicht über K2 „retten“ oder bestrafen: K2-Gewicht
ist 0,25 in beiden Formeln, d. h. 5 K2-Punkte = 1,25 H vor dem
Runden auf 5er-Schritte; erst ~20 K2-Punkte bewegen H um eine Stufe.

Sekundärrollen der `other`-Karten (raw): TAM finisher 16,
protection_recovery 15, advantage 12, interaction/ramp je 4, keine 40.
Chulane finisher 109, advantage 102, protection_recovery 57,
interaction 25, ramp 17, keine 329. Die Hälfte (Chulane) bzw. 42 %
(TAM) hat also gar keine Zweitrolle — genau dort ist `other` ein
Sammelbecken ohne Information. Zusätzlich ist die `other`-Kohorte
für die Deck-Fit-Usage-Baseline heterogen: Chulane `p_role` (B3) ist
mit 0,00133 die niedrigste aller Rollen (übrige 0,00265–0,00795),
trotzdem ist Δ ≠ 0 bei `other` seltener als im Rest; bei TAM hat
`other` überhaupt keine qualifizierende Evidenz. Unterrollen würden
diese Baseline ehrlicher machen, verändern aber `p_role` — deshalb
nicht still einführen (§4).

## 2. Unterrollen-Vorschlag für `other`

Methode: deterministischer Regel-Klassifikator (Prioritätsliste über
Oracle-Text/Typ, s. Anhang) auf allen 753 RATED-`other`-Karten.
Stichproben-Check (40 Zufallskarten, gegen Rater-Begründung gelesen):
34 plausibel als Primärfunktion, 4 Grenzfälle (Funktion vorhanden,
aber nicht primär), 2 falsch. Das ist Triage, keine Ground Truth —
vor produktiver Nutzung manuell gegenprüfen, v. a. `residual_*`.

### Chulane (658 RATED-`other`)

| Unterrolle | n | Anteil | K1/K2/K3/K4 Ø | H Ø/Median | Beispiele (höchstes H) |
|---|---:|---:|---|---:|---|
| `body_only_or_keyword` | 123 | 18,7 % | 36/61/+7/37 | 45,1/45 | Venomthrope, Captain America, Loam Lion |
| `lifegain_engine_payoff` | 83 | 12,6 % | 38/61/+5/39 | 46,1/45 | Soul's Attendant, Balamb T-Rexaur |
| `counter_payoff_growth` | 67 | 10,2 % | 42/57/+8/40 | 47,9/50 | Young Wolf, Citadel Siege |
| `combat_trick_evasion_tap` | 47 | 7,1 % | 34/57/+6/35 | 42,2/40 | Tetsuko Umezawa, Aphetto Alchemist |
| `anthem_team_keyword` | 42 | 6,4 % | 38/58/+5/37 | 44,8/45 | Sylvan Advocate, Archon of Sun's Grace |
| `token_maker_board` | 41 | 6,2 % | 42/56/+6/41 | 48,0/45 | Skycat Sovereign, Mesmerizing Benthid |
| `residual_noncreature` | 38 | 5,8 % | 32/60/+2/30 | 38,9/37,5 | Rings of Brighthearth, Vernal Equinox |
| `alt_wincon_mill_poison` | 34 | 5,2 % | 30/59/+1/31 | 38,4/40 | Venomous Brutalizer, Venerated Rotpriest |
| `tribal_body_payoff` | 31 | 4,7 % | 33/57/+5/34 | 41,0/40 | Kumena's Speaker, Katara |
| `copy_clone` | 28 | 4,3 % | 46/59/+6/41 | 49,6/50 | Pawpatch Recruit, Mirage Mirror |
| `narrow_enabler_typechange` | 20 | 3,0 % | 34/57/+1/31 | 38,8/40 | Kytheon, Hidden Guerrillas |
| `equipment_aura_pump` | 19 | 2,9 % | 37/63/+2/36 | 44,7/45 | Twinblade Geist, Curse of Bounty |
| `tribal_lord_payoff` | 18 | 2,7 % | 36/63/+6/35 | 45,0/45 | Regal Imperiosaur, Thalia's Lieutenant |
| `counter_amplifier` | 17 | 2,6 % | 45/59/+6/41 | 49,7/50 | Tekuthal, Hardened Scales |
| `cost_reduction_cheat` | 17 | 2,6 % | 39/50/+4/36 | 42,1/40 | Railway Brawler, The Wind Crystal |
| `subgame_energy_monarch` | 14 | 2,1 % | 36/61/+6/36 | 45,0/45 | Greenbelt Rampager, Thriving Turtle |
| `extra_turn_combat` | 6 | 0,9 % | 49/47/+1/42 | 45,8/47,5 | Part the Waterveil, Beacon of Tomorrows |
| `token_amplifier` | 6 | 0,9 % | 55/55/+12/51 | 57,5/57,5 | Ojer Taq, Securitron Squadron |
| `graveyard_hate_payoff` | 5 | 0,8 % | 38/59/+7/34 | 45,0/40 | Resplendent Marshal |
| `stax_tax_symmetrical` | 2 | 0,3 % | 50/53/−3/45 | 47,5/47,5 | Thorn of Amethyst, Omen Machine |

### TAM (95 RATED-`other`)

| Unterrolle | n | Anteil | H Ø/Median | Beispiele |
|---|---:|---:|---:|---|
| `counter_payoff_growth` | 13 | 13,7 % | 46,2/45 | Forgotten Ancient, Casey Jones |
| `lifegain_engine_payoff` | 11 | 11,6 % | 47,3/45 | Massacre Girl (Most Wanted), Hooded Blightfang |
| `body_only_or_keyword` | 11 | 11,6 % | 46,8/50 | Hexdrinker, Phyrexian Obliterator |
| `token_maker_board` | 9 | 9,5 % | 53,9/55 | Charismatic Conqueror, Dreadhorde Invasion |
| `alt_wincon_mill_poison` | 9 | 9,5 % | 42,8/45 | Venerated Rotpriest, Ixhel |
| `residual_noncreature` | 8 | 8,4 % | 43,1/45 | Vraska Joins Up, Divine Visitation, Spark Rupture |
| `copy_clone` | 6 | 6,3 % | 55,8/55 | Copy Artifact, Ocelot Pride |
| `cost_reduction_cheat` | 6 | 6,3 % | 47,5/50 | Circle of Loyalty, Oviya, Sami |
| `equipment_aura_pump` / `narrow_enabler_typechange` | 4 / 4 | 4,2 % | 45,0 / 38,8 | Paradox Haze / Encroaching Mycosynth |
| `token_amplifier` | 3 | 3,2 % | 56,7/55 | Mondrak, Ojer Taq, Anointed Procession |
| `anthem_team_keyword` / `counter_amplifier` | 3 / 3 | 3,2 % | 45,0 / 41,7 | Intangible Virtue / Conclave Mentor |
| `graveyard_hate_payoff` / `stax_tax_symmetrical` | 2 / 2 | 2,1 % | 57,5 / 57,5 | Pharika, Boggart Trawler / Grand Arbiter Augustin IV, Orb of Dreams |
| `tribal_body_payoff` | 1 | 1,1 % | 35,0 | Masked Gorgon (Klassifikator-Grenzfall) |

**Lesart:** Die Unterrollen trennen sauber in (a) plan-nahe
Verstärker mit H Ø ≈ 48–58 (`token_amplifier`, `copy_clone`,
`counter_amplifier`, `token_maker_board`, `counter_payoff_growth`),
(b) Körper/Off-Plan-Payoffs mit H Ø ≈ 42–47 (`body_only`,
`lifegain`, `anthem`, `tribal_*`, `combat_trick`) und (c) fast tote
Texte mit H Ø ≈ 38–39 (`residual_noncreature`,
`narrow_enabler_typechange`, `alt_wincon_mill_poison` bei Chulane).
Genau diese Heterogenität (H-Spanne der Unterrollen-Ø: ~19 Punkte)
macht die heutige `other`-Kohorte als Vergleichsgruppe unbrauchbar.

Zusätzlich als **Flags** (nicht Unterrolle), weil orthogonal:
`anti_plan` (K3 ≤ −10: TAM 6, Chulane 12; z. B. Spark Rupture
K3 −35), `tribal_dependent`, `setup_dependent` (Verstärker ohne
Erzeuger), `modal_land_back`. `anti_plan` gehört sichtbar ans
Kartenprofil, nicht in eine Rolle versteckt.

## 3. K2 — Ist-Zustand in Zahlen

Aktuelle Rubrik (RATER.md): ein gemeinsamer Anker-Satz für K1/K2/K4
(20 marginal/sehr teuer/sehr bedingt, 40 eng/klarer Kosten/bedingt,
55 solide/fair/normal, 70 substanziell/effizient/wiederholbar,
85 breit-wiederholbar/sehr günstig/resilient, 100 exzeptionell).
Nur 37 % der K2-Werte liegen auf einem Anker (K1 35 %, K4 35 %) —
die Zwischenwerte (45/50/60/65/75/80) tragen die eigentliche
Differenzierung, sind aber undefiniert.

K2 nach CMC (Nichtland-Vorderseite, ohne X-Kosten; Ø/Median):

| CMC | TAM n, K2 Ø/Med | Chulane n, K2 Ø/Med |
|---|---|---|
| 0 | 11, 70,0/70 | 26, 73,5/77,5 |
| 1 | 109, 77,9/80 | 591, 76,0/80 |
| 2 | 255, 68,4/70 | 1.282, 65,3/65 |
| 3 | 310, 60,4/60 | 1.487, 57,0/60 |
| 4 | 240, 54,9/55 | 1.002, 50,7/50 |
| 5 | 151, 47,4/50 | 597, 44,6/45 |
| 6 | 90, 42,0/40 | 356, 38,7/40 |
| 7 | 38, 35,5/35 | 198, 35,2/35 |
| ≥8 | 34, 31,8/30 | 152, 29,4/27,5 |

- Korrelation CMC↔K2: Spearman −0,81 (TAM) / −0,86 (Chulane).
  K2 ist faktisch schon eine CMC-Skala mit ~−6…−8 Punkten je Mana
  (CMC 1→6), danach flacher. Reststreuung nach CMC-Bucket-Ø:
  SD 7,9 (TAM) / 6,8 (Chulane) — das ist der Raum für echte
  Kosten-Nuancen (Aktivierung, Farbe, Timing, Rabatte).
- TAM liegt bei gleicher CMC systematisch ~+3 über Chulane
  (geteilte Karten, n=811: K2-Differenz TAM−Chulane Ø +1,6,
  Median 0, SD 8,1; |Δ| ≥ 20 bei 29 Karten, ≥ 15 bei 94, = 0 bei
  267; Korrelation 0,85). Teilweise legitim (Tam-Rabatt auf Walker,
  Chulane-Cast-Trigger ist K3, nicht K2), teilweise
  Wellen-/Rater-Drift — ohne Pilot nicht trennbar.
- CMC-bereinigte Feature-Effekte auf K2 (Residuum vs. CMC-Bucket-Ø,
  Chulane / TAM): Aktivierung ≥ 3 Mana −5,6 / −6,2; Equip −7,6 / —;
  Level/Class −12,4 / —; Additional Cost −8,6 / — (n klein);
  Aktivierung überhaupt −1,9 / −2,3; Flash +1,9 / −0,1;
  Instant +1,3 / +1,0; Kostenreduktion +1,7 / +0,6;
  Free/Alt-Cost +0,5 / +2,8; Hybrid +1,6 / +2,4;
  Pay-Life-Text +3,8 / +4,6; Sacrifice-/Discard-Kosten nur
  −0,7/−1,0 (Chulane); Enters-tapped (Nichtland) −1,4/−1,3.
  Farbpips: 0 Pips −3,5/−1,8 (farblos ist in Bant/5C nicht gratis),
  1 Pip +1,0/+1,1, 3+ Pips −0,6/−2,5.
- Länder: K2 Ø 54,9 (Chulane) / 59,4 (TAM); mit Enters-tapped-Text
  50,0 / 53,5 vs. ohne 58,9 / 67,7. Der Tempo-Unterschied wird also
  bewertet, aber auf derselben Skala wie Zauberkosten und ohne
  eigene Anker — und Fixing-Qualität steht schon in K1
  (Doppelzählungs-Risiko).
- Halo-Check: K1↔K2 roh −0,11/−0,03, aber CMC-bereinigt
  +0,28/+0,31. Innerhalb gleicher CMC bekommen stärkere Karten
  tendenziell auch bessere K2 — teils berechtigt (Rabatte, Flash),
  teils Effekt-Qualität, die in K1 gehört.
- Notes-Qualität: Median-Länge 10 (TAM) / 12 Zeichen (Chulane);
  bei Chulane sind die häufigsten K2-Notes „fair“ (503),
  „Kosten/Tempo bewertet“ (288), „solide“ (273),
  „Kosten/Tempo: solide“ (242) — Anker-Wörter statt Kostenfakten.
  Damit ist nachträglich nicht prüfbar, *welche* Kosten (Aktivierung?
  Farbe? Modus?) in K2 eingingen.
- Extrem-Residuen zeigen die legitimen Ausnahmen von der CMC-Skala:
  oben Force of Will, Fierce Guardianship, Blasphemous Act,
  Modal-DFC mit Land-Rückseite (Flower // Flourish CMC 7, K2 75 —
  gedruckte CMC ist hier irreführend); unten Goldmeadow Stalwart
  (CMC 1, K2 30), Colossus Hammer (Equip 8), Dino DNA / Thassa's Ire
  (teure Aktivierung), Eldritch Immunity / Null Elemental Blast
  ({C}-Restriktion), Suspend/Level-Karten. Die Rater *tun* das
  Richtige — die Rubrik sagt es nur nirgends.

## 4. K2-Rubrik-Vorschlag (Anker + Regeln)

**Definition (neu, explizit):** K2 = effektive Gesamtkosten bis zum
ersten relevanten Effekt plus Wiederholungskosten, im erwarteten
Spielzustand (nicht Best Case), inkl. Farb-Schwierigkeit relativ zum
Deck, Timing-Restriktion und Moduswahl. Nicht in K2: Effektqualität
(K1), Deckplan-Fit (K3), Floor ohne Commander (K4). Jede Kostenart
wird genau einmal gezählt; steht sie in K2, wird sie in K1/K3/K4
nicht noch einmal bestraft.

**Anker (an der empirischen CMC-Skala kalibriert, §3):**

| K2 | Kostenprofil (erwarteter Zustand) | Illustration aus Bestand (aktuelles K2) |
|---|---|---|
| 100 | Effektiv 0 Mana, keine Ressourcenabgabe, keine Bedingung | — (bewusst fast leer; Mox Opal TAM 95) |
| 85 | Effektiv 0–1 Mana mit meist erfüllter Bedingung (frei mit Commander) oder 1 Mana Instant/Flash ohne Setup/Zusatzkosten | Fierce Guardianship 85/90, Ocelot Pride 85 |
| 70 | 2 Mana fair (Instant/Flash oder starker Sorcery-Speed), 1 Mana mit Bedingung/Sorcery, 3 Mana mit verlässlichem Rabatt auf 2 | CMC-2-Median Chulane 65/TAM 70 |
| 55 | 3–4 Mana normal; oder 2 Mana + nennenswerte Aktivierung/Zusatzkosten; getapptes Fixing mit Upside | CMC-3/4-Median |
| 40 | 5–6 Mana; oder Gesamtinvestition bis Erst-Effekt ≥ 7 (Equip/Level/Aktivierung); 3+ Farbpips im 3+-Farben-Deck; Suspend/Verzögerung | CMC-6-Median 40; Colossus Hammer 35 |
| 25 | 7+ Mana ohne verlässlichen Rabatt; Gesamtinvestition ≥ 9; restriktives Mana ({C}/{S}/4 Pips) bei mittleren Kosten | CMC-≥8-Median ~30; Goldmeadow Stalwart 30 |
| 10 | Praktisch unspielbar teuer / prohibitive Zusatzkosten | Restore Balance Chulane 30 ist eher 25–30 als 10 — 10 bleibt Reserve |

Zwischenwerte 45/50/60/65/75/80/90/95 bleiben erlaubt, sind aber
als „zwischen Anker X und Y, weil …“ in der Note zu begründen
(Kostenfakt, kein Anker-Wort).

**Modifikator-Checkliste** (Größenordnung aus §3, gedeckelt,
nicht mechanisch addieren): Aktivierung ≥ 3 Mana bis Erst-Effekt
−5…−10; Equip/Level/Class-Gesamtinvestition −5…−15;
Additional Cost (Sacrifice/Discard/Exile) −5, wenn echte
Ressource, 0 wenn das Deck sie ohnehin abwirft (Begründung!);
Flash/Instant-Timing +0…+5 nur bei reaktivem Effekt;
Rabatt/Free-Cast nur, wenn Bedingung im erwarteten Spielzustand
meist erfüllt ist, sonst halber Kredit; Pitch (Karte abwerfen)
deckelt K2 bei 80; Farbpips: 3+ Pips oder {C}/{S} −5,
Hybrid/Phyrexian +0…+5; Pay-Life statt Mana +0…+5.
Commander-Rabatte (Tam: Walker −{1} generisch; frei-mit-Commander)
zählen in K2, der Plan-Nutzen selbst in K3 — nicht beides voll.

**Sonderfälle explizit regeln:** Modal-DFC/Split/Adventure: K2 für
den erwarteten Modus, Modus in der Note nennen (gedruckte CMC
ignorieren); X-Kosten: K2 bei der X-Größe, ab der der Effekt
relevant ist, X in der Note; Kicker/Spree/Overload: Basismodus,
Upgrade nur wenn meist bezahlt; Länder eigene Teilskala
(ungetappt Fetch/Shock 80–90, ungetappt bedingt 70–75, getappt
Dual 45–55, getappt Mono 40–45, Utility getappt darunter) und
Fixing-Qualität nur in K1, Tempo/Leben/Fetch-Kosten nur in K2.

**Unterrollen einführen, ohne Baselines zu brechen:** neues Feld
`subrole` (nur wenn `primary_role = other`, Werte aus §2) plus
`flags[]`; `primary_role` und damit `p_role`/Deck-Fit bleiben
unverändert, bis eine Neuberechnung der Evidenz-Baselines
ausdrücklich beschlossen ist. Kandidaten für spätere echte Rollen
(H Ø und Plan-Nähe): `token_amplifier`, `counter_amplifier`,
`copy_clone` — erst mit eigener Kohorte und neuem `p_role`.
`residual_noncreature` ist eine manuelle Review-Queue (38+8 Karten),
keine Rolle.

## 5. Validierung vor jeder Scoreänderung (kein Beleg = keine Änderung)

1. **Pilot, stratifiziert:** ~120 Karten/Deck (CMC × Rolle ×
   `other`-Unterrolle, inkl. Länder, Modal-DFC, X, Equip/Level),
   blind, alte vs. neue K2-Anker, mind. 2 unabhängige Rater.
   Vorregistrierte Gates: ICC(K2) neu ≥ alt; mittlere |ΔK2| und
   Anteil |ΔK2| ≥ 15 berichten; CMC-Monotonie erhalten;
   Feature-Residuen (§3) nicht größer als Bestand;
   CMC-bereinigte K1↔K2-Korrelation sinkt (Halo-Check).
2. **Audit-Queue aus Bestand** (nur Prüfung, keine Auto-Korrektur):
   |K2-Residuum| ≥ 20 ggü. CMC-Bucket; geteilte Karten mit
   |ΔK2| ≥ 20 (29 Karten, z. B. Bloodstained Mire 75 vs. 10,
   Gaea's Cradle 50 vs. 85 — Kontext oder Fehler?);
   `other` mit H ≥ 55 (125 Chulane / 31 TAM) auf Unterrolle +
   Sekundärrolle prüfen; `residual_noncreature` manuell.
3. **Notes-Pflicht:** K2-Note muss Kostenfakt enthalten
   (effektives Mana / Aktivierung / Modus / Pip-Problem);
   reine Anker-Wörter („fair“, „Kosten/Tempo bewertet“) im
   Validator ablehnen.
4. Erst wenn der Pilot die Gates besteht: K2-Neubewertung als
   eigene Version mit neuem `model_id`, H neu rechnen,
   Deck-Fit-Baselines (`p_role`) neu ableiten und Δ-Verteilung
   gegen Bestand berichten. Bis dahin bleibt jeder Score wie er ist.

## Anhang: Klassifikator-Priorität (Unterrollen, §2)

`alt_wincon_mill_poison` (mill/poison/infect/toxic/win-lose) →
`extra_turn_combat` → `stax_tax_symmetrical` → `copy_clone` →
`cost_reduction_cheat` (cost less/affinity/put from hand/free) →
`token_amplifier` (twice/three times/additional token) →
`counter_amplifier` (additional/double +1/+1, proliferate) →
`anthem_team_keyword` → `token_maker_board` (create token) →
`lifegain_engine_payoff` → `tribal_lord_payoff` →
`graveyard_hate_payoff` → `subgame_energy_monarch` →
`equipment_aura_pump` (Typ) → `counter_payoff_growth` (+1/+1) →
`combat_trick_evasion_tap` → `narrow_enabler_typechange` →
`tribal_body_payoff` (Subtyp im Oracle-Text) →
`body_only_or_keyword` (Kreatur) → `residual_noncreature`.
Regexe auf Oracle-Text (alle Faces) + Typzeile; HOLD-Karten
ausgeschlossen. Bekannte Fehlgriffe: u. a. Sentinel Sliver
(anthem statt tribal), Masked Gorgon (tribal statt body).

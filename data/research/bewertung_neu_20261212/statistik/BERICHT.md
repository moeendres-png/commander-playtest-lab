# Statistik Neubewertung + Reliabilität/Validität/Objektivität — 2026-12-12

Selbst nachgerechnet aus `bewertung-neu-2026-12-12/reports/*-neu-deckfit.jsonl`
(inkl. Bracket-Gewichte B2=0, B3=1, B4=2, B5=1,5). Rohzahlen: `stats.json`.

## Verteilungen

| Deck | RATED/HOLD | H Mittel/Median/SD | P10/P25/P75/P90 | Bänder S/A/B/C/D/F |
|---|---|---|---|---|
| TAM | 1.645/4 | 61,85 / 60 / 10,47 | 50/55/70/75 | 18/206/878/488/54/1 (1,1/12,5/53,4/29,7/3,3/0,1 %) |
| Chulane | 6.321/8 | 56,67 / 55 / 11,03 | 40/50/65/70 | 17/409/2.633/2.618/635/9 (0,3/6,5/41,7/41,4/10,0/0,1 %) |

- Verdichtung bestätigt: TAM 83,1 % in B+C, Chulane 83,1 % in B+C; S+F zusammen
  <1,2 %. Die Skala trennt in der Mitte (55–70 = 58 % TAM, 52 % Chulane)
  nur in 5er-Schritten — Slot-Entscheidungen dort brauchen Paarvergleiche,
  keine Scheinpräzision aus Δ <1.
- Komponenten: TAM K1 61,3/K2 58,3/K3 +8,9/K4 55,0; Chulane 54,8/55,6/+8,4/49,7.
  Korrelation mit H: K1 0,91/0,90, K4 0,81/0,86, K3 0,38/0,61, K2 0,49/0,29.
  K2 trägt bei Chulane fast nichts zur Streuung bei — Kosten werden entweder
  zu gleichförmig vergeben oder von K1/K4 absorbiert (Double-Counting-Verdacht
  umgekehrt: K2 unterdifferenziert).
- Rollen: TAM größte land/fixing 24,0 % (Ø62,0), walker_value 16,8 % (Ø64,0),
  loyalty_engine klein (71) aber Ø66,6 und höchstes Δ (0,150). `other` Ø47,4
  und finisher Ø55,5 sind die schwächsten Rollen — `other` ist ein
  Taxonomie-Resttopf (5,8 % TAM, 10,4 % Chulane Ø44,7), der die
  Rollenreferenz für U verzerrt.
- Chulane: landfall Ø65,5, creature_replay Ø63,0, ramp Ø62,9 oben;
  advantage größte Rolle 24,9 % Ø58,3. Rollenmittel spannen 20 Punkte —
  H ist rollenabhängig kalibriert, Vergleiche nur innerhalb Rolle sinnvoll.

## Δ und Bracket

| Deck | Δ≠0 | Ø Δ / Ø Δ≠0 | Max | >0,5 | Bandwechsel H→G |
|---|---|---|---|---|---|
| TAM | 119 (7,2 %) | 0,031 / 0,426 | 0,839 | 48 | 0 |
| Chulane | 1.145 (18,1 %) | 0,022 / 0,119 | 0,750 | 83 | 0 |

- Δ korreliert mit H (0,28 TAM, 0,34 Chulane): externe Evidenz verstärkt
  vor allem schon hoch Bewertete — Popularitätsverstärkung ist real, durch
  Kappe/Kontext aber auf <0,84 Punkte begrenzt; kein einziger Bandwechsel.
- Evidenzabdeckung: TAM nur 304/1.645 OK (18,5 %), 1.341 BLIND_ONLY;
  Chulane 6.104/6.321 OK (96,6 %). TAM-Δ ist damit weitgehend
  Blindurteil, Chulane-Δ fast flächendeckend — die beiden G sind nicht
  gleichartig zusammengesetzt, Anzeige muss Coverage zeigen.
- Bracket: U-Signale TAM B3 269/B4 265 OK, B5 285 vorhanden aber 0 OK
  (INSUFFICIENT_N, n=10 — Gewicht 1,5 wirkungslos, korrekt so);
  Chulane B3 5.337/B4 3.775/B5 213 OK. Q nur TAM B3 (34 OK), B4-Guides
  ausgeschlossen. P nirgends qualifiziert (Cast-vs-Library deskriptiv).
  B4-Gewicht 2 wirkt also fast nur über Chulane-U und TAM-U;
  B5-Wirkung ist klein (213 Signale, Shrinkage/Kontext dämpfen).
- Asymmetrie bleibt: Δ nie negativ. G ist ein Bonus-System, kein
  symmetrischer Gesamtscore — ehrlich so benennen, bis negative Evidenz
  (Matched-Winrate, explizite Ablehnung) qualifiziert vorliegt.

## Alt vs. Neu (Pseudo-Retest, gleiche Modellfamilie)

- TAM: r=0,818, MAE 4,61, Mittel-Differenz −0,22, |ΔH|≥15 bei 75/1.645 (4,6 %),
  ≥10 bei 324 (19,7 %), identisch 544 (33 %). Rollenübereinstimmung 92,3 %.
- Chulane: r=0,855, MAE 4,20, +0,25, ≥15 bei 171/6.321 (2,7 %), ≥10 bei
  1.056 (16,7 %), identisch 2.286 (36 %). Rollen 86,9 %.
- Einordnung: Das ist KEIN unabhängiger Retest (gleiche Familie, ähnliche
  Prompts), aber eine obere Schranke der Stabilität. MAE ~4,5 bei
  Rauschgate 10 heißt: Einzelwerte ±5 sind Rauschen, erst ≥10 ist Signal.
  Kontextüberlappung TAM↔Chulane (811 Karten): mittlere Differenz 0,28,
  SD 10,97, gleiches Band nur 53,5 % — Kontextbindung wirkt, ist aber
  nicht von Rater-Rauschen trennbar ohne Pilot.

## Reliabilität verbessern

1. Pilot stratifiziert statt zufällig: 120 Karten/Deck (statt 48),
   geschichtet nach Rolle × Band × Tisch-Sensitivität, `other`/finisher
   überrepräsentiert (dort ist die Streuung/Verdichtung am größten).
2. 3 Modellfamilien (intra-family, independent family, external session) × 120, blind, gemischte
   Reihenfolge, keine Altwerte; Gates unverändert (ICC(2,1)≥0,80,
   Median-|Δ|≤10, ≥15-Anteil ≤20 %), zusätzlich ICC-KI, Krippendorff-α
   für K1–K4, Weighted-κ für Bänder, Bland-Altman je Familie.
3. Retest nach 24–72 h, neu gemischt, 60 Karten/Deck Teilmenge;
   Gate Median-|Δ|≤5. Ankerkarten (10 fixierte Referenzkarten je Rolle)
   in jeder Welle zur Drift-Kontrolle.
4. K2 schärfen: Kostenrubrik mit echten Ankern (MV, Farbintensität,
   Aktivierung, Setup) und Negativbeispielen; Ziel Korrelation K2–H
   steigt durch Differenzierung, nicht durch Gewichtserhöhung.
5. Rollentaxonomie einfrieren, `other` auf <3 % drücken (Unterrollen
   definieren), Rollenvergabe selbst als Reliabilitätsmaß berichten.

## Validität verbessern

1. Human-Holdout: 60 Paarvergleiche/Deck (gleiche Rolle, H-Abstand 5/10/15),
   owner + ggf. zweiter Mensch blind; prüft, ob H und G die
   Paarentscheidungen besser treffen als H allein — sonst Δ nicht erhöhen.
2. Kriteriumsvalidität ohne Zirkularität: Gewichte/Kappe NICHT an EDHREC
   tunen und dann EDHREC-Übereinstimmung als Beweis nutzen. Holdout
   zeitlich trennen (spätere Snapshots), Leave-one-source-out berichten.
3. Matched-Winrate beschaffen (Playgroup, ≥200/Arm, Pilotkonzentration
   ≤15 % bekannt) — erst dann P>0 und Δ symmetrisch; bis dahin G als
   „Blind + Nutzungsbonus“ labeln.
4. Bracket-Gewichte sensitivieren: B4 1,5/2/2,5, B5 1/1,5/2, B3-only als
   Kontrolle; Top-100-Stabilität und Paar-Umkehrungen berichten, Gewichte
   vor Validierung einfrieren, nicht nach Rang-Gefühl ändern.
5. Tischgröße: 4P/6P/8P getrennte Referenzwerte im Pilot mitbewerten,
   statt 4P-Evidenz per Kontextfaktor auf 8P zu übertragen.
6. Semantik-Audit: stratifizierte Stichprobe 200 Karten, Regel-Claims
   gegen Oracle prüfen; HOLD-Quote und Fehlerklassen berichten.

## Objektivität verbessern

1. Preregistration: Modell, Rubrik, Taxonomie, Gates, Pilot-Sampling,
   Auswertungscode und Schwellen vor dem Pilot hashen/einfrieren.
2. Blind-Inputs weiter ohne Usage/Preis/Besitz/Guide; Provenienz je
   Signal (source/family/lineage, Zähler/Nenner, Snapshot-Datum).
3. Deterministischer Validator + Manifest-Hashes für jede Welle;
   Rohoutputs unverändert archivieren, Korrekturen nur als neue Version.
4. Fehlende Evidenz = null/BLIND_ONLY anzeigen, Coverage je Karte;
   unbekannt nie 0, Simulation/Preis/Besitz nie Eingabe.
5. Entscheidungsvorlage an Owner erst nach Pilot: Kappe ±4 bestätigen
   oder ändern, Bracket-Gewichte bestätigen, Produktion nur mit
   Gates + Owner-Go.

## Plan (Reihenfolge)

1. Taxonomie/K2-Rubrik/Anker einfrieren, Pilot-Sampling 120+60 ziehen (Draw-Receipts).
2. Pilot 3 Familien blind, Auswertung gegen Gates, Fehlerklassen fixen.
3. Retest 24–72 h, Human-Paar-Holdout parallel.
4. Matched-Winrate-Daten beschaffen/qualifizieren, P erst dann aktivieren.
5. Sensitivität Bracket/Kappe/Kontext, Entscheidungsvorlage, dann erst
   ggf. Voll-Lauf V4 und Produktionsfrage.

Gates weiter NOT PASSED, Kalibrierung NOT_ESTABLISHED, Produktion BLOCKED.

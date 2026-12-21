# Unabhängige Zweitmeinung zu 48 Nichtland-Karten (2026-12-22)

**Status: INFORMELL, nicht qualifizierend.** Die prospektive L3-Qualifikation bleibt `NOT_RUN`. Dieser Bericht
gibt keine Bewertung frei und ändert keine Daten. Refs #2108, #2467.

## Ergebnis

Alle vier Panels verfehlen die Schwellen. Die Reihenfolge der Karten stimmt gut überein (Spearman 0,83,
Pearson 0,85), das Niveau nicht: Rater B liegt im Mittel 8,6 Punkte unter der Erstlesung (29,3 gegen 37,9).

| Panel | n | Abstand ≤10 (Soll ≥10) | Abstand ≥20 (Soll ≤2) | Erstlesung höher | B höher (Soll je Seite ≤8) | Mittel B − Erstlesung | Richtung gleich |
|---|---|---|---|---|---|---|---|
| chulane_p1 | 12 | 8 | 2 | 8 | 2 | −5,8 | 9 |
| chulane_p2 | 12 | 8 | 0 | 8 | 1 | −7,9 | 7 |
| tam_p1 | 12 | 8 | 3 | 11 | 1 | −10,8 | 8 |
| tam_p2 | 12 | 6 | 1 | 11 | 1 | −10,0 | 10 |
| gesamt | 48 | 30 | 6 | 38 | 5 | −8,6 | 34 |

Welche Seite das richtige Niveau trifft, lässt sich mit zwei Ratern nicht entscheiden. Nachträglich und nur
explorativ: Mit +10 auf Rater B lägen 41 von 48 innerhalb von 10 Punkten, 3 blieben bei 20 oder mehr.

## Verfahren

- Karten: 24 je Commander, 8 je Stratum, vor beiden Bewertungen ausgewählt. Alle 48 sind Karten, die der Owner
  nicht besitzt; das Ergebnis gilt nicht ohne Weiteres für Besitzkarten oder Länder.
- Erstlesung: Lückenlauf vom 2026-12-20/21 (48/48 aus den Rückgabedateien; in
  `data/research/cpl_2108_ratings_20261220/` sind diese 48 nicht enthalten).
- Rater B: externe Modellfamilie, bekam nur Kartentexte, Rubrik und Aliase. Rückgabe 48/48, Format gültig.
- Schwellen unverändert aus `scripts/analysis/qualification_kit_2108.py` (`_adjudicate_nonland_panels`).

## Grenzen

- Kein formaler Lauf: Paket B wurde vor einem versiegelten Versandbeleg herausgegeben, und die Reservierung der
  48 Fälle wurde durch den Lückenlauf verletzt. Das wird nicht nachträglich bescheinigt.
- Die Einstellungen der Umgebung von Rater B (neuer Chat, kein Gedächtnis, kein Web) sind nicht belegt.
- Die Zahlenfelder von Rater B wurden aus einer Chat-Nachricht übertragen; ein Hash der Originaldatei fehlt.
- Der Rubriktext beider Rater ist inhaltlich gleich, aber nicht wortgleich.

## Einzelwerte (`h_base`)

| Commander | Panel | Karte | Erstlesung | Rater B | Differenz | Richtung Erstlesung | Richtung B |
|---|---|---|---|---|---|---|---|
| chulane | 1 | Braidwood Sextant | 30 | 20 | -10 | neutral | neutral |
| chulane | 1 | Curator of Destinies | 65 | 65 | +0 | neutral | positive |
| chulane | 1 | Delaying Shield | 25 | 35 | +10 | conditional | conditional |
| chulane | 1 | Frostveil Ambush | 40 | 20 | -20 | negative | negative |
| chulane | 1 | Giant Koi | 35 | 30 | -5 | neutral | neutral |
| chulane | 1 | Guardian Sunmare | 60 | 75 | +15 | negative | negative |
| chulane | 1 | Hunted Lammasu | 30 | 25 | -5 | negative | positive |
| chulane | 1 | Mammoth Spider | 25 | 10 | -15 | neutral | neutral |
| chulane | 1 | Mangara's Blessing | 15 | 10 | -5 | neutral | neutral |
| chulane | 1 | Murasa Behemoth | 45 | 20 | -25 | neutral | negative |
| chulane | 1 | Simic Keyrune | 45 | 45 | +0 | neutral | neutral |
| chulane | 1 | Skarrg Goliath | 35 | 25 | -10 | negative | negative |
| chulane | 2 | Aerial Boost | 25 | 25 | +0 | neutral | negative |
| chulane | 2 | Foxfire | 35 | 25 | -10 | negative | negative |
| chulane | 2 | Frodo, Determined Hero | 35 | 25 | -10 | neutral | neutral |
| chulane | 2 | Go Forth | 40 | 45 | +5 | neutral | neutral |
| chulane | 2 | Hatching Plans | 35 | 20 | -15 | neutral | neutral |
| chulane | 2 | Karfell Harbinger | 35 | 35 | +0 | neutral | neutral |
| chulane | 2 | Living Terrain | 25 | 10 | -15 | neutral | negative |
| chulane | 2 | Powerstone Engineer | 45 | 30 | -15 | neutral | neutral |
| chulane | 2 | Scrabbling Claws | 45 | 45 | +0 | positive | negative |
| chulane | 2 | Solitary Hunter // One of the Pack | 25 | 10 | -15 | conditional | negative |
| chulane | 2 | Song of Eärendil | 65 | 55 | -10 | conditional | neutral |
| chulane | 2 | Stand Up for Yourself | 45 | 35 | -10 | negative | negative |
| tam | 1 | Culmination of Studies | 65 | 50 | -15 | conditional | positive |
| tam | 1 | Flitting Guerrilla | 35 | 15 | -20 | conditional | neutral |
| tam | 1 | Giant Ambush Beetle | 35 | 15 | -20 | negative | negative |
| tam | 1 | Huatli, Poet of Unity // Roar of the Fifth People | 60 | 50 | -10 | neutral | neutral |
| tam | 1 | Mine Raider | 40 | 15 | -25 | neutral | neutral |
| tam | 1 | Peak Eruption | 20 | 15 | -5 | negative | negative |
| tam | 1 | Queen's Bay Soldier | 15 | 5 | -10 | neutral | neutral |
| tam | 1 | Stray from History | 40 | 30 | -10 | negative | negative |
| tam | 1 | Sunshot Militia | 35 | 25 | -10 | positive | positive |
| tam | 1 | Super-Skrull | 65 | 60 | -5 | neutral | positive |
| tam | 1 | Tomik, Izzet Sparkmage | 40 | 35 | -5 | conditional | positive |
| tam | 1 | Visions of Phyrexia | 50 | 55 | +5 | neutral | neutral |
| tam | 2 | Ecstatic Electromancer | 45 | 40 | -5 | neutral | neutral |
| tam | 2 | Feast of the Victorious Dead | 55 | 35 | -20 | conditional | positive |
| tam | 2 | Fire Nation Attacks | 35 | 25 | -10 | neutral | neutral |
| tam | 2 | Firefiend Elemental | 25 | 10 | -15 | negative | negative |
| tam | 2 | Grave Scrabbler | 30 | 15 | -15 | neutral | neutral |
| tam | 2 | Grinning Ignus | 30 | 40 | +10 | neutral | neutral |
| tam | 2 | Kain, Traitorous Dragoon | 55 | 40 | -15 | conditional | conditional |
| tam | 2 | Pyric Salamander | 10 | 5 | -5 | neutral | neutral |
| tam | 2 | Relic Retriever | 40 | 35 | -5 | conditional | positive |
| tam | 2 | Ridged Kusite | 20 | 5 | -15 | neutral | neutral |
| tam | 2 | Shake the Foundations | 45 | 35 | -10 | positive | positive |
| tam | 2 | Specter's Wail | 25 | 10 | -15 | negative | negative |

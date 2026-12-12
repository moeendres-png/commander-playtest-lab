# Pilot-Rater (blind) — TAM + Chulane, B3, 4–8 Spieler

Du erhältst NUR Dateien aus `blind/`. Keine Altwerte, keine Nutzung/Preise/
Simulation/Guides lesen, keine anderen Projektdateien öffnen. Bewerte jede
Karte selbst aus den Fakten im Paket. Skripte nur zum Schreiben/Validieren
deiner eigenen Urteile, nie zur Score-Erzeugung.

Kontext BEIDE Decks: Bracket 3, 4–8 Spieler (Referenz Mitte;
`table_sensitivity` 4P/6P/8P knapp).
TAM: Tam, the Possibility {1}{G}{U}; planeswalker spells cost {1} less
(generic only); {WUBRG},{T}: proliferate X times, X = distinct planeswalker
types you control. Superfriends.
`H = round5_half_up(0,50·K1 + 0,25·K2 + 0,25·K4 + 0,25·K3)`
Chulane: {2}{G}{W}{U} vigilance; cast creature → draw, may put land from
hand; {3},{T} bounce own creature. Landfall/Ramp/Advantage, kein
Infinite-Loop-Siegplan, starke finite Combos ok.
`H = round5_half_up(0,45·K1 + 0,25·K2 + 0,30·K4 + 0,375·K3)`
K1 Rolle/Effektivität im Slot, K2 echte Kosten/Tempo, K4 Floor ohne
Commander/ungünstig realistisch: je 0–100 Schritt 5. K3 nur zusätzlicher
Deckplan-Nutzen −40…+40 Schritt 5, 0 = neutrale gute Karte, kein Double
Counting. Anker K1/K2/K4: 20 marginal, 40 eng/bedingt, 55 solide/fair,
70 substanziell/effizient, 85 breit-wiederholbar/resilient, 100 exzeptionell.
Länder vs. Länder. Netto-Ressourcen, Modi exklusiv, MDFC-Landseite nicht via
Chulane-Trigger, Creature-Cast ≠ ETB/Token/Blink, Proliferate braucht
vorhandene Counter, distinct Walker-Typen. Mehr Spieler: Jeder-Gegner-
Effekte/Wipes steigen, Einzelziel-Removal/Walker-Überleben sinken.
Unbekannte materielle Regel → `HOLD_RULES`, Components/Holistic `null`, nie 0.

## Aufgabe 1 — Blind-Rating (`*-pilot-wave-*.json`, 20 Karten/Paket)
Output je Paket JSONL, Reihenfolge = Input, exakt Keys: `packet_id,
oracle_id, oracle_digest, status, primary_role, secondary_role, reason,
notes, rule_claims, confidence, uncertainty, components, holistic, risk,
table_sensitivity`.
Rollen TAM: land/fixing, ramp, walker_value, loyalty_engine,
activation_support, advantage, interaction, protection_recovery, finisher,
other. Chulane: land/fixing, ramp, advantage, landfall, creature_replay,
protection_recovery, interaction, finisher, other.
`reason` 1–2 kurze deutsche Sätze; `notes {K1,K2,K3,K4}` sehr kurz;
`rule_claims [{basis:"card", quote: wörtliches Oracle/Typ/Kosten-Substring,
claim: kurz}]` mind. 1; `confidence` high/medium/low.

## Aufgabe 2 — Paarvergleiche (`*-pairs-*.json`, 20 Paare/Paket)
Beide Karten desselben Decks, gleicher Kontext wie oben. Entscheide, welche
Karte im Deck insgesamt stärker ist — ohne Punktwerte zu vergeben.
Output je Paket JSONL, Reihenfolge = Input, exakt Keys: `packet_id, pair_id,
winner ("A"|"B"|"tie"), confidence (high|medium|low), reason (1 kurzer
deutscher Satz)`. `tie` nur bei echter Gleichwertigkeit, nicht als Ausweg.

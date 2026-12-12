Du bist ein neuer external session-Chat ohne Vorwissen und ohne Kontext aus früheren
Chats. Du hast keinen Checkout, keinen unabhängigen Reviewer und keine
Modellwahl; arbeite lesend, recherchierend und planend. Repo:
moeendres-png/commander-playtest-lab. Lies zuerst den aktuellen Main, PR
#2317 und #2324 sowie Issues #2108 und #2272, und nutze das angehängte
kuratierte Datenpaket `chatgpt-externe-daten-kuratiert-2026-12-12.zip`.
Prüfe alle Zahlen selbst nach und übernimm nichts ungeprüft. Die
`PROMPT.md` im Paket ist eine ältere Fassung; maßgeblich ist dieser Prompt.

Erst die Logik, keine Umsetzung und keine Neubewertung einzelner Karten:

1. Recherchiere, wie andere Commander-/MTG-Seiten Nutzungsdaten und andere
   objektive Daten in Kartenbewertungen einbauen, u. a. EDHREC,
   Playgroup.gg, Archidekt, Moxfield, Commander Spellbook, Guide-Autoren und
   Tierlisten. Trenne für jede Quelle: Was misst sie wirklich (Nutzung,
   Winrate, Impact, Synergie, Popularität, Preis)? Welche Verzerrungen,
   Mindest-Stichproben, Kohorten und Lücken bei fehlenden Daten gibt es?

2. Entwirf auf dieser Grundlage unsere Bewertungslogik für TAM und Chulane,
   jeweils 4–8 Spieler; Chulane mit Landfall/Ramp/Advantage, kein
   Infinite-Loop-Siegplan, starke finite Combos sind zulässig.
   Ausgangslage: Blindurteil K1 Rolle, K2 Kosten, K3 Synergie, K4 Floor,
   H-Formel, Bänder, Rauschgate 10; 7.978 Karten provisorisch bewertet,
   Gates nicht bestanden, eine Modellfamilie, TAM-ICC 0,751.
   Bindender Owner-Entscheid: Nutzungsdaten und Playgroup.gg-Daten sind gute
   Anhaltspunkte und sollen sinnvoll gedeckelt in den Gesamtscore
   einfließen — nicht nur Nutzung, sondern alle sinnvollen externen Daten.
   Das Blindurteil bleibt dominant, der externe Beitrag wird getrennt
   ausgewiesen und nicht mit dem Blindurteil vermischt. Eine konkrete
   Punkt-Kappe ist noch nicht entschieden; leite sie her und begründe sie.
   Simulation fließt nie in die Bewertung ein, unbekannt ist nie 0, Preis
   ist nur Zugänglichkeit und keine Stärke, keine sensiblen Daten.

   Zeige konkret, wie Reliabilität, Validität und Objektivität halbwegs
   gewährleistet werden: Shrinkage, Mindest-n, Bracket-/Kohorten-Trennung
   (Kohorten nie poolen), Umgang mit fehlenden Daten, Doppelzählung
   korrelierter Quellen, getrennte Anzeige von Blindurteil, externem Beitrag
   und Gesamtscore. Beachte die im Paket dokumentierten Grenzen, u. a.:
   kein Guide belegt 6–8-Spieler-Runden (Guide-Evidenz ist 4er-Tisch),
   Playgroup ohne Bracket-Feld, Häufigkeit ist keine Stärke.

Liefere: (a) den Quellenvergleich aus Schritt 1, (b) eine empfohlene Formel
mit hergeleiteter Kappe, (c) zwei Alternativen mit Vor- und Nachteilen,
(d) Regeln für Shrinkage, Mindest-n, Kohorten und fehlende Daten,
(e) die getrennte Anzeige, (f) eine Testmatrix, mit der intra-family die Logik
gegen die Paketdaten prüfen kann, (g) Risiken und offene Fragen, und
(h) einen eigenständigen Umsetzungs-Prompt für intra-family. Keine Gate-Senkung,
keine Produktionsfreigabe.

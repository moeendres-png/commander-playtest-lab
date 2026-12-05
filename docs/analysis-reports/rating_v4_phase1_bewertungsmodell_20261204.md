# Kartenverständnis H, Bewertung v4: eigenes Bewertungsmodell (Phase 1, vor jeder Neubewertung, 2026-12-04)

- **Stand:** vor dem Plan v4 und vor jedem v4-Lauf geschrieben und committet (Refs #2108). Es stützt sich auf Magic-Regeln, Deckbau-Handwerk und die Fakten des Studios (Kartenblöcke), **nicht** auf Nutzungs-, Beliebtheits- oder Preisdaten und nicht auf die Werte früherer Läufe.
- **Status:** Das Modell ist eine **Arbeitshypothese**. Es sagt, woran eine Karte im Chulane-Plan gemessen werden soll und wie sich das beobachtbar machen lässt. Ob es „richtig“ ist, ist nicht belegbar (kein Wahrheitsmaßstab). Belegbar ist nur, ob ein darauf gebautes Verfahren verlässlich und konsistent misst (Plan v4). Wo der Pilot das Modell widerlegt, wird der Guide geändert und die Änderung im Plan-Nachtrag begründet.
- **Sprache:** Kartennamen und Begriffe der Regeln englisch, wie im Guide.

## 1. Die Frage

Der Deckbau stellt für jeden Slot dieselbe Frage: **Welche der verfügbaren Karten macht das Deck hier am stärksten?** Eine Karte hat also keinen Wert „an sich“, sondern einen Wert **über dem besten Ersatz im selben Slot**, nach Abzug dessen, was sie das Deck zusätzlich kostet.

> Wert(Karte) = Beitrag(Karte) − Beitrag(bester Ersatz im Slot) − Deckkosten(Karte)

Daraus folgen drei Dinge, die jede Bewertung berücksichtigen muss:

1. **Funktion zuerst.** Ein Slot gehört einer Funktion (Mana, Karten, Interaktion, Brett, Motor, Land). Eine Karte ohne Funktion, die das Deck braucht, hat keinen Beitrag, egal wie stark ihre Werte auf dem Papier sind.
2. **Ersatz zählt.** Eine gute Karte mit mehreren gleich guten oder besseren Alternativen in G/W/U ist kaum mehr wert als die Alternative. Die Peer-Zahlen im Kartenblock (billiger, gleich, teurer in derselben Rolle) sind die beobachtbare Seite davon.
3. **Sättigung.** Das n-te Stück derselben Funktion bringt weniger als das erste. Ein getuntes 99-Karten-Deck hat feste Größenordnungen: 36 Länder und 63 andere Karten (Referenzliste, nur Zählwerte); je Funktion (Mana-Beschleunigung, Kartenvorteil, Interaktion, Sweeper, Top-End) eine kleine zweistellige oder einstellige Zahl von Slots. Die Zahlen je Funktion setze ich hier **nicht** aus allgemeinem Deckbau-Gefühl; der Guide v4 übernimmt sie als Zählwerte der Referenzliste (Skript im Guide-PR, ohne Kartennamen, damit keine Deckzugehörigkeit durchsickert). Wer eine Karte bewertet, soll wissen, wie voll ihr Slot typischerweise ist.

## 2. Funktion im Spielplan (Rolle)

Alles, was eine Karte im Deck tut, lässt sich einer oder mehreren Funktionen zuordnen:

| Funktion | Was zählt | typischer Fehler beim Bewerten |
|---|---|---|
| **Mana** (Ramp, Fixing, Land) | Tempo (Mana, das früh kommt, ist wertvoll; dasselbe Mana spät ist es kaum), Farben, Verlässlichkeit | Wert nach Namen („Signet“) statt nach Kosten und Farben |
| **Karten** (Draw, Selektion, Suche) | Netto-Karten, Zeitpunkt, Wiederholbarkeit | Einmal-Effekt wie Motor lesen |
| **Interaktion** (Removal, Counter, Schutz, Sweeper) | Wirkung auf **einen** oder **mehrere** Gegner, Tempo, Auswahl der Ziele | Reaktives pauschal abwerten; Sweeper ohne den eigenen Schaden lesen |
| **Brett** (Körper, Token, Finisher) | Druck oder Verteidigung **und** was die Karte beim Wirken, beim Betreten, beim Wiederholen tut | Werte (Stärke, Widerstandskraft) mit Funktion verwechseln |
| **Motor** (wiederholbarer Wert) | pro Zug, pro Land, pro Kreaturenzauber, ohne neue Karte | „einmal je Zug“ wie „je Auslöser“ lesen |
| **Gewinn** (Combo, Finisher) | Bracket 3: keine schnellen Kombos; Wert kommt von Ressourcen und Wiederholung, nicht vom Ende | Zwei-Karten-Kombo als Dauermotor |

## 3. Mana-Effizienz (E)

Effizienz heißt **Wirkung je Mana, je Karte und je Tempo, verglichen mit Karten derselben Funktion**, nicht Manawert allein. Wichtig sind:

- Die Kurve zählt anders je Funktion: Ramp ist vorn wertvoll, ein Finisher darf 6 oder 7 Mana kosten, wenn er das Spiel entscheidet. Ein Zauber über 6 Mana braucht im Vier-Spieler-Spiel eine Begründung, die ein 4-Mana-Zauber nicht braucht (Top-End-Budget, §1).
- Kartennachteil, Aufbau, Bedingungen und Rückzahlung (wie viel Mana kommt zurück) gehören in E; **Farbkosten** (Pips) und Sweeper-Anfälligkeit gehören in das Risiko (§5), damit nichts doppelt zählt.
- Der Vergleichsmaßstab ist die Peer-Gruppe im Kartenblock, nicht der Gesamtpool: 4 Mana für 2/2 ist schwach gegen Körper mit 4 Mana, nicht gegen Zauber.

## 4. Austauschbarkeit und Rohstärke gegen Synergie

- **Rohstärke** ist der Wert in einem durchschnittlichen G/W/U-Deck: das, was E, R und T messen. **Synergie** ist der Zusatzwert durch den Plan von Chulane (F). Beides getrennt zu halten ist wichtig, weil sich ihre Fehler unterscheiden: Rohstärke wird durch Namensbekanntheit verfälscht (Beliebtheit), Synergie durch großzügiges Lesen („Chulane kann es wiederholen“).
- **Synergie zählt nur, wenn** (a) der Auslöser **häufig** vorkommt (ein Teil, das einmal im Spiel passt, ist kein Motor), (b) das Zünden **billig und robust** ist, (c) keine billigere Quelle denselben Zweck erfüllt. **Toter Text ist kein Text:** Eine Fähigkeit, die Artefakte, Auren, einen Stamm oder einen Friedhof braucht, die das Deck nicht liefert, zählt nicht.
- **Ersatzgrad:** Hat eine Karte in der Peer-Gruppe viele gleich billige oder billigere Gegenstücke mit gleicher oder besserer Wirkung, ist ihr Wert über Ersatz klein, auch wenn die Karte „gut“ ist. Das verhindert die Neigung, jede brauchbare Karte hoch zu bewerten.

## 5. Risiko und Deckkosten (N)

Kosten, die eine Karte **mitbringt**, jenseits ihres Manawerts:

- **Sweeper-Anfälligkeit** des investierten Werts (ein 1-Mana-Körper verliert wenig, ein 6-Mana-Brett viel).
- **Symmetrie** (im Vier-Spieler-Spiel nützt ein symmetrischer Effekt drei Gegnern und einem selbst).
- **Selbstschaden** und Lebenszahlung, **Farbbelastung** (WW, UU, GG in einer Dreifarben-Manabasis; die Fakten geben die Wahrscheinlichkeit, rechtzeitig zu wirken), **Abhängigkeit** von Kreaturen auf dem Brett (Ausrüstung, Auren), ein **Game-Changer**-Platz (Bracket 3 erlaubt höchstens drei).
- **N bewertet nur Kosten.** Dass eine Karte nichts tut, ist **kein** Vorteil und senkt N nicht; N darf den Wert einer Karte nur **senken** (das war der Konstruktfehler von D in v2: eine wirkungslose Karte erhielt hohes „geringe Kosten“).

## 6. Der Chulane-Plan (F, K)

Beobachtbar aus dem Text des Kommandanten (Chulane, Teller of Tales, {2}{G}{W}{U}, 2/4, Vigilance): *Whenever you cast a creature spell, draw a card, then you may put a land card from your hand onto the battlefield. {3}, {T}: Return target creature you control to its owner's hand.*

1. **Auslöser beim Wirken.** Jeder Kreaturenzauber ist Kartenvorteil und ein möglicher Extra-Landeinsatz. Die Karten-Ziehung kommt **vor** dem Auflösen des Kreaturenzaubers: Die gerade gewirkte Kreatur sieht diese Karte nicht, ein von ihrem ETB geholtes Land kommt für **diesen** Auslöser zu spät. Wirkt die Kreatur nicht (Token, Blinzeln, Reanimation, „put onto the battlefield“), gibt es keinen Auslöser.
2. **Gebrauchte Kreaturen.** Billige Kreaturen sind billige Auslöser; Kreaturen mit eigenem, nützlichem ETB sind doppelt gut, weil Chulane sie für {3} zurückholt und neu wirken lässt (Auslöser **und** ETB). Der Rückhol-Kredit gehört der Kreatur mit dem **eigenen** ETB oder Wirk-Effekt, nicht jeder Kreatur („Chulane kann es wiederholen“ erhöht allein weder F noch K).
3. **Länder.** Zusätzliche Landeinsätze, Landfall, Bounce-Länder (ein Land kommt zurück auf die Hand und wird wieder ausgespielt): beide Richtungen des Plans.
4. **Nicht-Kreaturen lösen nichts aus.** Jede Nicht-Kreatur nimmt den Slot einer Karte, die den Auslöser hätte. Sie muss darum durch ihre **eigene** Funktion tragen (Removal, Mana, echter Kartenvorteil); dass sie „neutral“ ist (nicht negativ), ist die Untergrenze, nicht ein Bonus. Wirkt ein Einmal-Bounce oder Einmal-Blinzeln nur einmal, ist es ein Einmal-Effekt und keine Motor-Karte.
5. **Anti-Synergie:** Karten, die die eigenen Kreaturen zerstören oder verkleinern (0), und Karten, die wenige Kreaturen voraussetzen, passen nicht zum Plan.
6. **K (Motor)** misst Wiederholbarkeit ohne neue Karte: einmal je Zug ≠ je Land ≠ je Kreaturenzauber; ein Zähler „zweite Karte in einem Zug“ zahlt höchstens einmal je eigenem Zug, weil Chulane die Ziehung vor dem Wirken auslöst und der Ziehschritt Karte 1 ist.

## 7. Kontext: Tisch, Bracket, Tempo

- **Vier Spieler, drei Gegner:** Jeder Effekt „an einem Gegner“ ist ein Drittel der Bedrohung; „jeder Gegner“ und Brettwirkung skalieren (T). Politik und Reaktion wirken, Einzelziel-Tricks weniger.
- **Bracket 3:** höchstens drei Game Changer, kaum Massen-Land-Zerstörung, keine verketteten Extrazüge, keine schnellen Zwei-Karten-Kombos; Spiele dauern länger als in den schnellen Brackets (Annahme, nicht gemessen). Langsame Motoren sind also erlaubt, ein 7-Mana-Finisher aber nur in kleiner Zahl.
- **Reihenfolge der Kosten:** Früh gespielt zählt das Mana, spät gespielt zählt die Wirkung. Verlässlichkeit (R) fragt, **wie oft** die Karte gezogen nützlich ist (früh und spät), nicht wie stark sie im besten Fall ist.

## 8. Wie das Modell in den Guide kommt (Operationalisierung)

Die Kriterien bleiben E, F, T, R, K und das neue N (Plan v4). Jede Karte durchläuft dieselbe feste Prüfreihenfolge, damit der Spielraum der Rater kleiner wird:

1. **Was tut die Karte genau?** (Text, Rulings, Seiten)
2. **Welche Funktion erfüllt sie?** (Tabelle §2) Keine Funktion, die das Deck braucht ⇒ F ≤ 50 und kein Motor-Kredit.
3. **Löst sie Chulane aus, und wie oft?** (Kreaturenzauber? Eigenes ETB? einmalig oder wiederholbar? §6)
4. **Wie steht sie gegen ihre Peers?** (Peer-Block, Ersatzgrad §4)
5. **Was bringt sie mit?** (N, §5)
6. **Erst dann** E, F, T, R, K, N; die Ableitung von H geschieht durch eine feste Formel des Plans, nicht durch das Gefühl.

**Benannte Fehlermodi** (jeweils mit einer Gegenmaßnahme im Guide und einer messbaren Prüfung im Pilot; Plan v4 §5):

| Nr | Fehlermodus | Beobachtet in | Gegenmaßnahme |
|---|---|---|---|
| FM1 | Körper oder Finisher ohne Chulane-Funktion zu hoch | Audit A, 14 von 25 | Funktionstest §8 Schritt 2, Deckel auf F, kein Bonus für Werte |
| FM2 | Einmal-Bounce/-Blinzeln wie wiederholbarer Motor | Audit A, n = 10 | Einmal-Regel §6.4; textgleiche Karten müssen gleich bewertet werden (Paarprüfung) |
| FM3 | „zweite Karte“-Zähler als Per-Land-Motor | Audit A, n = 6 | Zählregel §6.6 mit Zitat-Pflicht |
| FM4 | Rückhol-Kredit für Kreaturen ohne eigenen ETB | Guide-Wortlaut „A card that returns …“ | §6.2: Kredit nur für eigenes ETB |
| FM5 | toter Text zählt | Audit A, Grenzbereich | §4: Abhängigkeiten, die das Deck nicht liefert, zählen nicht |
| FM6 | Beliebtheits- oder Namensheuristik („Staple“) | v2-Pilot kleine Stufe, 5 von 126 | Blindheitsregel, Stichwort-Scan, Funktion statt Namen |
| FM7 | gestauchte Spitze (kein Wert ≥ 95) | Audit A | Regel „ein Zögern zwischen zwei Nachbarstufen“, nicht pauschale Abwertung |
| FM8 | Anker kopieren statt vergleichen | v3-Bericht A1 (64 von 76 Zeilen) | Anker nur als Tabelle; alle Ankerkarten verdeckt bewertet |
| FM9 | Kriterien rückwärts an ein gewünschtes Gesamturteil anpassen | Gefahr bei sichtbarer Formel | Rater sieht die Formel nicht |
| FM10 | Häufung auf 25 / 50 / 75 | Audit A (K, T 44 bis 53 %) | Ausdrücklich Zwischenwerte; Schritt 5; Mittelfeld-Anker |

## 9. Zur Skala

Die alte H-Skala trug Bänder mit Beliebtheitssprache („played in most strong lists“, „nearly always played“). Das ist eine Nutzungs-Aussage und fällt weg. Die Skala v4 wird **funktional** beschrieben:

- **0** hilft dem Deck nicht oder schadet; **25** unter dem Ersatzniveau (wird in einem getunten Deck gestrichen); **50** auf Ersatzniveau (spielbar, ersetzbar); **75** klar über Ersatzniveau; **100** das Beste im Format für diesen Plan.
- Die **Mitte** der Skala (30 bis 65) ist die entscheidungsrelevante Zone (sie trennt „im Deck“ von „Ersatz“) und die unschärfste (§2.2 Bericht Bestand). Ihre Auflösung ist das Ziel der Mittelfeld-Anker und der festen Prüfreihenfolge.

## 10. Was dieses Modell nicht leistet

- Es sagt nicht, wie ein bestimmtes Deck am Tisch abschneidet (das ist Aufgabe der Partien und Simulationen, die **nie** in die Bewertung einfließen).
- Es kann Modellwissen über Beliebtheit nicht aus den Ratern entfernen. Es verlangt nur, dass **die Eingabe** frei davon ist und der Maßstab (Nutzung) erst nachträglich und eingefroren dient.
- Es ist auf Chulane, Bracket 3, vier Spieler geeicht. Für einen anderen Kommandanten oder ein anderes Bracket ist es neu zu fassen.

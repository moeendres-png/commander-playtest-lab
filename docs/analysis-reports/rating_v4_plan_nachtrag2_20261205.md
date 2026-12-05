# Rating v4: Plan-Nachtrag 2, Anpassungsrunde 1 (2026-12-05)

Refs #2108. Plan: `rating_v4_plan_20261204.md` §5 Nr. 3 („höchstens zwei Anpassungsrunden“), Nachträge 0 und 1.
Anlass: Pilot Stufe P-A nicht bestanden, Bericht `rating_v4_pilot_a_bericht_20261205.md` (PR #2116). Dieser
Nachtrag steht im Repo **vor** dem erneuten Bewerten; er ändert nur den Guide und die Werkzeuge, die eine zweite
Ziehung brauchen. Schwellen, Gewichte, Rater-Stufen, Chargenform und Ankersatz ändern sich **nicht**.

## 1. Was dieser Nachtrag ändert (Guide, `guide_v4_body_r1.md` → `GUIDE_v4_r1.md`)

Der erste Guide (`guide_v4_body.md`, `GUIDE_v4.md`) bleibt unverändert im Repo (er ist der Guide von Runde r0).
Der Guide der Runde r1 ist derselbe Text mit diesen Zusätzen; die Ankertabellen, der Deck-Kontext und die
Strike-Liste (leer) sind byte-gleich. Jeder Zusatz nennt das Muster der 89 ausgewerteten Pilotkarten, aus dem er
stammt. **Das sind Beobachtungen an einzelnen Karten**, kein Nachweis, dass die Regel wirkt; das zeigt erst
Runde 1.

| Zusatz | Inhalt | Muster in P-A (Panel A, B, C) |
|---|---|---|
| Regel 10 (Einordnen vor dem Werten) | Je Kriterium die nächsten Referenzstufen unter und über der Karte in der Tabelle suchen, dazwischen setzen, die nähere Referenzkarte in der Notiz nennen; 25/50/75 nur bei gleicher Leistung wie die Referenzkarte | Rater C legt 46 % seiner Werte auf 25, 50 oder 75 (A und B je 20 %), trotz Regel 7 und FM10; Anker-MAE von C 9,3 (A 4,3, B 4,6) |
| P1 Der Preis, den man zahlt | E und R nach den Kosten, die dieses Deck wirklich zahlt (Zusatzkosten, „oder“-Kosten; späte Kostensenkung ist Spätbonus) | Kinsbaile Aspirant (E: A 15, B 20, C 45) und Tolarian Terror (E: A 20, B 25, C 50) |
| P2 Körperlinie | Ein Körper ohne nutzbaren Text: E nach der Stellung in der Körperlinie des Kartenblocks, auf der Skala des Ankers für einen schlichten Körper (Median: E 25; darunter 5 bis 20; deutlich darüber mit den meisten Vergleichskarten kleiner: 30 bis 50, FM4 gilt; Spitze der Linie ohne größere Vergleichskarte: 50 bis 60; allein durch den Körper nie über 60; bei höherem gezahltem Preis (P1) der nächstniedrigere Bereich); F, K und N unberührt | Leatherback Baloth (alle 113 Vergleichskarten kleiner; E: A 40, B 65, C 75), Linden, the Steadfast Queen (E: A 35, B 60, C 50) |
| P3 Länder | Immer getappt: N 45 bis 55 für den getappten Eintritt allein (die Rückgabe eines Landes durch ein Rücklaufland liegt innerhalb des Bereichs; Farblosigkeit, gezahltes Leben oder weitere Kosten im Effekt kommen dazu, wie die N-Tabelle der Länder zeigt), E höchstens 35; bedingt ungetappt (zwei Basic Lands, Basic-Typ): N 10 bis 25, für Zweifarbenland dieser Farben E 65 bis 80, R 90 bis 100; Filterland: E höchstens 35, R höchstens 55, N 25 bis 50 | Sejiri Steppe und Azorius Guildgate (N: A 50, B 55/50, C 25); Canopy Vista (E: 75, 75, 40; R: 100, 95, 75); Skycloud Expanse (N: 55, 35, 20). Die Werte entsprechen den Ankern (Tranquil Cove N 50, Prairie Stream E 75, R 100, N 10, Sungrass Prairie E 25, R 50) |
| P4 T bei Wirkung nur auf sich | T 0, wenn nichts am Tisch spürbar ist; T 25, wenn nur eigene Mittel, Karten, Schutz oder Leben dazukommen; eigene Verstärkung der Kreaturen (Anthem): T 30 | Harrow (T: A 0, B 25, C 0) gegen die T-25-Anker Cultivate, Farseek, Elvish Mystic, Llanowar Elves; T ist das schwächste Kriterium schon zwischen A und B (Spearman 0,75) |
| P5 Symmetrie | Symmetrisch ist eine Wirkung, die jeden Spieler trifft, was man auch wählt; ein gezielter Zauber ist es nicht (N 0 bis 50 danach, wie viele eigene Permanents man zwangsläufig mit trifft) | Aether Gale (N: A 30, B 35, C 75) |
| FM11 | Fehlermodus „gedruckte Mindestkosten statt der gezahlten“ mit Gestalt und Bereich | wie P1 |

Der Guide nennt keine Karte außerhalb der Ankertabellen (Test), keinen Hinweis auf den Studienaufbau und keine
Beliebtheit. Die Zahlenbereiche der Zusätze widersprechen keinem Ankerwert und keinem Fehlermodus: P2 liegt auf der Skala des
Ankers „schlichter Körper“ (E 25) und innerhalb von FM4 (E 25 bis 50), P3 innerhalb der Anker der Länder (Test). Die Regel 10 sagt, dass die
Tabellen ohne Zeile für ein Kriterium (T und K der Länder) durch die Regeln ersetzt werden. **Die Gate-Fehlermodi
FM1 bis FM3 und ihre Grenzen sind unverändert.**

## 2. Was gleich bleibt

- Schwellen und Formeln: das Auswerteskript `rating_v4_eval.py` wird **nicht** geändert (SHA-256
  `5e102c532bf604f874d10673fb213267b9770da5d18f377064153d2a1db363a3`); die Auswertung von Runde 1 läuft durch
  den Wrapper `scripts/analysis/rating_v4_round_eval.py`, der nur die Pins des Rundenmanifests einsetzt.
- Rater-Stufen A, B, C, Instanz pro (Rater, Charge), 6 Chargen zu 19 Karten, 90 Nicht-Anker-Karten, dieselben
  10 verdeckten Anker (Ankerziehung `random.Random(20261128)`), Anweisung und Schema für die Rater, Verweis-Scan,
  Zugriffsprobe, Laufprotokoll-Regeln. Der Ankersatz bleibt (61 Anker, nichts gestrichen; kein zweiter Scan).
- Die Auswertung der ersten Runde (`pilot_a_run`) wird durch den Wrapper in Runde r0 byte-gleich reproduziert (Test).

## 3. Frische Ziehung (§5 Nr. 3)

- **Seed:** `int(sha[:8], 16)` der Merge-Commit-SHA **dieses** Nachtrags-PR. Der Freeze-PR von Runde 1 legt sie fest.
- **Ziehung:** `select_pilot_v4.py draw --seed S --exclude pilot/pilot_draw_v4.json`: dieselben Schichten und
  Quoten, aber ohne die 90 Nicht-Anker-Karten von P-A (ein Zwillingspaar mit einem ausgeschlossenen Mitglied entfällt
  als Ganzes). Ohne `--exclude` ist die Ausgabe byte-gleich der gefrorenen ersten Ziehung (Test).
- **Folge für die Schichten (aus den Klassenlisten, nicht aus Ergebnissen):** Die Klasse FM2 hat nur drei Karten, alle in
  P-A gezogen; die Klasse „Zwillinge“ hat fünf Paare, drei in P-A gezogen. In Runde 1 gibt es deshalb **0 Karten FM2 und
  2 Zwillingspaare**; die fehlenden 8 Plätze werden wie in §5 vorgesehen aus „schwer“ aufgefüllt (16 Karten statt 8).
  FM-Einheiten: 8 (FM1) + 4 (FM3) + 2 (Paare) = 14; erlaubte Verstöße nach der Regel „10 % der Einheiten, abgerundet“
  = 1. Der Fehlermodus FM2 wird in Runde 1 **nicht** geprüft. **Entscheidungsregel:** Das FM-Gate von Runde 1 gilt so, wie das Auswerteskript es meldet (14 Einheiten, erlaubt 1 Verstoß, kein Zwillingspaar über 15); das Skript zählt nur vorhandene Einheiten und kennzeichnet FM2 nicht. Deshalb gibt der Wrapper bei einem Manifest ohne FM2-Karte einen Hinweis aus, und der Bericht von Runde 1 muss „FM2 nicht geprüft“ schreiben; ein Bestehen der Runde gilt nicht als Nachweis für FM2. Belege für FM2: Pilot P-A, 3 Karten, 0 Verstöße (erster Guide, FM2-Regel unverändert); der Vollauf bewertet diese 3 Karten mit dem endgültigen Guide.
- Die 20 Kontrollkarten und alle anderen Schichten ziehen frisch; die alten Werte H_alt der neuen Karten sind aus
  `pooled.jsonl` bekannt (K1 unverändert).
- P-B (R1, Wiederholung derselben 90 Karten mit anderer Zusammensetzung, Seed S + 100) läuft nur bei bestandener Stufe P-A
  dieser Runde.

## 4. Werkzeug (nur Verwaltung, keine Regel)

- `build_guide_v4.py --round r1` rendert `GUIDE_v4_r1.md`; `rating_v4_inputs.py build --round r1` benutzt den Guide
  der Runde und schreibt `"runde": "r1"` ins Manifest (Runde r0: kein Schlüssel, Manifest-Bytes unverändert).
- `rating_v4_round_eval.py --round r1 …`: verweigert, wenn ein Manifest zu einer anderen Runde gehört oder keinen Pin
  hat; die Pins von Runde 1 (`ROUND_PINNED_MANIFEST_SHA256`) setzt der Freeze-PR der Runde, **vor** dem ersten Start.
- Tests: `tests/unit/test_rating_v4_rounds.py`.

## 5. Ablauf Runde 1 und Verfahren aus den Erfahrungen von P-A

1. Dieser PR (MATERIAL, Fresh-Context-Review) wird gemergt; daraus der Seed.
2. Freeze-PR: Ziehung, Manifeste für P-A und P-B (P-B bleibt ungenutzt, solange P-A nicht besteht), Pins, Freeze-Notiz.
3. Laufprotokoll **vor** dem ersten Start auf #2108 (Modell-IDs nur dort; Hashes von Manifesten, Guide, Eingaben, Anweisungen,
   Skripten; Pilot-Regel wie in P-A).
4. Zugriffsprobe: Start-Prompts **vor** dem Scharfstellen lesen, nach jeder Welle **sofort** `guard-check`, davor nichts Geschütztes lesen.
5. Ein Abbruch durch eine Ratenbegrenzung führt zu einer frischen Wiederholung der betroffenen Instanz (`frisch_wiederholt`),
   ungesehen archiviert; er steht in der Abweichungsliste.
6. In `a8_abweichungen` des Laufprotokolls stehen **nur** echte Abweichungen vom Verfahren; Grenzen der Umgebung (keine Transkripte, keine
   Modell-ID je Instanz, X nicht gelaufen) stehen im Kommentar, nicht in dieser Liste. Die Liste wird vor der Auswertung festgelegt.
7. Auswertung durch den Wrapper; Bericht; Entscheidung nach §5.

## 6. Zählung und Folgen

- Dies ist **Anpassungsrunde 1 von höchstens 2**. Besteht Runde 1 nicht, ist eine weitere Runde (Nachtrag 3, wieder nur
  Guide, frische Ziehung ohne alle früheren Pilotkarten) möglich. Besteht auch sie nicht, gilt der Bericht „nicht erfüllt“,
  es gibt keinen Vollauf, v2.1 bleibt, und das weitere Vorgehen entscheidet der Owner (Plan §5).
- Eine Anpassungsrunde ist keine unabhängige zweite Chance (dieselben Rater, derselbe Versatz); eine Gesamtrate wird nicht angegeben.
- Zusatzrisiko, offen genannt: P2 hebt E für große Körper ohne Text an. Das kann K1 (Kontrollkarten, darunter Kreaturen) verschieben;
  K1 prüft das (|Verschiebung| ≤ 4,0).

## 7. Abweichungsliste (§12, nach dem ersten Öffnen einer v4-Ausgabe)

Aus dem Laufprotokoll von P-A (Wortlaut: `pilot/pilot_a_run/run_log_pilot_a_public.json` und #2108, Kommentar 7436126807), „explorativ“:

1. Zugriffsprobe Welle A: `atime` von `instances_pilot_a.json` durch eigene Lesung des Analysten nach dem Scharfstellen.
2. Zugriffsprobe Wiederholung C:1 bis C:3: `atime` der Planfassung durch einen `grep` des Analysten nach dem Ende der Instanzen.
3. C:1 bis C:3, erster Versuch: Abbruch durch eine Ratenbegrenzung des Harness, frisch wiederholt.
4. C:3 Wiederholung: einmaliger Shell-Lesezugriff auf die erlaubte Anweisungsdatei (7 Werkzeugaufrufe).
5. Selbstauskünfte einzelner Instanzen über Werkzeugaufrufe weichen von der Harness-Zahl ab; Ausgaben nur stichprobenartig zurückgelesen.
6. Nicht geprüft: Web- und Fremddateizugriff; Modell-ID je Instanz nicht gemeldet; Projekt-Regelwerk kann als Kontext injiziert sein.
7. Rater X lief nicht.

## 8. Hinweis zur Verdeckung der Anker

Einige Zusätze nennen Zahlen, die dem Wert eines Ankers entsprechen. Von den zehn verdeckten Ankern (Ziehung `random.Random(20261128)`:
Arcane Signet, Celestial Purge, Command Tower, Faerie Mastermind, Prismatic Undercurrents, Runeclaw Bear, Simic Growth Chamber, Sleep,
Sol Ring, Swords to Plowshares) betrifft das **Sol Ring auf T**: P4 setzt „nur eigene Mittel“ auf T 25, das ist sein Ankerwert. Die
Bereiche von P3 (Länder) entsprechen Ankern, die nicht zu den verdeckten gehören (Prairie Stream, Tranquil Cove, Sungrass Prairie); P2
entspricht dem sichtbaren Anker für einen schlichten Körper. Der erste Guide tat dasselbe in D2 und FM7 (Mana-Quellen mit
Ertrag). Folge: S5 (Anker-MAE) in Runde 1 misst für diesen einen Term teils die Regeltreue, nicht ein unabhängiges Urteil. S5 war in P-A erfüllt
(4,57 gegen 6) und ist kein verfehltes Gate; der Bericht von Runde 1 nennt die Zahl auch ohne die T-Zeile von Sol Ring.

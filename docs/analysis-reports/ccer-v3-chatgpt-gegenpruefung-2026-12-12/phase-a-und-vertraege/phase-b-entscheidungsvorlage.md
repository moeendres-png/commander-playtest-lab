# CCER/Deck-Fit Phase B — Entscheidungsvorlage offene Punkte

**Stand:** 2026-12-12. **Gesetzt (Hans-Entscheid):** Hybrid volle
Ausbaustufe — Deck-Fit-Δ mit Kappe ±4 (Δ = 1,5U + 2,0P + 0,5Q,
|Δ| ≤ 4), H unverändert als Kontrollmodell, V3-Governance
(Datenvertrag, Statusmodell, Pilot/Gates, Holdout-Vergleich).
Nicht Teil dieser Vorlage: Aktivierung, Merge, Index-Integration
(bleibt verboten; G/Δ nur getrennt neben H).

**Grundlage:** `phase-a-bericht.md` (v. a. §2.4, §4.4, §5, §7.3),
`methodenvertrag-entwurf.md`, `datenvertrag-entwurf.md` (V-09, §13),
`variantenvergleich-deckfit-vs-ccer.md`. Herkunft der Zahlen wie in
Phase A: *nachgerechnet / verifiziert / README-belegt / Angabe,
unverifiziert / Setzung*. Grundsatz: **Unbekannt ist `null`, niemals
0; NOT_RUN/UNKNOWN ist nicht PASS.**

## Empfehlungen im Überblick

| Punkt | Empfehlung | Entscheid |
|---|---|---|
| (a) G bei fehlender Evidenz | **G = `null`, Δ = `null`, Anzeige „Blind only“ (H getrennt)**; V-09 bleibt, Methodenvertrag/Negativtests anpassen | **Selbst entscheidbar** (Konsistenz) |
| (b) U-Vorzeichen | **Symmetrisch, aber negativ nur mit nachgewiesenem Nenner** (Nichtauswahl); EDHREC-Abwesenheit bleibt `unbekannt` | **Hans-Entscheid nötig** |
| (c) Tischbezug | **Diskontierter Transfer** (Kontextfaktoren), ehrlich als „Tischgröße unbekannt“ etikettiert, Sensitivität ohne Transfer im Holdout | **Hans-Entscheid nötig** |
| (d) Bracket-Scope | **Gestuft:** Architektur kontextgebunden für alle Brackets, Pilot/Primärkohorte B3, Aktivierung je Bracket erst bei tragfähigem Nenner | **Selbst entscheidbar** (Stufenplan) |
| (e) H neu vs. Kontrolle | **Kontrolle** (durch Hybrid entschieden) | Entschieden |

---

## (a) G = H bei fehlender Evidenz vs. G = `null` / Blind-only

**Widerspruch:** Bericht/Methodenvertrag/Negativtests definieren
`G = clip(0, 100, H + U + P + E)`; fehlt jede Evidenz, folgt
`G = H` mit Status `unbekannt`. Datenvertrag V-09 definiert G als
aggregierten Evidenzwert: kein verwertbarer Kanal ⇒ `g = null`,
`g_evidence_status = MISSING`; Teil-Lage ⇒ `PARTIAL`. PR #2325
(Deck Fit) steht auf der V-09-Seite: fehlendes Signal bleibt `null`,
„Blind only“, keine Renormierung (verifiziert gelesen,
Variantenvergleich Nr. 15).

**Option A1 — G = H (Status `unbekannt`).** Jede Karte mit H hat
einen G-Wert; Sortierung/Vergleich über alle Karten in einer Spalte.
Folge: Fehlende Evidenz wirkt rechnerisch wie Δ = 0, also wie
„geprüft und neutral“ — genau die Gleichsetzung unbekannt = 0, die
der Grundsatz verbietet. Der Status steht daneben, aber der Wert
wird gelesen, sortiert und gemittelt wie ein evidenzgeprüfter.
Verschärft durch (b) positive-only: Karten mit Evidenz steigen,
Karten ohne bleiben — relative Abwertung ohne Befund.

**Option A2 — G = `null`, Δ = `null`, „Blind only“ (Empfehlung).**
G existiert nur mit mindestens einem verwertbaren Kanal; sonst wird
H allein, als Blindurteil gekennzeichnet, angezeigt. Teil-Lage:
G bildbar mit `PARTIAL`, fehlende Kanäle werden nicht renormiert.
Folge: Die Mehrheit der Karten hat heute keinen G-Wert — das ist
kein Mangel der Darstellung, sondern der ehrliche Datenstand:
TAM B3 EDHREC beobachtet nur 269/1.649 Karten (16,3 %),
1.380 (83,7 %) UNKNOWN (nachgerechnet); Chulane Bracket-Signal nur
376/6.329 (5,94 %), 94,06 % unbekannt (nachgerechnet); P nirgends
scorefähig (0 Karten, §4.4); E strikt UNKNOWN (Obergrenze TAM
45 Karten ≥ 2 Quellen, B3-bezogen 7; Unabhängigkeit nicht kodiert).
Im aktuellen #2325-Head ist Δ ≠ 0 bei 115 (TAM) + 1.028 (Chulane)
= 1.143/7.978 Karten (14,3 %), Δmax 0,84/0,75, Δ nie negativ
(README des Heads, verifiziert). A1 würde also auch für die große
Mehrheit der Karten ohne verwertbaren Kanal (allein TAM B3:
83,7 % UNKNOWN, s. o.) einen G-Wert ausweisen, hinter dem keine
Evidenz steht; der exakte Anteil mit Δ = 0 trotz Evidenz ist aus
Phase A nicht belegt und wird hier nicht behauptet.

**Begründung:** A2 ist die einzige Lesart, die mit „unbekannt =
`null`“, V-09 und der gewählten Deck-Fit-Δ-Schicht gleichzeitig
konsistent ist. Der Wunsch „jede Karte braucht einen Wert“ wird
durch H erfüllt, nicht durch ein G ohne Evidenz. Für den
Holdout-Vergleich H vs. H+Δ ist A2 zudem sauberer: verglichen wird
nur, wo Δ existiert; Abdeckung (n mit Δ / n gesamt) wird als eigene
Kennzahl berichtet statt in G versteckt.

**Entscheid: selbst entscheidbar.** Das ist keine Wertfrage, sondern
Widerspruchsauflösung zugunsten der zwei übereinstimmenden Quellen
(V-09, #2325) und des stehenden Grundsatzes. Umzusetzen: Formel im
Methodenvertrag als `G = clip(0, 100, H + Δ)` nur bei Δ ≠ `null`
schreiben, Negativtest „fehlende Evidenz ⇒ G = H“ auf
„⇒ G = `null`, Status MISSING/Blind-only“ drehen, Datenvertrag §13
Punkt 1 damit schließen. Hans wird informiert, muss aber nichts
wählen — außer er will ausdrücklich A1 als Produktentscheidung
gegen den Grundsatz.

## (b) U symmetrisch vs. positive-only

**Ausgangslage:** CCER V3: U symmetrisch, negativ nur bei
nachgewiesener Nichtauswahl (Karte stand im Nenner zur Auswahl und
wurde nicht gewählt). Deck Fit: positive-only, U ∈ [0, +1,5] im
Hybrid-Maßstab; seltene Nutzung gibt keinen Malus. In der
angewandten #2325-Rechnung wird Δ nie negativ (s. o.) — Bonus
statt Korrektur.

**Option B1 — Positive-only.** Einfach, kein Nenner-Nachweis nötig,
kein Risiko, Karten für Kappungs-Artefakte zu bestrafen. Folge:
systematische Aufwärtsverzerrung; „selten gespielt, obwohl
verfügbar“ — ein echtes Signal — wird unterdrückt; Δ kann eine
überschätzte Karte nie korrigieren. Mit (a) A2 ist die Verzerrung
auf die Δ-Schicht begrenzt, verschwindet aber nicht: Innerhalb der
Karten mit Δ gibt es nur Aufwärtskorrekturen.

**Option B2 — Symmetrisch mit Nachweis-Gate (Empfehlung).**
U ∈ [−1,5, +1,5]; negativ nur, wenn der Nenner vollständig bekannt
ist (vollständige Listen-Kohorte) und die Karte darin nachweislich
nicht gewählt wurde; Schätzung spiegelbildlich zum L95-Verfahren
(nur der Teil zählt, der das Unsicherheitsband übersteigt, hier
die obere Grenze unterhalb der Rollenreferenz). EDHREC-Abwesenheit
ist wegen Kategorie-Kappung (max. 50 je Kategorie) und ~5 %-Floor
**kein** Negativbefund und bleibt `unbekannt` — Option „symmetrisch
inkl. EDHREC-Nullen“ (B3) wird ausdrücklich verworfen, sie würde
83,7 % der TAM-B3-Kandidaten für ein Erhebungsartefakt bestrafen.

**Zahlen/Provenienz:** Der einzige vollständige TAM-B3-Nenner ist
Archidekt B3 (N = 61, nachgezählt): 914 beobachtet, 735 echtes
n = 0, 1.649/1.649 bestimmbar. Aber Mindest-n 100 (Hybrid) schließt
genau diese Kohorte aus — negatives U ist für TAM B3 damit praktisch
unmöglich, solange Mindest-n 100 gilt. Das ist bewusst in Kauf zu
nehmen; Mindest-n auf 30 zu senken, nur um Negativbefunde zu
ermöglichen, wird **nicht** empfohlen (N = 61, Auswahlbias:
Suche bei 1.000 gekappt, Populationsabdeckung UNKNOWN).
Archidekt B3 bleibt deskriptive/Validierungs-Sicht, kein Score-Input.
Bei Chulane ist der Archidekt-Korpus größer (B3 269 / B4 263,
README-belegt; die Deck-Fit-Angaben 213/199 sind unverifiziert und
vor Verwendung zu klären) — dort kann B2 echte Negativbefunde
liefern, sofern Listen vollständig und lineage-sauber sind.
EDHREC-Kohorten (TAM B3 N = 769; Chulane B3 763 / B4 697 / B5 232,
nachgezählt) liefern unter B2 weiterhin nur positive oder
`unbekannt`-U — B2 ist also „positive-only, wo der Nachweis fehlt“,
kein Bruch mit dem Bestand.

**Begründung:** B2 beseitigt die Bonus-Asymmetrie dort, wo die
Daten einen Negativbefund tragen, und erfindet ihn nirgends, wo sie
es nicht tun. Preis: Asymmetrie der Verfügbarkeit (Chulane kann
Negativ-U haben, TAM praktisch nicht) — vertretbar, weil Kontexte
ohnehin nie gepoolt/verglichen werden; Abdeckung je Kontext wird
berichtet.

**Entscheid: Hans-Entscheid nötig.** Ob das System Karten aktiv
abwerten darf (Korrektur) oder nur belohnen (Bonus), ist eine
Produkt-/Wertfestlegung, keine Rechenfrage — positive-only war in
Deck Fit eine bewusste Setzung. Empfehlung B2; wählt Hans B1, ist
das als bewusste Asymmetrie zu registrieren und in jeder
Δ-Ausweisung zu kennzeichnen („Δ ≥ 0 per Konstruktion“).

## (c) Tisch-Trennung 4–8P vs. diskontierter Transfer

**Ausgangslage:** V3: H4–H8 getrennt, keine Interpolation, keine
Übertragung; U/P/E unterliegen denselben Grenzen (kein
3–5P→6–8P-Transfer bei P). Deck Fit: B3-Kohorte, 4–8P-Referenz,
Evidenz aus abweichendem Kontext per Faktor abgewertet
(1,0 voller Fit / 0,5 Strategie unverifiziert / 0,25 Bracket fehlt
bzw. allgemeines Multiplayer / 0 falsches Bracket; Setzung,
unkalibriert). Entscheidend: **Kein externer Kanal trägt heute eine
Tischgröße** — EDHREC/Archidekt/Korpus sind Listen ohne Partien,
TopDeck ohne dokumentierte Pod-Größe, Playgroup nur Aggregat ohne
Tisch-Split und ohne Kartenebene (Phase A §4.4). Der 6–8P-Bezug
existiert nur im Blindurteil (V2C-Kontext). Und weil (e) H als
Kontrolle festlegt, ist eine Tisch-Trennung von H ohne Neuerhebung
ohnehin unmöglich — offen ist nur der Umgang mit Δ.

**Option C1 — Strikte Trennung auch für Δ.** Δ nur aus Evidenz mit
exakt passender Tischgröße. Folge mit heutiger Datenlage: Δ ist für
jede Tischgröße leer (0 Kanäle mit Tischbezug); der Hybrid wäre
eine Δ-Schicht ohne Δ. Ehrlich, aber es beantwortet die
Phase-B-Frage (verbessert externe Evidenz die Bewertung?) gar nicht
und macht die volle Ausbaustufe gegenstandslos, bis ein
tischbezogener Datensatz existiert (heute: keiner im Repo).

**Option C2 — Diskontierter Transfer mit ehrlicher Etikettierung
(Empfehlung).** Δ aus Bracket-Usage/Guides wird mit den
Kontextfaktoren abgewertet und überall als das ausgewiesen, was es
ist: „Bracket-Usage, Tischgröße unbekannt, diskontiert“ — nie als
gemessene 6–8P-Leistung. Faktoren werden vor Phase B eingefroren
(als Hypothesen, nicht als Messwerte) und im Holdout per
Sensitivität geprüft: H vs. H+Δ zusätzlich mit Transferfaktor 0
(= C1) und 0,25/0,5-Varianten, damit sichtbar wird, ob der
Mehrwert am Transfer hängt. Schadensbegrenzung: Die ±4-Kappe
(2·4 < Rauschgate 10) begrenzt den maximalen Transferfehler;
aktuell liegt Δmax bei 0,84/0,75 — der tatsächliche
Transferanteil ist heute klein. P bleibt davon unberührt strikt:
kein 3–5P→6–8P-Transfer, P ist ohnehin nirgends scorefähig.

**Begründung:** C1 ist die reine Lehre, aber unter (e) Kontrolle
nicht einlösbar, ohne Phase B zu beerdigen. C2 kauft Prüfbarkeit
mit einer ausdrücklich benannten, gedeckelten und im Holdout
falsifizierbaren Annahme. Zeigt die Sensitivität, dass Δ ohne
Transfer nichts trägt, ist das ein sauberer FAIL-Befund gegen den
Transfer — genau dafür ist der Pilot da.

**Entscheid: Hans-Entscheid nötig.** Der Faktor 0,25 ist eine
ungemessene Annahme über Transferstärke; sie festzulegen heißt
festzulegen, was Δ behaupten darf. Das kann der Pilot nicht für
Hans entscheiden, er kann es nur nachträglich prüfen. Empfehlung
C2 inkl. Etikettierung und Sensitivität; wählt Hans C1, ist Phase B
auf Datenbeschaffung (tischbezogener Datensatz) zu reduzieren und
Δ bleibt bis dahin `null`.

## (d) Bracket-Scope

**Ausgangslage:** Deck Fit: Primärkohorte B3, Kohorten nie gepoolt,
falsches Bracket ⇒ Faktor 0. V3: jeder Wert an seinen Kontext
gebunden (Commander × Bracket × Tisch × Strategie × Snapshot),
jeder Bracket als eigener Kontext zulässig, B5 ≠ B3. Einig sind
beide im Pooling-Verbot; Bracket-Semantik differiert je Quelle
(EDHREC-Klassifikation vs. Autordeklaration vs. Guide-Angabe) und
darf nicht ohne Kennzeichnung gemischt werden.

**Option D1 — B3-only dauerhaft.** Sofort rechenbar, kleinster
Scope. Folge: Tragfähige Kohorten bleiben ungenutzt, v. a.
Chulane B4 (EDHREC N = 697) und B5 (N = 232, nachgezählt);
„volle Ausbaustufe“ wäre faktisch eine B3-Schicht.

**Option D2 — Alle Brackets sofort als Kontexte.** Vollständig,
aber Erhebung, Zellen und `unbekannt`-Anteile vervielfachen sich;
TAM B5 ist leer (EDHREC N = 10 < 30, Archidekt gültig 3, keine
verifizierte B5-Liste — der B5-Lift 161,84 bei 7/10 ist ein
Kleinst-N-Artefakt), TAM-Bracket-Kohorten sind nur 1.255/9.094
Gesamtdecks (13,8 %), Chulane 2.248/9.816 (22,9 %, nachgerechnet) —
Bracket-Usage beschreibt eine klassifizierte Minderheit, nicht die
Population. Sofortige Vollöffnung erzeugt vor allem leere Kontexte.

**Option D3 — Gestuft (Empfehlung).** Architektur und Datenvertrag
von Anfang an kontextgebunden für alle Brackets (kein Pooling,
falsches Bracket ⇒ 0, Bracket-Semantik je Quelle gekennzeichnet);
Pilot und Primärauswertung auf B3; ein weiterer Bracket-Kontext
wird aktiviert, sobald er die eingefrorenen Kriterien erfüllt
(N_eff ≥ 100, Nenner-Provenienz geklärt, Lineage sauber, Abdeckung
berichtet). Nach heutiger Lage wären Chulane B4/B5 Kandidaten für
die zweite Stufe, TAM B5 bleibt blockiert, bis ein Nenner trägt.
Jede Aktivierung ist ein eigener, dokumentierter Schritt mit
eigenem Holdout-Anteil — kein stilles Öffnen.

**Begründung:** D3 ist die einzige Option, die „volle Ausbaustufe“
und ehrliche Nenner gleichzeitig einlöst: nichts wird gepoolt oder
übertragen, nichts Tragfähiges dauerhaft verschenkt, nichts Leeres
als Kontext vorgetäuscht.

**Entscheid: selbst entscheidbar.** Das ist Reihenfolge/Scope-
Steuerung innerhalb des von Hans gesetzten Hybrid-Vollausbaus,
keine neue Wertfrage: Die semantischen Regeln (Kontextbindung,
Pooling-Verbot) sind in beiden Linien identisch. Hans-Entscheid
wäre nur nötig, wenn er D1 (B3 als Endzustand) gegen die volle
Ausbaustufe setzen wollte.

## (e) H neu vs. Kontrolle — entschieden: Kontrolle

Durch den Hybrid-Entscheid festgelegt: H bleibt unverändert
(V2/V2C-Bestand, 7.978 Karten = TAM 1.649 + Chulane 6.329,
nachgerechnet), Δ wird darauf addiert, H/Δ/G getrennt ausgewiesen.
Konsequenzen, die mitentschieden sind und in Phase B so zu
berichten sind:

- H erbt seine Gate-Defizite: Pilot-Gates **NOT PASSED / NOT_RUN**
  (TAM-ICC 0,751267 < 0,80, Chulane 0,903739 — beides Angaben ohne
  Rohdaten, nicht reproduzierbar), Einzel-Modellfamilie, kein
  Human-Holdout, kein Retest. TAM-„holistic“ ist in 1.647/1.647
  Zeilen formelidentisch zu H (nachgerechnet), also kein
  unabhängiges Gegenurteil.
- V2C ist eine Korrekturschicht über V2 (503 Korrektur-Einträge,
  Blob-SHA-verifiziert), keine frische Blindbewertung; sie heilt
  weder Blindheit noch Gate-Defizite.
- Der Phase-B-Holdout prüft damit **nur den Mehrwert von Δ**
  (H vs. H+Δ), nicht die Gültigkeit von H. Ein bestandener
  Δ-Holdout macht G nicht „kalibriert“; Kennzeichnung bleibt
  provisorisch/Kontrollmodell, Kalibrierung NOT_ESTABLISHED, bis
  ein H-Pilot (neue Formel inkl. Klärung der Koeffizientensumme
  1,30/Clip, ≥ 3 Rater, ≥ 2 Familien, Human-Holdout) das ändert.
  Diese H-Neuerhebung ist durch den Hybrid nicht verboten, nur
  nicht Teil dieser Ausbaustufe; Wiedervorlage-Trigger: Δ besteht
  den Holdout oder Hans verlangt Produktionsanspruch für G.

**Entscheid: keiner nötig** (gesetzt). Nur die Kennzeichnung
(provisorisch, Gates NOT PASSED) ist in jeder Ausweisung Pflicht.

---

## Wechselwirkungen (nicht isoliert entscheiden)

1. **(a)+(b):** G = H plus positive-only wäre die schlechteste
   Kombination (G auch ohne Evidenz, Rest nur aufwärts). A2 + B2 ist
   die konsistente Paarung; A2 + B1 ist tragbar, aber als Bonus
   zu kennzeichnen.
2. **(b)+Mindest-n 100:** Macht negatives U für TAM B3 praktisch
   unmöglich (Archidekt N = 61 fällt heraus). Wer B2 wählt, wählt
   diese Asymmetrie mit — oder muss Mindest-n neu verhandeln, was
   hier nicht empfohlen wird.
3. **(c)+(d):** Kontextfaktoren multiplizieren sich mit dem
   Bracket-Scope (falsches Bracket 0, fehlendes Bracket 0,25).
   Freeze muss die Faktor-Tabelle vollständig und widerspruchsfrei
   festlegen, sonst ist Δ nicht reproduzierbar.
4. **(e) begrenzt alles:** Kein Ausgang von (a)–(d) hebt den
   Kontrollstatus von H auf. Phase B kann Δ validieren oder
   falsifizieren — G bleibt so gut wie H plus geprüftes Δ.

## Freeze-Folgen (vor erster Phase-B-Bewertung)

Methodenvertrag-Formel auf A2 korrigieren, Negativtests anpassen
und erneut laufen lassen; U-Definition je nach (b) inkl.
spiegelbildlicher Intervallgrenze; Kontextfaktor-Tabelle und
Transfer-Etikettierung je nach (c); Bracket-Aktivierungskriterien
je nach (d); dazu die bereits offenen Freeze-Punkte aus Phase A
§7.3 (Rundung half-up/Raster, q-Staffel, Rollenprioren p0,
Gewichtsvarianten, Poweranalyse, Anzeige-/Namensgebung zur
Abgrenzung vom Stärke-Index). Vor dem Freeze keine Bewertung,
kein Δ mit Produktionsanspruch.

**Offen für Hans: genau zwei Entscheide — (b) und (c), je mit
Empfehlung B2 bzw. C2.** (a) und (d) werden als Konsistenz- bzw.
Stufenplan umgesetzt und berichtet; (e) ist gesetzt.

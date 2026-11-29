# BOLD-UX-Paket für Commander Studio (BUILD / PLAY / SIMULATE)

**Art:** Recherche- und Planungs-Ergebnis (kein Code, keine Einreichung). **Stand der Prüfung:** 2026-11-29, geprüft gegen `origin/main` = `0a4e09b5a` (lokaler Clone; Arbeitsbaum steht auf `f13666f2c`, alle Code-Belege unten sind per `git show origin/main:…` auf dem echten Main-Stand verifiziert).
**Quellen:** Funktions-/UX-Audit 2026-11-26 (`~/workspace/projects/cpl-testpaket/ui-sichtung/audit/`, 186 Funktionen, UX-Mittel 3,47), Gemini-Berichte + Karte (`report-map.md`, FEELS #1956–#1961 und LOOKS #1962–#1967 als verbindlicher Stil-Rahmen), Repo-Code auf Main, Web-Recherche (Hearthstone, MTG Arena, Legends of Runeterra, Marvel Snap, Moxfield/Archidekt).
**Wichtig vorab:** Das Audit ist vom 2026-11-26 und damit **älter als die UI-Foundation #1982 und mehrere Fixes**. Was seitdem schon erledigt ist, wird unten ehrlich als erledigt markiert und **nicht** erneut geplant (Abschnitt 1.4).

---

## 1. IST-Analyse je Bereich

### 1.1 BUILD (Deckbau) — Audit Ø 3,81 (stärkster Bereich)

Substanz ist exzellent (Detail-Modal Note 5, Import-Fluss Note 5, ehrliche Zahlen-Grammatik). Seit dem Audit hat #1982 die Werkbank gebracht (`workbench.js`: Modi Sammeln/Bauen/Analysieren, Splitter, Commander-Farbidentität; `deckhud.js`: Deck-Cockpit; `shell.js`: eine Schale für alle Seiten). Verbleibende Schwächen:

- **Erkenntnis erfordert Tab-Wandern.** Das Deck hat 16 Tabs (Liste, Zustand, Zahlen, Belege, Bauplan, Pakete, Prüfung, Fakten, Tokens, Vergleich, Ähnliche, Diff, Module, Primer, Kürzen, Simulation). Jede Einzelfrage („Ist meine Manabasis okay? Was sind die 3 wichtigsten Tausche?") verlangt den richtigen Tab; es gibt keine verdichtete „Gesundheit auf einen Blick"-Fläche, die die vorhandenen Rechnungen (Zahlen, Bauplan, Castability, Fakten) zusammenzieht. `deckhud.js` ist der Anfang, zeigt aber Identität/Stand, keine Gesundheits-Urteile.
- **Kein Maybeboard.** Audit §5.1: Merkliste neben dem Deck fehlt; Favoriten/Marken sind nur ein halber Ersatz (kein Tausch-Kontext, keine Zählung gegen das Deck).
- **Combos nur im Deck-Kontext.** Der globale Combo-Explorer (alle Combos durchsuchbar, „welche Karte fehlt mir für Combo X?") fehlt (Audit §5.1); Combo-Daten existieren deckbezogen (`combos.py`, Tab „Zahlen-Combos").
- **Starthand ist statisch.** `castability.js` lädt eine Beispielhand (`loadSampleHand`, `#sample-hand-section`) und hypergeometrische Wahrscheinlichkeiten — aber kein interaktives Ziehen/Mulligan/Goldfish-Gefühl wie bei Moxfield (Playtest: Draw 7, Mulligan, weitere Züge ziehen, 10-Hände-Eindruck).
- **Schwere Flächen ohne Fortschritt.** Zahlen-Tab brauchte im Audit 12,4 s bis stabil, Pakete-Platzhalter und Duell-Rechnung ohne Fortschrittsanzeige (Audit §3.1 Punkt 4, bereichsübergreifend §4c). Kein einheitliches Lade-Muster im Produkt.
- **Inclusion-Einstellung nicht überall.** Owner-Daueranforderung: überall einstellbar, welche Decks für Inclusion-Werte zählen. Die Vergleichsgruppen-Auswahl existiert im BUILD-Pool (`cohort.js`, `#cohort`), aber es gibt keine dedizierte EDHREC-/Inclusion-Fläche mit Bracket-Umschalter, die global (Pool, Tierliste, Deck-Browser) wirkt (Audit §5.1).

### 1.2 PLAY (Partien) — Audit Ø 3,25

Engine-Anbindung trägt end-to-end (echte Partie mit 1.371 Entscheidungen durchgespielt). Seit dem Audit: Drag & Drop (#1821), Oracle's-Eye-Kampfvorschau (#1827), Hold-to-Confirm-Fix (#1822), dazu lokal gebaut (Welle 1, noch nicht eingereicht): MP-01 State-Store, MP-12 Animations-Pipeline, MP-16 Audio, MP-21 Pre-Commit-Undo, MP-27 Scale Theatre. Verbleibende Schwächen:

- **Fehler sind Roh-Diagnose, keine Produktfläche.** `partie.js` zeigt `error.message` roh (Z. 74); fehlgeschlagene Partien erscheinen als englische Diagnose inkl. Hash bzw. als kompletter Python-Traceback in der Seite (101-Karten-Fall, Audit-Belege audit-play-26/-60/-65); Verbindungsverlust-Banner erst nach 25 Polls und ohne Handlungsangebot; kein Fehlerzustand bietet einen nächsten Schritt (Retry, Bridge-Neustart, Partie löschen) an. Das Engine-fehlt-Modal (Note 5) beweist im selben Produkt, wie es geht. Es existiert zwar `StudioUI.germanError` (ui.js) und `failure_class` wird gelesen (partie.js Z. 3597) — aber keine Fehler-Taxonomie als Fläche.
- **Commander-Schaden nur als Textzeile.** Keine Paar-Sicht (wer hat wen wie nah an 21?), keine Schwellen-Warnung (≥15/≥21). Dabei sind die Daten da: Das #1933-Audit (Q9) hat verifiziert, dass Commander-Schaden + Cast-Count aus Engine-Watchern in `pilot_state.commander_status` serialisiert werden — eine Matrix ist reines Frontend.
- **Nachspiel ist ein kleines Blatt.** `#postgame-sheet` existiert, aber kein „Match Report": keine Zug-Statistik, keine Schlüsselmomente, keine Pro-Sitz-Endbilanz als Show. Issue #1969 (Post-Game-Zusammenfassung) ist offen; Platzierungen/Verlustgründe sind [BRIDGE] (A-22) — der Frontend-Kern (Sieger, Züge, Endstände, Log-Momente) ist heute schon speisbar.
- **Replay ist linear.** Schritte, Zug-Sprung, Slider existieren (Note gut), aber kein durchsuchbarer Ereignis-Strom: keine Filter (Zauber/Kampf/Tode/Commander-Casts), kein Klick-aufs-Ereignis → Frame-Sprung über die lineare Steuerung hinaus. `#replay-timeline` existiert als Region in `partie.html`, ein Ereignis-Index fehlt.
- **Sprache gemischt.** Owner-Entscheid 2026-11-27: Englisch ist Hauptsprache. PLAY migriert Claude in PR #1984 (fremde Lane, nicht anfassen); die Seite ist heute noch weitgehend deutsch mit englischen Inseln (Pass-Element in `partie.html` ist bereits englisch).

### 1.3 SIMULATE — Audit Ø 3,33

Konzeptionell Benchmark (Plan-Box mit Power-Rechnung, Readiness-Audit, ehrliche SIMULATED_RESULT-Rahmung). Seit dem Audit wurde `paired.js` stark ausgebaut: Live-Fortschritt (`pairs_completed`), Tempo/ETA (`pairedPaceEta`), Fortschrittsbalken, Vorzeichentest mit CI — die Audit-Kritik „Monitore zeigen Ergebnisse erst bei Prozessende" ist für **Paired weitgehend erledigt**. Verbleibend:

- **Batch-Serien (deckseries.js) haben nicht dieselbe Live-Qualität** wie Paired: Status-Pillen und n/N in Listen, aber kein gleichwertiger Live-Monitor mit schrumpfendem CI, Tempo und ETA im Lauf.
- **Alles lebt in einer Schiene im BUILD-Tab „Simulation".** Es gibt keine eigene Vollansicht: Wer eine Stunde Simulation beobachtet, schaut auf eine 520-px-Spalte (Audit §3.3) statt auf ein Cockpit. Die Daten (Serien-Detail mit Deltas, CI, `seat_curve`, Sitzkurven) sind da — die Bühne fehlt.
- **Ergebnis = Tabelle, keine Geschichte.** Nach Abschluss muss der Nutzer Deltas/CI selbst interpretieren; es fehlt die Verdichtung: Urteil in einem Satz, Forest-Plot-artige Karten-Deltas, „Was würde die Entscheidung kippen?" (Power-Projektion existiert in der Plan-Box, nicht am Ergebnis).
- Bekannter offener Rest aus #1661 (kein neuer Vorschlag, nur Vermerk): Das **Batch-Tischgrößen-Feld** fehlt im Formular, obwohl SIMULATE 8 Sitze vom Owner freigegeben sind (Paired kann 2–8). Kleiner, bereits entschiedener Punkt — kann als Mitläufer in Paket D (Abschnitt 3) andocken, ist aber nicht Teil der Bold-Vorschläge.

### 1.4 Seit dem Audit bereits erledigt — NICHT erneut planen

Gegen Main `0a4e09b5a` verifiziert:

| Audit-Befund | Stand auf Main |
|---|---|
| Suche ohne `or`/Klammern (BUILD Top-2) | **Erledigt:** `search.js` tokenisiert OR, `(`, `-(`, mit Syntax-Hinweisen auf Deutsch |
| Falscher Filter-Zähler „0 aktiv" (BUILD Top-1) | **Erledigt:** `app.js` Z. 410 — „#filter-count always reflects the true filter state (#1833)" |
| Tierlisten-Zeile ohne Detail | **Erledigt:** `tierliste.js` — Zeilen-Klick öffnet `openCard(card)` (Z. 763/879/910) |
| Deck-Detail ohne Übernahme | **Erledigt:** `decks.js` Z. 87/91 — „Als Kopie im Deckbau öffnen", „Partie mit diesem Deck starten" |
| Daten „[object Object]"-Fingerprint | **Erledigt:** `daten.js` Z. 33 `formatFingerprint` |
| Daten-Dark-Defekt (weiße Panels) | **Erledigt:** `app.css` Z. 202 — `.data-page>section.layer{background:var(--panel)}` (Token statt Weiß); Theme-Schalter sitzt jetzt in der Shell auf jeder Seite |
| Paired-Monitor ohne Zwischenergebnisse | **Weitgehend erledigt:** `paired.js` — Fortschritt, Tempo/ETA, CI-Anzeigen im Lauf |
| Beispielhand fehlt | **Teilweise erledigt:** statische Sample-Hand + Wahrscheinlichkeiten in `castability.js` — interaktives Goldfish fehlt (→ Vorschlag B3) |
| Hand-Fächer / Hover / Drag & Drop | **In Arbeit, fremde Lane:** #1897 (Kimi, MP-02-Spec) + #1821 gemergt — nicht anfassen, nicht doppelt planen |
| Spielbarkeits-Leuchten / Sperrgrund | **In Arbeit:** MP-03-Spec auf #1898 (D7, Owner-Gate) — nicht doppelt planen |

---

## 2. BOLD-Vorschläge (13)

Jeder Vorschlag: Ziel · betroffene Dateien/Module · Datenbasis (ehrlich) · Aufwand (S/M/L) · Risiko · Abhängigkeit zu laufenden MP-Paketen.

### PLAY

**P1 — Fehler als Produktfläche („Error Faces")**
- **Ziel:** Jede Fehlerklasse bekommt: ein Satz in einfacher Sprache (Englisch, Hauptsprache), die Konsequenz, den nächsten Schritt als Button (Erneut versuchen / Bridge neu starten / Partie löschen / Zurück zur Liste). Diagnose (Hash, Traceback, Pfade) nur noch in einem aufklappbaren Details-Bereich — nie als Haupttext, nie ein roher Python-Traceback in der Seite. Verbindungsverlust: Banner nach ~3 fehlgeschlagenen Polls (statt 25) mit Live-Status und „Erneut verbinden"-Aktion. Vorbild im eigenen Produkt: Engine-fehlt-Modal (Audit-Note 5). Muster aus der Recherche: Fehler-Wiederherstellung direkt am Fehler statt Banner-Friedhof.
- **Dateien:** `partie.js` (Fehlerpfade, `formatPlayError` ~Z. 74, `failure_class` Z. 3597), `ui.js` (gemeinsame Fehler-Taxonomie + Render-Helfer für alle Seiten), `partie.html` (`#bridge-status`, `#conn-status`), `partie.css`; Mitnutzung in `app.js`/`daten.js`-Fehlerpfaden, wo dieselbe Taxonomie greift.
- **Datenbasis:** `failure_class` und Statusfelder existieren bereits in den API-Antworten; die Taxonomie ist eine Frontend-Zuordnung Klasse → Satz/Aktion. **Keine Bridge-Änderung.** Ehrliche Grenze: Unbekannte Klassen fallen auf „Unbekannter Fehler + Details" zurück — kein erfundenes Mapping.
- **Aufwand:** M. **Risiko:** Mittel — Gefahr, echte Diagnose zu verstecken; Gegenmaßnahme: Details-Aufklapper immer vorhanden, Klasse + Hash dort vollständig.
- **Abhängigkeit:** Keine zu MP-Paketen. Ergänzt MP-21 (Ausrutscher-Schutz) auf der Fehler-Seite.

**P2 — Commander-Schaden-Matrix + Lethal-Radar**
- **Ziel:** Sitz×Sitz-Matrix (Angreifer → Verteidiger) als aufklappbare Tafel + Schwellen-Färbung direkt an den Sitzplatten: ≥15 = Warnung, ≥21 = tödlich (rot, zusätzlich Form-/Textsignal, nie nur Farbe — #1917-Regel). Dazu eine „Lethal-Radar"-Zeile: welcher Sitz durch welchen Commander einen Zug vom Tod entfernt ist. Das ist die meistvermisste Commander-Information am Tisch (Playgroup-Matrix-Muster, Audit §5.2).
- **Dateien:** `board_ux.js` (Matrix-Ableitung als reine Funktion), `partie.js` (Sitzplatten-Badges + Matrix-Overlay), `partie.html`, `partie.css`.
- **Datenbasis:** **Heute vollständig vorhanden** — `pilot_state.commander_status` serialisiert Commander-Schaden und Cast-Count je Commander (verifiziert im #1933-Audit, Q9). Leben je Sitz im Frame (`games.py` Z. 143). **Keine Bridge-Änderung.**
- **Aufwand:** M. **Risiko:** Niedrig — reine Anzeige publizierter Werte; keine Ableitung von Regeln (21er-Schwelle ist eine Anzeige-Regel des Formats, kein Engine-Urteil; als Schwellen-Markierung gekennzeichnet).
- **Abhängigkeit:** Berührt dieselbe Sitzplatten-Fläche wie MP-27 (Plaketten, Welle 1, lokal fertig) und MP-07-Sitzplatten (Spec auf #1896, D7-Gate — nicht Welle 2). Reihenfolge: nach Welle 1 einreichen, keine gleichzeitige Bearbeitung von `seatPanel`.

**P3 — Match Report (Post-Game-Show)**
- **Ziel:** Bei Partieende ersetzt eine Vollansicht das kleine Nachspiel-Blatt: Sieger-Bühne mit Commander-Art, Zugzahl, Spieldauer, Endbilanz je Sitz (Leben, Commander-Schaden erlitten/ausgeteilt, größter Board-Zustand), Schlüsselmomente aus dem strukturierten Verlauf (erster Commander-Cast, erster Spieler raus, größter Stack, Lethal-Moment), Buttons: Rematch (existiert), Replay an Moment X, Export (an #1929-Export anschließend). Vorbilder: LoR-Endbildschirm, Snap-End-Sequenz — aber nur mit echten Daten.
- **Dateien:** `partie.js` (`#postgame-sheet`-Erweiterung), `partie.html`, `partie.css`; Moment-Ableitung aus dem vorhandenen Log (Klassifikation wie `classifyLogEntry`, vgl. MP-16/MP-18-Muster).
- **Datenbasis:** Frames + Verlauf + `commander_status` existieren. **Ehrliche Grenze:** Platzierungen jenseits des Siegers und Verlustgründe sind [BRIDGE] (A-22, #1905) — sie werden **nicht** erfunden; der Report zeigt Ausscheide-Reihenfolge nur, soweit sie aus Frames/Verlauf ableitbar ist, sonst „nicht aufgezeichnet". Das ist der Frontend-Kern von Issue #1969; die Keyframe-Timeline bleibt MP-29 (#1954, Bridge).
- **Aufwand:** M. **Risiko:** Niedrig–mittel — Log-Klassifikation kann Momente falsch etikettieren; Gegenmaßnahme: nur harte Ereignisse (Elimination, Commander-Cast, Stack-Tiefe) aus Frame-Deltas, keine Deutung.
- **Abhängigkeit:** Baut auf MP-01-Store (Welle 1) auf, wenn er liegt; teilt die Ereignis-Klassifikation mit MP-18 (#1943, Welle 2) — Klassifikator gemeinsam nutzen, nicht zweimal bauen.

**P4 — Replay als Ereignis-Film (durchsuchbare Timeline)**
- **Ziel:** Die vorhandene `#replay-timeline`-Region wird ein Ereignis-Index: Filter-Chips (Alle / Zauber / Kampf / Tode / Commander / Mana), jeder Eintrag klickbar → springt zum Frame; Tastatur: ↑/↓ durch Ereignisse. Cockatrice-Muster (Replay = Event-Strom + Seek). Macht aus dem Replay ein Analyse-Werkzeug statt eines Videorekorders.
- **Dateien:** `replay.js`, `partie.js` (Frame-Sprung existiert: Slider/Schritte), `partie.html`, `partie.css`.
- **Datenbasis:** Replay-Frames + Verlaufseinträge existieren heute; der Index ist eine Frontend-Ableitung über bereits geladene Daten. **Keine Bridge-Änderung.**
- **Aufwand:** M. **Risiko:** Niedrig.
- **Abhängigkeit:** MP-01 (Welle 1) vereinfacht den Frame-Zugriff; keine Kollision mit Welle-2-Dateien außer `partie.js` (Reihenfolge beachten, Abschnitt 3).

### BUILD

**B1 — Deck-Health-Cockpit („One-Glance Deck")**
- **Ziel:** Eine permanente Gesundheits-Leiste über dem Deck (im `deckhud`), die die vorhandenen Rechnungen verdichtet: Kurven-Sparkline mit Ø-MV, Farb-Pips Bedarf vs. Quellen (Castability), Länderzahl gegen Empfehlungsband, Rollen-Abdeckung als Balken mit Zielbändern (Ramp/Draw/Removal/Wipe aus dem Bauplan), Bracket-Fakten-Kurzform — und „Top-3-Hebel": die drei Änderungen mit der größten gemessenen Wirkung (aus Pakete-/Diff-Daten). Ein Blick statt 16 Tabs. Vorbild: Hearthstone-Deck-Overlay (Kurve auf einen Blick), Moxfield-Kennzahlen-Kopf.
- **Dateien:** `deckhud.js` (26 KB, existiert), `zahl.js`, `castability.js`, `deckfacts.js`, `workbench.css`, `build.css`.
- **Datenbasis:** **Alles wird heute schon gerechnet** (Zahlen-, Bauplan-, Castability-, Fakten-Tabs) — reine Neu-Präsentation vorhandener API-Werte. Keine neuen Kennzahlen erfinden; Zielbänder nur, wo der Bauplan sie schon führt. **Kein Backend, keine Bridge.**
- **Aufwand:** M. **Risiko:** Mittel — Verdichtung darf die ehrliche Zahlen-Grammatik nicht verwässern (n/N und „unbekannt" bleiben sichtbar; kein Score, der eine Scheinpräzision erzeugt).
- **Abhängigkeit:** Keine zu MP-Paketen (BUILD-Dateien sind von den PLAY-Wellen unberührt).

**B2 — Maybeboard („Parkplatz")**
- **Ziel:** Persistente Nebenliste je Deck: Karten parken statt schneiden, mit Zähler im HUD, Ein-Klick-Tausch „Parkplatz ↔ Deck" und Diff-Anzeige. Schließt die Audit-Lücke §5.1 (Moxfield-Parität).
- **Dateien:** `app.js` (Pool-/Deck-Aktionen), `buildlist.js`, `workbench.js`; Backend: `builder.py`/Store (Deck-Datensatz).
- **Datenbasis:** **Ehrlich: braucht eine kleine Store-Erweiterung** (ein Feld `maybeboard` am Deck-Datensatz, Python-Backend) — **keine Bridge, keine Engine**. Ohne dieses Feld ist der Vorschlag nicht persistent baubar; eine reine localStorage-Liste wäre Daten-Wahrheits-widrig (gerätegebunden, nicht im Deck-Stand) und wird nicht vorgeschlagen.
- **Aufwand:** M. **Risiko:** Mittel — Schema-Berührung am Deck-Datensatz (Migration + Tests), deshalb eigener Schnitt (Abschnitt 3).
- **Abhängigkeit:** Keine zu MP-Paketen. Berührt dieselbe Store-Fläche wie Schema-Arbeiten (#1703 Schema 23 ist Programm-Issue — zeitlich entkoppeln).

**B3 — Goldfish-Light (interaktive Starthand)**
- **Ziel:** Aus der statischen Beispielhand wird ein Playtest: „Ziehen" (7 Karten als Fächer mit echten Kartenbildern), Mulligan-Button, „Zug ziehen" bis Zug 4, dazu eine 10-Hände-Schnellserie mit ehrlicher Statistik (Land-Verteilung, spielbare Aktion bis Zug 2/3 — aus den vorhandenen hypergeometrischen Werten gespiegelt, nicht neu geschätzt). Moxfield-Muster (Playtest/Draw/Deal Another Hand).
- **Dateien:** `castability.js` (`loadSampleHand` existiert), `app.js` (Deck-Tab-Einbettung), `build.css`.
- **Datenbasis:** Deckliste ist lokal vollständig bekannt; Ziehen ist reine Kombinatorik über der Liste (Zufall clientseitig, als „Zieh-Simulation, keine Partie" etikettiert). **Keine Regel-Engine, kein Backend, keine Bridge.** Ehrliche Grenze: Es wird nichts „gespielt" — keine Castability-Versprechen über die vorhandenen Wahrscheinlichkeiten hinaus.
- **Aufwand:** M. **Risiko:** Niedrig — größte Gefahr ist Verwechslung mit SIMULATE; klare Etikettierung („Starthand-Simulation — zählt in keiner Simulationszahl", Herkunfts-Pillen-Muster aus PLAY übernehmen).
- **Abhängigkeit:** Keine.

**B4 — Globaler Combo-Explorer + „Eine Karte fehlt"-Radar**
- **Ziel:** Alle Combos des Commander-Korpus durchsuchbar (nicht nur im Deck): Filter „mit meinen Deck-Karten", „mit meiner Sammlung", und der Radar: Combos, denen genau **eine** Karte fehlt — mit der fehlenden Karte als Kauf-/Tausch-Hinweis (nur Anzeige, kein Shopping für die CPL-Sammlung — Scope-Regel bleibt). Macht aus versteckten Daten eine Bau-Entscheidung.
- **Dateien:** `app.js` (neue Ansicht im Analysieren-Modus), `packages.js` (Muster), Backend-Lesezugriff auf `combos.py`-Daten (deckbezogen vorhanden; globale Sicht ist eine Aggregations-Abfrage).
- **Datenbasis:** Combo-Daten existieren (Deck-Tab „Zahlen-Combos", `combos.py`). **Ehrlich:** Ob ein globaler Endpunkt existiert, ist beim Bau zu verifizieren; falls nicht, ist eine kleine Read-only-Aggregation im Python-Backend nötig — **keine Bridge**.
- **Aufwand:** M–L. **Risiko:** Mittel — Combo-Datenqualität ist Korpus-Sache; fehlende Karte muss als „nicht im Deck/nicht in Sammlung" aus echten Bestandsdaten kommen, nie geraten.
- **Abhängigkeit:** Keine zu MP-Paketen.

**B5 — Inclusion-Fläche mit Bracket-Umschalter (Owner-Daueranforderung)**
- **Ziel:** Eine sichtbare Fläche „Welche Decks zählen?": Bracket-Chips + Kohorten-Einstellung an einem Ort, die **global** wirkt — Pool, Tierliste, Deck-Browser zeigen dieselbe Einstellung und benennen sie an jeder Inclusion-Zahl („Inclusion aus Bracket 3, n = …"). Erfüllt die stehende Owner-Anforderung („überall einstellen können, welche Decks für Inclusion-Werte gezählt werden") als Produktfläche statt als versteckter Select.
- **Dateien:** `cohort.js`, `app.js`, `tierliste.js`, `decks.js`, `shell.js` (Einstellung in der Schale sichtbar).
- **Datenbasis:** Kohorten-Maschinerie existiert (`cohort.js`, Bracket-Chips im BUILD-Filter). Reine Verdrahtung + Sichtbarmachung. **Kein Backend, keine Bridge.**
- **Aufwand:** M. **Risiko:** Mittel — Inkonsistenz-Gefahr zwischen den vier Flächen; Gegenmaßnahme: eine Quelle der Wahrheit (geteilter State in `cohort.js`), jede Fläche zeigt den aktiven Stand.
- **Abhängigkeit:** Keine zu MP-Paketen; Tierlisten-Universen (#1420-Umfeld) nicht anfassen — Kohorte ≠ Universum, sauber trennen.

### SIMULATE

**S1 — SIMULATE Mission Control (eigene Vollansicht)**
- **Ziel:** SIMULATE bekommt eine Bühne: Vollseiten-Cockpit (eigene Ansicht statt 520-px-Schiene) mit Live-Karten je laufender Serie — Fortschrittsbalken, aktuelles Delta mit schrumpfendem CI, Spiele/h + ETA, Stopp-/Fortsetzen-Aktionen — plus Batch-Monitor auf Paired-Niveau angehoben. Wer eine Messung eine Stunde laufen lässt, sieht jederzeit „wo stehe ich, was ist der Zwischenstand, wann ist es fertig". Vorbild: Paired-Monitor im eigenen Produkt (der schon kann, was Batch nicht kann).
- **Dateien:** `experiments.js`, `deckseries.js`, `paired.js` (Pace-/ETA-Helfer wiederverwenden), neue Ansicht/Datei z. B. `simulate.html` + `simulate.js` **oder** Analysieren-Modus der Werkbank; `shell.js` (Navigations-Eintrag nur, falls eigene Seite — Navigationsänderung ist Lead-Sache, im Plan als Option markiert).
- **Datenbasis:** Paired liefert heute `pairs_completed`, Deltas, CI, Pace (Frontend rechnet ETA). Batch: n/N steht in den Listen; **ehrlich:** ob der laufende Batch-Job dieselbe Fortschritts-Granularität liefert, ist beim Bau zu verifizieren — falls nicht, ist eine kleine Read-Erweiterung am Python-Job-Status nötig (**kein Bridge**, keine Engine). Ergebnis-Export aus #1929 (Queue, fertig) dockt als Button an.
- **Aufwand:** L. **Risiko:** Mittel — Live-Anzeige darf keine Vorab-Urteile suggerieren; die vorhandene Ehrlichkeits-Grammatik („Teilergebnis: nur beschreibend", Sequential-Look-Hinweise aus `paired.js`) wird 1:1 übernommen.
- **Abhängigkeit:** Keine zu MP-Paketen (SIMULATE ist MP-freie Fläche). Nicht in Argons SIMULATE-Lane (#1299) eingreifen — das hier ist Anzeige, keine Simulator-Logik.

**S2 — Ergebnis-Story statt Tabellenfriedhof**
- **Ziel:** Abgeschlossene Serie beginnt mit einem Urteil in einem Satz („B ist um +4,1 pp besser, 95 %-CI [+1,2; +7,0], n = 240 Paare — Entscheidung: übernehmen/nicht übernehmen/offen" aus den vorhandenen Entscheidungs-Texten), darunter Forest-Plot der Karten-Deltas, Sitzkurve als Grafik statt Textzeile, und „Was kippt die Entscheidung?": Power-Projektion (für ±2 pp bräuchte es ~X weitere Paare — die Rechnung existiert in der Plan-Box) mit Ein-Klick-Folgeplan.
- **Dateien:** `experiments.js`, `deckseries.js`, `kartenauswertung.js`.
- **Datenbasis:** Serien-Detail trägt heute Deltas, CI, `seat_curve`, Entscheidungs-Texte — reine Neu-Präsentation. **Kein Backend, keine Bridge.**
- **Aufwand:** M. **Risiko:** Niedrig — Urteils-Satz darf nur die gespeicherte Entscheidung wiedergeben, kein neues Urteil erfinden (Texte existieren: `decision_text`/`status_text`).
- **Abhängigkeit:** Baut auf S1-Datenwegen auf (nach S1 oder mit S1 zusammen, Abschnitt 3).

### Bereichsübergreifend

**X1 — „Studio arbeitet"-System (Lade-/Fortschritts-Design-System)**
- **Ziel:** Ein Muster für alle schweren Flächen: Skeleton-Screens in der Ziel-Form, echte Phasen-Anzeige, wo das Backend Phasen kennt (Engine-Start ~45 s: „Bridge startet → Engine lädt → Tisch wird aufgebaut" aus dem vorhandenen Bridge-Status), abbrechbar wo möglich, nie ein eingefrorener Bildschirm. Betroffen: Zahlen-Tab (12,4 s), Pakete, Duell, Tierlisten-Erstberechnung + Commander-Wechsel, Daten-Abschnitte, Partie-Start. Audit-Befund §4c: dieselbe Lücke überall.
- **Dateien:** `ui.js` (gemeinsame Skeleton-/Progress-Komponenten), `app.js`, `tierliste.js`, `daten.js`, `partie.js` (Engine-Start), jeweilige CSS.
- **Datenbasis:** Phasen-Signale existieren teilweise (Bridge-Status-Element `#bridge-status`, Job-Status). **Ehrliche Grenze:** Wo kein echtes Fortschritts-Signal existiert, gibt es nur unbestimmte Skelette — **keine Fake-Prozentbalken** (Daten-Wahrheit gilt auch für Fortschritt).
- **Aufwand:** M. **Risiko:** Niedrig.
- **Abhängigkeit:** Fundament für P1 (Fehler-Flächen teilen sich Zustands-Muster) — zusammen schneiden (Abschnitt 3).

**X2 — English-First für BUILD / Tierliste / Decks / Daten**
- **Ziel:** Owner-Entscheid 2026-11-27 („Englisch ist Hauptsprache") über PLAY hinaus vollenden: Schale, BUILD, Tierliste, Deck-Browser und Daten sprechen Englisch — gleiche String-Muster wie in PLAY (#1984), deutsche Fachbegriffe nur noch, wo sie Daten sind (z. B. gespeicherte Marken). Heute ist alles außer PLAY deutsch (`lang="de"`, Labels durchgehend deutsch).
- **Dateien:** `shell.js`, `app.js`, `tierliste.js`, `decks.js`, `daten.js`, `ui.js` + die BUILD-Hilfsmodule. **PLAY-Dateien ausdrücklich ausgenommen** (Claude-Lane #1984).
- **Datenbasis:** Reine String-Fläche, keine Datenänderung.
- **Aufwand:** L. **Risiko:** Mittel — riesige String-Oberfläche, Inkonsistenz-Gefahr; deshalb als letztes Paket, wenn die neuen Flächen (B1–B5, S1/S2) ihre Strings schon englisch mitbringen.
- **Abhängigkeit:** Kollision mit #1984 vermeiden (disjunkte Dateien). Neue Pakete A–D schreiben neue Strings von Anfang an englisch, damit X2 kleiner wird.

---

## 3. Empfohlene Paket-Schnittfolge

**Leitplanken:** (1) `partie.js` ist die umkämpfteste Datei (Welle 1 + Welle 2 der MP-Pakete) — Bold-PLAY fasst sie erst an, wenn die MP-Wellen eingereicht sind. (2) BUILD- und SIMULATE-Dateien sind von den MP-Wellen unberührt — diese Pakete können parallel laufen. (3) Fundament vor Fläche: Zustands-Muster (Laden/Fehler) zuerst, weil P3/S1 sie mitnutzen.

| Paket | Inhalt | Reihenfolge / Begründung |
|---|---|---|
| **A — Zustands-Fundament** | X1 (Lade-System) + P1 (Error Faces) | **Zuerst.** Reine `ui.js`-Muster + Anschluss an alle Seiten; behebt zwei bereichsübergreifende Audit-Befunde (§4a, §4c) auf einmal und gibt jedem Folgepaket seine Zustands-Grammatik. Keine MP-Kollision. |
| **B — BUILD-Sofortgewinn** | B1 (Health-Cockpit) + B3 (Goldfish-Light) | **Parallel zu A möglich** (BUILD-Dateien, keine MP-Berührung). Höchster Nutzwert pro Aufwand: Die zwei meistgenutzten BUILD-Fragen („Wie gesund ist das Deck?", „Wie fühlen sich die Hände an?") werden Ein-Blick-Flächen. |
| **C — PLAY-Show** | P2 (Commander-Matrix) + P3 (Match Report) + P4 (Replay-Film) | **Nach Einreichung der MP-Welle 2.** Alle drei teilen `partie.js`/`board_ux.js` und die Ereignis-Klassifikation mit MP-18 — ein gemeinsamer Schnitt vermeidet dreifaches Anfassen derselben Flächen. Verwandelt PLAY vom „spielbaren Brett" in ein Erlebnis mit Nachspiel-Wert. |
| **D — SIMULATE-Bühne** | S1 (Mission Control) + S2 (Ergebnis-Story) | **Nach A** (nutzt dessen Fortschritts-Muster), unabhängig von C. Als Mitläufer (bereits entschieden, klein): Batch-Tischgrößen-Feld aus #1661. |
| **E — Tiefe & Fläche** | B5 (Inclusion-Fläche) + B4 (Combo-Explorer) + B2 (Maybeboard, eigener Store-Schnitt) | **Danach.** B5/B4 sind Verdrahtungs-/Aggregations-Arbeit; B2 braucht die Store-Erweiterung und steht deshalb bewusst allein am Ende der BUILD-Linie (nicht mit Schema-Programm #1703 kollidieren lassen). |
| **F — Sprache** | X2 (English-First BUILD/Tier/Decks/Daten) | **Zuletzt.** Größte String-Fläche; profitiert davon, dass A–E neue Strings schon englisch liefern. PLAY bleibt #1984 vorbehalten. |

**Gesamtlogik:** A+B sofort und parallel (keine Kollisionen, größter Audit-Schmerz), C sobald die MP-Wellen durch sind, D/E als zweite Welle, F als Abschluss. Jedes Paket folgt dem üblichen Tor: bauen → Fresh-Eye-Review → fixen → Draft-PR offen lassen.

---

## 4. Explizite Nicht-Ziele

- **Keine Regeln, keine Bridge, keine Engine.** Kein Vorschlag braucht eine Bridge-Erweiterung; was eine bräuchte (Platzierungen/Verlustgründe A-22, Stack-Struktur, Mana-Farben MP-15), ist ausdrücklich draußen oder als ehrliche Grenze markiert (P3). XMage bleibt alleinige Regel-Autorität; nirgends wird ein Regelergebnis im Frontend abgeleitet (P2 zeigt publizierte Werte, B3 zieht nur Karten).
- **Keine Daten-Erfindung.** Keine berechneten Steuern („Steuer unbekannt" bleibt), keine Fake-Fortschrittsbalken (X1), keine Schein-Scores (B1), keine Simulationszahlen in der Tierliste (stehende Owner-Regel), keine Inclusion ohne n/N-Nennung (B5).
- **Keine fremden Lanes.** #1897 (Kimi: Hand-Fächer/Hover), #1984 (Claude: PLAY-Englisch), D7-Pakete (#1896/#1898/#1902/#1905 u. a. — Owner-Gate), Argons SIMULATE-Lane (#1299, Simulator-Logik), die laufenden MP-Wellen 1+2 und die Queue-Pakete werden nicht angefasst und nicht doppelt geplant; Überschneidungen sind je Vorschlag benannt.
- **Kein Rückbau von Barrierefreiheit.** #1917-Stand (Kontraste, Zweikanal-Signale, Reduced Motion) ist Untergrenze für jede neue Fläche; neue Animationen laufen über die MP-12-Pipeline-Regeln (nur transform/opacity, Reduced-Motion-Ersatz).
- **Keine Scope-Sprünge.** Kein Shopping für die CPL-Sammlung (B4 zeigt nur die fehlende Karte), keine neuen kostenpflichtigen Dienste, keine Cloud-/Server-Umbauten — alles bleibt lokale 1080p-Browser-UI auf dem Python-Backend.

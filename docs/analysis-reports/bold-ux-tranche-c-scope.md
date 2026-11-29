# BOLD-UX Tranche C — Scope (P2, P3, P4 + N1, N2, N4, N3a-Rest)

**Art:** Scoping (kein Code, keine Einreichung). **Stand:** 2026-11-29.
**Geprüft gegen:** neuer main `c937ee184` (enthält English-Merge PR #1984 + Docs PR #1980), alle Welle-1-/Welle-2-Endstände lokal (Branches unten), Store des Testpakets (`paket/studio.sqlite3`, 35.420 Karten).
**Quellen:** `bold-ux-plan.md` (Paket C = P2+P3+P4), `bold-ux-plan-addendum.md` (Schärfungen + N1/N2/N4), `hs-arena-extraktion.md` (§2.1/2.2, §3.1–3.6, §4.1).
**Sprache:** Alle neuen Strings englisch (Owner-Entscheid 2026-11-27; der English-Merge hat die PLAY-Fläche bereits umgestellt — C übersetzt nichts parallel, C schreibt nur neu auf Englisch).

---

## 0. Basis: Worauf C gebaut wird (verbindlich)

C fasst exakt die Render-Flächen an, die Welle 2 umgebaut hat (`grouped()`, `seatPanel`, `renderStackRail`, `classifyLogEntry`, Sitzplatten-Chrome). Auf altem main zu bauen hieße, jede dieser Flächen ein zweites Mal zu mergen. **C baut deshalb auf einem lokalen Integrations-Stand „Englisch + Welle 1 + Welle 2".**

### 0.1 Verifizierte Endstände (lokale Branches, Heads geprüft 2026-11-29)

| Paket | Branch | Head |
|---|---|---|
| MP-01 Store (#1934) | `feat/muse-1934-snapshot-store` | (Welle 1, gepusht) |
| MP-12 Motion (#1937) | `feat/muse-1937-animation-pipeline` | (Welle 1, gepusht) |
| MP-16 Audio (#1941) | `feat/muse-1941-web-audio` | `dd4479160` |
| MP-21 Undo (#1946) | `feat/muse-1946-precommit-undo` | (Welle 1, gepusht) |
| MP-27 Scale Theatre (#1952) | `feat/muse-1952-scale-theatre` | `87d6e1b3a` |
| MP-05 (#1935) | `feat/muse-1935-mp05` | `b88a97833` |
| MP-13 (#1938) | `feat/muse-1938-mp13` | `13c106d9f` |
| MP-17 (#1942) | `feat/muse-1942-mp17` | `c49b219e7` |
| MP-18 (#1943) | `feat/muse-1943-mp18` | `353131237` |
| MP-22 (#1947) | `feat/muse-1947-mp22` | `66a3e592f` |
| MP-23 (#1948) | `feat/muse-1948-mp23` | `466540a76` |
| MP-24 (#1949) | `feat/muse-1949-mp24` | `902303868` |
| MP-25 (#1950) | `feat/muse-1950-mp25` | `a13dac0f5` |
| MP-26 (#1951) | `feat/muse-1951-mp26` | `279298db8` |
| MP-28 (#1953) | `feat/muse-1953-mp28` | `0fe03588c` |
| MP-14 (#1939) | `feat/muse-1939-mp14` | `598982256` (Remote bereits auf neuem main, s. Push-Bericht) |
| MP-06 (#1936) | `feat/muse-1936-mp06` | `16dbaf038` — **wird von der Merge-Lane gerade auf `c937ee184` gemergt; C konsumiert deren Ergebnis, nicht diesen Head** |
| Kimi-Fix (#1995) | `fix/muse-1995-p3` | `1573f3b37` — **ebenfalls in der Merge-Lane (Merge auf `c937ee184`); Ergebnis abwarten** |

### 0.2 Was der English-Merge an den C-Dateien geändert hat (Diff `0a4e09b5a..c937ee184`)

`partie.js` 708 Zeilen, `combat_preview_ux.js` 115, `prompts.js` 164, `turn_bar.js` 152, `partie.html` 72, `board_ux.js` 50, `hand_ux.js` 46, `play_p1a.js` 20, `drag_target_ux.js` 18, dazu die Static-Guards-/PLAY-Tests. **`partie.css` und `replay.js` wurden NICHT angefasst.** Konsequenz: Jeder Merge eines Welle-Branches auf den neuen main erzeugt String-Konflikte in `partie.js`/`board_ux.js`; Auflösung ein einziges Mal im Integrations-Branch nach der Regel **Englisch gewinnt bei Strings, Wellen-Logik gewinnt beim Verhalten**. Bekanntes Muster danach: 1169-Extraktions-Harness + Static-Pins auf Guard-Form prüfen (`typeof … === "function"`), nie Pins löschen.

### 0.3 Empfohlener Integrations-Pfad (ein Branch, Konflikte genau einmal)

Neuer lokaler Branch `feat/muse-bold-ux-c-base` ab `c937ee184`, dann normale Merges (kein Rebase) in dieser Reihenfolge:

1. **Welle 1:** #1934 → #1937 → #1941 → #1946 → #1952.
2. **Welle 2 in der dokumentierten seriellen Ordnung:** #1935 → #1938 (Badge-Grammatik braucht `objectIds` aus #1935; Own-Split-Re-Host wie im #1938-Merge-Vermerk) → #1948 → #1947 → #1942 (Layout-Staffelung; `sortedSeatList`-Dedupe + `table.className`-Kombination wie vermerkt) → #1943 → #1951 (gemeinsame `classifyLogEntry`) → #1949 → #1950 (nach #1947) → #1953 (nach #1942; State-Literal-Felder `appliedTable`/`recap*`/`director` alle behalten) → #1939 (nur `attach_ux.js`, konfliktfrei).
3. **Merge-Lane-Ergebnisse:** Kimi-Fix-Stand (#1995 inkl. P3-Fixes, auf neuem main) → danach #1936-Stand der Merge-Lane (braucht Kimi-Block in `hand_ux.js`; der eine bekannte Konflikt-Hunk nach `classifyHandCards` wie im P3-1-Vermerk auflösen).
4. Nach jedem Merge: Paket-Tests des gemergten Pakets + Static Guards fahren; der Integrations-Branch ist erst Basis, wenn die volle PLAY-Nachbarschaft grün ist.

Jedes C-Teilpaket wird danach ein eigener Branch auf diesem Integrations-Stand (Stapelung s. §8) und später ein Draft-PR gegen seinen Stapel-Eltern — nach Claudes Merge der Wellen entsprechend gegen main umbasiert (Merge, kein Rebase).

---

## 1. C1 = N1 + N2 — Die Zahlen am Tisch (Owner-Kern, zuerst)

### Abnahme (aus Addendum §6, Feel-Checkliste)
- Markierter Schaden **jeder** Kreatur ist als eigene Zahl am Tile ablesbar — ohne Hover/Klick/Rechnen; die Toughness-Zahl wird **nie** verändert dargestellt.
- Jede Lebensänderung erzeugt genau **ein** sichtbares Delta am richtigen Sitz (~2 s Ghost „−7"/„+4").
- Während Declare-Attackers/Blockers zeigt jede betroffene Sitzplatte das **projizierte** Leben als Hauptzahl, das aktuelle klein daneben; das Unsicherheits-Siegel der Vorschau ist gleichzeitig sichtbar — Vorschau sieht nie aus wie ein Ergebnis.
- Jede Kreatur im Kampf trägt ihr Ausgangs-Badge (stirbt/überlebt/unsicher) in der Größenordnung ihrer P/T-Zahl.

### IST (gegen `c937ee184` verifiziert)
- `permanentTile` (partie.js Z. 1005) hängt den Schaden heute als Text an den P/T-String: `` `${power}/${toughness}${damage ? ` −${damage}` : ""}` `` (Z. 1007); `cardTile` (Z. 934) nutzt `options.damage` nur für die CSS-Klasse `hurt` am P/T-Badge (Z. 973). Die Schadens**zahl** als eigenes Element fehlt.
- Ausgangs-Badges existieren (`preview-dies/survives/uncertain` in `cardTile`, Z. 981–986), aber als Anhängsel in der Badge-Reihe, nicht in P/T-Größe.
- Sitzplatte: Lebenszahl + `seat-life-preview`-Pill daneben (`seatPanel`, Z. 1134–1149) — projiziertes Leben ist ein kleiner Hinweis, nicht die Hauptzahl.
- Vorschau-Panel `#combat-preview` liegt im `#side`-Aside (partie.html Z. 61), nicht an der Kampfzone verankert; `renderCombatPreview` (Z. 1946–1995) rendert Kopf mit Sicherheits-Badge („✓ Clear from open information" / „⚠️ With uncertainties"), Sitz-Chips und Clash-Zeilen.
- **Die Rechnung ist vollständig und bleibt unangetastet:** `evaluateCombatPreview` (combat_preview_ux.js) liefert `{visible, certainty, uncertaintyReasons, trickRisk, clashes, creatureOutcomes, seatEffects}`; `seatEffects[seat] = {currentLife, newLife, delta, lethal, certain, label}`. N2 braucht **keine** neuen Rechen-Felder — reine Präsentations-Verlegung (Extraktion §3.5 bestätigt: unser Vorsprung, nur Anzeige-Orte fehlen).
- Lebens-Deltas: Frame-Differenz aufeinanderfolgender Frames (Muster existiert im C-Basis-Stapel zweimal: MP-16-Audio-Ableitung #1941 und MP-28-Lebenskurve #1953).

### Bau-Scope
- **N1a Schadens-Chip:** In `cardTile`/`permanentTile` wird `damage > 0` ein eigenes, rotes Zahlen-Badge am Tile (Position unten rechts = HS-Gesundheits-Ort, Extraktion §3.3); der `−N`-Anhang im P/T-String entfällt, die Klasse `hurt` als Schadens-Signal entfällt mit (ein Signal, nicht zwei — Addendum N1). P/T-Badge zeigt unverändert den echten aktuellen Wert.
- **N1b Lebens-Delta-Ghost:** Reine Funktion im Basis-Muster (Frame-Vorgänger vs. aktuell, je Sitz `life`-Differenz) + Ghost-Element an der Sitzplatte, ~2 s, danach Ausblenden; Animation nur transform/opacity über die MP-12-Regeln (#1937 liegt in der Basis), Reduced Motion = statisches Ein-/Ausblenden. Schwebende Zahlen an Permanents (Extraktion §3.1) sind **nicht** Teil von C1 — der Ghost am Sitz ist die ruhige 6-Sitz-Form (Addendum N1b); §3.1 bleibt als mögliche spätere Erweiterung vermerkt, nicht versprochen.
- **N2a Projiziertes Leben als Hauptzahl:** In `seatPanel` wird bei aktiver Kampf-Entscheidung mit `seatEffects`-Eintrag die projizierte Zahl die große Zahl der Platte (`newLife`, mit `≈` bei `certain == false`), die aktuelle Zahl klein daneben; außerhalb von Kampf-Entscheidungen unverändert. Die bisherige `seat-life-preview`-Pill entfällt als Doppel-Signal (ihr Inhalt geht in der Hauptzahl + Panel auf).
- **N2b Badge-Skala:** Ausgangs-Badges in `cardTile` bekommen eine eigene, größere Klasse (Icon + Wort in P/T-Größenordnung), Inhalt weiter aus `creatureOutcomes`.
- **N2c Panel-Verankerung:** `#combat-preview` wird während Declare-Attackers/Blockers sticky an der Kampfzone/dem Tischrand verankert (CSS-Position + Sichtbarkeits-Fenster aus `refreshCombatPreviewLive`); Clash-Zeilen-Hover hebt die beteiligten Tiles hervor (Muster: vorhandene Pfeil-/Hover-Hervorhebung). Sicherheits-Badge und Unsicherheits-Gründe bleiben Pflichtbestandteile, unverändert im Wortlaut.

### Frontend/Bridge-Grenze
Reines Frontend. **Exakte Frame-Felder:** Permanent `damage` (public frame: `games.py _permanent` Z. 123–137 führt `power/toughness/damage/counters` — Schaden ist also auch im Replay-Frame da), `power`, `toughness`, `object_id` (nur Live-Frame); Sitz `life`, `lost` (`_player` Z. 139 ff.). **Keine Toughness-Reduktion, keine Ableitung von Regeln** — angezeigt werden publizierte Werte und ihre Frame-Differenz. Einzige Grenze: Delta-Ghosts brauchen zwei aufeinanderfolgende Frames — beim ersten Frame/Seek-Sprung im Replay gibt es kein Delta (nichts anzeigen, nichts erfinden).

### Dateien (IST)
`partie.js` (cardTile Z. 934–991, permanentTile Z. 1005–1043, seatPanel-Sitzkopf Z. 1125–1165, renderCombatPreview Z. 1946–1995, refreshCombatPreviewLive ab Z. 1997), `partie.css` (`.life`, `.badge.pt`, `.seat-life-preview`, `.combat-preview*` — vom English-Merge unberührt, aber Welle-2-CSS-Blöcke an den dokumentierten Positionen beachten), `combat_preview_ux.js` (**nur lesend** — kein Umbau erwartet; falls ein Präsentations-Feld fehlt, ist das ein Befund, kein stiller Eingriff in die Rechnung). Tests: `test_play_combat_preview_1827.py` (vom English-Merge angepasst, muss grün bleiben), neue Node-Tests für die Delta-Funktion, Static-Pins für die neue Hauptzahl-Grammatik.

### Kollisionen
- `seatPanel` ist die am stärksten umkämpfte Stelle der Basis: #1952 (Plaketten, seatPanel-Hunks Z. 1145 ff. im Alt-Zählstand), #1948 (Wappen/Playmat), #1947 (Spotlight-Chrome), #1942 (`appliedTable`). C1 baut **auf** deren Endstand, nicht daneben.
- #1938 (MP-13) hat die Badge-Grammatik (`badge_ux.js`) und `grouped()` umgebaut — N1a/N2b müssen in dieser Grammatik rendern (Tile-Klick vs. Badge-Klick), nicht in der alten Main-Form.
- Claudes Tisch-PR (Prompt 1c) will „damage as a red pill" an denselben Tiles — **inhaltlich deckungsgleich mit N1a**; Koordination s. §9 Punkt 1 (nicht doppelt bauen).

### Umfang
**M** (zwei Dateien + CSS; Rechnung existiert, Tests für Delta-Funktion neu).

---

## 2. C2 = P2 — Lethal-Radar + ausgeteilte Richtung + Sitzkopf-Großzahl

### Abnahme (Plan P2 geschärft durch Addendum §3/P2 + Extraktion §3.4)
- Jedes Paar ≥15 ist **ohne Interaktion** als Warnung sichtbar (Radar-Streifen über dem Tisch: „Seat 3: 6 left from Chulane (Seat 1)" — immer Paar + Commander-Name, nie Summe).
- Commander-Schaden ist paarweise in ≤2 Interaktionen vollständig ablesbar (eingehend **und** ausgeteilt).
- Sitzkopf trägt neben dem Leben die größte einzelne Commander-Schadenszahl an diesem Sitz als zweite Großzahl (Schild-Muster), Poison ≥1 als Badge mit Zahl (≥10 in Lethal-Färbung).

### IST (verifiziert)
- `buildCommanderMatrix(frame, seat, seatNameFn)` (board_ux.js Z. 80–115) baut **nur die eingehende** Richtung des einen Sitzes: `rows = [{fromSeat, fromName, total, level, badgeText}]` aus `frame.commanders[seat].received`; `commanderDamageLevel` (Z. 66–72: ≥15 warn, ≥21 lethal) existiert. `commanderLine` (partie.js Z. 1280 ff.) rendert das in jede Sitzplatte.
- **Ausgehend ist ableitbar ohne neues Feld:** Für Sitz X = alle `received`-Einträge der anderen Sitze mit `fromSeat == X` (gleiche Quelle `frame.commanders`, von `commanderRows` aus `pilot_state.commander_status` gebaut, partie.js Z. 1257–1278).
- **Harte Grenze (ehrlich):** `frame.commanders` existiert **nur im Live-Frame** (`pilotStateToFrame`, Z. 1357). Die gespeicherten Public-Frames (`games.py`) führen **kein** Commander-Feld — im Replay ist die Matrix heute schon abwesend (seatPanel Z. 1187 rendert die Zeile nur bei `frame.commanders`). Radar + Großzahl erben diese Grenze: live voll, Replay ehrlich abwesend. Kein Server-/Bridge-Bau in C, um das zu ändern.
- Poison: `_player` führt `poison` (Z. 143); eine Großzahl-Fläche dafür existiert nicht.

### Bau-Scope
- Neue reine Funktion in `board_ux.js` neben `buildCommanderMatrix`: `buildLethalRadar(frame, seatNameFn)` → alle Paare (Ziel-Sitz × Commander) mit `level ∈ {warn, lethal}`, sortiert nach `total` absteigend, mit `remaining = 21 − total`; plus `buildCommanderOutgoing(frame, seat)` für die Matrix-Fläche. Streng paarweise, **niemals summiert** (playgroup-Regel, steht schon als Kommentar in board_ux.js).
- Radar-Streifen: neue Region in `partie.html` über dem Tisch + Render in `partie.js`; Klick auf einen Radar-Eintrag hebt beide Sitzplatten + den Commander hervor (Hervorhebungs-Muster aus Basis vorhanden); leer/kein Paar ≥15 → Streifen versteckt (kein Platzhalter).
- Sitzkopf: Commander-Großzahl (größter einzelner eingehender Wert, Färbung per `commanderDamageLevel`) + Poison-Badge in `seatPanel` neben der Lebenszahl; Klick auf die Großzahl fokussiert die vorhandene Matrix-Fläche (kein zweites Overlay bauen — die `commanderLine`-Matrix bleibt die Detail-Fläche, ergänzt um die ausgeteilte Richtung).
- Typografie nach Pr-1: Radar- und Großzahlen in Lebenszahl-Größe, nicht als Badge-Text.

### Frontend/Bridge-Grenze
Reines Frontend auf `frame.commanders` (Engine-Watcher-Werte aus `pilot_state.commander_status`: `commander_damage_to_player[].total`, `casts_from_command`). Die 21er-Schwelle ist eine Anzeige-Regel des Formats, kein Engine-Urteil (so im Plan markiert). **Keine Steuer-, keine Gewinn-Ableitung.**

### Dateien (IST)
`board_ux.js` (Z. 66–115 Bestand + neue Funktionen daneben), `partie.js` (seatPanel, commanderLine Z. 1280–1296, neuer Radar-Render), `partie.html` (Radar-Region), `partie.css`. In der Basis zusätzlich: #1949 hat mit `#threat-panel` bereits eine Side-Rail-Fläche mit Umschalter — der Radar gehört **nicht** dorthin (er ist Tisch-Fläche, kein Rail-Panel), die Flächen dürfen sich nicht gegenseitig verdrängen.

### Kollisionen
- seatPanel: wie C1 → C2 wird **auf C1 gestapelt** (gleiche Sitzkopf-Region, nacheinander statt parallel).
- #1950 (Grudge Web) zeigt bereits paarweise Bögen aus `frame.commanders` — Radar (Zahlen/Warnung) und Grudge Web (Beziehungs-Bögen) sind komplementär; C2 darf die Bogen-Fläche nicht umbauen, nur die Hervorhebung teilen.
- Claudes 1c („seat plates with … real commander damage (chips + matrix)") überschneidet sich direkt — §9 Punkt 1.

### Umfang
**S–M** (Plan-Schärfung hat P2 von M auf S–M reduziert; Matrix-Hälfte existiert).

---

## 3. C3 = N4 — Keyword-Erklärungen am Brett

### Abnahme (Addendum N4 + Extraktion §4.1)
- Hover/Fokus auf **jedem** Keyword-Icon eines Tiles zeigt einen englischen Erinnerungs-Satz; das Zoom-Panel listet die Keywords der Karte mit denselben Sätzen.
- Was nicht in der Tabelle steht, bekommt **keinen** geratenen Satz (Icon bleibt, Erklärung fehlt sichtbar).
- Ein Test-Spieler, der die Karte nie gesehen hat, kann danach sagen, was das Keyword im Kampf bedeutet (Arena-Kriterium).

### IST (verifiziert — hier liegt die ehrliche Grenze des Pakets)
- **Keyword-Namen sind lokal vorhanden, aber nicht auf der PLAY-Seite:** Der Store führt `scryfall_card.keywords` (JSON-Array, verifiziert: 17.696 von 35.420 Karten mit ≥1 Eintrag, 933 distinkte Werte inkl. Ability Words wie Landfall/Treasure/Food, die **keine** Keyword-Fähigkeiten sind). Aber der PLAY-Fakten-Endpunkt `/api/public-cards` (`images.public_card`, web.py Z. 3405) selektiert nur `oracle_id, name, mana_cost, mana_value, type_line, oracle_text, power, toughness, image_front` — **kein `keywords`**. `state.facts[name].keywords` ist auf der Partie-Seite heute also leer; `enrichCard` (combat_preview_ux.js Z. 107 ff.) könnte das Feld zwar mergen, bekommt es aber nicht.
- **Live-Frame:** pilot_state-Karten können `keywords` tragen (enrichCard-Merge-Liste führt es) — deckt nur Karten im aktuellen Entscheidungs-Kontext, nicht jedes Board-Tile.
- **Erkennung existiert:** `extractKeywords` (combat_preview_ux.js Z. 140–168) liest 9 Kampf-Keywords als Booleans aus dem Oracle-Text (`selfKeywordText`) — das ist die Fallback-Erkennung für Tiles ohne Fakten-Keywords.
- **Erklärungs-Texte existieren lokal NIRGENDS:** Weder Store noch Repo noch Scryfall-Snapshot (`oracle-cards-20261125100201.jsonl.gz`) enthalten eine Keyword→Reminder-Tabelle. Scryfall-Karten tragen Reminder-Text nur als Klammertext im eigenen Oracle-Text (kartenindividuell, nicht als Tabelle extrahierbar, ohne zu parsen/raten).
- Tiles tragen heute **keine** Keyword-Icons; der Zoom (`showCardZoom`/`renderRichGameText`) zeigt den rohen Oracle-Text.

### Bau-Scope
- **Neues Modul `keywords.js`** (`StudioKeywords`): statische Referenz-Tabelle Keyword → englischer Erinnerungs-Satz. Wortlaut an den Comprehensive-Rules-Glossar-Formulierungen angelehnt, je Eintrag beim Bau zu belegen (Quellen-Disziplin aus dem Plan); als „reminder text" gekennzeichnet — **Referenztext, keine Engine-Daten, keine Frame-Werte**. Abdeckung: Evergreen-Set (Flying, Reach, Vigilance, Haste, Flash, Defender, First Strike, Double Strike, Deathtouch, Lifelink, Trample, Menace, Indestructible, Hexproof, Ward, Protection — mit Wert-Platzhalter-Disziplin, z. B. Ward {N} nie mit erfundener Zahl) + die häufigsten benannten Mechaniken des Korpus (aus der Store-Zählung: Cycling, Kicker, Flashback, Equip, Scry/Surveil als Aktions-Keywords nur, wo ein fester Satz existiert). Ability Words (Landfall, Treasure, Food …) bekommen **keine** Sätze (sie sind keine Fähigkeiten) — die Tabelle unterscheidet das ausdrücklich.
- **Daten-Anschluss (der einzige Python-Anteil von ganz C):** `images.public_card` selektiert zusätzlich die vorhandene Spalte `keywords` (Read-only, keine Schema-Änderung, keine Bridge). Damit trägt `state.facts` die gedruckten Keywords jeder Karte; `enrichCard` nutzt sie unverändert weiter. Fallback ohne Fakten-Treffer: `extractKeywords`-Booleans (nur die 9 Kampf-Keywords, ehrlich als Teilmenge).
- **Anzeige:** (a) Tile: bis 3 Keyword-Badges in der unteren Tile-Kante (Icon + Kurzlabel, Arena-Anordnung; ab 4: „+N"), Hover/Fokus zeigt den Erinnerungs-Satz (Tooltip-Fläche im Stil der Basis). (b) Zoom: Hanger-Spalte neben dem Oracle-Text — je erkanntem Keyword ein Erklär-Kasten aus derselben Tabelle. Dieselbe Tabelle speist beide Flächen (eine Wahrheit).
- **Ehrlichkeits-Regeln:** Icons heißen gedruckte Karten-Keywords — durch andere Karten **verliehene** Keywords publiziert der Frame nicht und sie werden nicht behauptet (Extraktion §4.4). Face-down-Karten: keine Icons, keine Sätze (Bestands-Regel in `extractKeywords`/`selfKeywordText` gilt fort).

### Frontend/Bridge-Grenze
Anzeige von Oracle-/Keyword-Daten, die Store/Frame schon haben; **kein Regel-Eingriff** — die Tabelle erklärt, sie entscheidet nichts. Grenze wie oben: Erklärungstexte sind handgepflegter Referenztext (nicht lokal ableitbar), verliehene Keywords sind Bridge-Grenze und bleiben unbehauptet.

### Dateien (IST)
**Neu:** `static/keywords.js`. `partie.js` (cardTile-Badge-Reihe Z. 934 ff., Zoom-Render um `showCardZoom`), `partie.html` (Script-Tag — eigener Konfliktpunkt, Reihenfolge nach den UX-Modulen), `partie.css`; `images.py` (`public_card`-SELECT, 3 Stellen inkl. Token-Fallbacks) + Test in der PLAY-Fakten-Nachbarschaft. Stil-Rahmen: LOOKS-Spec #1965 (Ikonografie).

### Kollisionen
- `cardTile` wird auch von C1 angefasst (Schadens-Chip) → C3 **nach C1** bauen (gestapelt oder nacheinander auf der Basis), nie parallel an `cardTile`.
- #1938-Badge-Grammatik (`badge_ux.js`) gilt auch für Keyword-Badges (Klick-Verhalten nicht neu erfinden).
- Script-Tag in partie.html: Welle 2 hat dort je Paket Tags ergänzt — Einfüge-Position mit der Basis abgleichen.

### Umfang
**M** — der Bau ist klein, die Tabellen-Arbeit (Sätze mit Quellen-Disziplin, ~25–35 Einträge) ist der eigentliche Aufwand.

---

## 4. C4 = P3 — Match Report (Post-Game-Show)

### Abnahme (Plan P3 + Addendum-Schärfung)
- Bei Partieende ersetzt eine Vollansicht das kleine Nachspiel-Blatt: Sieger-Bühne mit Commander-Art, Zugzahl, Spieldauer, Endbilanz je Sitz (Leben, Commander-Schaden erlitten/ausgeteilt), Schlüsselmomente (erster Commander-Cast, erste Eliminierung, größter Stack, Lethal-Moment), „Erzfeind der Partie" (Paar mit dem höchsten ausgeteilten Commander-Schaden, exakt aus der Matrix), Buttons: Rematch (existiert), „Replay an Moment X", Export (dockt an #1929-Export an).
- Platzierungen jenseits des Siegers und Verlustgründe werden **nicht** erfunden: Ausscheide-Reihenfolge nur, soweit aus Frames ableitbar, sonst „not recorded" (A-22-Grenze, #1905).

### IST (verifiziert)
- `#postgame-sheet` existiert im `#side`-Aside (partie.html Z. 64); `renderPostgameSheet` (partie.js Z. 2656 ff.) rendert heute Daten-Klasse, Ausgang, Züge, Bridge-Qualifikations-Status u. a.
- Endpunkt `/api/games/{id}/postgame` (`postgame.summarize_game_for_postgame`) liefert: `winner_seats`, `table_seats` (seat/deck_id/commanders/pilot), `total_turns`, `duration_seconds`, `outcome`, Fokus-Sitz-Aktivität (`cards_drawn/cast`, `human_clicks`). **Nicht** enthalten: End-Leben/End-Commander-Schaden je Sitz.
- Endbilanz-Quellen im Client: Der letzte Frame trägt Leben je Sitz; Commander-Endstand steht nur im **letzten Live-Frame** (`frame.commanders`) — nach dem Laden einer beendeten Partie aus der Liste existieren nur Public-Frames ohne dieses Feld (s. §2-Grenze). Ausscheide-Reihenfolge ist aus den Public-Frames ableitbar (`lost`-Flips je Sitz, Muster wie in der #1975-Platzierungs-Analyse bewiesen).
- Moment-Klassifikation: `classifyLogEntry` (board_ux.js, in der Basis durch #1943 erweitert und geteilt) + #1951-Recap-Trigger (nur publizierte Größen: Kampfschaden ≥15, Stack ≥3 + Cast, Eliminierung, Permanent-Verlust ≥4) existieren in der Basis — **P3 nutzt diese Klassifikation, es wird kein zweiter Klassifikator gebaut** (ausdrückliche #1951-Auflage).
- #1953 (Director) hat bereits eine Kurzbilanz + Lebenskurve für den Follow-Modus — das ist **nicht** der Match Report (anderer Modus, andere Fläche); C4 baut auf `#postgame-sheet`, die Director-Bilanz bleibt unberührt.

### Bau-Scope
- `renderPostgameSheet` wird zur Vollansicht ausgebaut (Übernahme-Klasse/Overlay über dem Tisch statt Rail-Blatt): Sieger-Bühne (Commander-Art aus den vorhandenen Bild-URLs, Name, Zugzahl, Dauer), Endbilanz-Tabelle je Sitz (End-Leben aus letztem Frame; Commander erlitten/ausgeteilt aus dem Commander-Endstand; Ausscheide-Reihenfolge aus `lost`-Flips mit ehrlichem „not recorded", wo nicht ableitbar).
- **Commander-Endstand ehrlich beschaffen:** Beim Übergang live→beendet friert der Client den letzten Live-Frame-Commanderstand in `state.postgame` ein (reine Client-Persistenz des bereits publizierten Stands, kein neuer Datenweg). Wurde die Partie nie live gesehen (aus der Liste geöffnet), zeigt die Bilanz an dieser Stelle „not recorded" — kein Nachladen erfundener Werte, kein Server-Bau in C.
- Schlüsselmomente: Ableitung ausschließlich über die geteilte Klassifikation + #1951-Trigger-Größen aus Frames/Verlauf; jeder Moment ist ein Sprungziel („Replay an Moment X" = vorhandener `go(index)`-Pfad + Replay-Verfügbarkeits-Regeln aus `StudioReplay`).
- Erzfeind-Zeile nur, wenn der Commander-Endstand vorliegt; sonst fehlt die Zeile (kein Ersatz aus Lebens-Deltas — Gesamtschaden jenseits Commander-Schaden ist nicht Frame-publiziert und wird nicht als exakte Zahl dargestellt, Addendum §3/P3).
- Export-Button dockt an den #1929-Export an (liegt als PR #1990 + gestapelter Button-PR vor — Anschluss an dessen Endstand, nicht an den Alt-Stand).

### Frontend/Bridge-Grenze
Reines Frontend auf Postgame-Endpunkt + geladenen Frames. [BRIDGE] bleibt: Platzierungen/Verlustgründe als Engine-Fakt (A-22), Keyframe-Timeline (MP-29/#1954). Beides wird im Report als Grenze sichtbar, nicht übermalt.

### Dateien (IST)
`partie.js` (renderPostgameSheet Z. 2656 ff., Postgame-Ladepfad, Live→Ende-Übergang), `partie.html` (`#postgame-sheet`), `partie.css`; `postgame.py` **nur lesend** (Felder reichen; falls ein Feld fehlt: Befund, kein stiller Backend-Bau — der Commander-Endstand ist per Scope-Entscheid Client-Sache, s. o.).

### Kollisionen
- #1951 (Recap-Rail) und #1953 (Director) sind Basis und Nachbarn — C4 teilt deren Klassifikation/Trigger, baut aber keine zweite Rail-Logik.
- #1929-Export (Queue-Lane, PRs offen) — Anschluss-Fläche `experiments.js` ist SIMULATE; der Postgame-Export-Button verlinkt nur, er baut den Export nicht nach.

### Umfang
**M**.

---

## 5. C5 = P4 — Replay als Ereignis-Film

### Abnahme (Plan P4 + Addendum-Schärfung Pr-4)
- Die `#replay-timeline`-Region wird ein Ereignis-Index: Filter-Chips (All / Spells / Combat / Deaths / Commander / Mana), jeder Eintrag benennt **Karte + Akteur**, Hover zeigt die Karten-Vorschau, Klick springt zum Frame; Tastatur ↑/↓ läuft durch die (gefilterten) Ereignisse.
- Einträge ohne erkennbare Karte erscheinen als das, was sie sind (Phasen-/System-Ereignis) — keine geratenen Namen.

### IST (verifiziert)
- **Eine Meilenstein-Timeline existiert bereits:** `renderReplayTimeline` (partie.js Z. 3191–3245) rendert Zug-Chips + Eliminierungs-Chips (max. ~18, gleichmäßig gesampelt), Klick → `go(index)`. Das ist die Basis, kein Neubau.
- `replay.js` (`StudioReplay`) liefert reine Helfer: `isPass/isMinor/clampIndex/isReplayAvailable/listTurns/stepForward/stepBackward/jumpToTurn/prevTurn/nextTurn` — kein Ereignis-Index-Modell.
- Die Ereignis-Klassifikation pro Frame existiert im Log-Render (partie.js Z. 3097 ff.): `StudioBoardUX.classifyLogEntry(frame, ansText, state.facts)` → `info` mit u. a. `cardName`, Klasse, `collapseKey`; Log-Einträge sind bereits klickbar (Frame-Sprung) und haben Zoom-Buttons (`log-card-btn`). **Der Index ist eine zweite Sicht auf dieselbe Klassifikation** — Klassifikation wird wiederverwendet, nicht dupliziert.
- Verfügbarkeits-Regel bleibt: Replay nur bei beendeten Partien bzw. KI-gegen-KI (Hidden Information, `isReplayAvailable`).

### Bau-Scope
- Neues reines Modell in `replay.js`: `buildEventIndex(frames, classifyFn, facts)` → flache, sortierte Ereignis-Liste `{frameIndex, kind, label, cardName, seat}` aus derselben Klassifikation wie das Log; Filter-Klassen als Konstanten (spell/combat/death/commander/mana/other aus den `classifyLogEntry`-Klassen abgeleitet — Mapping beim Bau gegen den Basis-Stand von `classifyLogEntry` verifizieren, inkl. #1943-Erweiterungen).
- UI in `partie.js`: Die Timeline-Region bekommt zwei Modi bzw. eine erweiterte Form — Meilensteine bleiben die Kompakt-Ansicht; der Index ist die aufklappbare Voll-Ansicht mit Filter-Chips, Einträgen (Karte + Akteur + Zug), Hover-Zoom (Bestands-`bindCardZoom`/`showCardZoom`-Pfad) und ↑/↓-Navigation im gefilterten Strom (Fokus-Modell an der Region, keine globalen Tasten-Konflikte mit den Bestands-Replay-Tasten).
- Lange Partien (1.000+ Frames): Index wird aus den bereits geladenen Frames gebaut (kein Netz), Rendern gedeckelt/gruppiert wie die Log-Runs (Bestands-Muster `logRuns`-Kollaps), damit die Seite nicht an der Liste stirbt.

### Frontend/Bridge-Grenze
Reines Frontend über bereits geladene Frames + Verlauf. Keine Bridge, kein neuer Server-Weg. Grenze: Im Public-Frame sind Ereignisse nur so benennbar, wie es Antwort-Text + Klassifikation hergeben (keine Objekt-IDs → Hover-Zoom per Kartenname, wie im Log heute).

### Dateien (IST)
`replay.js` (vom English-Merge und von **keinem** Welle-Branch angefasst — sauberste Datei der Tranche), `partie.js` (renderReplayTimeline Z. 3191 ff. + Tastatur-Pfad), `partie.html` (`#replay-timeline` Z. 52 existiert), `partie.css` (`.timeline-chip` existiert).

### Kollisionen
- Geringste Kollision der Tranche: Nur `partie.js`-Regionen, die sonst kein C-Paket anfasst. **Kann parallel zu C1–C4 auf der Basis laufen** (eigener Branch, Merge-Reihenfolge trotzdem seriell).
- #1953 (Director/Follow) teilt den Frame-Lauf, nicht die Timeline-Fläche.

### Umfang
**M**.

---

## 6. C6 = N3a-Rest — Stack-Hover hebt die Quell-Karte hervor (Mikro-Paket)

### Was Welle 2 schon enthält (geprüft — deshalb „Rest")
- **#1943 (MP-18) liefert den Ereignis-Flash, nicht den Rail-Hover:** Der Ticker verankert Ereignisse u. a. über `[data-object-id]`/`[data-stack-object-id]` und lässt Karten 300 ms aufblitzen (classifyLogEntry-geteilt). Das ist Aktions-Feedback, keine Stack-Lesbarkeit.
- **Auf main schon da:** Rail-Einträge tragen `data-stack-object-id` (renderStackRail, partie.js Z. 2549 ff.), einen Controller-Text („Source / controller: …"), eine Ziel-Zeile („Target: …" bzw. ehrlich „no target published" aus `annotateStackRail.targetsPublished`) und Zoom per Klick. `play_p1a.buildStackRail` liefert `objectId` je Eintrag.
- **Fehlt exakt:** (1) Hover/Fokus auf einem Rail-Eintrag hebt die **Quell-Karte auf dem Brett** hervor (Join über `object_id` — Board-Tiles tragen `data-object-id` nur im Live-Frame); (2) Controller als Sitz-**Chip** statt nur als Textzeile; (3) Aufklapp-Vollansicht der Rail bei vielen Einträgen (Arena-Muster gegen endlose Liste).

### Bau-Scope
- Hover/Fokus-Handler an den Rail-Zeilen: Gegenstück per `data-stack-object-id` → `[data-object-id]` auf dem Brett suchen und Hervorhebungs-Klasse setzen (entfernen bei Blur/Mouseleave); kein Treffer (Quelle nicht auf dem Brett / Replay ohne IDs) → keine Hervorhebung, kein Fehler.
- Controller-Chip an der Eintrags-Kopfzeile (Sitz-Farbe/`seatName` aus den Rail-Daten).
- „Expand"-Umschalter an der Rail: Vollansicht als breite Liste mit denselben Einträgen (kein zweites Datenmodell), ab ~8 Einträgen angeboten.

### Frontend/Bridge-Grenze
Reines Frontend; Join nur über publizierte `object_id`. Im Replay-Frame (Namen statt IDs) ist der Join ehrlich unmöglich — dort bleibt es bei Zoom + Text (Bestand).

### Dateien (IST)
`partie.js` (renderStackRail Z. 2470–2558 auf main; in der Basis zusätzlich von #1952 angefasst — `noteScaleFrame`-Nachbarschaft beachten), `play_p1a.js` (buildStackRail, nur lesend), `partie.css`.

### Umfang
**S**. Reihenfolge: nach C1 (gleiche partie.js-Gegend wie der Tisch-Render), als eigenes Mikro-Paket.

### N3b — VERDIKT (nicht in den Bau-Scope)
Ziel-Pfeile **vom Stack-Eintrag zu seinen Zielen** sind **nicht baubar**: Das #1933-Audit (Q8) hat festgestellt, dass Stack-Einträge nur `object_id`/`name`/`controller_id` publizieren — `targetIds[]` fehlt; die Rail zeigt Ziele heute nur, wo sie als Text publiziert sind (`targetsPublished`), ohne auflösbare Ziel-Objekte für Pfeil-Endpunkte. Das ist eine Bridge-Erweiterung und liegt bei MP-09/#1902 als [BRIDGE]-Punkt. **N3b wird in Tranche C nicht gebaut und nicht als Teil von C6 versprochen**; die Extraktion §2.1 (Forge-Pfeile) ändert an dieser Datenlage nichts — wo keine Ziele publiziert sind, werden keine Pfeile erfunden.

---

## 7. Kollisions-Matrix (Kurzform)

| Fläche | C1 | C2 | C3 | C4 | C5 | C6 | Welle-2-Basis | Claude 1c |
|---|---|---|---|---|---|---|---|---|
| `cardTile`/`permanentTile` | ● | | ● | | | | #1935/#1938 (grouped/Badges) | ● (damage pill) |
| `seatPanel`/Sitzkopf | ● | ● | | | | | #1947/#1948/#1952/#1942 | ● (plates) |
| `board_ux.js` | | ● | | (teilt Klassifikation) | (teilt Klassifikation) | | #1942/#1943/#1947–#1953 | ○ |
| `renderCombatPreview` | ● | | | | | | — (kein Welle-Branch) | ○ |
| `renderStackRail` | | | | | | ● | #1952, #1943 (Anker) | ● (stack rail) |
| `renderPostgameSheet` | | | | ● | | | #1951/#1953 (Nachbarn) | ○ |
| `replay.js`/`renderReplayTimeline` | | | | ○ (Sprungziele) | ● | | — | ○ |
| `partie.html` Script-Tags/Regionen | ○ | ● | ● | ○ | ○ | | alle Wellen | ● |
| `partie.css` | ● | ● | ● | ● | ● | ● | Blöcke an dokumentierten Positionen (#1948 Dateiende, #1947 nach `.cmd-dmg-chip`, #1942 vor `.table-mode-bar`) | ● |

● = schreibt, ○ = berührt/liest.

---

## 8. Bau-Reihenfolge (Empfehlung)

1. **Integrations-Basis** (§0.3) herstellen und grün verifizieren — Voraussetzung für alles.
2. **C1 (N1+N2)** — Owner-Kern (Schaden/HP-Lesbarkeit), setzt die Sitzkopf- und Tile-Grammatik, auf der C2/C3 aufbauen.
3. **C2 (P2)** — gestapelt auf C1 (gleicher Sitzkopf).
4. **C6 (N3a-Rest)** — Mikro-Paket, nach C1 in dieselbe partie.js-Gegend; kann zwischen C2 und C3 laufen.
5. **C3 (N4)** — nach C1 (cardTile steht), eigener Modul-Schnitt; der `images.py`-Anteil ist der einzige Python-Commit der Tranche und wird separat reviewt.
6. **C4 (P3)** — nach C2 (Commander-Grammatik + Radar-/Matrix-Sprache stehen), nutzt #1951/#1953 aus der Basis.
7. **C5 (P4)** — dateiunabhängig (replay.js), jederzeit parallel auf der Basis baubar; Merge in den Stapel zuletzt, um partie.js-Konflikte klein zu halten.

Jedes Teilpaket: bauen → Fresh-Eye-Review → fixen → Draft-PR offen lassen (Haus-Regel). Keine Browser-/Screenshot-Abnahme auf dieser VM möglich (headless) — DOM-Verifikation per Node-Harness, in jedem PR ehrlich vermerkt.

---

## 9. Offene Punkte — Owner-/Lead-Wort nötig VOR dem Bau

1. **Claudes Tisch-PR (sein Prompt-Punkt 1c) vs. Tranche C — die größte offene Flanke.** Sein Auftrag beschreibt Sitzplatten mit Leben/Poison/Commander-Chips+Matrix, „damage as a red pill", ×N-Stapel, Stack/Log-Rail und Turn Torch als **einen** PR. Das ist flächengleich mit C1 (N1a = seine damage pill), C2 (seine Matrix-Chips), C6 (seine Stack-Rail) und mit Welle-2-Bestand (#1947 = seine turn torch, #1935/#1938 = sein ×N-Stapel). Die Hands-off-Regel schützt #1936/#1942/#1947 vor Doppelbau, aber P2/P3/P4/N1/N2/N4 sind per Moritz' Reihenfolge Muse-Fläche. **Es braucht ein Lead-Wort, wer `seatPanel`/`renderStackRail` in den nächsten Wochen besitzt**, sonst bauen zwei Lanes dieselben Platten. Empfehlung dieses Scopes: C bleibt bei Muse (so beauftragt), Claudes 1c wird auf das beschnitten, was C nicht abdeckt (Tisch-Layout/Sitzgeometrie als Schale), oder er wartet die C-Übergabe ab. Zum Zeitpunkt dieses Scopes existiert auf origin **kein** neuer Claude-Tisch-Branch (nur `feat/deckbau-redesign` für seine 1b) — das Fenster zur Klärung ist offen.
2. **Getappt-Variante B (Arena-Teilrotation statt 90°)** ist weiter ein offener Owner-Entscheid (Extraktion §4.3). Claudes Prompt schreibt „90° tap" (= Variante A = Bestand). C fasst die Tap-Darstellung nicht an; bis zum Owner-Wort bleibt A. Kein Blocker für C, aber nicht still in einem C-Paket mitentscheiden.
3. **N4-Wortlaut-Disziplin:** Die Erinnerungs-Sätze sind eine handgepflegte, englische Referenz-Tabelle (CR-Glossar-Anlehnung) — kein lokaler Datenbestand (s. §3). Lead muss diese Form (statische Tabelle im Frontend, als Reminder gekennzeichnet) einmal abnehmen; ebenso den Mini-Python-Anteil (`public_card` liefert die vorhandene `keywords`-Spalte mit aus — Read-only, kein Schema, keine Bridge). Ohne dieses Wort startet C3 nicht.
4. **P3-Platzierungs-Ehrlichkeit:** Der Match Report zeigt Ausscheide-Reihenfolge aus Frame-`lost`-Flips und sonst „not recorded" (A-22 bleibt Bridge). Falls der Owner stattdessen gar keine Reihenfolge-Anzeige will (vgl. die offene §4.7-Frage aus Welle 2 zu #1942/#1953: Platzierungs-Anzeige ohne Engine-Daten), ist das vor C4 zu sagen — C4 baut sonst mit der ehrlichen Unknown-Form wie #1942/#1953.
5. **P2 im Replay:** Radar/Matrix sind live-only, weil `frame.commanders` nur im Live-Frame existiert. C akzeptiert das als Grenze. Will der Owner Commander-Verläufe auch im Replay, ist das ein Server-/Bridge-Thema außerhalb von C — nicht still in C4/C5 hineinziehen.
6. **Kein Owner-Wort nötig** (hier nur festgehalten): N2-Strings sind nach dem English-Merge bereits englisch; C schreibt Neues nur englisch. Der im IST gefundene deutsche Rest „oben" an der Stack-Rail (partie.js, Top-Pill) gehört zu Claudes 1a-Restliste, nicht in C.

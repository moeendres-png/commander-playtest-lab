# Hearthstone × MTG Arena — Extraktion für Commander Studio

**Art:** Recherche- und Extraktions-Ergebnis (kein Code, keine Einreichung). **Stand:** 2026-11-29.
**Auftrag:** Owner, 2026-11-29 01:39 — „alles extrahieren was geht", Fokus Aussehen/Feel, Interaktionen, Karten-Lesbarkeit, Leben/HP/Schaden-Anzeige; gerne auch Code-Quellen.
**Geprüft gegen:** Repo-Code auf `origin/main` = `0a4e09b5a` (Clone `~/workspace/projects/cpl-easytest`) plus die lokal gebauten Welle-1-Branches (MP-01/12/16/21/27). Ergänzt den Bold-UX-Plan (`bold-ux-plan.md`, Vorschläge P1–P4, B1–B5, S1–S2, X1–X2) und die MP-Pakete der Gemini-Synthese.

**Ehrlichkeits-Vorbemerkungen (wichtig, bevor jemand Zahlen übernimmt):**
- Blizzard hat **keine** Animations-Timings, Shake-Schwellen oder Shake-Amplituden veröffentlicht. Die zwei kanonischen GDC-Talks (Sakamoto, UI, GDC 2015; Dodds, Design, GDC 2014) enthalten Prinzipien, keine Frame-Zahlen. Jede konkrete HS-Zahl im Netz wäre Erfindung — unten stehen nur belegte Prinzipien plus eine branchenübliche Timing-Tabelle aus Sekundärquellen (als solche markiert).
- **Hearthstone hat keine Schadens-Vorschau am Ziel** (kein „30 → 22"-Ghost). Nur roter Pfeil + Highlight + gesprochene Fehlerzeile. Unsere Kampf-Vorschau (#1827) ist HS/Arena hier bereits voraus — das ist unser Vorsprung, kein Rückstand.
- Arena hat **keine belegte Lebenspunkte-Vorschau als Zahl** und **keine belegte Buff/Debuff-Farbkodierung** der P/T-Zahlen. Belegt sind: Auto-Tap-Hover-Vorschau, Angriffspfeile rot (ungeblockt) / gelb (geblockt), Keyword-Icons + Erklär-Hanger, Schaden als optisch reduzierte Toughness (bei uns per Guardrail #1977 sogar verboten, s. 3.3).

---

## 0. Unser IST in einem Absatz (damit „übernehmen" ehrlich bleibt)

Vorhanden und **nicht** neu zu erfinden: kurvige SVG-Ziel-/Kampf-Pfeile (#1821, `partie.js: appendCurvedArrow`, `drag_target_ux.js: computeCurvedArrowPath`), Pointer-Drag für Hand + Permanents (`bindPointerDrag`, `StudioDragTargetUX.classify*Drag`), Board-Klick-Modell (`boardclick.js`), Kampf-Vorschau mit Sitz-Lebens-Pill („→ 27 (−13) 💀", `combat_preview_ux.js: evaluateCombatPreview` → `seatEffects`) und Kreaturen-Ergebnis-Badges („Stirbt/Überlebt/Offen"), Commander-Schaden-Chips mit Warn-/Lethal-Stufen (`board_ux.js: buildCommanderMatrix`, `commanderDamageLevel`; gerendert in `partie.js: commanderLine`), Lebens-Gefahrenstufen (warn ≤ 10, kritisch ≤ 5, `board_ux.js: lifeStatus`, Rahmen-Glow in `partie.css`), Hand-Klassifikation spielbar/blockiert mit Sperrgrund + Mana-Vorschau (`hand_ux.js: classifyHandCards`, `buildManaPreview`, `buildBlockReason`), Auto-Pay-Plan + Z-Cancel (MP-21, Welle 1 lokal), Karten-Zoom mit Oracle-Text/Kosten/Sperrgrund (`partie.js: bindCardZoom`, Fakten aus `state.facts` = Scryfall-Snapshot), Stack-Rail mit Ordnungsnummern + Ziel-Text, wo publiziert (`board_ux.js: annotateStackRail`), Icon-Log mit Trigger-Kollaps (`classifyLogEntry`), Token-Aggregation zu einem Tile mit großer Zählzahl (`partie.js: grouped`, Owner-Vorgabe), MP-12-Animations-Pipeline (FLIP-Moves + Enter-Crossfades, Layer-Cap 20, Tempo-Stufen, Reduced Motion; `motion.js` im Welle-1-Branch), MP-16-Audio (4-Bus-Matrix, synthetisiert, `audio_ux.js` im Welle-1-Branch), MP-27 Scale Theatre (Gewichtsklassen, STACK WAR, Mega-Treffer-Schockwelle; Welle 1 lokal).

**Frame-Datenmodell (die harte Grenze jeder Skizze unten):**
- **Live-Frame aus `pilot_state`** (eigene Partie): Spieler mit `life`, `poison_counters`, `hand_count`, `library_count`, `has_lost`; Permanents mit `object_id`, `name`, `tapped`, `power`, `toughness`, `damage`, `counters`; `commander_status` (Casts + Kampfschaden je Commander an jeden Spieler); Stack-Objekte mit `controller_id`; `legal_options` + `decision_class` + `prompt`/`source`.
- **Öffentlicher/Replay-Frame** (`games.py: _player/_permanent`): nur Namen — Permanents ohne `object_id`, Stack = Namensliste, Kampf aus Antwort-Texten geparst (`_parse_combat_declaration`). Alles, was Objekt-Identität braucht (FLIP, Pfeile auf konkrete Karten), geht **nur** im Live-Frame; im Replay ehrlich auf Crossfade/Text zurückfallen.
- **Nicht publiziert (= Bridge-Grenze, #1933-Audit):** `attachments[]`, `owner_id`, `summoningSickness`, Mana-Farben je Land (MP-15), Stack-Struktur-Felder (Ziele nur teilweise: `targetsPublished`-Flag in der Rail), geänderte Manakosten, echte Keyword-Liste je Permanent (nur Oracle-Text der Karte ist da).

---

## 1. AUSSEHEN & FEEL

### 1.1 Physicality-Light: Drag-Tilt, Arc-Flug, Squash, Thump
- **(a) Vorbild:** Hearthstone — Karten kippen/swooshen beim Halten und Spielen (Neigung geschwindigkeitsgekoppelt), Diener „slammen" aufs Board, Board „thump"t bei Treffern. Prinzip aus Sakamoto GDC 2015 („our game is UI", Physicality statt Flat Design). Quellen: https://www.gamedeveloper.com/design/video-designing-an-immersive-user-interface-for-i-hearthstone-i- · https://en.wikipedia.org/wiki/Hearthstone · Sekundär-Analyse: https://github.com/corycunanan/optcg-sim/blob/HEAD/docs/research/CARD-GAME-UX-RESEARCH.md
- **(b) Unser IST:** `bindPointerDrag` bewegt die Karte starr mit dem Cursor; MP-12 (`motion.js`) animiert nur FLIP-Moves + Enter-Crossfades nach dem Render. Kein Tilt, kein Bogen, kein Landungs-Feedback.
- **(c) Frame:** Reine View-Schicht, keine Daten nötig.
- **(d) Skizze:** In MP-12 ergänzen: Drag-Tile bekommt `rotate(∝ horizontale Pointer-Geschwindigkeit, gedeckelt ±8°)` + Schatten-Wachstum; beim Loslassen/Spielen Arc-Flug zum Ziel (`y = h·4·t·(1−t)`, 250–350 ms) statt gerader FLIP-Linie; beim Landen Squash `scaleY .9` für ~60 ms + optionaler Thud über MP-16 (`damage`-/`play`-Event mit kleiner Intensität). Alles nur transform/opacity, Reduced-Motion = Dauer 0 (MP-12-Regeln gelten weiter).
- **(e) Aufwand:** M. **(f) Zuordnung:** Erweiterung zu **MP-12** (Welle 1) — als Folge-Commit nach dessen Review, nicht in Welle 2 mischen.
- **Multiplayer-Grenze:** Keine — Feel gilt am eigenen Sitz; fremde Aktionen bekommen nur die kleine Variante (kein Tilt an fremden Karten, die man nicht zieht).

### 1.2 FLIP für Zonenwechsel aus dem Frame-Diff
- **(a) Vorbild/Technik:** FLIP (First–Last–Invert–Play) ist die Standardtechnik, Zustands-Renderer trotzdem fließen zu lassen; View Transitions (`document.startViewTransition`) automatisieren sie snapshot-basiert. Quellen: https://sparelightstudio.com/posts/view-transitions/ · https://www.css-animation.com/performance-budgeting-gpu-architecture/compositor-only-property-optimization/flip-technique-for-layout-animations/
- **(b) Unser IST:** MP-12 macht FLIP bereits für Board-Tiles (`#table [data-object-id]`, Capture vor Render → `playSnapshot` nach Render). Hand-Fächer ist MP-02/#1897 (Kimi-Lane, nicht anfassen). Zonenwechsel Hand→Board und Stapel-Wachstum sind noch nicht als Bewegung lesbar (Karte „ist plötzlich da").
- **(c) Frame:** Objekt-Identität nur im Live-Frame (`object_id`); im Replay-Frame keine IDs → dort ehrlich nur Crossfade.
- **(d) Skizze:** MP-12-`playSnapshot` um Enter-Quelle erweitern: Taucht ein `object_id` neu auf dem Board auf, das im vorherigen Frame in der eigenen Hand war, startet die FLIP-Bahn an der Hand-Position (Hand-Tile-Position messen, solange sie existiert). Stapel-Wachstum (×N → ×N+1): Badge-Zahl tweenen + Tile kurz skalieren („Pop"), statt still zu tauschen.
- **(e) Aufwand:** M. **(f) Zuordnung:** **MP-12**-Erweiterung; Hand-Seite hängt an **MP-02/#1897** (erst nach dessen Landung verdrahten).
- **Multiplayer-Grenze:** Fremde Hände sind verdeckt (nur `hand_count`) — dort ist kein Von-der-Hand-Flug zeigbar; ehrlich: Gegner-Karten erscheinen per Crossfade am Board, eigene fliegen.

### 1.3 Feedback skaliert mit Ereignisgröße (Hit-Stop, gedeckelter Shake-Ersatz)
- **(a) Vorbild:** HS — Board bebt bei „massive spike of damage" und Heldentod; Intensität skaliert mit Treffergröße; Shake ist abschaltbar. Keine publizierten Schwellen (s. Vorbemerkung). Juice-Regelwerk (Hit-Stop 40–80 ms nur Akteure, Trauma-basierter Shake, Amplitude ∝ Trauma², gedeckelt): Sekundärquellen https://github.com/jangles-byte/atelier/blob/HEAD/skills/motion/references/principles.md · Shake-Belege: https://en.wikipedia.org/wiki/Hearthstone · https://hearthstone.blizzard.com/en-us/news/23239995 (Patch 16.2: Shake-Reduktion als Tuning-Größe belegt)
- **(b) Unser IST:** MP-27 (Welle 1) hat bereits die Mega-Treffer-Schockwelle (Canvas-Ring, ≥15 Lebensverlust oder ≥10 neue Permanents, Reduced-Motion-sicher) und verbietet sich Vollbild-Shake selbst (Guardrail #1977 Eintrag 5: lokaler Ring ist der erlaubte Ersatz).
- **(c) Frame:** Lebens-Deltas aus Frame-Differenz ableitbar (MP-27 tut es schon); kein neues Feld nötig.
- **(d) Skizze:** MP-27 um zwei Stufen ergänzen: mittlere Stufe (≥8 Schaden an einem Sitz in einem Frame-Schritt) = kurzer Hit-Stop der Board-Animation (nur Akteure, 40–60 ms) + Zahlen-Puls (s. 3.1); große Stufe bleibt die Schockwelle. Kein Vollbild-Shake (Guardrail), Intensität immer an echte Deltas gebunden.
- **(e) Aufwand:** S–M. **(f) Zuordnung:** **MP-27**-Erweiterung (nach Welle-1-Review).
- **Multiplayer-Grenze:** Bei 6 Sitzen feuern Großereignisse öfter — Schwellen sind pro Sitz und pro Frame-Schritt, nicht global, sonst Dauerbeben.

### 1.4 Leben tweenen + Ghost-Verlust-Balken
- **(a) Vorbild:** Kampfspiel-/TCG-Konvention (in der Juice-Literatur als Standard beschrieben): Zahl zählt sichtbar zum neuen Wert, ein verzögerter „Ghost"-Wert zeigt kurz, wie viel verloren ging. HS aktualisiert die rote HP-Zahl sofort zum Aufprall (mit schwebender Zahl, s. 3.1) — Tween/Ghost ist die ruhigere, bei 6 Sitzen besser lesbare Variante desselben Prinzips.
- **(b) Unser IST:** `seatPanel` tauscht die Lebenszahl hart beim Render; Änderung ist nur über Log/Zahlvergleich erkennbar.
- **(c) Frame:** `life` je Frame publiziert; Delta aus Store-Diff (MP-01) ableitbar.
- **(d) Skizze:** Lebenszahl im Sitzkopf: bei Änderung 300 ms von alt → neu zählen (WAAPI/`requestAnimationFrame`, tabular-nums sind schon gesetzt), dazu ein Ghost-Chip „−7" / „+4" (grün bei Heilung), der nach ~1,2 s ausblendet — kombiniert mit 3.1 als dessen sitzbezogene, ruhige Form. Reduced Motion: sofortiger Tausch, Ghost bleibt (keine Bewegung).
- **(e) Aufwand:** S. **(f) Zuordnung:** Neu, klein — mit **P2** (Sitzplatten) bündeln.
- **Multiplayer-Grenze:** Keine; pro Sitz lokal.

### 1.5 Sound an semantische Events, Intensität ∝ Ereignisgröße
- **(a) Vorbild:** HS — jeder Diener hat Play/Attack/Death-Sounds, jeder Zauber eigene Cast-/Impact-Sounds, Fehler werden gesprochen statt nur gezeigt. Balatro-Prinzip: Tonhöhe/Volumen synchron zur Ereignisgröße. Technik ohne Assets: WebAudio-Synth (Click = Triangle 600→150 Hz, 20 ms; Thud = tiefe Sine + Noise-Burst). Quellen: https://en.wikipedia.org/wiki/Hearthstone · SFX-Extrakt: https://sounds.spriters-resource.com/pc_computer/hearthstone/asset/396767/ · Synth-Rezepte: https://www.miguelito.dev/writing/zero-kb-web-audio · https://www.cssplayground.com/blog/web-audio-api-ui-sound-effects-and-synthesizer-chimes-guide/
- **(b) Unser IST:** MP-16 (`audio_ux.js`, Welle 1) synthetisiert bereits 12 Sounds auf 4 Bussen (Silent/Murmur −12 dB/Sitz −6 dB/Vordergrund 0 dB mit Ducking), Ereignisse aus Frame-Fakten + `classifyLogEntry`. **Lücke:** Intensität ist fix je Ereignisart, nicht ∝ Schadenshöhe.
- **(c) Frame:** Schadenshöhe aus Frame-Deltas ableitbar (wie 1.3).
- **(d) Skizze:** `play`-Aufrufe um `{amount}` erweitern: Volumen/Pitch des Impact-Sounds skaliert in 3 Stufen (klein/mittel/groß) mit dem Delta; Fehler im Prompt bekommen einen eigenen, leisen Negativ-Klang statt Stille (HS-Fehlerstimme als Prinzip, nicht als Stimme). Keine neuen Dateien, keine Assets.
- **(e) Aufwand:** S. **(f) Zuordnung:** **MP-16**-Erweiterung.
- **Multiplayer-Grenze:** Murmur-Gate existiert genau dafür (fremde Sitze leise) — Skalierung nur im Vordergrund-Bus voll, im Sitz-Bus gedeckelt.

### 1.6 Fremde Aktionen: Mindest-Sichtzeit statt Aufblitzen
- **(a) Vorbild:** Arena-UX-Analysen benennen „Cards flash briefly during opponent plays" als bekannten Arena-Fehler; die OPTCG-Analyse warnt gleichlautend (Gegner-Aktionen zu klein/zu schnell = Haupt-Lesbarkeitsfehler). HS löst es über History-Icons + große Ziel-Pfeile, die der Gegner mitliest. Quellen: https://github.com/corycunanan/optcg-sim/blob/HEAD/docs/research/CARD-GAME-UX-RESEARCH.md (§3 Arena „Known UX Problems")
- **(b) Unser IST:** Casting-Spotlight existiert (`board_ux.js: detectCastingSeat`, Pill „✨ Wirkt: X" + Sitz-Glow); KI-Tempo ist serverseitig (`ai_delay_ms`). Aber: Bei schnellem KI-Tempo kann eine fremde Aktion innerhalb eines Frames durchrauschen; das Log ist der einzige Anker.
- **(c) Frame:** `decision_class`/`source` je Frame publiziert; Spotlight speist sich daraus.
- **(d) Skizze:** Letzte fremde Aktion als „Nachleucht"-Zustand: Casting-Spotlight + Quell-Karte behalten für ~1,5 s eine dezente Markierung, auch wenn der Frame schon weiter ist (reine View-Persistenz im Store, MP-01); dazu der Broadcast-Ticker aus MP-18 als Textform. Kein Server-Eingriff, kein Tempo-Zwang.
- **(e) Aufwand:** S–M. **(f) Zuordnung:** **MP-18** (#1943, Welle 2) — dort als Abnahmekriterium ergänzen.
- **Multiplayer-Grenze:** Genau hier ist Multiplayer der Kern: 5 fremde Sitze erzeugen 5× Aktionsdichte; Nachleuchten gilt immer nur für die **letzte** Aktion je Sitz, nie für alle gleichzeitig.

---

## 2. INTERAKTIONEN

### 2.1 Stack-Hover zeigt Ziel-Pfeile (Forge/Xmage-Muster)
- **(a) Vorbild:** Forge — Hover über einem Stack-Element zeigt Pfeile zu **allen** seinen Zielen, Farbcode rot = Gegner des Controllers, blau = Verbündeter. XMage selbst ergänzte Ziel-Pfeile an Stack-Objekten (Release 1.4.47, Issue #6918). Quellen: https://github.com/card-forge/forge/blob/HEAD/docs/User-Guide.md · https://github-wiki-see.page/m/magefree/mage/wiki/Release-1.4.47
- **(b) Unser IST:** Stack-Rail zeigt Ordnung, Art und Ziel-**Text**, wo publiziert (`annotateStackRail`: `targetsPublished`/`targets`), sonst ehrlich „kein Ziel veröffentlicht". Pfeile existieren für Drag/Kampf, nicht für Stack-Hover.
- **(c) Frame:** **Teilweise ableitbar:** Ziele sind nur publiziert, wo die Bridge sie liefert (Rail-Flag); Ziel-**Objekte** (für Pfeil-Endpunkte) sind im Live-Frame über Namen/IDs auflösbar, im Replay-Frame nur Namen. Wo nichts publiziert ist: keine Pfeile erfinden — Text bleibt.
- **(d) Skizze:** Hover/Fokus auf einem Rail-Eintrag → vorhandenes SVG-Overlay zeichnet Bézier-Pfeile vom Eintrag (bzw. von der Quell-Karte, wenn auflösbar) zu jedem publizierten Ziel (Karte oder Sitzplatte); Farbe nach Freund/Feind relativ zum Betrachter-Sitz (Forge-Regel). Tastatur: Pfeile auch bei Fokus (A11y #1917).
- **(e) Aufwand:** M. **(f) Zuordnung:** Neu — passt zu **MP-18**-Umfeld/Welle 2 als eigenes kleines Paket, weil es die Rail + Overlay teilt.
- **Multiplayer-Grenze:** Bei 6 Sitzen ist „Freund/Feind" betrachterrelativ (FFA: jeder fremde Sitz = Gegner) — Farbregel vereinfacht sich zu eigen/fremd.

### 2.2 Kampf-Paar-Isolation beim Hover + Pfeil-Farbsemantik
- **(a) Vorbild:** Arena — Angriffspfeile **rot = ungeblockt, gelb = geblockt** (auch wenn der Blocker später entfernt wurde). Forge/Neo-Forge — beim Hover über einem Kampfteilnehmer faden die anderen Kampf-Pfeile aus, nur dieses Paar bleibt voll sichtbar. Quellen: https://mtgarena.pro/news/magic-core-set-2019-is-live-in-mtg-arena/ · https://itch.io/devlog/1807270/neo-forge-mtg-1067-pc-mac-linux-and-android-block-arrows-you-can-read-rogue-commander-on-mac-and-linux-and-a-sorted-rogue-deck.amp
- **(b) Unser IST:** Kampf-Pfeile werden für alle Paare gleichzeitig gezeichnet (`partie.js` ab Z. 657: Linien + kurvige Pfeile aus `frame.combat`); Badges „⚔️ Ziel" / „🛡️ Angreifer" als Text auf den Tiles. Bei 4+ Angreifern mit Blockern wird das Linienbündel unlesbar — genau der Forge-Befund.
- **(c) Frame:** `frame.combat.attacks/blocks` publiziert (aus Engine-Antworten geparst, `games.py: _parse_combat_declaration`) — Zuordnung Angreifer↔Blocker↔Ziel vollständig vorhanden.
- **(d) Skizze:** (i) Pfeil-Klassen nach Zustand: ungeblockt = rot/„bad"-Token, geblockt = gelb/„warn"-Token (Arena-Semantik, an unser Token-System angepasst). (ii) Hover/Fokus auf Angreifer, Blocker oder Pfeil → alle anderen Kampf-Pfeile auf 20 % Opazität, Paar bleibt voll; Maus weg → alle zurück. Reine CSS-Klassen auf dem bestehenden Overlay.
- **(e) Aufwand:** S. **(f) Zuordnung:** Neu, klein — mit **MP-13** (#1938, Badge-Grammatik, Welle 2) bündelbar.
- **Multiplayer-Grenze:** Hilft bei uns **mehr** als im Duell: Angriffe verteilen sich auf bis zu 5 Verteidiger; Paar-Isolation ist die einzige Skalierungs-Antwort ohne Regeländerung.

### 2.3 Auto-Pay-Vorschau als Flächen-Highlight (Arena-Auto-Tap-Muster, ehrlich begrenzt)
- **(a) Vorbild:** Arena — Hover über einer Karte vor dem Wirken zeigt, **welche Mana-Quellen der Auto-Tapper tappen würde** (Highlight an den Quellen, vor jeder Bindung); gilt auch für den Auto-Tap-Button bei Sonderkosten. Keine Warn-Dialoge — nur Vorschau + Undo (Z). Quellen: https://devtrackers.gg/magic-arena/p/a807d203-jan-16-1-04-00-patch-notes · https://mtgazone.com/playing-a-match/
- **(b) Unser IST:** Die Rechnung existiert: `hand_ux.js: buildManaPreview` + Auto-Pay-Plan (`state.autoPayPlan`, `nextAutoPayOptionId`); angezeigt wird sie als 💧-Badge „Geplante Mana-Quelle (Vorschau)" an den Quell-Tiles + Text im Zoom. **Lücke:** Badge statt Flächen-Highlight; beim Hover über der Handkarte leuchten die Quellen nicht auf dem Board.
- **(c) Frame:** Der Plan wird aus `legal_options` der Engine abgeleitet (die Seite plant die Zahlung aus angebotenen Optionen) — **keine** Engine-Auto-Tap-Funktion. Ehrliche Grenze: MP-19 (echte Engine-Vorschau) wurde im #1933-Audit verworfen [ENGINE]; unsere Vorschau bleibt als „Vorschau des Seiten-Plans" etikettiert, Z-Cancel (MP-21) ist das Korrektiv wie Arenas Undo.
- **(d) Skizze:** Hover/Fokus auf spielbarer Handkarte → alle im Plan vorgesehenen Quellen bekommen eine Vorschau-Klasse (Puls-Rahmen + 💧), Nicht-Plan-Quellen dimmen leicht; Hover-Ende räumt auf. Verdrahtung über das bestehende Hover-System (`hover()`/`bindCardZoom`-Pfad), Plan aus `buildManaPreview` unverändert.
- **(e) Aufwand:** M. **(f) Zuordnung:** Folge zu **MP-21** (Welle 1) — nach dessen Review als eigenes kleines Paket.
- **Multiplayer-Grenze:** Keine (nur eigener Sitz zahlt).

### 2.4 Auswahl-Entscheidungen als große Karten statt Button-Listen (Discover-Prinzip)
- **(a) Vorbild:** HS Discover — 3 Optionen als **große Karten in der Bildschirmmitte**, Board abgedunkelt, Klick = Wahl, kein Skip. Dasselbe Overlay-Muster für Choose One/Adapt. Mulligan: Karten groß, rotes X toggelt Ersatz. Quellen: https://hearthstone.fandom.com/wiki/Discover · https://www.polygon.com/2015/11/6/9673832/league-of-explorers-hearthstone-adventure-pack · https://hearthstone.fandom.com/wiki/Mulligan
- **(b) Unser IST:** Entscheidungen rendern als Options-**Buttons** in der `#now`-Prompt-Fläche (`prompts.js`, `.human-opt`), Ziele per Board-Klick (gut), aber Modi/Auswahl/Zielmengen sind Textlisten. Mulligan läuft über dieselbe Button-Fläche.
- **(c) Frame:** `legal_options` publiziert die Optionen samt Kartenbezug (Fakten/Bilder lokal vorhanden); Auswahl-Arten sind per `decision_class` unterscheidbar (`mode`, `choice`, `choose_*`, `mulligan`).
- **(d) Skizze:** Für kartenförmige Entscheidungen (Modus-Wahl zwischen Karten/Optionen mit Kartenbild, Mulligan-Hand) ein zentriertes Overlay nach Discover-Muster: Optionen als echte Karten-Tiles (Bild, Name, Oracle-Kurztext), Board abgedunkelt aber sichtbar, Klick wählt, Esc/Zurück nur wo die Engine einen Abbruch anbietet (kein erfundenes Skip — Discover-Regel gilt auch hier: was die Engine nicht anbietet, wird nicht angeboten). Mulligan: Hand groß im Overlay, Klick toggelt „Ersetzen"-Markierung (X-Badge), Bestätigen-Button sendet die eine Engine-Antwort.
- **(e) Aufwand:** M–L (Overlay + zwei Entscheidungs-Klassen zuerst: `mode`/`choice` mit Kartenbezug, dann Mulligan). **(f) Zuordnung:** Neu — Bold-Paket nach Welle 2 (teilt `#now`-Fläche mit **P1**-Fehlerflächen nicht, wohl aber mit MP-10-Step-Stops; Reihenfolge beachten).
- **Multiplayer-Grenze:** Keine (Entscheider ist immer ein Sitz; Zuschauer sehen das Overlay nicht — Hidden-Information-Regel: Overlay nur am entscheidenden Sitz rendern).

### 2.5 Prompt-Disziplin gegen Prompt-Flut (Forge/Xmage-Web-Regeln)
- **(a) Vorbild:** Forge — kein Angreifer-Prompt ohne angreifbare Kreaturen, kein Blocker-Prompt ohne blockfähige; Auto-Target bei genau einem legalen Ziel; Yield-System gegen Trigger-Flut. XMage Nexus — „ein Karten-Pick schließt den Prompt, den er beantwortet; ein Ziel-Prompt ohne legale Karte bietet keine Karte an". XMage Web Client — „every server decision callback has UI" + Playable-Cards-Bar. Quellen: https://github.com/card-forge/forge/blob/HEAD/docs/User-Guide.md · https://github.com/adamychen/xmage-nexus/blob/HEAD/readme.md · https://jacobsabella.com/projects/xmage-web/
- **(b) Unser IST:** Prompts kommen 1:1 von der Engine (`pendingDecision`); Step-Stops (#1900, lokal gebaut) und MP-21-Guard zähmen sie teilweise; Trigger-Kollaps existiert nur im **Log** (×N, #1904 lokal), nicht in der Entscheidungs-Fläche.
- **(c) Frame:** Alles aus `legal_options`/`decision_class` ableitbar. **Hartes Verbot (AGENTS §2):** Keine Antwort darf vorab gesendet oder Optionen herausgefiltert werden, um Legalität zu rekonstruieren. Erlaubt ist nur Anzeige-Ökonomie: Vorauswahl markieren, Gleiches gruppieren, Yield als **explizite Engine-Option** durchreichen (wo sie als Option existiert).
- **(d) Skizze:** (i) Bei genau einem legalen Ziel dieses Ziel visuell vorauswählen (Puls + „Enter bestätigt"), ohne zu senden. (ii) Wiederholte identische Trigger-Entscheidungen in der Prompt-Fläche als ×N-Gruppe mit „Alle gleich beantworten"-Durchreichung nur, wenn die Engine die Folge-Entscheidungen identisch anbietet (nach jeder Antwort neu prüfen — kein Batch-Senden). (iii) Leer-Prompt-Schutz: Bietet eine Entscheidung keine einzige Option mit Karten-/Sitzbezug, zeigt die Fläche den Engine-Prompt-Text statt einer leeren Liste (Nexus-Regel als Anzeige-Regel).
- **(e) Aufwand:** M. **(f) Zuordnung:** Erweiterung zu **MP-10** (#1900-Umfeld) — eigenes Folgepaket, nicht in Welle 2 hineinmischen.
- **Multiplayer-Grenze:** Trigger-Flut skaliert mit Sitzen × Permanents; Gruppierung ist bei uns wichtiger als in allen Vorbildern (alle 1v1).

### 2.6 Stapel-Badge-Interaktion (Forge-Gruppierungs-Regeln)
- **(a) Vorbild:** Forge — identische Permanents kollabieren zu einem Stapel mit Zähl-Badge; Identität = Name, P/T, Counter, Fähigkeiten, getappt, **Schaden**, keine Attachments; Abweichung spaltet heraus. Kampfteilnehmer werden **nie** gruppiert. Klick aufs Badge = alle wählen; Klick auf Einzelkarte = herausspalten; Rechtsklick aufs Badge = Anzahl-Dialog („N deklarieren"). Arena analog: Klick auf die Stapel-**Zahl** adressiert den ganzen Stapel. Quellen: https://github.com/card-forge/forge/blob/HEAD/docs/User-Guide.md · https://mtgazone.com/playing-a-match/
- **(b) Unser IST:** `grouped()` gruppiert nach Name/getappt/P/T/Schaden/Countern (Forge-Identität fast vollständig) und Ziel-/Vorschau-betroffene Karten spalten heraus — aber das ×N-Tile hat `objectId: null` und ist damit **nicht einzeln klickbar**; eine Anzahl-Auswahl existiert nicht.
- **(c) Frame:** Live-Frame hat `object_id` je Exemplar — Gruppenmitglieder sind adressierbar; Replay-Frame nicht (dort bleibt das Tile Anzeige).
- **(d) Skizze:** ×N-Tile klickbar machen: Klick öffnet ein kleines Fan-/Listen-Menü der Exemplare (Bilder + Zustand), Auswahl wie Einzelkarte; bei Angriffs-/Blocker-Entscheidungen zusätzlich „Alle N" + Anzahl-Stepper (1..N) nach Forge-Vorbild, der N Engine-Antworten nacheinander über die bestehenden Options-Pfade zusammenstellt (jede einzeln engine-bestätigt, kein Sammel-Rechtsakt). Kampfteilnehmer-Spaltung existiert schon über die Vorschau-/Ziel-Logik — als Regel festschreiben und testen.
- **(e) Aufwand:** M. **(f) Zuordnung:** Umfeld **MP-05** (#1935, Teil-Aggregation) / MP-27-Folge — eigenes Paket nach Welle 2.
- **Multiplayer-Grenze:** Token-Flut ist ein Commander-Problem (40+ Tokens); Forge-Regeln sind 1v1 erprobt, die Identitäts-/Split-Regeln übertragen sich aber 1:1, weil sie pro Sitz-Board gelten.

### 2.7 Stack-Rail: Kollaps + Groß-Stack-Ansicht (Arena-Muster, an unsere Rail angepasst)
- **(a) Vorbild:** Arena — Stack klappt automatisch ein, wenn er gültige Ziele verdecken würde; sehr großer Stack expandiert in eine zentrierte Vollansicht zum Zielen. Quellen: https://devtrackers.gg/magic-arena/p/657c7027-apr-25-0-14-00-00-patch-notes · https://mtgazone.com/playing-a-match/
- **(b) Unser IST:** Unsere Rail ist eine Seiten-Spalte (verdeckt nichts) — das Arena-Problem haben wir strukturell nicht. Dafür: Lange Stacks (10+ Trigger) sind als Liste schwer zu lesen; ×N-Gruppierung benachbarter identischer Trigger existiert im **Log** (#1904), nicht in der Rail.
- **(c) Frame:** Rail-Einträge publiziert (Name, Art, Controller, Ziele teilweise).
- **(d) Skizze:** Rail-Gruppierung wie im Log (benachbarte identische Fähigkeiten ×N, Schlüssel = Controller + Label + Ziele — dieselbe Regel wie #1904, ehrlich ohne Source-Objekt-ID, weil der Frame keine liefert); ab ~8 Einträgen zusätzlich eine „Stapel groß"-Ansicht (Overlay-Liste mit Zoom je Eintrag, 2.1-Pfeile inklusive).
- **(e) Aufwand:** S–M. **(f) Zuordnung:** **MP-10/MP-18**-Umfeld, kleines Folgepaket.
- **Multiplayer-Grenze:** Stack-Wars sind Commander-Alltag (MP-27 STACK WAR feiert sie sogar) — Gruppierung darf die Reihenfolge nie verstecken: ×N nur für **benachbarte, identische** Einträge, Ordnungsnummern bleiben sichtbar.

### 2.8 Drag ist Komfort, Klick ist Basis — Snap-back statt Fehler
- **(a) Vorbild:** Branchen-Konsens (Cockatrice/Forge/Arena-Hybrid): Drag für einfache Aktionen, Zwei-Klick für komplexe Ziele; Drop auf illegal → Karte fliegt zurück (Snap-back), keine Fehlermeldung. Technik: Pointer Events statt HTML5-Drag&Drop. Quellen: https://github.com/corycunanan/optcg-sim/blob/HEAD/docs/research/CARD-GAME-UX-RESEARCH.md (§12) · Forge/Cockatrice s. Abschnitt 5.
- **(b) Unser IST:** Beides vorhanden (Board-Klick-Modell + Pointer-Drag #1821, Legalitäts-Klassifikation in `drag_target_ux.js: isLegalDropTarget`).
- **(c) Frame:** Legale Ziele aus dem Klick-Modell der offenen Entscheidung.
- **(d) Skizze:** Nur die Lücke schließen: Endet ein Drag auf illegaler Fläche, FLIP-Flug zurück an den Ursprungsplatz (MP-12-Bahn) statt hartem Verschwinden/Zurücksetzen; während des Drags illegale Ziele sichtbar abdimmen (heute: nur legale glühen).
- **(e) Aufwand:** S. **(f) Zuordnung:** **MP-12**-Folge, klein.

---

## 3. ZAHLEN-LESBARKEIT (der Nordstern-Kern: wer macht wie viel Schaden, wer hat wie viel HP)

### 3.1 Schwebende Schadens-/Heilzahlen am Getroffenen
- **(a) Vorbild:** HS — beim Aufprall erscheint die rote Zahl („−8") direkt am Getroffenen und steigt/verblasst; Heilung grün; beide Kampfteilnehmer zeigen ihre Zahl gleichzeitig, das Trade-Ergebnis ist ohne Vorher/Nachher-Vergleich lesbar. Quelle: Sekundär-Spec https://github.com/jcbjcbjc/gamegen-verifier/blob/HEAD/spec/hearthstone.md (§18.2); Verhalten in jedem Gameplay direkt beobachtbar, keine Blizzard-Designnotiz.
- **(b) Unser IST:** **Nicht vorhanden.** Schadens-Ereignisse sind nur über Log-Text, Lebenszahl-Tausch und (bei Großereignissen) MP-27-Schockwelle erkennbar. Das ist die größte einzelne Lesbarkeits-Lücke gegen den Nordstern.
- **(c) Frame:** **Ableitbar:** Lebens-Deltas je Sitz + `damage`-Deltas je Permanent aus der Frame-Differenz (MP-01-Store hält Vorgänger-Frames; MP-27 rechnet schon so). Ehrlich: Die Differenz sagt „−7 Leben in diesem Schritt", nicht „Quelle X" — die Zahl gehört an den **Getroffenen**, nicht an eine erfundene Quelle. Gleichzeitige Mehrfach-Änderungen in einem Frame-Schritt werden als eine Zahl je betroffenem Sitz/Permanent gezeigt (Summe des Schritts), nicht als erfundene Einzeltreffer.
- **(d) Skizze:** Neue View-Schicht über MP-12: Beim Frame-Wechsel für jeden Sitz mit Lebens-Delta und jedes Permanent mit neuem `damage` eine Zahl am Element verankern (`−N` rot / `+N` grün), 900 ms steigen + verblassen (transform/opacity), Reduced Motion: Zahl erscheint statisch und blendet aus. Obergrenze: max. ~8 Zahlen gleichzeitig, Rest wird zur Sitz-Summe zusammengefasst (6-Sitz-Sturm-Schutz). Kein Eingriff in Render-Pfad (Overlay wie die Pfeile).
- **(e) Aufwand:** M. **(f) Zuordnung:** **Neu — Top-Kandidat**, mit **P2**/Paket C bündeln.
- **Multiplayer-Grenze:** Genau hier zahlt sich Multiplayer-Denken aus: HS zeigt 2 Zahlen pro Kampf, wir im Extrem 20+ — deshalb die Zusammenfassungs-Obergrenze und die Sitz-Verankerung statt Karten-Verankerung bei Massenschaden.

### 3.2 Farb-Semantik der Werte: Basis / gebufft / beschädigt
- **(a) Vorbild:** HS — Zahl **weiß** = Basiswert, **grün** = über Basis gebufft, **rot** (nur Gesundheit) = unter Maximum = beschädigt; die rote Zahl *ist* der Zustand, kein Extra-Icon. Quelle: https://hearthstone.fandom.com/wiki/Damage
- **(b) Unser IST:** P/T-Badge zeigt den aktuellen Wert als einen Text (`4/5 −2`), Klasse `.hurt` bei Schaden — aber Angriff/Widerstandskraft/Schaden sind ein String, keine getrennten, farb-semantischen Zahlen; gebufft vs. gedruckt ist nicht unterscheidbar.
- **(c) Frame:** **Ableitbar mit Vorsicht:** Aktuelle P/T stehen im Frame; gedruckte P/T stehen in den Fakten (`state.facts[name]`, Scryfall). Differenz = „verändert". Ehrliche Grenze: Die Zuordnung Fakten↔Exemplar ist namensbasiert — bei gleichnamigen Kreaturen mit unterschiedlichen Buffs ist die Farbe je Exemplar nur im Live-Frame (Objekt-Ebene) sicher, und auch dort bleibt der Vergleich „aktuell vs. gedruckt je Name" eine Anzeige-Heuristik (Effekte, die Basiswerte setzen, sehen aus wie Buffs). Deshalb: Farbe nur als **Veränderungs-Signal** („Wert weicht vom Gedruckten ab"), nie als Regel-Aussage.
- **(d) Skizze:** P/T-Badge in zwei Zahlen auftrennen (Angriff | Widerstandskraft), jede Zahl: Standardfarbe, bei Abweichung vom gedruckten Wert Akzentfarbe (grün = höher, rot = niedriger — HS-Semantik), Schaden als eigene Zahl (s. 3.3). Tooltip am Badge: „Gedruckt 3/3 · aktuell 4/5" aus den Fakten.
- **(e) Aufwand:** M (Badge-Umbau + Fakten-Join + Tests an `permanentTile`/`cardTile`). **(f) Zuordnung:** Neu — mit 3.3 zusammen ein Paket, LOOKS-Spec #1965 als Stil-Rahmen.
- **Multiplayer-Grenze:** Keine.

### 3.3 Schaden als eigene Zahl — und was wir ausdrücklich NICHT von Arena übernehmen
- **(a) Vorbild (negativ):** Arena zeigt markierten Schaden als **optisch reduzierte Toughness** (4/4 mit 1 Schaden sieht aus wie 4/3). Das ist eine dokumentierte Verwirrungsquelle gegenüber Papier-Magic. Quellen: https://mtgazone.com/playing-a-match/
- **(b) Unser IST:** `permanentTile` hängt den Schaden als `−N` an den P/T-Text (`4/5 −2`) — lesbar, aber klein (11-px-Badge) und mit P/T vermischt. Unser Guardrail #1977 (Eintrag 1) verbietet bereits „Schaden als reduzierte Toughness" — die Arena-Form ist bei uns also nicht nur schlecht, sondern gesperrt.
- **(d) Skizze (stattdessen):** Schaden wird ein **eigenes, rotes Schadens-Badge** unten rechts am Tile (Position der HS-Gesundheitszahl): große Ziffer, nur wenn `damage > 0`, mit dezentem Puls beim Neuauftreffen (MP-12). P/T-Badge bleibt unverändert der echte aktuelle Wert. So sind „wie stark" und „wie verwundet" zwei getrennte, sofort lesbare Zahlen — das HS-Prinzip (rote Zahl = Zustand) ohne die Arena-Falle.
- **(e) Aufwand:** S. **(f) Zuordnung:** Neu, klein — mit 3.2 ein Paket.
- **Multiplayer-Grenze:** Keine.

### 3.4 Sitzkopf: Leben groß, Commander-Schaden als zweite Großzahl, Poison sichtbar
- **(a) Vorbild:** HS-Heldenporträt — HP-Zahl groß am Porträt, Rüstung als **zweite Zahl auf eigenem Schild-Icon direkt darüber**: Beide Zahlen gleichzeitig sichtbar, niemand muss „effektive HP" rechnen. playgroup.gg — Commander-Schaden strikt **pro Commander getrennt**, aktive Meldung bei 21, Persistenz über Zonenwechsel. Quellen: https://hearthstone.fandom.com/wiki/Armor · https://playgroup.gg/tracker/1269160
- **(b) Unser IST:** Leben 22 px im Sitzkopf (`partie.css: .life`), Gefahren-Färbung nur als Rahmen-Glow ums Panel; Commander-Schaden als 12-px-Chips in der Commander-Zeile unter dem Sitzkopf (`commanderLine`), nicht am „Porträt"; Poison ist im Frame, hat aber keine Großzahl-Fläche. Die **Daten** für die Matrix existieren vollständig (`buildCommanderMatrix`), Plan-**P2** will Matrix-Overlay + Lethal-Radar — diese Extraktion liefert das fehlende Bindeglied: die **Sitzkopf-Großzahl**.
- **(c) Frame:** Voll publiziert: Leben + `commander_status` (je Commander an jeden Spieler) + `poison_counters`. Keine Ableitung, keine Bridge.
- **(d) Skizze:** Sitzkopf bekommt neben dem Leben ein Commander-Schaden-Badge im HS-Schild-Sinne: Schwert-Icon + größte einzelne Commander-Schadenszahl an diesem Sitz (nie summiert — playgroup-Regel), Färbung nach `commanderDamageLevel` (normal/warn ≥15/lethal ≥21), Klick öffnet die P2-Matrix. Poison ≥1 als kleines Gift-Badge mit Zahl daneben (≥10 = lethal-Färbung). Lebenszahl am fokussierten/eigenen Sitz auf ~30 px anheben (Arena: große Zahl unterm Avatar).
- **(e) Aufwand:** S–M. **(f) Zuordnung:** **P2** (dort als Sitzkopf-Teil ergänzen).
- **Multiplayer-Grenze:** „Größter Einzelwert statt Summe" ist die Commander-Wahrheit — bei 5 möglichen Commandern pro Sitz ist die Summe aktiv irreführend; das Vorbild playgroup.gg führt es exakt so.

### 3.5 Kampf-Vorschau: Unser Vorsprung — beim Zielen/Drag vervollständigen
- **(a) Vorbild (negativ):** HS hat **keine** Ziel-Vorschau; Arena nur „Hover auf Verteidiger zeigt ungeblockte Angreifer" — keine Endzahl. Quellen: https://hearthstone.fandom.com/wiki/Target · https://mtgazone.com/playing-a-match/
- **(b) Unser IST:** Wir sind weiter: `combat_preview_ux.js` rechnet aus offenen Informationen Sitz-Effekte (Pill „→ 27 (−13) 💀" am Sitzkopf) und Kreaturen-Ergebnisse (Badges „Stirbt/Überlebt/Offen"), inklusive Hover-Ziel-Erweiterung (`addHoverTargetIfNeeded`) und Unsicherheits-Markierung („≈", versteckte Tricks werden als Risiko erkannt, `detectHiddenCombatTrickRisk`). Ehrliche Rahmung existiert („aus offenen Informationen", nie als Engine-Urteil).
- **(c) Frame:** Offene Informationen des Live-Frames; im Replay-Frame ohne Objekt-IDs eingeschränkt.
- **(d) Skizze:** Nur zwei Ergänzungen: (i) Während eines Angriffs-**Drags** (nicht nur Hover) aktualisiert die Sitz-Pill des angezielten Sitzes live (heute: Hover-Pfad). (ii) Die Pill zusätzlich an der **angegriffenen Kreatur/Planeswalker-Seite** spiegeln, wenn das Ziel kein Spieler ist (heute nur Sitz-Effekte). Keine neue Rechnung — dieselben `seatEffects`/`creatureOutcomes`, nur mehr Anzeige-Orte.
- **(e) Aufwand:** S. **(f) Zuordnung:** Vorhanden (#1827) + Erweiterung im Umfeld **MP-13** (#1938, Welle 2).
- **Multiplayer-Grenze:** Vorschau bleibt Anzeige aus offenen Informationen — bei 5 Gegnern mit offenen Händen verdeckter Sitze ist die Unsicherheits-Markierung Pflicht, kein Schmuck.

### 3.6 Lebens-Schwellen: Zahl selbst färben statt nur Rahmen
- **(a) Vorbild:** HS — beschädigt = die Zahl wird rot (Zustand an der Zahl, nicht am Rahmen).
- **(b) Unser IST:** `lifeStatus` liefert warn ≤10 / kritisch ≤5; sichtbar wird es als Panel-Rahmen-Glow (`.seat.life-warn/.life-critical`) + `.life.low`-Färbung in Rot bei beiden Stufen gleich.
- **(c) Frame:** Publiziert.
- **(d) Skizze:** Zwei Stufen auch an der Zahl: warn = Warn-Token-Farbe, kritisch = Bad-Token + dezenter Puls (Reduced-Motion-sicher, MP-12); dazu bei Stufenwechsel ein einmaliges Ghost „−N" (1.4). Rahmen-Glow bleibt als Zweikanal-Signal (#1917-Regel: nie nur Farbe — Zahl + Rahmen + ggf. Icon).
- **(e) Aufwand:** S. **(f) Zuordnung:** **P2**-Bündel.
- **Multiplayer-Grenze:** Bei 6 Panels ist Rahmen-Glow allein zu leise; die gefärbte Zahl skaliert.

### 3.7 Verlauf: Hover-Karte + Ergebnis-Zeile + Provenienz
- **(a) Vorbild:** HS-History — Icon-Leiste, Hover zeigt **volle Karte + Ergebnis** („our minion attacked theirs, we killed it, it dealt 3 damage to us") und „Created by …" für erzeugte Karten. Bewusst kurz (nur letzte Aktionen) — diese Kürze übernehmen wir **nicht** (wir haben volles Log + Replay). Quellen: https://www.blizzplanet.com/blog/comments/hearthstone-detailed-card-history · https://hearthstonedecktracker.com/ (die Lücke als Marktbeleg)
- **(b) Unser IST:** Icon-Log mit Kurz-/Volltext + erkanntem Kartenname (`classifyLogEntry`), Trigger-Kollaps ×N (#1904), Log-Pin (Welle 1). Hover zeigt heute keinen Karten-Zoom am Eintrag; Ergebnis-Formulierungen stehen nur im Engine-Text.
- **(c) Frame:** Kartenname + Fakten lokal vorhanden (Zoom möglich); Ergebnis-Sätze nur, soweit Log-Text/Frame-Deltas sie tragen — keine erfundenen Kausalitäten („Created by" ist bei uns nur zeigbar, wo die Engine die Quelle nennt, z. B. Token-Erzeugung im Log-Text; sonst weglassen).
- **(d) Skizze:** Log-Eintrag mit erkannter Karte bekommt `bindCardZoom` (gleicher Zoom wie am Board); Einträge mit Kampf-Klasse bekommen eine Ergebnis-Zeile aus dem Folge-Frame (wer starb, ist im nächsten Frame als Friedhof-Zuwachs sichtbar — als „danach im Friedhof" formuliert, nicht als Kausal-Behauptung). Vollständiger Film bleibt **P4**.
- **(e) Aufwand:** M. **(f) Zuordnung:** **P4** + **MP-18** (#1943).
- **Multiplayer-Grenze:** Keine.

---

## 4. KARTENTEXT

### 4.1 Keyword-Icons am Kartenrand + Erklär-Hanger im Zoom
- **(a) Vorbild:** Arena — kleine quadratische Keyword-Icons am unteren Rand des Permanents (Herz = Lifelink, Pfeil/Bogen = Reach, Flagge = Vigilance, Flügel = Flying), ab >3 Keywords mit „…"-Ellipsis; Hover zeigt seitliche Erklär-Boxen („Hanger") mit ausgeschriebener Keyword-Erklärung + erzeugten Token. HS — Hover über einem Diener zeigt die Originalkarte groß **inkl. Keyword-Erklärboxen daneben**. Quellen: https://mtgazone.com/playing-a-match/ · https://devtrackers.gg/magic-arena/p/c7070d00-apr-16-1-07-00-00-patch-notes · https://hearthstone.fandom.com/wiki/Ability
- **(b) Unser IST:** Die Erkennungs-Logik existiert bereits — `combat_preview_ux.js: extractKeywords` + `selfKeywordText` (für die Kampf-Vorschau) — wird aber **nicht angezeigt**: Tiles tragen keine Keyword-Icons, der Zoom zeigt nur den rohen Oracle-Text (`renderRichGameText`). LOOKS-Spec #1965 (Ikonografie) ist der Stil-Rahmen.
- **(c) Frame:** **Ableitbar, ehrlich begrenzt:** Keywords werden aus dem Oracle-Text der Karte (Fakten/Scryfall) extrahiert — das sind die **gedruckten** Keywords dieser Karte. Durch andere Karten verliehene Keywords (z. B. „deine Kreaturen haben Flug") publiziert der Frame nicht → Icons heißen ehrlich „Karten-Keywords", und wo die Kampf-Vorschau zusätzliche Keywords aus dem Text anderer Permanents erkennt, bleibt das deren interne Rechnung. Keine Bridge nötig für die gedruckte Form.
- **(d) Skizze:** (i) Tile: bis zu 3 Keyword-Icons als kleine Badges in der unteren Tile-Kante (Icon + Kurzlabel, Arena-Anordnung), 4. = „+N". (ii) Zoom: Hanger-Spalte rechts neben dem Oracle-Text — je erkanntem Keyword ein Erklär-Kasten mit der kanonischen Kurzerklärung (aus einer lokalen, geprüften Keyword-Tabelle im Frontend, Wortlaut an Scryfall-Reminder-Text angelehnt, keine Regel-Neudefinition). (iii) Dieselbe Tabelle speist die Log-/Prompt-Texte (Konsistenz).
- **(e) Aufwand:** M (Icon-Set als Inline-SVG/Text-Badges + Keyword-Tabelle ~20 Evergreens + Zoom-Umbau). **(f) Zuordnung:** **Neu — Top-Kandidat**, Stil-Rahmen #1965; berührt **MP-13**-Badges (Koordination in Welle 2 nötig, nicht parallel an `cardTile` arbeiten).
- **Multiplayer-Grenze:** Keine — Lesbarkeit je Karte; bei Token-Stapeln gelten die Icons des Stapels (identische Exemplare, Forge-Regel).

### 4.2 Zoom überall: einfrieren statt nur hover-flüchtig
- **(a) Vorbild:** Arena — Rechtsklick friert die Vollkarte überall ein (Hand, Feld, Stack, Friedhof), Hover vergrößert nur temporär; beide Seiten von DFCs jederzeit sichtbar.
- **(b) Unser IST:** Zoom-Modal existiert für Board-/Hand-Karten (`bindCardZoom`); Stack-Einträge tragen einen `zoomCardName` (`annotateStackRail`) — die Verdrahtung Zoom-an-Rail/Log ist uneinheitlich.
- **(c) Frame:** Namen + Fakten lokal; kein neues Feld.
- **(d) Skizze:** Einheitlich: Jeder Kartenname in Rail, Log und Prompt-Fläche ist zoombar (Klick/Rechtsklick → dasselbe Modal, Esc schließt); Modal bleibt offen, bis es geschlossen wird (kein Hover-Timing-Glück). DFCs: Fakten führen beide Seiten bereits (Typzeilen-Split `//` wird im Code schon behandelt) — im Zoom beide Seiten untereinander zeigen.
- **(e) Aufwand:** S. **(f) Zuordnung:** Neu, klein — mit 3.7/**P4** bündelbar.
- **Multiplayer-Grenze:** Keine.

### 4.3 Getappt-Darstellung: Arena-Teilrotation als Option prüfen (Bold, aber Entscheid offen)
- **(a) Vorbild:** Arena dreht getappte Permanents **nicht** um 90°, sondern leicht rotiert + ausgeblichen + Tap-Wasserzeichen — spart Platz, bleibt lesbar. Papier/HS-nahe Erwartung ist dagegen die volle 90°-Drehung. Quelle: https://mtg.wiki/page/Gem
- **(b) Unser IST:** 90°-Rotation (`.card.tapped`: 106×76-Querformat, Bild rotiert, Opacity .8) — papiertreu, aber das Querformat frisst bei 6 Sitzen Breite und die Karte ist im getappten Zustand am schlechtesten lesbar.
- **(c) Frame:** `tapped` publiziert; reine CSS-Frage.
- **(d) Skizze:** Als **A/B-Entscheid für den Owner** formulieren, nicht still bauen: Variante B = 15°-Neigung + Abdunkelung + ↷-Badge, Karte behält Hochformat und volle Größe. Empfehlung der Recherche: Bei 6 Sitzen gewinnt B die Übersicht (Nordstern), A gewinnt Papier-Gefühl. Bis zum Entscheid bleibt A.
- **(e) Aufwand:** S (CSS) — aber Design-Entscheid. **(f) Zuordnung:** Neu, als Option in den Bold-Plan nachtragen.
- **Multiplayer-Grenze:** Genau hier schlägt Multiplayer das Vorbild: Arenas Platzproblem ist 1v1 klein gegen unseres; das Argument für B ist bei uns stärker als bei Arena selbst.

### 4.4 Was am Kartentext NICHT geht (ehrliche Grenzen)
- **Geänderte Manakosten mit Halo (Arena):** Der Frame publiziert keine effektiven Kosten → **Bridge-Grenze**, nicht ableitbar. Unser Zoom zeigt gedruckte Kosten + Sperrgrund — das bleibt die ehrliche Form.
- **Attachments unter dem Permanent (Arena-Auren-Modell):** `attachments[]` fehlt im Frame (**Bridge**, #1933 Q6) → MP-14 (#1939) bleibt teilgesperrt; keine Tuck-Darstellung ohne das Feld.
- **Keyword-Liste je Permanent von der Engine:** existiert nicht; 4.1 zeigt nur gedruckte Keywords und sagt das auch.

---

## 5. CODE-FUNDE (Open Source & Technik-Quellen)

| Fund | Lizenz-Hinweis | Konkrete Technik für uns |
|---|---|---|
| **Hearthstone Deck Tracker / HSTracker** (HearthSim) — https://github.com/HearthSim/Hearthstone-Deck-Tracker/wiki/Creating-Plugins | In den Quellen nicht eindeutig ausgewiesen — vor Code-Nutzung selbst prüfen | **Das Architektur-Muster schlechthin:** Log → Entity-Modell → abgeleitete Mini-Module („Counter" je Größe, die nur auf relevante Änderungen reagieren) → getrennte dünne Views. Bei uns: Frame → MP-01-Store → je ein Ableitungs-Modul für Commander-Matrix, Schadens-Zahlen (3.1), History — statt Monolith-Render. Event-API statt Polling. |
| **python-hslog / HSReplay** (HearthSim) — https://github.com/orgs/HearthSim/repositories · https://hearthsim.info/hsreplay/ | MIT | **Block-Baum statt flachem Strom:** Zusammengehörige Änderungen (ein Angriff samt Triggern) als verschachtelter Block; UI animiert Block für Block. Für uns eine Protokoll-Lektion an die Bridge-Seite (nicht Frontend-bau bar): Frames, die Ereignis-Blöcke trügen, machten 1.6/3.1 exakt statt heuristisch. Heute: Frame-Diff-Heuristik, ehrlich etikettiert. |
| **Forge** (Card-Forge) — https://github.com/Card-Forge/forge · Guide: https://github.com/card-forge/forge/blob/HEAD/docs/User-Guide.md | GPL-3.0 (nur Regeln/Verhalten übernehmen, keinen Code kopieren) | Ergibigster MTG-Fund: Stack-Hover-Pfeile mit Freund/Feind-Farben (2.1), Gruppierungs-Identität inkl. Schaden + Kampf-Spaltung (2.6), Prompt-Ökonomie (2.5), Gegnerfelder in Zugreihenfolge (haben wir: Sitz-Raster), Card-Zoomer per Rad. |
| **XMage Nexus** — https://github.com/adamychen/xmage-nexus/blob/HEAD/readme.md | Repo prüfen | Commander-Schaden als **Matrix mit stabiler Spalte je Commander** (Objektwechsel/DFC behält die Spalte) — direkte Spezifikation für **P2**; Prompt-Disziplin (2.5); Card Inspector mit geänderter P/T, Schaden, Countern, Attachments als Zustands-Liste. |
| **XMage Web Client** (Sabella) — https://jacobsabella.com/projects/xmage-web/ | MIT (laut Projektseite) | „Every decision callback has UI" als Vollständigkeits-Test; Playable-Cards-Bar (MP-03-Nachbarschaft); **Fixture-Frames** als UI-Testmuster (bevölkerte Spiel-/Kampf-Screens ohne echte Partie) — für unsere Node-vm-Harnesses direkt kopierbar als Idee. |
| **Playmat** (XMage-Fork, Arena-artiger Web-Client) — https://dev.decryptology.net/GitHub/playmat | Repo prüfen | Angriffs-Pfeile + sichtbarer Stack + Priority-Anzeige auf einem Web-Tisch über XMage — Existenzbeweis unserer Ziel-Architektur. |
| **Cockatrice** — https://cockatrice.github.io/docs/d4/d5b/player_event_handler.html | In den Doku-Seiten nicht ausgewiesen | **Pfeile als Protokoll-Objekte** (`cmdCreateArrow` mit ID/Von/Zu/Art) statt Dekoration; Event-Handler-Schichtung (Events anwenden → Signale → Rendering). Bei uns teilrealisiert (Pfeile werden je Render aus dem Frame neu gezeichnet — funktional gleichwertig, solange der Frame die Wahrheit trägt). |
| **SabberStone** (HearthSim) — https://www.gitplanet.com/project/sabberstone | AGPL-3.0 — **keinen Code übernehmen** | Nur Modell-Lektion: Engine kennt Entities/Zonen/Tags, UI ist Projektion. Bestätigt unsere Frame-Architektur; C#/1v1/AGPL machen Code-Übernahme unmöglich und unnötig. |
| **Joust** (HearthSim) — https://hearthsim.info/joust/ | „All Rights Reserved" — nur Konzept | Replay = PacketTree deterministisch abspielen, Scrubben = bis Zielpunkt neu aufbauen; Speed als Nutzer-Präferenz. Referenz für **P4**, falls Replay je Frame-Scrubbing vertieft. |
| **FLIP / View Transitions** — https://sparelightstudio.com/posts/view-transitions/ | Technik, keine Lizenzfrage | Das Handwerkszeug hinter 1.2: Reads batchen → Mutation → Invert → nur transform animieren; entfernte Karten brauchen Ghost-Klone (FLIP kann Exit nicht). MP-12 nutzt es bereits im Kern. |
| **WebAudio-Synth** — https://www.miguelito.dev/writing/zero-kb-web-audio · `websfx` (~3 kB, 26 Sounds): http://remarkablegames.org/posts/websfx/ | Rezepte frei beschrieben; Library-Lizenz im Repo prüfen | MP-16 macht genau das schon (eigene Synth, keine Assets) — die Funde bestätigen den Weg und liefern Rezepte für 1.5-Skalierung. |
| **OPTCG-UX-Research** (Community) — https://github.com/corycunanan/optcg-sim/blob/HEAD/docs/research/CARD-GAME-UX-RESEARCH.md | Recherche-Dokument, als Quelle zitiert | Cross-Game-Tabellen (Interaktions-Muster, Layout-Proportionen, A11y) + die Warnung „Gegner-Aktionen blitzen vorbei" (1.6). Belegt u. a.: ~40–50 % der Bildhöhe gehören den Spielfeldern — bei 6 Sitzen heißt das: Fremd-Boards kompakt, eigenes Board + Hand groß (unser Fokus-Modus tut das bereits). |
| **playgroup.gg** — https://playgroup.gg/tracker/1269160 | Proprietär, **kein öffentlicher Code** | Nur Datenmodell-Prinzipien (3.4): pro Commander getrennt, 21er-Meldung, Persistenz. Keine Technik extrahierbar — ehrlich so benannt. |

---

## 6. NICHT ÜBERTRAGBAR (ehrliche Liste)

1. **HS-Board-Limit 7 + „Effekte verpuffen am Limit":** Regel-Eingriff — XMage-Regeln gelten, unsere Antwort auf volle Bretter ist Aggregation (MP-05/MP-27), nicht Mengen-Deckelung.
2. **HS-Angriffs-Drag ohne Blocker/Stack:** MTG-Kampf hat Deklarations- und Reaktions-Schritte; der HS-Fluss überträgt sich nur als Pfeil-Optik, nicht als Ablauf.
3. **Arena-Auto-Tap als Engine-Funktion:** MP-19 im #1933-Audit verworfen [ENGINE]. Übertragbar ist nur die **Vorschau-Geste** auf unseren eigenen Auto-Pay-Plan (2.3).
4. **Arena-Schaden als reduzierte Toughness:** Bei uns per Guardrail #1977 verboten und sachlich verwirrend — Gegenmodell 3.3.
5. **1v1-Layouts beider Vorbilder** (HS symmetrisch oben/unten; Arena Länder links/PW rechts): 4–6 Sitze erzwingen Sitz-Raster + Fokus-Modus (vorhanden). Übernommen wird nur die Informations-Hierarchie (Primär: Leben/Schaden; Sekundär: Hand/Zustand; Tertiär: Zonen/Log auf Abruf).
6. **HS-History-Kürze:** Bewusst flüchtiges Kurzzeit-Gedächtnis — wir haben volles Log, Replay und Export (#1929); nicht zurückbauen, nur Hover-Komfort (3.7) übernehmen.
7. **Rope/Fuse-Timerdruck (HS/Arena):** Kein Zug-Timer im Produkt/Frame; KI-Partien und Replay brauchen ihn nicht. Nicht übernehmen.
8. **HS-Deko-Flächen (Board-Ecken, ~20 % Ästhetik-Budget):** Bei 6 Sitzen Flächenverschwendung; Physicality ja (1.1), Deko nein.
9. **Discover-Zufalls-Pools / Arena-Hand-Smoothing:** Regel-/Produkt-Eingriffe in die Partie-Erzeugung — keine UI-Muster, nicht unsere Fläche.
10. **Emotes/Avatare/Kosmetik-Ökonomie:** Kein Produktziel des Studios.
11. **Code von SabberStone (AGPL/C#), Joust (ARR), playgroup.gg (proprietär):** Nur Konzepte/Regeln, niemals Code.

---

## 7. TOP-15-EXTRAKTIONSLISTE (priorisiert nach Nordstern-Nutzen ÷ Aufwand)

| # | Extraktion | Feld | Aufwand | Gehört zu |
|---|---|---|---|---|
| 1 | Schwebende Schadens-/Heilzahlen am Getroffenen (Sitz + Permanent, Schritt-Summen, Cap) | 3.1 | M | Neu → Paket C / **P2**-Umfeld |
| 2 | Keyword-Icons am Tile + Erklär-Hanger im Zoom | 4.1 | M | Neu (Stil #1965), Koordination mit **MP-13** |
| 3 | Commander-Schaden als Großzahl am Sitzkopf + Poison-Badge (Matrix per Klick) | 3.4 | S–M | **P2** |
| 4 | P/T-Farb-Semantik (Basis/verändert) aus Fakten-Join | 3.2 | M | Neu, mit #5 ein Paket |
| 5 | Eigenes rotes Schadens-Badge statt „−N" im P/T-Text | 3.3 | S | Neu, mit #4 ein Paket |
| 6 | Kampf-Paar-Isolation beim Hover + Pfeil-Farben rot/gelb | 2.2 | S | Neu, mit **MP-13** bündelbar |
| 7 | Stack-Hover → Ziel-Pfeile (wo Ziele publiziert sind) | 2.1 | M | Neu, **MP-18**-Umfeld |
| 8 | Auto-Pay-Vorschau als Flächen-Highlight beim Hand-Hover | 2.3 | M | **MP-21**-Folge |
| 9 | Auswahl-/Mulligan-Entscheidungen als große Karten-Overlays | 2.4 | M–L | Neu (Bold, nach Welle 2) |
| 10 | Leben tweenen + Ghost-Verlust-Chip | 1.4 | S | Neu, **P2**-Bündel |
| 11 | Physicality-Light in MP-12 (Tilt/Arc/Squash) | 1.1 | M | **MP-12**-Erweiterung |
| 12 | Feedback-Skalierung: Hit-Stop + mittlere Stufe zur Schockwelle | 1.3 | S–M | **MP-27**-Erweiterung |
| 13 | Stapel-Badge-Interaktion (Fan-Menü, „Alle N", Anzahl-Stepper) | 2.6 | M | **MP-05**-Umfeld, nach Welle 2 |
| 14 | Log-Hover-Zoom + Ergebnis-Zeile; Zoom überall einfrierbar | 3.7/4.2 | M/S | **P4** / **MP-18** |
| 15 | Prompt-Ökonomie: Einzelziel-Vorauswahl + Trigger-×N in der Prompt-Fläche | 2.5 | M | **MP-10**-Folge |

Knapp dahinter (16.–18.): Fremd-Aktions-Nachleuchten (1.6, S–M, MP-18), Sound-Intensität ∝ Schaden (1.5, S, MP-16), Getappt-Variante B als Entscheid-Option (4.3, S, offen).

---

## 8. QUELLENLISTE (Auswahl, alle URLs wie recherchiert)

**Primär/nahe Primär:**
- Sakamoto, GDC 2015, „Hearthstone: How to Create an Immersive User Interface" — https://www.gamedeveloper.com/design/video-designing-an-immersive-user-interface-for-i-hearthstone-i-
- Dodds, GDC 2014, „Hearthstone: 10 Bits of Design Wisdom" — https://www.gamedeveloper.com/design/video-10-pieces-of-i-hearthstone-i-design-wisdom
- Blizzard Patch 16.2 (Animations-/Shake-Tuning) — https://hearthstone.blizzard.com/en-us/news/23239995
- WotC/Arena Patch Notes (Auto-Tap-Vorschau, Stack-Verhalten, Smart Stops) — https://devtrackers.gg/magic-arena/p/a807d203-jan-16-1-04-00-patch-notes · https://devtrackers.gg/magic-arena/p/657c7027-apr-25-0-14-00-00-patch-notes · https://mtgarena-support.wizards.com/hc/en-us/articles/43247211334292-Patch-Notes-2025-53-0
- WotC State of the Game (DFC-/Zoom-Verhalten) — https://magic.wizards.com/en/news/mtg-arena/mtg-arena-state-game-september-2020-09-15 · https://magic.wizards.com/en/news/mtg-arena/mtg-arena-state-game-january-2021-01-21?src=EnfranchisedNews&utm_source=ICO+Partners+Media+Contacts&utm_campaign=a07f2716c4-EMAIL_CAMPAIGN_2020_11_19_09_51_COPY_01&utm_medium=email&utm_term=0_3cc7159252-a07f2716c4-412576677&mc_cid=a07f2716c4&mc_eid=9be8ae2b43
- Forge User Guide — https://github.com/card-forge/forge/blob/HEAD/docs/User-Guide.md
- XMage Release Notes 1.4.47 (Stack-Ziel-Pfeile) — https://github-wiki-see.page/m/magefree/mage/wiki/Release-1.4.47
- playgroup.gg Tracker — https://playgroup.gg/tracker/1269160 · Features: https://playgroup.gg/playgroup-live/features

**Sekundär/Wikis/Analysen:**
- Hearthstone Wiki: Damage/Armor/Target/Hand/Minion/Discover/Mulligan/Ability — https://hearthstone.fandom.com/wiki/Damage · https://hearthstone.fandom.com/wiki/Armor · https://hearthstone.fandom.com/wiki/Target · https://hearthstone.fandom.com/wiki/Hand · https://hearthstone.fandom.com/wiki/Discover · https://hearthstone.fandom.com/wiki/Mulligan · https://hearthstone.fandom.com/wiki/Ability
- MTG Arena Zone Interface-Guides — https://mtgazone.com/playing-a-match/ · https://mtgazone.com/arena-hot-keys-and-interface-guide-simplify-your-game-with-these-easy-tricks/
- MTG Wiki „Gem" (Arena-Client-Verhalten/Layout) — https://mtg.wiki/page/Gem
- OPTCG Card-Game-UX-Research — https://github.com/corycunanan/optcg-sim/blob/HEAD/docs/research/CARD-GAME-UX-RESEARCH.md
- HS-Spec (Floating Numbers/Farben, Sekundär) — https://github.com/jcbjcbjc/gamegen-verifier/blob/HEAD/spec/hearthstone.md
- Juice-/Timing-Referenz — https://github.com/jangles-byte/atelier/blob/HEAD/skills/motion/references/principles.md
- FLIP vs. View Transitions — https://sparelightstudio.com/posts/view-transitions/
- WebAudio Zero-Asset — https://www.miguelito.dev/writing/zero-kb-web-audio
- HDT-Plugin-/Architektur-Doku — https://github.com/HearthSim/Hearthstone-Deck-Tracker/wiki/Creating-Plugins
- XMage Nexus — https://github.com/adamychen/xmage-nexus/blob/HEAD/readme.md · XMage Web Client — https://jacobsabella.com/projects/xmage-web/
- Cockatrice Player Event Handler — https://cockatrice.github.io/docs/d4/d5b/player_event_handler.html
- Neo-Forge Block-Arrows — https://itch.io/devlog/1807270/neo-forge-mtg-1067-pc-mac-linux-and-android-block-arrows-you-can-read-rogue-commander-on-mac-and-linux-and-a-sorted-rogue-deck.amp

*Methodik: Drei parallele Recherche-Lanes (Hearthstone / MTG Arena / Open-Source-Code) plus eigene Primär-Lektüre des IST-Codes. Wo eine Mechanik in den Quellen nicht belegt war, steht sie oben als „nicht belegt" statt als Tatsache — insbesondere HS-Timings/Shake-Schwellen (nie veröffentlicht), Arena-Lebensvorschau als Zahl und Arena-Buff-Farben (nicht belegt).*

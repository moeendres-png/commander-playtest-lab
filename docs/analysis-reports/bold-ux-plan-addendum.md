# Addendum zum BOLD-UX-Plan: Nordstern „playgroup.gg × Hearthstone" + MTG Arena

**Art:** Recherche- und Planungs-Ergänzung (kein Code, keine Einreichung). **Ergänzt:** `bold-ux-plan.md` (13 Vorschläge, Paketfolge A–F — beides bleibt bestehen; dieses Addendum schärft und erweitert).
**Anlass:** Owner-Klarstellungen Moritz, 2026-11-29 01:37 („es soll sich wirklich playgroup.gg × Hearthstone anfühlen … man genau weiß, wer wie viel Schaden macht und HP hat, die Effekte gut lesbar sind") und 01:38 („schau wie MTG Arena … das auch macht mit Interaktionen und wie was auf Karten steht und das Feld aussieht").
**Prüfstand:** Code-Belege gegen `origin/main` = `0a4e09b5a` im Clone `~/workspace/projects/cpl-easytest` (per `git show origin/main:…` verifiziert). Web-Quellen mit URL je Beleg.

---

## 1. Was die drei Referenzen jeweils beisteuern

| Referenz | Ihre Stärke | Fürs Studio heißt das |
|---|---|---|
| **playgroup.gg** | Commander-Buchhaltung als Ein-Blick-Fläche: Leben, Commander-Schaden **paarweise getrennt**, Poison, Zugzeiten für 2–6 Spieler; ausgelegt auf ein geteiltes Gerät in der Tischmitte — alles muss aus der Distanz lesbar sein | Die Sitzplatte ist das Produkt. Paarweise Wahrheit statt Summen; Schwellen (21) werden aktiv gemeldet, nicht nur angezeigt |
| **Hearthstone** | Das *Gefühl*: feste Zahlen-Orte, Zustände auf dem Objekt, physische Rückmeldung jeder Aktion (Slam, Sprung, Shake), Vergangenheit links / Gegenwart Mitte / Zukunft rechts | Jede Zahl hat genau einen Ort und eine Größe; jede Aktion hat eine sichtbare Ursache und eine proportionale Reaktion |
| **MTG Arena** | Dasselbe Spiel (Magic) digital lesbar: Stack als Fläche, Priority als sichtbarer Zustand, Keyword-Erklärungen am Objekt, Vorschau des Auto-Tap-Plans vor dem Festlegen | Die Magic-spezifischen Lesbarkeits-Probleme (Stack, Priority, Keywords, volle Bretter) sind lösbar, ohne Regeln zu verbiegen — Arena zeigt die Muster, das Studio übernimmt sie in Mehrspieler-Form |

---

## 2. Die neun übertragbaren Prinzipien

### Pr-1 — Eine Zahl, ein Ort, eine Größe (Hearthstone + playgroup.gg) · PLAY, BUILD, SIMULATE
**Vorbild:** In Hearthstone sitzt der Angriff unten links (Schwert), die Gesundheit unten rechts (Blutstropfen), die Kosten oben links — auf jeder Karte und jedem Porträt, ohne Ausnahme; die Werte „ragen aus dem Rahmen heraus" statt in ihm zu verschwinden. playgroup.gg legt denselben Gedanken auf den Tisch: ein geteiltes Gerät in der Mitte, Lebensstände als größte Elemente der Fläche.
**Quellen:** [Attribute — Hearthstone Wiki](https://hearthstone.fandom.com/wiki/Attribute) (Positionen von Angriff/Gesundheit); [GDKeys, Card Games UI Design](https://gdkeys.com/the-card-games-ui-design-of-fairtravel-battle/) („Mana cost, health, and attack values are extremely visible, popping outside the frame"); [playgroup.gg Life Counter](https://playgroup.gg/tracker/1269160) (Shared-Device-in-der-Mitte als Haupt-Setup).
**Fürs Studio:** Das Leben eines Sitzes ist die größte Zahl seiner Platte; P/T ist die größte Zahl jeder Kreatur; es gibt keine zweite, konkurrierende Darstellung desselben Werts in anderer Größe/Schrift. Im BUILD ist das Deck die „Hero Corner" (Kurve + Zählungen hängen am Deck-Objekt, nicht in Tabs versteckt), in SIMULATE sind n und CI die größten Zahlen der Ergebnis-Fläche.
**Ist-Stand:** Teilweise da — Sitz-Leben und P/T-Badges existieren (`partie.js`), konkurrieren aber mit vielen gleich großen Badges (Counts, Counter, Combat-, Preview-Badges in einer Reihe, `partie.js` Z. 973–986).

### Pr-2 — Der Zustand steht auf dem Objekt, nicht daneben (Hearthstone + Arena) · PLAY
**Vorbild:** Hearthstone: Wer unter Max-Gesundheit ist, dessen Gesundheitszahl wird **rot** — der Verwundet-Zustand ist die Zahl selbst, kein Zusatz-Icon. Arena: Markierter Schaden wird direkt an der Kreatur angezeigt (als scheinbar reduzierte Toughness — mit der ausdrücklichen Warnung der Quelle, dass das eine Anzeige-Fiktion ist: „damage doesn't decrease toughness"), Fähigkeits-Icons sitzen unten am Kartenrahmen, Überschuss hinter einem Ellipsis-Icon.
**Quellen:** [Damage — Hearthstone Wiki](https://hearthstone.fandom.com/wiki/Damage) („their current Health will be displayed in red"); [MTGA Zone, Playing a Match](https://mtgazone.com/playing-a-match/) (Schaden-Anzeige + Caveat; Ability-Icons am Rahmen).
**Fürs Studio:** Markierter Schaden wird eine **eigene Zahl am Tile** (Chip „−3" neben P/T) — ehrlich als Schaden beschriftet, **niemals** als gefälschte Toughness (Arena-Fiktion wird bewusst nicht kopiert, s. Abschnitt 5). Keyword-Icons bleiben am Tile; ihr Zustand (z. B. „hat schon angegriffen") ändert das Icon selbst, nicht einen Text daneben.
**Ist-Stand:** Der Frame publiziert `card.damage` (Aggregations-Schlüssel `partie.js` Z. 1000), aber gerendert wird nur eine CSS-Klasse `hurt` am P/T-Badge (Z. 974) — die Schadens**zahl** fehlt auf dem Tile. Das ist die konkreteste Lesbarkeits-Lücke des Boards.

### Pr-3 — Vorschau am Ort der Handlung, vor dem Festlegen (Arena + Hearthstone) · PLAY
**Vorbild:** Arena: Wer einen Spruch nach vorn zieht, sieht **vor** dem Ausspielen, welche Länder der Auto-Tapper tappen wird (hervorgehobene Länder) — der Plan ist sichtbar, bevor er gilt. Hearthstone: Beim Zielen erscheint ein großer Pfeil, und selbst der Gegner sieht live, worauf gezielt wird.
**Quellen:** [Flipside Gaming, Arena Hot Keys/Interface](https://flipsidegaming.com/blogs/magic-blog/mtg-arena-hot-keys-and-using-the-interface) („drag a spell forward … Look at the highlighted lands"); [In An Age, Hearthstone's UI](https://inanage.com/2013/08/29/hearthstones-ui/) („a huge arrow appears where their cursor is").
**Fürs Studio:** Jede Vorschau erscheint dort, wo die Handlung passiert: projiziertes Leben **als** die Lebenszahl der Sitzplatte (nicht als Chip in einem Panel), Ziel-Pfeile von der Quelle zum Ziel (existieren: `appendCurvedArrow`, `partie.js` Z. 446), geplante Mana-Quellen am Land selbst (existiert als Badge „Geplante Mana-Quelle (Vorschau)", Z. 976 — dort, wo die Engine einen Zahlungsplan publiziert; ein Frontend-Dry-Run bleibt verworfen, MP-19/[ENGINE] laut #1933-Audit).
**Ist-Stand:** Die Rechenleistung ist da (Oracle's Eye, s. Abschnitt 3 zu P2/N2) — die **Platzierung** ist es nicht: Die Vorschau lebt in einem Text-Panel mit Chips, statt die Zahlen am Tisch zu ersetzen.

### Pr-4 — Vergangenheit links, Gegenwart Mitte, Zukunft rechts (Hearthstone) · PLAY, SIMULATE
**Vorbild:** Hearthstones Brett folgt einer westlichen Zeitachse: links die History (was gerade passiert ist), in der Mitte das Brett (Gegenwart), rechts Mana und der Weiter-Button (Zukunft). playgroup.gg Live ergänzt: „Every action lands in the event log with card name previews on hover" — der Verlauf benennt Karten, nicht Codes.
**Quellen:** [GDKeys](https://gdkeys.com/the-card-games-ui-design-of-fairtravel-battle/) („The past is on the left (history), the present is in the center … on the right comes the future"); [Playgroup Live Features](https://playgroup.gg/playgroup-live/features) (Event-Log mit Karten-Vorschau am Hover).
**Fürs Studio:** Der Verlauf (Log) ist eine benannte Ereignis-Fläche mit Kartennamen + Akteur + Hover-Vorschau — kein Debug-Text. In SIMULATE gilt dieselbe Achse: links die Parameter (Vergangenheit), Mitte der Lauf, rechts das Urteil (Zukunft) — die Ergebnis-Story (S2) ist die „Zukunfts-Fläche".
**Ist-Stand:** `classifyLogEntry` (board_ux.js) klassifiziert Einträge bereits; MP-18 (Welle 2) baut den Ticker. Die Achse als Layout-Regel ist neu festzuhalten, damit Folgepakete sie nicht verwässern.

### Pr-5 — Paarweise Wahrheit statt Summen (playgroup.gg) · PLAY
**Vorbild:** playgroup.gg trennt Commander-Schaden strikt je Commander („The count is per commander, not per player, so 15 from one commander and 12 from another does not kill you") und **meldet aktiv**, wenn einer die 21 kreuzt. Das Datenmodell des Trackers ist von Grund auf paarweise: „track how much damage has been done by which player and to which player".
**Quellen:** [playgroup.gg Life Counter](https://playgroup.gg/tracker/1269160) (Trennung je Commander + 21-Meldung); [Google Play, Playgroup — Commander Tracker](https://play.google.com/store/apps/details?id=gg.playgroup.playgroup&hl=en_GB) (paarweises Schadens-Tracking).
**Fürs Studio:** Commander-Schaden wird nie zu einer Summe pro Sitz vermischt; jede Schwellen-Aussage nennt immer das Paar („noch 6 von Chulane"). Ein Lethal-Radar zeigt kreuzweise, **wer von wem** einen Treffer vom Tod entfernt ist — das ist die Commander-Frage schlechthin („wer muss weg?").
**Ist-Stand:** Daten vollständig da und schon paarweise gerendert: `buildCommanderMatrix` (board_ux.js) liest `frame.commanders[seat].received` (je Eintrag `fromSeat`/`fromName`/`total`), Stufen `commanderDamageLevel` (≥15 warn, ≥21 lethal), gerendert in jeder Sitzplatte über `commanderLine` (`partie.js` Z. 1133/1189/1280). Was fehlt: die **Ausgehende** Richtung in einer Fläche und das Radar als Ein-Blick-Streifen (s. Schärfung P2).

### Pr-6 — Der Tisch reagiert proportional (Hearthstone-Juice) · PLAY
**Vorbild:** Karten wirbeln leicht in der Hand, schlagen aufs Brett („slam"), Angreifer springen über das Brett und treffen das Ziel, bei massivem Schaden bebt das Brett, bei riesigen Kreaturen raunt ein unsichtbares Publikum — jede Reaktion skaliert mit der Größe des Ereignisses.
**Quelle:** [Cross-Game-Juice-Research (tableplace), Hearthstone-Abschnitt](https://github.com/jollygrin/tableplace/blob/HEAD/docs/research/raw-cross-game-juice.md) (Belege auf hearthstone.wiki.gg, Design and Development of Hearthstone).
**Fürs Studio:** Kein neues Animations-System — die Fahrzeuge existieren lokal (MP-12 Pipeline, MP-16 Audio, MP-27 Scale Theatre inkl. Mega-Treffer-Schockwelle). Das Prinzip ist die **Abnahme-Regel**: Kein wichtiges Ereignis ohne sichtbare Reaktion, keine Reaktion ohne Ereignis, Stärke ∝ Ereignisgröße. Reduced Motion bleibt Ersatz-Regel (#1917), nie Rückbau.
**Ist-Stand:** Welle 1 gebaut (lokal), noch nicht eingereicht — Prinzip hier nur festgeschrieben, nichts doppelt geplant.

### Pr-7 — Priority ist eine Person, kein Zustand (Arena, mehrspieler-übersetzt) · PLAY
**Vorbild:** Arena macht unübersehbar, **wer gerade gefragt ist**: Das Spiel pausiert und fragt sichtbar „resolves?"; auch der Gegner sieht, dass und warum der andere gerade Zeit bekommt. Die Phasen-Leiter („turn timeline") an den Porträts trägt klickbare Stops — Priority-Hoheit ist ein sichtbares, bedienbares Ding. playgroup.gg Live: „Active turn highlight on every player HUD".
**Quellen:** [MTGA Zone, Playing a Match](https://mtgazone.com/playing-a-match/) (Stops auf der Timeline); [CoolStuffInc, Tips for Playing MTG Arena](https://www.Coolstuffinc.com/a/romanfusco-seo-01112024-tips-for-playing-mtg-arena) (Priority wird sichtbar vergeben); [Playgroup Live Features](https://playgroup.gg/playgroup-live/features) (Active-Turn-Highlight auf jedem HUD).
**Fürs Studio (Übersetzung, nicht Kopie):** Bei 4–6 Sitzen heißt das: Der **entscheidende Sitz** ist aus jeder Perspektive unübersehbar — Platten-Rahmen + Klartext, **was** er gerade entscheidet (Decision-Klasse in Worten, aus `pendingDecision`), und für die wartenden Sitze: warum es gerade nicht weitergeht. Arena zeigt das für einen Gegner; das Studio braucht es für bis zu fünf Wartende gleichzeitig.
**Ist-Stand:** Prompts existieren am eigenen Sitz; die Fremd-Perspektive („Sitz 4 entscheidet über Blocker") ist dünn. MP-22 (Passing Torch/Spotlight, Welle 2, #1947) ist das Fahrzeug — Schärfung als Vermerk in Abschnitt 4, keine Doppelplanung.

### Pr-8 — Reduktion aufs Brett, Tiefe auf Hover (Arena + Hearthstone) · PLAY, BUILD
**Vorbild:** Karten auf dem Hearthstone-Brett wechseln die Form: nur Art + die zwei Zahlen. Arena genauso: kondensierte Karten im Spiel, gleiche Karten stapeln sich; die volle Karte gibt es **überall** per Rechtsklick/Hover — inklusive Stack und Friedhof — plus Keyword-Erinnerungstexte als eigene Einstellung („Evergreen Keyword Reminders") und Erklärungen beim Hover („hover over them to see the full card and explanations about what their abilities do"). Taunt hat in Hearthstone sogar eine eigene **Form** (Schild-Silhouette), Deathrattle ein Totenkopf-Icon, Trigger ein Blitz-Icon — Bedeutung als Gestalt, nicht als Text.
**Quellen:** [GDKeys](https://gdkeys.com/the-card-games-ui-design-of-fairtravel-battle/) („Cards placed on the board take a completely different shape, reducing their information to the bare minimum"); [MTGA Zone, Playing a Match](https://mtgazone.com/playing-a-match/) (Rechtsklick = volle Karte überall; Ability-Icons + Ellipsis); [MTGA Zone, Using Arena: Interface](https://mtgazone.com/using-arena-interface-and-add-ons/) (Evergreen Keyword Reminders); [Hipsters of the Coast, In-Match Screen](https://www.hipstersofthecoast.com/2018/03/how-to-play-mtg-arena-the-in-match-screen/) (Hover = volle Karte + Fähigkeits-Erklärungen); [In An Age](https://inanage.com/2013/08/29/hearthstones-ui/) (Taunt-Form, Skull-/Blitz-Icons, Hover-Cheat-Sheet).
**Fürs Studio:** Board-Tiles bleiben minimal (Owner-Regel: Stapel + große Zahl), aber **jede** Fläche — Brett, Stack, Friedhof, Exil, Log — bietet denselben Zoom und dieselbe Keyword-Erklärung. Ein Neuling muss „Deathtouch" verstehen können, ohne den Oracle-Text zu parsen: Icon-Hover zeigt einen Erinnerungs-Satz (Referenztext, englisch — keine Engine-Daten, als Reminder gekennzeichnet).
**Ist-Stand:** Zoom/Preview existiert (`#preview`-Panel, `partie.js` Z. 800–863, auch per Tastatur-Fokus); Keyword-Extraktion existiert (`extractKeywords`/`selfKeywordText` in combat_preview_ux.js, genutzt für Badges) — aber ein **Erklärungs-Layer** (Keyword → Erinnerungssatz) fehlt vollständig. Das ist der größte Verständlichkeits-Gewinn für Nicht-Experten (neuer Vorschlag N4).

### Pr-9 — Schnelle Hände: eine Geste = eine Schadens-Aktion (playgroup.gg) · PLAY
**Vorbild:** Der playgroup-Tracker ist auf Geschwindigkeit am Tisch gebaut: Wischen **zum Spieler hin** = ihm Schaden geben, Tippen = 1, Halten = 10; dazu „Quick actions pinned to the HUD" und „Stack multiple type of damage in one attack" — mehrere Schadensarten in einer Aktion bündeln.
**Quellen:** [Google Play, Playgroup](https://play.google.com/store/apps/details?id=gg.playgroup.playgroup&hl=en_GB) (Swipe/Tap/Hold-Gesten); [AppBrain, Playgroup.gg — Commander App](https://www.appbrain.com/app/playgroup-gg-commander-app/gg.playgroup.playgroup) (Quick Actions am HUD, gebündelte Schadensarten).
**Fürs Studio (übersetzt auf Maus + Engine-Wahrheit):** Nicht die Gesten kopieren (Touch-Muster eines geteilten Geräts), sondern ihr Tempo-Prinzip: Häufige Spielzüge (Angriff erklären, Blocker setzen, Pass) brauchen **einen** klaren Weg ohne Menü-Umweg, und die Vorschau (Pr-3) hängt an genau dieser Geste (Ziehen → Pfeil → Zahlen), nicht an einem separaten Modus. Drag & Drop existiert (#1821); das Prinzip schärft die Abnahme: Kein Kernhandgriff darf mehr Interaktionen brauchen als sein Papier-Äquivalent.
**Ist-Stand:** Drag & Drop + Klick-Pfade existieren; MP-21 (Welle 1) hat die Bestätigungs-Seite abgedeckt (Arena-„Gameplay Warnings"-Muster: Bestätigung bei selbstschädigenden Zielen, [MTGA Zone, Using Arena](https://mtgazone.com/using-arena-interface-and-add-ons/)) — als erledigtes Muster vermerkt, nicht neu geplant.

---

## 3. Schärfung der 13 Plan-Vorschläge

### PLAY

**P2 (Commander-Schaden-Matrix + Lethal-Radar) — wird kleiner und schärfer (Aufwand M → S–M).**
Die Code-Prüfung zeigt: Die Matrix **existiert schon zur Hälfte**. `buildCommanderMatrix` (board_ux.js) baut aus `frame.commanders[seat].received` die paarweisen Eingangs-Werte mit Stufen-Badges („☠ 21+ Tödlich", „⚠ 15+") und `commanderLine` rendert sie in jede Sitzplatte (`partie.js` Z. 1133–1134, 1189, 1280). Übrig bleibt exakt der Nordstern-Anteil:
- **Lethal-Radar-Streifen** (neu, der eigentliche Bau): eine Zeile über dem Tisch — „⚠ Sitz 3: noch 6 von Chulane (Sitz 1)" für jedes Paar ≥15, klickbar → hebt beide Sitzplatten + den Commander hervor. Daten: dieselben `frame.commanders`-Werte, reine Frontend-Aggregation über alle Sitze statt nur der eigenen Platte.
- **Ausgehende Richtung**: Die Platte zeigt heute nur *erlittenen* Schaden; die Matrix-Fläche ergänzt *ausgeteilten* (aus den `received`-Listen der anderen Sitze ableitbar — gleiche Quelle, kein neues Feld).
- **Typografie nach Pr-1**: Radar- und Platten-Zahlen in der Größe der Lebenszahl, nicht als Badge-Text.
- **Wording**: Die bestehenden Strings sind deutsch („Tödlich", „Casts unbekannt", Default „Sitz N") — PLAY-Englisch ist Claudes Lane #1984; die Radar-Strings werden von Anfang an englisch geschrieben und beim Bau mit dem #1984-Stand abgeglichen, nicht doppelt übersetzt.

**P3 (Match Report) — bekommt die playgroup-Statistik-Grammatik, mit ehrlicher Grenze.**
playgroup.gg lebt nach der Partie von Beziehungen: „Your arch-nemesis: the player you eliminate/attack most often" ([Google Play](https://play.google.com/store/apps/details?id=gg.playgroup.playgroup&hl=en_GB)). Übertragbar als **„Erzfeind der Partie"**: das Paar mit dem höchsten ausgeteilten Commander-Schaden (aus der Matrix, exakt) plus Ausscheide-Reihenfolge, soweit aus Frames ableitbar (wie im Plan markiert). **Nicht übertragbar:** „Card of the game" und Salt-/Fun-Ratings sind Abstimmungen ohne Datenbasis — subjektive Wertungen werden nicht als Messwerte dargestellt (bleibt Nicht-Ziel). Totale Schadens-Beziehungen jenseits des Commander-Schadens sind **nicht** Frame-publiziert (nur Lebens-Deltas je Frame) — eine „Gesamtschaden-Matrix" wäre Log-Ableitung und wird, wenn überhaupt, als solche etikettiert, nicht als exakte Zahl.

**P4 (Replay als Ereignis-Film) — bekommt Pr-4 als harte Regel.**
Jeder Ereignis-Eintrag benennt **Karte + Akteur** und zeigt am Hover die Karten-Vorschau (playgroup-Live-Muster) — die Klassifikation existiert (`classifyLogEntry`, board_ux.js), die Fakten (Kartennamen) existieren im Frame-Kontext. Einträge ohne erkennbare Karte werden als das angezeigt, was sie sind (Phasen-/System-Ereignis), nicht mit geratenen Namen geschmückt.

**P1 (Error Faces) — kleine Schärfung.**
Die Fehler-Fläche folgt Pr-4: Was passiert ist, wird als Ereignis mit Namen benannt (Partie, Sitz, Aktion), der nächste Schritt ist der eine große „Zukunfts"-Button rechts — Hearthstones Weiter-Button-Logik statt Button-Friedhof. Kein neuer Umfang, nur Form-Regel. Aufwand bleibt M.

### BUILD

**B1 (Deck-Health-Cockpit) — bekommt die Hero-Corner-Regel (Pr-1).**
Hearthstones Deck-Overlay zeigt beim Antippen des Decks Mana-Verteilung und Optionen **am Deck selbst** ([The Gamer's Experience, Hearthstone-Deckbau-Analyse](https://www.gamersexperience.com/2016/04/)). Schärfung: Das Cockpit ist keine neue Seite, sondern die permanente Kopf-Fläche **des Deck-Objekts** (`deckhud`) — Kurve, Zählungen und Top-3-Hebel sitzen dort, wo das Deck ist, in jeder Bau-Ansicht identisch. Aufwand bleibt M.

**B3 (Goldfish-Light) — bekommt die Hand-Physik (Pr-6).**
Die gezogenen Hände nutzen die MP-12-Pipeline-Regeln (Karten „schlagen" in den Fächer, Ziehen als Bewegung) statt starrer Einblendung — dieselbe Physik-Grammatik wie PLAY, damit sich BUILD und PLAY wie ein Produkt anfühlen. Kein neuer Umfang; Abhängigkeit zu MP-12 (Welle 1) vermerken. Aufwand bleibt M.

**B5 (Inclusion-Fläche) — keine Schärfung.** Die Referenzen haben hierzu kein stärkeres Muster (Arenas Sammlungs-Filter sind generisch); der Vorschlag bleibt wie geplant.

### SIMULATE

**S2 (Ergebnis-Story) — bekommt das „Card of the Series"-Muster.**
playgroup.gg krönt nach der Partie eine „card of the game" — als **Messwert** übersetzt: die Karte mit dem größten gemessenen Delta der Serie (mit n und CI, aus dem Serien-Detail, das die Werte schon trägt) wird die Kopfzeile der Story („Karte der Serie: X, +3,2 pp, n = 240"). Das ist die ehrliche, datengedeckte Form des playgroup-Musters — Empfehlung/Urteil bleibt der gespeicherte Entscheidungs-Text (wie im Plan). Aufwand bleibt M.

**S1 (Mission Control) — kleine Schärfung nach Pr-9.**
Der Live-Monitor bekommt playgroup-Tempo: Der wichtigste laufende Wert (aktuelles Delta mit CI) ist die größte Zahl der Fläche (Pr-1), Stopp/Fortsetzen sind HUD-gepinnte Quick Actions. Kein neuer Umfang. Aufwand bleibt L.

### Übergreifend

**X1 („Studio arbeitet") — keine Schärfung** über Pr-6 hinaus (Lade-Zustände folgen derselben Physik-Grammatik: Skelette in Ziel-Form statt Spinner — steht schon so im Plan).
**X2 (English-First BUILD) — keine Schärfung;** Abgrenzung zu #1984 (PLAY) bleibt wie geplant. Hinweis: Die in diesem Addendum zitierten deutschen PLAY-Strings (Kampf-Vorschau, Commander-Zeile) gehören zur #1984-Fläche und werden dort entschieden, nicht in X2.

---

## 4. Neue Vorschläge (aus dem Nordstern abgeleitet)

### N1 — Schadens-Zahl auf dem Tile + Lebens-Delta am Sitz (PLAY) · Aufwand S–M
**Ziel:** Pr-2 zu Ende bauen. (a) Jede Kreatur mit markiertem Schaden trägt einen eigenen Zahlen-Chip neben dem P/T-Badge: „−3" in der Schadens-Farbe — ablesbar ohne Hover, ohne Rechnen. **Niemals** wird die Toughness-Zahl selbst verändert (Arena-Fiktion, s. Abschnitt 5). (b) Ändert sich ein Leben, erscheint am Sitz für ~2 s ein Delta („−7" / „+4") in HS-Manier — die Zahl, die sich geändert hat, sagt selbst, um wie viel.
**Datenbasis (ehrlich):** `card.damage` ist Frame-publiziert (wird heute schon im Aggregations-Schlüssel benutzt, `partie.js` Z. 1000; gerendert wird nur die Klasse `hurt`, Z. 974). Lebens-Deltas sind Frame-Differenzen (die Diff-Logik existiert bereits in der Audio-Ableitung, `partie.js` Z. 3079). **Keine Bridge, keine Ableitung von Regeln** — beides sind publizierte Werte bzw. deren Differenz.
**Dateien:** `partie.js` (Tile-Render + Sitzplatte), `partie.css`; Delta-Animation über die MP-12-Pipeline-Regeln (nur transform/opacity, Reduced-Motion-Ersatz).
**Risiko:** Niedrig. Badge-Inflation ist die Gegen-Gefahr — der Chip ersetzt die `hurt`-Färbung als Schadens-Signal (ein Signal, nicht zwei).
**Abhängigkeit:** `partie.js`-Fläche — nach Welle 2 einreichen (wie Paket C im Plan); mit N2 zusammen schneiden (gleiche Render-Stellen).

### N2 — Kampf-Vorschau an den Tisch holen: projiziertes Leben als die Zahl (PLAY) · Aufwand M
**Befund zuerst (Code-geprüft):** Die Vorschau **existiert und ist tiefer als bei beiden Referenzen** — Arena und Hearthstone zeigen vor dem Kampf **keine** berechneten Ausgangs-Zahlen; das Studio schon (Oracle's Eye, #1827): `evaluateCombatPreview` (combat_preview_ux.js) rechnet aus **publizierten** Werten (P/T, Kampf-Zuordnung aus `frame.combat` bzw. der eigenen Auswahl, Lebensstände) je Kreatur Ausgang (stirbt/überlebt/unsicher mit Gründen), je Sitz Lebens-Delta + Lethal-Flag und eine Trick-Risiko-Warnung aus offenem Mana + komplexem Text. Gerendert werden: Ausgangs-Badges auf den Tiles (`preview-dies/survives/uncertain`, `partie.js` Z. 982–986), ein projizierter Lebens-Hinweis an der Sitzplatte (`seat-life-preview`, Z. 1136–1149) und ein Panel mit Sitz-Chips („40 → 33 (−7) · Tödlich", Z. 1975–1979) und Clash-Zeilen.
**Was der Nordstern daran ändert (Pr-3): nicht die Rechnung, sondern der Ort.**
- Während einer Kampf-Entscheidung wird das **projizierte Leben zur primären Zahl** der Sitzplatte (groß), der aktuelle Wert tritt klein daneben — wie bei Hearthstone ist die Zahl, die man anschaut, die Zahl, die gilt, wenn man loslässt. Der heutige `seat-life-preview`-Hinweis ist dafür zu klein und zu weit weg.
- Die Ausgangs-Badges bekommen HS-Skala: Icon + Wort („Dies" / „Survives" / „?") in Badge-Größe der P/T-Zahl statt als Anhängsel in der Badge-Reihe.
- Das Panel wird während Declare-Attackers/Blockers **sticky an der Kampfzone** verankert statt als abgesetzte Box; die Clash-Zeilen verlinken per Hover auf die beteiligten Tiles (Pfeil-Hervorhebung existiert als Muster).
- **Ehrlichkeits-Kern bleibt unangetastet und sichtbar:** Die Vorschau ist Arithmetik auf offenen Infos, **kein** Engine-Ergebnis — das Sicherheits-Badge („✓ aus offenen Infos eindeutig" / „⚠️ Mit Unsicherheiten", Z. 1959–1963) bleibt Pflichtbestandteil, Unsicherheits-Gründe bleiben an der Zeile. Versteckte Information (Handkarten, Tricks) wird weiterhin als Risiko benannt, nie weggerundet.
**Datenbasis:** vollständig vorhanden (s. o.). **Keine Bridge.** Wording der Panel-Strings ist deutsch — Englisch-Entscheid läuft über #1984 (Claude-Lane); N2 ändert Struktur/Platzierung, keine parallele Übersetzung.
**Dateien:** `combat_preview_ux.js` (nur falls Präsentations-Felder fehlen — die Rechnung bleibt), `partie.js` (Render-Stellen Z. 982–986, 1136–1149, 1950–1995), `partie.css`.
**Risiko:** Mittel — die Versuchung, die Vorschau wie ein Versprechen aussehen zu lassen; Gegenmaßnahme ist das unveränderte Sicherheits-Badge + „≈"-Grammatik bei Unsicherheit (existiert in den Chips bereits).
**Abhängigkeit:** Paket-C-Fenster (nach Welle 2); mit N1 zusammen schneiden.

### N3 — Stack-Lesbarkeit nach Arena-Muster, ehrlich zweigeteilt (PLAY) · Aufwand S (Teil a) / Bridge (Teil b)
**Vorbild:** Arena legt den Stack rechts an die Seite, Hover über einem Eintrag zeigt sein Ziel, ein großer Stack klappt zur Vollansicht in der Mitte auf ([MTGA Zone, Playing a Match](https://mtgazone.com/playing-a-match/)).
**Teil (a) — heute baubar:** Die Stack-Rail existiert (`partie.js` Z. 2502, Ordnungs-Badges; `annotateStackRail`, board_ux.js). Ergänzt wird: Hover/Klick auf einem Eintrag hebt die **Quell-Karte auf dem Brett** hervor (Abgleich über die publizierte `object_id`) und zeigt einen Controller-Sitz-Chip am Eintrag — „wessen Ding ist das, wo liegt seine Quelle". Dazu eine Aufklapp-Vollansicht der Rail bei vielen Einträgen (Arena-Muster), statt endloser Liste.
**Teil (b) — NICHT baubar, ehrlich benannt:** Ziel-Pfeile **vom Stack-Eintrag zu seinen Zielen** brauchen `targetIds[]` am Eintrag — das #1933-Audit (Q8) hat festgestellt: Stack-Einträge publizieren nur `object_id`/`name`/`controller_id`, Ziele fehlen. Das ist eine Bridge-Erweiterung und gehört **nicht** in dieses Paket (liegt bei MP-09/#1902 als [BRIDGE]-Punkt). N3 baut Teil (a) und lässt (b) als markierte Grenze stehen.
**Dateien:** `partie.js` (Rail-Render), `play_p1a.js` (Rail-Aufbau), `partie.css`. **Aufwand:** S für (a).
**Abhängigkeit:** MP-18 (Welle 2) berührt dieselbe Rail/Log-Fläche — gemeinsam schneiden oder nacheinander, nicht parallel.

### N4 — Keyword-Erklärungen am Brett („Evergreen Reminders" fürs Studio) (PLAY) · Aufwand M
**Ziel:** Jedes Keyword-Icon auf jedem Tile bekommt per Hover/Fokus einen Erinnerungs-Satz auf Englisch („Deathtouch — any amount of damage this deals to a creature is enough to destroy it"), und das Zoom-Panel listet die Keywords der Karte mit denselben Sätzen. Ein Spieler, der die Karte nicht kennt, versteht ihre Kampf-relevanten Eigenschaften, **ohne** den Oracle-Text zu parsen — Arenas „Evergreen Keyword Reminders" + Hover-Erklärungen, Hearthstones Cheat-Sheet-Hover.
**Datenbasis (ehrlich):** Die Keyword-**Erkennung** existiert (`extractKeywords`, combat_preview_ux.js — aus publiziertem Regeltext/Facts). Die **Erklärungen** sind eine statische Referenz-Tabelle Keyword → Erinnerungssatz (Regel-Referenztext wie Arenas Reminder, **keine** Engine-Daten und keine Frame-Werte; als „reminder text" gekennzeichnet). Abdeckung ehrlich begrenzen: Evergreen-Keywords + die im Korpus häufigen benannten Mechaniken; was nicht in der Tabelle steht, bekommt keinen geratenen Satz (Icon bleibt, Erklärung fehlt sichtbar).
**Dateien:** neues kleines Modul (z. B. `keywords.js`) + `partie.js` (Tile-Badges, Zoom-Panel), `partie.css`.
**Risiko:** Niedrig–mittel — Erinnerungssätze müssen regelfest sein (Quelle: Comprehensive-Rules-Glossar-Formulierungen, beim Bau je Keyword zu belegen); ein falscher Satz ist schlimmer als keiner → Tabelle mit Quellen-Disziplin bauen, im Zweifel Keyword auslassen.
**Abhängigkeit:** Keine zu MP-Paketen außer `partie.js`-Reihenfolge (Paket-C-Fenster).

### Vermerke zu laufenden Paketen (keine Doppelplanung, nur Abnahme-Schärfung)
- **MP-22 / #1947 (Passing Torch, Welle 2)** bekommt Pr-7 als Abnahme: Der entscheidende Sitz + seine Entscheidungs-Frage in Klartext müssen aus jeder Perspektive sichtbar sein — das ist der Spotlight-Zweck, jetzt mit Referenz-Maßstab.
- **MP-18 / #1943 (Broadcast-Ticker, Welle 2)** bekommt Pr-4: Ticker-Einträge benennen Karte + Akteur (Klassifikation existiert), keine Roh-Strings.
- **MP-03 / #1898 (Spielbarkeits-Leuchten, D7-Gate)** hat sein Referenz-Muster in Arena: spielbare Karten tragen eine farbige Kontur (blau bei Arena, [Hipsters of the Coast](https://www.hipstersofthecoast.com/2018/03/how-to-play-mtg-arena-the-in-match-screen/); grün bei Hearthstone). Nur als Muster-Vermerk für die D7-Lane abgelegt — **kein** Bau in diesem Programm.

---

## 5. Was sich wegen Multiplayer / Studio-Doktrin NICHT überträgt

**Von Arena (1v1 → 4–6 Sitze):**
- **Ein Gegner, ein Spiegel-Layout.** Arenas Brett ist auf genau einen Gegner zugeschnitten (sein Porträt, seine Zonen, gespiegelt). Bei 4–6 Sitzen braucht jeder Sitz eine gleichrangige Platte; die „Hero Corner" wird zur Sitzplatten-Systematik (Pr-1), nicht zu einem großen Feind-Porträt.
- **Rope/Zeitdruck & Timeout-Tokens.** Arena bestraft Langsamkeit mit einem brennenden Seil. Das Studio hat keinen Zug-Timer (Mensch + KI-Sitze, lokal, Analyse-Zweck) — Zeitdruck ist hier kein Feel-Ziel und wird nicht eingeführt.
- **Priority-Automatik mit Bluff-Wert.** Arenas Auto-Pass-Standard und das Informations-Leck („der Gegner bekommt Priority → er hat einen Trick") sind 1v1-Wettkampf-Mechanik. Im Studio ist Priority-Transparenz (Pr-7) ein Lesbarkeits-Ziel für fünf Wartende, kein Bluff-Spiel; die Schritt-Stopps existieren bereits explizit (#1900) statt als versteckter Experten-Modus (Full Control).
- **7er-Reihen und Zwei-Reihen-Brett.** Arena/Hearthstone deckeln das Brett hart (7 Minions). Commander-Bretter sind ungedeckelt — die Antwort des Studios bleibt Aggregation (Stapel + große Zahl, Owner-Regel), nicht Deckelung.
- **Schaden als reduzierte Toughness.** Arena zeigt markierten Schaden wie gesenkte Toughness und warnt selbst, dass das falsch verstanden wird. Die Studio-Doktrin (keine erfundenen Werte) verbietet die Fiktion: Schaden ist eine eigene Zahl (N1), Toughness bleibt die publizierte.
- **Auto-Tap als Standard mit verstecktem Plan.** Übertragen wird nur Arenas *Vorschau-des-Plans* (Pr-3), wo die Engine einen Plan publiziert. Ein Frontend-Dry-Run zur Tap-Vorschau ist im #1933-Audit verworfen (MP-19, [ENGINE]) und bleibt draußen.
- **Kosmetik-Wirtschaft** (Emotes, Pets, Card Styles, Crafting) — kein lokales Studio-Ziel, keine Datenbasis, draußen.

**Von Hearthstone:**
- **Kein Blocker-Schritt, keine Responses.** Hearthstones Angriffs-Gefühl (ziehen, loslassen, Treffer) funktioniert, weil niemand reagieren kann. Magic-Kampf hat Blocker-Deklaration und Priority — das Studio ersetzt den fehlenden „Sofort-Treffer" durch die Vorschau (N2), nicht durch Weglassen von Schritten.
- **30-Karten-Decks, 1 Gegner, Helden-Fähigkeit/Waffe als feste Ecke.** Commander: 100 Karten, Commander-Zone + paarweiser Schaden sind die tragenden Strukturen — die „Ecke" des Sitzes trägt deshalb Commander + Casts + Eingangs-Schaden statt Waffe/Hero Power.
- **Karten ohne Text auf dem Brett** funktioniert bei Hearthstone, weil seine Karten ~1 Fähigkeit haben. MTG-Karten sind mehrzeilig — deshalb Pr-8 (Reduktion + Erklärungs-Hover) statt HS-Textlosigkeit.

**Von playgroup.gg:**
- **Soziale Wertungen** (Salt Points, Fun-Rating, „Card of the Game"-Wahl, ELO, Accounts, Cloud-Sync, Leaderboards) — das Studio ist lokal und messwert-ehrlich; übernommen wird nur die **Darstellungs**-Grammatik (paarweise Werte, Schwellen-Meldungen, Beziehungs-Statistik aus echten Zahlen), keine Abstimmungs- oder Konto-Features.
- **Touch-Gesten auf einem geteilten Gerät** (Swipe/Hold) — Maus-UI auf einem Bildschirm; übernommen wird das Tempo-Prinzip (Pr-9), nicht die Geste.

---

## 6. Feel-Abnahme-Checkliste (prüfbar, je Partie/Stichprobe)

Eine Partie „fühlt sich wie der Nordstern an", wenn **alle** Punkte zutreffen. Prüfung jeweils: benannte Stichprobe (gespielte Partie mit ≥4 Sitzen, ein voller Kampf, ein Stack mit ≥3 Einträgen) oder Code-/DOM-Befund.

**Schaden & Leben (der Owner-Kern):**
- [ ] Der markierte Schaden **jeder** Kreatur auf dem Brett ist als Zahl ablesbar — ohne Hover, ohne Klick, ohne Rechnen. (N1)
- [ ] Die Lebensstände **aller** Sitze sind in <1 s erfassbar: eine Blickachse, größte Zahl je Platte, keine Zahl kleiner als die P/T-Zahlen der Kreaturen. (Pr-1)
- [ ] Für **jedes** Sitzpaar ist der Commander-Schaden in ≤2 Interaktionen ablesbar, und jedes Paar ≥15 ist **ohne jede Interaktion** als Warnung sichtbar (Radar/Platte). (P2 geschärft)
- [ ] Während Declare-Attackers/Blockers zeigt jede betroffene Sitzplatte das **projizierte** Leben als Hauptzahl; das Unsicherheits-Siegel der Vorschau ist gleichzeitig sichtbar — Vorschau sieht nie aus wie ein Ergebnis. (N2)
- [ ] Jede Kreatur im Kampf trägt ihr Ausgangs-Badge (stirbt/überlebt/unsicher) in derselben Größenordnung wie ihre P/T-Zahl. (N2)
- [ ] Eine Lebensänderung erzeugt genau ein sichtbares Delta am richtigen Sitz — kein Ereignis ohne Reaktion, keine Reaktion ohne Ereignis. (N1/Pr-6)

**Effekte & Verlauf:**
- [ ] Der Auslöser jedes sichtbaren Effekts ist im Verlauf mit **Quelle (Karte + Sitz)** benannt — kein Eintrag besteht nur aus Roh-Text oder einer ID. (Pr-4)
- [ ] Das Ziel einer Fähigkeit/eines Spruchs ist **ohne Log-Lesen** erkennbar: Pfeil oder Hervorhebung verbindet Quelle und Ziel, solange die Wahl offen ist. (Pr-3; für Stack-Einträge gilt die ehrliche Grenze aus N3 Teil b)
- [ ] Hover auf einem Stack-Eintrag hebt seine Quell-Karte auf dem Brett hervor und nennt den kontrollierenden Sitz. (N3a)
- [ ] Keyword-Erklärung ohne Kartenkenntnis: Hover/Fokus auf **jedem** Keyword-Icon eines Tiles zeigt einen Erinnerungssatz; ein Test-Spieler, der die Karte nie gesehen hat, kann danach sagen, was das Keyword im Kampf bedeutet. (N4, Arena-Kriterium)
- [ ] Der Zoom einer Karte ist von **jeder** Fläche aus gleich: Brett, Stack, Friedhof, Exil, Log — ein Weg, ein Aussehen. (Pr-8, Arena-Rechtsklick-Muster)

**Priority & Tisch-Gefühl:**
- [ ] Aus der Perspektive **jedes** Sitzes ist jederzeit erkennbar, welcher Sitz gerade entscheidet und **was** er entscheidet (Klartext), ohne dass der eigene Prompt offen sein muss. (Pr-7)
- [ ] Angriff erklären und Blocker setzen gelingen jeweils in einem durchgehenden Zug (Ziehen/Klicken → Pfeil → Vorschau-Zahlen), ohne Menü oder Moduswechsel. (Pr-9/Pr-3)
- [ ] Ein großer Moment (Wipe, Lethal, ≥10 neue Permanents) hat genau eine starke Reaktion (Bild + Ton), ein kleiner Moment eine kleine — Stärke ∝ Ereignis, Reduced Motion ersetzt beides regelhaft. (Pr-6)
- [ ] Kein Brett-Zustand erfordert Zoomen oder Scrollen, um die Frage „wer stirbt gerade woran?" zu beantworten: Bretter bleiben aggregiert und übersichtlich (Owner-Regel). (Pr-8)

**Bereichs-Ergänzungen:**
- [ ] BUILD: Kurve, Zählungen und Top-Hebel sind am Deck-Objekt sichtbar, ohne einen Tab zu öffnen. (B1 geschärft)
- [ ] BUILD: Eine gezogene Starthand (Goldfish) fühlt sich an wie Ziehen in PLAY (gleiche Karten-Physik), und ist als Simulation etikettiert, die in keiner Zahl zählt. (B3 geschärft)
- [ ] SIMULATE: Das Urteil einer Serie steht in einem Satz über der Tabelle; die „Karte der Serie" trägt n + CI direkt an der Zahl. (S2 geschärft)
- [ ] SIMULATE: Im laufenden Lauf ist das aktuelle Delta die größte Zahl der Fläche; Stopp/Fortsetzen sind ohne Suchen erreichbar. (S1 geschärft)

---

## 7. Wirkung auf die Paketfolge (nur Änderungen gegenüber dem Plan)

- **Paket C (PLAY-Show)** wächst um **N1 + N2** (gleiche Render-Flächen wie P2 — ein Schnitt) und **N4**; P2 schrumpft darin auf Radar + Ausgehend + Typografie (S–M). C bleibt nach Welle 2.
- **N3 Teil (a)** dockt an Paket C an (Rail-Fläche wie MP-18-Nachbarschaft); **N3 Teil (b)** wird **nicht** gebaut (Bridge-Grenze, bei MP-09/#1902 vermerkt).
- **Pakete A, B, D, E, F** bleiben; B1/B3/S1/S2 tragen die Schärfungen aus Abschnitt 3 ohne Aufwands-Änderung (außer P2: M → S–M).
- **Nicht-Ziele des Plans gelten unverändert fort** (keine Regeln/Bridge/Engine, keine erfundenen Werte, keine fremden Lanes, kein A11y-Rückbau, Englisch als Hauptsprache) — Abschnitt 5 ergänzt sie um die nicht übertragbaren Referenz-Muster.

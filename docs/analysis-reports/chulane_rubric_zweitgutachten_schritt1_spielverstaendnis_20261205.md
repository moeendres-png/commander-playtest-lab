# Chulane-Kartenverständnis — Versiegelter Erstentwurf (Schritt 1, blind)

- **Datum:** 2026-12-05
- **Rolle:** Unabhängiger Zweitgutachter (Fremd-Familie)
- **Status:** **VERSIEGELTER ERSTENTWURF** — vor jeglicher Lektüre bestehender Bewertungsraster (`data/research/chulane_rubric_*`), bestehender Rating-Berichte (`docs/analysis-reports/rating_*`), Nutzungs-/Beliebtheitsdaten (EDHREC, Archidekt, TopDeck, Playgroup) oder laufender Raster-Issues erstellt. Dieser Text wird nachträglich nicht verändert; spätere Abweichungen oder Ergänzungen in Schritt 2 und Schritt 3 werden ausdrücklich als Abweichung zu diesem Erstentwurf gekennzeichnet.
- **Source Lock (Repo-Basis):** `main` @ `381e6cc766ac793d1575ad088ad8bbdc7070f24a`
- **Verwendetes Primärmaterial (ausschließlich):**
  - `data/research/collection_1655/01_CARD_IDENTITY.csv` & `05_INVENTORY_CURRENT.csv` (Oracle-Texte, Manakosten, Typzeilen, Farbidentität, Legalität, Verfügbarkeit — `DIRECTLY_VERIFIED`)
  - `data/research/roles_1655/roles_s1..s5*.json` (funktionale Rollen-Tags ohne Bewertungs- oder Nutzungsdaten — `CODE_DERIVED`)
  - `data/decks/chulane_current.txt` (aktuelle 100-Karten-Basisliste — `DIRECTLY_VERIFIED`)
  - `data/deck_guides/guides/chulane.md` & `docs/OWNER_DECK_FOCUS_CURRENT.md` (Spielplan-Kontext, aktiver Owner-Deck-Fokus — `MODELED` / Policy)
  - Offizielle Magic: The Gathering Comprehensive Rules (Commander-Format, Stack/Cast-Trigger, Farbidentität, Multiplayer-Regeln)

---

## 1. Fakten zum Chulane-Pool und zur aktuellen Basisliste

### 1.1 Der Commander

- **Chulane, Teller of Tales** (`{2}{G}{W}{U}`, MV 5, Legendary Creature — Human Druid, Farbidentität `WUG`):
  - `Vigilance`
  - `Whenever you cast a creature spell, draw a card, then you may put a land card from your hand onto the battlefield.`
  - `{3}, {T}: Return target creature you control to its owner's hand.`

**Regeltechnische Kernpunkte (Comprehensive Rules):**
1. **Cast-Trigger, kein ETB-Trigger:** Chulanes zweiter Absatz löst beim *Wirken* (Cast) eines Kreaturenzaubers aus und liegt auf dem Stack *über* dem Kreaturenzauber. Er verrechnet sich daher **vor** der Kreatur selbst — und auch dann, wenn der Kreaturenzauber gecountert wird. Praktische Konsequenz: Eine Karte wie `Environmental Scientist` (`ETB: suche ein Standardland auf die Hand`) legt das gesuchte Land erst *nach* Chulanes Cast-Trigger auf die Hand; sie füllt also die Hand für den *nächsten* Cast-Trigger, nicht für denselben. Umgekehrt erlaubt eine gezogene Landkarte aus Chulanes Draw-Teil im selben Trigger sofort das Ablegen aufs Spielfeld.
2. **„Put onto the battlefield" ≠ „Play a land":** Chulanes Trigger verbraucht keinen regulären Land-Drop pro Zug, erlaubt beliebig viele Land-Abwürfe pro Zug (solange man Länder auf der Hand hat und Kreaturen wirkt) und löst Landfall-Fähigkeiten sofort aus. Das Land kommt **ungetappt** ins Spiel, sofern die Landkarte selbst nichts anderes besagt — wodurch ungetappte Länder (und mit `Horizon Explorer` sogar Taplands/Bounce-Lands) unmittelbar Mana für die nächste Kreatur liefern.
3. **Commander-Steuer und Zielscheibe:** Mit MV 5 und drei Farbpips (`G`, `W`, `U`) ist Chulane weder billig noch farbgenügsam. Nach einem Removal kostet er 7 Mana (`{4}{G}{W}{U}`), nach zwei Removals 9 Mana. Zugleich ist seine aktive Fähigkeit `{3}, {T}` ein langsamer, tap-gebundener Not-Motor (erfordert fehlende Einsatzverzögerung oder Eile/Hast). Ein tragfähiges Chulane-Deck darf sich daher nicht blind darauf verlassen, dass Chulane ungestört liegen bleibt.

### 1.2 Empirische Struktur des Bant-Sammlungspools (`01_CARD_IDENTITY.csv`)

Aus den 1.655 Karten der Sammlung sind **927 Karten** sowohl `commander_legal` (`True` oder `1`) als auch innerhalb der Farbidentität `WUG` (davon 3 Standardländer `Forest`, `Island`, `Plains`, Chulane selbst, sowie 1 aktuell für Gegnerdecks reservierte Karte `Reclamation Sage` → 922 nicht-triviale Pool-Kandidaten; 5 weitere Karten tragen noch eine leere Farbidentitäts-Spalte, sind aber farblose Artefakte/Länder).

| Primärtyp | Anzahl im WUG-Pool (n = 927) | Mittlerer MV | Median-MV |
|---|---:|---:|---:|
| Creature | 479 (51,7 %) | 3,43 | 3,0 |
| Instant | 146 (15,7 %) | 2,29 | 2,0 |
| Artifact (ohne Artefaktkreaturen) | 82 (8,8 %) | 2,23 | 2,0 |
| Enchantment | 81 (8,7 %) | 2,90 | 3,0 |
| Land | 69 (7,4 %) | 0,00 | 0,0 |
| Sorcery | 66 (7,1 %) | 3,70 | 4,0 |
| Planeswalker | 4 (0,4 %) | 4,00 | 4,0 |

**Strukturelle Befunde aus der direkten Inspektion des Primärmaterials:**
1. **Starke Rechtsschiefe Richtung Draft- und Einsteiger-Material:** Allein unter den 479 Kreaturen finden sich 22 reine Vanilla-Kreaturen (z. B. `Savannah Lions`, `Grizzly Bears`, `Axebane Stag`, `Phyrexian Hulk`) und 26 reine Keyword-/French-Vanilla-Kreaturen (`Abbey Griffin`, `Suntail Hawk`, `Giant Spider`). Hinzu kommen dutzende enge Block-/Tribal-Karten ohne Dichte im Pool (Allies wie `Hada Freeblade`, Kithkin wie `Rustic Clachan`, Gates wie `Maze's End`, Off-Color-Bedingungen wie `Wild Nacatl` ohne Mountains) sowie im Bant-Kontext **mechanisch tote Karten** (z. B. `Rocky Tar Pit` sucht nur Swamp/Mountain; `Wastes` produziert `{C}` statt einer Bant-Farbe).
2. **Klare Spitze an echten Commander- und Chulane-Karten:** Im Pool liegen zugleich hochkarätige Commander-Staples (`Sol Ring`, `Swords to Plowshares`, `Path to Exile`, `Veil of Summer`, `Silence`, `Counterspell`, `Dovin's Veto`, `An Offer You Can't Refuse`, `Arcane Denial`, `Command Tower`, `Exotic Orchard`, `Farewell`, `Nature's Lore`, `Farseek`, `Crop Rotation`, `Faerie Mastermind`, `Narset, Parter of Veils`) und starke Chulane-spezifische Motoren/Payoffs (`Shrieking Drake`, `Whitemane Lion`, `Fleetfoot Panther`, `Kor Skyfisher`, `Llanowar Elves`, `Elvish Mystic`, `Arbor Elf`, `Avacyn's Pilgrim`, `Sakura-Tribe Elder`, `Wood Elves`, `Springbloom Druid`, `Tireless Provisioner`, `Tireless Tracker`, `Tatyova, Benthic Druid`, `Oracle of Mul Daya`, `Bennie Bracks, Zoologist`, `Horizon Explorer`, `Koma, Cosmos Serpent`, `Felidar Retreat`, `Rampaging Baloths`, `Academy Manufactor`, `Adrix and Nev, Twincasters`, `Tangletrove Kelp`, `Psychosis Crawler`, Bounce-Länder `Azorius Chancery`/`Selesnya Sanctuary`/`Simic Growth Chamber`).
3. **Echte Anti-Synergien im Pool:** Der Pool enthält Karten, die Chulanes Kernplan aktiv sabotieren — allen voran `Rule of Law` (verhindert Mehrfach-Casts pro Zug), symmetrische Karten-/Land-Geschenke für drei Gegner (`Rites of Flourishing`, `Dictate of Kruphix`), oder land-/board-zerstörende Effekte gegen das eigene Kreaturendeck (`Stormtide Leviathan`, `Winds of Rath` bei geringer Aura-/Enchantment-Dichte).
4. **Aktuelle Basisliste (`data/decks/chulane_current.txt`):** 36 Länder, 42 Kreaturen (inkl. Chulane), 7 Instants, 6 Artefakte, 4 Sorceries, 4 Enchantments, 1 Planeswalker; Nichtland-MV-Schnitt 3,02. Der Ist-Bau kombiniert einen **Chulane-Kreaturen-/Bounce-Kern** (`Shrieking Drake`, `Whitemane Lion`, `Fleetfoot Panther`, Mana-Dorks, ETB-Ramp) mit einem ausgeprägten **Clue-/Token-/Landfall-Subpaket** (`Lonis`, `Tireless Tracker`, `Tireless Provisioner`, `Academy Manufactor`, `Adrix and Nev`, `Ethereal Investigator`, `Wavesifter`, `Erdwal Illuminator`, `Tezzeret`, `Tangletrove Kelp`, `Mechanized Production`, `Tatyova`, `Felidar Retreat`, `Rampaging Baloths`). Wichtig für die Bewertungsmethodik: Eine allgemeine Chulane-Kartenbewertung darf **nicht** blind annehmen, dass jedes Chulane-Deck dieses Clue-Subpaket spielt — Paket-Abhängigkeit muss als eigene Deckbau-Steuer sichtbar bleiben!

---

## 2. Commander-Regeln und Spielplan-Logik (Erstprinzipien)

### 2.1 Was macht eine Karte im 4-Spieler-Commander stark?

Vier Strukturgesetze des 4-Spieler-Commanders (40 Lebenspunkte, 3 Gegner, 120 gegnerische Lebenspunkte, 99-Karten-Singleton, Command Zone) trennen Commander fundamental von 1v1-Constructed und Limited:

1. **Die 1-zu-1-Asymmetrie:** Jeder 1-zu-1-Abtausch (Spot-Removal, einzelner Counterspell, einzelner Discard) kostet mich 1 Karte und genau *einen* Gegner 1 Karte — die beiden unbeteiligten Gegner gewinnen relativ je +1 Karte. Deshalb sind 1-zu-1-Antworten in 4P nur dann stark, wenn sie (a) extrem mana-effizient und instant-speed sind (`{W}`/`{1}{U}`, um das Tempo-Verhältnis zu drehen oder eine spielentscheidende Bedrohung/Kombo zu stoppen), (b) flexibel über mehrere Permanent-Typen wirken (`Beast Within`, `Stroke of Midnight`, `Dovin's Veto`), oder (c) den eigenen Spielmotor schützen (`Veil of Summer`, `Tyvar's Stand`, `Silence`). Mittelmäßige 3–4-Mana-1-zu-1-Antworten brechen in 4P ein.
2. **Multiplayer-Skalierung (3 Gegner / 4 Züge pro Tischrunde):** Karten, die pro Gegner (`Ethereal Investigator`, `Killer Service`), in *jeder* Upkeep/End-Step (`Koma`, `Bennie Bracks`), oder auf Aktionen *jedes* Gegners (`Faerie Mastermind`, `Aerial Extortionist`, `Narset`) skalieren, gewinnen im 4P-Format massiv an Wert. Umgekehrt verlieren klassische 1v1-Aggro-Körper (`Savannah Lions`, `Loam Lion`, Vanilla-4/4s) drastisch, weil ein einzelner Angreifer gegen 120 Lebenspunkte und drei Blocker-Boards kaum eine Uhr stellt.
3. **Singleton-Konsistenz & Commander-Garantie:** In 99 Einzelkarten sinkt die Wahrscheinlichkeit auf jede konkrete 2-Karten-Kombination drastisch, **außer** eine Hälfte sitzt garantiert in der Command Zone (Chulane). Synergien *mit dem Commander* sind deshalb strukturell verlässlicher als Synergien zwischen zwei beliebigen der 99 Karten — unter der Bedingung, dass Chulane bezahlbar ins Spiel kommt und überlebt.
4. **Tempo- und Board-Wipe-Realität:** In 4P-Spielen vergehen drei gegnerische Züge zwischen zwei eigenen Zügen. Teure Karten ohne sofortige Wirkung (ETB, Cast-Trigger, Flash, Haste oder Schutz), die eine volle Tischrunde überleben müssen, tragen hohes Removal-/Wipe-Risiko.

### 2.2 Der spezifische Chulane-Spielplan (3 Phasen)

Ein starkes Chulane-Deck folgt einer klaren Drei-Phasen-Architektur:

- **Phase 1 — Beschleunigung & 3-Farben-Stabilisierung (Züge 1–3):**
  Chulane kostet `{2}{G}{W}{U}`. Jede Runde früher, in der Chulane liegt (Zug 3–4 statt Zug 5–6), entscheidet über die Partie. Deshalb sind **1-Mana-Mana-Dorks** (`Llanowar Elves`, `Elvish Mystic`, `Arbor Elf`, `Avacyn's Pilgrim`), **premium MV-1–2-Ramp** (`Sol Ring`, `Nature's Lore`, `Farseek`, `Arcane Signet`, `Sakura-Tribe Elder`, `Talisman`-Reihe) und **ungetapptes 3-Farben-Fixing** (`Command Tower`, `Exotic Orchard`, Checklands/Tangolands) die strukturell wertvollsten frühen Slots. Mana-Dorks haben einen einzigartigen Doppelwert: Früh bringen sie Chulane eine Runde schneller; spät werden sie mit Chulane zum 1-Mana-Cantrip + Land-Drop!
- **Phase 2 — Chulane-Landung, Schutz & Engine-Zündung (Züge 4–6):**
  Sobald Chulane liegt, kippt das Spiel von „Ramp" auf **Cast-Velocity + Land-Drop-Schleifen**:
  - **Self-Bounce-Motoren** (`Shrieking Drake`, `Whitemane Lion`, `Fleetfoot Panther`, `Kor Skyfisher`) verwandeln verfügbares Mana wiederholbar in Karten + Land-Drops; Flash-Varianten (`Whitemane Lion`, `Fleetfoot Panther`) schützen Chulane zugleich vor gezieltem Removal und Board-Wipes!
  - **Bounce-Länder** (`Simic Growth Chamber`, `Selesnya Sanctuary`, `Azorius Chancery`) lösen Chulanes zweiten Engpass („keine Länder mehr auf der Hand für den Trigger") und erzeugen 2 Mana pro Land-Slot — in Chulane deutlich stärker als im generischen Commander.
  - **Schutz- und Stack-Interaktion** (`Veil of Summer`, `Lightning Greaves`, `Swiftfoot Boots`, `Tyvar's Stand`, `Counterspell`, `Dovin's Veto`, `Arcane Denial`, `Silence`) verhindert, dass Chulane bei MV 5 sofort zum 7-Mana-Steuerfall wird.
- **Phase 3 — Redundante Motoren & 4P-Abschluss (Züge 6+):**
  Kartenziehen allein gewinnt keine 4P-Partie. Chulane braucht:
  - **Sekundäre Motoren ohne Chulane-Zwang** (`Tatyova`, `Tireless Tracker`, `Tireless Provisioner`, `Oracle of Mul Daya`, `Bennie Bracks`, `Faerie Mastermind`, `Lonis`), damit das Deck nicht kollabiert, wenn Chulane zweimal entfernt wird.
  - **Skalierbare 4P-Finisher** (`Koma, Cosmos Serpent`, `Felidar Retreat`, `Rampaging Baloths`, `Tangletrove Kelp` im Clue-Build, `Psychosis Crawler`, `Champion of Lambholt`), die aus Karten-, Land- oder Token-Überschuss echten Tischdruck über 120 gegnerische Lebenspunkte machen.
  - **Not-Resets / Problem-Löser** (`Swords to Plowshares`, `Path to Exile`, `Farewell`, `Beast Within`, `Stroke of Midnight`, `Loran of the Third Path`, `Angel of Finality`), um gegnerische Motoren/Friedhöfe/Combos zu stoppen.

### 2.3 Die sechs Kernfaktoren der Kartenstärke im Chulane-Deck

1. **Funktion im Spielplan:** Erfüllt die Karte eine echte, knappe Aufgabe im 4P-Chulane-Plan (Früh-Ramp, Fixing, Engine/Draw/Bounce, Schutz/Interaktion, Redundanz, Finisher)? Eine Karte ohne klare Rolle (z. B. ein nackter Kampf-Körper) hat keinen Anspruch auf einen der ~63 Nichtland-Slots.
2. **Mana-Effizienz:** Nicht nur der aufgedruckte MV zählt, sondern die *Gesamtkosten* aus MV, Farbpips im 3-Farben-Deck, versteckten Aktivierungskosten (Equip, Clue `{2}`, Tap-Verzögerung) und Geschwindigkeitsklasse (Instant/Flash/sofortiger ETB vs. Sorcery/„überlebt eine Tischrunde"). Da Chulane selbst MV 5 besetzt, stehen MV-4–6-Karten unter besonders hohem Rechtfertigungsdruck.
3. **Austauschbarkeit gegenüber Peers (Opportunitätskosten):** Ein Commander-Deck hat harte Slot-Budgets (~35–38 Länder, ~10–14 Ramp, ~8–12 Interaktion/Schutz, ~35–42 Kreaturen). Eine Karte ist nur so gut wie ihr Abstand zu den Alternativen im selben Slot. Ein strikt übertroffener 3-Mana-Counter (`Cancel`) oder ein bedingungsloses Tapland ohne Bonus (`Selesnya Guildgate`) verliert seinen Slot sofort an bessere Peers — selbst wenn der Effekt isoliert „nützlich" klingt. Umgekehrt hebt Einzigartigkeit im Slot (`Shrieking Drake`, `Swords to Plowshares`, `Command Tower`) die Stärke stark an.
4. **Risiko und Deckkosten (Boden, Paket-Steuer, Fallstricke):**
   - *Commander-Abhängigkeit (Floor ohne Chulane):* Was leistet die Karte, wenn Chulane tot oder im Command Zone bei 7 Mana liegt?
   - *Paket-Steuer (Deckbaukosten):* Verlangt die Karte 10–15 andere Paketkarten (Clues, Artefakte, Elfen, +1/+1-Counter, Gates), um überhaupt zu funktionieren? Eine solche Karte hat einen hohen *bedingten* Wert im passenden Sub-Build, aber höhere Opportunitätskosten und niedrigeren allgemeinen Boden als eine selbsttragende Karte.
   - *Spielrisiko:* 2-zu-1-Anfälligkeit (Auren), symmetrischer Gegnervorteil in 4P (`Rites of Flourishing`), Farb-Lock (`{G}{G}{G}`), Dead-Draw-Risiko.
5. **Synergie gegen rohe Stärke (Kein Additions-Fehlschluss!):**
   Ein zentraler Konstruktionsfehler naiver Bewertungsraster ist die schlichte lineare Addition von „Rohstärke" und „Commander-Synergie":
   - Bestraft man Nicht-Kreaturen für fehlenden Chulane-Trigger, werden `Sol Ring`, `Swords to Plowshares`, `Veil of Summer` und `Command Tower` systematisch unterbewertet.
   - Belohnt man umgekehrt jede billige Kreatur pauschal für „löst Chulane aus", werden wertlose 1-Mana-Körper (`Savannah Lions`, `Suntail Hawk`) künstlich aufgebläht.
   - **Korrekte Logik:** Rohstärke und echte Chulane-Synergie wirken **komplementär (neutraler Ausgangspunkt = 0)**, nicht bestrafend für Nicht-Kreaturen; echte Anti-Synergie (`Rule of Law`, tote Länder wie `Rocky Tar Pit`) wirkt als **harter Abzug bzw. Veto**. Und bloßes „ist eine Kreatur" ist **keine** besondere Synergie — erst konkrete Multiplikation des Chulane-Plans (Self-Bounce, Kreatur-Ramp, Land-in-Hand/Landfall, Flash-Schutz auf Kreatur, günstiger ETB-Kettenwert) zählt als echte positive Synergie!
6. **Kontext (Pod-Größe und Bracket):**
   Ohne explizit fixierten Referenzkontext ist jede Kartenbewertung unterbestimmt. Für dieses Modell gilt verbindlich:
   - **Pod-Größe:** **4-Spieler-Commander** (Standard-Pod; 3 Gegner, 40 Leben). Abweichungen für 1v1/2P oder 5–6P sind kein versteckter Durchschnitt, sondern würden eigene Kontext-Korrekturen verlangen.
   - **Power-Level / Bracket:** **Bracket 3 („Upgraded / Optimized Casual", Non-cEDH)** — typische Spielentscheidung in Zügen 6–10, starker Synergie- und Engine-Fokus, kompakte Stack- und Board-Interaktion, keine cEDH-Fast-Mana-/Turn-2-Thoracle-Voraussetzung.
   - **Referenzrahmen der Skala:** **Absolute Chulane-Commander-Spielbarkeit im Bracket-3-Universum** (NICHT reiner Pool-Perzentilrang der 922 Karten!). Begründung: Ein reiner Pool-Rang verschiebt sich bei jedem Neuzugang in der Sammlung und bläht schwache Karten in dünn besetzten Rollen künstlich auf. Gleichzeitig verhindert die Festlegung auf Bracket 3 (statt cEDH), dass das gesamte reale Deckbau-Spektrum der Sammlung im Bereich 10–60 zusammengedrückt wird.

---

## 3. Abgeleitetes eigenes Bewertungsmodell (Kriterien K1–K5)

Jede Karte wird anhand von **fünf möglichst orthogonalen Kriterien** analysiert, bevor der Gesamtwert `G` (0–100) vergeben wird. Doppelzählung wird vermieden, indem jedes Kriterium genau eine analytische Frage beantwortet:

| Kürzel | Kriterium | Skala | Zentrale Prüffrage (mit Orthogonalitätsgrenze) |
|---|---|---|---|
| **K1** | **Rollen- & Spielplan-Wirkung (4P)** | `0–10` | Wie stark trägt der Effekt der Karte in ihrer besten legitimen Rolle den 4P-Chulane-Spielplan (Ramp/Fixing, Engine/Draw/Bounce, Schutz/Interaktion, Payoff/Finisher)? Berücksichtigt 4P-Skalierung; *noch ohne* Kostenabzug (K2) und *ohne* Nicht-Kreatur-Abzug. |
| **K2** | **Mana- & Tempo-Effizienz** | `0–10` | Wie günstig ist die Karte im Verhältnis zu ihrem Effekt (MV, Farbpips in Bant, versteckte Aktivierungskosten, Instant/Flash/ETB-Timing vs. Wartezeit; bei Ländern: Untapped-Quote & Farbdeckung)? |
| **K3** | **Chulane-Synergie (vorzeichenbehaftet)** | `−4 bis +4` (`0 = neutral`) | Multipliziert die Karte Chulanes Mechanik (Cast-Trigger, Land-Drop aus Hand, Bounce-Schleife, Landfall, Kreatur-Ramp/Schutz) über ihren Grundwert hinaus (`+1` bis `+4`), ist sie neutral (`0` — z. B. universelle Nicht-Kreatur-Staples), oder arbeitet sie aktiv gegen den Plan (`−1` bis `−4`, z. B. `Rule of Law`, symmetrischer Nachteil, totes Land)? **Bloßer Kreaturentyp ohne Spielplan-Beitrag ergibt `0`!** |
| **K4** | **Boden, Verlässlichkeit & Deckkosten** | `0–10` | Wie robust ist die Karte ohne Chulane im Spiel, wie niedrig ist ihre Paket-Steuer (z. B. Clue-/Elf-/Artefakt-/Gate-Dichte), und wie gering sind 2-zu-1-, Symmetrie- oder Dead-Draw-Risiken? |
| **K5** | **Peer-Überlegenheit & Slot-Knappheit** | `0–10` | Wie stark behauptet sich die Karte gegen realistische Bracket-3-Bant-Peers im selben Funktionsslot? (`10` = Goldstandard / praktisch unersetzlich; `5` = austauschbarer Durchschnitt im Slot; `0–2` = strikt oder mehrfach übertroffen). |

### Kartenklassen-Spezifizierung (Vermeidung struktureller Fehlmessungen)

Da Länder, Kreaturen und Nicht-Kreatur-Zauber unterschiedliche Deckbau-Ökonomien haben, gelten explizite Auslegungsregeln je Klasse (bei gleicher Gesamtskala `0–100`):

1. **Länder (ca. 35–38 feste Deckslots):**
   - **K1 (Wirkung):** Qualität als Manabasis-Baustein (3-Farben-Fixing, Doppel-Mana bei Bounce-Lands, relevante Utility-Fähigkeit wie `Mystic Sanctuary`, `Reliquary Tower`, `Krosan Verge`). Ein Land, das in Bant kein legales Ziel/Mana liefert (`Rocky Tar Pit`), hat K1 = 0.
   - **K2 (Tempo/Effizienz):** Untapped-Zuverlässigkeit im Frühspiel (Züge 1–4 sind entscheidend für Turn-3/4-Chulane!). Unbedingt ungetappte Multicolor-Länder (`Command Tower`, `Exotic Orchard`) = 9–10; meist ungetappte Check-/Tango-Länder (`Glacial Fortress`, `Canopy Vista`, `Prairie Stream`) = 7–8; Fetch-Taplands/Scry-Taplands = 4–6; unbedingte Taplands ohne starken Zusatz (`Selesnya Guildgate`, `Graypelt Refuge`) = 2–3.
   - **K3 (Chulane-Synergie):** Neutral (`0`) für Standard-Fixing; positiv (`+2` bis `+3`) für **Bounce-Länder** (`Simic Growth Chamber`, `Selesnya Sanctuary`, `Azorius Chancery` — füttern Chulanes Land-Drop-Trigger und verdoppeln Landfall) sowie `Fabled Passage`/Fetch-Länder im Landfall-Kontext (`+1`); negativ (`−4`) für in Bant funktionslose Länder (`Rocky Tar Pit`) oder schädliche Tempofallen (`Rupture Spire` `−2`, `Wastes` `−2` in 3-Farben-Bant).
2. **Kreaturen (~35–42 Deckslots):**
   - **Kein pauschaler Kreaturen-Bonus:** Eine Kreatur erhält K3 > 0 *nur*, wenn sie mindestens eine echte Chulane-Verzahnung liefert (günstiger Ramp-Dork, wiederholbarer Self-Bounce, ETB-Land/Draw/Removal-Schleife, Landfall/Token-Payoff, Flash-Schutz auf Kreatur). Ein reiner Kampf-Körper ohne Spielplan-Funktion erhält K3 = 0 und niedrige K1/K5.
   - **Unterscheidung Motor vs. Einmal-Bounce:** Ein wiederholbarer Self-Bounce (`Shrieking Drake`, `Whitemane Lion`, `Fleetfoot Panther`, `Kor Skyfisher`) ist ein Motor (K3 = +3 bis +4). Ein einmaliger Gegner-Bounce-Zauber (`Unsummon`, `Into the Roil`) oder eine teure einmalige Bounce-Kreatur ohne Flash/Self-Loop ist **kein** Chulane-Motor (K3 = 0 bis +1).
3. **Nicht-Kreatur-Zauber (Instants, Sorceries, Artefakte, Verzauberungen, Planeswalker; ~20–25 knappe Slots):**
   - **Strenge Slot-Ökonomie, aber kein K3-Abzug:** Nicht-Kreaturen konkurrieren um die knappsten Plätze im Chulane-Deck; sie müssen entweder überragende Effizienz/Rollenwirkung bieten (`Sol Ring`, `Swords to Plowshares`, `Veil of Summer`, `Counterspell`, `Nature's Lore`, `Farewell`) oder ein starker Multiplikator sein (`Felidar Retreat`, `Wilderness Reclamation`, `Lightning Greaves`). Ihr K3-Neutralpunkt (`0`) verhindert jede künstliche Deckelung.

---

## 4. Eigene Skalen-Logik (0–100) und Guardrails

### 4.1 Sechs deckbau-geerdete Entscheidungsbänder

Um Drift in der Skalenmitte (typischerweise 30–65) strukturell zu bekämpfen, ist jede Punktzahl auf `0–100` an eine **konkrete Deckbau-Entscheidung** in einem optimierten Bracket-3-Chulane-Deck (4P) gebunden:

| Band | Punkte | Deckbau-Bedeutung (4P Chulane, Bracket 3) | Blinde Beispiel-Einordnung aus dem Pool (vor Bestandslektüre) |
|---|---:|---|---|
| **S — Kern-Staple / Schlüsselmotor** | **90–100** | Automatischer Pflicht-Slot (Auto-Include); extrem schwer streichbar | `Sol Ring` (~98), `Swords to Plowshares` (~95), `Command Tower` (~95), `Shrieking Drake` (~92), `Llanowar Elves` (~92), `Elvish Mystic` (~92), `Veil of Summer` (~91), `Tatyova, Benthic Druid` (~90) |
| **A — Starker Starter** | **75–89** | Klarer Hauptdeck-Kandidat (Top ~65–100 Karten für die 99); trägt eine Kernrolle souverän | `Whitemane Lion` (~87), `Tireless Provisioner` (~86), `Nature's Lore` (~86), `Arcane Signet` (~85), `Counterspell` (~84), `Dovin's Veto` (~84), `Path to Exile` (~84), `Sakura-Tribe Elder` (~83), `Tireless Tracker` (~83), `Koma, Cosmos Serpent` (~83), `Faerie Mastermind` (~83), `Bennie Bracks, Zoologist` (~82), `Exotic Orchard` (~82), `Glacial Fortress` (~80), `Farewell` (~80), `Wood Elves` (~79), `Oracle of Mul Daya` (~79), `Lightning Greaves` (~78), `Silence` (~77) |
| **B — Solide Option / Paket-Slot** | **60–74** | Ernsthafter Kandidat für die letzten ~15–25 Slots oder stark in spezifischem Sub-Paket (Clues/Tokens/Landfall) | `Fleetfoot Panther` (~73), `Felidar Retreat` (~73), `Simic Growth Chamber` (~72), `Horizon Explorer` (~71), `Farseek` (~71), `Arcane Denial` (~70), `Beast Within` (~70), `Stroke of Midnight` (~70), `Academy Manufactor` (~69, Paket-abhängig), `Loran of the Third Path` (~69), `Adrix and Nev, Twincasters` (~68, Paket-abhängig), `Swiftfoot Boots` (~67), `Kor Skyfisher` (~67), `Fumigate` (~64), `Tangletrove Kelp` (~63, hohe Paket-Steuer), `Prairie Stream` (~66) |
| **C — Situativ / Ersatz / Nische** | **45–59** | Spielbar als Budget-/Sammlungsersatz oder in engem Meta/Paket; im optimierten Bau meist verdrängt | `Cultivate` (~54 — MV 3 Sorcery, verdrängt durch Dorks/MV-2-Ramp/Wood Elves), `Temple of Mystery` (~54), `Solemn Simulacrum` (~52), `Cloudblazer` (~52), `Environmental Scientist` (~52 — schwach ohne Chulane), `Springbloom Druid` (~57), `Psychosis Crawler` (~55), `Negate` (~58), `Reliquary Tower` (~50), `Ethereal Investigator` (~56, Clue-abhängig) |
| **D — Schwach / Notfüller** | **25–44** | Deutlich ineffizient für 4P oder von zu vielen Peers übertroffen; kein regulärer Deckbau-Kandidat | `Cancel` (~34), `Selesnya Guildgate` (~30), `Graypelt Refuge` (~32), `Burnished Hart` (~36), `Confirm Suspicions` (~33), `Aether Adept` (~42), `Spellbook Seeker` / mittelmäßige Limited-Karten (~30–40) |
| **F — Unspielbar / Tot / Anti-Synergie** | **0–24** | Keine sinnvolle Funktion im 4P-Chulane-Deck, Draft-Chaff ohne Deckrolle, in Bant mechanisch funktionslos oder aktiv schädlich | `Savannah Lions` (~12), `Abbey Griffin` (~8), `Axebane Stag` (~6), `Wild Nacatl` (~10), `Wastes` (~5), `Maze's End` (~4), `Rule of Law` (~3 — aktive Anti-Synergie!), `Rocky Tar Pit` (~0 — funktionslos in WUG!) |

*(Hinweis zu den blinden Beispielwerten: Diese Punktwerte dienen ausschließlich als vorab fixierte Skalierungs-Hypothese des Erstentwurfs vor jeder Bestandslektüre; eine saubere Kalibrierung erfolgt erst über das formale Anker-Set in Schritt 3.)*

### 4.2 Verknüpfung von K1–K5 und Gesamtwert `G` (Nicht-lineare Plausibilitätsprüfung statt blinder Formel)

Ein Bewertungsmodell darf weder in reine Bauchgefühl-Zahlen abgleiten noch durch eine starre lineare Formel bei Extremfällen (Anti-Synergie, funktionslose Karten, reine Chulane-Motoren mit schwachem Boden) zerbrechen. Deshalb gilt:

1. **Referenz-Orientierungswert `G_ref` (Diagnose-Formel, kein Automatismus):**
   Für normale Karten ohne Veto-Auslöser liefert folgende Gewichtung einen transparenten Orientierungswert auf 0–100:
   $$G_{\text{core}} = 3{,}0 \cdot K_1 + 2{,}5 \cdot K_2 + 2{,}0 \cdot K_4 + 2{,}5 \cdot K_5 \quad (\text{Spanne } 0\text{–}100)$$
   $$G_{\text{ref}} = \operatorname{clip}_{[0,100]}\!\Big(G_{\text{core}} + \Delta_{\text{syn}}(K_3)\Big)$$
   mit asymmetrischem Synergie-Term:
   - Für $K_3 \ge 0$: $\Delta_{\text{syn}} = +4{,}5 \cdot K_3$ (maximal $+18$ Punkte für echte Spitzen-Motoren wie `Shrieking Drake`, sodass ein schwächerer Boden $K_4$ durch einen außergewöhnlichen Chulane-Motor ausgeglichen werden kann — aber *nur* bei hoher Effizienz $K_2$ und hohem Spielplan-Impact $K_1$).
   - Für $K_3 < 0$: $\Delta_{\text{syn}} = +8{,}0 \cdot K_3$ (bis zu $-32$ Punkte Abzug für Reibung/Anti-Synergie).
2. **Harte nicht-lineare Guardrails (Veto-Regeln):**
   - **Veto 1 (Funktionslos / Starke Anti-Synergie):** Bei mechanischer Funktionslosigkeit in Bant (z. B. `Rocky Tar Pit`) oder starker Anti-Synergie ($K_3 \le -3$, z. B. `Rule of Law`) gilt ein harter Deckel **$G \le 15$**, unabhängig von hohen Einzelwerten in $K_2$ oder $K_5$.
   - **Veto 2 (Schutz gegen die „Körper-ohne-Funktion"-Falle):** Eine Kreatur mit $K_1 \le 2$ (keine eigenständige Spielplan-Rolle) und ohne wiederholbare Engine-/Bounce-Funktion ($K_3 \le 0$) darf **nicht über $G = 30$** steigen, selbst bei MV 1 ($K_2$ hoch).
   - **Veto 3 (Keine Nicht-Kreatur-Bestrafung):** Bei $K_3 = 0$ existiert kein Deckel; universelle Nicht-Kreatur-Staples mit $K_1, K_2, K_4, K_5 \in [9, 10]$ erreichen problemlos $90\text{–}100$.
   - **Veto 4 (Erklärungspflicht bei Abweichung):** Weicht das holistische Band-Urteil $G$ eines Raters um **mehr als 8 Punkte** von $G_{\text{ref}}$ ab (ohne dass Veto 1–2 greift), ist eine explizite schriftliche Begründung Pflicht — andernfalls gilt die Bewertung als intern inkonsistent und muss revidiert werden.
3. **Warum keine reine Formel und kein reines Bauchgefühl?**
   - Reines Bauchgefühl ohne Teilkriterien erzeugt systematischen Drift in der Skalenmitte (30–65) und unbemerkte Bias-Muster (z. B. Kreaturen-Aufwertung, Einmal-Bounce-Überschätzung).
   - Eine starre lineare Formel ohne Veto-Regeln und Band-Anker macht die Teilkriterien anfällig für „Rückwärts-Rationalisierung" und versagt bei Bottlenecks (`Rocky Tar Pit`, `Rule of Law`, `Shrieking Drake`).
   - Die Kombination aus **harten Entscheidungsbändern**, **orthogonalem 5-Kriterien-Profil mit neutralem Synergie-Nullpunkt**, **Veto-Regeln** und **8-Punkte-Konsistenzschwelle** koppelt analytische Disziplin an echte Commander-Realität.

---

## 5. Versiegelungs-Bestätigung

Dieser Erstentwurf wurde am 2026-12-05 vollständig vor der Inspektion von `data/research/chulane_rubric_*`, `docs/analysis-reports/rating_*` und den zugehörigen GitHub-Issues verfasst und als separater Commit auf dem Arbeitsbranch versiegelt. Ab Schritt 2 bleibt diese Datei unverändert.

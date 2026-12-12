# Guide-Evidence #2254 — vollständige Extraktion der 7 Pack-Quellen (2026-12-11)

Datensatz: `guide-evidence.json` (Schema `tam-guide-evidence-1`, 299 Zeilen). Alle 7 Quellen frisch gelesen (Abruf 2026-12-11, normaler Zugang, kein Moxfield). Klassifikation strikt: `recommended` = ausdrückliche positive Wertung/Funktion im Text; `conditional` = bedingt/Budget/Upgrade/anderer Build/pod-Gespräch; `mention` = genannt/erklärt ohne positive Wertung; `recommended_cut` = ausdrückliche Streich-Empfehlung. Erwähnungen/Listungen erzeugen keinen Boost. Belegzitate ≤15 Wörter. Keine Repo-Schreibzugriffe, keine Kommentare.

## Quellen (Attribution)

| Quelle | Autor | Publiziert | Update | Bracket (Quelle) |
|---|---|---|---|---|
| GameTyrant | nicht feststellbar | **2026-10-27** (Additional Details) | 2026-10-27 | keines |
| Shielded Lotus | nicht feststellbar | nicht feststellbar (Pack: 2026-10-02, unbestätigt) | — | keines („Improved Casual bis High Power") |
| Draftsim | A.L. Walser | 2026-10-12 | — | **3** |
| Nerd Leagues | nicht genannt | 2026-10-08 | 2026-10-08 | **2, 3, 4** (3 Listen, 1 Quelle) |
| FoilTilt Treaty Violation | nicht genannt | nicht feststellbar | Deckliste 2026-11-19 (Teilbericht; Neuabruf 429) | **4** |
| Archidekt Possibility Engine | nicht feststellbar | nicht feststellbar | — | keines (Primer-Text; Liste/Autor im Abruf nicht enthalten) |
| DeckCortex | Nora Kessler | **2026-10-01** | — | kein finales (Modell-Floor 3; Spellbook „Ruthless" B4+) |

Damit sind die zwei Pack-Lücken geschlossen: GameTyrant- und DeckCortex-Datum sind feststellbar (2026-10-27 bzw. 2026-10-01), im Pack beide `null`.

## Extraktion (selbst gezählt aus dem Datensatz)

- **183 `recommended`** auf 105 verschiedenen Karten; 50 `conditional`, 63 `mention`, 3 `recommended_cut` (DeckCortex: Teferi, Master of Time; Teferi, Temporal Archmage; Narset, Parter of Veils für B2-Floor).
- Je Quelle `recommended`: FoilTilt 41, Nerd Leagues 39, Draftsim 35, Possibility Engine 35, GameTyrant 18, Shielded Lotus 10, DeckCortex 5.
- **Einzelquellen-Dominanz neu berechnet: größte Quelle FoilTilt 41/183 = 22,4 %** (Pack: GameTyrant 13/17 = 76 %). Die Dominanz war ein Artefakt der Pack-Auswahl, nicht der Quellenlage.
- Karten mit Empfehlung aus ≥3 Quellen: 21 (Oath of Teferi 6; Carth the Lion, Ichormoon Gauntlet je 5); aus 2 Quellen: 24; nur 1 Quelle: 60.
- Bracket-Bezug: 115/183 Empfehlungen tragen ein quellenberichtetes Bracket (FoilTilt B4: 41+weitere; Draftsim B3: 35; Nerd Leagues je Listen-Scope). 68/183 ohne Bracket (GameTyrant, Shielded Lotus, Possibility Engine, DeckCortex). Bracket ist Listen-/Quellen-Kontext, keine Karten-Eigenschaft — B4/B5-Trennung für den Boost bleibt Sache der Kohorten-Daten, nicht der Guides. **B5: keine Quelle.**
- Listungen getrennt erfasst, nicht als Empfehlungs-Zeilen: Draftsim 100er-Liste, Nerd Leagues 3×100, FoilTilt 100 (Teilbericht; Neuabruf der Decklisten-Seite mit 429 fehlgeschlagen, nicht wiederholt). GameTyrant (Liste nur extern Moxfield, nicht geöffnet), Shielded Lotus, DeckCortex (EDHREC-Average-Analyse), Archidekt (Liste im Abruf nicht gerendert): keine zählbare Liste auf der Seite.

## Abgleich gegen das Pack (17 `recommended_for_role`)

- **Gedeckt: 13/17** (DeckCortex Vronos; FoilTilt Bloom Tender; GameTyrant Arcane Signet, Chromatic Lantern, Commodore Guff, Elspeth Sun's Champion, Farseek, Oath of Teferi, Onakke Oathkeeper, Ripples of Potential, Tomik Orzhov Lawmage; Nerd Leagues Birds of Paradise, Wrenn and Realmbreaker).
- **Überzogen attribuiert: 4/17, alle GameTyrant.** Karn's Bastion steht in der Quelle nur als Erwähnung in der Strategie-Aufzählung („other ways to keep the counters coming"), nicht im „Best cards"-Abschnitt — Pack führt sie als `recommended_for_role`. Evolving Wilds, Terramorphic Expanse, Oath of Nissa sind Budget-/bedingte Empfehlungen (Oath of Nissa ausdrücklich mit Limit: kein Fixing für Tams Aktivierung) — Pack führt sie ohne Bedingungs-Markierung als `recommended_for_role`.
- **Fehlend im Pack: 170 der 183 Empfehlungen** (FoilTilt 40, Nerd Leagues 37, Draftsim 35, Possibility Engine 35, Shielded Lotus 10, GameTyrant 9, DeckCortex 4 inkl. Kasmina, Enigma Sage und Ichormoon Gauntlet). Draftsim, Shielded Lotus und Possibility Engine haben im Pack **null** `recommended_for_role`, obwohl alle drei ausdrücklich empfehlen (35/10/35). Einzelne Pack-Einträge untertreiben zusätzlich, z. B. Ripples of Potential bei Nerd Leagues nur `listed_in_example`, Quelle: „best defensive card in the shell".
- Pack-Quellenmetadaten: GameTyrant-/DeckCortex-`published_on` null (s. o. korrigierbar); kein strukturiertes Bracket-Feld je Empfehlung (nur Quellen-Kontext) — der Datensatz führt `bracket_reported` je Zeile.

## Grenzen der Extraktion (ehrlich)

- FoilTilt ist ein Play Guide zum eigenen physischen Deck, Possibility Engine ein Deck-Primer: „empfohlen" heißt dort „als Kernfunktion/Engine/Finisher herausgestellt", keine Kauf-/Include-Empfehlung an Dritte. Wer den Boost nur auf Fremd-Empfehlungen stützen will, muss diese zwei Quellen gesondert gewichten oder ausschließen — dann bleiben 107 Empfehlungen (183−41−35), größte Quelle Nerd Leagues 39/107 = 36 %.
- Funktionsbeschreibungen ohne Wertungswort wurden als `mention` klassifiziert (z. B. DeckCortex-Crowd-Engine, FoilTilt-Kartennotizen); Grenzfälle sind im Datensatz über `kind`+Zitat prüfbar.
- Archidekt: nur Primer-Text; ob die genannten Karten alle in der aktuellen Liste stehen, ist aus dem Abruf nicht verifiziert. Shielded-Lotus-Datum/Autor und FoilTilt-Guide-Datum bleiben unbekannt (nicht 0).
- Rechte/Provenienz: Zitate sind Kurzbelege (≤15 Wörter) mit URL+Abrufdatum; Wiederverwendung im Repo braucht die übliche Provenienz-Angabe je Quelle.

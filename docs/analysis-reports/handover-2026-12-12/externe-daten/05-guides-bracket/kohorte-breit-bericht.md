# Breite Tam-Kohorte — Erfassung 2026-12-11 (#2248)

Datensatz: `kohorte-breit.json` (17 Decks + 21 Fehlerobjekte, Nenner je Slice getrennt, nichts gepoolt). Alle Zahlen unten selbst aus den erfassten Listen nachgerechnet.

## EDHREC Optimized/Planeswalkers

- Indexseite (Abruf 2026-12-11): **78 Decks gesamt, 50 sichtbar auf Seite 1** (Datumsbereich 2026-10-13 bis 2026-12-11). Seite 2 (28 Decks) war im Textabruf nicht als Link erreichbar — Coverage-Verlust 28/78, nicht geraten.
- Erfasst: **12 vollständige Listen, alle valid_100** (genau 1× Tam + 99, selbst nachgezählt), **Chandra, Torch of Defiance in 8/12**, Chandra-frei 4/12.
- **Abbruch durch HTTP 429:** Nach den ersten Abrufen lieferte EDHREC/upstream 429 (retry_exhausted) für 21 weitere Decklisten; gemäß Regel harter Stopp, kein Retry/Bypass, übrige Lanes geschlossen. Von Seite 1 fehlen damit 38/50 Listen in diesem Lauf.
- Bracket-Label: EDHREC-Variante `optimized` — vom Owner als B4-Klassifikation geführt, **nicht owner-verifiziert**; im Datensatz als `bracket_label` gekennzeichnet, `bracket_reported` bleibt null. Die zusätzlich beauftragten Varianten upgraded (B3) und cedh (B5) konnten in diesem Lauf wegen des 429-Hard-Stopps **nicht** abgerufen werden (unbekannt ≠ 0; kein einziger B3-/B5-Datensatz erfasst). Fortsetzung erst in einem späteren Lauf mit normalem Zugang, priorisiert upgraded → optimized-Rest → cedh.
- Duplikate: 0 exakte Fingerprint-Duplikate innerhalb der 12.
- Inclusion Top 30 (Nenner 12 valide Listen): Plains/Oath of Teferi/Tam/Forest/Swamp/Island 12/12; Sol Ring/Mountain/Command Tower 11/12; Arcane Signet/Carth the Lion/Karn's Bastion 10/12; Sanctum Lurker/Vraska, Betrayal's Sting/Doubling Season/The Chain Veil 9/12; Elspeth, Sun's Champion/Nicol Bolas, Dragon-God/Teferi, Master of Time/The Theorist, Jace Beleren/Ichormoon Gauntlet/Ajani Unrelenting/Teferi, Time Raveler/Chandra, Torch of Defiance/Vorinclex, Monstrous Raider/Teferi, Hero of Dominaria/Loyal Tutor 8/12; Spark Double/Way of the Paradox/Commodore Guff 7/12.

## Playgroup Top 5 Public

- Commander-Seite (Abruf 2026-12-11): 778 Decks gesamt, 468 mit ≥1 Spiel, 1.403 Spiele; sichtbar nur die **Top 5 öffentlichen Decks** — mehr Listen waren über die Seite nicht erreichbar (Coverage-Verlust gegenüber 778 ausdrücklich benannt; die frühere 21/23-Behauptung ist damit nicht reproduziert).
- Erfasst alle 5 mit Spielbilanz: Super Duper Friends 24 Spiele/12 Siege, Tam's Superfiends 4/3, Walking Planes 12/9, The Walkers 10/6, Superfriends 6/6.
- **Validierung fehlgeschlagen (0/5 valid_100):** Die Seitenabrufe listen weniger Einzelkarten, als die Kategorie-Zähler der Seiten angeben — gezählt 94/94/56/97/95 statt 100/100/68/100/100 (Walking Planes ohne Lands-Abschnitt). Listen sind als erfasst gespeichert, nichts ergänzt; für Inclusion-n/N nur mit diesem Vorbehalt nutzbar.
- Chandra, Torch of Defiance in 2/5 erfassten (unvollständigen) Listen.
- **Bracket: auf keiner der 5 Deckseiten ausgewiesen → `bracket_reported: null` für alle 5.** B3/B4/B5-getaggte Playgroup-Listen waren über die Commander-Seite nicht auffindbar (keine Bracket-Filter-/Listenansicht im Abruf).
- Duplikate: 0 intern, 0 slice-übergreifend zu EDHREC (Fingerprint-Vergleich; Playgroup-Listen unvollständig, Aussage entsprechend schwach).
- Inclusion Top 30 (Nenner 5, unvollständige Listen — nur beschreibend): Tam/Arcane Signet/Sol Ring/Chromatic Lantern/Swords to Plowshares/Ajani Unrelenting 5/5; Plains/Vraska, Betrayal's Sting/Path to Exile/Fellwar Stone/Flux Channeler/Oath of Nissa/Ripples of Potential/Karn's Bastion/Interplanar Beacon/Counterspell/Reflecting Pool/Chandra, Chill of Compliance/Swamp/Loyal Tutor/Command Tower/The Theorist, Jace Beleren/Ichormoon Gauntlet/Island/Evolution Sage 4/5; Oath of Teferi/Lae'zel, Vlaakith's Champion/Temple Garden/Chandra, Legacy of Fire/Watery Grave 3/5.

## Abgleich mit den #2248-Kommentar-Behauptungen

Nicht reproduziert: EDHREC 49/50 valide (hier 12/12 valide, aber nur 12 von 50 Seite-1-Listen erfasst, Rest 429), Playgroup 21/23 (hier nur Top 5 sichtbar, 0/5 als vollständige 100er-Listen abrufbar), Chandra-frei 23/49 bzw. 6/21 und Theorist/Guff/Elspeth-Anteile (hier Chandra-frei 4/12 EDHREC; Theorist 8/12, Guff 7/12, Elspeth, Sun's Champion 8/12 — andere, kleinere Basis, kein Widerspruchsbeweis). Die Kommentar-Zahlen bleiben unbelegt, bis ein vollständiger Lauf sie reproduziert.

## Regeln

Kein Moxfield geöffnet, keine bezahlten Dienste, kein Bulk-Scraping über normales Blättern hinaus (429 = Stopp), keine privaten Daten, unbekannt nie als 0, Nenner getrennt, nichts gepoolt, Inclusion nicht in Blind-Ratings.

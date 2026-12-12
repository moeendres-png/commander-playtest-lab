# Tam Bracket-Signale aus Drive — Extraktion und Validierung (2026-12-11)

Quelle: Google Drive, `Chulane-Deck — Daten für independent family/09_Deckbuilder_Daten_1655/`, nur gelesen/heruntergeladen. **Korrektur zur Inventur-Annahme:** Es sind **11 Dateien, nicht 12** — `cedh` hat nur `_1` und `_2`, kein `_3`. Alle 11 heruntergeladen nach `drive-bracket-signals/`, SHA-256 je Datei im Datensatz (`tam-bracket-signals.json`, Feld `csv_sha256`). Gesamt 91.283 Datenzeilen (selbst gezählt: core 9.254+9.306+8.025, upgraded 8.937+8.978+7.646, optimized 8.936+8.939+6.649, cedh 9.415+5.198).

## Tam-Extraktion (selbst nachgezählt, Inventur-Zahlen bestätigt)

| Variante | Bracket | Kartenzeilen | eindeutige Karten | Nenner N (`potential_decks`) |
|---|---|---|---|---|
| core | 2 | 263 | 263 | 267 (262 Zeilen), 266 (1 Zeile) |
| upgraded | 3 | 269 | 269 | 769 (268 Zeilen), 763 (1 Zeile) |
| optimized | 4 | 265 | 265 | 209 (alle) |
| cedh | 5 | 330 | 330 | 10 (alle) |

- **Keine Duplikate:** je Variante ist jede Karte genau einmal vorhanden (263/269/265/330 Zeilen = eindeutige Karten). Tam-Zeilen liegen je Variante komplett in einer CSV (`core_3`, `upgraded_3`, `optimized_3`, `cedh_2`), `source_file` einheitlich `tam-the-possibility_<variante>.json`.
- **Nenner nahezu konstant:** Nur je eine Zeile weicht ab — `Tomik, Orzhov Lawmage` core 114/266 statt /267 und upgraded 272/763 statt /769. Ursache aus den Daten nicht feststellbar (vermutlich EDHREC-seitige Zählung); im Datensatz steht der zeileneigene Nenner, nichts wurde geglättet.
- **`num_decks ≤ potential_decks`:** in allen 91.283 Zeilen aller Commander verifiziert, **0 Verletzungen**.
- **Listen-Struktur (`list_header`/`list_tag`):** 12 Kategorien je Variante (New Cards 5, Top Cards 10, High Lift Cards 10, Creatures, Instants, Sorceries, Utility Artifacts, Enchantments, Planeswalkers, Utility Lands, Mana Artifacts, Lands), Kategorie-Kappung max. 50 (Planeswalkers/Lands je 50 in allen Varianten). Die Signale sind also **gekappt**: Eine fehlende Karte heisst nicht Inclusion 0, sondern „nicht in den gelisteten Top-Karten der Kategorie".
- **Kartennamen kanonisch:** Stichprobe der unbekanntesten Namen per Scryfall `cards/named` exakt bestätigt (Sanctum Lurker, Way of the Paradox, Loyal Tutor, The Theorist, Jace Beleren, Tomik, Orzhov Lawmage — alle Set FRA, 2026-10-02). Keine UNKNOWN-Fälle in der Stichprobe; der Rest sind EDHREC-Standardnamen.

## Datensatz

`tam-bracket-signals.json` (Schema `tam-bracket-signals-1`, 1.127 Zeilen): je Zeile `card, bracket, variant, num_decks, potential_decks, inclusion_rate, synergy, lift, list_header, source_file, csv_file, snapshot_date 2026-11-17`, sortiert nach Bracket und absteigendem `num_decks`.

## Ehrliche Einordnung

- **EDHREC-Varianten-Klassifikation**, keine Owner-Verifikation, **keine Decklisten** — nur Karten-Inclusion n/N je Variante.
- **Stand 2026-11-17**, ~3,5 Wochen alt; Tam-Deckzahlen wachsen (frisch: EDHREC Optimized/Planeswalkers-Index 78 Decks am 2026-12-11 vs. hier N=209 für optimized gesamt — unterschiedliche Slices, nicht direkt vergleichbar).
- **B5 ist dünn: N=10.** Inclusion-Schritte von 10 Prozentpunkten; Sol Ring/Command Tower 10/10, acht Karten bei 8–9/10. Als schwache Evidenz zu behandeln, nicht als belastbare B5-Kohorte.
- B3 (N=769) ist der belastbarste Nenner, B2 (267) und B4 (209) mittel.

## Plausibilität gegen frische EDHREC-Optimized-Listen (keine Poolung)

12 validierte Optimized/Planeswalkers-Listen (`kohorte-breit.json`, 2026-12-11) vs. optimized-Signale (N=209, 2026-11-17): Spitzen stimmen grob überein — Oath of Teferi 12/12 vs. 193/209 (0,92), Sol Ring 11/12 (0,92) vs. 192/209 (0,92), Command Tower 11/12 vs. 199/209 (0,95), The Chain Veil 9/12 (0,75) vs. 157/209 (0,75), Sanctum Lurker 9/12 vs. 0,77. Abweichungen bei Basics (Forest/Island/Plains/Swamp/Mountain 11–12/12 frisch vs. 0,60–0,76 Signale) und Karn's Bastion (10/12 vs. 0,50) — kleine frische Stichprobe (n=12), andere Slice-Definition (Planeswalkers-Theme vs. optimized gesamt), Zeitdifferenz. 215 der 427 eindeutigen frischen Karten stehen in den gekappten Signalen. **Kein Widerspruch, der die Signale entwertet; keine Poolung vorgenommen.**

## Übrige Commander (nur gezählt)

107 eindeutige Commander insgesamt; je Variante: core 103, upgraded 101, optimized 97, cedh 65 (nicht „~63"). Bei den meisten Commandern variiert `potential_decks` stark zwischen Zeilen (core 94/103, upgraded 87/101, optimized 80/97, cedh 48/65 mit mehr als einem Nenner) — anders als bei Tam, wo der Nenner bis auf eine Zeile konstant ist. Grund aus den CSVs allein nicht verifiziert (vermutlich mehrere `source_file`-Slices je Commander, z. B. Partner-Kombinationen); für Tam ist das irrelevant, weil einheitlich ein `source_file` je Variante vorliegt.

# Kuratierte Daten für eingeschränkten external session-Chat — externe Daten in Gesamtscore

Stand 2026-12-12. Keine sensiblen Daten: keine Sammlung/Besitz, keine Seeds, keine
Tasks-Lösungsschlüssel, keine Zugangsdaten, keine privaten Decklisten des Owners.

## Owner-Entscheid (owner, 2026-12-12)
Nutzungsdaten und Playgroup.gg sind gute Anhaltspunkte und sollen sinnvoll
gedeckelt in den Gesamtscore einfließen — nicht nur Nutzung, sondern alle
sinnvollen externen Daten. Blindurteil bleibt dominant, externer Beitrag
getrennt ausgewiesen.

## Inhalt
- `01-bewertungen/` — 7.978 Karten neu bewertet (TAM 1.649, Chulane 6.329,
  0 HOLD, 4–8P, table_sensitivity), Gates NOT PASSED ehrlich.
- `02-modell-freeze/` — Vollaudit-Fix F01–F20, Freeze-Audit, Pilot57-Vorbereitung.
  Draw 0/6 Receipts, NOT_DRAWN.
- `03-karten-nutzung/` — TAM/Chulane Kartendaten vollständig (Oracle, Legalität,
  Preise nativ/Schätzung), Paper/Meld-Nachtrag.
- `04-preise/` — Cardmarket-Trend Finder TAM/Chulane (keine Sammlung).
- `05-guides-bracket/` — TAM Guide-Evidenz validiert, Bracket-Signale B2–B5,
  Kohorten EDHREC/Playgroup, Card-Signals, kuratierte Referenzen, Lückenregister,
  Chulane-Guides-Bericht.
- `06-chulane-signale/` — EDHREC-Bracket-Signale, Playgroup-Commander-Stats,
  Signale je Karte 927er-Pool, Rollen, Combos (Alt-Snapshot, Datum in Dateien prüfen).

## Bekannte Grenzen
- Kein Guide belegt 6–8-Spieler-Runden; Guide-Evidenz ist 4er-Tisch.
- TAM B5 keine verifizierte Liste; Playgroup ohne Bracket-Feld.
- Chulane-Signale 927er-Pool sind Alt-Snapshot, nicht 6.329er-Finder.
- Häufigkeit ist keine Stärke; unbekannt nie 0; Kohorten nie poolen.
- Simulation nie in Bewertung; Preis nur Zugänglichkeit, nicht Stärke.

## Aufgabe für external session
Siehe `PROMPT.md` in diesem Paket.

Hinweis: Aus `v2-vollaudit-fix-paket` wurde `evaluator/evidence/tasks-key.json`
(Lösungsschlüssel) entfernt; Paket-Hash weicht daher vom Original ab.
Aus `signale_je_karte_927.csv` wurden Collection-/Inventory-Spalten entfernt,
`pool_master_927.csv` (Besitz/Lagerorte) nicht aufgenommen.

- `07-playgroup/` — Playgroup Atlas-Signale 1.655 Karten (724 OK/860 PARTIAL/70 NO_DATA/1 NOT_FOUND) + Commander-Stats 107, Stand Nov 2026. Chulane Decklisten-Inclusion 15.038 Zeilen EDHREC/Archidekt B3/B4 in `06-chulane-signale/`.

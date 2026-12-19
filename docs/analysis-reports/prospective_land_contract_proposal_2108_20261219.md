# #2108 Prospektive Land-Prüfung: Vertragsvorschlag (nicht geltend)

Stand 2026-12-19. Refs #2108. **Dies ist ein Vorschlag zur Prüfung, kein geltender Vertrag.** Er senkt kein bestehendes Gate und ändert weder `qualification_kit_2108.py` noch `qualification_prospective_2108.py`. Er enthält nur Zählwerte, keine Fall-IDs und keine Kartennamen aus privaten Beständen. Quellvertrag: `tam_land_calibration_alternative_20261217.md` und die gemergte Nichtland-Laufbindung (#2455).

## 1. Ausgangslage (Zählwerte, Nenner = Karte-Commander-Fälle)

- Land-Vorprüfung auf dem gepinnten Oracle-Stand `oracle-cards-20261218100159` (SHA-256 `c34d0cf4bb5761c6d858761a401763896a07fdd22389cccbd310b4864724ffac`), Ausschlussmenge 9.327 IDs:
  - TAM: 0 frische reale Nichtbasisländer im genehmigten Pool, 16 außerhalb des Pools.
  - Chulane: 0 im Pool, 14 außerhalb des Pools.
- Die 15 im Altvertrag benannten Holdout-Länder wurden in Run 1 an Bewerter gegeben und sind exponiert; sie zählen nicht als frisch.
- Eine Vorbereitungs-Eingabe (Paper-Projektion) stammt aus dem Oracle-Bulk plus dem Filter vom 2026-12-17; sie ist nicht unabhängig bestätigt. 26 der dokumentierten 9.111 historischen IDs sind UNKNOWN.
- Die 16 und 14 Außenfälle liegen weit über der Zukaufgrenze. Die Owner-Erlaubnis vom 2026-12-18 gilt nur für TAM, nur für die Blind-QA, nicht für Preis, Finder, Kauf oder Tierliste.

## 2. TAM Track 2 als prospektive Land-Runde (Vorschlag)

Gates unverändert, aus dem bestehenden TAM-Vertrag:

| Komponente | Größe | Bestehensgrenze |
|---|---|---|
| L2 Ledger | 12 offizielle Szenarien | 12/12, Richtung inkl. neutral, H- und Raterabgleich |
| L4 synthetisch | 2 x 12, je 4 je Klasse | je Panel mindestens 10/12, 0 Regelfehler, kein HOLD |
| Holdout real | 15 | mindestens 13/15, 0 Mechanikfehler, `deltas["6"] == 0` |

Vorgeschlagene Bindung, analog zur Nichtland-Runde:

1. **Eigener Lauf.** Eigene Lauf-ID, eigener Scope-Name (`tam_land_track2`), eigene Registrierung, Reservierung, Versand- und Rücklaufdatei. Keine Mischung mit der Nichtland-Runde, keine Wiederverwendung ihrer Pins.
2. **Reservierung vor Registrierung.** Der Custodian reserviert genau 15 der 16 Außenfälle nach fester, digest-sortierter Regel (Lauf-ID und Oracle-ID, wie im Scope-Modul der Nichtland-Runde), nicht von Hand. Der verbleibende Fall bleibt als einziger Ersatz bis zum Versand.
3. **Scope-Ausnahme sichtbar.** Die 15 liegen außerhalb des genehmigten Pools. Die Registrierung trägt deshalb eine eigene `owner_exception_ref` (Owner 2026-12-18, nur Blind-QA). Ohne sie STOP. Die Ausnahme wird nirgends in Finder, Preis oder Auswahl zurückgespielt.
4. **Eignung einzeln.** Je Fall: Commander-Legalität am Katalogstand, Papier-Nachweis aus einer unabhängigen Quelle, Nichtexposition gegen die vollständige Ausschlussmenge, Nichtland-Ausschluss für Rückseiten. Fällt ein Fall aus, bleibt ein Spielraum von einem Fall. Fällt ein zweiter aus, ist die Runde nicht ausführbar (STOP, kein Absenken auf 14).
5. **L4 und L2 versioniert.** Die synthetischen Panels und das Ledger tragen die aktuellen Revisions-IDs. Vor jedem Lauf wird ihr Regeltext unabhängig geprüft; Antworten auf frühere Fassungen sind ungültig. Rater, die L2/L4 in Run 1 gesehen haben, bekommen entweder neue Panel-Revisionen oder werden nicht wieder eingesetzt.
6. **Zwei getrennte Raterfamilien** wie in der Nichtland-Runde; Isolation nur mit belegter getrennter Umgebung außerhalb des Projekts.
7. **Ausgabe.** Höchstens `PROSPECTIVE_LAND_TRACK2_PASSED_NO_RELEASE`, kein importierbares Receipt, kein H, kein Alias, keine Karte in der Ausgabe. Ein PASS gilt nur für TAM-Länder und nur zusammen mit einem bestandenen TAM-Nichtland-L3; er schaltet weder Chulane-Länder noch einen Serienimport frei.

Umsetzung (nur nach Prüfung dieses Vorschlags): ein Land-Modus im Prospektiv-Runner, der die bestehende Track-2-Prüffunktion des Kits wiederverwendet und nicht neu schreibt; Tests mit Negativkontrollen je Flag, je Bindung und je Gate; Review auf exaktem Head.

## 3. Chulane-Land: Entwurf

Der geltende Vertrag lässt Chulane bei `nonland_only_l3`, bis Chulane-eigene Landevidenz vorliegt. Ein Prüfpfad ist dort nicht definiert. Vorschlag mit denselben Gates:

- **Gleiche Struktur:** Chulane-eigenes L2-Ledger (Szenarien für Landfall- und Ramp-Plan, nicht für Superfriends), eigene L4-Panels (2 x 12, 4 je Klasse), eigener realer Holdout mit 15 Fällen und mindestens 13/15. Schwellen, Panelgrößen und Fail-Closed-Regeln wie bei TAM.
- **Eigene Evidenz:** Keine TAM-Antworten, keine Nichtland-Antworten, kein Altvertrag C3/C4 und keine synthetische-nur-Evidenz zählt für Chulane.
- **Holdout-Lage:** 0 frische reale Chulane-Länder im Pool, 14 außerhalb. Für 15 reicht das nicht, selbst mit Ausnahme. Ohne mindestens 15 frische, belegte Fälle bleibt Chulane-Land auf HOLD. Es wird nicht auf weniger als 15 abgesenkt und nicht mit exponierten Fällen aufgefüllt.
- **Ausnahme:** Eine Zulassung der 14 Außenfälle für die Blind-QA ist eine Owner-Entscheidung; sie ist nicht erteilt.
- **Bis dahin (Ziel, kein Beleg für den heutigen UI-Stand):** Chulane-Länder werden ohne H und ohne Tier mit Status HOLD/unbekannt angezeigt, nie als 0.
- **Getrennt davon:** `Carpet of Flowers` (kein Land) bleibt für Chulane HOLD.

## 4. Offen

- Owner: Zulassung der 14 Chulane-Außenfälle für die Blind-QA (ja/nein).
- Unabhängige Papier-Bestätigung der 16 und 14 Außenfälle und Klärung der 26 UNKNOWN-IDs durch den Custodian.
- Prüfung dieses Vorschlags vor jeder Implementierung.

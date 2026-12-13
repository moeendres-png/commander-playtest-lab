# TAM-Zukauf: Preise im Studio (Anleitung für den Owner)

Historische Zukauf-Regeln: Register `OWNER_DECISIONS_STUDIO_20261118.md`, „Preise für TAM“
(#1637, Ausnahme vom 2026-11-22). Alle Preisdaten liegen nur im lokalen Studio-Datenordner
auf deinem PC und kommen nie ins Repository.

## Einzelkarte vor der Zukauf-Liste (#2241, #2239)

Im Finder oder in der Merkliste kannst du eine einzelne Karte öffnen. Dort steht der Richtwert
bei den Bildkontrollen, noch bevor die Karte im gespeicherten Deck oder in der Zukauf-Liste ist.
Das gilt nur für eine bestätigte aktuelle TAM-Variante und eine nachweislich nicht besessene Karte.
Besitz, Preis oder Datum unklar, Wert nicht geprüft, älter als 14 Tage oder in der Zukunft:
„Richtpreis unbekannt“, nie 0 EUR.

Die Einzelansicht zeigt zuerst einen namentlich abgeglichenen **Cardmarket EUR Trend** mit dem
Datum des lokal importierten Preisführers. Der gespeicherte Trend kann von einem Foil- oder
Nicht-Foil-Druck stammen; er ist kein Angebot und kein Deutschland-Preis.

Ist dort kein aktueller Trend vorhanden, kann das Studio einen **Scryfall-Richtpreis
(Näherung)** mit Datum anzeigen. Lege dafür nur die Finder-JSON aus deinem Preisarchiv
als `tam-finder-preise.json` in deinen privaten Studio-Datenordner außerhalb des Projekts
(`COMMANDER_LAB_STUDIO_DATA` bzw. `studio/` unter `COMMANDER_LAB_OWNER_DATA`).
Lege die Datei nicht ins Repository und verwende nicht die separate Sammlungs-JSON.
Fehlt bei Scryfall ein Nicht-Foil-Wert, bleibt ein vorhandener Foil-Richtwert als solcher
gekennzeichnet. Datei aktualisiert? Öffne die Karte erneut.

Die Einzelansicht löst keinen Download aus und speichert nichts. Treffer- und Merkliste
bleiben ohne Preise, Summen oder Preissortierung. Die Preise haben keinen Einfluss auf Deck,
Markierungen oder Bewertung.

Bei einer eigenen Karte mit belegtem Sammlungswert bleibt der Betrag zunächst verborgen.
„Schon vorhanden · Sammlungswert anzeigen“ klappt ihn auf. Er ist kein Zukaufpreis.

**Alternative für dieselbe Aufgabe prüfen** vergleicht auf Wunsch Nature’s Lore mit Three
Visits oder Evolving Wilds mit Terramorphic Expanse, jeweils in beiden Richtungen. Eine
vorhandene Alternative wird als solche angezeigt. Für einen Preisvergleich müssen beide
Nicht-Foil-Schätzungen aus demselben Scryfall-Stand stammen. Der Vergleich nennt daher
beide Beträge separat. Ein anderer Cardmarket-Trend oben ist **nicht** der Vergleichswert.
Die Karte im Deck wird nicht automatisch getauscht.

## Was die Zukauf-Liste zeigt (Vorrang von oben nach unten)

| Anzeige | Quelle | Was sie misst |
| --- | --- | --- |
| „Cardmarket DE/EX/EN+DE: 12,50 € (eingetragen am 22.11.2026)“ | von dir auf Cardmarket abgelesen und eingetragen | genau das, was du mit deinen Filtern gesehen hast; älter als 14 Tage: „veraltet“, zählt nicht |
| „Cardmarket ab 0,45 € (Trend 0,94 €) · ohne Filter Land/Sprache/Zustand · Stand …“ | Cardmarket-Preisführer (offizieller Download) | niedrigstes Angebot („low“, Foil oder Nicht-Foil) und Trend über alle spielbaren Drucke, **ohne** Filter Land, Sprache und Zustand; Druck und Finish des niedrigsten Werts stehen dabei; älter als 14 Tage: „veraltet“, zählt nicht |
| „Näherung aus Scryfall (…), Stand …“ | Scryfall-Bulk-Datei | EUR-Schätzung (Foil oder Nicht-Foil), kein direkter Cardmarket-Preisführerwert; nur wenn der Preisführer die Karte nicht hat oder veraltet ist |

Summe, Sortierung und Budgetfilter der Zukauf-Liste nehmen je Karte den obersten vorhandenen Wert;
die Zeile über der Tabelle sagt, wie viele Karten welchen Wert nutzen („n von N Karten mit
eingetragenem Preis“). Ein fehlender Preis heißt „unbekannt“, nie 0 €.

Der Preisführer kennt weder das Verkäuferland noch die Sprache noch den Zustand. Wie viel ein
deutsches Angebot (Englisch/Deutsch) in Excellent mehr kostet, lässt sich ohne Angebotsdaten nicht sagen; dafür gibt es den Link und das
Eintragen von Hand.

## Einmal einrichten und aktualisieren (im Terminal, im Studio-Ordner)

1. Scryfall-Bulk-Datei „Default Cards“ herunterladen (scryfall.com/docs/api/bulk-data) und
   importieren: `python -m commander_lab.studio import-tam-prices <Datei>`. Das liefert die
   Näherung und die Zuordnung der Drucke zu Cardmarket (`cardmarket_id`).
2. Cardmarket-Preisführer holen und importieren:
   `python -m commander_lab.studio import-cardmarket-priceguide`. Der Befehl lädt die beiden
   veröffentlichten Dateien (Preisführer und Produktliste) je einmal in den Datenordner
   (`cardmarket/`); eine Kopie jünger als 24 Stunden wird wiederverwendet. Antwortet Cardmarket
   mit etwas anderem als HTTP 200 (etwa 403 oder 429), bricht er sofort ab, meldet das und fragt
   24 Stunden lang nicht neu an; dann die Dateien im Browser laden und
   `python -m commander_lab.studio import-cardmarket-priceguide --file <price_guide_1.json> --products <products_singles_1.json>`
   nutzen (ohne `--products` steht in der Liste „Namen nicht geprüft“; `--products` allein,
   ohne `--file`, bricht mit einem Hinweis ab). Download-Ordner und
   Dateien dürfen nicht im Repository liegen.
3. Im Studio: TAM-Deck öffnen, Zukauf-Modus an, „Zukauf-Liste mit Richtwerten (TAM)“.

## Genauen Preis von Hand eintragen

- Über der Tabelle stehen die Cardmarket-Filter, beschriftet etwa „Land: Deutschland · Sprache:
  Englisch, Deutsch · Mindestzustand: Excellent“; du kannst sie ändern. Belegt sind nur die
  Nummern deines Beispiel-Links; andere Zustände tragen den Zusatz „Nummer unbelegt“.
- Je Karte öffnet „Cardmarket ↗“ die Kartenseite mit diesen Filtern in einem neuen Tab deines
  Browsers. Das Studio selbst ruft diese Seite nie ab. Bei Namen, deren Cardmarket-Adresse nicht
  sicher ist (etwa „A // B“, Umlaute, Bindestriche), öffnet „Cardmarket-Suche ↗“ die Suche; die
  Filter wählst du dort.
- Den abgelesenen Preis in das Feld der Zeile tippen (12,50 oder 12.50), das Datum ist heute
  (änderbar), „Speichern“. Leer oder 0 löscht den Eintrag (dann „unbekannt“). Unlesbarer Text
  (etwa „12,5o“ oder „-5“) wird abgelehnt („nicht gespeichert“), ein vorhandener Eintrag bleibt.
- Das Etikett nennt alle Filter, unter denen der Preis abgelesen wurde: Land, Zustand und Sprache
  („DE/EX/EN+DE“, „DE/EX/alle Sprachen“); andere Zustände als Excellent tragen „Nummer unbelegt“.
- Viele Preise auf einmal: eine Datei `Name;Preis;Datum` außerhalb des Repositorys anlegen und
  `python -m commander_lab.studio import-tam-cardmarket-csv <deck_id> <Datei>` ausführen.

## Stichprobe zum Abgleich (bitte einmal am PC)

Fünf Karten aus der TAM-Zukauf-Liste: eine billige (unter 1 €), zwei mittlere (5 bis 20 €), eine
teure (über 30 €) und eine, bei der Foil günstiger ist. Je Karte auf Cardmarket notieren:

| Karte | günstigstes Angebot DE-Verkäufer, mind. EX, Nicht-Foil | dasselbe Foil | Trend (Preisinfo) | Ab-Preis (Preisinfo) | Datum |
| --- | --- | --- | --- | --- | --- |
| … | | | | | |

Dann im Studio dieselben Karten ansehen: „Cardmarket ab“ und „Trend“ sollten zur Preisinfo der Seite
passen (Stand des Preisführers beachten); die Differenz zum DE/EX-Angebot ist der Aufschlag, den
der Preisführer nicht kennt. Das Ergebnis bitte in #1637 kommentieren.

## Grenzen und Risiko

- Die Nutzungsbedingungen von Cardmarket zum automatisierten Abruf sind nicht geprüft (UNBELEGT).
  Der Download ist eine veröffentlichte Datei, kein Lesen von Webseiten; das Risiko (etwa eine
  Sperre) liegt beim Owner.
- Kein Browser-Skript, kein Lesen von Cardmarket-Seiten, keine Umgehung von Bot-Schutz.
- Preise fließen nie in Wertung, Tierliste, Ranking, Vorschläge, Kürzen/Tauschen, Evidenz oder
  Simulation. Diese TAM-Zukauf-Liste gilt nicht für Chulane.

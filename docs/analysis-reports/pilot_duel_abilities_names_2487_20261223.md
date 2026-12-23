# Piloten: Fähigkeiten und Kartennamen im Duell gemessen (#2487)

Stand 2026-12-23. Alle Zahlen sind `SIMULATED_RESULT`, keine Qualifikation. Pin
`a1440b80827a9b14de743eba9e5537693a0ece15`.

## Ergebnis

| Paket | Seeds | Paare | gewonnen / verloren / gleich | Anteil neuer Pilot (95 %) | Sign-Test p |
|---|---|---|---|---|---|
| D: Fähigkeiten nur, wo sie sich lohnen | `hash:confirm-d:120` | 120 | 19 / 6 / 95 | 55,4 % [51,7; 59,2] | 0,0146 |
| D, größerer Umfang | `hash:confirm-d:200` | 199 von 200 | 27 / 9 / 163 | 54,5 % [51,5; 57,3] | 0,0039 |
| F: Kartennamen ohne Akzent | `hash:names-f:12` | 12 | 2 / 0 / 10 | 58,3 % [50,0; 70,8] | 0,5000 |
| Paket D und F, Schlussmessung auf `main` | `hash:final-df:120` | `NOT_RUN` | | | |

**Wie sicher:** D ist für den gemessenen Stand `a1179a0ea` belegt, der Effekt ist klein: rund vier
bis fünf Prozentpunkte mehr Siege für die Hälfte der Sitze, die neu spielt. F ist mit 12 Paaren nur
eine Richtung, das Intervall berührt 50 %. F bleibt, weil es ein Fehler war: 90 Karten waren dem
Piloten unbekannt.

## Gemessen wie

`scripts/pilot_duel.py` setzt alten und neuen Piloten an denselben Tisch, je zwei von vier Sitzen,
verschiedene Precons. Jeder Seed wird zweimal gespielt, das zweite Mal mit getauschten Sitzen. Ein
Paar ist gewonnen, wenn die neue Seite aus beiden Partien mehr Siege holt. Beide Piloten laufen als
eigene Prozesse aus ihrem Stand, die Engine ist dieselbe.

- D: alt `c415ea6c2`, neu `a1179a0ea`, JAR-SHA-256 beginnt mit `9d682968`.
- F: in einer anderen Sitzung gemessen (alt `bdc05589`, neu `d3c7d766`, JAR-SHA-256 beginnt mit
  `8ee6fc9f`), an Tischen mit betroffenen Karten. Die Bedingung war nur: kein neuer Abbruch, Intervall
  nicht ganz unter 50 %.
- Schlussmessung: nicht gespielt. PR #2528 wurde vorher gemergt.

## Was D ändert

In aufgezeichneten Partien nutzte der Pilot jede Fähigkeit ohne Manakosten, sobald sie angeboten
wurde. Ein Sitz nahm in jedem Versorgungssegment ein Land auf die Hand zurück und kam nie über zwei
Länder. Kreaturen wurden in der Hauptphase für +1/+0 geopfert, und Boni bis zum Zugende wurden
bezahlt, bevor gekämpft wurde. Jetzt prüft der Pilot Kosten und Zeitpunkt nach der Art der Wirkung,
nie nach Kartennamen. Was erlaubt ist, sagt weiter allein die Engine.

## Einschränkungen

- **Der gemergte Stand ist nicht der gemessene.** Nach der Messung von D kamen rund 90 Zeilen dazu
  (`d55adff51`, `ec75aeb07`: Erinnerungstext, Loyalität, Hexerei-Zeitpunkt, Fetchländer, Lebensgrenze).
  Ihr Einzeleffekt ist `UNKNOWN`. Die Restfehler daraus behebt
  `pilot_leftovers_silence_2487_20261223.md`.
- **Umfang von D nachträglich erhöht.** Geplant waren 120 Paare. Als die 200 festgelegt wurden, waren
  108 Paare bekannt. Beide Umfänge stehen oben. Die 120 sind die ersten 120 der 200, also keine zweite
  Bestätigung.
- **Ein Abbruch bei D** (Seed 457259904, Partie 0). Die Engine kam 75 s lang nicht aus
  `ManaOptions.removeFullyIncludedVariations` heraus, der Fehler aus #2485. Alt gegen Alt läuft auf
  demselben Seed durch, weil die Partie anders verläuft. Als verloren gezählt ergibt sich
  54,3 % [51,3; 57,3]. Bis zum nächsten Pin können solche Partien weiter vorkommen.
- **Nur Vierertische mit Precons.** Sechs und acht Sitze sowie Chulane: `NOT_RUN`.
- Die meisten Paare enden gleich, der Pilot spielt also in vielen Partien am Ergebnis vorbei anders.

## Nachspielen

```
python scripts/pilot_duel.py run --jar <jar> --base <Baum alt> --new <Baum neu> \
  --seeds hash:confirm-d:200 --workers 4 --out d.json
```

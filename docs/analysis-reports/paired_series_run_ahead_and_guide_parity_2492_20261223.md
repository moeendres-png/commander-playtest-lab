# Gepaarte Serien: Vorspielen und gleicher Spielplan, 2026-12-23

Refs #2492, #2485. Alle Spielzahlen sind `SIMULATED_RESULT`, Gewicht null in der Tierliste. Engine-Pin
`a1440b80827a9b14de743eba9e5537693a0ece15`, Bridge-JAR SHA-256 `bfe33c0adc75…`, Vierertisch (Lorehold
Spirit, Animated Army, Token Triumph), Chulane im getesteten Sitz, alle vier Sitze rotiert, 4 Worker auf
4 Kernen in einem Cloud-Container. Code-Stände: Abschnitt 1 vorher `b584cefe5` (Vorspielen schon
enthalten, bei nur einem Prüffenster ohne Wirkung), nachher `5c655c113`. Abschnitt 2 vorher `main`
`a2b9b3458`, erste Fassung `b584cefe5`, Endfassung `6368bae37`.

## Kurz

| Frage | Antwort | Grundlage |
|---|---|---|
| Kommen bei gleicher Liste in beiden Armen gleiche Partien heraus? | Vorher nicht (16 von 40 Paaren), jetzt ja (40 von 40) | je 40 Paare, Seeds 41000 bis 41009 |
| Ändert das Vorspielen ein Ergebnis? | Nein, 64 von 64 Partien mit gleichem Transkript-Hash und Sieger | erste Fassung, Seeds 40000 bis 40007; Endfassung nur an 27 Partien der Variante belegt, alle gleich |
| Macht es Serien schneller? | Ja bei Serien über viele Prüffenster, kaum bei sehr kurzen, früh abgebrochenen | siehe unten |

## 1. Beide Arme mit gleichem Spielplan

Der Pilot sucht seinen Spielplan über die Deck-Kennung. `custom/chulane` trifft den handgeschriebenen
Chulane-Plan, eine Variante mit eigener Kennung nicht. `compare-decks` verglich dann zwei Listen und
zwei Spielpläne. Kontrolle: dieselbe Liste in beiden Armen, nur die Kennung verschieden.

| | gleich gespielte Paare | uneinige Paare | Differenz |
|---|---:|---:|---:|
| vorher | 16/40 | 1/40 | −2,5 pp |
| nachher | 40/40 | 0/40 | 0,0 pp |

Treffen die Kennungen verschiedene Pläne, spielen jetzt beide Arme unter `…--base` und `…--variant` mit
dem aus der eigenen Liste abgeleiteten Plan. Das Ergebnis nennt es (`neutral_deck_ids`).

Folgen für frühere Zahlen:

- Die Streuungsmessung vom 2026-12-22 in #2492 (1, 3 und 9 Tausche) enthält diesen Fehler und taugt
  nicht als Planungswert.
- Im Studio gestartete Serien mit zwei Ständen desselben Decks benennen beide Arme um und waren nicht
  betroffen. Das gilt nach den Angaben in
  `chulane_simulate_e1_e3_results_20261209.md` für E1 bis E3 (#2108; `CODE_DERIVED`, Partien nicht nachgeprüft).
- Unter den neutralen Kennungen spielt der Pilot ohne den handgeschriebenen Plan. Ob er mit ihm besser
  spielt, ist hier nicht gemessen (`UNKNOWN`).

## 2. Freie Worker spielen vor

Ein Prüffenster war eine Schranke: Wer fertig war, wartete auf die langsamste Partie. Jetzt startet ein
freier Worker Partien der nächsten Fenster, höchstens vier je Worker. Gezählt werden sie erst in ihrem
Fenster. Endet die Serie vorher, laufen begonnene Partien zu Ende. Abgebrochen würden bevorzugt lange
Partien fehlen, und spätere Auswertungen der Spielprotokolle wären verzerrt.

| Serie, Prüfung alle 4 Paare | Partien im Ergebnis | umsonst | Laufzeit | Auslastung |
|---|---:|---:|---:|---:|
| vorher | 64 | 0 | 496 s | 82 % |
| erste Fassung (brach ab) | 64 | nicht erfasst | 443 s | 98 % |
| Endfassung (spielt zu Ende) | 48 | 6 | 399 s | 96 % |

- Die dritte Zeile ist nicht direkt mit den ersten beiden vergleichbar: Mit gleichem Spielplan spielt das
  Grunddeck anders, und die Serie endete schon nach 24 statt 32 Paaren. Alle 27 Partien der Variante sind
  mit denen des Vorher-Laufs identisch.
- Bei so kurzen Serien frisst das Zu-Ende-Spielen fast den ganzen Gewinn auf. Die Kosten fallen einmal je
  Serie an, der Gewinn in jedem Fenster.
- Während der ersten zwei Läufe liefen zeitweise Tests mit. Die Laufzeiten sind Einzelmessungen.
- Seltener prüfen macht den Gewinn kleiner: simuliert aus 212 Spielzeiten vom 2026-12-22 1,33-fach bei
  Prüfung alle 4 Paare, 1,11-fach alle 12, 1,03-fach alle 40 (`MODELED`,
  eigene Rechnung aus den Protokollen der Serien in #2492, Skript nicht im Repository).

## 3. Stoppregel in echten Serien

Beide 40-Paar-Serien (3 Tausche) endeten vorzeitig mit `FUTILITY`, nach 32 und nach 24 Paaren. Das heißt
„mit diesem Budget nicht mehr entscheidbar“, nicht „kein Unterschied“: Das Intervall der letzten Serie
reicht von −23,5 bis +23,5 Prozentpunkte. Über die drei getauschten Karten sagt sie nichts aus.

## 4. Nicht gebaut und offen

- **Gleiche Partien überspringen, wenn die getauschte Karte nie auftauchte:** nicht gebaut. In der
  Messung vom 2026-12-22 waren 12 von 25 so vorhergesagten Partien trotzdem verschieden. Ob das nur am
  Spielplan lag, ist offen.
- **Durchsatz im Kostenplan** bleibt „ungemessen“: Zahlen aus einem Cloud-Container gelten nicht für den
  Owner-PC.
- **Paar-Streuung** für den Kostenplan braucht eine neue Messung mit gleichem Spielplan. Die 24 Paare hier
  sind zu wenig.
- **Pilot:** Ohne handgeschriebenen Plan nimmt er die alphabetisch ersten Motoren und Finisher als
  Schlüsselkarten. Ein Tausch weit vorn im Alphabet kann sie verschieben. Wirkung nicht gemessen.

# Verdikt zur Kartenbewertung v4 Final — Schritt 3
Refs #2108. Zwischenstand: methodisches Verdikt und Prüfprogramm; unabhängige Rohdatenrechnung folgt.

## Verdikt (vorläufig, bis Rohdatenrechnung und Kommentarabgleich abgeschlossen)
**Nein, die Überlegenheit des aktuellen Verfahrens ist nicht nachgewiesen. Ja, die Rubrik ist ein sinnvoller, bereits verfügbarer Basisschätzer für ein erklärbares Studio-URTEIL.** Ein vollständiger Ersatz durch Popularitätsdaten, reine Simulation, unkalibriertes holistisches Urteil oder reine Ranglisten wäre für den vorgesehenen Zweck nicht begründet. Mein bevorzugter nächster Ansatz ist ein Hybrid: vorhandene analytische Rubrik als Baseline, unabhängige kontextuelle Slot-Paarvergleiche und blind erstellte Referenzurteile auf einem getrennten Holdout, daraus Prüfung/ggf. Kalibrierung der Aggregation, gezielte Regelprüfung und Unsicherheitsausgabe. Erst ein vorab festgelegter Vergleich auf unabhängigen Daten kann zeigen, ob der Hybrid tatsächlich besser ist. Keine neue Bewertung oder Änderung eingefrorener Daten.

## Vergleich der Verfahren
Quellen-IDs siehe [Methodenrecherche](rating_v4_methodenrecherche_20261207.md); Zweck und Verfahren siehe [Einarbeitung](rating_v4_einarbeitung_20261207.md), [Plan](rating_v4_plan_nachtrag4_final_20261205.md) und ../../data/research/chulane_rubric_v4_20261204/final/GUIDE_v4_final.md.

| Ansatz | Vorteil für diesen Zweck | Grenze |
|---|---|---|
| Analytische Rubrik (aktueller Ansatz) | erklärbare Funktion, konkrete Kriterien, reproduzierbare Rechenregel, flächendeckend auch für seltene Karten | Gewichte, Kriteriumsüberlappung, Veto und Skalenabstände sind normativ; gemeinsame Fehler möglich (S1,S7–S17) |
| Holistisches Urteil | erfasst Gesamtgestalt, weniger künstliche Zerlegung | weniger diagnostisch, gemeinsame Rubrik kann auch hier Fehler erzeugen; keine generelle Überlegenheit (S7–S9) |
| Kontextuelle Paarvergleiche | konkrete Wahl zwischen Karten im selben Slot, weniger numerische Kalibrierlast | relative Skala braucht Anker, Kontext und zusammenhängenden Graphen; Reihenfolgeeffekte (S2,S20–S24) |
| Facetten-/Varianzmodelle | schätzen Strenge, Charge, Zeitpunkt und Interaktionen bei geeignetem gekreuztem Design | korrigieren keine gemeinsam falsche Regelinterpretation; latente Eindimensionalität nicht voraussetzen (S12–S14) |
| Nutzungs-/Draftdaten | externes Signal, einfache Holdouts | Preis, Verfügbarkeit, Bekanntheit, anderes Format und Deckbaupräferenz können Proxy verzerren; keine Zieldefinition aus Nutzung (S1–S4) |
| Kontrafaktische Spielsimulation/Playtests | Verhalten bei konkret definiertem Kartentausch, Szenarien und Gegnern | Regeln, Policies, Gegner, Stichprobenvarianz; seltene Karten schwer zu messen, Siegquote allein nicht gleich Urteil (S5,S6) |

Der Zielwert ist ein redaktionelles, kontextspezifisches Urteil und kein kausal identifizierter universeller Karteneffekt. Ein einzelner Score ist nur bei fester Referenzumgebung interpretierbar; Slotbedarf, konkrete Deckliste und Austauschkarte können die Rangfolge verändern. Die additive Formel ist als Entscheidungsindex transparent, jedoch nicht automatisch eine empirisch kalibrierte Intervallskala. Der freie Gesamtwert wird nach den Einzelurteilen vergeben und ist keine unabhängige externe Validierung.

## Prüfplan
Einzelbewertungen vor Adjudikation aus JSONL, Kartentyp/MV aus eingefrorener Eingabe bzw. Ergebnis-Metadaten, eigene Formel und Aggregation; Retest und Fehlersensitivität soweit abrufbar. Gegenprüfungskommentare getrennt von eigenen Befunden. Keine nachträgliche Änderung von Gate-Schwellen.

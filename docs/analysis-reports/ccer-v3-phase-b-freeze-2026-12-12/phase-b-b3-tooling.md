# CCER/Deck-Fit Phase B — B3 Tooling-Spezifikation: Stichproben, Blindheit, Triaden

**Status:** Spezifikation, **nicht implementiert, nicht ausgeführt
(`NOT_RUN`), keine Ziehung, keine Bewertung, keine Produktion.**
Diese Datei übersetzt Freeze B3 aus `phase-b-pilot-final.md`
(SHA-256 `0087502e4dce2e27b4bc7ee3af16c9362d30ad4c39259f702f0f172d7e1d812c`,
Stand bei Erstellung dieser Datei) in prüfbare Tooling-Anforderungen.
Sie ändert keine Schwelle, keinen Umfang und keine Formel der
Finalwahl. Wo die Finalwahl eine Setzung offenlässt, ist sie hier
als **Freeze-Parameter** benannt: Das Tooling erzwingt, dass er vor
der Ziehung gesetzt und gehasht ist — es wählt ihn nicht still.
Vorgeschlagene Default-Werte sind als **Setzungsvorschlag**
markiert, nicht als Messwert und nicht als bereits entschieden.

**Herkunftsdisziplin:** Zahlen stammen aus der Finalwahl,
nachgerechneter Arithmetik, gekennzeichneten Setzungsvorschlägen
oder sind **UNKNOWN**. **NOT_RUN ≠ PASS, UNKNOWN ≠ PASS.**
Fail-closed: Jede unten genannte Verletzung ist ein HOLD bzw.
harter Abbruch des Tooling-Laufs, nie ein stiller Fallback, nie
eine Umdefinition, nie ein Seed-Wechsel.

**Nicht Gegenstand:** H-/Δ-/G-Formeln (B0–B2), Auswertung und
Gates im Detail (Freeze B4, Finalwahl §7–§8), Prompt-Inhalt der
Rubrik, Auswahl der Rater-Modelle. Das Tooling transportiert und
erzwingt diese Eingaben; es definiert sie nicht neu.

---

## 1. Eingaben, Rollen, Vertrauensgrenzen

### 1.1 Eingaben (alle versioniert + Hash, sonst kein Start)

| Eingabe | Inhalt | Herkunft |
|---|---|---|
| `contract` | Finalwahl B3/B4 + B0–B2-Ergebnisse (Kontexte TAM-6P/Chulane-6P inkl. Bracket/Strategie/Snapshot, H Balanced, Δ-Spezifikation) | Freeze B0–B2/B3/B4 |
| `frame` je Kontext | Kandidatenrahmen: `oracle_id`, `card_digest`, Primärrolle, Querschnitts-Flags, Regelfakten-Referenz | B0–B2 |
| `delta_class` je Kontext | nur Klasse (§4.2), **kein Δ-Wert, kein Kanalwert** | Δ-Tabelle B0–B2, minimiert |
| `reference` (versiegelt) | Triaden-/Paar-Referenzordnungen, Mindestabstände, Äquivalenzbandbreite, Mechanik-Antwortschlüssel | Freeze B3 |
| `rubric` | Rubriktext inkl. Rubrik-Anker (§6.4), Prompt-Template, Formular-/Grundcodes | Freeze B3 |
| `raters` | 3 Modell-Rater (≥ 2 Familien, 3 angestrebt), exakte Versionen, Generierungsparameter | Freeze B3 |
| `config` | alle Freeze-Parameter dieser Datei (§3.4, §4.4, §5.3, §7.2) | Freeze B3 |

Fehlt eine Eingabe, ist ihr Hash nicht im Freeze-Protokoll oder
widerspricht sie der Finalwahl: **Freeze-Blocker**, kein Lauf.

### 1.2 Rollentrennung (technisch erzwungen, nicht nur organisatorisch)

| Rolle | Sieht | Sieht nie |
|---|---|---|
| **Sampler** (Ziehungs-Tooling) | Rahmen, Rollen/Flags, `delta_class` | Δ-Werte, H, Usage, Preise, Besitz, Bewertungen |
| **Verwahrung** (Custodian) | versiegelte Listen, Seed-Geheimnis (§3.2), Access-Log | — (keine Analyse) |
| **Paketbau** | gezogene IDs, Regelfakten, Rubrik | Schicht-/Δ-Zugehörigkeit, Referenzordnungen, Altwerte |
| **Rater-Betrieb** | fertige Pakete, Rohantworten | versiegelte Listen, Δ/H, fremde Bewertungen |
| **Analyse** | erst nach Entblindung: Rohdaten + Listen | vor Entblindung: Holdout-Listen/-Rohdaten |

Erzwingung: getrennte Verzeichnisse/Credentials je Rolle,
Allowlist-Schemas je Übergabe (§6.2), jede Übergabe als
gehashte Datei. Eine Person/ein Prozess mit zwei Rollen ist im
Freeze-Protokoll offenzulegen; Verwahrung ≠ Analyse ist nicht
verhandelbar (Finalwahl §2.1).

### 1.3 Kontextschlüssel

Jedes Artefakt trägt den vollständigen Kontextschlüssel
`(commander_oracle_ids, bracket, pod_size=6, strategy_id+version,
snapshot_id)`. Tooling vergleicht Schlüssel exakt; ein Mismatch
zwischen Rahmen, Δ-Klassen, Paket und Bewertung ist HOLD
(Finalwahl §9). Es gibt keinen Codepfad, der Kontexte poolt,
interpoliert oder Tischgrößen überträgt: `pod_size != 6` ist im
Pilot ein harter Fehler, kein Parameter.

---

## 2. Kanonisierung und Hashes

Alle Hashes SHA-256 über kanonische Bytes:

- JSON: UTF-8, Schlüssel sortiert, keine Leerzeichen-Toleranz
  (`separators=(",", ":")`), LF-Zeilenenden, keine Floats für
  Δ-/Schwellenwerte (Dezimal-String, §4.2), Listenreihenfolge
  nur wo semantisch (dann Teil der Definition).
- Rahmen-Hash: über die sortierte Liste der Zeilen
  `(oracle_id, card_digest, primary_role, flags…)` je Kontext —
  nicht über Dateinamen, Zeitstempel oder Zeilenreihenfolge der
  Eingabedatei. Doppelte `oracle_id` im Rahmen = harter Fehler.
- Listen-Hash (Stichprobe, Ersatzliste, Referenz): über die
  geordnete ID-Liste inkl. Kontext, Stufe und Schichtzelle.
- Jede Datei im Freeze-Protokoll: Pfad, Version, SHA-256,
  Erzeuger-Rolle, Zeitpunkt. Hash-Abweichung gegen das Protokoll
  = HOLD (Finalwahl §9), auch bei „nur Formatierung“.

Determinismus-Regel: Kein Lauf darf von Dict-Reihenfolge, Locale,
Zeitzone, Dateisystem-Reihenfolge, `PYTHONHASHSEED` oder
Wanduhr abhängen. Zeitstempel stehen in Protokollen, nie in
Ziehungs-/Sortierschlüsseln.

---

## 3. Seed und Hash-Rang-Ziehung

### 3.1 Rangschlüssel

```text
rank_key = HMAC-SHA256(
    key   = stage_seed,
    msg   = "ccer-b3/v1" | context_key | stage | cell_id | oracle_id
)  -- hex, aufsteigend sortiert; Tie-Break: oracle_id aufsteigend
```

- `stage` ∈ {`preflight`, `blindpilot`, `anchors`, `pairs`,
  `holdout`, `retest`, `order`, `pair_position`, `triad_group`};
  Domain-Separation je Stufe und Kontext ist Pflicht, damit
  dieselbe Karte in zwei Stufen/Kontexten unabhängige Ränge hat.
- Gezogen wird je Schichtzelle (§4) die ersten `quota` Karten der
  Rangfolge; der Rest der Zelle ist die **Ersatzliste in
  eingefrorener Reihenfolge** (vollständig, keine Längenwahl).
- Einschlusswahrscheinlichkeit je Karte (`quota / cell_frame_n`)
  wird in den versiegelten Ziehungsdaten gespeichert (für die
  Populationsgewichtungs-Sensitivität, Finalwahl §8).

### 3.2 Seed-Ableitung und der Versiegelungs-Konflikt

Die Finalwahl (§2.1) fordert eine „Seed-Ableitung aus Rahmen- und
Vertragshash“ **und** einen versiegelten Holdout. Beides zugleich
geht nur mit einem Geheimnis: Ein rein öffentlich ableitbarer
Seed macht die Holdout-Liste für jeden reproduzierbar, der Rahmen
und Vertrag kennt — die Versiegelung wäre dann nur noch
organisatorisch. Freeze-Klärung (vor der Ziehung zu entscheiden
und zu protokollieren, kein stiller Tooling-Default):

- **Variante A (Empfehlung):** `stage_seed = HMAC-SHA256(
  custodian_secret, "ccer-b3/v1" | frame_hash | contract_hash |
  context_key | stage)`. Im Freeze-Protokoll stehen nur
  Commitments `SHA256(stage_seed)` je Stufe/Kontext. Das
  Geheimnis hält allein die Verwahrung; bei der Entblindung wird
  der Holdout-Seed offengelegt und die Ziehung öffentlich
  reproduziert (§3.3). Nicht-Holdout-Seeds dürfen nach
  Stufenabschluss offengelegt werden.
- **Variante B:** öffentlicher Seed wie wörtlich in §2.1, dafür
  ist der Rahmen selbst bis zur Entblindung versiegelt und nur
  sein Hash protokolliert. Schwächer: Jeder mit Rahmenzugriff
  (Sampler, Paketbau) kann den Holdout rekonstruieren.

Ohne protokollierte Wahl startet kein Lauf. **Kein Seed-Shopping:**
Ein einmal committeter Seed wird nie ersetzt; Seedwechsel =
Amendment und macht erhobene Bewertungen für die neue Stichprobe
wertlos (Finalwahl §2.1). Das Tooling kennt keinen
„Seed neu würfeln“-Pfad und protokolliert jeden Seed-Zugriff im
Access-Log (§8.2).

### 3.3 Reproduktionsprüfung

Vor Start und bei Entblindung: unabhängiger Lauf (andere
Rolle/anderer Prozess, saubere Umgebung) aus
`(frame, contract, config, stage_seed)` erzeugt bitidentische
Listen-Hashes. Abweichung = HOLD, keine Bewertung. Die Prüfung
läuft auf synthetischen Rahmen zusätzlich als Negativtest
(§10): veränderter Rahmen/Seed/Config muss andere Hashes oder
einen harten Fehler erzeugen, nie dieselbe Liste.

### 3.4 Freeze-Parameter Ziehung

`seed_variant` (A/B), `hmac_domain_version`, Ersatzregeln (§5.2),
Reihenfolgen-Seeds je Rater (§6.5). Alle in `config`, gehasht,
vor der Ziehung.

---

## 4. Stratifizierung inkl. Δ≠0

### 4.1 Schichtdimensionen

1. **Primärrolle** (Partition, genau eine je Karte): Länder,
   Ramp, Schutz, Removal, Engines, Finisher, Übrige
   (Finalwahl §2.1). Zuordnungsregel + Version + Hash sind
   Eingabe; eine Karte ohne oder mit zwei Primärrollen = harter
   Fehler, keine Restschicht-Automatik über „Übrige“ hinaus.
2. **Querschnitts-Flags** (überlappend, Mindestbesetzungen):
   schwache Karten, neue Karten, seltene Mechaniken.
   **Definitionen sind Freeze-Eingabe** (Prädikat + Version +
   Hash je Flag). Diese Datei definiert „schwach/neu/selten“
   nicht; fehlt ein Prädikat, ist das ein Freeze-Blocker, kein
   Anlass für eine Tooling-Heuristik. Insbesondere darf
   „schwach“ nicht aus H/Alt-/Usage-Werten abgeleitet werden,
   die der Sampler nicht sehen darf (§1.2) — die
   Flag-Erzeugung liegt stromaufwärts und liefert nur Booleans.
3. **Δ-Klasse** (§4.2): nur Human-Holdout als Schichtdimension;
   im Blindpilot wird sie versiegelt mitprotokolliert
   (Diagnostik), aber nicht quotiert — Blindpilot-Gates brauchen
   kein Δ, und eine Δ-Quote dort würde die Zusammensetzung ohne
   Gate-Nutzen verzerren.

### 4.2 Δ-Klassen (aus der eingefrorenen Δ-Tabelle, Werte bleiben versiegelt)

```text
DELTA_UNKNOWN   Δ = null (kein beitragender Kanal) — nie als 0 lesen
DELTA_ZERO      Δ bestimmbar und Δ = 0 (gemessene Null)
DELTA_POS       Δ bestimmbar und Δ > 0
DELTA_NEG       Δ bestimmbar und Δ < 0
```

- Klassifikation auf dem vollpräzisen Δ-Wert als Dezimal-String
  der eingefrorenen Tabelle; `-0` wird zu `0` normalisiert.
  **Kein Epsilon:** `Δ ≠ 0` heißt exakt ungleich 0. Will B0–B2
  eine Wesentlichkeitsschwelle, muss sie dort eingefroren sein
  und erzeugt eine eigene Klasse — das Tooling erfindet keine.
- Der Sampler erhält nur die Klasse, nie den Wert (§1.2). Damit
  kann die Ziehung Δ≠0 sichern, ohne dass Auswahl oder Rater
  Δ-Größen kennen.
- `DELTA_ZERO` und `DELTA_UNKNOWN` sind verschiedene Klassen
  und werden nie zusammengelegt: Nur bestimmbares Δ geht in die
  Primärpopulation des Mehrwert-Vergleichs ein (Finalwahl §7.3),
  und eine gemessene Null ist Evidenz, eine unbekannte nicht.

### 4.3 Warum Δ≠0 quotiert wird

Der Mehrwert `MAE_H − MAE_G` kann nur auf Karten mit Δ ≠ 0
von 0 verschieden sein; auf `DELTA_ZERO`-Karten ist er per
Konstruktion 0. Eine rein rollenstratifizierte Holdout-Ziehung
hängt damit an der Δ-Abdeckung des Rahmens (nach Finalwahl
§7.3 vor Freeze per Power-Simulation zu prüfen, Ergebnis
**UNKNOWN**, bis sie vorliegt). Die Δ-Quote stellt sicher, dass
die Primärpopulation genug informative Karten enthält, statt
den Vergleich an wenigen Δ≠0-Karten zu entscheiden.

Ehrliche Kehrseite, im Freeze zu protokollieren: Oversampling
von Δ≠0 verschiebt die ungewichtete Primärpopulation gegenüber
dem Rahmen. Der Primärvergleich bleibt der der Finalwahl §7.3
(ungewichtetes Mittel über bestimmbares Δ in der gezogenen
Stichprobe); Einschlusswahrscheinlichkeiten (§3.1) und die
Populationsgewichtung als Sensitivität (Finalwahl §8) machen
die Verschiebung sichtbar. Wer den Rahmen-Mittelwert als
Estimand will, braucht ein Amendment vor der Ziehung — das
Tooling wechselt den Estimand nicht.

### 4.4 Quoten: Allokation und Setzungsvorschlag

Zellen: Blindpilot/Preflight `Primärrolle`; Holdout
`Primärrolle × Δ-Klasse`. Allokation deterministisch:

1. Δ-Klassen-Gesamtquoten (Holdout) und Rollen-Gesamtquoten
   sind Freeze-Parameter (Tabelle Ist/Soll vor der Ziehung).
2. Zellquoten per Largest-Remainder proportional zur
   Rahmenbesetzung der Zelle, Tie-Breaks über `cell_id`
   aufsteigend; Summe exakt `n`, keine Rundungsdrift.
3. Mindestbesetzung je Rolle (Setzungsvorschlag: ≥ 3 je Rolle
   bei n = 48, soweit der Rahmen sie hergibt) wird vor der
   Proportionalverteilung reserviert; der Rest verteilt sich
   proportional. Unterbesetzung wird berichtet, nicht durch
   Umdefinition geheilt (Finalwahl §2.1).

Setzungsvorschlag Holdout je Kontext (n = 48, durch
Power-Simulation zu bestätigen oder zu erhöhen, nie nach
Ergebniseinsicht zu senken):

| Größe | Vorschlag | Begründung |
|---|---:|---|
| bestimmbares Δ (ZERO+POS+NEG) | ≥ 36/48 | Primärpopulation nicht dünn |
| Δ ≠ 0 (POS+NEG) | ≥ 24/48 | mindestens die Hälfte informativ |
| DELTA_POS und DELTA_NEG | je ≥ 8/48 | kein einseitiges Vorzeichen |
| DELTA_UNKNOWN | ≤ 12/48 | Abdeckung ehrlich, aber nicht dominant |

Ist eine Quote aus dem Rahmen nicht besetzbar (z. B. zu wenige
`DELTA_NEG` in einem Kontext): **HOLD/Eskalation vor der
Ziehung** — Optionen sind n erhöhen, Quote per Amendment
senken oder Pilot als nicht entscheidungsfähig berichten
(Finalwahl §7.3). Das Tooling füllt eine Δ-Quote nie still mit
einer anderen Klasse auf und senkt keine Quote selbst.

### 4.5 Querschnitts-Flags: Reparaturverfahren

Nach der Zellziehung prüft das Tooling die Flag-Mindestquoten
(Freeze-Parameter je Stufe/Kontext). Bei Unterschreitung,
deterministisch und nur innerhalb derselben Zelle:

```text
für jedes Flag in eingefrorener Reihenfolge:
  solange Quote unerfüllt und Tausch möglich:
    ersetze die rangniedrigste gezogene Nicht-Flag-Karte der Zelle
    durch die ranghöchste nicht gezogene Flag-Karte der Zelle
    (Disjunktheit §5.1 und bereits erfüllte Flag-Quoten bleiben
     erhalten; sonst nächster Kandidat)
  jeder Tausch wird mit Grund "flag_repair:<flag>" protokolliert
```

Ist kein Tausch möglich: HOLD mit Ist/Soll-Tabelle, keine
Quotenlockerung. Reparatur findet ausschließlich vor jeder
Bewertung statt und ist Teil der reproduzierbaren Ziehung
(gleicher Seed + gleiche Config ⇒ gleiche Tausche).

---

## 5. Stichprobenumfänge, Disjunktheit, Ersatz

### 5.1 Umfänge (Finalwahl §3–§6, je Kontext wo nicht anders vermerkt)

| Stufe | Umfang | Anmerkung |
|---|---|---|
| Preflight | 12 Triaden-Karten, 6 Mechanikfragen, 8 Paare, 6 holistische Karten, je Rater dieselben Items | global, nicht je Kontext |
| Blindpilot Testkarten | 48 | davon Triaden: alle 48 in 16 Triaden |
| Blindpilot Anker (Drift) | 12 | eigener Satz, kein Gate-Nenner |
| Blindpilot holistisch/Komponenten | 24 | stratifizierte Teilmenge der 48 |
| Blindpilot Paare | 12 gerichtet + 9 Tie je Kontext; + 12 Chulane-Interaktionspaare; gesamt je Rater 36 gerichtet + 18 Tie | eigene Sitzung nach Einzelbewertungen |
| Retest | 12 | Teilmenge der 24 holistischen, Liste versiegelt |
| Human-Holdout | ≥ 48 Karten + ≥ 48 Paare | Δ-stratifiziert (§4), disjunkt |
| Modell-Urteile Holdout-Karten | dieselben ≥ 48 Karten × 3 Rater | für H vor Entblindung |

Offene Setzung zur Preflight-Form (Finalwahl §3 legt Umfang und
Gates fest, nicht den Kontextbezug): Ob die Preflight-Items in
einem der beiden Pilot-Kontexte oder kontextneutral präsentiert
werden und ob alle Rater exakt dieselben Items sehen (hier als
Default angenommen, weil die Gates je Rater sonst nicht
vergleichbar sind), ist vor Freeze zu entscheiden und zu
protokollieren. Das Tooling erzwingt die protokollierte Wahl
und die Disjunktheit in beiden Fällen.

Disjunktheit, vom Tooling als Mengenprüfung erzwungen:

- Innerhalb eines Kontexts paarweise disjunkt: Preflight,
  Blindpilot-Test, Anker, Paar-Karten, Human-Holdout.
  Ausnahmen nur die definierten Teilmengen (holistisch ⊂ 48,
  Retest ⊂ 24, Triaden = 48, Holdout-Paare aus Holdout-Karten
  §7.3).
- Preflight-Karten sind zusätzlich aus **beiden** Kontexten
  ausgeschlossen (globaler Exklusions-Satz), damit kein
  Preflight-Item später als Test-/Holdout-Karte wiederkehrt.
- Über Kontexte hinweg darf dieselbe `oracle_id` vorkommen
  (TAM ∩ Chulane); die Überschneidung wird gezählt und für die
  Sensitivität der Finalwahl §8 ausgewiesen, nicht verhindert.
- Paar-Karten des Blindpiloten sind standardmäßig disjunkt zu
  den Einzelbewertungs-Karten. Kuratierte Ausnahmen (z. B.
  Interaktionspaare) nur vor Freeze, mit Grund je Paar im
  Protokoll, weiterhin disjunkt zum Holdout.
- Verbrannte Items (Preflight-FAIL, entblindeter Holdout,
  Blindheitsvorfall) wandern in einen dauerhaften
  Exklusions-Satz und werden nie wieder gezogen.

### 5.2 Ersatzregeln

- Ersatz nur für **vor der ersten Bewertung der Stufe**
  festgestellte Untauglichkeit (Datenfehler in Regelfakten,
  Kontext-Mismatch, Duplikat, Rahmenfehler), Grundcode Pflicht.
- Ersatzkarte = nächste Karte der Ersatzliste **derselben
  Zelle** (§3.1), die Disjunktheit und Flag-Quoten erhält;
  sonst die nächste, die es tut. Jeder Ersatz protokolliert
  (raus/rein/Grund/Zeitpunkt/Rolle), Ist/Soll-Tabelle
  aktualisiert, Listen-Hash neu committet — vor Start.
- Nach Bewertungsbeginn einer Stufe gibt es **keinen Ersatz**:
  Ausfälle sind fehlende Werte (Finalwahl §4.2: keine
  Imputation, > 5 % fehlend = HOLD). Ersatzliste erschöpft =
  HOLD (Finalwahl §9).
- Anker-Ersatz nur vor der ersten Anker-Bewertung und nur aus
  derselben Wertband-/Rollenzelle des Anker-Satzes (§6.4).

### 5.3 Freeze-Parameter Stichproben

Rollen-/Flag-/Δ-Quotentabellen je Stufe und Kontext,
Mindestbesetzungen, `holdout_n` (≥ 48, exakt fixiert, nicht
„mindestens“ im Lauf), Paar-/Triaden-Parameter (§7),
Blindpilot-FAIL-Option für den Holdout (versiegelt lassen vs.
diagnostisch entblinden und verbrauchen, Finalwahl §4.2).

---

## 6. Rater-Blindheit: Pakete, Sitzungen, Prüfung

### 6.1 Erlaubte Paketinhalte (Allowlist, abschließend)

Je Item genau: pseudonyme `item_id` (§6.3), Kontextangabe
(Commander, Bracket, 6P, Strategie), Karten-Regelfakten aus der
eingefrorenen Faktenquelle (Name, Manakosten, Typ, Oracle-Text,
Stärke/Widerstand o. Ä.), Rubrik mit Rubrik-Ankern, Formular
(K1/K2/K4 0–100, K3 −40…+40, holistisch 0–100 ganzzahlig,
Begründung, `null` + Grundcode für „unbeurteilbar“).
Triaden-/Paar-Pakete analog mit 3 bzw. 2 Karten (§7).

### 6.2 Verbotene Inhalte und maschinelle Prüfung

Niemals im Paket (Finalwahl §2.3): Usage, Preise, Besitz/
Sammlung, Altwerte (H, Bänder, frühere Ratings), Δ-Wert oder
Δ-Status/-Klasse, Guides, Simulationsergebnisse, fremde
Bewertungen, Stufen-/Schicht-/Zellzugehörigkeit, Gate-Schwellen
im Detail, Paarungs-/Ersatz-/Ankerstatus, `oracle_id`,
Rang-/Seed-Information.

Das Tooling erzwingt das dreifach, fail-closed:

1. **Schema-Allowlist:** Paketbau liest nur benannte Felder der
   Faktenquelle; unbekannte/zusätzliche Felder brechen den Bau
   ab (kein Durchreichen „für alle Fälle“).
2. **Deny-Scan:** Jedes fertige Paket wird gegen eine
   eingefrorene Musterliste geprüft (Feldnamen, Δ-/H-/G-Token,
   Preis-/Usage-/Besitz-Vokabular, Zahlenformate der Altwerte).
   Treffer = Bauabbruch + HOLD-Prüfung, auch bei vermutetem
   Fehlalarm; die Musterliste wird nicht im Lauf angepasst.
3. **Hash-Commitment:** `package_id` + Paket-Hash je Item/Rater
   ins Protokoll, bevor die erste Sitzung startet. Ein Paket,
   dessen Hash nicht committet ist, darf nicht bewertet werden.

Ehrliche Grenze: Der Kartenname ist sichtbar, Trainingswissen
der Modell-Rater ist nicht abschaltbar (Finalwahl §2.3). Das
Tooling kann nur Paket-Leckage ausschließen; Restleckage wird
über Begründungspflicht und Begründungsprüfung (§6.6) behandelt,
nicht wegbehauptet.

### 6.3 Pseudonyme IDs

```text
item_id = HMAC-SHA256(custodian_secret,
            "ccer-b3/v1" | context_key | stage | oracle_id)[:16 hex]
```

Keine fortlaufenden Nummern (sie verraten Ziehungsreihenfolge
und Schichtgrenzen), keine sprechenden Präfixe je Stufe. Die
Zuordnung `item_id ↔ oracle_id` liegt versiegelt bei der
Verwahrung; Rater-Betrieb und Analyse (vor Entblindung) sehen
nur `item_id`. Retest-Items erhalten **neue** `item_id`s, damit
die Wiederholung nicht an der ID erkennbar ist.

### 6.4 Rubrik-Anker vs. Drift-Anker

Zwei verschiedene Dinge, im Tooling strikt getrennt benannt:

- **Rubrik-Anker:** Beispielkarten/-beschreibungen in der
  Rubrik, für alle Rater sichtbar und als Anker gekennzeichnet.
  Sie sind kein Gate-Item und werden nicht bewertet.
- **Drift-Anker:** die 12 Ankerkarten je Kontext (Finalwahl
  §4.1), von jedem Rater wie Testkarten bewertet, für Rater
  **nicht als Anker erkennbar** (gleiche Paketform, eingestreut
  in der Reihenfolge §6.5, kein Statusfeld). Sie spannen Rollen
  und Wertbänder (Auswahlkriterium + Banddefinition sind
  Freeze-Eingabe, versiegelt) und zählen in keinem Gate-Nenner.

### 6.5 Sitzungen und Reihenfolge

- Ein Item pro Sitzung/Kontext, kein Verlauf, keine
  Rückmeldung, kein Retrieval/Werkzeug/Browsing; die
  Sitzungskonfiguration (System-Prompt-Hash, Temperatur und
  alle Generierungsparameter, Werkzeug-Flags = aus) ist
  eingefroren und wird je Bewertung mitprotokolliert. Ist
  Sitzungsisolation technisch nicht umsetzbar, wird die
  tatsächliche Struktur vor Freeze protokolliert (Finalwahl
  §2.2) — das Tooling meldet die Abweichung, es versteckt sie
  nicht.
- Reihenfolge je Rater deterministisch randomisiert über
  `order`-Seed (§3.1) mit Rater-Pseudonym in der Domain;
  Drift-Anker und Retest-Items sind in die Reihenfolge
  eingestreut, nicht blockweise. Paar-Sitzung getrennt und
  nach den Einzelbewertungen, A/B-Position je Paar und Rater
  über `pair_position`-Seed randomisiert.
- Retest: neue Reihenfolge, neue `item_id`s, keine
  Retest-Kennzeichnung, Abstand ≥ 24 h zur Erstbewertung
  desselben Items durch denselben Rater — vom Tooling aus den
  Zeitstempeln geprüft; kürzer = Bewertung ungültig
  (Finalwahl §5), nicht „knapp genug“.
- Format-Retry: höchstens ein Wiederholungsversuch bei reinem
  Schema-/Parse-Fehler, mit bitidentischem Paket und ohne
  Inhalts-Feedback („Antwort entsprach nicht dem Schema“ ist
  die einzige erlaubte Rückmeldung); protokolliert. Zweiter
  Fehler = fehlender Wert. Kein Retry bei inhaltlich
  unerwünschter, aber schema-valider Antwort.

### 6.6 Antwortvalidierung und Begründungsprüfung

- Schema-Validierung je Antwort: Wertebereiche, holistisch
  ganzzahlig, `null` nur mit Grundcode aus der eingefrorenen
  Liste, Begründung nicht leer. Kein 5er-Raster-Zwang
  (Finalwahl §2.4) — das Tooling rundet nichts.
- Provenienz je Bewertung vollständig oder die Bewertung zählt
  in keinem Gate: Rater-Pseudonym, Familie/Version,
  Prompt-Hash, `package_id`/Hash, `item_id`, Kontext,
  Zeitstempel, Rohantwort-Hash, Sitzungskonfiguration,
  Werkzeugzugriffe (erwartet: keine).
- Begründungen werden maschinell auf Verweise auf verbotene
  Informationen vorgeprüft (Musterliste §6.2 plus
  Popularitäts-/Meta-Vokabular als **Prüf-, nicht
  Fail-Kriterium**); Treffer gehen in menschliche Adjudikation.
  Bestätigter Verweis = Blindheitsvorfall, HOLD-Prüfung
  (Finalwahl §2.3/§9). Materielle Regel-Falschaussagen werden
  adjudiziert gezählt (Ziel 0; offen = UNKNOWN, Finalwahl §4.2).
- Human-Prüfer (Holdout) erhalten dieselben Pakete über einen
  eigenen Kanal ohne H/Δ/G und ohne Prüfer-Identitäten des
  jeweils anderen; der 3. Prüfer sieht nur das Konflikt-Item
  (§8.3).

---

## 7. Triaden und Paare: Konstruktion und Scoring

### 7.1 Triaden-Konstruktion

- Blindpilot: die 48 Testkarten in 16 Triaden je Kontext;
  Preflight: 12 Karten in 4 Triaden. Dieselben Triaden für alle
  3 Rater (vergleichbare Nenner), Kartenreihenfolge innerhalb
  der Triade je Rater über `order`-Seed permutiert.
- Gruppierung deterministisch aus `triad_group`-Seed, Verfahren
  vor Freeze fixiert. Setzungsvorschlag: **rollenhomogen, wo
  die Besetzung es hergibt** (Vergleich innerhalb einer Rolle
  ist die interpretierbare Aufgabe), Restkarten rollenübergreifend
  nach Rangfolge; das exakte Verfahren steht in `config` und
  ist Teil der Reproduktionsprüfung. Keine Neugruppierung nach
  Einsicht in Bewertungen.
- Die Gruppierung selbst ist Information (drei Karten werden
  als vergleichbar präsentiert); sie darf keine Referenzwerte
  kodieren. Verboten ist daher Gruppierung nach versiegelten
  Referenzwerten/-bändern (z. B. „eine starke, eine mittlere,
  eine schwache“ als Konstruktionsregel), weil ein Rater, der
  die Regel kennt, die Ordnung teilweise ablesen könnte.
  Gruppierung nur über Sampler-sichtbare Merkmale (Rolle, Rang).

### 7.2 Referenzordnung und Scoring

- Je Triade eine versiegelte Referenzordnung (strikte Ordnung
  der 3 Karten) mit Herkunftsangabe (wer/was, wann, auf welcher
  Faktenbasis) und Hash im Freeze-Protokoll. Das Tooling
  erzeugt die Referenz nicht und sieht sie nur im
  Scoring-Modul nach Bewertungsabschluss.
- Mindestabstand: Wie bei gerichteten Paaren (Finalwahl §4.1)
  braucht die Triaden-Referenz eine eingefrorene
  Mindesttrennung, sonst misst das Gate Rauschen an
  Quasi-Gleichständen. Freeze-Parameter: Referenzquelle und
  Mindestabstand; Triaden, die ihn nicht erfüllen, werden vor
  Freeze durch Ersatz aus derselben Zelle ersetzt oder als
  nicht gate-fähig markiert und berichtet — nicht nachträglich
  aus dem Nenner entfernt. (Die Finalwahl setzt den
  Mindestabstand nur für Paare ausdrücklich; für Triaden ist
  das eine zu protokollierende Freeze-Ergänzung, keine
  Schwellenänderung.)
- Scoring exakt nach Finalwahl: korrekte Platzierung je Karte
  (Position in der Rater-Ordnung = Position in der
  Referenzordnung), Preflight ≥ 11/12, Blindpilot ≥ 44/48 je
  Rater und Kontext; zusätzlich exakt korrekte Triaden-Ordnung
  (x/4 bzw. x/16) berichtet. Gleichstands-Angebot gibt es in
  Triaden nicht (strikte Ordnung als Aufgabe); eine Antwort
  ohne vollständige Ordnung ist ein fehlender Wert je
  betroffener Karte, keine Teilwertung nach Ermessen.
- Zufallsniveau zur Einordnung (Arithmetik, kein Gate): Eine
  zufällige Permutation trifft im Mittel 1 von 3 Platzierungen;
  44/48 liegt weit darüber und ist ohne echte Ordnungskompetenz
  nicht erreichbar — das Gate ist entsprechend hart und wird
  nicht durch Tooling-Details aufgeweicht.

### 7.3 Paare

- Gerichtete Paare: versiegelte Referenzrichtung mit
  Mindestabstand (Finalwahl §4.1); Tie-Paare innerhalb der
  eingefrorenen Äquivalenzbandbreite. Konstruktion/Referenz
  sind Freeze-Eingabe mit Herkunft + Hash; das Tooling prüft
  nur Konsistenz (beide Karten im Rahmen, Kontext korrekt,
  Disjunktheit §5.1, Mindestabstand laut versiegelter Tabelle).
- Antwort A stärker / B stärker / Gleichstand; Gleichstand ist
  Tie, nie halber Treffer (Finalwahl §2.4). Harte Inversion =
  Wahl der klar schwächeren Karte entgegen der Referenz mit
  Mindestabstand; Zählung in jeder Teilmenge (gesamt, je
  Kontext, Interaktionspaare), Gate 0.
- Human-Holdout-Paare (≥ 48 je Kontext) werden aus den
  Holdout-Karten gebildet (nur so ist die H-vs.-G-Paar-Konkordanz
  der Finalwahl §7.3 rechenbar): deterministisches Matching über
  `pairs`-Seed, keine Karte öfter als ein Freeze-Parameter
  (Setzungsvorschlag: Grad ≤ 2, kein Paar doppelt, keine
  Selbstpaarung); Δ-Klassen-Komposition der Paare (beide
  bestimmbar / beide Δ≠0 / gemischt) wird versiegelt berichtet,
  weil nur Paare mit mindestens einer Δ≠0-Karte H- und
  G-Ordnung unterscheiden können. A/B-Position je Prüfer
  randomisiert.

---

## 8. Versiegelung, Access-Log, Entblindung

### 8.1 Was versiegelt ist

Holdout-Listen und -Rohdaten, Referenzordnungen und
Antwortschlüssel, Δ-Werte (Klassen nur beim Sampler), Seed-
Geheimnis, `item_id`-Zuordnung, Schicht-/Zellzugehörigkeit
aller Items, Ersatzlisten. Öffentlich im Freeze-Protokoll sind
nur Hash-Commitments dieser Artefakte.

### 8.2 Access-Log

Append-only, hash-verkettet (`log_hash_i = SHA256(log_hash_{i-1}
| eintrag)`), jeder Zugriff auf versiegelte Artefakte mit
Rolle, Zeitpunkt, Artefakt-Hash, Zweck. Lücke in der Kette oder
Zugriff ohne Eintrag = HOLD (Finalwahl §9). Das Log selbst ist
für die Analyse erst nach Entblindung lesbar, für die
Verwahrung jederzeit; seine Hash-Spitze wird bei jedem
Stufenabschluss ins Protokoll committet.

### 8.3 Stufenfolge als Zustandsautomat

```text
FREEZE_OFFEN → FREEZE_GESCHLOSSEN → PREFLIGHT → BLINDPILOT
  → RETEST / HUMAN_HOLDOUT_ERHEBUNG → AUSWERTUNG_BLIND_FIXIERT
  → ENTBLINDUNG (einmalig) → HOLDOUT_AUSWERTUNG
jeder Zustand → HOLD (mit Grund) → nur per protokollierter
Entscheidung zurück oder → ABBRUCH
```

- Übergänge nur bei erfüllten Vorbedingungen (Hashes stimmen,
  Gates der Vorstufe ausgewertet, Skripte an synthetischen
  Daten geprüft). Das Tooling verweigert z. B. Paketbau vor
  Freeze-Schluss und Holdout-Zugriff vor
  `AUSWERTUNG_BLIND_FIXIERT`.
- Entblindung ist ein einmaliges, protokolliertes Ereignis:
  Seed-Offenlegung (§3.2), Listen-Hashes gegen Commitments
  verifiziert, danach sind Holdout-Daten für die Analyse offen
  und für jede weitere Erhebung verbrannt. Kein Rückfluss in
  Gewichte, Prompts oder Auswahl (Finalwahl §2.1) — technisch:
  Nach Entblindung verweigert das Tooling neue Ziehungen mit
  denselben Seeds/Items.
- Blindpilot-FAIL: Holdout bleibt versiegelt oder wird
  diagnostisch entblindet und verbraucht — die vor Freeze
  gewählte Option (§5.3) wird vom Zustandsautomaten erzwungen,
  nicht im Moment des FAIL neu entschieden.

---

## 9. HOLD-Auslöser im Tooling (fail-closed)

Jeder Punkt stoppt den Lauf bzw. setzt HOLD mit Protokolleintrag;
keiner wird durch Retry, Default oder Umdefinition geheilt:

1. Hash-Abweichung (Rahmen, Vertrag, Config, Paket, Skript,
   Referenz) gegen das Freeze-Protokoll.
2. Ziehung nicht reproduzierbar (§3.3) oder Seed-Zugriff
   außerhalb der Verwahrung.
3. Quote nicht besetzbar, Ersatzliste erschöpft, Flag-Reparatur
   unmöglich (§4.4/§4.5) — mit Ist/Soll-Tabelle.
4. Disjunktheitsverletzung, doppelte `oracle_id`, Kontext-
   Mismatch, `pod_size != 6`.
5. Deny-Scan-Treffer im Paket, Schema-Verletzung der Allowlist,
   uncommittetes Paket (§6.2).
6. Provenienz unvollständig, Modellversion/Parameter ohne
   Amendment gewechselt, Werkzeugzugriff in einer Sitzung.
7. Retest-Abstand < 24 h, fehlende holistische Urteile > 5 %
   je Kontext/Rater.
8. Access-Log-Lücke, Holdout-Zugriff vor Entblindung,
   Blindheitsverdacht aus Begründungsprüfung.
9. Δ-Klasse fehlt für eine Rahmenkarte oder Δ-Tabelle ohne
   Hash/Version — `DELTA_UNKNOWN` ist ein Wert, fehlende
   Klassifikation ist ein Fehler.

---

## 10. Tests der Spezifikation (vor erster Bewertung, synthetisch)

Das Tooling ist erst einsatzbereit, wenn diese Tests an
synthetischen Rahmen mit bekanntem Ergebnis laufen (Finalwahl
§7.1 analog); ihr Bestehen ist `NOT_RUN`, bis sie ausgeführt
sind:

| # | Test | Erwartung |
|---|---|---|
| T1 | Reproduzierbarkeit: zwei Läufe, gleiche Eingaben | bitidentische Listen + Hashes |
| T2 | Seed-/Rahmen-/Config-Änderung | andere Liste oder harter Fehler, nie still gleich |
| T3 | Quoten: synthetischer Rahmen mit knappen Δ-Klassen | exakte Ist/Soll-Erfüllung oder HOLD mit Tabelle, keine Klassen-Auffüllung |
| T4 | Δ-Klassifikation: `null`, `0`, `-0`, kleinste positive/negative Werte | UNKNOWN/ZERO/ZERO/POS/NEG exakt, kein Epsilon |
| T5 | Disjunktheit + Exklusions-Satz (verbrannte Items) | Verletzung wird erkannt und stoppt |
| T6 | Flag-Reparatur: erfüllbar und unerfüllbar | deterministische Tausche bzw. HOLD |
| T7 | Paket-Allowlist: injiziertes Zusatzfeld, Δ-/Preis-Token im Text | Bauabbruch |
| T8 | `item_id`: keine Reihenfolge-/Stufeninformation, Retest-ID neu | Prüfung der Ableitung + Stichprobe |
| T9 | Triaden-Scoring: alle 6 Permutationen, unvollständige Ordnung | Platzierungen exakt, Fehlwert statt Teilwertung |
| T10 | Paar-Scoring: Richtung, Tie, harte Inversion, A/B-Tausch | Zähler exakt, Inversion in jeder Teilmenge |
| T11 | Zustandsautomat: Paketbau vor Freeze, Holdout-Zugriff vor Entblindung, zweite Entblindung | jeweils verweigert |
| T12 | Access-Log: Eintrag entfernt/verändert | Kettenprüfung schlägt fehl |
| T13 | Ersatz: vor/nach Bewertungsbeginn, Zell- und Quotenerhalt | nur vorher, nur gleiche Zelle |
| T14 | Retest-Abstand 23:59 h vs. 24:00 h | ungültig vs. gültig |
| T15 | Kontext-Mismatch (Bracket/Strategie/pod_size) in jeder Eingabe | harter Fehler |

Negativtests sind Pflicht, nicht Kür: Ein Tooling, das
Verletzungen nicht nachweislich erkennt, erfüllt diese
Spezifikation nicht (vgl. AGENTS.md Lesson 3: jede
Ausgangsklasse braucht einen Known-Positive-Test).

---

## 11. Freeze-Checkliste B3-Tooling (alles vor der ersten Bewertung)

- [ ] Eingaben §1.1 vollständig, versioniert, gehasht; Rollen
      §1.2 besetzt und technisch getrennt; Verwahrung ≠ Analyse.
- [ ] Kanonisierung §2 implementiert; Rahmen-Hash ohne
      Reihenfolge-/Zeitabhängigkeit reproduziert.
- [ ] Seed-Variante A/B entschieden und protokolliert (§3.2);
      Commitments im Protokoll; Reproduktionsprüfung §3.3
      bestanden.
- [ ] Schichtdefinitionen eingefroren: Primärrollen-Regel,
      Flag-Prädikate (schwach/neu/selten) mit Version + Hash.
- [ ] Δ-Klassen aus eingefrorener Δ-Tabelle abgeleitet (§4.2);
      Sampler sieht nur Klassen; Δ-Quoten §4.4 durch
      Power-Simulation bestätigt oder per Amendment angepasst;
      Besetzbarkeit je Kontext/Klasse nachgewiesen oder
      eskaliert.
- [ ] Quoten-/Allokationstabellen (Ist/Soll) je Stufe/Kontext
      eingefroren; Flag-Mindestquoten und Reparaturverfahren
      §4.5 fixiert.
- [ ] Umfänge, Disjunktheit, Exklusions-Satz, Ersatzregeln
      §5 erzwungen; Blindpilot-FAIL-Option gewählt.
- [ ] Paket-Allowlist, Deny-Musterliste, `item_id`-Ableitung,
      Sitzungskonfiguration, Retry-Regel §6 eingefroren;
      Paket-Hashes committet.
- [ ] Triaden-Gruppierung, Referenzordnungen mit Herkunft und
      Mindestabstand, Paar-Referenzen und Äquivalenzbandbreite
      §7 versiegelt.
- [ ] Versiegelung, Access-Log, Zustandsautomat §8 aktiv;
      Entblindungsregel protokolliert.
- [ ] Tests T1–T15 an synthetischen Daten bestanden und
      protokolliert; HOLD-Auslöser §9 scharf.

Erst wenn diese Liste und Freeze B0–B4 geschlossen sind, darf
die erste Bewertung erhoben werden. Bis dahin gilt:
**NOT_RUN**, keine Ziehung mit echten Daten, keine Produktion,
kein Gesamtscore, keine Aussage für Tischgrößen außerhalb des
pilotierten 6P-Referenzkontexts.

---

*Ende der B3-Tooling-Spezifikation. Nächster Schritt ist der
Freeze der hier benannten Parameter — nicht die Implementierung
mit stillen Defaults und nicht die erste Bewertung.*

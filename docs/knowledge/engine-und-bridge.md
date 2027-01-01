# Engine und Bridge

Der gültige Pin steht in `config/rules_engines.json`, `team.py state` zeigt ihn. Ein Repin läuft nach
`docs/claude/REPIN_RUNBOOK.md`; Fork-Push und Repin entscheiden die Agenten selbst (`AGENTS.md` §8).

## Bauen im Container

- `scripts/bootstrap_engine_linux.sh` scheiterte im Cloud-Container an der Zeile
  „Picked up JAVA_TOOL_OPTIONS“, die Java dort bei `-version` ausgibt. Abhilfe: ein `java`-Wrapper im
  `PATH`, der diese Zeile filtert. (beobachtet am 2026-12-21)
- Danach in `engine-bridge/`: `mvn -q -DskipTests package`, online. Dauer rund 10 Minuten.
- Bridge-Tests nicht mit `mvn -o` starten: Ohne surefire im lokalen Bestand bricht Maven vor dem
  ersten Test ab. (2026-12-22, #2485)
- Tempo nur mit sauber gebauter Kartendatenbank messen (`.runtime/engine/db`, rund 45 MB).
- `tests/qualification` lokal mit ihrer eigenen Gewichtstabelle teilen, sonst läuft alles in einem
  Prozess und länger als 10 Minuten:
  `python -m pytest -q --shards=4 --shard-weights=tests/pytest_shard_weights_qualification.json
  tests/qualification`. Auf vier Kernen 115 s (`388cf91c7`: 1.930 bestanden, 97 übersprungen und
  damit `NOT_RUN`). (2026-12-23, lokale Messung zu PR #2544)

## Repin

- Bei neuen Karten `data/cards/xmage_card_facts.json` neu exportieren und nach
  `owner-build-studio` übernehmen; dort den Hash in
  `data/research/chulane_rubric_v3_20261123/facts_v2_manifest.json` nachziehen. (2026-12-22, #2479)
- Nach jedem Pin-Wechsel alle spielbaren Karten einmal durch den echten Deck-Import schicken und danach
  `IMPORT_CHECKED_AT` in `src/commander_lab/studio/play_decks.py` setzen (rund 13 Minuten, je 98 Karten
  mit einem fünffarbigen Commander). Ein Test schlägt bis dahin an. `Mage.Verify` lokal mit
  `LC_ALL=C.UTF-8`, sonst sind sechs Beispieldecks unlesbar. (2026-12-30, #2649)
- Actions ist im Fork ausgeschaltet. Die native Suite läuft nur lokal, und `master` des Forks lässt
  sich nicht mergen (Pflichtcheck `Mage.Tests`). `master` ist nicht der Pin. Aufgeräumt ist nur die
  Pin-Linie; [mage#85](https://github.com/moeendres-png/mage/pull/85) ist geschlossen. Wird Actions
  wieder eingeschaltet, laufen auf `master` wieder zwei Workflows, die bei Kommentaren starten: #85
  entfernt `mtg-fetch-cards.yml` (dann neu öffnen und mergen). `opencode-zai.yml` bleibt auch mit
  #85, der Owner hat ihn eingerichtet; ob er bleiben soll, ist seine Entscheidung. (2026-12-23)
- Beim Repin die Lizenzen im JAR-Delta mitprüfen. v18 brachte 33 Datensätze von 17Lands.com unter
  CC BY 4.0 mit, die eine Namensnennung verlangen (`AF11_COORDINATOR_ADJUDICATION.md` der
  v18-Epoche). (2026-12-23, #2539)
- SHAs in Adjudication-Dateien gegen den echten Pin vergleichen. Bei v18 stand ein SHA-Tippfehler
  darin, den erst ein Qualifikationstest vor dem Merge fing. (2026-12-23, #2539)
- `XmageMirroredEngineMethodPinTest` schlägt nach einem Pin-Wechsel erwartungsgemäß fehl, bis der
  Digest geprüft und neu gesetzt ist.
- Auf dem Owner-PC braucht ein neuer Pin nach dem Pull einen neuen Engine-Bau, die alte Bridge passt
  nicht mehr.
- Ein Upstream-Abgleich ist groß: 752 Commits gaben 119 Konfliktdateien, davon 85 Karten und Tests,
  die beide Seiten gebaut hatten. Dort gilt die Fassung von Upstream, eigene Tests laufen als
  `<Name>ForkTest` weiter. (2026-12-22, #2484)

## Fallen in der Bridge

- `in_range` in der öffentlichen Ansicht hängt vom Spieler ab, aus dessen Sicht sie gebaut wird. Wer
  die öffentliche Ansicht aus der Ansicht des Entscheiders ableitet, bekommt andere Frames
  (8 statt 36 von 36 gleich). (2026-12-22, #2485)
- **Lange Manalisten.** Bei rund 30 mehrfarbigen Manaquellen hat die Liste der Manamöglichkeiten
  Tausende Einträge. Die Engine vergleicht sie paarweise, um sie zu kürzen: bis zu rund 1 s je
  Berechnung und je Signet noch einmal. Über 1.000 Einträgen lässt die Bridge den Schritt aus
  (`PRUNE_LIMIT` in `XmageFullGamePlayer`); die Antworten bleiben gleich. Seed 1199976989 lief vorher
  ins Zeitlimit und endet jetzt nach rund 160 s (typische Partie rund 35 s). Kein Test überschreitet
  die echte Grenze von 1.000. Die Methode dort spiegelt die Engine: bei jedem Repin neu vergleichen.
  (2026-12-24, #2560)
- **Zauber über `activateAbility` wirken, nie direkt über `cast()`.** Nur der Einstieg der Engine merkt
  sich, welche Erlaubnis benutzt wurde (Karador, Serra Paragon: einmal je Zug), und lässt nach jedem
  Zauber alle Spieler neu passen. (2026-12-26, #2569)
- **Eine Antwort, die die Engine ablehnt, darf die Partie nicht beenden.** Mehrere Ziele werden auf
  einmal gewählt, spätere hängen aber von früheren ab (Barrin's Spite). Die Bridge prüft jede weitere
  Wahl neu und gibt bei bewiesenem Zurücknehmen (`XmageStateFingerprint`) die Priorität zurück.
  (2026-12-26, #2569)
- **Mehrere Bridge-Prozesse nur mit `--private-card-repository`.** Sonst sperren sie sich gegenseitig
  die Kartendatenbank (`XMAGE_CARD_REPOSITORY_INIT_FAILED`), und einzelne Partien fallen zufällig aus.
  (2026-12-26, #2569)

- **Die Bridge startet nur mit Bahnnamen.** `java -jar <jar>` ohne Namen oder mit unbekanntem Namen
  endet mit Code 2 (`BRIDGE_LANE_REQUIRED`). Die alte Protocol-2-Bahn, in der manche Sitze mit
  Vorgaben antworten, heißt `legacy-jsonl`. (2026-12-27, #2569)
- **Abgelehnte Blockansage:** XMage lässt die schon angesagten Blocker stehen, wenn es die Ansage ablehnt. Die
  Bridge nimmt sie deshalb zurück und fragt alle Kreaturen neu (ausgenommen Blocks, die schon eine Zahlung
  ausgelöst haben). Ohne das endeten Partien mit `BLOCK_DECLARATION_REJECTED` oder `BLOCKER_REASK_LIMIT`
  (#2691, PR #2692, 2027-01-01). Offene Lücken der Piloten dabei: #2693.
- **`ConcurrentModificationException` aus der Engine** heißt meist: Eine Karte ändert das Spiel schon in
  `checkTrigger`. Das gehört in einen Effekt auf dem Stapel (#2691, mage#97, 2027-01-01).

## Hat nicht geholfen

- **Entscheidungsübergabe ohne Abfrage im 1-ms-Takt** (`bef996632`): Spiele und Ansichten 36 von 36
  gleich, im Mittel 443 statt 450 s bei bis zu 50 s Streuung gleicher Läufe. Kein belegter Gewinn,
  nicht gemergt. [Zahlen in #2485](https://github.com/moeendres-png/commander-playtest-lab/issues/2485#issuecomment-7966314073)

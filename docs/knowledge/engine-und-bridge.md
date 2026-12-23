# Engine und Bridge

Der gültige Pin steht in `config/rules_engines.json`, `team.py state` zeigt ihn. Ein Repin läuft nach
`docs/claude/REPIN_RUNBOOK.md`; Fork-Push und Repin brauchen jedes Mal ein eigenes Owner-Go.

## Bauen im Container

- `scripts/bootstrap_engine_linux.sh` scheiterte im Cloud-Container an der Zeile
  „Picked up JAVA_TOOL_OPTIONS“, die Java dort bei `-version` ausgibt. Abhilfe: ein `java`-Wrapper im
  `PATH`, der diese Zeile filtert. (beobachtet am 2026-12-21)
- Danach in `engine-bridge/`: `mvn -q -DskipTests package`, online. Dauer rund 10 Minuten.
- Bridge-Tests nicht mit `mvn -o` starten: Ohne surefire im lokalen Bestand bricht Maven vor dem
  ersten Test ab. (2026-12-22, #2485)
- Tempo nur mit sauber gebauter Kartendatenbank messen (`.runtime/engine/db`, rund 45 MB).

## Repin

- Bei neuen Karten `data/cards/xmage_card_facts.json` neu exportieren und den Hash in
  `data/research/chulane_rubric_v3_20261123/facts_v2_manifest.json` nachziehen. (2026-12-22, #2479)
- Actions ist im Fork ausgeschaltet. Die native Suite läuft nur lokal.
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

## Hat nicht geholfen

- **Entscheidungsübergabe ohne Abfrage im 1-ms-Takt** (`bef996632`): Spiele und Ansichten 36 von 36
  gleich, im Mittel 443 statt 450 s bei bis zu 50 s Streuung gleicher Läufe. Kein belegter Gewinn,
  nicht gemergt. [Zahlen in #2485](https://github.com/moeendres-png/commander-playtest-lab/issues/2485#issuecomment-7966314073)

# Kontingent sparen: Vorher-Werte und Regelentwurf

Stand 2026-12-23 23:55 UTC. Die Regeln unten sind ein Entwurf und gelten noch nicht.

## Vorher-Werte (gemessen)

Quelle: Sitzungsdaten je Thread (`get_session`, Feld `usage`). Kosten sind API-Listenpreise und nur
ein Verhältnismaß, nicht die Abo-Anrechnung. Summen je Thread seit Start, mehrere Pakete je Thread.

| Thread | Cache gelesen (Mio.) | Cache geschrieben (Mio.) | Ausgabe (Tsd.) | USD Liste | Kontext jetzt (Tsd.) |
|---|---|---|---|---|---|
| Engine/Fork | 87,1 | 4,28 | 521 | 58,95 | 366 |
| Simulationen | 62,3 | 3,48 | 426 | 46,89 | 377 |
| Piloten | 74,2 | 2,97 | 419 | 45,64 | 375 |
| Review/Verschlankung | 56,2 | 3,39 | 382 | 43,43 | 291 |
| Kartenbewertungen | 43,1 | 6,24 | 1246 | 40,32 | 352 |
| PR-Abschluss | 12,7 | 1,49 | 79 | 15,79 | 130 |
| Übergabeprompt | 2,0 | 0,14 | 23 | 2,01 | 176 |
| Projekt-Chat | 0,7 | 0,13 | 8 | 1,33 | 128 |
| Recherche Kontingent | 0,8 | 0,14 | 26 | 0,83 | 175 |

- Kontingent: Wochenfenster 94 % um 23:52 UTC (Reset 2026-12-24 18:00 UTC). 5-Stunden-Fenster am
  Abend einmal voll (19:25 UTC).
- Piloten-Thread, Opus-Preise nachgerechnet: Cache lesen 33 %, Cache schreiben 49 %, Ausgabe 18 %.
  Die Kontextgröße kostet also weit mehr als die Ausgabe, auf die der Effort wirkt.
- Threads verdichten erst bei 384 Tsd. Tokens (`autocompact_state`).
- Qualität: 40 seit 2026-12-22 12:55 UTC gemergte PRs, davon 18 mit mindestens einem roten
  Workflow-Lauf vor dem Merge (ohne Shadow-Check). Ein Zählen von P1/P2-Nennungen in PR-Kommentaren
  taugt nicht als Fundzahl (zählt auch "kein P1"); Review-Funde vorher sind damit `UNKNOWN`.

## Messen nachher

Dieselben Felder je abgeschlossenem Paket (ein Thread = ein Paket): USD Liste und Cache-Tokens je
gemergtem PR, Anteil PRs mit rotem Lauf, Review-Urteile. Kontingentprozent ist nur projektweit
ablesbar. Eine Regel ohne messbare Ersparnis oder mit mehr Fehlern wird zurückgenommen.

## Regelentwurf (nach dem Reset in AGENTS.md und CLAUDE.md, mit Review)

1. Ein Paket je Thread; danach beenden. Neues Paket oder Pause über 1 Stunde: neuer Thread,
   Übergabe über Issue, PR oder Kommentar. Nach jedem Meilenstein pushen.
2. Höchstens 3 arbeitende Threads; ab 80 % Wochenkontingent nur noch 1 bis 2, das Merge-Nächste zuerst.
3. Modell/Effort je Thread: Recherche, Mechanik, Doku Sonnet low; Bau mit Tests Sonnet medium, nach
   Fehlschlag high; Fehlersuche, Bridge, Piloten Sonnet high; Rules, Architektur, Evidence, Gates,
   Sicherheit Opus high; Review vor Merge weiter `reviewer` (Opus high). Helfer-Stufen unverändert.
4. Subagenten nur für laute Nebenarbeit und das Pflicht-Review.
5. Keine unnötigen Weckrufe: keine Zwischenmeldungen an den Lead, fertige PRs abbestellen.
6. Gezielt lesen und testen bleibt wie in CLAUDE.md "Token habits"; diese Stellen werden ersetzt, nicht
   gedoppelt (auch `docs/claude/SESSION_PLAYBOOK.md`, `.claude/skills/COMMANDER_ROUTING.md`).
7. CLAUDE.md korrigieren: Projekt-Threads führen die Hooks aus `.claude/settings.json` nicht aus und
   übernehmen dessen `env` nicht
   (https://code.claude.com/docs/en/claude-projects). `team.py state` und `ruff` also selbst aufrufen.

Offen, ungeprüft: ob `CLAUDE_CODE_AUTO_COMPACT_WINDOW` in der Cloud-Umgebung die Verdichtungsgrenze
der Threads senkt. Test: Variable setzen, neuen Thread starten, `autocompact_state` ablesen.

Fork: eigene Regeldatei nur auf `master` wirksam für Threads, das braucht Moritz' Push-Freigabe.
Die CPL-Regeln werden in Threads mitgeladen und gelten auch für die Fork-Arbeit.

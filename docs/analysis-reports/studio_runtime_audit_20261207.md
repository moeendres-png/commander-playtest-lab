# Commander Studio Laufzeittest · 7. Dezember 2026

Tracking: #2123 · Claim: #1167.

## Arbeitsplan und Claim

Owner-Auftrag vom 7. Dezember 2026: „Teste das komplette Programm in allen Facetten — BUILD, PLAY, SIMULATE inklusive Daten-/Analyse-Ansichten, Tierliste, Einstellungen und Randfällen — mit Belegen, und verbessere es, bis alles nachweislich funktioniert.“

Source Lock: `main` `9d732277fd94c845fe76b071e942453d7d5a401e`, Tree `d7c9ace0c643886130c7956d6704711588bf1a8e`. Exact-main `quality`, `security` und `infrastructure` waren beim Start erfolgreich. Aktuelle offene Issues, PRs und #1167 geprüft. #2100 ist geschlossen. #2108, #1981, #1528, #1558 und #1533 behalten ihre bestehenden Flächen und Zuständigkeiten. Claim für Laufzeitprüfung und Bericht im Branch `audit/studio-runtime-20261207`. Ein bestätigter Fix bekommt einen eigenen Claim und PR.

| Tranche | Prüfungen | Beleg |
| --- | --- | --- |
| BUILD | Startdeck, Suche/Filter, Deckrevision und Import-/Exportpfad, ungültige Eingaben, Tierliste mit Profilen und Zählgrundlagen, Daten/Herkunft, Analyse und Spracheinstellungen. Die UI auf Desktop und schmalem Viewport prüfen. | Browseraktionen, Screenshots, erwartete API-/Datenzustände. |
| PLAY | BUILD-Revision bis zur Live-Partie, Mulligan, legale Entscheidung und Ablehnung falscher/staler Eingaben, Spielabschluss, Replay/Verlauf und menschliche Sicht. Standardtisch und erlaubte Sitzgrenzen prüfen. | Echt-XMage-Partien, gezielte Tests, Screenshots, Auszüge ohne verborgene Karten. |
| SIMULATE | Serie aus BUILD, einfache und gepaarte Läufe, nächste Schritte und Resultat in Historie und Analyse, Erfolgs-/Fehlerzähler, Gültigkeit und Sitzgrenzen. | Reale Engine-Serien mit Seed, Abschlusszählern und UI-Belegen. Aussagen bleiben `SIMULATED_RESULT`. |
| Abschluss | Jeder Befund bekommt Repro, Verdikt und Fix-PR oder Folge-Issue. Frischer Review und Pflicht-Gates auf genau dem PR-Head vor jedem Merge. Abschließend volle Tests, Live-Checks auf aktuellem `main` und Abgleich mit der Matrix. | Commit-, CI- und Issue-Links, rohe Messdaten bleiben lokal. |

Je Tranche werden verifizierte Ergebnisse und der nächste Schritt auf dem Issue und im Bericht unter `docs/analysis-reports/` gesichert. Änderungen in versiegelten oder fremd beanspruchten Flächen bleiben außerhalb dieses Claims. Reale und synthetische Belege werden mit der jeweiligen Herkunft ausgewiesen. Nächster Schritt: BUILD mit vorhandener Studio-Datenkopie starten und die sichtbaren Ansichten erfassen.

## BUILD · Laufzeitbelege am 7. Dezember

| Prüfpunkt | Verdikt | Tatsächlicher Beleg |
| --- | --- | --- |
| Chulane-Startdeck, Bestand, Suche | PASS | Browser: 100/100, 1 gesuchter Kartenname sichtbar, 0 Treffer für absichtlich unbekannten Namen. [BUILD](studio_runtime_audit_20261207/build.jpg) |
| Variantenstand und Export | PASS | Browser speicherte `audit-check` als `chulane-current@41f393530bb16ee9`. Über den Exportlink waren 100/100 Karten lesbar. Ein ungültiges Exportformat ergab HTTP 422. Textvorschau markierte 1/2 Eingabezeilen als unbekannt. |
| Tierliste und Rolle | PASS für ausgeführte Schritte | Browser filterte auf „Sol Ring“ und aktivierte den Funktionsrang. Die Liste zeigte 4/927 Karten bei diesem Suchbegriff, darunter Sol Ring; die Angabe zum Kartenverständnis erschien getrennt. [Tierliste](studio_runtime_audit_20261207/tier-list.jpg) |
| Daten und Deck-Browser | PASS für ausgeführte Schritte | Oberfläche zeigte 100/10.128 gefilterte Chulane-Quelldecks und den Nenner für Kookkurrenz. Datenansicht zeigte die Herkunftsschichten und den Bridge-Status. [Daten](studio_runtime_audit_20261207/data.jpg) |
| Theme und Seitenfehler | PASS für ausgeführte Schritte | 1/1 Theme-Wechsel blieb nach Reload erhalten. 0 unbehandelte Seitenfehler während der erfassten BUILD-Navigation. |
| Englische Standardoberfläche | FAIL | 4/4 Routen deutsch in frischem Browserprofil mit `en-US`, darunter sichtbare Texte und `html[lang=de]`. Vollständige Lokalisierung in #2124 erfasst. |
| BUILD-Regressionstests | PASS | 203/203 bestanden. Ausgeführt: `pytest -q` über `test_studio_build_workbench.py`, `test_studio_build_filter_count.py`, `test_studio_deck_browser_actions.py`, `test_studio_decklist_hardening.py`, `test_studio_data_page.py`, `test_studio_tierliste_h_pooled.py`, `test_studio_tierliste_wp6.py`, `test_studio_universe_web.py`, `test_studio_schema_migration.py`, `test_studio_state_export.py`. |

Fortsetzung: Den gespeicherten Variantenstand in PLAY übernehmen. Live-Mulligan, Wahl, Ablehnung einer veralteten Wahl, Abschluss und Replay prüfen. App-Datenkopie und Browser-Rohlogs liegen in der Prüfmaschine außerhalb des Git-Baums.

## PLAY · Laufzeitbelege am 7. Dezember

| Prüfpunkt | Verdikt | Tatsächlicher Beleg |
| --- | --- | --- |
| BUILD → PLAY, Optionen und Sprache | PASS | Die gespeicherte Variante `chulane-current@41f393530bb16ee9` kam über den BUILD-Button in den englischen Dialog. Standard 4 Sitze, angeboten 2–6. Die Startanfrage enthielt die Revision, Sitz 1 als Mensch, unbegrenzte Entscheidungszeit, Seed und freie Mulligans. [Startdialog](studio_runtime_audit_20261207/play-setup.jpg) |
| 2 Sitze, Seed 2123001 | PASS | 1/1 Partien bis zum Engine-Ende, 279/279 Antworten mit bestehendem deterministischen Testhelfer angenommen, davon 3 Mulligan- und 3 Zielentscheidungen. Sieger Sitz 2. Während PLAY war `hands_revealed=false`, am Ende `true`. |
| Wiedergabe und Nachspielbericht | PASS für ausgeführte Schritte | Nachspielbericht HTTP 200. „Replay at this moment“ öffnete die Wiedergabe, ein Schritt zurück änderte die Frame-Position 521 → 520. [Replay](studio_runtime_audit_20261207/play-replay.jpg) |
| 4 Sitze, Seed 2123004 | FAIL | 0/2 Partien abgeschlossen. In 2/2 Läufen `ENGINE_FAILURE` nach 1.130 Frames, Zug 33, Mensch-Sitz, Manazahlung. Identischer Diagnose-Hash `a66f98d5fd2714ba`. #2125 enthält Repro, Pin, SHA und Abnahmekriterium. Vier Lebenspunkte-Anzeigen waren bei 1440 × 900 im gemessenen laufenden Frame gleichzeitig sichtbar. [Partie](studio_runtime_audit_20261207/play-four-seats.jpg) |
| 5 und 6 Sitze | PASS für Start und Aufgabe | 2/2 Anfragen starteten die echte Engine, zeigten eine Human-Entscheidung und nahmen das Aufgeben an. Vollständige Partien in diesen Tischgrößen bleiben UNKNOWN. |
| Ungültige Eingaben | PASS | 4/4 absichtlich ungültige bzw. veraltete Antworten bei den zwei Erstpartien ergaben HTTP 422, ohne die aktuelle Wahl zu verbrauchen. 1/1 Startanfrage für 7 PLAY-Sitze und 2/2 ungültige Tempi ergaben HTTP 422. |
| PLAY-Regressionstests | PASS | 142/142 ausgewählte Tests bestanden, 9 externe Testfälle waren nicht Teil dieses Befehls. Dateien: `test_human_seat_play_1169.py`, `test_studio_play_concede_1829.py`, `test_play_animation_pipeline_1937.py`, `test_play_scale_theatre_1952.py`, mit `-m 'not external'`. |

Die Spielbeobachtungen stammen aus Studio und XMage auf der aktuellen Bridge und enthalten keine Qualifikationsaussage. Nicht vorkommende Entscheidungsklassen und die Owner-Abnahme bleiben UNKNOWN. Fortsetzung: SIMULATE mit derselben Revision, Live-Serie und gepaarte Kontrolle, Ergebnisse in Mission Control, Verlauf und Analyse verfolgen. Die Viererpartie ist als reproduzierbarer Fehler separat erfasst.

## SIMULATE · Laufzeitbelege am 7. Dezember

| Prüfpunkt | Verdikt | Tatsächlicher Beleg |
| --- | --- | --- |
| BUILD → Batch und Mission Control | PASS für den Lauf | 2 Sitze, Precon, Seeds `2123100–2123104`, Revision `chulane-current@41f393530bb16ee9`. Im Browser gestartet: 5/5 mit 0 Fehlern, 1/5 Siege, 95%-Wilson-Intervall 3,6–62,5 %. Mission Control zeigte den laufenden und nach Reload den abgeschlossenen Batch. [Laufend](studio_runtime_audit_20261207/simulate-running.jpg) |
| Gepaarte Analyse | PASS für den Lauf | Basis gegen `1 Forest → 1 Island` aus demselben Deckstand, zwei gemeinsame Seeds `2123200–2123201`, gleicher Precon-Tisch. 2/2 Paare ohne Ausfälle, beobachtete Differenz 0,0 pp, Budget beendet, kein eindeutiger Unterschied. Serie `paired-1796672495-1-0e67b3b3` in der Historie sichtbar. [Historie](studio_runtime_audit_20261207/simulate-paired.jpg) |
| Analysescope und Eingangskontrollen | PASS für ausgeführte Schritte | Die Chulane-Analyse führte 5 Simulationsspiele und 5 Menschpartien als getrennte Zähler vor der gepaarten Serie. Kein SIMULATE-Resultat wurde der Tierliste zugerechnet. 4/4 absichtlich ungültige Requests (0 Partien, 9 Sitze, entferntes `seed_step`, identische Revision) erhielten HTTP 422. |
| 7 Sitze | PASS für den Lauf | 1/1 Partien abgeschlossen, Seed `2123307`, 0 Fehler. 8-Sitze-Lauf separat gestartet; Endstatus folgt im letzten Checkpoint. |
| Falsche Fehlstarts | FAIL auf Basis, PASS im gezielten Fix-Test | 4 Worker-Dateien erzeugten zusätzlich 4 Fehlstart-Zeilen, obwohl die Serie 5/5 ergab. #2126, Fix #2127. In den realen Batch-Daten zeigte der korrigierte Viewer 0/4 Worker-Dateien als Partien. 34/34 gezielte Regressionstests bestanden. |
| Optionale Ergebnisnotizen | FAIL auf Basis, PASS im gezielten Fix-Test | 2 sichtbare `null`-Knoten auf der abgeschlossenen Serie. #2128, Fix #2130. Browser nach Korrektur: 0/2 unerwünschte Textknoten; bei tatsächlicher Serie ohne Draw-Hinweis 0 Notizen, bei synthetischen Legacy-Draw-Daten 2/2 Hinweise sichtbar. 35/35 gezielte Tests bestanden. |
| SIMULATE-Regressionstests | PASS | 331/331 ausgewählte Tests bestanden. Enthält Batch, 7/8-Sitze-Grenzen, Paarvergleich, Mission Control, Batch-Historie, Ergebnisdarstellung, Deck→Serie und Kartenauswertung. |

[SIMULATE auf Basis](studio_runtime_audit_20261207/simulate-before.jpg) · [Browser mit beiden Fix-Kandidaten auf denselben realen Daten](studio_runtime_audit_20261207/simulate-reviewed.jpg)

Alle Serien sind `SIMULATED_RESULT` auf der Bridge vor Qualifikation. Die Laufzeittests erlauben keine Aussage über reale Siegquoten oder Karteneffekte.

**Fortsetzung:** Lokale vollständige Matrix und PR-CI zu Ende prüfen. Beide Fixes sind gepusht und unabhängig geprüft. Der Pflicht-Check `security` des ersten PRs scheitert im CI-Tooling-Scope an `filelock 4.2.1`; Owner-Gate und Audit-Artefakt stehen in #2129. Merge erst nach grünen Pflicht-Gates auf neu geprüftem Head.

## Letzter Checkpoint und Übergabe

- BUILD: 16/16 Analyse-/Arbeitsansichten im Browser geöffnet, ohne unbehandelte Seitenfehler. Einige Ansichten zeigten beim Öffnen erst ihren Ladezustand, daher ist die Navigation belegt und die vollständige Funktionsabnahme je Einzelansicht offen. Der geladene BUILD-Bildschirm passte bei 390 CSS-Pixeln ohne Überlauf des Dokuments. [Schmaler BUILD-Bildschirm](studio_runtime_audit_20261207/build-narrow.jpg) · [Analyse](studio_runtime_audit_20261207/build-analysis.jpg)
- PLAY: Der dritte Lauf für Seed 2123004 erreichte ebenfalls 1.130 Frames und 469 menschliche Entscheidungen. Ein lokaler Diagnose-Hook bestätigte `decision_controller` / `XMAGE_ACTION_EXECUTION_FAILED`; keine rohen privaten Frames veröffentlicht. [Diagnose im Befund](https://github.com/moeendres-png/commander-playtest-lab/issues/2125#issuecomment-7494233352).
- SIMULATE: 1/1 Partien mit 7 Sitzen (Seed 2123307) und 1/1 mit 8 Sitzen (Seed 2123308) liefen bis zum Engine-Ende. Beide Batches meldeten 0 Fehler und `SIMULATED_RESULT`.
- Lokale vollständige Matrix auf Anwendungscode von `main` `9d732277fd94c845fe76b071e942453d7d5a401e`: vier mit `python -m tests.pytest_shards matrix --scope all` gewählte Slots, Packaging und Qualifikations-Infrastruktur. JUnit: 10.391/10.487 bestanden, 96 übersprungen, 0 Fehler. Manifestprüfung, Ruff und mypy bestanden. Die übersprungenen Tests erhalten kein PASS. Separat ausgeführte Live- und Browser-Läufe sind oben aufgeführt. Die Test-Temporärdaten lagen unter einem eigenen Pfad in `/dev/shm`, damit der Cloud-`.git`-Platzhalter keine Pilot-Audit-Ausgabe blockiert.
- Die Pflicht-Gates auf den exakten PR-Heads wurden mit den vorhandenen Workflows ausgeführt. Beide PRs sind konfliktfrei und vom Merge-Gate blockiert. Ein älterer Push-Lauf auf dem unveränderten Basis-SHA war grün; die aktuellen Audits haben Vorrang bei der Freigabe.

| Fix | Exakter geprüfter Head | Review | quality | infrastructure | security | Ausgang |
| --- | --- | --- | --- | --- | --- | --- |
| [#2127](https://github.com/moeendres-png/commander-playtest-lab/pull/2127) | `646efcd4492d64853af85ee613afc56245519fc8` | [PASS](https://github.com/moeendres-png/commander-playtest-lab/pull/2127#issuecomment-7494043047) | [PASS](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47903388597/job/146924394412) | [PASS](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47903395627/job/146921929080) | [FAIL](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47903388597/job/146922732409) | Offen, wartet auf #2129 |
| [#2130](https://github.com/moeendres-png/commander-playtest-lab/pull/2130) | `583be46d88cae817f7acd39c1a26d9730e91e449` | [PASS](https://github.com/moeendres-png/commander-playtest-lab/pull/2130#issuecomment-7494168969) | [PASS](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47904388472/job/146927534545) | [PASS](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47904396396/job/146925193243) | [FAIL](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47904388472/job/146926245674) | Offen, wartet auf #2129 |

**Fortsetzung**

1. #2129: Beide Audit-Artefakte melden 30 Advisory-Einträge für `filelock 4.2.1` im CI-Tooling. Produktlaufzeit-Scan ohne Treffer. Eine Korrektur berührt das unter `AGENTS.md` §10 geschützte Lockfile und braucht eine eigene Freigabe.
2. Nach Freigabe und Korrektur: Jeden Fix-Branch auf den dann aktuellen Zielstand bringen, Regressionschecks und Review des Deltas auf exaktem Head dokumentieren und alle Pflicht-Gates neu verifizieren. Erst danach kommt ein PR-Merge in Betracht.
3. #2125 enthält den reproduzierbaren PLAY-Fehler, #2124 die fehlende englische Standardoberfläche. Vollständige Windows-/Owner-Abnahme und alle nicht beobachteten Entscheidungsklassen bleiben UNKNOWN. Tracking #2123 bleibt offen.

## Nachtrag · Security-Fix und Merge der Studio-Funde

Der Owner gab die gezielte Lockfile-Korrektur in #2129 frei. `filelock` steht auf `4.3.0`. Die offiziellen SHA-256-Hashes für Wheel und Quellpaket stimmen, die Installation mit `--require-hashes` und `pip check` war erfolgreich und 40/40 lokale Lock- und Integritätstests bestanden. Der GitHub-Audit auf dem geprüften PR-Head meldete 0 Advisories für 110 CI-Tooling-Pakete und 15 Produktlaufzeit-Pakete. Der PR-Head bestand zusätzlich Windows-Runtime, Meta Qualification und PB-03-Runtime. [Freigabe und Audit](https://github.com/moeendres-png/commander-playtest-lab/issues/2129#issuecomment-7498305731)

| Befund | Exakter geprüfter PR-Head | Review | Pflicht-Gates | Merge-Commit |
| --- | --- | --- | --- | --- |
| CI-Tooling-Lock | `32b4e8d1cc281534000e565cb3b3b40079a8e44e` | [PASS](https://github.com/moeendres-png/commander-playtest-lab/pull/2131#issuecomment-7497449640) | `quality`, `security`, `infrastructure` PASS | [`77df2e8dd`](https://github.com/moeendres-png/commander-playtest-lab/pull/2131) |
| SIMULATE-Worker-Logs | `ceaa5eb6b92bf56c11e0fcbdf145962158db2c92` | [PASS](https://github.com/moeendres-png/commander-playtest-lab/pull/2127#issuecomment-7498029606) | `quality`, `security`, `infrastructure` PASS | [`5b183c9af`](https://github.com/moeendres-png/commander-playtest-lab/pull/2127) |
| SIMULATE-Ergebnisnotizen | `0fca95c216d7c1cc623e762f98dcf04314504f5a` | [PASS](https://github.com/moeendres-png/commander-playtest-lab/pull/2130#issuecomment-7498029979) | `quality`, `security`, `infrastructure` PASS | [`01e210d7e`](https://github.com/moeendres-png/commander-playtest-lab/pull/2130) |

Beide Studio-PRs bestanden zusätzlich Windows-Runtime und Human Seat Real Engine. Die Aktualisierung auf den Stand mit dem Lockfile-Fix ließ die geprüften Studio-Änderungen unverändert. Die zweite Studio-Zusammenführung wurde vor dem Merge mit dem bereits gemergten ersten Fix geprüft. Der `main`-Commit `01e210d7e4f0eaf1de2808e1e4342c901592567d` hat den erwarteten Tree `bd72e1f4f80a7949c8ea7af1ca7821cf32e5e877`. Auf genau diesem Commit bestanden 109/109 lokale Regressionstests, Lock- und Repository-Tree-Prüfung sowie die JavaScript-Syntaxprüfung. [CI auf `main`](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47935142679) · [Infrastruktur auf `main`](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47935142817)

Die Befunde zu Worker-Logs, Ergebnisnotizen und CI-Tooling sind abgeschlossen. Für die nächste Tranche bleiben die englische Standardoberfläche, der reproduzierbare Viererpartie-Abbruch und die oben als offen gekennzeichneten Abnahmepunkte. [#2123](https://github.com/moeendres-png/commander-playtest-lab/issues/2123) · [#2124](https://github.com/moeendres-png/commander-playtest-lab/issues/2124) · [#2125](https://github.com/moeendres-png/commander-playtest-lab/issues/2125)

### CI auf dem gemergten `main`

Auf `01e210d7e4f0eaf1de2808e1e4342c901592567d` waren alle 18 gemeldeten Checks erfolgreich. Die heruntergeladenen JUnit-Artefakte der vier allgemeinen Testsuite-Teile, beider Packaging-Jobs und des Qualifikations-Infrastrukturjobs enthalten zusammen 10.489 Fälle. Davon bestanden 10.377, 112 wurden übersprungen, 0 schlugen fehl. [Testsuite und Packaging](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47935142679#artifacts) · [Qualifikations-Infrastruktur](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47935142817#artifacts)

Windows-Runtime, Human Seat Real Engine, Release-Build, Recovery und Exact-Main-Admission waren auf demselben Commit erfolgreich. [Windows](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47935142720/job/147033676534) · [Human Seat](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47935142842/job/147033676841) · [Release-Build](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47935142704/job/147033674486) · [Recovery](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47935142660/job/147033673783) · [Exact-Main-Admission](https://github.com/moeendres-png/commander-playtest-lab/actions/runs/47935142817/job/147035209230)

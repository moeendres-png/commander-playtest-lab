# Reihenfolge, Abhängigkeiten, Checkpoints (57 Sitzungen)

Quelle: `v2-freeze-2026-12-12/freeze/01-session-plan-57.json` (57 = Preflight
24 + Pilot 33; TAM-Pilot 15, Chulane-Pilot 18; je Familie 19). Maschinelle
Queue: `dispatch-queue-57.json` (Seq 1–57). Diese Datei enthält keine Karten,
keinen Seed, keine Pakete, keine Scores.

## Wellen

| Welle | Inhalt | Sitzungen | Davon Owner (B+C) | Voraussetzung |
|---|---|---:|---:|---|
| 1 | Preflight Hauptlauf: cards/mechanics/pairs, beide Decks, Slots A/B/C | 18 | 12 | Draw-Guard frei, Freeze unverändert |
| 2 | Preflight G_hol (separat blind), beide Decks, A/B/C | 6 | 4 | Hauptlauf desselben Slots/Decks gesperrt + gehasht |
| — | Preflight-Auswertung | 0 | 0 | Nur bei Pass (alle Kriterien außer offen geführten Kappen) weiter; sonst Pilot-Stichprobe unverbraucht, Stopp |
| 3 | Pilot Hauptlauf: TAM cards/mechanics/pairs, Chulane + edges, A/B/C | 21 | 14 | Preflight-Pass, Freeze unverändert |
| 4 | Pilot G_hol, beide Decks, A/B/C | 6 | 4 | Pilot-Hauptlauf desselben Slots/Decks gesperrt + gehasht |
| 5 | Pilot Retest, beide Decks, A/B/C | 6 | 4 | ≥ 24 h nach Ende von Hauptlauf **und** G_hol beider Decks desselben Slots; frischer Kontext, neue Reihenfolge |
| | **Gesamt** | **57** | **38** | A = 19 ohne Owner |

## Abhängigkeiten (hart, keine Ausnahmen)

1. **G_hol erst nach Hauptlauf-Sperre.** Je Slot/Deck/Stage: cards,
   mechanics, pairs (Chulane-Pilot zusätzlich edges) müssen zurück, validiert,
   als Rohdateien gesperrt und gehasht sein, bevor das G_hol-Paket desselben
   Slots/Decks dispatcht wird. Die G_hol-Sitzung sieht keine Hauptlauf-
   Antworten, keine Teilwerte, keine Formel, kein Feedback.
2. **Retest ≥ 24 h.** Frühester Retest-Start je Slot = max(Ende Hauptlauf,
   Ende G_hol über **beide** Decks desselben Slots) + 24 h, gemessen an den
   echten `ended_utc`/`started_utc` der Provenienzen, nicht an Datei-mtimes.
   Der Validator prüft das gegen die übergebene Sperrzeit.
3. **Stage-Trennung.** Pilot (Wellen 3–5) erst nach Preflight-Auswertung mit
   Pass und unverändertem Freeze. Preflight-Fail ⇒ keine Pilot-Ziehung,
   Pilot-Stichprobe bleibt unverbraucht.
4. **Ein Paket je Sitzung, Dispatch einzeln, nie gebündelt.** Nie Schlüssel,
   Seed, Registry, Plan, Auditbericht oder eine zweite Sitzung in denselben
   Chat/Subagenten. Ein Chat ist nach seiner Rückgabe verbraucht.
5. **Innerhalb einer Welle** dürfen Slots/Familien parallel laufen; Owner
   ist für B/C der serielle Engpass. Innerhalb eines Slots ist die
   Queue-Reihenfolge (Deck, dann cards → mechanics → pairs → edges) die
   Vorgabe; ein Slot bekommt die nächste Sitzung erst nach Checkpoint der
   vorherigen (s. u.).
6. **Isolation-STOPP.** Meldet eine Sitzung Vor-Exposition
   (`isolation_breach: true`, leere Rows), zählt sie als Leakage-Fall gegen
   die Gates. Kein Ersatz-Dispatch mit denselben Karten an denselben Slot,
   keine Reparatur, keine stille Wiederholung.

## Checkpoint nach jeder Sitzung (Pflicht, vor nächstem Dispatch desselben Slots)

1. Roh-Rückgabe unverändert als Datei sichern (nie überschreiben/reparieren);
   mechanisches Einwickeln in die Envelope nur nach
   `../03-empfang-validierung/empfang-validierung.md`, mit Hash beider Stände.
2. SHA-256 der Rohdatei bilden und in die Ledger-Zeile eintragen
   (`raw_return_sha256`, `returned_utc` = echte Empfangszeit UTC).
3. Strikten Validator laufen lassen; Ergebnis (`PASS`/`REJECT` + Gründe) in
   `validator_result` eintragen. REJECT wird nicht repariert — Verfahren
   nach Empfangsdokument.
4. Hauptlauf-Sperren: sobald alle Hauptlauf-Sitzungen eines Slots/Decks/
   Stage validiert zurück sind, Sperrzeit `lock_utc` + Hashes in den
   betroffenen Ledger-Zeilen festhalten; erst dann ist G_hol dispatchbar.
5. `checkpoint_id` vergeben (z. B. `CP-<seq>-<UTC-Kurzform>`) und Ledger
   sichern. Damit geht bei Quota-/Sitzungsabbruch kein Zwischenstand verloren
   und der Fortschritt ist jederzeit aus dem Ledger ablesbar (57 Zeilen).

## Kalender-Minimum (ehrlich)

Wellen 1–2 (Preflight) sind an einem Tag machbar, wenn Owner 16 externe
Sitzungen nacheinander sendet. Wellen 3–4 (Pilot-Hauptlauf + G_hol) ebenso
an einem Tag (18 externe Sitzungen). Welle 5 (Retest, 4 externe Sitzungen)
frühestens am Folgetag, ≥ 24 h nach dem spätesten Hauptlauf-/G_hol-Ende
desselben Slots. Slot A (Claude) läuft parallel dazu ohne Owner.

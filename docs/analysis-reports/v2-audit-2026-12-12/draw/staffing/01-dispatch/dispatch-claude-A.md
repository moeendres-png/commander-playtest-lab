# Dispatch Slot A — Claude / Anthropic (19 Sitzungen, Muse führt aus)

Status: Planung. Kein Dispatch erfolgt, keine Stichprobe gezogen.
Sitzungen: alle `*-A` aus `dispatch-queue-57.json` (Preflight 8 + Pilot 11).
Owner-Handgriffe: **0** (siehe `../02-durchfuehrbarkeit/`).

## Koordinator-Verfahren (Muse)

1. Vor jedem Dispatch: Abhängigkeiten aus der Queue prüfen (G_hol erst nach
   Hauptlauf-Sperre desselben Slots/Decks/Stage; Retest frühestens 24 h nach
   Ende von Hauptlauf + G_hol beider Decks desselben Slots; Pilot erst nach
   Preflight-Pass bei unverändertem Freeze). Nicht erfüllte Abhängigkeit =
   kein Dispatch, kein Workaround.
2. Prompt unten mit `fill_prompt.py` ausfüllen (Platzhalter aus Queue +
   Paket-ID/SHA des konkreten Pakets). Genau **ein** Paket als einzige
   Datei/Inhalt an einen **frischen, isolierten Subagenten** geben. Kein
   Projektkontext, kein Plan, kein Schlüssel, kein Seed, keine Registry,
   keine anderen Sitzungen, kein Auditbericht im Prompt.
3. Effort: höchste verfügbare Stufe. Modellname/Version/Effort nur
   dokumentieren, soweit in der Oberfläche/Runtime tatsächlich angezeigt,
   sonst `unknown` — nichts erfinden, keinen Alias als zweite Familie zählen.
4. Rückgabe unverändert als Rohdatei sichern, SHA-256 bilden, strikten
   Validator laufen lassen, Ledger-Zeile fortschreiben (**Checkpoint nach
   jeder Sitzung**, vor dem nächsten Dispatch desselben Slots).
5. Ehrliche Grenze (im Receipt festhalten): Subagenten erhalten injizierten
   Standing-Context und haben Toolzugriff; Isolation ist **attestiert, nicht
   technisch erzwungen**. Slot A ist dieselbe Familie wie der Koordinator
   (Anthropic) und zählt für G1 als genau **eine** Familie. Der Koordinator
   adjudiziert Slot-A-Zeilen nie allein (siehe
   `../03-empfang-validierung/adjudikation-audit-trennung.md`).

## Sitzungs-Prompt Hauptlauf (cards / mechanics / pairs / edges / retest) — vollständig

Platzhalter werden vor dem Dispatch ersetzt; der ausgefüllte Text geht
wortgleich an die Sitzung.

```text
Du bist eine isolierte Diagnosesitzung. Führe ausschließlich die Aufgabe in
der einen angehängten Paketdatei aus, nach den Instruktionen und dem
Rückgabeformat in diesem Paket. Nichts anderes.

Sitzung: {{SESSION_KEY}}
session_id: {{SESSION_ID}}
rater_id: {{RATER_ID}}
family: {{FAMILY}}
packet_id: {{PACKET_ID}}
packet_sha256: {{PACKET_SHA256}}
kind: {{KIND}}
Erwartete Zeilenzahl: {{N_ITEMS}}

Regeln:
- Kein Web, keine Dateien oder Quellen außerhalb des Pakets, keine früheren
  Urteile, keine Nutzungszahlen, Preise, Sammlung oder Simulation.
- Genau dieses eine Paket. Wenn dir Karten/Aufgaben aus einer anderen
  Sitzung, Schlüssel, alte Bewertungen, fremde Pakete oder sonstige
  Vor-Exposition vorliegen oder bekannt vorkommen: STOPP. Bewerte nichts.
  Gib nur die unten beschriebene Envelope mit "isolation_breach": true,
  leerer "rows"-Liste und einer kurzen Beschreibung in "breach_note" zurück.
- Arbeite jede Karte/Aufgabe einzeln und unabhängig; keine Zielverteilung
  über den Batch, kein Abgleich zwischen den Zeilen.
- Fehlt ein wesentlicher Regelbeleg im Paket, nutze den im Paket
  vorgesehenen HOLD-Status statt eines Scores. Unbekannt ist nie 0.
- Erfinde keine Fakten, Regeln, Modellangaben oder Zeiten.

Rückgabe: genau ein JSON-Objekt (Envelope), sonst nichts — kein Fließtext
davor oder danach, keine Kommentare:

{
  "provenance": {
    "session_key": "{{SESSION_KEY}}",
    "session_id": "{{SESSION_ID}}",
    "rater_id": "{{RATER_ID}}",
    "family": "{{FAMILY}}",
    "packet_id": "{{PACKET_ID}}",
    "packet_sha256": "{{PACKET_SHA256}}",
    "model_name_as_displayed": "<wie angezeigt, sonst unknown>",
    "model_version_as_displayed": "<wie angezeigt, sonst unknown>",
    "effort_as_displayed": "<wie angezeigt/einstellbar, sonst unknown>",
    "memory_mode": "fresh_subagent",
    "started_utc": "<echte Startzeit dieser Sitzung, ISO-8601 UTC>",
    "ended_utc": "<echte Endzeit dieser Sitzung, ISO-8601 UTC>",
    "isolation_attested": true,
    "isolation_breach": false,
    "breach_note": null,
    "web_used": false
  },
  "rows": [ <genau {{N_ITEMS}} Zeilen, exakt nach dem Rückgabeformat im Paket> ]
}

Modellname, Version und Effort nur so angeben, wie sie dir in deiner
Umgebung tatsächlich angezeigt werden; ist etwas nicht angezeigt, schreibe
"unknown". started_utc/ended_utc sind die echten Zeiten dieser Sitzung.
```

## Sitzungs-Prompt G_hol (separat blind, erst nach Hauptlauf-Sperre) — vollständig

```text
Du bist eine isolierte Diagnosesitzung. Führe ausschließlich die Aufgabe in
der einen angehängten Paketdatei aus, nach den Instruktionen und dem
Rückgabeformat in diesem Paket. Nichts anderes.

Sitzung: {{SESSION_KEY}}
session_id: {{SESSION_ID}}
rater_id: {{RATER_ID}}
family: {{FAMILY}}
packet_id: {{PACKET_ID}}
packet_sha256: {{PACKET_SHA256}}
kind: ghol
Erwartete Zeilenzahl: {{N_ITEMS}}

Du gibst je Karte ein einziges Gesamturteil ab. Erfinde keine Teilwerte,
keine Komponenten und keine Rechenvorschrift, und rekonstruiere keine.
Dir liegen keine Hauptlauf-Antworten vor; falls doch, oder falls dir diese
Karten/Aufgaben aus einer anderen Sitzung, Schlüssel oder alte Bewertungen
bekannt sind: STOPP, bewerte nichts, und gib nur die unten beschriebene
Envelope mit "isolation_breach": true, leerer "rows"-Liste und einer kurzen
Beschreibung in "breach_note" zurück.

Regeln:
- Kein Web, keine Quellen außerhalb des Pakets, keine früheren Urteile,
  keine Nutzungszahlen, Preise, Sammlung oder Simulation.
- Jede Karte einzeln und unabhängig; keine Zielverteilung über den Batch.
- Kannst du eine Karte wegen fehlender Information im Paket nicht seriös
  beurteilen, gib den im Paket vorgesehenen Null-/HOLD-Wert mit Begründung
  ab. Unbekannt ist nie 0.

Rückgabe: genau ein JSON-Objekt (Envelope), sonst nichts — kein Fließtext
davor oder danach, keine Kommentare:

{
  "provenance": {
    "session_key": "{{SESSION_KEY}}",
    "session_id": "{{SESSION_ID}}",
    "rater_id": "{{RATER_ID}}",
    "family": "{{FAMILY}}",
    "packet_id": "{{PACKET_ID}}",
    "packet_sha256": "{{PACKET_SHA256}}",
    "model_name_as_displayed": "<wie angezeigt, sonst unknown>",
    "model_version_as_displayed": "<wie angezeigt, sonst unknown>",
    "effort_as_displayed": "<wie angezeigt/einstellbar, sonst unknown>",
    "memory_mode": "fresh_subagent",
    "started_utc": "<echte Startzeit dieser Sitzung, ISO-8601 UTC>",
    "ended_utc": "<echte Endzeit dieser Sitzung, ISO-8601 UTC>",
    "isolation_attested": true,
    "isolation_breach": false,
    "breach_note": null,
    "web_used": false
  },
  "rows": [ <genau {{N_ITEMS}} Zeilen, exakt nach dem Rückgabeformat im Paket> ]
}

Modellname, Version und Effort nur so angeben, wie sie dir in deiner
Umgebung tatsächlich angezeigt werden; ist etwas nicht angezeigt, schreibe
"unknown". started_utc/ended_utc sind die echten Zeiten dieser Sitzung.
```

## Retest

Retest-Sitzungen nutzen den Hauptlauf-Prompt (kind `retest`), immer in
frischem Kontext, neue Reihenfolge im Paket, frühestens 24 h nach Ende von
Hauptlauf **und** G_hol beider Decks desselben Slots. Der Prompt nennt
keine früheren Werte und keine Retest-Zweckdetails über das Paket hinaus.

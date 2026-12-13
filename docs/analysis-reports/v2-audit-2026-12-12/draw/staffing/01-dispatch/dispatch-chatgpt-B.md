# Dispatch Slot B — ChatGPT / OpenAI (19 Sitzungen, nur über Owner)

Status: Planung. Kein Dispatch erfolgt, keine Stichprobe gezogen.
Sitzungen: alle `*-B` aus `dispatch-queue-57.json` (Preflight 8 + Pilot 11).
**Muse kann ChatGPT-Sitzungen nicht selbst starten.** Jede Sitzung wird
einzeln von Owner in einem frischen, temporären Chat (Memory aus) gesendet:
genau 1 ausgefüllter Prompt + genau 1 Paketdatei, Rückgabe genau 1 Datei
(Envelope-JSON). Handgriff-Zählung: `../02-durchfuehrbarkeit/`.

## Ablauf je Sitzung (Owner, minimal)

1. Muse liefert vorab je Sitzung: ausgefüllten Prompt-Text (kopierfertig)
   und genau eine Paketdatei, in Queue-Reihenfolge, nie gebündelt.
2. Owner öffnet einen **frischen temporären Chat** (Memory aus, falls die
   Oberfläche das anbietet; Einstellung wird in `memory_mode` attestiert),
   wählt das vorgesehene Modell/Effort, falls einstellbar, fügt den Prompt
   ein, hängt die eine Paketdatei an und sendet. Kein zweites Paket, kein
   Schlüssel, kein Seed, keine Registry, kein Plan, kein Auditbericht,
   keine Folgefragen im selben Chat.
3. Rückgabe (genau ein JSON-Objekt) als eine Datei an Muse zurückgeben
   (Upload oder Einfügen im Chat). Danach ist der Chat für dieses Verfahren
   verbraucht — nie für eine weitere Sitzung wiederverwenden.
4. Muse sichert die Rohdatei unverändert, bildet SHA-256, lässt den
   strikten Validator laufen und schreibt die Ledger-Zeile fort
   (**Checkpoint nach jeder Sitzung**, bevor die nächste Sitzung desselben
   Slots vorbereitet wird).

Abhängigkeiten (Koordinator prüft vor Übergabe an Owner): G_hol erst nach
Hauptlauf-Sperre desselben Slots/Decks/Stage; Retest frühestens 24 h nach
Ende von Hauptlauf + G_hol beider Decks desselben Slots; Pilot erst nach
Preflight-Pass bei unverändertem Freeze.

Ohne Temporary-Chat-/Memory-aus-Attest zählt diese Familie für G1 nicht und
die Klassifikations-Kappe fällt entsprechend zurück. Modellname/Version/
Effort nur wie in der Oberfläche angezeigt, sonst `unknown`; ein Alias
zählt nie als zweite Familie.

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
    "memory_mode": "<temporary_chat, memory_off oder unknown — wie in der Oberfläche eingestellt>",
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
    "memory_mode": "<temporary_chat, memory_off oder unknown — wie in der Oberfläche eingestellt>",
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

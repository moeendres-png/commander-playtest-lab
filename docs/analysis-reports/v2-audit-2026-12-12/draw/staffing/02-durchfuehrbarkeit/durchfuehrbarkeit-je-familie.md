# Durchführbarkeit je Familie — ehrlich, mit Handgriff-Zählung

Stand: Planung, kein Dispatch, keine Stichprobe gezogen, keine Scores.
Besetzung: A = Claude/Anthropic, B = ChatGPT/OpenAI, C = Gemini/Google,
je 19/57 Sitzungen (Preflight 8 + Pilot 11; TAM-Pilot 5, Chulane-Pilot 6).

## Slot A — Claude (Anthropic): hier isoliert ausführbar, 0 Owner-Handgriffe

- Muse dispatcht jede der 19 Sitzungen als frischen, isolierten Subagenten
  mit genau einem Paket und dem ausgefüllten Prompt
  (`../01-dispatch/dispatch-claude-A.md`), empfängt, validiert, hasht und
  checkpointet selbst.
- **Grenzen (nicht wegdiskutierbar):** Subagenten erhalten injizierten
  Standing-Context und haben Toolzugriff — Isolation ist attestiert, nicht
  technisch erzwungen. Koordinator und Slot A sind dieselbe Familie
  (Anthropic); Slot A zählt für G1 als genau eine Familie, ein Alias nie als
  zweite. Modellname/Version/Effort nur wie angezeigt, sonst `unknown`;
  ob sich die konkrete Modellidentität je Sitzung nachweisen lässt, hängt
  von der Runtime-Anzeige ab und wird nicht erfunden.
- Konsequenz: Der Koordinator adjudiziert Slot-A-Zeilen nie allein; Audit
  und Zweitprüfung brauchen andere Familien (siehe
  `../03-empfang-validierung/adjudikation-audit-trennung.md`).

## Slots B + C — ChatGPT (OpenAI) und Gemini (Google): nur über Owner

- **Muse kann ChatGPT- oder Gemini-Sitzungen nicht selbst starten.** Es gibt
  in dieser Umgebung keinen beauftragten API-/Konto-Zugang zu OpenAI oder
  Google für Rater-Sitzungen, und ein Browser-Login in Owner' Konten ist
  weder beauftragt noch mit der Isolations-Attestierung (Temporary Chat /
  Memory aus, Modellanzeige) sauber vereinbar. Das wird hier nicht als
  Umgehung vorgeschlagen.
- Jede der 19 + 19 = **38 Sitzungen** muss Owner einzeln senden. Muse
  bereitet alles kopierfertig vor (ausgefüllter Prompt + genau 1 Paketdatei
  je Sitzung, in Queue-Reihenfolge) und übernimmt Empfang, Validierung,
  Hashes, Ledger und Checkpoints vollständig.

### Minimale Handgriffe je externer Sitzung

| # | Handgriff Owner | Anmerkung |
|---|---|---|
| 1 | Frischen temporären Chat öffnen (Memory aus), Modell/Effort wählen, falls einstellbar | Einstellung wird in der Provenienz attestiert |
| 2 | Ausgefüllten Prompt einfügen (1 Kopiervorgang, Text von Muse) | Kein eigener Text nötig |
| 3 | Genau 1 Paketdatei anhängen | Nie ein zweites Paket |
| 4 | Senden, Antwort abwarten | Keine Folgefragen im selben Chat |
| 5 | Rückgabe als 1 Datei an Muse zurückgeben (Upload oder Einfügen) | Genau ein JSON-Objekt (Envelope) |

Das sind **5 Handgriffe je Sitzung, davon 2 Übertragungen** (1× Prompt+Datei
hinaus, 1× Rückgabe zurück). Gesamt:

| Stufe | Externe Sitzungen (B+C) | Handgriffe (×5) | Übertragungen (×2) |
|---|---:|---:|---:|
| Preflight (Wellen 1–2) | 16 | 80 | 32 |
| Pilot Hauptlauf + G_hol (Wellen 3–4), nur nach Preflight-Pass | 18 | 90 | 36 |
| Pilot Retest (Welle 5), ≥ 24 h später | 4 | 20 | 8 |
| **Gesamt** | **38** | **190** | **76** |

Zusätzlich, **nicht** in den 38 enthalten und ehrlich benannt:
Adjudikations-/Audit-Sitzungen mit externen Familien (nur für markierte
Zeilen, gebündelt je Deck/Familie; Anzahl steht erst nach den Rückgaben
fest — siehe Adjudikations-Dokument). Wer nur die 57 Rater-Sitzungen zählt,
unterschätzt Owner' Gesamtaufwand um diese Sitzungen.

Zeitlich ist Owner der serielle Engpass für B/C; Slot A läuft parallel.
Kalender-Minimum: Preflight 1 Tag, Pilot-Hauptlauf/G_hol 1 Tag, Retest
frühestens Folgetag (24-h-Regel).

## Wenn Owner die 38 Sitzungen nicht senden will/kann

Dann ist die modellübergreifende Besetzung **nicht** durch Muse allein
herstellbar. Die Alternativen stehen als Owner-Option A/B in
`owner-option-A-B.md`. Wichtigste Grenze vorweg: Ein rein einfamiliger Lauf
(alles Claude/Muse, 0 Handgriffe) erfüllt G1 (≥ 2 nachweisbare Familien)
per Konstruktion nicht, senkt die Klassifikations-Kappe entsprechend und
**verbraucht trotzdem die Pilot-Stichprobe**. Er darf deshalb nicht ohne
ausdrücklichen Owner-Entscheid als Ersatz gefahren werden — und die frühere
Ansage „Muse ratet alle Karten" ist durch die jetzt bevorzugte
modellübergreifende Besetzung ersetzt, nicht still weiter gültig.

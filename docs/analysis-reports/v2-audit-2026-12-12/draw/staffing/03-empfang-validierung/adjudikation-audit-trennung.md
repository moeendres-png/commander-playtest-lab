# Adjudikation und Audit — Trennung von den Ratern

Grundsatz: **Keine Familie auditiert oder adjudiziert ihre eigenen Antworten
allein.** Koordinator ist Anthropic-nah (Muse); Slot A ist Anthropic. Alle
Regeln unten gelten zusätzlich zu Freeze
`03-staffing-cross-model.md`; bei Widerspruch gilt die strengere Regel.

## Audit (zusätzlich zu den 57 Rater-Sitzungen, nicht darin enthalten)

- **Phase A (vor Ziehung):** Frische Audit-Sitzung prüft Freeze,
  Tasks-Attestierung, Anker-Kriterien, Registry-Hashes. Diese Sitzung ratet
  danach **nicht** — auch nicht in der anderen Stage, auch nicht als
  Ersatz. Da alle drei Familien raten, ist Familien-Gleichheit mit einem
  Slot nur unter Memory-aus-/Fresh-Session-Attest zulässig; der Schlüssel
  erreicht nie eine Rater-Sitzung.
- **Phase B (nach Sperre):** Ziehung/Provenienz/Gate-Arithmetik/Semantik-
  Stichproben. Audit-Sitzung ≠ jede Rater-Sitzung; Rohoutputs sind vorher
  gesperrt und gehasht; Audit ändert keine Rohwerte, sondern meldet Befunde.
- Audit-Sitzungen mit externen Familien (B/C) sind zusätzliche
  Owner-Sendungen außerhalb der 38 Rater-Sitzungen und werden im Ledger
  als eigene Zeilen **unterhalb** der 57 geführt (Seq `AUDIT-A/B`), damit
  die 57er-Zählung nicht verwässert wird.

## Adjudikation (semantische Prüfung markierter Zeilen)

- **Stufe 1:** blind zu Komponenten/H/Rater-Identität — nur Karte, Claim,
  Beleg und die zu prüfende Aussage. **Stufe 2:** Materialität (ändert der
  Befund Gate/Klassifikation?).
- Der Adjudikator hat diese Stage/dieses Deck **nicht** geratet; seine
  Familie ist ≠ Rater-Familie der Zeile (wo möglich — bei 3 Familien ist
  das immer möglich). Zweitprüfer-Familie ≠ Erst-Adjudikator-Familie.
- **Pflicht-Zweitprüfung** bei FAIL/AMBIGUOUS/Shared-Error und bei
  H ≥ 85 / H ≤ 20.
- **Koordinator (Anthropic-nah) adjudiziert keine Slot-A-Zeilen allein**;
  Slot-A-Zeilen gehen an B- oder C-Familie, mit Zweitprüfer der jeweils
  anderen externen Familie oder — nur als Zweitprüfer, nie allein — A-fremd
  dokumentiert.

### Besetzungs-Matrix (Erst-Adjudikator / Zweitprüfer)

| Zeilen von Slot | Erst-Adjudikator | Zweitprüfer (Pflichtfälle) |
|---|---|---|
| A (Claude/Anthropic) | B oder C | die andere externe Familie |
| B (ChatGPT/OpenAI) | C oder A (frische Sitzung) | die verbleibende Familie ≠ Erst |
| C (Gemini/Google) | B oder A (frische Sitzung) | die verbleibende Familie ≠ Erst |

- Adjudikations-Sitzungen sind frische, isolierte Sitzungen mit genau einem
  Adjudikations-Paket (nur markierte Zeilen, blind nach Stufe 1); sie sehen
  keine Schlüssel, keine anderen Rater-Werte, keine Gate-Zwischenstände.
  Externe Adjudikation (B/C) läuft über Owner wie Rater-Sitzungen
  (1 Prompt + 1 Datei hinaus, 1 Datei zurück) und wird gebündelt je
  Deck/Familie dispatcht, um Sendungen zu minimieren; die Anzahl steht erst
  nach den Rückgaben fest und wird ehrlich als Zusatzaufwand berichtet,
  nicht in den 38 versteckt.
- Adjudikation ändert keine Rohoutputs. Ergebnis je Zeile:
  `CONFIRMED | ERROR_CONFIRMED | AMBIGUOUS` plus Materialität; Korrekturen
  fließen nur als dokumentierte Gate-Eingabe ein, nie als überschriebener
  Rater-Wert.
- Human-Holdout entfällt; G12 bleibt `NOT_ESTABLISHED`, kein Ersatz durch
  Adjudikation oder Audit.

# Owner-Option A/B — Besetzung des diagnostischen Piloten

Kontext (akzeptiert): pilot-frisch, rater-blind, diagnostischer Pilot ohne
Human-Holdout, **keine Produktion, keine Kalibrierung**. G12 bleibt
`NOT_ESTABLISHED`. Diese Option entscheidet nur, wer die 57 Sitzungen fährt;
sie zieht keine Stichprobe und erzeugt keine Scores.

## Option A — Modellübergreifend wie geplant (Empfehlung)

A = Claude/Anthropic (19, Muse führt aus, 0 Handgriffe),
B = ChatGPT/OpenAI (19) und C = Gemini/Google (19), je einzeln von Owner
gesendet: **38 Sitzungen, 5 Handgriffe je Sitzung, 1 Datei + Prompt hinaus,
1 Datei zurück** (Zählung in `durchfuehrbarkeit-je-familie.md`).

- Je Deck 3 unabhängige Familien; G1 (≥ 2 nachweisbare Familien) ist ohne
  Schwellen-Senkung erfüllbar, sofern jede externe Sitzung Temporary-Chat/
  Memory-aus und Modellanzeige attestiert.
- Feste Slots über beide Decks: keine Familien×Deck-Konfundierung, Retest-
  und Slot-Vergleiche sauber.
- Kosten: Owner' 38 Sendungen (16 Preflight; 22 Pilot nur nach
  Preflight-Pass, davon 4 Retest frühestens am Folgetag) plus noch nicht
  bezifferbare externe Adjudikations-/Audit-Sitzungen für markierte Zeilen.

## Option B — Ohne Owner-Sendungen (nur mit ausdrücklichem Owner-Entscheid)

**B1, gespiegelt zweifamilig** (Freeze-Fallback, falls nur Gemini fehlt):
TAM A=Claude, B=ChatGPT, C=Claude; Chulane A=ChatGPT, B=Claude, C=ChatGPT.
Weiterhin 57 Sitzungen und 2 Familien je Deck (G1 erfüllbar), aber
ChatGPT 29 / Claude 28 — Owner sendet immer noch **29 Sitzungen** (spart 9
gegenüber A) und verliert die Google-Familie; Slot-Familie wechselt je Deck.
Nur vor Stage-1-Dispatch und nur mit neuem Besetzungs-Hash im Receipt.

**B2, diagnostisch einfamilig** (alles Claude/Muse, 0 Handgriffe):
Die frühere Ansage „Muse ratet alle Karten". Ehrliche Folgen:

- G1 ist per Konstruktion **nicht** erfüllbar (1 Familie); die
  Klassifikations-Kappe fällt entsprechend zurück, Familien-Evidenz und
  familienübergreifende Reliabilität sind nicht messbar.
- Isolation bleibt attestiert statt erzwungen (Standing-Context,
  Toolzugriff, Koordinator = Rater-Familie); Adjudikation/Audit können
  nicht familiengetrennt besetzt werden.
- **Die Pilot-Stichprobe wird trotzdem verbraucht.** Ein späterer
  modellübergreifender Lauf bräuchte eine neue Ziehung und verlöre die
  Vergleichbarkeit zu diesem Lauf.
- Deshalb: B2 **nicht** ohne ausdrücklichen Owner-Entscheid fahren und
  nicht als gleichwertigen Ersatz für A darstellen. Zulässig wäre B2 nur
  als bewusst gedeckelte Intra-Familien-Diagnostik (Verfahrens-/Format-/
  Retest-Diagnostik innerhalb einer Familie), mit entsprechend beschrifteten
  Claims.

## Empfehlung

**Option A.** Sie ist die einzige Besetzung, die den Zweck des Piloten
(familienübergreifende Reliabilitäts-Diagnostik unter den Kappen) ohne
Schwellen-Senkung erfüllt, und Owner' Aufwand ist durch kopierfertige
Prompts und 1-Datei-Rückgaben auf das Minimum reduziert (Preflight zuerst:
16 Sendungen; der Pilot-Anteil fällt nur nach Preflight-Pass an). Ist der
Aufwand aktuell zu hoch, ist **Verschieben** ehrlicher als B2, weil B2 die
Stichprobe für einen schwächeren Claim verbraucht. B1 ist der Rückfall,
falls Gemini konkret nicht verfügbar ist, nicht falls Aufwand gespart
werden soll.

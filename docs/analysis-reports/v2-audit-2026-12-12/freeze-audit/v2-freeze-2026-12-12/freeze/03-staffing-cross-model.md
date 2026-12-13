# Modellübergreifende Besetzung — 57 Sitzungen, keine Stichprobe verbraucht

Status: **Planung only.** Kein Rater kontaktiert, kein Paket gebaut, keine
Karte gezogen. Die Besetzung ändert nur, *wer* eine künftige Sitzung fährt —
sie berührt weder Pool noch Seed noch Stichprobe.

## Primärbesetzung (feste Slots, beide Decks)

| Slot | Familie | Modell-Familie | Sitzungen |
|---|---|---|---:|
| A | Anthropic | Claude | 19 |
| B | OpenAI | ChatGPT | 19 |
| C | Google | Gemini | 19 |
| **Gesamt** | **3 Familien je Deck** | | **57** |

Je Slot: Preflight 8 (4 Arten × 2 Decks) + Pilot 11 (TAM 5 + Chulane 6)
= 19. Je Deck stehen damit 3 unabhängige Familien im Panel; Gate G1
(≥2 nachweisbare Familien) ist erfüllbar, ohne die Schwelle zu senken.
Feste Slots (statt Familien-Rotation je Deck) halten Slot-Identität über
Decks/Retest stabil und vermeiden Familien×Deck-Konfundierung.

## Reihenfolge je Slot (Abhängigkeiten im Sitzungsplan kodiert)

1. Stage 1 Preflight, je Deck: Karten (12) → Mechanik (6) / Paare (8) →
   **Hauptlauf sperren + hashen** → G_hol (6, separat blind).
2. Preflight-Auswertung; nur bei Pass (alle Kriterien außer den offen
   geführten Kappen) und unverändertem Freeze: Stage 2.
3. Stage 2 Pilot, je Deck: Karten (48+12 Anker gemischt) → Mechanik (12) /
   Paare (24) / Edges (12, nur Chulane) → **sperren + hashen** →
   G_hol (24) → Retest (12) frühestens **24 h nach Ende von Hauptlauf
   (beide Decks) und G_hol** desselben Slots, frischer Kontext, neue
   Reihenfolge.
4. Dispatch einzeln, nie gebündelt; je Sitzung genau ein Paket; nie
   Schlüssel/Seed/Registry/Plan/Auditbericht in eine Rater-Sitzung.

## Familien-Evidenz und Isolation (sonst zählt die Familie nicht)

- Jede Sitzung meldet Modellname/Version **wie in der Oberfläche
  angezeigt**, Effort nur wenn einstellbar/angezeigt, sonst `unknown`.
  Ein Alias (Claude≠Anthropic-Zweitfamilie, GPT≠OpenAI-Zweitfamilie)
  zählt nie als zweite Familie (`family_count`, Evaluator-Normalisierung).
- Claude: frischer isolierter Subagent, nur das eine Paket, kein
  Projektkontext im Prompt. Grenze: Standing-Context/Toolzugriff sind
  nicht technisch ausgeschlossen — attestiert, nicht bewiesen.
- ChatGPT/Gemini: Temporary-Chat bzw. Memory-aus-Attest je Sitzung;
  ohne diesen Nachweis zählt die Familie für G1 nicht und die
  Klassifikations-Kappe fällt entsprechend zurück.
- Stopp-Regel: erkennt eine Sitzung Vor-Exposition (Karten/Aufgaben aus
  anderer Sitzung, Schlüssel, alte Werte), stoppt sie ohne Bewertung;
  die Sitzung zählt als Leakage-Fall gegen die Gates, kein Ersatz-Dispatch
  mit denselben Karten an denselben Slot.

## Audit und Adjudikation (getrennt von den Ratern)

- **Phase A (vor Ziehung):** frische Audit-Sitzung prüft Freeze, Tasks-
  Attestierung, Anker-Kriterien, Registry-Hashes. Diese Sitzung ratet
  danach **nicht** (auch nicht in der anderen Stage). Da alle drei
  Familien raten, ist Familien-Gleichheit mit einem Slot nur unter
  Memory-aus-Attest + frischer Sitzung zulässig; der Schlüssel erreicht
  nie eine Rater-Sitzung.
- **Phase B (nach Sperre):** Ziehung/Provenienz/Gate-Arithmetik/Semantik-
  Stichproben; Audit-Sitzung ≠ Rater-Sitzungen, Rohoutputs vorher gehasht.
- **Adjudikation:** Stufe 1 blind zu Komponenten/H/Rater-Identität,
  Stufe 2 Materialität; Adjudikator hat diese Stage/Deck nicht geratet,
  Familie ≠ Rater-Familie der Zeile (wo möglich); Zweitprüfer-Familie ≠
  Erst-Adjudikator; Pflicht-Zweitprüfung bei FAIL/AMBIGUOUS/Shared-Error
  und H≥85/H≤20. Koordinator (Anthropic-nah) adjudiziert keine
  Slot-A-Zeilen allein.
- **Human-Holdout:** entfällt, G12 `NOT_ESTABLISHED`, kein Ersatz.

## Fallback (nur falls Gemini nicht verfügbar)

Gespiegelte Zwei-Familien-Besetzung wie im Preflight-Paket:
TAM A=Claude, B=ChatGPT, C=Claude; Chulane A=ChatGPT, B=Claude,
C=ChatGPT → weiterhin 57 Sitzungen, 2 Familien je Deck (G1 erfüllbar),
Sitzungen Claude 28 / ChatGPT 29. Nachteile: Slot-Familie wechselt je
Deck (Retest-/Slot-Vergleiche nur innerhalb Deck sauber), Familien-
Ungleichgewicht je Deck. Fallback nur vor Stage-1-Dispatch und nur mit
neuem Besetzungs-Hash im Receipt; Wechsel nach Dispatch = neuer Lauf,
neue Stichprobe.

# Gemini-Deep-Research-Berichte — 2026-11-28

Ablage der fünf Deep-Research-Berichte, die Gemini am 2026-11-28 für Commander Studio erstellt hat (Owner-Auftrag). Die Dateien liegen hier **unverändert im Original** — als Nachschlage-Quelle für alle Agents: Lesen ist optional, nichts davon ist eine Bau-Freigabe. Empfehlungen, die `AGENTS.md` §8, §10 oder §12 berühren (Token und Berechtigungen, Review-Gate, Aufrufe nach außen, Fremdanbieter), brauchen eine Entscheidung von Lead oder Owner; sie gelten hier nicht als beschlossen.

**Status: ungeprüfte Recherche.** Vor jeder Umsetzung: selbst reviewen, Machbarkeit gegen den aktuellen Code-/Bridge-Stand prüfen, Verbesserungen ausarbeiten.

Die aufbereitete, einordenbare Substanz steht in den GitHub-Issues dieser Ablage (Gesamtkarte als Kommentar auf #1167): konsolidiertes Backlog des Synthese-Berichts als Einzel-Issues, FEEL-/LOOK-Spezifikationen mit allen Parametern, Effizienz-Pakete (Refs #1558) und ein Guardrail-Issue mit allen Do-not-build-Einträgen.

| Datei | Bericht | Inhalt |
|---|---|---|
| `Commander_Studio_Multiplayer_UI_Architecture.txt` | Synthese + Machbarkeit | Kreuzprüfung der drei Fachberichte, Machbarkeits-Audit ([FRONTEND]/[BRIDGE?]/[BRIDGE]/[NO]), Bau-Reihenfolge in 3 Phasen, Outside-the-Box für 6 Spieler, Do-not-build-Liste |
| `Digital_Card_Game_UX_Research.txt` | Look & Feel gesamt | UX-Muster digitaler Kartenspiele (Arena, Hearthstone, LoR, Forge u. a.), Prioritäts-/Stopp-Systeme, Großhand-Architektur, Anti-Patterns |
| `Commander_Card_Game_Feel_Design.txt` | FEELS | Game Feel: verbindliche Timings für Hover/Drag/Draw/Kampf/Trigger, Spitzenmomente (Dread-System, Wipes, Lethal), Audio-Architektur, Feel-Budget, Pitfalls |
| `Commander_Table_Visual_Order.txt` | LOOKS | Visuelle Ordnung: Exaktzustands-Aggregation von Tokens/Permanents, Board-Architektur für 2–6 Sitze, Sitzplatten, Ikonografie, Farbpalette, Glanceability-Budget |
| `Commander_Studio_Workflow_Efficiency_Audit.txt` | Effizienz | Workflow-Effizienz ohne Qualitätsverlust: Bottleneck-Audit, 23 Empfehlungen in 7 Bereichen mit Messplänen und Safeguards, Do-not-do-Liste |

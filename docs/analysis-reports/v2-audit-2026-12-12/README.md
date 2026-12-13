# V2 Audit-Pakete 2026-12-12

Maßgebliche Audit-Originale für das TAM/Chulane-Bewertungssystem, entpackt
(Binär-ZIPs gehen nicht über den Push-Weg), ohne sensible Daten.

- `vollaudit-fix/` — F01–F20-Fixes, Validator, Evaluator/Draw-Guard, Semantik-Zweitprüfung.
  Quell-ZIP SHA-256 `052c9b6ac3cede6cdb3172edf73cc9f40b5ee1c164e69b9fa2e8c2604ec236d4`.
- `freeze-audit/` — Freeze-Audit, Regelfakten, Sitzungsplan 57.
  Quell-ZIP SHA-256 `7a271268285b4fc40c64acd828e9a7e750fae0329f7154efeaa6e1c0a2160ff3`.
- `draw/` — Draw-Evidence, Staffing (57 Sitzungen Claude/ChatGPT/Gemini), Tech.

Bewusst ausgeschlossen (nicht im Repo): `tasks-key.json` (Lösungsschlüssel,
2×), `evidence/tools/tasks_data.py` (Schlüssel-Quelle), verschachtelte
Binär-ZIPs, `__pycache__`. Kein Draw-Seed, kein Schlüssel, keine privaten Daten.
Folge: der Evaluator-Test `test_f16_f20.py` braucht den Schlüssel und läuft
nur lokal mit dem Originalpaket; Validator-Suite läuft ohne (174/174 OK).

Status: DRAW BLOCKED, RELEASE BLOCKED, Kalibrierung NOT_ESTABLISHED,
Tisch UNMEASURED. Keine Pilotziehung ohne 6/6 Evidence-Receipts.
Refs #2108 #2272

`freeze-audit/.../semantik/work/all.json` (12,5 MB) wegen Push-Limit (413) ausgeschlossen, SHA-256 siehe PR-Beschreibung.

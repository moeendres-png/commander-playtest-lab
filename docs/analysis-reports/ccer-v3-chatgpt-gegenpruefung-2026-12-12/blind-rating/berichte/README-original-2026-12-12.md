# Blind-Rating 2026-12-12 — Dokumentation

Provenienz-, Methoden- und Reproduzierbarkeits-Dokumentation zum
Blind-Rating (CCER V3 Hybrid), damit Dritte jeden Schritt gegenprüfen
können, ohne dass Blindheit gebrochen wird.

| Datei | Inhalt |
|---|---|
| `provenienz-methoden-reproduzierbarkeit.md` | Hauptdokument: Quellen + Hashes/Datum, Freeze v3, Scope BR3/BR4/BR5, Blind-Protokoll (Lead #2335 versiegelt), Rohdaten-Pfade, Skripte/Seeds, Validator, Gates |
| `quellen-sha256.txt` | SHA-256-Manifest der maßgeblichen Quelldateien (Pfade relativ zu `~/workspace/cpl-ccer-v3/`) |
| `verify_hashes.py` | Prüft das Manifest gegen die Dateien auf Platte (Exit 0 = alle Hashes stimmen) |
| `chulane/` | Ablage der eigenen Chulane-Bewertung (zum Doku-Zeitpunkt leer) |

**Status zum Doku-Zeitpunkt (2026-12-12):** Pilot `NOT_RUN`,
Produktion `BLOCKED`, Kalibrierung `NOT_ESTABLISHED`, alle echten
Gates `NOT_RUN`. **UNKNOWN ist nie PASS, NOT_RUN ist nie PASS.**
Lead-Werte (#2335) wurden von dieser Lane nicht geöffnet.

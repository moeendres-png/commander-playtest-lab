# Co-Lead-Absprache vor Nachtübergabe an external session (2026-12-12)

Stand: siehe STAND.md (live Token ~21:53 CET). CPL 13 PRs offen/keiner grün, Deckbuild 0 PRs, Raid #90 clean.

Abzustimmen (Optionen + Empfehlung):
1. Merge-Kette CPL: Empfehlung #2331 zuerst (Runner), dann #2320 P0, Rest seriell nach Kollisionen. Alternative: Docs/Daten-PRs (#2336/#2330/#2322/#2335) vor Code-PRs — nicht empfohlen, P0 zuerst.
2. #2324 Draft V2c vs. #2335 Neubewertung: Empfehlung #2324 schließen, sobald #2335 gemergt ist (sonst zwei konkurrierende Rating-Stände). Entscheidung erst nach #2335-Merge.
3. #2325 Deck Fit (B3-only Δ115/1.028) vs. #2335 (Bracket-gewichtet Δ119/1.145): Empfehlung #2335 ist tragend für Daten, #2325 nur Modellcode; Bracket-Update in #2325 nachziehen oder als Folge-PR.
4. Raid #90: Fresh-Eye + Gates, dann mergen; #33 geparkt lassen.
5. Deckbuild: #520 Arena-Look als nächste Lane, seriell studio.html/web.py.
6. Nacht-Scope external session: nur lesend/prüfend/planend (kein Checkout, kein Merge), Befunde als Kommentare/Paket; Ausführung morgen hier.
7. Claim-Regeln bleiben: offene PRs/Branches = geclaimt, Fresh-Eye vor Merge, CI exact head, keine sensiblen Daten/Modellnamen auf GitHub.

# Stand aller Repos — 2026-12-12 ~21:53 CET (live per Token, check.py)

Runner: CPL owner PC online/busy, Deckbuild owner PC online/idle. Raid keine CI.

## CPL commander-playtest-lab — main 7e24e108, 13 PRs / 24 Issues offen, keiner CI-grün
| PR | Head | Inhalt | CI exact head |
|---|---|---|---|
| #2336 | be863cb2 | CCER Phase-B Freeze-Kandidat B0–B4, Produktion BLOCKED | failure×3 |
| #2335 | 553980e5 | Blind-Neubewertung 7.978 + Deck Fit Δ, Gates NOT PASSED | failure×4 |
| #2334 | 64699223 | #2226 Paarbudget-Identität | failure×5 |
| #2331 | 3307fd2c | Self-hosted Linux Runner (18 Workflows) | queued×2, success×1, cancelled×8 |
| #2330 | d77e6853 | CCER Phase-A-Bericht | failure×3 |
| #2329 | 7c8fbed3 | Chulane-Diagnostik-Folge #2310 | failure×5 |
| #2328 | a66a18af | Tier-/Strength-Reste entfernen #2315 | failure×5 |
| #2327 | 92ebfe11 | CI-Check-Tabellen-Drift | failure×3 |
| #2326 | 039ee80a | Rating-Import härten | failure×5 |
| #2325 | 6f4030ab | Deck Fit V3 Δ=1,5U+2P+0,5Q Kappe ±4 | failure×3 |
| #2324 DRAFT | 166cea15 | V2c-Ratings provisorisch | failure×3 |
| #2322 | 80d24e97 | V2-Audit-Pakete | failure×6 |
| #2320 | 6ce0e967 | P0 Draft-Stamp #2312 | failure×5 |
Issues: #2312 #2310 #2280 #2279 #2278 #2277 #2272 #2260 #2254 #2251 #2248 #2239 #2226 #2205 #2148 #2142 #2123 #2108 #1662 #1656 #1558 #1533 #1528 #1167
Blocker: Hosted-Minuten erschöpft (Jobs 2–3 s failure ohne Runner); #2331 muss zuerst grün+gemergt werden. Platte owner PC war voll (ENOSPC), Workspace gelöscht, frischer Clone ok, danach erneut ENOSPC; nach PC-Neustart Runner online, #2331-Rerun queued.

## Deckbuild deckbuild-studio — main db993aeb, 0 PRs / 4 Issues (#520 Arena-Look, #493, #490, #482)
Zuletzt gemergt #528 CI-Disk-Cleanup, #526, #523. CI self-hosted grün auf Main berichtet.

## Raid raid-desk — main ad04bc18, 2 PRs / 3 Issues (#14 #20 #24), keine CI
#90 b70e69f8 clean Progress-Review-Fixes (Fresh-Eye ausstehend), #33 DRAFT dirty geparkt.

## Bewertung (heute)
- Blind neu: 7.978 Zeilen (TAM 1.649/Chulane 6.329), RATED 1.645/6.321, HOLD 4/8, TAM H Ø61,85 Med60, Chulane Ø56,67 Med55, je 83,1 % B+C.
- Deck Fit Δ=1,5U+2P+0,5Q, Kappe ±4, Bracket B2=0/B3=1/B4=2/B5=1,5: Δ≠0 TAM 119 (Max 0,8393), Chulane 1.145 (Max 0,75), Δ nie negativ, P nirgends qualifiziert (Matched-Winrate fehlt), 0 Bandwechsel.
- Gates NOT PASSED, Kalibrierung NOT_ESTABLISHED, Produktion BLOCKED. Pilot 120/Deck + 60 Paare/Deck vorbereitet, Validation 11/11.
- Pakete: bewertung-neu-2026-12-12.zip a6b09839…, bewertung-iteration-2026-12-12.zip c88d8e8e…, bewertung-statistik-2026-12-12.zip cc22f5c1…

## Nächste Schritte (Reihenfolge)
1. #2331 CI abwarten → grüne Required Checks (quality/security/infrastructure) exact head → Fresh-Eye → mergen.
2. CPL-Kette seriell: update-branch, CI exact head, Fresh-Eye, mergen — #2320 P0 zuerst, dann #2334/#2329/#2325/#2335, #2328 seriell (Kollision), #2322/#2326/#2327/#2330/#2336, #2324 Draft zuletzt/prüfen ob durch #2335 ersetzt.
3. Raid #90 Fresh-Eye + lokale Gates → mergen. Deckbuild #520 Arena-Look.
4. Bewertung: Pilot 3 Familien + Retest 24–72 h + Human-Holdout, Matched-Winrate für P; kein Produktions-Score ohne Gates+Owner-Go.
5. #1662 erste Partie (Owner), TAM-Exporte nach Upload prüfen.

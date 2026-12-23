# Piloten: Restfehler bei Fähigkeiten, Silence und halb bezahltes Bemannen (#2487)

Stand 2026-12-23. Alle Zahlen sind `SIMULATED_RESULT`, keine Qualifikation. Pin
`3010ad6d28bd0449e2c07eac9e53bec8a77dbf9f`.

## Was geändert ist

| Fehler auf `main` | Jetzt | Beispielkarte |
|---|---|---|
| `Target creature gets +X/-X` galt als Kampfbonus und wurde zurückgehalten | gilt als Entfernung, wenn ein Gegner eine Kreatur hat | Chatterfang, Squirrel General |
| Artefakte und Verzauberungen, die sich selbst opfern, wurden nie für ihren Bonus benutzt | werden benutzt, Kreaturen weiter nicht | Flight Spellbomb, Seal of Strength |
| Beim tödlichen Angriff zählte jede Kreatur als +1, egal was die Kosten verlangen | zählt das passende Opfer mit dem gedruckten Bonus, so oft der Sitz zahlen kann, und nur im eigenen Angriff | Atog |
| Boni „nur im eigenen Versorgungssegment“ galten immer als zu früh | werden dort benutzt, wenn eine andere eigene Kreatur den Bonus nehmen kann | Llanowar Augur |
| Ein Name von 90 blieb unbekannt | alle 90 gefunden | Ratonhnhaké:ton |
| Silence galt als Konter, der Pilot hielt dafür Mana offen | gilt als Schutz | Silence (im aktuellen Chulane-Deck) |
| Ein begonnenes Bemannen wurde zu früh beendet, die Partie brach ab | wird zu Ende bezahlt | Foreboding Steamboat |

Den Abbruch fand eine andere Messung (Duell-Seed 1765422330, `ENGINE_FAILURE`,
`XMAGE_ACTION_EXECUTION_FAILED`). Der Pilot tippte eine von zwei nötigen Kreaturen, hielt die zweite
für zu wertvoll und hörte auf. Der Fehler steckt auch in `main`, dort trat er in dieser Partie nicht auf.

Jede Regel urteilt nach der Art der Kosten und der Wirkung. Was erlaubt ist, sagt allein die Engine.

## Gemessen

Beide Duellreihen liefen gegen den v18-Stand (`base` `0ced01256e204be3862605f5adbc3ff18985b32f`,
`new` `e42911109e7f984ff08b4649155b57cf923ee2de`; identischer Code-Delta wie im PR nach dem Merge von
`origin/main` `7147f09f9300f6f007ad0fdeb95b6fb7c4ec4ea1`, Pin `3010ad6d28bd0449e2c07eac9e53bec8a77dbf9f`,
Bridge-JAR SHA-256 `d77b237b2b50b8d4b8c67b20060ced0ad995f0e988238dcb168c4658323ac122`, 4 Sitze,
`deck_plan=none`, `SIMULATED_RESULT`).

| Reihe | Decks | Paare (Partien) | Fehler | Abweichender Hash | Abweichender Sieger | Punkte (`0/1/2`) | Anteil `new` | 95-%-KI | Vorzeichentest `p` | Urteil |
|---|---|---|---|---|---|---|---|---|---|---|
| `hash:dev-r:60` | `data/decks/precons` (Zufallstische) | 60/60 (120/120) | 0/120 | 5/60 | 0/60 | 0 / 60 / 0 | 50,00 % | `[50,00 %; 50,00 %]` | 1,0 | `UNDECIDED` |
| `hash:dev-s:24` | `chulane_current` + 3 Precons (`2026_lorehold_spirit`, `2024_animated_army`, `2022_token_triumph`) | 24/24 (48/48) | 0/48 | 2/24 | 1/24 | 0 / 23 / 1 | 52,08 % | `[50,00 %; 56,25 %]` | 1,0 | `UNDECIDED` |
| **Summe** | — | **84/84 (168/168)** | **0/168** | **7/84** | **1/84** | 0 / 83 / 1 | — | — | — | Bedingung erfüllt |

- **Abweichende Hashes `hash:dev-r:60`:** Seeds `1082191593`, `1579590910`, `1827072344`,
  `1932877041`, `2142348044` (jeweils gleicher Sieger in beiden Läufen).
- **Abweichende Hashes `hash:dev-s:24`:** Seed `1463239469` (gleicher Sieger `[3]`) und Seed
  `374967310` (Lauf 0: `new_seats=[1, 2]`, Sieger `[2]`; Lauf 1: `new_seats=[3, 4]`, Sieger `[3]` →
  `2,0` Punkte für `new`).
- **Hinweis zur Durchführung von `hash:dev-r:60`:** Seeds 0–3 liefen im ersten Lauf
  (`dev-r-60.json`, 4/4 Paare, 0 Fehler), die übrigen 56 Seeds entkoppelt im zweiten Lauf
  (`dev-r-60-rest.json`, 56/56 Paare, 0 Fehler). Die Tabelle gibt die zusammengefasste Auswertung
  aus `scripts/pilot_duel.py report` über beide disjunkten Dateien wieder.

Bedingung, vor der ersten Partie festgelegt (#2487): kein Abbruch durch eine Pilotwahl (`0/168`),
kein Intervall ganz unter 50 % (`[50,00 %; 50,00 %]` und `[50,00 %; 56,25 %]`). Das Paket behebt
Fehler, es verspricht keine Spielstärke.

## Einschränkungen

- Die Korrekturen greifen selten, fast alle Paare enden deshalb gleich (77/84 identischer Hash,
  83/84 gleicher Sieger). Ob sie dauerhaft Siege bringen, ist `UNKNOWN`.
- Der Chulane-Tisch ist ein einziger fester Tisch mit drei Precons, keine Aussage über andere Pods.
- Sechs und acht Sitze: `NOT_RUN`.
- `hash:dev-s:24` lief ohne `deck_plan` (`none`); die Wirkung des Studio-Deckplans ist hier
  `NOT_RUN`.

## Nachspielen

```
python scripts/pilot_duel.py run --jar <jar> --base <Baum alt> --new <Baum neu> \
  --seeds hash:dev-r:60 --workers 4 --seeds-per-jvm 4 --out r.json
python scripts/pilot_duel.py run --jar <jar> --base <Baum alt> --new <Baum neu> \
  --decks <Ordner mit chulane_current + 3 Precons> \
  --seeds hash:dev-s:24 --workers 4 --seeds-per-jvm 3 --out s.json
python scripts/pilot_duel.py report r.json
python scripts/pilot_duel.py report s.json
```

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

Läuft; das Ergebnis steht vor dem Merge hier.

Bedingung, vor der ersten Partie festgelegt (#2487): kein Abbruch durch eine Pilotwahl, kein Intervall
ganz unter 50 %. Das Paket behebt Fehler, es verspricht keine Spielstärke.

## Einschränkungen

- Die Korrekturen greifen selten, fast alle Paare enden deshalb gleich. Ob sie Siege bringen, ist
  `UNKNOWN`.
- Der Chulane-Tisch ist ein einziger fester Tisch mit drei Precons, keine Aussage über andere Pods.
- Sechs und acht Sitze: `NOT_RUN`.

## Nachspielen

```
python scripts/pilot_duel.py run --jar <jar> --base <Baum alt> --new <Baum neu> \
  --seeds hash:dev-r:60 --workers 4 --out r.json
```

# Neue Stellungsbewertung für die Kampf-Vorausschau (#2689)

**Ergebnis:** Die neue Bewertung bringt keinen belegten Gewinn: **51,9 % [47,9; 55,9]** der Paarpunkte
gegen den Piloten von `main` (198 von 200 Paaren, p = 0,46). Das vorab festgelegte Kriterium (untere Grenze über
50 %) ist verfehlt, sie ist **nicht übernommen**. Zwei Fehler in der Vorausschau sind behoben und bleiben.

Einordnung: `SIMULATED_RESULT`, Precon-Tische mit vier Plätzen, Studio-Modus (`skipForcedDecisions`),
Kampf-Vorausschau auf beiden Seiten. Alt `f701bcc02`, Pin `dd51327e3c`. Die Bridge ist unverändert.

## Was bleibt

1. **„Alle greifen einen Spieler an“ wird jetzt wirklich probiert.** Der Zustand nennt Gegner `op-N`, die
   Angriffsoptionen nennen die Id der Engine. Der Vergleich passte nie, also fehlte dieser Versuch seit #2680
   ohne Meldung. Gegner werden in der Reihenfolge der Engine probiert, weil ihre Ids in jeder Partie neu gewürfelt
   sind.
2. **Sehr volle Tische.** Die Partie mit Seed 740766297 (Paar 300 in #2686) war keine Endlosschleife: Jedes
   Land verdoppelte Hunderte Scute Swarms (251, 471, …; 1.300 Auslöser auf dem Stapel), und der Platz griff mit 231
   Kreaturen nicht an, obwohl der Gegner mit 40 Leben nur rund 30 Blocker hatte. Ab 100 Kreaturen auf dem Tisch
   probiert die Vorausschau nichts mehr, sondern greift an, wenn die Zahl allein einen Spieler tötet (jeder Blocker
   hält den stärksten Angreifer auf). Ab 100 eigenen Kreaturen spielt der Platz keine weiteren Länder, Landsucher
   und Token-Erzeuger.

Nachgespielt auf `565cd6d55` mit der alten Bewertung und dem alten Verhalten in Punkt 1 (lokale Änderung, nicht in den
Partiedaten), damit die Partie wieder in die Lage kommt: Sie endet nach 5.310
Entscheidungen und 128 s für beide Beine mit einem Sieger, bei höchstens 318 Permanents auf dem Tisch. Vorher kam sie nicht
über Zug und Stapel hinaus.

## Stärke

| Lauf | Seeds | Neu | Paare | Ergebnis |
|---|---|---|---|---|
| **Neue Bewertung und beide Korrekturen** | `hash:eval-confirm-1:50` bis `-4:50` | `dab53d595` | 198/200 | **51,9 % [47,9; 55,9], p = 0,46** |
| nur die Korrekturen, früherer Stand | `hash:eval-dev-a:32` | `5b7050c83` | 32/32 | 53,9 % [46,1; 62,5], p = 0,73 |
| nur die Korrekturen, Stand des Merges | `hash:eval-fixes-1:40` | `da646d487` | 39 von 40 | 54,5 % [48,7; 60,9], p = 0,45 |

Für den ersten und den dritten Lauf standen Kriterium und Commit vor der ersten Partie in
[#2689](https://github.com/moeendres-png/commander-playtest-lab/issues/2689). Der Lauf mit 32 Paaren lief dort schon, als
seine Regel geschrieben wurde; er ist ein Vorlauf. Die Korrekturen bleiben nach der Regel
„es sei denn, das Intervall liegt ganz unter 50 % oder eine Partie bricht ihretwegen ab“. **Ein Stärkegewinn
ist für sie nicht belegt.**

Abbrüche: In der Bestätigung drei Partien aus zwei Paaren, im Lauf zum Merge-Stand beide Partien von Seed 1662048375.
Diese bricht ebenso ab, wenn auf allen vier Plätzen der alte Pilot von `main` spielt, die Korrekturen sind also nicht
die Ursache. Seed 1108933218 endet dagegen normal, wenn der Pilot von `main` auf allen Plätzen spielt, weil die Partie
anders verläuft; ob der neue Pilot dort beiträgt, ist `UNKNOWN`. Die drei Seeds haben drei Ursachen, zweimal eine Blockansage, die nicht angenommen wird, einmal eine
`ConcurrentModificationException` in der Engine: #2691. Partien: `pilot_board_evaluation_2689_20270101.games.json`.

## Was über die Bewertung gelernt wurde

Grundlage: 7.215 Stellungen zu Beginn eines Zuges aus 155 Partien, Kreuzvalidierung nach Partien.

| Bewertung | Log-Loss |
|---|---|
| bisherige Merkmale, neu angepasst | 1,146 |
| neu: Manaquellen, Commander-Steuer, Friedhof statt der Stückzahlen | **1,126** |
| dazu Kommandantenschaden, Flieger, Bibliothek, Token, Motoren oder Hand | höchstens 0,0004 besser |

- Der Kartenwert von Artefakten und Verzauberungen sagt den Sieger **nicht** besser voraus, in keiner der
  probierten Formen. Was an ihnen zählt, ist das Mana, das sie machen.
- **Besser vorhersagen heißt nicht besser kämpfen.** Mana, Steuer und Friedhof unterscheiden Partien, aber ein
  Kampf ändert sie kaum. Die Wahl zwischen zwei Angriffen hängt fast nur an Leben, Kreaturen und drohendem
  Schaden, und die standen schon in der alten Bewertung. (`MODELED`, Erklärung, nicht gemessen.)
- Nächster sinnvoller Hebel: nicht weitere Merkmale in dieser Formel, sondern wie weit eine Probe spielt
  (bis zum nächsten eigenen Zug statt bis zum Ende des Kampfes). Ungeprüft.

## `UNKNOWN` / `NOT_RUN`

- Ob eine andere Modellform als die lineare mehr bringt.
- Angriffskosten und -grenzen (Propaganda, Crawlspace) kennt der Massenangriff nicht.
- Tische mit mehr oder weniger als vier Plätzen.

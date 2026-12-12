# CCER Phase B — B3 v2 Testlauf (synthetisch)

**Status:** Tooling-Testlauf an synthetischen Daten. **Keine echte
Ziehung, keine echten Karten, keine Piloturteile, Produktion
BLOCKED.** Synthetische IDs (`SYN-*`), deterministische
Test-Muster für Rolle/Flags/Δ-Klasse — keine Kartendaten, keine
Aussage über den echten Rahmen außer den eingesetzten
Rahmengrößen (TAM 1.649, Chulane 6.329, Overlap 815) und
Δ≠0-Anteilen (115/1.649 bzw. 1.028/6.329) aus Phase A.

## Befehle und Ergebnis (2026-12-12, Python 3.12.3, stdlib only)

```bash
cd ~/workspace/cpl-ccer-v3/b3-tooling
python3 -m unittest test_b3_tooling -v
# Ran 40 tests in ~9 s — OK (40/40)
python3 sampler.py synthetic        # zweimal, Ausgaben bitidentisch (diff leer)
python3 power.py                    # Power-Tabellen JSON
ruff check sampler.py power.py test_b3_tooling.py    # All checks passed
ruff format --check sampler.py power.py test_b3_tooling.py  # ok nach Formatierung
```

Synthetischer CLI-Lauf (Default-Test-Seed, kein Geheimnis):

```text
frame_hash   3440e7b965440597886e6305904ea3bfaa8ca4a4312801da47b9f0c89b079f70
config_hash  0258676dd671f614ff8c1f14a111286a3783849744431961eef98252ad70a123
result_hash  61310291b78c9a26c1bc18273736e64224941ae1de6ced56268f0e1af1195527
Rahmen       TAM 1.649, Chulane 6.329, Overlap 815, Union 7.163
gezogen      624 gesamt, 624 verschiedene Oracle-IDs (global disjunkt)
je Commander Regel 24, Methode 48, Kalibrierung 120, Holdout 120,
             Paare 60, Retest 12
Holdout-Δ    UNKNOWN 30, ZERO 42, POS 24, NEG 24 (exakt, beide Commander)
Flag-Reparaturen (CLI-Seed): TAM 1/1/9/5, Chulane 0/3/0/4
             (Regel/Methode/Kalibrierung/Holdout), alle protokolliert
```

## Was die 40 Tests belegen (je Fehlerklasse ein Known-Positive)

| Klasse | Tests | Beleg |
|---|---|---|
| Synthetische Ziehung | 8 | Rahmengrößen/815-Overlap/Union 7.163; Stufengrößen 24/48/120/120, 60 Paare als Kalibrierungs-Partition, Retest ⊆ Kalibrierung; **624/624 global disjunkt inkl. Overlap-Pool**; Δ-Gesamtzahlen exakt; Ersatzlisten disjunkt zu allem Gezogenen; Reproduzierbarkeit bitidentisch; Seed-/Rahmenänderung ändert Liste/Hash |
| Fail-closed | 12 | doppelte Oracle-ID, Δ-Wert in Sampler-Eingabe, fehlende Δ-Klasse, unbekannte Rolle, pod_size ∉ 4–8, Umfangsänderung (120→48), Retest < 12, Δ-Quoten-Summe ≠ 120, unerfüllbare Δ-Quote (kein Auffüllen), unerfüllbare Flag-Quote, verbrannte IDs nie gezogen, zu kurzes Seed-Geheimnis — alles HOLD |
| Allokation | 4 | exakte Summe, Minima/Kappung, unerfüllbare Kappung und Minima > n als HOLD, deterministischer Tie-Break |
| Ersatz | 3 | gleicher Zell-Ersatz vor Bewertungsbeginn (624 bleibt disjunkt), nach Bewertungsbeginn HOLD, ohne Grundcode HOLD |
| Blindheit | 7 | sauberes Paket ok, Zusatzfeld HOLD, Deny-Token HOLD, pseudonyme/stufenspezifische `item_id`s (Retest neu), Rater-Reihenfolgen Permutationen und verschieden, Access-Log-Kette + Manipulations-Erkennung, Zustandsautomat (Entblindung zu früh, Stufen-Überspringen, HOLD ohne Entscheid — alles HOLD) |
| Power | 6 | μ=1,0 ⇒ Power 0,5 und kein n für 80 %; Monotonie in n/μ; Referenzwerte gegen B4 §5.1 (n=48, benötigtes n 102/56); Fehlübernahme bei μ=0 klein; Binomial-Gates (Paar-Kritikwert 37/60); ICC-KI verengt sich mit n |

Nicht belegt / NOT_RUN: echte Ziehung, echte Rahmen-Zellzählung
(815 empirisch, Δ-POS/NEG-Split, Flag-Besetzungen), bindende
Freeze-Power-Simulation mit B0–B2-Δ-Verteilung, Paketbau mit
echten Regelfakten, jede Bewertung. Compile allein wäre kein
Test — die Tests oben führen die geänderten Pfade aus.

## Datei-Hashes (SHA-256, Stand dieses Berichts)

```text
b3-tooling/sampler.py                    843b9a37f570260643cf95c29fd8be60114331cfc293671829bf9c7f3e81f610
b3-tooling/power.py                      d008eb3efa4e73de315b293c90c7ac20cff2cb9b3b658ebadf1823b13e500603
b3-tooling/test_b3_tooling.py            54bce2aad518eec1110e5dc4ae4cec0324b40773ca7c507ae2efce492082e450
b3-tooling/README.md                     dd4b82d021f3ba9fd81d1d99a0c69b7b907e4aa843e35a6be9f666da5ad7eb49
phase-b-b3-zeichnung-blindheit-v2.md     10ec258a41caa60e0b77fbe9336f014630f95afe108683546f37c824f5969ebf
phase-b-b3-powerplanung-v2.md            25fd3df5d2fdf7d4f03094ed7c5721f8d821bf1b168c63a246671b39f2fd6035
```

Bestehende Dateien (u. a. `phase-b-b3-tooling.md`,
`phase-b-pilot-final.md`) wurden nicht verändert; neue Arbeit
liegt in neuen Dateien (AGENTS.md Lesson 14).

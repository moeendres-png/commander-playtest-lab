# CCER Phase B / B2-Validator (Arbeitskopie)

**Status: gebaut + lokal getestet, Fresh-Eye 2026-12-12: 3 P1 gefixt, Delta ausstehend. Kein Push, kein
Merge, Produktion BLOCKED, Kalibrierung NOT_ESTABLISHED.**
#2325-Code wurde nicht angefasst; nur neue Dateien in diesem Verzeichnis.

Maßstab: `../phase-b-datenvertrag-final.md` (`CPL-CCER-V3-HYBRID/3.0.0`)
und `../phase-b-b2-p1-fixes.md` (Schließung der 5 #2325-P1).

## Eine reine Funktion

`ccer_validator.evaluate(record, config, manifest) -> dict` — kein I/O,
keine Uhr, kein Zufall, keine Eingabe-Mutation, nur Standardbibliothek.

- Δ = clip(−4, 4, 1,5·U + 2,0·P + 0,5·Q), nur beitragende Kanäle,
  keine Umverteilung, keine Zwischenrundung.
- Kein beitragender Kanal ⇒ `delta=null`, `g=null`, `g_status=BLIND_ONLY`
  (H getrennt, niemals G=H). H fehlt ⇒ `H_MISSING`, Δ bleibt.
  Sonst G = Half-up aufs 5er-Raster aus clip(0,100,H+Δ);
  `COMPLETE`/`PARTIAL`. Gemessenes Δ=0 ≠ `null`, kein −0,0.
- U bedingt symmetrisch (Beta-Posterior, Prior 50 auf `p_role`,
  `effective_n ≥ 100`, Sättigung 0,20); ohne nachgerechneten
  Auswahlbeleg ist U=0/negativ `CENSORED_ZERO` (ADMISSIBLE, nie
  CONTRIBUTING). Fehlende Zeile ist `MISSING_ROW`, nie `num=0`.
- P nur `MATCHED_WINRATE`, ≥300 Spiele/Arm, ≥25 Decks, ≥20 Piloten,
  Konzentration bekannt ≤0,15, Newcombe-Wilson-95, `q_P ≤ 0,5` aus der
  Config-Tabelle (kein Caller-Wert, kein Clamping, kein Shrinkage).
- Q ≥2 unabhängige Quellen (source/lineage/independence_group),
  `q_i` aus `assessment`, Q = Σq_i/(n+2), `mixed_sign` ausgewiesen.
  Kein Neutral-Wildcard: verschiedene `q_i` in derselben
  Unabhängigkeits-Einheit (auch `NEUTRAL_EXPLICIT` 0 gegen +1/−1) sind
  `CONTRADICTORY_DUPLICATE` ohne Sieger, unabhängig von Source-Name und
  Reihenfolge; nur identische `q_i` sind konkordante Duplikate.
- Freeze-Bindung (P1-1): Unter der Primär-ID
  `CPL-CCER-V3-HYBRID/3.0.0` sind alle Parameter exakt gepinnt
  (Gewichte/Kappe/Gates/Prior/Sättigung/Skalen/Shrinkage); einziger
  freier Parameter ist `quality_table`, deren Werte auch ungenutzt
  ≤0,5 sein müssen. Jeder Override unter der Primär-ID ist ein
  `ValidationError` — Parameterwechsel brauchen eine eigene
  `freeze_id` (Sensitivität). Für **alle** Configs gelten Invarianten:
  `q_min_sources ≥ 2` (int), Sättigung/Skala/Prior > 0,
  `p_quality_cap ≤ 0,5`, Mindest-n int mit Untergrenze ≥ 1,
  `weights` endliches unveränderliches 3-Tupel (keine Liste);
  Verstoß ⇒ `ValidationError`, nie Crash (`ZeroDivisionError`/
  `TypeError`) und nie ein NaN-Ergebnis.
- N18: Familien-Namensraumfehler (z. B. U-Signal mit `family="P"`) ist
  signal-lokal inadmissible (`UNKNOWN_FAMILY`), kein Lauf-Abbruch —
  die übrigen Kanäle rechnen weiter (Test mit unabhängigem,
  literalem Manifest: Δ kommt allein aus P). Ebenso signal-lokal:
  `p_role`-Provenienz muss denselben Snapshot nennen wie das Signal
  (`snapshot_id == snapshot.id`, sonst `P_ROLE_SNAPSHOT_MISMATCH`).
- Grundcode-Reihenfolge: Join vor Eligibility (nicht gejoint ⇒
  `NOT_JOINED_*`, nie durch `ELIGIBILITY_MISMATCH` maskiert);
  Namensraum/Provenienz-Identität ebenfalls vor Eligibility
  (Mismatch als Sekundärgrund); Gate-Grund bei falscher Deklaration ⇒
  `ELIGIBILITY_MISMATCH` primär, Gate-Grund in `secondary_reasons`.
- Audit-Trail je Signal: 4 Zustands-Booleans + Höchstzustand
  (`state`), Grundcode + Sekundärgründe, `q_i` (Q; sonst `null`),
  Signalwert/`status` (`null`, wenn nicht berechnet — nie 0 für
  unbekannt), `eligibility_declared`/`eligibility_mismatch`.
  Zähler global (`state_counts`) **und je Kanal**
  (`channel_state_counts`). Kanalstatus differenziert ohne
  beitragenden Wert: `MISSING` / `NOT_JOINED` / `INSUFFICIENT` /
  `INSUFFICIENT_SOURCES` (Q) / `INADMISSIBLE` / `CONTRADICTORY` /
  `CENSORED_ZERO`, sonst Richtung (`POSITIVE`/`NEGATIVE`/`NEUTRAL`).
- P1-1: exakter Join (Karte+Digest, Commander-Menge, Bracket,
  Strategie id+Version, pod_size 4–8), Aggregat-Kontexte und
  Caller-Felder (`context_factor`/`quality`/`reliability_factor`/
  `price`/…) sind Validierungsfehler (`additionalProperties: false`
  auf jeder Ebene), strikte Typen (bool ≠ Zahl, kein NaN/Inf),
  Snapshot stale/unfrozen ⇒ inadmissible, gleicher Seq + anderer
  Digest ⇒ `SnapshotConflict` (Lauf-Abbruch), Eligibility und
  Auswahlbeleg werden nachgerechnet (`ELIGIBILITY_MISMATCH`, fail closed).
- P1-4: ID-Kanonisierung (NFKC/strip/casefold/Whitespace+Unterstrich→`-`),
  kanal-qualifizierte Familien, insuffiziente Signale verdrängen nie
  suffiziente, Widerspruch statt Sieger (`CONTRADICTORY_DUPLICATE` mit
  Referenzen), konkordante Duplikate zählen einmal
  (`DUPLICATE_CONCORDANT`), gleiche Lineage über Kanäle ⇒ beide raus
  (`LINEAGE_ACROSS_CHANNELS`), Permutationsinvarianz inkl. Hashes,
  Audit-Trail für **alle** Signale (roh+kanonisch, Zustand, Grundcode).
- P1-3/P1-5: Ergebnis trägt `freeze_id`, `config_hash`,
  `manifest_hash`, `input_hash` (kanonisches JSON, reihenfolgeinvariant;
  Lineage-Änderung ändert den Hash). Sensitivität = dieselbe Funktion
  mit Config-Variante eigener `freeze_id` bzw. Eingabe-Ablation;
  keine Override-Kwargs, ungültige Zeile bricht ab statt Skip.
  Es existiert keine zweite Formel-Implementierung in dieser Arbeitskopie.

## Tests

`python3 -m unittest -v` in diesem Verzeichnis (pytest-kompatibel):
**53 Tests, alle grün** (lokal 2026-12-12), davon **32 Negativtests**
(`test_neg01`–`test_neg32`) über alle fünf P1, 6 Positiv-/Grenztests,
5 Freeze-Bindungs-Tests (jeder der 13 Parameter-Overrides einzeln
unter der Primär-ID als Subtest, 56 Invarianten-Subfälle) und
7 P2-Tests. Fail-before für die Freeze-Bindung ist belegt (vor dem
Fix ausgeführt): alle 13 Overrides + ungenutztes `quality_table`
>0,5 unter der Primär-ID wurden akzeptiert, `u_saturation=0`/
`p_scale=0` crashen mit `ZeroDivisionError`, `weights=None`/
`quality_table=None` mit `TypeError`, N18 blockierte per
`ValidationError` auch das P-Signal. Referenzwerte gegen den
Finalvertrag geprüft (U 100/200 ⇒ +0,895; P 165/135 ⇒ +0,100;
Q [+1,+1] ⇒ 0,500; Beta-Quantile gegen scipy und die §5.4-Tabelle
auf 4 dp identisch).

## Ehrlich offen / NOT_RUN

- Fail-before auf #2325-Head `6f4030ab` ist **NOT_RUN** (Code hier nicht
  angefasst/ausgeführt) — P1-Schließung ist damit spezifikations- und
  testseitig belegt, nicht als Fail-before/Pass-after-Paar am Prototyp.
- Kein Applied Run/Generator und keine echten Eingaben (P1-3 als
  Paket bleibt offen); Registry-Inhalte, `quality_class`-Tabelle und
  `p_role`-Provenienz sind Freeze-Artefakte, hier nur Schema.
- B1↔B2-Reconciliation (P-Shrinkage, Q-Stufen) bleibt Freeze-Blocker;
  implementiert ist die B2-Fassung.
- **Schema-Divergenz offen:** Die kanonische Config-Form hier ist flach
  und entspricht **nicht** dem verschachtelten Freeze-JSON aus
  §10.5 des Finalvertrags (dort `weights{u,p,q}`, `u{…}`/`p{…}`/`q{…}`,
  `h_coefficients`, `context`, `registry_hash`, `function_version`,
  `test_suite_version`); hier fehlen H-Koeffizienten (H kommt als
  Eingabe), Registry-/Funktions-/Testsuite-Version, und
  `manifest_hash` wird getrennt statt in der Config geführt.
  `config_hash` ist damit **nicht** mit einem §10.5-Freeze-Artefakt
  vergleichbar. Außerdem akzeptiert der Record `schema_version`
  2.x (Major 2) auch unter der Primär-ID 2.0.0. Vereinheitlichung
  braucht eine Freeze-Entscheidung (welche Form ist kanonisch, was
  geht in den Hash) und ist hier bewusst **nicht** still entschieden.
- **Transfer-Sensitivität offen / nicht implementiert:** §3.3
  (Kontextfaktoren 1,0/0,5/0,25, Suffix `-TRANSFER-SENS`) hat hier
  keinen Rechenpfad — der Join ist immer exakt, ein
  `context_factor`-Feld wird abgelehnt, und eine Config mit
  `-TRANSFER-SENS`-ID würde exakt wie eine andere Sensitivitäts-
  Config rechnen (kein Diskont, kein Transfer-Etikett im Ergebnis).
  Solche Läufe dürfen nicht als Transfer-Sensitivität berichtet
  werden, bis Faktoren/Schema/Etikettierung vertraglich entschieden
  und implementiert sind. Sensitivität ist hier nur
  Parameter-Variation (eigene `freeze_id`) + Eingabe-Ablation.
- Fresh-Eye-Review vor jedem Push/Merge Pflicht.

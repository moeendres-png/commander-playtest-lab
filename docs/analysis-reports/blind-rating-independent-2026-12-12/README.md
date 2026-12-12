# Blind-Rating 2026-12-12 — Push-Paket, Endstand

Gegenprüfbares Paket zur eigenen Blind-Neubewertung TAM + Chulane
(CCER V3 Hybrid, Freeze v3 + Scope-Amendment BR3/BR4/BR5 × 5P/6P).
Gebaut aus `../blind-rating-2026-12-12/` (Originale unverändert, nur
gelesen). Keine redundanten CSVs, keine Logs, kein `__pycache__` —
alle Zellen stecken verlustfrei in der kanonischen Wide-Datei.

## Status (Endstand, ehrlich)

- **Pilot `NOT_RUN`, Produktion `BLOCKED`, Kalibrierung
  `NOT_ESTABLISHED`, alle Gates `NOT_RUN`/`UNKNOWN`.**
  UNKNOWN ist nie PASS, NOT_RUN ist nie PASS.
- **1 Rater** je Commander (regelbasierte Rubrik-Engine, kein
  unabhängiges Modell-Trio). **Freeze-H = `null`** für alle Zellen
  (Freeze v3 verlangt exakt 3 Rater, H = Median der H_r); ausgewiesen
  ist nur das Einzel-Rater-`H_r`. Δ = `null`, G = `null`,
  `BLIND_ONLY` überall — kein Kanal CONTRIBUTING belegt.
- **Blindheitsvorfall TAM offen:** Beim Commander-Identitäts-Check
  wurde versehentlich eine Archidekt-`inclusion_top30`-Liste
  (Usage-Aggregat) im Tool-Output sichtbar. Nach Bericht wurde sie für
  kein Urteil verwendet (Engine liest nur Oracle-Fakten); der Vorfall
  ist **offen, nicht adjudiziert** und wird hier nicht als geheilt
  behauptet (Details: `berichte/bericht-blind-rating-tam.md`,
  „Restleckage"). Restleckage Kartenname/Trainingswissen besteht
  zusätzlich.
- TAM-Strategie `superfriends-proliferate@v1-blind` ist angenommen,
  nicht eingefroren. TAM-Pool (1.649) ist BR3-zentriert, kein
  BR4/BR5-Universum.
- Chulane: Bracket-Differenzierung rubrikbedingt flach (Pod-Adjustierung
  0,0 in 87,5 % der Pod-Zellen); holistisches Urteil nicht in separater
  Sitzung vor den Komponenten erhoben → nicht gatefähig.

## Korrigierte TAM-Mittelwerte (H_r, n = 1.649 je Zelle)

| Zelle | BR3 5P | BR3 6P | BR4 5P | BR4 6P | BR5 5P | BR5 6P |
|---|---:|---:|---:|---:|---:|---:|
| Mittel H_r | **57,38** | **57,01** | **56,51** | **56,15** | **48,72** | **48,36** |

Nachgerechnet aus der kanonischen Datei (Validator `pod_cells`,
`validator-result.json`); die gerundeten Werte im TAM-Bericht
(57,5/57,1/…) sind damit ersetzt. Keine Poolung über Bracket/Pod.

## Kanonische Datei

`blind-rating-canonical.jsonl` — **7.978 Zeilen** (TAM 1.649 +
Chulane 6.329), eine Zeile je `(commander, oracle_id)`, genau
BR3/BR4/BR5 je Item. SHA-256 steht in `SHA256SUMS` und als
`own_file_sha256` in `attestierung-vergleich-2026-12-12.json`.

- **TAM** aus 9.894 Long-Zeilen: je Bracket ein reiner Pod-Container
  `{"pods": {"pod5": …, "pod6": …}}` mit der vollen Urteilszelle
  (k1–k4, h=H_r, holistic, context_id, Raster-5, Δ/G null, …).
  Es gibt kein podloses TAM-Bracket-Urteil; keines wurde erfunden
  oder gemittelt. Kartenkonstante Quellenfelder stehen in
  `card_facts`, Strategie/Vertrag in `provenance`.
  `confidence`/`rationale` fehlen in der TAM-Quelle und bleiben
  `null` (UNKNOWN, nicht erfunden); `model_version` ist
  `UNKNOWN_NOT_IN_SOURCE`, `rated_at` nur das Berichtsdatum.
- **Chulane**: Bracket-Zellen wörtlich aus dem Original-JSONL, plus
  `h_round5` und `pods.pod5/pod6` (h, h_round5, pod_adjustment,
  Δ/G null `BLIND_ONLY`) aus den CSVs verschachtelt.
- **Verlustfreiheit bewiesen:** `build_canonical.py --check`
  rekonstruiert aus der kanonischen Datei die TAM-Long-Datei
  (9.894 Zeilen, feldgenau inkl. Reihenfolge), die Chulane-Zellen,
  Pod-CSV (37.974), Delta/G-CSV (37.974) und Universen gegen die
  Originale — Ergebnis 0 Abweichungen. Darum sind die CSVs und
  Long-/Einzel-JSONLs hier entbehrlich.
- Universen (blind-sicher, keine Scores): `tam-universe.jsonl`
  (1.649, nur `oracle_id` + `name`), `chulane-universe.jsonl`
  (6.329, `commander`/`oracle_id`/`card_name`, hash-identisch zum
  Original).

## Validator-Ergebnis (dokumentiert, nicht geschönt)

```bash
python3 blind_rating_validator.py blind-rating-canonical.jsonl \
    --universe tam-universe.jsonl --universe chulane-universe.jsonl --summary
# Exit 1
```

**INVALID** — ausschließlich, weil TAM-`confidence`/`rationale`
fehlen: 9.894 Pod-Zellen × 2 = **19.788 Fehler**, keine andere
Fehlerklasse. Vollständigkeit 7.978 exakt, Identität `EXACT` gegen
beide Universen, H-Nachrechnung 0 Fehler, Δ/G/Freeze-H durchgehend
`null` geprüft. 18.987 Warnungen: Chulane-Bracket-Urteil ohne
`pod_size` (Pod-Urteile getrennt in `pods.pod5/pod6`; die
Bracket-Zelle lizenziert keinen 5P-/6P-Claim). Vollständiges
gruppierte Ergebnis: `validator-result.json`. Die Attestierung ist
daher Fertigstellungs-/Hash-Attestierung, **kein Validator-PASS**.
Validator/Schema wurden für die Pod-Verschachtelung erweitert
(Container + Pod-Zellen, Δ/G-Null-Prüfung, Multi-Universum);
die `confidence`/`rationale`-Pflicht wurde **nicht** gesenkt.

## Vergleichs-Adapter (keine Zellen verloren)

`compare_lead.py` expandiert die kanonische Datei auf
`(commander, oracle_id, bracket, pod_size)`:
TAM 9.894 Pod-Zellen + Chulane 18.987 Bracket- + 37.974 Pod-Zellen
= **66.855 Zellen**; doppelter Schlüssel = Abbruch statt stillem
Überschreiben. Attestierungs-Sperre (`own_file_sha256` der
kanonischen Datei) geprüft. Tests: `python3 -m unittest
test_blind_rating` — **39/39 grün** (30 Original-Tests angepasst +
Pod-Verschachtelung + echte kanonische Datei mit exakter
Fehlerklasse und den korrigierten Mittelwerten oben).

## Reproduzieren / gegenprüfen

```bash
sha256sum -c SHA256SUMS                      # Paketintegrität
python3 -m unittest test_blind_rating        # 39 Tests
python3 harness_check.py                     # synthetisch, kein Gate
python3 build_canonical.py --check           # braucht Originale daneben
# TAM-Rating aus Paket-Inputs (in einer Kopie ausführen, schreibt Dateien):
#   tam/rate_tam.py liest tam/oracle_facts.json + tam-universe.jsonl
#   Ergebnis byte-identisch zum Original (SHA-256 a82ec385…a1dd2,
#   summary identisch) -- am 2026-12-12 so verifiziert.
```

Chulane-Rating (`chulane/rate_chulane_blind.py`, verbatim) braucht
den Scryfall-Oracle-Bulk + Identitätsdateien außerhalb des Pakets;
Reproduktion hier `NOT_RUN`, Beweis ist der Round-Trip oben.
`tam/rate_tam.py` ist nur pfadangepasst (Env-Overrides, Logik
unverändert; Hash weicht darum vom TAM-Bericht ab).
`quellen-sha256.txt` + `verify_hashes.py` prüfen die
Vertrags-/Methodenquellen relativ zum übergeordneten
Arbeitsverzeichnis (außerhalb davon: fehlende Dateien werden als
`MISSING` gemeldet, nicht als OK).

## Dateien

| Pfad | Inhalt |
|---|---|
| `blind-rating-canonical.jsonl` | Kanonische Wide-Datei, 7.978 Zeilen |
| `tam-universe.jsonl`, `chulane-universe.jsonl` | Blind-sichere Universen |
| `attestierung-vergleich-2026-12-12.json` | Fertigstellung + `own_file_sha256` |
| `validator-result.json` | Validator-Lauf (gruppiert) auf der kanonischen Datei |
| `schema.json`, `blind_rating_validator.py` | Schema + Validator (Pod-Erweiterung) |
| `compare_lead.py`, `harness_check.py`, `test_blind_rating.py` | Vergleichs-Adapter, Harness-Check, 39 Tests |
| `build_canonical.py` | Builder + Verlustfreiheits-Check gegen Originale |
| `provenienz-methoden-reproduzierbarkeit.md` | Methode/Provenienz/Blind-Protokoll |
| `berichte/` | TAM-, Chulane-, Validator/Harness-Berichte, Original-README |
| `tam/` | `rate_tam.py`, `oracle_facts.json`, `summary.json` |
| `chulane/` | `rate_chulane_blind.py` (verbatim) |
| `b4-harness/harness.py` | B4-Harness-Kopie (Hash in `quellen-sha256.txt`) |
| `quellen-sha256.txt`, `verify_hashes.py` | Quellen-Manifest + Prüfung |
| `SHA256SUMS` | SHA-256 aller Paketdateien (außer sich selbst) |

Bekannte Kleinigkeiten: TAM-Raster-5 weicht in 2 Zellen
(Mutational Advantage BR5 5P/6P, H_r 62,5 → 60 statt 65 bei
Half-up) von der Rundungsregel ab — Quellenwert wörtlich übernommen,
nicht korrigiert. Attestierung belegt Hash/Reihenfolge vor dem
Öffnen von Lead #2335, nicht den Blind-Prozess selbst.

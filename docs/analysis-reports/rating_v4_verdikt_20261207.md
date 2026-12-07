# Verdikt zur Kartenbewertung v4 Final — Schritt 3
Refs #2108. Zwischenstand: methodisches Verdikt und Prüfprogramm; unabhängige Rohdatenrechnung folgt.

## Verdikt (vorläufig, bis Rohdatenrechnung und Kommentarabgleich abgeschlossen)
**Nein, die Überlegenheit des aktuellen Verfahrens ist nicht nachgewiesen. Ja, die Rubrik ist ein sinnvoller, bereits verfügbarer Basisschätzer für ein erklärbares Studio-URTEIL.** Ein vollständiger Ersatz durch Popularitätsdaten, reine Simulation, unkalibriertes holistisches Urteil oder reine Ranglisten wäre für den vorgesehenen Zweck nicht begründet. Mein bevorzugter nächster Ansatz ist ein Hybrid: vorhandene analytische Rubrik als Baseline, unabhängige kontextuelle Slot-Paarvergleiche und blind erstellte Referenzurteile auf einem getrennten Holdout, daraus Prüfung/ggf. Kalibrierung der Aggregation, gezielte Regelprüfung und Unsicherheitsausgabe. Erst ein vorab festgelegter Vergleich auf unabhängigen Daten kann zeigen, ob der Hybrid tatsächlich besser ist. Keine neue Bewertung oder Änderung eingefrorener Daten.

## Vergleich der Verfahren
Quellen-IDs siehe [Methodenrecherche](rating_v4_methodenrecherche_20261207.md); Zweck und Verfahren siehe [Einarbeitung](rating_v4_einarbeitung_20261207.md), [Plan](rating_v4_plan_nachtrag4_final_20261205.md) und ../../data/research/chulane_rubric_v4_20261204/final/GUIDE_v4_final.md.

| Ansatz | Vorteil für diesen Zweck | Grenze |
|---|---|---|
| Analytische Rubrik (aktueller Ansatz) | erklärbare Funktion, konkrete Kriterien, reproduzierbare Rechenregel, flächendeckend auch für seltene Karten | Gewichte, Kriteriumsüberlappung, Veto und Skalenabstände sind normativ; gemeinsame Fehler möglich (S1,S7–S17) |
| Holistisches Urteil | erfasst Gesamtgestalt, weniger künstliche Zerlegung | weniger diagnostisch, gemeinsame Rubrik kann auch hier Fehler erzeugen; keine generelle Überlegenheit (S7–S9) |
| Kontextuelle Paarvergleiche | konkrete Wahl zwischen Karten im selben Slot, weniger numerische Kalibrierlast | relative Skala braucht Anker, Kontext und zusammenhängenden Graphen; Reihenfolgeeffekte (S2,S20–S24) |
| Facetten-/Varianzmodelle | schätzen Strenge, Charge, Zeitpunkt und Interaktionen bei geeignetem gekreuztem Design | korrigieren keine gemeinsam falsche Regelinterpretation; latente Eindimensionalität nicht voraussetzen (S12–S14) |
| Nutzungs-/Draftdaten | externes Signal, einfache Holdouts | Preis, Verfügbarkeit, Bekanntheit, anderes Format und Deckbaupräferenz können Proxy verzerren; keine Zieldefinition aus Nutzung (S1–S4) |
| Kontrafaktische Spielsimulation/Playtests | Verhalten bei konkret definiertem Kartentausch, Szenarien und Gegnern | Regeln, Policies, Gegner, Stichprobenvarianz; seltene Karten schwer zu messen, Siegquote allein nicht gleich Urteil (S5,S6) |

Der Zielwert ist ein redaktionelles, kontextspezifisches Urteil und kein kausal identifizierter universeller Karteneffekt. Ein einzelner Score ist nur bei fester Referenzumgebung interpretierbar; Slotbedarf, konkrete Deckliste und Austauschkarte können die Rangfolge verändern. Die additive Formel ist als Entscheidungsindex transparent, jedoch nicht automatisch eine empirisch kalibrierte Intervallskala. Der freie Gesamtwert wird nach den Einzelurteilen vergeben und ist keine unabhängige externe Validierung.

## Prüfplan
Einzelbewertungen vor Adjudikation aus JSONL, Kartentyp/MV aus eingefrorener Eingabe bzw. Ergebnis-Metadaten, eigene Formel und Aggregation; Retest und Fehlersensitivität soweit abrufbar. Gegenprüfungskommentare getrennt von eigenen Befunden. Keine nachträgliche Änderung von Gate-Schwellen.

## Eigene Rohdatenrechnung

Quelle: `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/raterdir/output_fullrun_R{1..3}_{1..58}.jsonl` und `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/retestdir/output_fullrun_retest_R{1..3}_{1..6}.jsonl` @ `6b88c8f2`; Typ, MV und Anker-Schicht aus `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/auswertung/result_fullrun.json` (nur Metadaten; gespeicherte G_ref_pre für Vergleich). Kompakte Rohscore-Extrakte inkl. Git-Blob-SHA, Charge und ursprünglicher Reihenfolge: `rating_v4_verdikt_audit_20261207/scores_00.json` bis `scores_11.json` (je 16 Dateien). Alle Kennzahlen aus Einzel-Scores mit eigener Formel nach Plan in Ganzzahl-Hundertsteln; kein Evaluator. Populations-SD und zusätzlich Stichproben-SD; ICC(2,1) aus zweifaktorieller ANOVA, Spearman aus mittleren Rängen; Differenzen mit numerischer Toleranz 1e-8. Positionsregression unadjustiert auf 1-basierte Position mit zwei Residualdefinitionen (gegen Panel bzw. Mittel der anderen beiden); keine Cluster-Korrektur. Alternativen rein deskriptiv, keine externe Güteprüfung: gleiche Kerngewichte 25%, Mittel/Median der Einzel-G_ref statt Kriterienmedian, G_hol-Median; Bandwechsel an ungerundeten Grenzen 25,45,60,75,90. Hashprüfung nicht durchgeführt.

```json
{
  "files": 192,
  "claims": {
    "full": 6053,
    "retest": 566
  },
  "counts": {
    "full": [
      922,
      922,
      922
    ],
    "retest": [
      93,
      93,
      93
    ]
  },
  "n": 922,
  "n_non": 906,
  "n_retest": 93,
  "panel": {
    "mean": 28.48671,
    "sd_all": 23.58494,
    "sd_non": 22.84741,
    "sd_non_sample": 22.86003,
    "min": 0,
    "max": 100,
    "max_diff_saved": 0,
    "count_ge80": 28
  },
  "icc": 0.98234,
  "pairs": [
    {
      "pair": [
        1,
        2
      ],
      "n": 906,
      "mad": 3.16617,
      "shift": -0.11363,
      "jumps": 5,
      "max": 18.5,
      "rho": 0.97356,
      "jumps_scaled": 3
    },
    {
      "pair": [
        1,
        3
      ],
      "n": 906,
      "mad": 3.03825,
      "shift": -0.16164,
      "jumps": 3,
      "max": 16.35,
      "rho": 0.9751,
      "jumps_scaled": 0
    },
    {
      "pair": [
        2,
        3
      ],
      "n": 906,
      "mad": 3.1468,
      "shift": -0.04801,
      "jumps": 6,
      "max": 21.65,
      "rho": 0.97521,
      "jumps_scaled": 4
    }
  ],
  "range": {
    "sharp": 853,
    "medium": 58,
    "unclear": 11,
    "unclear_cards": [
      [
        "Treasure Hunt",
        17.15
      ],
      [
        "Staggering Insight",
        16.75
      ],
      [
        "Killer Service",
        15.25
      ],
      [
        "Splendid Reclamation",
        18.5
      ],
      [
        "Open the Armory",
        15.15
      ],
      [
        "Culling Dais",
        16.35
      ],
      [
        "Farewell",
        19.65
      ],
      [
        "Spider-Man, Web-Slinger",
        21.65
      ],
      [
        "Duelist's Heritage",
        18.35
      ],
      [
        "Micromancer",
        19.15
      ],
      [
        "Innocuous Researcher",
        17.15
      ]
    ]
  },
  "retest": {
    "n": 93,
    "mad": 2.45323,
    "shift": -0.67043,
    "jumps": 0,
    "max": 10.25,
    "icc": 0.98924,
    "rho": 0.98163
  },
  "alternatives": {
    "equal_core": {
      "n": 922,
      "mad": 0.54441,
      "shift": 0.3878,
      "jumps": 0,
      "max": 3.25,
      "rho": 0.99959,
      "band_changes": 22
    },
    "mean_individual": {
      "n": 922,
      "mad": 0.80987,
      "shift": -0.04107,
      "jumps": 0,
      "max": 4.05,
      "rho": 0.99788,
      "band_changes": 22
    },
    "median_individual": {
      "n": 922,
      "mad": 0.47663,
      "shift": 0.01795,
      "jumps": 0,
      "max": 4.9,
      "rho": 0.99858,
      "band_changes": 12
    },
    "holistic": {
      "n": 922,
      "mad": 4.66318,
      "shift": 1.57294,
      "jumps": 30,
      "max": 28.05,
      "rho": 0.94688,
      "band_changes": 138
    }
  },
  "positions": {
    "R1": {
      "panel_residual": {
        "slope10": -0.20674,
        "t": -1.12722
      },
      "other_mean_residual": {
        "slope10": -0.2386,
        "t": -0.92521
      }
    },
    "R2": {
      "panel_residual": {
        "slope10": 0.14852,
        "t": 0.71345
      },
      "other_mean_residual": {
        "slope10": 0.20397,
        "t": 0.73245
      }
    },
    "R3": {
      "panel_residual": {
        "slope10": 0.58401,
        "t": 3.09224
      },
      "other_mean_residual": {
        "slope10": 0.92366,
        "t": 3.54568
      }
    }
  },
  "by_type": {
    "land": {
      "n": 65,
      "icc": 0.98454,
      "sd": 22.40118,
      "hol": {
        "n": 65,
        "mad": 4.29692,
        "shift": 2.84923,
        "jumps": 2,
        "max": 20
      }
    },
    "kreatur": {
      "n": 478,
      "icc": 0.98482,
      "sd": 23.32911,
      "hol": {
        "n": 478,
        "mad": 4.50188,
        "shift": 1.95209,
        "jumps": 15,
        "max": 22.6
      }
    },
    "nicht_kreatur": {
      "n": 379,
      "icc": 0.98008,
      "sd": 22.80262,
      "hol": {
        "n": 379,
        "mad": 4.92942,
        "shift": 0.87586,
        "jumps": 13,
        "max": 28.05
      }
    }
  },
  "criterion_corr": {
    "K1": {
      "K1": 1,
      "K2": 0.89749,
      "K3": 0.4996,
      "K4": 0.90217,
      "K5": 0.9547,
      "N_risk": -0.05029
    },
    "K2": {
      "K1": 0.89749,
      "K2": 1,
      "K3": 0.49808,
      "K4": 0.86271,
      "K5": 0.94383,
      "N_risk": -0.27414
    },
    "K3": {
      "K1": 0.4996,
      "K2": 0.49808,
      "K3": 1,
      "K4": 0.46437,
      "K5": 0.52169,
      "N_risk": -0.14163
    },
    "K4": {
      "K1": 0.90217,
      "K2": 0.86271,
      "K3": 0.46437,
      "K4": 1,
      "K5": 0.88487,
      "N_risk": -0.19449
    },
    "K5": {
      "K1": 0.9547,
      "K2": 0.94383,
      "K3": 0.52169,
      "K4": 0.88487,
      "K5": 1,
      "N_risk": -0.14237
    },
    "N_risk": {
      "K1": -0.05029,
      "K2": -0.27414,
      "K3": -0.14163,
      "K4": -0.19449,
      "K5": -0.14237,
      "N_risk": 1
    }
  },
  "splits": {
    "R3early": {
      "n": 368,
      "icc": 0.98394,
      "R3_vs_R1": {
        "n": 368,
        "mad": 2.99959,
        "shift": 0.05938,
        "jumps": 0,
        "max": 13
      },
      "R3_vs_R2": {
        "n": 368,
        "mad": 3.10041,
        "shift": 0.13084,
        "jumps": 3,
        "max": 21.65
      }
    },
    "R3late": {
      "n": 554,
      "icc": 0.98343,
      "R3_vs_R1": {
        "n": 554,
        "mad": 3.01236,
        "shift": -0.31273,
        "jumps": 3,
        "max": 16.35
      },
      "R3_vs_R2": {
        "n": 554,
        "mad": 3.13114,
        "shift": -0.17013,
        "jumps": 3,
        "max": 19.65
      }
    }
  },
  "retest_by_rater": [
    {
      "r": 1,
      "n": 93,
      "mad": 3.2086,
      "shift": -0.7871,
      "jumps": 1,
      "max": 16
    },
    {
      "r": 2,
      "n": 93,
      "mad": 3.19677,
      "shift": -0.43011,
      "jumps": 1,
      "max": 15
    },
    {
      "r": 3,
      "n": 93,
      "mad": 3.72849,
      "shift": -1.25645,
      "jumps": 3,
      "max": 17.05
    }
  ],
  "identical_vectors": 12
}
```

## Eigene Nachrechnung Anker, Dominanz, externer Nutzungsabgleich und erweiterte Sensitivität

Aus Hauptlauf-Rohscores (Extrakte 00–10) wie oben; Anker- und Paar-Definitionen `data/research/chulane_rubric_v4_20261204/final/anchors_v4_final.json`, `data/research/chulane_rubric_v4_20261204/final/dominance_pairs_v4_final.json`. Externes Kriterium `data/research/chulane_decklist_inclusion_20261112.csv` (gefiltert source=edhrec, bracket=3, normalisierte Namen, Front-Fallback), Altwert gemäß vorgeschriebenem eingefrorenem `data/research/chulane_rubric_v2_20261118/second_run_full_20261122/pooled.jsonl` (H_pooled als Baseline, nicht neu aus alten Einzelratings aggregiert). Eigene Spearman-Berechnung mit mittleren Rängen. G11-Definition: maximaler Share pro Name, nicht gematchte Karten als 0. Sensitivität: Mittel statt Maximum sowie Ausschluss nicht gematchter Karten. Paired-Bootstrap 2.000 Ziehungen auf Kartenebene, LCG-Seed 20261207, empirische Quantile; kein exakter Nachbau des Bootstrap-RNG des Projekts. Die alternativen Formeln sind bewusst explorativ und nicht auf dem Holdout ausgewählt. No-synergy/no-risk/no-veto isolieren Komponenten; half/double skalieren positive/negative Synergie und Risiko gemeinsam, alle anderen Regeln unverändert. Kein neuer Ratinglauf.

```json
{
  "anchor": {
    "n": 16,
    "mae": 2.96875,
    "max": 10
  },
  "dominance": {
    "n": 16,
    "inversions": 0,
    "min_margin": 16.95
  },
  "usage": {
    "max_zero": {
      "n": 922,
      "old": 0.60947,
      "current": 0.64827,
      "holistic": 0.69623,
      "mean_individual": 0.64782,
      "median_individual": 0.64835,
      "equal_core": 0.64645,
      "no_synergy": 0.66602,
      "no_risk": 0.66194,
      "no_veto": 0.64827,
      "half_synergy_risk": 0.66718,
      "double_synergy_risk": 0.62725
    },
    "max_matched_only": {
      "n": 414,
      "old": 0.48253,
      "current": 0.61592,
      "holistic": 0.66075,
      "mean_individual": 0.61652,
      "median_individual": 0.61444,
      "equal_core": 0.61648,
      "no_synergy": 0.61247,
      "no_risk": 0.63703,
      "no_veto": 0.61592,
      "half_synergy_risk": 0.62897,
      "double_synergy_risk": 0.58973
    },
    "mean_zero": {
      "n": 922,
      "old": 0.60947,
      "current": 0.64827,
      "holistic": 0.69623,
      "mean_individual": 0.64782,
      "median_individual": 0.64835,
      "equal_core": 0.64645,
      "no_synergy": 0.66602,
      "no_risk": 0.66194,
      "no_veto": 0.64827,
      "half_synergy_risk": 0.66718,
      "double_synergy_risk": 0.62725
    },
    "mean_matched_only": {
      "n": 414,
      "old": 0.48253,
      "current": 0.61592,
      "holistic": 0.66075,
      "mean_individual": 0.61652,
      "median_individual": 0.61444,
      "equal_core": 0.61648,
      "no_synergy": 0.61247,
      "no_risk": 0.63703,
      "no_veto": 0.61592,
      "half_synergy_risk": 0.62897,
      "double_synergy_risk": 0.58973
    },
    "bootstrap_2000_delta_max_zero": [
      0.0081,
      0.07025
    ]
  },
  "concordance": {
    "n": 922,
    "pooled": 0.81598,
    "R2": 0.85995,
    "mad": 10.2699
  },
  "sensitivity": {
    "current": {
      "mad": 0,
      "max": 0,
      "ge15": 0,
      "rho": 1,
      "band_changes": 0
    },
    "holistic": {
      "mad": 4.66318,
      "max": 28.05,
      "ge15": 30,
      "rho": 0.94688,
      "band_changes": 138
    },
    "mean_individual": {
      "mad": 0.80987,
      "max": 4.05,
      "ge15": 0,
      "rho": 0.99788,
      "band_changes": 22
    },
    "median_individual": {
      "mad": 0.47663,
      "max": 4.9,
      "ge15": 0,
      "rho": 0.99858,
      "band_changes": 12
    },
    "equal_core": {
      "mad": 0.54441,
      "max": 3.25,
      "ge15": 0,
      "rho": 0.99959,
      "band_changes": 22
    },
    "no_synergy": {
      "mad": 2.6378,
      "max": 20,
      "ge15": 7,
      "rho": 0.9781,
      "band_changes": 94
    },
    "no_risk": {
      "mad": 4.59273,
      "max": 13.5,
      "ge15": 0,
      "rho": 0.99121,
      "band_changes": 160
    },
    "no_veto": {
      "mad": 0,
      "max": 0,
      "ge15": 0,
      "rho": 1,
      "band_changes": 0
    },
    "half_synergy_risk": {
      "mad": 2.58693,
      "max": 16.75,
      "ge15": 1,
      "rho": 0.99118,
      "band_changes": 68
    },
    "double_synergy_risk": {
      "mad": 4.01161,
      "max": 23.7,
      "ge15": 6,
      "rho": 0.98319,
      "band_changes": 109
    }
  }
}
```

## Ergänzende Diagnose: lokale Auflösung, holistischer Vergleich und Regelclaim-Stichprobe

Erneut aus allen Rohscore-Extraktionen. Lokale ICCs konditionieren auf das nachträgliche Panelband und sind deskriptiv (Range Restriction und Selektionswirkung); kein neues Gate. Top-N als reine Rangdiagnose, keine Deckempfehlung (bei Gleichstand Oracle-ID). Anker-MAE des freien Urteils nur gegen die für die Formel festgelegten numerischen Ankerziele; keine unabhängige Bevorzugung eines Verfahrens. Audit-Zählung aus einzelnen Audit-Einträgen, keine neue Vollprüfung ihrer semantischen Urteile. Zwei gezielt ausgewählte falsche Claims zusätzlich direkt in Eingabe/Ausgabe R3:39 und R3:32 @ 6b88c8f2 gelesen (keine repräsentative Stichprobe).

```json
{
  "non_anchor_range": {
    "min": 0,
    "max": 97.4,
    "ge80": 22
  },
  "holistic": {
    "icc": 0.97732,
    "retest_icc": 0.98725,
    "retest_diff": {
      "n": 93,
      "mad": 1.72043,
      "shift": -0.64516,
      "jumps": 1,
      "max": 15
    },
    "anchor_mae_vs_formula_targets": 3.53125,
    "dominance_inversions_or_ties": 0,
    "top_30_overlap": 24,
    "top_60_overlap": 54,
    "top_100_overlap": 90
  },
  "local": {
    "0-25": {
      "n": 490,
      "icc": 0.86849,
      "panel_sd": 7.01853,
      "mean_pair_mad": 2.6149,
      "span_ge15": 4
    },
    "25-45": {
      "n": 201,
      "icc": 0.73381,
      "panel_sd": 5.67047,
      "mean_pair_mad": 3.64196,
      "span_ge15": 4
    },
    "45-60": {
      "n": 121,
      "icc": 0.48905,
      "panel_sd": 4.09654,
      "mean_pair_mad": 3.99807,
      "span_ge15": 3
    },
    "60-75": {
      "n": 58,
      "icc": 0.57246,
      "panel_sd": 4.49766,
      "mean_pair_mad": 3.99828,
      "span_ge15": 0
    },
    "75-101": {
      "n": 36,
      "icc": 0.82485,
      "panel_sd": 5.5575,
      "mean_pair_mad": 2.64074,
      "span_ge15": 0
    },
    "45-101": {
      "n": 215,
      "icc": 0.92277,
      "panel_sd": 12.28383,
      "mean_pair_mad": 3.77085,
      "span_ge15": 3
    }
  },
  "card_type_contrast": [
    {
      "pair": [
        1,
        2
      ],
      "contrast": -0.62439,
      "contrast_sd": -0.02733,
      "z": 2.00994
    },
    {
      "pair": [
        1,
        3
      ],
      "contrast": 0.00424,
      "contrast_sd": 0.00019,
      "z": 0.01466
    },
    {
      "pair": [
        2,
        3
      ],
      "contrast": 0.62863,
      "contrast_sd": 0.02751,
      "z": 2.00881
    }
  ],
  "claim_audit_counts": {
    "correct": 76,
    "imprecise": 2,
    "wrong": 2
  },
  "wrong_examples": [
    {
      "card": "Refute",
      "span": 4.4,
      "panel": 50.35,
      "rater_scores": [
        48.45,
        50.6,
        52.85
      ]
    },
    {
      "card": "Spirit Mantle",
      "span": 6.75,
      "panel": 13.05,
      "rater_scores": [
        13.05,
        19.8,
        13.05
      ]
    }
  ]
}
```

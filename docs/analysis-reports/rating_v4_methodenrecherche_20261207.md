# Methodenrecherche zur kontextspezifischen Kartenbewertung (Schritt 2)
Refs #2108. Nachträgliche Sicherung des übergebenen Deep-Research-Berichts vom 07.12.2026, verdichtet mit dessen Quellen. Originaldatei lokal nicht verfügbar; keine byteidentische Kopie. Kein Vergleich mit dem Projektverfahren.

## Konstrukt und direkte Spiel-Literatur
Der funktionale Beitrag zu einem bestimmten Deck- und Mehrspielerplan ist ein kontextabhängiges Konstrukt, kein Preis-, Popularitäts- oder allgemeines Stärkeranking. Projektquellen: rating_v4_einarbeitung_20261207.md, rating_v4_plan_nachtrag4_final_20261205.md, ../../data/research/chulane_rubric_v4_20261204/final/GUIDE_v4_final.md. Validität betrifft die intendierte Interpretation und Nutzung, nicht bloß Reproduzierbarkeit [S1].
Kontextuelle Präferenzmodelle vergleichen zwei Erweiterungen eines teilweise gebauten Decks; Wert hängt von anderen Karten ab und ist nicht schlicht additiv [S2]. Gelernte Kartenrepräsentationen können Draftentscheidungen und Deckleistung vorhersagen und gegen externe Kriterien bzw. Baselines geprüft werden [S3, S4]. Selbstspiel, Reinforcement-Learning und evolutionäre Deckoptimierung bewerten Auswahlpolitiken durch Spielresultate; Fitness ist stochastisch und simulationsabhängig [S5, S6]. Simulator, Gegner, Policy und Stichprobe beeinflussen die Schätzung. Menschliche Präferenz, beobachtete Leistung und kontrafaktischer Marginalbeitrag sind verschiedene Zielgrößen. Keine direkte Übertragung von Draft auf den konkreten Vierertisch belegt.

## Rubriken, Expertenurteile und Aggregation (übertragene Evidenz)
Analytische Rubriken zerlegen Urteile und erleichtern Fehlerdiagnose; holistische Urteile benötigen weniger Einzelentscheidungen und erfassen Gesamtgestalt. Keine generelle Überlegenheit eines Rubriktyps, Kriterienqualität und Anwendung sind entscheidend [S7–S9]. ICC nach Modell, Einzel-/Mittelwert und absoluter Übereinstimmung vs. Konsistenz auswählen; reine Rangkorrelation übersieht Niveauverschiebungen. Differenzanalyse und Konfidenzintervalle ergänzen; ICC hängt von Objektstreuung ab [S10, S11]. Generalisierbarkeitstheorie zerlegt Varianz nach Objekt, Rater, Dimension, Zeitpunkt, Charge und Interaktionen, soweit das Design diese identifiziert. Facettenbasierte latente Messmodelle diagnostizieren Raterstrenge und Objekte [S12–S14]. 
Mittelwerte nutzen alle Urteile, sind ausreißerempfindlich; Median robuster, kann informative Extremurteile verwerfen. Kein allgemeingültiger Gewinner [S15, S16]. Unabhängige und diverse Fehler begünstigen Aggregation; gemeinsame systematische Fehler bleiben [S17]. Leistungsgewichtung benötigt unabhängige Kalibrierfragen und Out-of-sample-Prüfung; diese Literatur stammt insbesondere aus probabilistischer Expertenbefragung [S18, S19].

## Paarvergleiche und Skalen
Relative Paarurteile können mit probabilistischen Vergleichsmodellen auf latente Skalen abgebildet werden. Vergleichsgraph, Stichprobe, Adaptivität, Split-half und Skalentrennungsreliabilität sind relevant [S20]. Vollständiger Paaraufwand wächst quadratisch; Positionseffekte sind zu prüfen [S20, S23]. Konsistenz ist kein Validitätsbeweis [S21]. Verbale Kategorien werden nicht zwangsläufig gleich numerisch verstanden; Skalenabbildungen beeinflussen Prioritäten [S22].

## Daten, Simulation und automatisierte Ratende
Holdouts liefern externe Vorhersageevidenz für die gewählte Zielvariable, deren Bezug zum Konstrukt begründet werden muss [S1–S6]. Kontrollierte Kartentauschsimulationen sind denkbar; wiederholte Läufe, gepaarte Zufallskeime, dokumentierte Policies und Gegnerverteilungen begrenzen Zufalls- und Designkonfundierung (methodische Folgerung aus S5/S6).
Automatisierte sprachbasierte Ratende zeigen in anderen Domänen Positionseffekte in Paarurteilen und bei Rubrikoptionen [S23, S24]. Hohe Retest-Stabilität kann mit Bias koexistieren; rohe Übereinstimmung kann chance-korrigierte Maße überschätzen [S25, Preprint]. Ausführlichkeit und aufgabenspezifische Biases getrennt prüfen [S26, S27]. Bei echter Mehrdeutigkeit kann eine erzwungene Einzelantwort Validierung verzerren [S28].

## Validierungslogik
Konstrukt und Zweck, Inhalt, Antwortprozess, interne Struktur, externe Beziehungen und Nutzungskonsequenzen dokumentieren [S1, S8]. Interrater/Retest mit absoluter Übereinstimmung, Rangstabilität, absoluten Differenzen, Intervallen und Differenzgrenzen ergänzen [S10–S12]. Kalibrier-/Ankerfälle getrennt von Holdouts; Gewichte und Schwellen nicht am späteren Test optimieren [S18, S19]. Known-case-, Dominanz- und Invarianztests als interne Folgerichtigkeitsprüfungen, nicht Ersatz externer Evidenz [S1, S13, S14; Übertragung]. Protokoll, Rubrik, Eingaben, Reihenfolge, Aggregation, Rohurteile und Abweichungen versionieren [S1]. Keine direkte Vergleichsstudie für genau dieses Bewertungsziel im Recherchebericht.

## Quellen (neutrale IDs)
S1 — Standards for Educational and Psychological Testing (2014), Kap. 1, Standard 1.0: https://www.testingstandards.net/uploads/7/6/6/4/76643089/standards_2014edition.pdf#page=33
S2 — Predicting Human Card Selection in Magic: The Gathering with Contextual Preference Ranking (2021): https://arxiv.org/abs/2105.11864
S3 — Drafting Magic: The Gathering With High-Dimensional Card Embeddings (2025): https://xplorestaging.ieee.org/document/11303589
S4 — Predicting Drafted Deck Strength for Magic: the Gathering (2026, Preprint): https://arxiv.org/abs/2607.04782
S5 — Exploring reinforcement learning approaches for drafting in collectible card games (2023): https://www.sciencedirect.com/science/article/pii/S1875952122000490
S6 — Evolutionary Approach to Collectible Arena Deckbuilding using Active Card Game Genes (2020): https://doi.org/10.1109/CEC48606.2020.9185755
S7 — Appropriate Criteria: Key to Effective Rubrics (2018): https://doi.org/10.3389/feduc.2018.00022
S8 — Formative Assessment of Social-Emotional Skills Using Rubrics: A Review of Knowns and Unknowns (2021): https://doi.org/10.3389/feduc.2021.687661
S9 — Assessing the Quality of Argumentative Texts: Examining the General Agreement Between Different Rating Procedures and Exploring Inferences of (Dis)agreement Cases (2022): https://doi.org/10.3389/feduc.2022.784261
S10 — A Guideline of Selecting and Reporting Intraclass Correlation Coefficients for Reliability Research (2016): https://doi.org/10.1016/j.jcm.2016.02.012
S11 — Measuring agreement in method comparison studies (1999): https://doi.org/10.1177/096228029900800204
S12 — Generalizability theory: A practical guide to study design, implementation, and interpretation (2014): https://doi.org/10.1016/j.jsp.2013.11.008
S13 — Vergleich von Generalisierbarkeitstheorie und facettenbasierter Messung (2009, Titel anonymisiert): https://pubmed.ncbi.nlm.nih.gov/19934528/
S14 — A systematic review of methods for evaluating rating quality in language assessment (2018): https://doi.org/10.1177/0265532216686999
S15 — Aggregating predictions from experts: A review of statistical methods, experiments, and applications (2020 online): https://doi.org/10.1002/wics.1514
S16 — Mathematically aggregating experts' predictions of possible futures (2021): https://doi.org/10.1371/journal.pone.0256919 ; A universal method for evaluating the quality of aggregators: https://doi.org/10.1017/S1930297500006094
S17 — Does discussion make crowds any wiser? (2022): https://doi.org/10.1016/j.cognition.2021.104912
S18 — Cross validation for the classical model of structured expert judgment (2017): https://doi.org/10.1016/j.ress.2017.02.003
S19 — Reviewing the evidence: expert selection, level of elicitation, fitting and pooling: https://www.ncbi.nlm.nih.gov/books/NBK571048/
S20 — Comparative judgement, Analyse von 101 Datensätzen (2025), Behavior Research Methods 57:222: https://doi.org/10.3758/s13428-025-02744-w
S21 — On using pairwise comparison in the analytic hierarchy process: Validity is goal while consistency is means (2023): https://www.sciencedirect.com/science/article/pii/S002002552301215X
S22 — Evaluating scales for pairwise comparisons (2022 online): https://doi.org/10.1007/s10479-022-04682-8
S23 — Judging the Judges: A Systematic Study of Position Bias in LLM-as-a-Judge (2024): https://arxiv.org/abs/2406.07791
S24 — Am I More Pointwise or Pairwise? Revealing Position Bias in Rubric-Based LLM-as-a-Judge (2026, Preprint): https://arxiv.org/abs/2602.02219
S25 — Reliability without Validity: A Systematic, Large-Scale Evaluation of LLM-as-a-Judge Models Across Agreement, Consistency, and Bias (2026, Preprint): https://arxiv.org/abs/2606.19544
S26 — Verbosity Bias in Preference Labeling by Large Language Models (2023): https://arxiv.org/abs/2310.10076
S27 — Mitigating the Bias of Large Language Model Evaluation (2024): https://arxiv.org/abs/2409.16788
S28 — Validating LLM-as-a-Judge Systems under Rating Indeterminacy (2025): https://proceedings.neurips.cc/paper_files/paper/2025/file/a309239c11a28c597d050bd4a1752d32-Paper-Conference.pdf

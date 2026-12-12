"""Negativ-/Positivtests B2-Validator. Jeder Negativtest mutiert genau eine
Eigenschaft des Referenzdatensatzes und führt die mutierte Zeile aus.
Zuordnung: #2325-P1-1 Kontext/Snapshot, P1-2 Null-Semantik, P1-3
Reproduzierbarkeit, P1-4 Dedup/Lineage, P1-5 Sensitivität = dieselbe Funktion.
Lauf: python3 -m unittest -v  (oder pytest) in diesem Verzeichnis.
"""
import copy
import inspect
import math
import unittest

from ccer_validator import (Config, SnapshotConflict, ValidationError,
                            evaluate, round5_half_up)

CARD = "11111111-1111-4111-8111-111111111111"
CMD = "22222222-2222-4222-8222-222222222222"
CMD2 = "33333333-3333-4333-8333-333333333333"
DIG = "sha256:" + "a" * 64
DIG2 = "sha256:" + "b" * 64
CONFIG = Config(quality_table=(("matched-good", 0.5), ("matched-weak", 0.25)))


def _base(channel, source, lineage):
    return {"channel": channel, "oracle_id": CARD, "digest": DIG,
            "source": source, "family": {"U": "usage", "P": "playgroup-matched",
                                         "Q": "guide"}[channel],
            "lineage": lineage,
            "snapshot": {"id": f"snap-{source}", "seq": 7, "digest": DIG2},
            "commander": [CMD], "bracket": 3,
            "strategy": {"id": "value", "version": "1"}, "pod_size": 4,
            "retrieved_at": "2026-12-12T00:00:00Z",
            "eligibility": {"declared": True, "reason_code": None}}


def sig_u(source="edhrec-usage", lineage="lin-u", num=100, den=200, eff=200,
          proven=True, **over):
    s = _base("U", source, lineage)
    s.update(num=num, den=den, effective_n=eff, p_role=0.20,
             # p_role aus demselben Snapshot wie das Signal (§5.1)
             p_role_provenance={"taxonomy_version": "roles/1",
                                "source": "role-registry",
                                "snapshot_id": f"snap-{source}"},
             cohort_brackets=[3], explicit_row=True,
             selection_opportunity={
                 "denominator_complete": proven, "card_was_selectable": proven,
                 "absence_is_observed_zero": proven, "proven": proven})
    s.update(over)
    return s


def sig_p(source="playgroup", lineage="lin-p", wins_with=165, games_with=300,
          wins_without=135, games_without=300, **over):
    s = _base("P", source, lineage)
    s.update(num=wins_with + wins_without, den=games_with + games_without,
             effective_n=min(games_with, games_without),
             wins_with=wins_with, games_with=games_with,
             wins_without=wins_without, games_without=games_without,
             distinct_decks=40, distinct_pilots=30, max_pilot_share=0.10,
             method="MATCHED_WINRATE", quality_class="matched-good")
    s.update(over)
    return s


def sig_q(source="guide-a", lineage="lin-qa", group="grp-a",
          assessment="RECOMMENDED", **over):
    s = _base("Q", source, lineage)
    qi = {"RECOMMENDED": 2, "CONDITIONAL": 1, "NEUTRAL_EXPLICIT": 0,
          "CONDITIONAL_CUT": -1, "RECOMMENDED_CUT": -2}.get(assessment, 0)
    s.update(num=qi, den=2, effective_n=1, assessment=assessment,
             independence_group=group)
    s.update(over)
    return s


def reference_signals():
    return [sig_u(), sig_p(), sig_q(),
            sig_q("guide-b", "lin-qb", "grp-b")]


def manifest_for(signals, cohort_kind="COMPLETE_LIST_COHORT", seq=None,
                 digest=None, drop_sources=(), drop_lineages=(), drop_groups=()):
    sources, seen = [], set()
    for s in signals:
        src = s["source"].strip().casefold().replace("_", "-").replace(" ", "-")
        if src in seen or src in drop_sources:
            continue
        seen.add(src)
        snap = dict(s["snapshot"])
        if seq is not None:
            snap["seq"] = seq
        if digest is not None:
            snap["digest"] = digest
        sources.append({"source": s["source"], "family": s["family"],
                        "channel": s["channel"],
                        "method": s.get("method", "AGGREGATE"),
                        "cohort_kind": cohort_kind, "snapshot": snap})
    lineages = sorted({s["lineage"] for s in signals} - set(drop_lineages))
    groups = sorted({s["independence_group"] for s in signals
                     if s["channel"] == "Q"} - set(drop_groups))
    return {"freeze_id": CONFIG.freeze_id, "sources": sources,
            "registries": {"lineages": lineages, "independence_groups": groups}}


def record(signals, h=65, **over):
    r = {"schema_id": "ccer-v3-hybrid", "schema_version": "2.0.0",
         "freeze_id": CONFIG.freeze_id, "card_oracle_id": CARD,
         "card_digest": DIG, "commander_oracle_ids": [CMD],
         "commander_digest": DIG2, "bracket": 3,
         "strategy": {"id": "value", "version": "1"}, "pod_size": 4,
         "h": h, "signals": signals}
    r.update(over)
    return r


def run(signals, h=65, config=CONFIG, manifest=None, **rec_over):
    if manifest is None:
        manifest = manifest_for(signals)
        if config.freeze_id != CONFIG.freeze_id:
            manifest["freeze_id"] = config.freeze_id
    rec = record(signals, h=h, **rec_over)
    if config.freeze_id != CONFIG.freeze_id:
        rec["freeze_id"] = config.freeze_id
    return evaluate(rec, config, manifest)


def declared(s, value):
    s["eligibility"] = {"declared": value, "reason_code": None}
    return s


def reasons(result):
    return [a["reason"] for a in result["signals"]]


class TestPositiv(unittest.TestCase):
    def test_reference_complete(self):
        r = run(reference_signals())
        self.assertAlmostEqual(r["u"], 0.895, places=3)   # Finalvertrag §5.4
        self.assertAlmostEqual(r["p"], 0.100, places=3)   # §6.3
        self.assertAlmostEqual(r["q"], 0.500, places=9)   # §7.3 [+1,+1]
        self.assertAlmostEqual(r["delta"], 1.5 * r["u"] + 2.0 * r["p"] + 0.5 * r["q"],
                               places=12)
        self.assertEqual((r["g"], r["g_status"]), (65.0, "COMPLETE"))
        self.assertEqual(r["state_counts"], {"observed": 4, "joined": 4,
                                             "admissible": 4, "contributing": 4})

    def test_half_up_ties_no_bankers(self):
        self.assertEqual(round5_half_up(62.5), 65.0)
        self.assertEqual(round5_half_up(57.5), 60.0)
        self.assertEqual(round5_half_up(62.49), 60.0)
        self.assertEqual(round5_half_up(0.0), 0.0)

    def test_cap_clip(self):
        cfg = Config(freeze_id="SENS-CAP", weights=(10.0, 0.0, 0.0),
                     quality_table=CONFIG.quality_table)
        r = run([sig_u()], config=cfg)
        self.assertEqual(r["delta"], 4.0)
        cfg_neg = Config(freeze_id="SENS-CAP-NEG", weights=(-10.0, 0.0, 0.0),
                         quality_table=CONFIG.quality_table)
        self.assertEqual(run([sig_u()], config=cfg_neg)["delta"], -4.0)

    def test_u_negative_and_neutral_with_selection_proof(self):
        r = run([sig_u(num=20, den=200, eff=200)])
        self.assertAlmostEqual(r["u"], -0.185, places=3)
        self.assertEqual(r["channel_status"]["U"], "NEGATIVE")
        r = run([sig_u(num=40, den=200, eff=200)])
        self.assertEqual((r["u"], r["delta"]), (0.0, 0.0))  # gemessen neutral
        self.assertEqual(r["g_status"], "PARTIAL")

    def test_boundaries_inclusive(self):
        r = run([sig_u(num=50, den=100, eff=100)])          # effective_n=100
        self.assertIsNotNone(r["u"])
        r = run([sig_p(max_pilot_share=0.15)])              # 300/Arm, 0.15 exakt
        self.assertIsNotNone(r["p"])

    def test_q_mixed_sign_formula(self):
        r = run([sig_q(), sig_q("guide-b", "lin-qb", "grp-b", "RECOMMENDED_CUT")])
        self.assertEqual((r["q"], r["delta"], r["mixed_sign"]), (0.0, 0.0, True))
        self.assertEqual(r["g"], 65.0)                      # gemessen, nicht BLIND


class TestNegativP11KontextSnapshot(unittest.TestCase):
    def test_neg01_context_factor_field_rejected(self):
        s = sig_q(pod_size=8)
        s["context_factor"] = 1.0
        with self.assertRaises(ValidationError):
            run([s], pod_size=8)

    def test_neg02_caller_claim_fields_rejected(self):
        for field, value in (("quality", 0.9), ("reliability_factor", True),
                             ("price", 1.0), ("simulation", 0.5)):
            s = sig_u()
            s[field] = value
            with self.subTest(field=field), self.assertRaises(ValidationError):
                run([s])

    def test_neg03_pod_mismatch_not_joined_no_transfer(self):
        s = declared(sig_q(pod_size=4), False)
        r = run([s], pod_size=8)
        self.assertEqual((r["delta"], r["g"], r["g_status"]), (None, None, "BLIND_ONLY"))
        self.assertIn("NOT_JOINED_POD", reasons(r))

    def test_neg04_bracket_null_and_strategy_version_not_joined(self):
        for over, code in (({"bracket": None}, "NOT_JOINED_BRACKET"),
                           ({"strategy": {"id": "value", "version": "2"}},
                            "NOT_JOINED_STRATEGY"),
                           ({"strategy": None}, "NOT_JOINED_STRATEGY"),
                           ({"commander": [CMD2]}, "NOT_JOINED_COMMANDER")):
            s = declared(sig_u(**over), False)
            with self.subTest(code=code):
                r = run([s])
                self.assertIsNone(r["delta"])
                self.assertIn(code, reasons(r))

    def test_neg05_aggregate_pod_and_pooled_brackets(self):
        with self.assertRaises(ValidationError):
            run([sig_u(pod_size="4-8")])
        s = declared(sig_u(cohort_brackets=[3, 4]), False)
        r = run([s])
        self.assertIsNone(r["delta"])
        self.assertIn("INELIGIBLE_POOLED_BRACKET", reasons(r))

    def test_neg06_snapshot_stale_and_unfrozen(self):
        s = declared(sig_u(), False)
        r = run([s], manifest=manifest_for([s], seq=8))     # Signal älter
        self.assertIn("INADMISSIBLE_SNAPSHOT_STALE", reasons(r))
        self.assertIsNone(r["delta"])
        s = declared(sig_u(), False)
        r = run([s], manifest=manifest_for([s], seq=6))     # Signal neuer
        self.assertIn("INADMISSIBLE_SNAPSHOT_UNFROZEN", reasons(r))

    def test_neg07_snapshot_conflict_aborts_run(self):
        s = sig_u()
        with self.assertRaises(SnapshotConflict):
            run([s], manifest=manifest_for([s], digest=DIG))  # gleicher Seq

    def test_neg08_unknown_source_lineage_group(self):
        s = declared(sig_u(), False)
        r = run([s], manifest=manifest_for([s], drop_sources={"edhrec-usage"}))
        self.assertIn("UNKNOWN_SOURCE", reasons(r))
        s = declared(sig_u(), False)
        r = run([s], manifest=manifest_for([s], drop_lineages={"lin-u"}))
        self.assertIn("UNKNOWN_LINEAGE", reasons(r))
        qs = [declared(sig_q(), False), sig_q("guide-b", "lin-qb", "grp-b")]
        r = run(qs, manifest=manifest_for(qs, drop_groups={"grp-a"}))
        self.assertIn("UNKNOWN_INDEPENDENCE_GROUP", reasons(r))
        self.assertIsNone(r["q"])                           # nur 1 zählt

    def test_neg09_eligibility_mismatch_fail_closed(self):
        s = sig_u(num=10, den=50, eff=50)                   # declared=True lügt
        r = run([s])
        self.assertIn("ELIGIBILITY_MISMATCH", reasons(r))
        self.assertIsNone(r["delta"])

    def test_neg10_strict_types_no_clamping(self):
        for over in ({"num": True}, {"num": "100"}, {"num": 300},
                     {"effective_n": 300}, {"p_role": math.nan},
                     {"p_role": math.inf}):
            with self.subTest(over=over), self.assertRaises(ValidationError):
                run([sig_u(**over)])

    def test_neg11_freeze_mismatch_and_h_raster(self):
        with self.assertRaises(ValidationError):
            run(reference_signals(), freeze_id="OTHER/9.9.9")
        with self.assertRaises(ValidationError):
            run(reference_signals(), h=62.5)                # nicht still 65


class TestNegativP12NullSemantik(unittest.TestCase):
    def test_neg12_empty_signals_blind_only(self):
        r = run([])
        self.assertEqual((r["h"], r["delta"], r["g"], r["g_status"]),
                         (65, None, None, "BLIND_ONLY"))

    def test_neg13_censored_zero_alone_blind_only(self):
        s = sig_u(num=0, den=1000, eff=1000, proven=False)
        r = run([s], manifest=manifest_for([s], cohort_kind="AGGREGATE"))
        self.assertEqual(r["channel_status"]["U"], "CENSORED_ZERO")
        self.assertEqual((r["delta"], r["g"], r["g_status"]), (None, None, "BLIND_ONLY"))
        self.assertEqual(r["state_counts"]["admissible"], 1)
        self.assertEqual(r["state_counts"]["contributing"], 0)

    def test_neg14_negative_u_without_selection_proof_censored(self):
        s = sig_u(num=20, den=200, eff=200, proven=False)
        r = run([s], manifest=manifest_for([s], cohort_kind="AGGREGATE"))
        self.assertEqual(r["channel_status"]["U"], "CENSORED_ZERO")
        self.assertIsNone(r["delta"])                       # kein negatives U

    def test_neg15_missing_row_is_not_zero(self):
        s = declared(sig_u(num=0, den=1000, eff=1000, explicit_row=False), False)
        r = run([s])
        self.assertIn("MISSING_ROW", reasons(r))
        self.assertIsNone(r["delta"])

    def test_neg16_insufficient_gates_are_null_not_zero(self):
        cases = [declared(sig_u(num=50, den=99, eff=99), False),
                 declared(sig_p(wins_with=150, games_with=299), False),
                 declared(sig_p(max_pilot_share=None), False),
                 declared(sig_p(max_pilot_share=0.16), False),
                 declared(sig_p(distinct_decks=24), False),
                 declared(sig_p(distinct_pilots=19), False)]
        for s in cases:
            with self.subTest(channel=s["channel"], reason=s):
                r = run([s])
                self.assertIsNone(r["delta"])
                self.assertEqual(r["g_status"], "BLIND_ONLY")

    def test_neg17_descriptive_p_and_quality_cap(self):
        s = declared(sig_p(method="CAST_VS_LIBRARY"), False)
        r = run([s])
        self.assertIn("DESCRIPTIVE_ONLY", reasons(r))
        self.assertIsNone(r["p"])
        cfg = Config(freeze_id="SENS-QCAP",
                     quality_table=(("matched-good", 0.51),))
        s = declared(sig_p(), False)
        r = run([s], config=cfg)
        self.assertIn("QUALITY_CAP_EXCEEDED", reasons(r))   # kein Clamp auf 0.5
        s = declared(sig_p(quality_class="unknown-class"), False)
        self.assertIn("UNKNOWN_QUALITY_CLASS", reasons(run([s])))

    def test_neg18_single_guide_insufficient_sources(self):
        r = run([sig_q()])
        self.assertEqual((r["q"], r["delta"], r["g_status"]),
                         (None, None, "BLIND_ONLY"))
        self.assertEqual(r["channel_status"]["Q"], "INSUFFICIENT_SOURCES")
        self.assertIn("INSUFFICIENT_SOURCES", reasons(r))
        self.assertEqual(r["state_counts"]["admissible"], 1)

    def test_neg19_h_missing_delta_kept_g_null(self):
        r = run(reference_signals(), h=None)
        self.assertIsNotNone(r["delta"])
        self.assertEqual((r["g"], r["g_status"]), (None, "H_MISSING"))

    def test_neg20_measured_zero_distinct_from_blind(self):
        p = sig_p(wins_with=150, wins_without=150)          # Intervall enthält 0
        r = run([p, sig_q(), sig_q("guide-b", "lin-qb", "grp-b", "RECOMMENDED_CUT")])
        self.assertEqual((r["delta"], r["g"], r["g_status"]), (0.0, 65.0, "PARTIAL"))
        self.assertEqual(math.copysign(1, r["delta"]), 1)   # kein -0.0


class TestNegativP14DedupLineage(unittest.TestCase):
    def test_neg21_insufficient_does_not_displace_sufficient(self):
        weak = declared(sig_u(source="weak", lineage="lin-weak",
                              num=25, den=50, eff=50), False)
        r = run([weak, sig_u()])                            # n=50 vs. n=769-Klasse
        self.assertAlmostEqual(r["u"], 0.895, places=3)
        self.assertIn("INSUFFICIENT_N", reasons(r))         # Audit-Trail, kein Sieger

    def test_neg22_contradictory_q_same_group_no_quality_winner(self):
        qs = [sig_q(), sig_q("guide-a2", "lin-qa2", "grp-a", "RECOMMENDED_CUT")]
        r = run(qs)
        self.assertEqual((r["q"], r["delta"]), (None, None))
        self.assertEqual(r["channel_status"]["Q"], "CONTRADICTORY")
        self.assertTrue(all(a["refs"] for a in r["signals"]))

    def test_neg23_lineage_canonicalisation_case_space_underscore(self):
        qs = [sig_q(lineage="LIN-Q"),
              sig_q("guide-b", " lin_q ", "grp-b", "RECOMMENDED_CUT")]
        r = run(qs)                                         # eine Lineage, eine Stimme
        self.assertIsNone(r["q"])
        self.assertEqual(r["channel_status"]["Q"], "CONTRADICTORY")

    def test_neg24_n18_family_namespace_signal_local_p_computes(self):
        # N18: U-Signal mit family="P" — signal-lokal inadmissible mit
        # Grundcode, blockiert das echte P-Signal nicht. Manifest ist
        # unabhängig (literal, nicht aus den mutierten Signalen abgeleitet).
        manifest = {
            "freeze_id": CONFIG.freeze_id,
            "sources": [
                {"source": "edhrec-usage", "family": "usage", "channel": "U",
                 "method": "AGGREGATE", "cohort_kind": "COMPLETE_LIST_COHORT",
                 "snapshot": {"id": "snap-edhrec-usage", "seq": 7,
                              "digest": DIG2}},
                {"source": "playgroup", "family": "playgroup-matched",
                 "channel": "P", "method": "MATCHED_WINRATE",
                 "cohort_kind": "COMPLETE_LIST_COHORT",
                 "snapshot": {"id": "snap-playgroup", "seq": 7,
                              "digest": DIG2}},
            ],
            "registries": {"lineages": ["lin-p", "lin-u"],
                           "independence_groups": []},
        }
        for declared_value in (True, False):
            s = declared(sig_u(family="P"), declared_value)
            with self.subTest(declared=declared_value):
                r = run([s, sig_p()], manifest=copy.deepcopy(manifest))
                self.assertIsNone(r["u"])
                self.assertAlmostEqual(r["p"], 0.100, places=3)
                self.assertAlmostEqual(r["delta"], 2.0 * r["p"], places=12)
                self.assertEqual(r["g_status"], "PARTIAL")
                self.assertEqual(r["channel_status"]["U"], "INADMISSIBLE")
                self.assertEqual(r["channel_status"]["P"], "POSITIVE")
                u_audit = next(a for a in r["signals"] if a["channel"] == "U")
                self.assertEqual(u_audit["reason"], "UNKNOWN_FAMILY")
                self.assertTrue(u_audit["joined"])
                self.assertFalse(u_audit["admissible"])
                self.assertEqual(u_audit["eligibility_mismatch"], declared_value)

    def test_neg25_lineage_across_channels_both_excluded(self):
        signals = [sig_u(lineage="LIN-X"),
                   sig_q(lineage="lin_x"),
                   sig_q("guide-b", "lin-qb", "grp-b")]
        r = run(signals)
        self.assertIsNone(r["u"])
        self.assertIsNone(r["q"])                           # nur 1 Q-Stimme übrig
        self.assertEqual(r["g_status"], "BLIND_ONLY")
        self.assertEqual(reasons(r).count("LINEAGE_ACROSS_CHANNELS"), 2)

    def test_neg26_contradictory_u_lineages_no_winner(self):
        signals = [sig_u(), sig_u(source="other", lineage="lin-other",
                                  num=20, den=200, eff=200)]
        r = run(signals)
        self.assertEqual((r["u"], r["delta"]), (None, None))
        self.assertEqual(r["channel_status"]["U"], "CONTRADICTORY")

    def test_neg27_concordant_duplicate_counts_once(self):
        signals = [sig_u(), sig_u(source="mirror", lineage="lin-mirror")]
        r = run(signals)
        self.assertAlmostEqual(r["delta"], 1.5 * 0.895, places=2)  # nicht doppelt
        self.assertIn("DUPLICATE_CONCORDANT", reasons(r))

    def test_neg28_permutation_invariance(self):
        signals = reference_signals()
        a = run(signals)
        b = run(list(reversed(copy.deepcopy(signals))))
        self.assertEqual(a, b)                              # inkl. aller Hashes


class TestP13P15ReproSensitivitaet(unittest.TestCase):
    def test_neg29_determinism_hashes_input_unchanged(self):
        rec = record(reference_signals())
        man = manifest_for(rec["signals"])
        before = copy.deepcopy(rec)
        a = evaluate(rec, CONFIG, man)
        b = evaluate(copy.deepcopy(rec), CONFIG, copy.deepcopy(man))
        self.assertEqual(a, b)                              # byte-identisch als Dict
        self.assertEqual(rec, before)                       # rein: keine Mutation
        for key in ("input_hash", "config_hash", "manifest_hash"):
            self.assertRegex(a[key], r"^sha256:[0-9a-f]{64}$")

    def test_neg30_lineage_change_changes_input_hash(self):
        a = run(reference_signals())
        signals = reference_signals()
        signals[0]["lineage"] = "lin-u-v2"
        b = run(signals)
        self.assertNotEqual(a["input_hash"], b["input_hash"])

    def test_neg31_sensitivity_same_function_fail_closed(self):
        baseline = run(reference_signals())
        again = run(reference_signals())                    # Basislauf = Primär
        self.assertEqual(baseline, again)
        # Nur Gewichts-Sensitivität; Transfer ist NICHT implementiert
        # (README offen), darum kein -TRANSFER-SENS-Etikett hier.
        cfg = Config(freeze_id="CPL-CCER-V3-HYBRID/3.0.0-SENS-WEIGHTS",
                     weights=(1.5, 2.0, 0.25), quality_table=CONFIG.quality_table)
        sens = run(reference_signals(), config=cfg)         # nur Config-Variante
        self.assertNotEqual(sens["delta"], baseline["delta"])
        bad = sig_u()
        bad["context_factor"] = 0.5                         # ungültige Zeile
        with self.assertRaises(ValidationError):            # Abbruch, kein Skip
            run([bad], config=cfg)

    def test_neg32_no_override_kwargs(self):
        params = inspect.signature(evaluate).parameters
        self.assertEqual(list(params), ["record", "config", "manifest"])
        with self.assertRaises(TypeError):
            evaluate(record([]), CONFIG, manifest_for([]), cap=2.0)


class TestFreezeBindingP11(unittest.TestCase):
    """P1-1: freeze_id an Parameter gebunden. Fail-before (2026-12-12,
    vor dem Fix ausgeführt): alle 13 Parameter-Overrides + ungenutztes
    quality_table >0.5 unter der Primär-ID wurden AKZEPTIERT (Δ teils
    verändert), q_min_sources=1/p_quality_cap=0.9/weights-Liste ebenso,
    u_saturation=0/p_scale=0 crashen mit ZeroDivisionError,
    weights=None/quality_table=None mit TypeError."""

    PRIMARY_OVERRIDES = {
        "weights": (9.0, 2.0, 0.5), "cap": 9.0,
        "u_min_effective_n": 1, "u_prior": 1.0, "u_saturation": 0.99,
        "p_min_games_per_arm": 1, "p_min_distinct_decks": 1,
        "p_min_distinct_pilots": 1, "p_max_pilot_share": 1.0,
        "p_scale": 0.99, "p_quality_cap": 0.4,
        "q_min_sources": 3, "q_shrinkage": 0.0,
    }

    def test_every_override_under_primary_id_rejected(self):
        for field, value in self.PRIMARY_OVERRIDES.items():
            cfg = Config(quality_table=CONFIG.quality_table, **{field: value})
            self.assertEqual(cfg.freeze_id, "CPL-CCER-V3-HYBRID/3.0.0")
            with self.subTest(field=field), \
                    self.assertRaises(ValidationError):
                run(reference_signals(), config=cfg)

    def test_primary_quality_table_free_but_capped_even_unused(self):
        # Frei: andere Tabelle (inkl. ungenutzter Klasse ≤0.5) läuft.
        cfg = Config(quality_table=(("matched-good", 0.5),
                                    ("matched-weak", 0.25),
                                    ("unused-class", 0.5)))
        self.assertAlmostEqual(run(reference_signals(), config=cfg)["p"],
                               0.100, places=3)
        # Ungenutzt >0.5 unter Primär-ID: Ablehnung, kein stilles Mitführen.
        cfg = Config(quality_table=(("matched-good", 0.5), ("unused", 0.9)))
        with self.assertRaises(ValidationError):
            run(reference_signals(), config=cfg)
        cfg = Config(quality_table=(("matched-good", 0.51),))
        with self.assertRaises(ValidationError):
            run(reference_signals(), config=cfg)

    def test_extreme_finite_weights_no_nan_result(self):
        # Kanalwerte ≤1 ⇒ Beiträge endlich; Δ sättigt an der Kappe,
        # wird nie inf/NaN.
        cfg = Config(freeze_id="SENS-EXTREME", weights=(1e308, -1e308, 0.0),
                     quality_table=CONFIG.quality_table)
        r = run(reference_signals(), config=cfg)
        self.assertTrue(math.isfinite(r["delta"]))
        self.assertEqual(r["delta"], 4.0)

    def test_same_override_with_own_freeze_id_is_sensitivity(self):
        cfg = Config(freeze_id="SENS-WEIGHTS", weights=(9.0, 2.0, 0.5),
                     quality_table=CONFIG.quality_table)
        self.assertEqual(run(reference_signals(), config=cfg)["delta"], 4.0)

    def test_invariants_all_configs_validation_error_not_crash(self):
        bad = [
            {"q_min_sources": 1}, {"q_min_sources": 0},
            {"q_min_sources": 2.0}, {"q_min_sources": True},
            {"u_saturation": 0.0}, {"u_saturation": -0.1},
            {"p_scale": 0.0}, {"p_scale": -0.1},
            {"u_prior": 0.0}, {"u_prior": -50.0},
            {"p_quality_cap": 0.51}, {"p_quality_cap": -0.1},
            {"cap": 0.0}, {"cap": -4.0}, {"cap": math.inf},
            {"p_max_pilot_share": 1.01}, {"p_max_pilot_share": -0.1},
            {"q_shrinkage": -1.0}, {"q_shrinkage": math.nan},
            {"weights": [1.5, 2.0, 0.5]}, {"weights": "1.5,2,0.5"},
            {"weights": None}, {"weights": (1.5, 2.0)},
            {"weights": (1.5, 2.0, math.nan)},
            {"weights": (1.5, 2.0, math.inf)},
            {"weights": (1.5, 2.0, True)},
            {"quality_table": [("matched-good", 0.5)]},
            {"quality_table": None},
            {"quality_table": (["matched-good", 0.5],)},
            {"quality_table": (("matched-good", math.nan),)},
            {"quality_table": (("matched-good", -0.1),)},
            {"quality_table": (("Matched Good", 0.5), ("matched_good", 0.4))},
        ]
        for field in ("u_min_effective_n", "p_min_games_per_arm",
                      "p_min_distinct_decks", "p_min_distinct_pilots"):
            for value in (0, -1, 1.5, True, "100", None):
                bad.append({field: value})
        for over in bad:
            kw = {"quality_table": CONFIG.quality_table}
            kw.update(over)
            cfg = Config(freeze_id="SENS-INVARIANT", **kw)
            with self.subTest(over=over), \
                    self.assertRaises(ValidationError):
                run(reference_signals(), config=cfg)


class TestP2Fixes(unittest.TestCase):
    def test_q_neutral_no_wildcard_name_order_irrelevant(self):
        # Neutral + Recommended in derselben Unabhängigkeits-Einheit:
        # Widerspruch, kein Sieger per Source-Name/Reihenfolge.
        variants = [
            [sig_q("guide-a", "lin-qa", "grp-a", "NEUTRAL_EXPLICIT"),
             sig_q("guide-b", "lin-qb", "grp-a", "RECOMMENDED")],
            [sig_q("guide-a", "lin-qa", "grp-a", "RECOMMENDED"),
             sig_q("guide-b", "lin-qb", "grp-a", "NEUTRAL_EXPLICIT")],
            [sig_q("guide-a", "lin-qa", "grp-a", "CONDITIONAL"),
             sig_q("guide-b", "lin-qb", "grp-a", "RECOMMENDED")],
        ]
        for qs in variants:
            for signals in (qs, list(reversed(copy.deepcopy(qs)))):
                r = run(signals)
                self.assertIsNone(r["q"])
                self.assertEqual(r["channel_status"]["Q"], "CONTRADICTORY")
                self.assertEqual(reasons(r),
                                 ["CONTRADICTORY_DUPLICATE"] * 2)
                self.assertEqual(sorted(a["q_i"] for a in r["signals"]),
                                 sorted(a["value"] for a in r["signals"]))

    def test_q_identical_neutral_duplicate_counts_once(self):
        qs = [sig_q("guide-a", "lin-qa", "grp-a", "NEUTRAL_EXPLICIT"),
              sig_q("guide-a2", "lin-qa2", "grp-a", "NEUTRAL_EXPLICIT"),
              sig_q("guide-b", "lin-qb", "grp-b", "RECOMMENDED")]
        r = run(qs)
        self.assertAlmostEqual(r["q"], (0.0 + 1.0) / 4, places=12)
        self.assertIn("DUPLICATE_CONCORDANT", reasons(r))

    def test_q_contradictory_group_excluded_others_compute(self):
        qs = [sig_q("guide-a", "lin-qa", "grp-a", "NEUTRAL_EXPLICIT"),
              sig_q("guide-a2", "lin-qa2", "grp-a", "RECOMMENDED"),
              sig_q("guide-b", "lin-qb", "grp-b", "RECOMMENDED"),
              sig_q("guide-c", "lin-qc", "grp-c", "RECOMMENDED")]
        r = run(qs)
        self.assertAlmostEqual(r["q"], 0.5, places=12)   # nur b+c zählen

    def test_p_role_snapshot_must_equal_signal_snapshot(self):
        prov = {"taxonomy_version": "roles/1", "source": "role-registry",
                "snapshot_id": "snap-other"}
        for declared_value in (True, False):
            s = declared(sig_u(p_role_provenance=prov), declared_value)
            with self.subTest(declared=declared_value):
                r = run([s, sig_p()])
                self.assertIsNone(r["u"])
                self.assertAlmostEqual(r["delta"], 2.0 * r["p"], places=12)
                u_audit = next(a for a in r["signals"] if a["channel"] == "U")
                self.assertEqual(u_audit["reason"], "P_ROLE_SNAPSHOT_MISMATCH")
                self.assertEqual(u_audit["eligibility_mismatch"], declared_value)

    def test_audit_trail_value_status_qi_and_channel_counts(self):
        r = run(reference_signals())
        by_channel = {}
        for a in r["signals"]:
            by_channel.setdefault(a["channel"], []).append(a)
            self.assertEqual(a["state"], "CONTRIBUTING")
            self.assertEqual(a["status"], "POSITIVE")
            self.assertIsNotNone(a["value"])
        self.assertAlmostEqual(by_channel["U"][0]["value"], 0.895, places=3)
        self.assertIsNone(by_channel["U"][0]["q_i"])
        self.assertAlmostEqual(by_channel["P"][0]["value"], 0.100, places=3)
        self.assertEqual([a["q_i"] for a in by_channel["Q"]], [1.0, 1.0])
        self.assertEqual(r["channel_state_counts"], {
            "U": {"observed": 1, "joined": 1, "admissible": 1,
                  "contributing": 1},
            "P": {"observed": 1, "joined": 1, "admissible": 1,
                  "contributing": 1},
            "Q": {"observed": 2, "joined": 2, "admissible": 2,
                  "contributing": 2}})
        # Nicht gejoint: Wert/Status None (nie 0), q_i bleibt abgeleitet.
        r = run([declared(sig_q(pod_size=4), False)], pod_size=8)
        a = r["signals"][0]
        self.assertEqual((a["q_i"], a["value"], a["status"]), (1.0, None, None))
        self.assertEqual(a["state"], "OBSERVED")

    def test_reason_order_join_before_eligibility(self):
        s = sig_q(pod_size=4)                    # declared=True lügt nicht
        r = run([s], pod_size=8)                 # über Eligibility, Join zuerst
        self.assertEqual(reasons(r), ["NOT_JOINED_POD"])
        self.assertFalse(r["signals"][0]["eligibility_mismatch"])
        self.assertEqual(r["channel_status"]["Q"], "NOT_JOINED")
        # Gate-Grund bei falscher Deklaration: Mismatch primär, Gate sekundär.
        r = run([sig_u(num=10, den=50, eff=50)])
        a = r["signals"][0]
        self.assertEqual(a["reason"], "ELIGIBILITY_MISMATCH")
        self.assertEqual(a["secondary_reasons"], ["INSUFFICIENT_N"])
        self.assertTrue(a["eligibility_mismatch"])

    def test_channel_status_differentiated(self):
        r = run([])
        self.assertEqual(r["channel_status"],
                         {"U": "MISSING", "P": "MISSING", "Q": "MISSING"})
        s = declared(sig_u(), False)
        r = run([s], manifest=manifest_for([s], drop_sources={"edhrec-usage"}))
        self.assertEqual(r["channel_status"]["U"], "INADMISSIBLE")
        r = run([declared(sig_u(num=25, den=50, eff=50), False)])
        self.assertEqual(r["channel_status"]["U"], "INSUFFICIENT")
        r = run([declared(sig_p(method="CAST_VS_LIBRARY"), False)])
        self.assertEqual(r["channel_status"]["P"], "INADMISSIBLE")
        r = run([declared(sig_q(pod_size=4), False)], pod_size=8)
        self.assertEqual(r["channel_status"]["Q"], "NOT_JOINED")


if __name__ == "__main__":
    unittest.main()


class TestReviewFixes20261212(unittest.TestCase):
    """Fresh-Eye B2 P1-1..P1-3. Fail-before: q_P=0 lief als neutrales
    beitragendes P, Primaer-ID war 2.0.0, schema 2.9.9 und
    -TRANSFER-SENS wurden akzeptiert."""

    def test_q_p_zero_rejected(self):
        cfg = Config(quality_table=(("matched-good", 0.0),))
        with self.assertRaises(ValidationError):
            run(reference_signals(), config=cfg)

    def test_old_primary_id_and_transfer_sens_rejected(self):
        for fid in ("CPL-CCER-V3-HYBRID/2.0.0",
                    "CPL-CCER-V3-HYBRID/3.0.0-TRANSFER-SENS"):
            cfg = Config(freeze_id=fid, quality_table=CONFIG.quality_table)
            with self.subTest(fid=fid), self.assertRaises(ValidationError):
                run(reference_signals(), config=cfg)

    def test_schema_version_exact_under_primary(self):
        with self.assertRaises(ValidationError):
            run(reference_signals(), schema_version="2.9.9")

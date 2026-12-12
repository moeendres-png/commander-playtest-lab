"""Negativtests CPL-CCER-V3-HYBRID Finalwahl (Phase B, Lane 5, nur lokal).

Ausfuehren: python3 -m unittest discover -v   (in diesem Verzeichnis)
Alle Zahlen synthetisch, Erwartungen von Hand aus der Finalwahl:
Delta = clip(-4, +4, 1.5U + 2.0P + 0.5Q), H Balanced,
U bedingt symmetrisch, P >= 300/Arm + Qualitaetsdeckel 0.5,
strikte Tischtrennung, G/Delta = None ohne qualifizierende
Evidenz (BLIND_ONLY), Statuskette, MAE-Gate.
"""

import unittest

from ccer_hybrid_reference import (
    GuideSource,
    MaeRecord,
    PlaygroupEvidence,
    TargetContext,
    UsageEvidence,
    apply_cap,
    combine_signals,
    compute_h_balanced,
    evaluate,
    mae_gate,
    mae_gate_decision,
)

H = 50.0
B3_4P = TargetContext(bracket=3, table_size=4)


def u_ev(signal=1.0, n_eff=100.0, lin="lin-u", **over):
    kw = dict(signal=signal, n_eff=n_eff, lineage_id=lin)
    kw.update(over)
    return UsageEvidence(**kw)


def p_ev(ci_lo=0.02, ci_hi=0.08, lin="lin-p", **over):
    # Gates exakt an den Grenzen: 300/Arm, 25 Decks, 20 Piloten, 15 %.
    kw = dict(ci_lo=ci_lo, ci_hi=ci_hi, n_arm_a=300, n_arm_b=300,
              n_pilots=20, n_decks=25, max_pilot_share=0.15, lineage_id=lin)
    kw.update(over)
    return PlaygroupEvidence(**kw)


def q_src(source="guide-a", lin="lin-qa", direction=1, **over):
    kw = dict(source_id=source, lineage_id=lin, direction=direction)
    kw.update(over)
    return GuideSource(**kw)


def q_pair(d1=1, d2=1, **over):
    return (q_src(direction=d1, **over),
            q_src(source="guide-b", lin="lin-qb", direction=d2, **over))


def full(**over):
    kw = dict(h=H, target=B3_4P, usage=(u_ev(),), playgroup=(p_ev(),),
              guides=q_pair())
    kw.update(over)
    return evaluate(**kw)


class TestUBedingtSymmetrisch(unittest.TestCase):
    PROVEN = dict(denominator_complete=True, nonselection_proven=True)

    def test_negatives_u_ohne_nachweis_unbekannt_kein_malus_kein_0(self):
        for raw in (-1.0, -0.5, -0.01):
            r = evaluate(h=H, usage=(u_ev(signal=raw, n_eff=1000.0),))
            self.assertIsNone(r.u, raw)
            self.assertIsNone(r.delta, raw)  # nicht 0, nicht negativ
            self.assertIsNone(r.g, raw)
            self.assertEqual(r.status, "BLIND_ONLY", raw)
            self.assertIn("U:negative_unproven", r.excluded, raw)

    def test_negatives_u_mit_nichtauswahl_nachweis_zaehlt(self):
        r = evaluate(h=H, usage=(u_ev(signal=-1.0, n_eff=1000.0,
                                      **self.PROVEN),))
        self.assertEqual(r.u, -1.0)
        self.assertEqual(r.delta, -1.5)
        self.assertEqual(r.g, H - 1.5)

    def test_halber_nachweis_reicht_nicht(self):
        for over in (dict(denominator_complete=True),
                     dict(nonselection_proven=True)):
            r = evaluate(h=H, usage=(u_ev(signal=-1.0, n_eff=1000.0, **over),))
            self.assertIsNone(r.u, over)

    def test_unbelegtes_negativ_kuerzt_positives_nicht_weg(self):
        r = evaluate(h=H, usage=(
            u_ev(signal=-1.0, n_eff=100.0, lin="lin-neg"),
            u_ev(signal=1.0, n_eff=100.0, lin="lin-pos")))
        self.assertEqual(r.u, 1.0)
        # Belegtes Negativ darf dagegen symmetrisch verrechnen:
        r = evaluate(h=H, usage=(
            u_ev(signal=-1.0, n_eff=100.0, lin="lin-neg", **self.PROVEN),
            u_ev(signal=1.0, n_eff=100.0, lin="lin-pos")))
        self.assertEqual(r.u, 0.0)
        self.assertEqual(r.delta, 0.0)  # qualifiziert neutral

    def test_u_positiv_und_kern_symmetrisch(self):
        self.assertAlmostEqual(evaluate(h=H, usage=(u_ev(0.4),)).delta, 0.6)
        self.assertEqual(combine_signals(-1.0, None, None), -1.5)
        self.assertEqual(combine_signals(1.0, None, None), 1.5)

    def test_u_signal_ausserhalb_einheit_fehler(self):
        with self.assertRaises(ValueError):
            evaluate(h=H, usage=(u_ev(signal=1.01),))
        with self.assertRaises(ValueError):
            combine_signals(0.0, 1.5, 0.0)

    def test_u_mindest_n_99_unbekannt_100_ok(self):
        r99 = evaluate(h=H, usage=(u_ev(n_eff=99.0),))
        self.assertIsNone(r99.u)
        self.assertIsNone(r99.delta)
        self.assertEqual(evaluate(h=H, usage=(u_ev(n_eff=100.0),)).u, 1.0)


class TestGNullVsDeltaNullNeutral(unittest.TestCase):
    def test_keine_evidenz_g_und_delta_none_blind_only(self):
        r = evaluate(h=H)
        self.assertIsNone(r.delta)
        self.assertIsNone(r.g)  # NICHT G = H
        self.assertEqual(r.h, H)  # H getrennt ausgewiesen
        self.assertEqual(r.status, "BLIND_ONLY")

    def test_blockierte_evidenz_ist_wie_keine_evidenz(self):
        r = evaluate(h=H, usage=(u_ev(n_eff=10.0),),
                      playgroup=(p_ev(n_arm_a=10),), guides=q_pair()[:1])
        self.assertIsNone(r.delta)
        self.assertIsNone(r.g)
        self.assertEqual(r.status, "BLIND_ONLY")

    def test_qualifiziert_neutral_delta_0_g_gleich_h(self):
        # U = 0, P-CI enthaelt 0 -> 0, Q ausgeglichen -> 0.
        r = evaluate(h=H, usage=(u_ev(signal=0.0),),
                     playgroup=(p_ev(ci_lo=-0.01, ci_hi=0.09),),
                     guides=q_pair(1, -1))
        self.assertEqual((r.u, r.p, r.q), (0.0, 0.0, 0.0))
        self.assertEqual(r.delta, 0.0)
        self.assertIsNotNone(r.delta)
        self.assertEqual(r.g, H)
        self.assertEqual(r.status, "OK")  # unterscheidbar von BLIND_ONLY

    def test_teil_evidenz_partial_ohne_umverteilung(self):
        r = evaluate(h=H, usage=(u_ev(),))  # nur U stark
        self.assertAlmostEqual(r.delta, 1.5)  # nicht auf 4 renormiert
        self.assertEqual(r.status, "PARTIAL")
        # Nur P stark: Rohsignal 1, Qualitaetsdeckel 0.5 -> Beitrag 1.0.
        self.assertAlmostEqual(evaluate(h=H, playgroup=(p_ev(0.05, 0.2),)).delta, 1.0)

    def test_h_fehlt_kein_g_trotz_delta(self):
        r = full(h=None)
        self.assertIsNotNone(r.delta)
        self.assertIsNone(r.g)
        self.assertIn("h_missing", r.flags)

    def test_regelfehler_hold_kein_g_kein_delta(self):
        r = full(rule_error=True)
        self.assertEqual(r.status, "HOLD")
        self.assertIsNone(r.g)
        self.assertIsNone(r.delta)


class TestKappeUndErreichbarerBereich(unittest.TestCase):
    def test_max_plus_4_exakt_auf_signal_ebene(self):
        self.assertEqual(combine_signals(1.0, 1.0, 1.0), 4.0)

    def test_min_minus_4_signal_ebene_u_symmetrisch(self):
        self.assertEqual(combine_signals(-1.0, -1.0, -1.0), -4.0)
        self.assertEqual(combine_signals(0.0, -1.0, -1.0), -2.5)

    def test_kappe_als_harter_clip_nach_summe(self):
        self.assertEqual(apply_cap(4.0001), 4.0)
        self.assertEqual(apply_cap(13.0), 4.0)
        self.assertEqual(apply_cap(-4.0001), -4.0)
        self.assertEqual(apply_cap(-13.0), -4.0)
        self.assertEqual(apply_cap(3.9999), 3.9999)

    def test_formel_woertlich(self):
        # 1.5*0.4 + 2.0*(-0.2) + 0.5*0.8 = 0.6 - 0.4 + 0.4 = 0.6
        self.assertAlmostEqual(combine_signals(0.4, -0.2, 0.8), 0.6)

    def test_quellenpfad_bleibt_innerhalb_grenzen(self):
        # Evidenzpfad: P-Qualitaetsdeckel 0.5, Q = 0.5 (2 Quellen)
        # => |Delta| = 1.5 + 1.0 + 0.25 = 2.75 < 3 < Kappe 4.
        r = full(playgroup=(p_ev(0.05, 0.20),))
        self.assertAlmostEqual(r.q, 0.5)
        self.assertAlmostEqual(r.p, 0.5)
        self.assertAlmostEqual(r.delta, 2.75)
        r_min = evaluate(
            h=H,
            usage=(u_ev(signal=-1.0, denominator_complete=True,
                        nonselection_proven=True),),
            playgroup=(p_ev(-0.20, -0.05),), guides=q_pair(-1, -1))
        self.assertAlmostEqual(r_min.delta, -2.75)
        self.assertGreater(r_min.delta, -3.0)

    def test_g_clip_0_100_und_half_up(self):
        self.assertEqual(full(h=99.0, playgroup=(p_ev(0.05, 0.2),)).g, 100.0)
        r = evaluate(h=50.005, usage=(u_ev(signal=0.0),))
        self.assertEqual(r.g, 50.01)  # half-up, nicht ties-to-even


class TestKontextfaktoren(unittest.TestCase):
    def test_faktoren_skalieren_zulaessige_evidenz(self):
        for factor, expected_u in [(1.0, 1.0), (0.5, 0.5), (0.25, 0.25)]:
            r = evaluate(h=H, usage=(u_ev(context_factor=factor),))
            self.assertAlmostEqual(r.u, expected_u, msg=factor)
            self.assertAlmostEqual(r.delta, 1.5 * factor, msg=factor)

    def test_faktor_0_oder_fehlend_blockiert(self):
        for factor in (0.0, None):
            r = evaluate(h=H, usage=(u_ev(context_factor=factor),))
            self.assertIsNone(r.u, factor)
            self.assertIsNone(r.delta, factor)
            self.assertEqual(r.status, "BLIND_ONLY", factor)

    def test_ungueltiger_faktor_fehler_kein_stilles_ueberspringen(self):
        for factor in (0.75, 1.5, -0.25, True, float("nan")):
            with self.assertRaises(ValueError, msg=factor):
                evaluate(h=H, usage=(u_ev(context_factor=factor),))

    def test_faktor_skaliert_auch_p_und_q(self):
        r = evaluate(h=H, playgroup=(p_ev(0.05, 0.2, context_factor=0.5),),
                     guides=q_pair(context_factor=0.25))
        # P: Rohsignal 1 * Kontext 0.5 * Qualitaetsdeckel 0.5 = 0.25
        self.assertAlmostEqual(r.p, 0.25)
        self.assertAlmostEqual(r.q, (0.25 + 0.25) / 4)
        self.assertAlmostEqual(r.delta, 0.5 + 0.0625)


class TestB3PoolingVerboten(unittest.TestCase):
    def test_fremder_bracket_kein_bonus(self):
        for brackets in [(4,), (5,), (2,), ()]:
            r = evaluate(h=H, usage=(u_ev(brackets=brackets, n_eff=1000.0),))
            self.assertIsNone(r.u, brackets)
            self.assertIsNone(r.g, brackets)

    def test_gepoolter_bracket_unzulaessig_auch_mit_b3_anteil(self):
        for brackets in [(3, 4), (3, 4, 5), (4, 3)]:
            r = evaluate(h=H, usage=(u_ev(brackets=brackets, n_eff=1000.0),),
                         playgroup=(p_ev(brackets=brackets),),
                         guides=q_pair(brackets=brackets))
            self.assertIsNone(r.delta, brackets)
            self.assertEqual(r.status, "BLIND_ONLY", brackets)

    def test_b4_evidenz_poolt_nicht_mit_b3_zum_gate(self):
        # 60 (B3) + 60 (B4) darf das U-Mindest-n 100 nicht erreichen.
        r = evaluate(h=H, usage=(
            u_ev(n_eff=60.0, lin="lin-b3"),
            u_ev(n_eff=60.0, lin="lin-b4", brackets=(4,))))
        self.assertIsNone(r.u)
        # P: 150/Arm B3 + 150/Arm B4 erreicht 300 nicht.
        r = evaluate(h=H, playgroup=(
            p_ev(n_arm_a=150, n_arm_b=150, lin="lin-pb3"),
            p_ev(n_arm_a=150, n_arm_b=150, lin="lin-pb4", brackets=(4,))))
        self.assertIsNone(r.p)
        # Q: eine B3- + eine B4-Quelle sind keine 2 B3-Quellen.
        r = evaluate(h=H, guides=(
            q_src(), q_src(source="guide-b", lin="lin-qb", brackets=(4,))))
        self.assertIsNone(r.q)

    def test_kontextfaktor_heilt_bracket_mismatch_nicht(self):
        r = evaluate(h=H, usage=(u_ev(brackets=(4,), context_factor=0.25,
                                      n_eff=1000.0),))
        self.assertIsNone(r.u)

    def test_anderer_ziel_bracket_ist_eigener_kontext(self):
        # B4-Ziel mit reiner B4-Evidenz ist zulaessig (kein Pooling),
        # B3-Evidenz zaehlt dort nicht.
        r = evaluate(h=H, target=TargetContext(4, 4),
                     usage=(u_ev(brackets=(4,)),))
        self.assertEqual(r.u, 1.0)
        r = evaluate(h=H, target=TargetContext(4, 4), usage=(u_ev(),))
        self.assertIsNone(r.u)


class TestStrikteTischtrennung(unittest.TestCase):
    def test_4p_evidenz_fuer_8p_kein_transfer(self):
        r = evaluate(h=H, target=TargetContext(3, 8),
                     usage=(u_ev(table_size=4, n_eff=1000.0),),
                     playgroup=(p_ev(table_size=4),),
                     guides=q_pair(table_size=4))
        self.assertIsNone(r.delta)
        self.assertIsNone(r.g)
        self.assertEqual(r.status, "BLIND_ONLY")

    def test_8p_evidenz_fuer_4p_und_unbekannte_tischgroesse(self):
        for table in (8, 6, 5, None):
            r = evaluate(h=H, usage=(u_ev(table_size=table, n_eff=1000.0),))
            self.assertIsNone(r.u, table)

    def test_kontextfaktor_heilt_tisch_mismatch_nicht(self):
        r = evaluate(h=H, target=TargetContext(3, 8),
                     usage=(u_ev(table_size=4, context_factor=0.25,
                                 n_eff=1000.0),))
        self.assertIsNone(r.u)

    def test_tisch_pooling_erfuellt_gate_nicht(self):
        r = evaluate(h=H, usage=(
            u_ev(n_eff=60.0, lin="lin-4p", table_size=4),
            u_ev(n_eff=60.0, lin="lin-8p", table_size=8)))
        self.assertIsNone(r.u)

    def test_exakte_tischgroesse_ok(self):
        r = evaluate(h=H, target=TargetContext(3, 8),
                     usage=(u_ev(table_size=8),))
        self.assertEqual(r.u, 1.0)

    def test_aggregat_kontext_4_bis_8p_unzulaessig(self):
        # Aggregat enthaelt die Zielgroesse, ist aber kein exakter
        # Tischkontext -- auch nicht mit Kontextfaktor.
        for factor in (1.0, 0.25):
            r = evaluate(h=H, usage=(u_ev(table_sizes=(4, 5, 6, 7, 8),
                                          context_factor=factor,
                                          n_eff=1000.0),),
                         playgroup=(p_ev(table_sizes=(4, 8)),),
                         guides=q_pair(table_sizes=(4, 5, 6, 7, 8)))
            self.assertIsNone(r.delta, factor)
            self.assertEqual(r.status, "BLIND_ONLY", factor)

    def test_h_fremde_tischgroesse_kein_g(self):
        # H4 darf an einem 8P-Tisch kein G tragen (H4 ist nicht H8),
        # auch wenn Delta am 8P-Tisch qualifiziert ist.
        r = evaluate(h=H, h_table_size=4, target=TargetContext(3, 8),
                     usage=(u_ev(table_size=8),))
        self.assertIsNotNone(r.delta)
        self.assertIsNone(r.h)
        self.assertIsNone(r.g)
        self.assertIn("h_table_mismatch", r.flags)
        r = evaluate(h=H, h_table_sizes=(4, 5, 6, 7, 8),
                     usage=(u_ev(),))
        self.assertIsNone(r.g)
        r = evaluate(h=H, h_table_size=4, usage=(u_ev(),))
        self.assertIsNotNone(r.g)


class TestPGates(unittest.TestCase):
    def test_grenzwerte_300_25_20_15_passieren(self):
        r = evaluate(h=H, playgroup=(p_ev(),))  # exakt an allen Grenzen
        # d*=0.02 -> Rohsignal 0.4, Qualitaetsdeckel 0.5 -> P = 0.2
        self.assertAlmostEqual(r.p, 0.2)
        self.assertAlmostEqual(r.delta, 0.4)

    def test_arm_299_blockiert_je_arm_auch_200(self):
        for over in (dict(n_arm_a=299), dict(n_arm_b=299),
                     dict(n_arm_a=200, n_arm_b=200),
                     dict(n_arm_a=299, n_arm_b=10000)):
            r = evaluate(h=H, playgroup=(p_ev(**over),))
            self.assertIsNone(r.p, over)
            self.assertIsNone(r.g, over)
            self.assertEqual(r.status, "BLIND_ONLY", over)

    def test_decks_24_und_piloten_19_blockiert(self):
        self.assertIsNone(evaluate(h=H, playgroup=(p_ev(n_decks=24),)).p)
        self.assertIsNone(evaluate(h=H, playgroup=(p_ev(n_pilots=19),)).p)

    def test_pilotanteil_ueber_15_oder_unbekannt_blockiert(self):
        self.assertIsNone(evaluate(
            h=H, playgroup=(p_ev(max_pilot_share=0.150001),)).p)
        self.assertIsNone(evaluate(
            h=H, playgroup=(p_ev(max_pilot_share=0.90),)).p)
        self.assertIsNone(evaluate(
            h=H, playgroup=(p_ev(max_pilot_share=None),)).p)

    def test_fehlende_gate_felder_blockiert_nicht_0(self):
        for field_name in ("n_arm_a", "n_arm_b", "n_pilots", "n_decks",
                           "ci_lo", "ci_hi", "quality_factor"):
            r = evaluate(h=H, playgroup=(p_ev(**{field_name: None}),))
            self.assertIsNone(r.p, field_name)
            self.assertIsNone(r.delta, field_name)

    def test_ci_enthaelt_0_p_0_gerichtet_punktschaetzer_ignoriert(self):
        r = evaluate(h=H, playgroup=(
            p_ev(ci_lo=-0.01, ci_hi=0.09, point_estimate=0.04),))
        self.assertEqual(r.p, 0.0)
        self.assertEqual(r.delta, 0.0)  # qualifiziert neutral
        self.assertEqual(evaluate(h=H, playgroup=(
            p_ev(ci_lo=0.0, ci_hi=0.05),)).p, 0.0)

    def test_p_negativ_konservativ_und_ci_ungueltig(self):
        r = evaluate(h=H, playgroup=(p_ev(ci_lo=-0.08, ci_hi=-0.02,
                                          point_estimate=-0.05),))
        self.assertAlmostEqual(r.p, -0.2)  # -0.4 roh, Deckel 0.5
        self.assertIsNone(evaluate(
            h=H, playgroup=(p_ev(ci_lo=0.08, ci_hi=0.02),)).p)


class TestQZweiQuellen(unittest.TestCase):
    def test_eine_oder_keine_quelle_unbekannt(self):
        self.assertIsNone(evaluate(h=H, guides=()).q)
        r = evaluate(h=H, guides=q_pair()[:1])
        self.assertIsNone(r.q)
        self.assertIsNone(r.delta)

    def test_zwei_unabhaengige_quellen_formel(self):
        self.assertAlmostEqual(evaluate(h=H, guides=q_pair()).q, 0.5)
        self.assertAlmostEqual(evaluate(h=H, guides=q_pair(-1, -1)).q, -0.5)
        self.assertEqual(evaluate(h=H, guides=q_pair(1, -1)).q, 0.0)
        three = q_pair() + (q_src(source="guide-c", lin="lin-qc", direction=-1),)
        self.assertAlmostEqual(evaluate(h=H, guides=three).q, 1 / 5)

    def test_mention_und_loop_only_zaehlen_nicht(self):
        for over in (dict(mention_only=True), dict(loop_only=True)):
            guides = (q_src(), q_src(source="guide-b", lin="lin-qb", **over))
            self.assertIsNone(evaluate(h=H, guides=guides).q, over)

    def test_ungueltige_richtung_fehler(self):
        with self.assertRaises(ValueError):
            evaluate(h=H, guides=q_pair(2, 1))


class TestLineageDuplikatKeinBonus(unittest.TestCase):
    def test_u_duplikat_blaeht_n_nicht_auf(self):
        r = evaluate(h=H, usage=(u_ev(n_eff=60.0), u_ev(n_eff=60.0)))
        self.assertIsNone(r.u)  # 60, nicht 120
        einmal = evaluate(h=H, usage=(u_ev(),))
        dreimal = evaluate(h=H, usage=(u_ev(),) * 3)
        self.assertEqual(dreimal.delta, einmal.delta)

    def test_p_duplikat_erfuellt_gate_nicht(self):
        # 200/Arm doppelt eingereicht bleibt 200 < 300.
        item = p_ev(n_arm_a=200, n_arm_b=200)
        self.assertIsNone(evaluate(h=H, playgroup=(item, item)).p)

    def test_q_duplikat_ist_keine_zweite_quelle(self):
        self.assertIsNone(evaluate(h=H, guides=(q_src(), q_src())).q)
        # Gleiches Lineage, andere Source-ID (Pseudonym): eine Quelle.
        guides = (q_src(), q_src(source="guide-b"))
        self.assertIsNone(evaluate(h=H, guides=guides).q)
        # Gleiche Source, anderes Lineage: ebenfalls eine Quelle.
        guides = (q_src(), q_src(lin="lin-qb"))
        self.assertIsNone(evaluate(h=H, guides=guides).q)

    def test_lineage_normalisierung_case_und_space(self):
        r = evaluate(h=H, usage=(
            u_ev(n_eff=60.0, lin="LIN-U"), u_ev(n_eff=60.0, lin="  lin-u ")))
        self.assertIsNone(r.u)

    def test_widerspruechliches_duplikat_ausgeschlossen(self):
        proven = dict(denominator_complete=True, nonselection_proven=True)
        r = evaluate(h=H, usage=(u_ev(signal=1.0),
                                 u_ev(signal=-1.0, **proven)))
        self.assertIsNone(r.u)
        r2 = evaluate(h=H, usage=(u_ev(signal=-1.0, **proven),
                                  u_ev(signal=1.0)))
        self.assertEqual(r, r2)  # reihenfolgeunabhaengig
        guides = (q_src(direction=1), q_src(direction=-1),
                  q_src(source="guide-b", lin="lin-qb", direction=1))
        self.assertIsNone(evaluate(h=H, guides=guides).q)  # nur 1 bleibt

    def test_gleiche_lineage_ueber_familien_kein_doppelbonus(self):
        r = evaluate(h=H, usage=(u_ev(lin="lin-x"),),
                     playgroup=(p_ev(lin="lin-x"),), guides=q_pair())
        self.assertIsNone(r.u)
        self.assertIsNone(r.p)
        self.assertAlmostEqual(r.q, 0.5)  # Q unberuehrt
        self.assertAlmostEqual(r.delta, 0.25)

    def test_fehlende_lineage_unzulaessig(self):
        for lin in (None, "", "   "):
            self.assertIsNone(evaluate(h=H, usage=(u_ev(lin=lin),)).u, lin)

    def test_unabhaengige_lineages_duerfen_poolen_gleicher_kontext(self):
        # Kein Bracket-/Tisch-Pooling, aber unabhaengige Evidenz im
        # selben Kontext summiert n: 60 + 40 = 100.
        r = evaluate(h=H, usage=(
            u_ev(n_eff=60.0, lin="lin-1"), u_ev(n_eff=40.0, lin="lin-2")))
        self.assertEqual(r.u, 1.0)
        r = evaluate(h=H, playgroup=(
            p_ev(n_arm_a=150, n_arm_b=150, n_pilots=10, n_decks=13,
                 lin="lin-p1"),
            p_ev(n_arm_a=150, n_arm_b=150, n_pilots=10, n_decks=12,
                 lin="lin-p2")))
        self.assertAlmostEqual(r.p, 0.2)  # 300/Arm gepoolt, Deckel 0.5


class TestE15KeinIndexGewicht(unittest.TestCase):
    def test_index_unveraendert_trotz_delta(self):
        for index in (0.0, 42.0, 100.0):
            r = full(strength_index=index, playgroup=(p_ev(0.05, 0.2),))
            self.assertEqual(r.strength_index, index)
            self.assertEqual(r.index_weight, 0.0)
            self.assertEqual(r.index_contribution, 0.0)
            self.assertGreater(r.delta, 0.0)

    def test_index_aendert_delta_und_g_nicht(self):
        basis = full()
        for index in (None, 0.0, 100.0):
            r = full(strength_index=index)
            self.assertEqual((r.delta, r.g, r.status),
                             (basis.delta, basis.g, basis.status), index)

    def test_negatives_delta_senkt_index_nicht(self):
        r = evaluate(h=H, strength_index=70.0,
                     playgroup=(p_ev(-0.2, -0.05),), guides=q_pair(-1, -1))
        self.assertLess(r.delta, 0.0)
        self.assertEqual(r.strength_index, 70.0)
        self.assertEqual(r.index_contribution, 0.0)



class TestHBalanced(unittest.TestCase):
    def test_formel_woertlich(self):
        # 0.45*80 + 0.25*60 + 0.30*40 + 0.30*10 = 36+15+12+3 = 66
        self.assertAlmostEqual(compute_h_balanced(80, 60, 10, 40), 66.0)

    def test_k3_negativ_und_clip(self):
        # 45 + 25 + 30 - 12 = 88; Maximum roh 112 -> Clip 100
        self.assertAlmostEqual(compute_h_balanced(100, 100, -40, 100), 88.0)
        self.assertEqual(compute_h_balanced(100, 100, 40, 100), 100.0)
        self.assertEqual(compute_h_balanced(0, 0, -40, 0), 0.0)

    def test_fehlende_komponente_none_nicht_0(self):
        for args in [(None, 20, 0, 0), (100, None, 0, 0),
                     (100, 20, None, 0), (100, 20, 0, None)]:
            self.assertIsNone(compute_h_balanced(*args), args)
        r = evaluate(k1=100, k2=20, k3=None, k4=0, usage=(u_ev(),))
        self.assertIsNone(r.h)
        self.assertIsNone(r.g)  # Delta allein traegt kein G

    def test_skalen_und_nur_balanced(self):
        for args in [(101, 0, 0, 0), (0, -1, 0, 0), (0, 0, 41, 0),
                     (0, 0, -41, 0), (0, 0, 0, 101)]:
            with self.assertRaises(ValueError, msg=args):
                compute_h_balanced(*args)
        for variant in ("Robustness", "Synergy", "balanced"):
            with self.assertRaises(ValueError, msg=variant):
                compute_h_balanced(50, 50, 0, 50, variant=variant)

    def test_h_aus_k_in_evaluate_und_widerspruch_fehler(self):
        r = evaluate(k1=80, k2=60, k3=10, k4=40, usage=(u_ev(),))
        self.assertAlmostEqual(r.h, 66.0)
        self.assertAlmostEqual(r.g, 67.5)
        with self.assertRaises(ValueError):
            evaluate(h=50.0, k1=80, k2=60, k3=10, k4=40)


class TestPQualitaetsdeckel(unittest.TestCase):
    def test_qualitaet_ueber_05_wird_gekappt_nicht_belohnt(self):
        for quality in (0.5, 0.75, 1.0):
            r = evaluate(h=H, playgroup=(
                p_ev(0.05, 0.20, quality_factor=quality),))
            self.assertAlmostEqual(r.p, 0.5, msg=quality)  # Rohsignal 1
            self.assertAlmostEqual(r.delta, 1.0, msg=quality)

    def test_qualitaet_unter_deckel_skaliert(self):
        r = evaluate(h=H, playgroup=(
            p_ev(0.05, 0.20, quality_factor=0.25),))
        self.assertAlmostEqual(r.p, 0.25)
        r = evaluate(h=H, playgroup=(
            p_ev(-0.20, -0.05, quality_factor=1.0),))
        self.assertAlmostEqual(r.p, -0.5)  # Deckel symmetrisch

    def test_qualitaet_0_unbekannt_oder_ungueltig(self):
        for quality in (0.0, None):
            r = evaluate(h=H, playgroup=(
                p_ev(0.05, 0.20, quality_factor=quality),))
            self.assertIsNone(r.p, quality)
            self.assertEqual(r.status, "BLIND_ONLY", quality)
        for quality in (1.01, -0.1, True):
            with self.assertRaises(ValueError, msg=quality):
                evaluate(h=H, playgroup=(p_ev(quality_factor=quality),))


class TestStatuskette(unittest.TestCase):
    def test_keine_evidenz_none_stufe(self):
        r = evaluate(h=H)
        for fam in ("U", "P", "Q"):
            st = r.stage_of(fam)
            self.assertEqual((st.observed, st.joined, st.admissible,
                              st.contributing, st.stage),
                             (0, 0, 0, 0, "NONE"), fam)

    def test_observed_ohne_join(self):
        r = evaluate(h=H, usage=(u_ev(card_id="andere-karte"),),
                     playgroup=(p_ev(card_id=None),),
                     guides=q_pair(card_id="andere-karte"))
        self.assertEqual(r.stage_of("U").stage, "OBSERVED")
        self.assertEqual(r.stage_of("P").stage, "OBSERVED")
        self.assertEqual(r.stage_of("Q").stage, "OBSERVED")
        self.assertIsNone(r.delta)
        self.assertEqual(r.status, "BLIND_ONLY")

    def test_joined_aber_nicht_admissible(self):
        # Falscher Bracket / falscher Tisch / unbelegtes U-Negativ:
        # gejoint, aber nicht zulaessig.
        r = evaluate(h=H, usage=(u_ev(signal=-1.0, n_eff=1000.0),),
                     playgroup=(p_ev(brackets=(4,)),),
                     guides=q_pair(table_size=8))
        for fam in ("U", "P", "Q"):
            st = r.stage_of(fam)
            self.assertGreater(st.joined, 0, fam)
            self.assertEqual(st.admissible, 0, fam)
            self.assertEqual(st.stage, "JOINED", fam)
        self.assertIsNone(r.g)

    def test_admissible_aber_gate_faellt_nicht_contributing(self):
        # U n=99, P 299/Arm, Q nur 1 Quelle: zulaessig, traegt nicht.
        r = evaluate(h=H, usage=(u_ev(n_eff=99.0),),
                     playgroup=(p_ev(n_arm_a=299),), guides=q_pair()[:1])
        for fam in ("U", "P", "Q"):
            st = r.stage_of(fam)
            self.assertEqual(st.admissible, 1, fam)
            self.assertEqual(st.contributing, 0, fam)
            self.assertEqual(st.stage, "ADMISSIBLE", fam)
        self.assertIsNone(r.delta)
        self.assertEqual(r.status, "BLIND_ONLY")

    def test_contributing_inkl_neutral_und_zaehler_monoton(self):
        r = full(playgroup=(p_ev(ci_lo=-0.01, ci_hi=0.09),))  # P = 0 neutral
        self.assertEqual(r.p, 0.0)
        for fam in ("U", "P", "Q"):
            st = r.stage_of(fam)
            self.assertEqual(st.stage, "CONTRIBUTING", fam)
            self.assertGreaterEqual(st.observed, st.joined, fam)
            self.assertGreaterEqual(st.joined, st.admissible, fam)
            self.assertGreaterEqual(st.admissible, st.contributing, fam)
        self.assertEqual(r.stage_of("Q").contributing, 2)

    def test_duplikat_zaehlt_einmal_in_kette(self):
        r = evaluate(h=H, usage=(u_ev(), u_ev(), u_ev()))
        st = r.stage_of("U")
        self.assertEqual((st.observed, st.joined, st.admissible,
                          st.contributing), (3, 3, 1, 1))


class TestMaeGate(unittest.TestCase):
    def records(self, n=20, h=50.0, delta=4.0, ref=54.0, cmdr="tam"):
        return tuple(MaeRecord(cmdr, h, delta, ref) for _ in range(n))

    def test_gate_entscheidung_grenzen(self):
        self.assertEqual(mae_gate_decision(1.0, 0.001), "PASS")
        self.assertEqual(mae_gate_decision(4.0, 1.0), "PASS")
        self.assertEqual(mae_gate_decision(1.0, 0.0), "FAIL")  # strikt > 0
        self.assertEqual(mae_gate_decision(0.999, 0.5), "FAIL")
        self.assertEqual(mae_gate_decision(-1.0, 0.5), "FAIL")
        self.assertEqual(mae_gate_decision(None, 0.5), "UNKNOWN")
        self.assertEqual(mae_gate_decision(2.0, None), "UNKNOWN")

    def test_mehrwert_pass_mit_bootstrap(self):
        # MAE_H = 4, MAE_HDelta = 0, Mehrwert 4, Bootstrap konstant 4.
        r = mae_gate(self.records(), commander="tam")
        self.assertEqual(r.status, "PASS")
        self.assertAlmostEqual(r.mae_h, 4.0)
        self.assertAlmostEqual(r.mae_h_delta, 0.0)
        self.assertAlmostEqual(r.mehrwert, 4.0)
        self.assertGreater(r.lower95, 0.0)
        self.assertEqual((r.n_used, r.n_total), (20, 20))

    def test_mehrwert_unter_1_fail_trotz_positiver_untergrenze(self):
        # Delta hilft sicher, aber nur um 0.5 Punkte < 1.0.
        r = mae_gate(self.records(delta=0.5, ref=50.5), commander="tam")
        self.assertAlmostEqual(r.mehrwert, 0.5)
        self.assertGreater(r.lower95, 0.0)
        self.assertEqual(r.status, "FAIL")

    def test_negativer_mehrwert_fail(self):
        r = mae_gate(self.records(delta=-4.0, ref=54.0), commander="tam")
        self.assertLess(r.mehrwert, 0.0)
        self.assertEqual(r.status, "FAIL")

    def test_delta_unbekannt_ausgelassen_nicht_0_abdeckung(self):
        records = self.records(n=10) + tuple(
            MaeRecord("tam", 0.0, None, 100.0) for _ in range(10))
        r = mae_gate(records, commander="tam")
        self.assertEqual((r.n_used, r.n_total), (10, 20))
        self.assertAlmostEqual(r.mehrwert, 4.0)  # nicht verduennt
        self.assertEqual(r.status, "PASS")

    def test_kein_bestimmbares_delta_unknown_nicht_pass(self):
        records = tuple(MaeRecord("tam", 50.0, None, 54.0)
                        for _ in range(5))
        r = mae_gate(records, commander="tam")
        self.assertEqual(r.status, "UNKNOWN")
        self.assertIsNone(r.mehrwert)
        self.assertEqual(mae_gate((), commander="tam").status, "UNKNOWN")

    def test_je_commander_getrennt_und_reproduzierbar(self):
        records = self.records(cmdr="tam") + self.records(
            delta=0.5, ref=50.5, cmdr="chulane")
        self.assertEqual(mae_gate(records, commander="tam").status, "PASS")
        self.assertEqual(mae_gate(records, commander="chulane").status, "FAIL")
        self.assertEqual(mae_gate(records, commander="tam"),
                         mae_gate(records, commander="tam"))


class TestSonstigeInvarianten(unittest.TestCase):
    def test_preis_besitz_simulation_ohne_wirkung(self):
        basis = full()
        for over in (dict(price=9999.0), dict(owned=True),
                     dict(simulation_score=100.0),
                     dict(price=0.01, owned=False, simulation_score=-100.0)):
            r = full(**over)
            self.assertEqual((r.delta, r.g), (basis.delta, basis.g), over)

    def test_infinite_loop_flag_ohne_bonus(self):
        ohne, mit = full(), full(infinite_loop=True)
        self.assertEqual(mit.delta, ohne.delta)
        self.assertIn("infinite_loop", mit.flags)

    def test_bool_und_nan_sind_fehler(self):
        with self.assertRaises(ValueError):
            evaluate(h=True)
        with self.assertRaises(ValueError):
            evaluate(h=float("nan"))
        with self.assertRaises(ValueError):
            evaluate(h=H, usage=(u_ev(signal=float("inf")),))

    def test_reproduzierbarkeit_und_reihenfolge(self):
        self.assertEqual(len({full() for _ in range(50)}), 1)
        guides = q_pair(1, -1)
        self.assertEqual(evaluate(h=H, guides=guides),
                         evaluate(h=H, guides=guides[::-1]))


if __name__ == "__main__":
    unittest.main()

"""Synthetische Negativtests CCER V3 Phase A (nur lokal).

Ausfuehren:  python3 -m unittest -v   (in diesem Verzeichnis)
         oder python3 -m pytest -q    (falls pytest installiert ist)

Alle Zahlen sind synthetisch; Erwartungswerte von Hand aus den
Formeln im Auftrag abgeleitet.
"""

import unittest

from ccer_v3_reference import (
    ExpertEvidence,
    ExpertSource,
    PlaygroupEvidence,
    UsageEvidence,
    clip,
    compute_e,
    compute_h,
    compute_p,
    compute_u,
    conservative_bound,
    evaluate,
    round_score,
    shrunk_rate,
)

# H = 50 exakt: 0.45*100 + 0.25*20 + 0.30*0 + 0.30*0 = 45 + 5
K_H50 = dict(k1=100.0, k2=20.0, k3=0.0, k4=0.0)


def good_playgroup(**over):
    base = dict(ci_lo=0.02, ci_hi=0.08, n_arm_a=300, n_arm_b=300,
                n_pilots=20, n_decks=25, max_pilot_share=0.15)
    base.update(over)
    return PlaygroupEvidence(**base)


def sources(*specs):
    return ExpertEvidence(sources=tuple(ExpertSource(s, d) for s, d in specs))


class TestH(unittest.TestCase):
    def test_h_formel_woertlich(self):
        # 36 + 15 + 12 + 3 = 66
        self.assertAlmostEqual(compute_h(80, 60, 10, 40), 66.0)

    def test_h_clip_oben_und_unten(self):
        # Alle 100 -> roh 130 (Koeffizientensumme 1.30) -> clip 100
        self.assertEqual(compute_h(100, 100, 100, 100), 100.0)
        self.assertEqual(compute_h(0, 0, -10, 0), 0.0)

    def test_h_fehlende_komponente_ist_none_nicht_0(self):
        for args in [(None, 20, 0, 0), (100, None, 0, 0),
                     (100, 20, None, 0), (100, 20, 0, None)]:
            self.assertIsNone(compute_h(*args))


class TestShrinkageUndU(unittest.TestCase):
    def test_shrinkage_8_von_10_vs_800_von_1000(self):
        # Auftrag: 30,00 % vs 77,14 % bei p0 = 20 %
        self.assertAlmostEqual(shrunk_rate(8, 10, 0.20), 0.30, places=12)
        self.assertAlmostEqual(shrunk_rate(800, 1000, 0.20),
                               810 / 1050, places=12)
        self.assertAlmostEqual(shrunk_rate(800, 1000, 0.20), 0.7714, places=4)

    def test_kleine_stichprobe_trotz_80_prozent_unbekannt(self):
        # 8/10: N_eff = 10 < 30 -> U unbekannt, kein Bonus aus Shrinkage
        self.assertIsNone(compute_u(UsageEvidence(n=8, big_n=10, p0=0.20)))

    def test_grosse_stichprobe_bekommt_maximalen_bonus(self):
        # p_tilde 77,14 %, diff/0.40 > 1 -> clip -> U = 3
        self.assertEqual(compute_u(UsageEvidence(n=800, big_n=1000, p0=0.20)), 3.0)

    def test_u_mittelwert_und_abzug(self):
        # p_tilde=(100+10)/250=0.44, (0.44-0.20)/0.40=0.6 -> U=1.8
        self.assertAlmostEqual(
            compute_u(UsageEvidence(n=100, big_n=200, p0=0.20)), 1.8)
        # p_tilde=10/150=0.0667, diff/0.40=-1/3 -> U=-1.0
        self.assertAlmostEqual(
            compute_u(UsageEvidence(n=0, big_n=100, p0=0.20)), -1.0)

    def test_n_eff_grenze_30(self):
        self.assertIsNone(compute_u(UsageEvidence(
            n=15, big_n=100, p0=0.20, n_eff=29)))
        self.assertIsNotNone(compute_u(UsageEvidence(
            n=15, big_n=100, p0=0.20, n_eff=30)))

    def test_b5_10_von_10_kein_b3_bonus(self):
        # Nur B3-Baseline vorhanden, Karte B5, 10/10 -> kein Bonus,
        # U unbekannt (doppelt abgesichert: Baseline fehlt + N_eff<30)
        ev = UsageEvidence(n=10, big_n=10, bracket=5,
                           baselines={(3, 4): 0.20})
        self.assertIsNone(compute_u(ev))
        # Auch mit grosser Stichprobe: B5 darf B3-Baseline nicht nutzen
        ev_gross = UsageEvidence(n=1000, big_n=1000, bracket=5,
                                 baselines={(3, 4): 0.20})
        self.assertIsNone(compute_u(ev_gross))
        # Kontrolle: gleiche Daten als B3 -> Bonus existiert
        ev_b3 = UsageEvidence(n=1000, big_n=1000, bracket=3,
                              baselines={(3, 4): 0.20})
        self.assertEqual(compute_u(ev_b3), 3.0)

    def test_fehlende_edhrec_zeile_unbekannt(self):
        ev = UsageEvidence(n=800, big_n=1000, p0=0.20,
                           edhrec_row_present=False)
        self.assertIsNone(compute_u(ev))
        r = evaluate(**K_H50, usage=ev)
        self.assertEqual(r.g, r.h)
        self.assertEqual(r.status, "unbekannt")

    def test_neue_karte_kein_abzug(self):
        # 0 % Usage, aber neu -> unbekannt statt negativem U
        ev = UsageEvidence(n=0, big_n=1000, p0=0.20, is_new_card=True)
        self.assertIsNone(compute_u(ev))
        # Kontrolle: nicht neu -> Abzug existiert
        self.assertLess(compute_u(UsageEvidence(n=0, big_n=1000, p0=0.20)), 0)

    def test_abweichender_nenner_unbekannt(self):
        self.assertIsNone(compute_u(UsageEvidence(
            n=50, big_n=100, p0=0.20, denominator_consistent=False)))
        # n > N, N <= 0, n < 0: kein stilles Klemmen
        self.assertIsNone(compute_u(UsageEvidence(n=101, big_n=100, p0=0.20)))
        self.assertIsNone(compute_u(UsageEvidence(n=0, big_n=0, p0=0.20)))
        self.assertIsNone(compute_u(UsageEvidence(n=-1, big_n=100, p0=0.20)))

    def test_unbekanntes_bracket_unbekannt(self):
        ev = UsageEvidence(n=800, big_n=1000, bracket=None,
                           baselines={(3, 4): 0.20, (5, 4): 0.20})
        self.assertIsNone(compute_u(ev))
        r = evaluate(**K_H50, usage=ev)
        self.assertEqual((r.g, r.status), (50.0, "unbekannt"))

    def test_playgroup_4p_ungleich_8p(self):
        # Gleiche beobachtete Rate, andere Baseline je Pod-Groesse
        baselines = {(3, 4): 0.20, (3, 8): 0.50}
        u4 = compute_u(UsageEvidence(n=100, big_n=200, bracket=3,
                                     pod_size=4, baselines=baselines))
        u8 = compute_u(UsageEvidence(n=100, big_n=200, bracket=3,
                                     pod_size=8, baselines=baselines))
        self.assertAlmostEqual(u4, 1.8)
        # p_tilde=(100+25)/250=0.50 = p0 -> U=0 (belegt, nicht unbekannt)
        self.assertEqual(u8, 0.0)
        self.assertNotEqual(u4, u8)
        # Pod-Groesse ohne Baseline -> unbekannt
        self.assertIsNone(compute_u(UsageEvidence(
            n=100, big_n=200, bracket=3, pod_size=6, baselines=baselines)))

    def test_q_u_skaliert_und_wird_validiert(self):
        self.assertEqual(compute_u(UsageEvidence(
            n=800, big_n=1000, p0=0.20, q_u=0.5)), 1.5)
        with self.assertRaises(ValueError):
            compute_u(UsageEvidence(n=800, big_n=1000, p0=0.20, q_u=1.5))


class TestP(unittest.TestCase):
    def test_p_positiv_und_negativ_konservativ(self):
        # d* = 0.02 (naehere Grenze, nicht Punktschaetzer 0.05)
        self.assertAlmostEqual(compute_p(good_playgroup(
            point_estimate=0.05)), 1.6)
        self.assertAlmostEqual(compute_p(good_playgroup(
            ci_lo=-0.08, ci_hi=-0.02, point_estimate=-0.05)), -1.6)

    def test_ci_ueber_null_p_ist_0_gerichtet(self):
        # Punktschaetzer positiv, CI enthaelt 0 -> P = 0 (nicht None,
        # nicht positiv): Evidenz vorhanden, aber nicht gerichtet.
        p = compute_p(good_playgroup(ci_lo=-0.01, ci_hi=0.09,
                                     point_estimate=0.04))
        self.assertEqual(p, 0.0)
        self.assertIsNotNone(p)
        # CI-Grenze exakt 0 -> ebenfalls 0
        self.assertEqual(conservative_bound(0.0, 0.05), 0.0)
        self.assertEqual(conservative_bound(-0.05, 0.0), 0.0)

    def test_pilot_dominiert_blockiert(self):
        self.assertIsNone(compute_p(good_playgroup(max_pilot_share=0.16)))
        self.assertIsNone(compute_p(good_playgroup(max_pilot_share=0.90)))
        # Grenze exakt 15 % ist erlaubt (Tie-Case)
        self.assertIsNotNone(compute_p(good_playgroup(max_pilot_share=0.15)))

    def test_mindest_evidenz_gates(self):
        self.assertIsNone(compute_p(good_playgroup(n_arm_a=299)))
        self.assertIsNone(compute_p(good_playgroup(n_arm_b=299)))
        self.assertIsNone(compute_p(good_playgroup(n_pilots=19)))
        self.assertIsNone(compute_p(good_playgroup(n_decks=24)))
        # Exakte Mindestwerte passieren (good_playgroup nutzt sie)
        self.assertIsNotNone(compute_p(good_playgroup()))

    def test_ungueltiges_ci_unbekannt(self):
        self.assertIsNone(compute_p(good_playgroup(ci_lo=0.08, ci_hi=0.02)))

    def test_p_clip_bei_plus_minus_4(self):
        self.assertEqual(compute_p(good_playgroup(ci_lo=0.05, ci_hi=0.20)), 4.0)
        self.assertEqual(compute_p(good_playgroup(ci_lo=-0.20, ci_hi=-0.05)), -4.0)


class TestE(unittest.TestCase):
    def test_e_formel(self):
        # r+=2, r-=1 -> 1/5 = 0.2
        self.assertAlmostEqual(
            compute_e(sources(("a", 1), ("b", 1), ("c", -1))), 0.2)
        self.assertAlmostEqual(
            compute_e(sources(("a", 1), ("b", -1))), 0.0)

    def test_mindestens_zwei_unabhaengige_quellen(self):
        self.assertIsNone(compute_e(sources(("a", 1))))
        self.assertIsNone(compute_e(sources()))
        self.assertIsNone(compute_e(None))

    def test_doppelte_quelle_nicht_doppelt(self):
        # Dieselbe Quelle 5x positiv + 1 andere negativ:
        # gezaehlt wird r+=1, r-=1 -> E=0, nicht 4/7.
        ev = sources(("a", 1), ("a", 1), ("a", 1), ("a", 1), ("a", 1),
                     ("b", -1))
        self.assertEqual(compute_e(ev), 0.0)
        # Duplikate allein erzeugen keine zweite unabhaengige Quelle
        self.assertIsNone(compute_e(sources(("a", 1), ("a", 1))))

    def test_widerspruechliches_duplikat_wird_ausgeschlossen(self):
        # a widerspricht sich -> raus; bleiben b+, c+ -> 2/4 = 0.5
        ev = sources(("a", 1), ("a", -1), ("b", 1), ("c", 1))
        self.assertAlmostEqual(compute_e(ev), 0.5)
        # Reihenfolge darf nichts aendern (Reproduzierbarkeit)
        ev2 = sources(("c", 1), ("a", -1), ("b", 1), ("a", 1))
        self.assertEqual(compute_e(ev), compute_e(ev2))


class TestG(unittest.TestCase):
    def full_evidence(self):
        return dict(
            usage=UsageEvidence(n=100, big_n=200, p0=0.20),       # U=1.8
            playgroup=good_playgroup(),                            # P=1.6
            expert=sources(("a", 1), ("b", 1), ("c", -1)),         # E=0.2
        )

    def test_g_vollstaendig_status_ok(self):
        r = evaluate(**K_H50, **self.full_evidence())
        self.assertAlmostEqual(r.g, 53.6)
        self.assertEqual(r.status, "ok")

    def test_fehlende_evidenz_g_gleich_h_status_unbekannt(self):
        r = evaluate(**K_H50)
        self.assertEqual(r.g, r.h)
        self.assertEqual(r.g, 50.0)
        self.assertEqual(r.status, "unbekannt")
        self.assertIsNone(r.u)
        self.assertIsNone(r.p)
        self.assertIsNone(r.e)

    def test_teilweise_evidenz_wird_ausgelassen_nicht_genullt(self):
        # Nur U vorhanden: G = H + U, Status unbekannt
        r = evaluate(**K_H50, usage=UsageEvidence(n=100, big_n=200, p0=0.20))
        self.assertAlmostEqual(r.g, 51.8)
        self.assertEqual(r.status, "unbekannt")

    def test_h_fehlt_usage_100_prozent_kein_g(self):
        r = evaluate(k1=None, k2=20, k3=0, k4=0,
                     usage=UsageEvidence(n=1000, big_n=1000, p0=0.20),
                     playgroup=good_playgroup(ci_lo=0.05, ci_hi=0.20),
                     expert=sources(("a", 1), ("b", 1)))
        self.assertIsNone(r.h)
        self.assertEqual(r.u, 3.0)  # Usage maximal, rettet G nicht
        self.assertIsNone(r.g)
        self.assertEqual(r.status, "unbekannt")

    def test_regelfehler_hold_kein_g(self):
        r = evaluate(**K_H50, **self.full_evidence(), rule_error=True)
        self.assertEqual(r.status, "HOLD")
        self.assertIsNone(r.g)
        self.assertIn("rule_error", r.flags)

    def test_preis_besitz_simulation_aendern_g_nicht(self):
        basis = evaluate(**K_H50, **self.full_evidence())
        for over in [dict(price=0.01), dict(price=9999.0),
                     dict(owned=True), dict(owned=False),
                     dict(simulation_score=100.0),
                     dict(simulation_score=-100.0),
                     dict(price=500.0, owned=True, simulation_score=0.0)]:
            r = evaluate(**K_H50, **self.full_evidence(), **over)
            self.assertEqual(r.g, basis.g, over)
            self.assertEqual(r.status, basis.status, over)

    def test_commander_wechsel_isoliert(self):
        # Commander A: hohe Usage-Baseline-Lage; Commander B: niedrige.
        # Kein Zustand darf zwischen Aufrufen lecken, Reihenfolge egal.
        ev_a = dict(usage=UsageEvidence(n=800, big_n=1000, p0=0.20))
        ev_b = dict(usage=UsageEvidence(n=0, big_n=1000, p0=0.20))
        a1 = evaluate(**K_H50, commander_id="cmdr-a", **ev_a)
        b1 = evaluate(**K_H50, commander_id="cmdr-b", **ev_b)
        b2 = evaluate(**K_H50, commander_id="cmdr-b", **ev_b)
        a2 = evaluate(**K_H50, commander_id="cmdr-a", **ev_a)
        self.assertEqual(a1, a2)
        self.assertEqual(b1, b2)
        self.assertGreater(a1.g, b1.g)

    def test_infinite_loop_flag_ohne_bonus(self):
        ohne = evaluate(**K_H50, **self.full_evidence())
        mit = evaluate(**K_H50, **self.full_evidence(), infinite_loop=True)
        self.assertEqual(mit.g, ohne.g)
        self.assertIn("infinite_loop", mit.flags)
        self.assertNotIn("infinite_loop", ohne.flags)

    def test_max_delta_plus_minus_8(self):
        viele_plus = ExpertEvidence(sources=tuple(
            ExpertSource(f"s{i}", 1) for i in range(99)))  # E=99/101
        r_max = evaluate(
            **K_H50,
            usage=UsageEvidence(n=1000, big_n=1000, p0=0.0),   # U=3
            playgroup=good_playgroup(ci_lo=0.05, ci_hi=0.20),   # P=4
            expert=viele_plus)
        self.assertLess(r_max.delta, 8.0)
        self.assertGreater(r_max.delta, 7.9)
        viele_minus = ExpertEvidence(sources=tuple(
            ExpertSource(f"s{i}", -1) for i in range(99)))     # E=-99/101
        r_min = evaluate(
            **K_H50,
            usage=UsageEvidence(n=0, big_n=1000, p0=0.90),     # U=-3
            playgroup=good_playgroup(ci_lo=-0.20, ci_hi=-0.05),  # P=-4
            expert=viele_minus)
        self.assertGreater(r_min.delta, -8.0)
        self.assertLess(r_min.delta, -7.9)
        # Einzelkomponenten-Schranken
        self.assertLessEqual(abs(r_max.u), 3.0)
        self.assertLessEqual(abs(r_max.p), 4.0)
        self.assertLess(abs(r_max.e), 1.0)

    def test_g_clip_0_100(self):
        r = evaluate(k1=100, k2=100, k3=100, k4=100,
                     usage=UsageEvidence(n=1000, big_n=1000, p0=0.0))
        self.assertEqual(r.g, 100.0)

    def test_reproduzierbarkeit(self):
        ergebnisse = {evaluate(**K_H50, **self.full_evidence())
                      for _ in range(50)}
        self.assertEqual(len(ergebnisse), 1)


class TestRundungUndTies(unittest.TestCase):
    def test_clip_grenzen_exakt(self):
        self.assertEqual(clip(0, 100, 0), 0)
        self.assertEqual(clip(0, 100, 100), 100)
        self.assertEqual(clip(-1, 1, -1), -1)
        self.assertEqual(clip(-1, 1, 1), 1)

    def test_rundung_half_even_ties(self):
        self.assertEqual(round_score(2.345), 2.34)   # Tie -> gerade
        self.assertEqual(round_score(2.355), 2.36)   # Tie -> gerade
        self.assertEqual(round_score(-2.345), -2.34)
        self.assertEqual(round_score(2.344), 2.34)
        self.assertEqual(round_score(2.346), 2.35)
        self.assertEqual(round_score(50.0), 50.0)

    def test_kein_negatives_null_ergebnis(self):
        # P aus CI ueber 0 und E bei Gleichstand: +0.0, nicht -0.0
        p = compute_p(good_playgroup(ci_lo=-0.01, ci_hi=0.01))
        self.assertEqual(str(p), "0.0")
        e = compute_e(sources(("a", 1), ("b", -1)))
        self.assertEqual(str(e), "0.0")

    def test_u_exakt_an_clip_grenze(self):
        # p_tilde - p0 exakt 0.40 -> U exakt 3, kein Ueberschuss
        # p0=0.20, gesucht p_tilde=0.60: (n+10)/(N+50)=0.6, N=200 -> n=140
        self.assertAlmostEqual(
            compute_u(UsageEvidence(n=140, big_n=200, p0=0.20)), 3.0)


if __name__ == "__main__":
    unittest.main()

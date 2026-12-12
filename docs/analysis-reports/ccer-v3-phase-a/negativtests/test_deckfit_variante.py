"""CCER V3 Phase A -- Deck-Fit-Variante, externe Kappe +-4 (NUR lokal).

Synthetische Referenzimplementierung + Negativtests in einer Datei.
Kein Produktionscode, keine Repo-Integration, nichts gepusht.
Die bestehende Referenz (ccer_v3_reference.py) wird nicht geaendert;
sie wird hier nur fuer den Rundungsvergleich importiert.

Variante (woertlich aus dem Auftrag):
    Delta_roh = 1,5*U + 2,0*P + 0,5*Q
    Delta     = clip(-4, +4, Delta_roh)     (externe Kappe)
    G         = clip(0, 100, H + Delta), half-up gerundet
    2*4 = 8 < Rauschgate 10: selbst zwei Karten an entgegengesetzten
    Kappen unterscheiden sich extern um hoechstens 8 Punkte.

Synthetische Annahmen, wo der Auftrag nur die Regel nennt
(kleinste ausfuehrbare Lesart, hier ausgewiesen statt still gesetzt):
    * U/P/Q sind normierte Einheitssignale in [-1, 1]; die
      Koeffizienten 1,5/2,0/0,5 sind damit die maximalen
      Punktbeitraege je Komponente und summieren sich exakt auf die
      Kappe 4. Die Kappe wird trotzdem als eigenstaendiger externer
      Clip nach der Summe angewendet (harte Garantie auch dann, wenn
      sich Komponentenbereiche spaeter aendern) und direkt getestet.
    * Mindest-n: Nutzung (U) n_eff >= 100, Spielresultate (P)
      >= 200 je Arm. Darunter ist die Komponente unbekannt (None),
      nicht 0. Q hat kein Mindest-n im Auftrag.
    * Kontextfaktoren je Evidenzgruppe: "exact" = 1,0,
      "adjacent" = 0,5, "distant" = 0,25. Fehlender Kontext ->
      Gruppe unbekannt (kein Default 1,0); ungueltiges Label ->
      ValueError (Programmier-/Vertragsfehler, wie q in der
      Referenz). Signal ausserhalb [-1, 1] -> ValueError.
    * Lineage: Evidenz mit gleicher evidence_family_id ODER gleicher
      lineage_id zaehlt einmal (transitiv ueber beide Schluessel,
      global ueber alle Komponenten). Duplikate blaehen weder Signal
      noch n auf: je Gruppe zaehlt das Minimum der gemeldeten
      n-Werte (konservativ). Widerspruechliche Signale innerhalb
      einer Gruppe, eine Gruppe ueber mehrere Komponenten oder
      fehlende IDs (beide None) -> Gruppe ausgeschlossen/unbekannt.
      Unabhaengige Gruppen derselben Komponente werden gepoolt
      (n summiert; Signal n-gewichtet, Q ungewichtet).
    * Cast-vs-Library ist nur deskriptiv: wird unveraendert im
      Ergebnis mitgefuehrt und geht in keine Formel ein.
    * Fehlende Komponente = None, wird in Delta ausgelassen,
      Status "unbekannt" (wie Referenz). Fehlen alle, ist Delta
      None (nicht 0) und G = H unveraendert, Status "unbekannt".
      Fehlt H, gibt es kein G -- auch nicht bei maximaler Evidenz.
    * Rundung: Decimal ROUND_HALF_UP (Ties weg von 0), 2 Stellen,
      bewusst gegen das ties-to-even (ROUND_HALF_EVEN) der
      bestehenden Referenz abgegrenzt; Abweichungsbeispiel im Test.

Ausfuehren:  python3 -m unittest test_deckfit_variante -v
         oder python3 -m unittest -v   (ganze Matrix)
"""

from __future__ import annotations

import math
import unittest
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from ccer_v3_reference import round_score as round_half_even

# ------------------------------------------------------------ Konstanten

COEF_U, COEF_P, COEF_Q = 1.5, 2.0, 0.5
EXTERNAL_CAP = 4.0
NOISE_GATE = 10.0
MIN_N_EFF_USAGE = 100.0
MIN_N_PER_ARM_GAMES = 200
CONTEXT_FACTORS = {"exact": 1.0, "adjacent": 0.5, "distant": 0.25}


def clip(lo: float, hi: float, value: float) -> float:
    return max(lo, min(hi, value))


def round_half_up(value: float, digits: int = 2) -> float:
    """Half-up (Ties weg von 0), ueber str(value) gegen Float-Reste."""
    quantum = Decimal(1).scaleb(-digits)
    result = float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))
    return 0.0 if result == 0.0 else result  # kein -0.0


def delta_from_signals(u: float, p: float, q: float) -> float:
    """Reine Formel 1,5U + 2,0P + 0,5Q, ohne Validierung/Kappe."""
    return COEF_U * u + COEF_P * p + COEF_Q * q


def apply_external_cap(delta_raw: float) -> float:
    """Externe Kappe +-4, strikt nach der Summe angewendet."""
    return clip(-EXTERNAL_CAP, EXTERNAL_CAP, delta_raw)


# ------------------------------------------------------------ Evidenz


@dataclass(frozen=True)
class EvidenceItem:
    component: str  # "U" | "P" | "Q"
    signal: float | None  # Einheitssignal in [-1, 1], None = unbekannt
    context: str | None = "exact"  # exact/adjacent/distant, None = unbekannt
    evidence_family_id: str | None = None
    lineage_id: str | None = None
    n_eff: float | None = None  # nur U
    n_arm_a: int | None = None  # nur P
    n_arm_b: int | None = None  # nur P


@dataclass(frozen=True)
class DeckFitResult:
    h: float | None
    u_signal: float | None  # effektives Einheitssignal nach Kontext/Pooling
    p_signal: float | None
    q_signal: float | None
    delta_raw: float | None  # None, wenn keine Komponente bekannt
    delta: float | None  # nach externer Kappe +-4
    g: float | None
    status: str  # "ok" | "unbekannt"
    groups_used: int = 0
    groups_excluded: int = 0
    # Nur deskriptiv, ohne jede Scorewirkung:
    cast_share: float | None = None
    library_share: float | None = None
    flags: tuple[str, ...] = field(default_factory=tuple)


def _validate_item(item: EvidenceItem) -> None:
    if item.component not in ("U", "P", "Q"):
        raise ValueError(f"component muss U/P/Q sein, war {item.component!r}")
    if item.signal is not None and (
        not math.isfinite(item.signal) or not (-1.0 <= item.signal <= 1.0)
    ):
        raise ValueError(f"signal muss in [-1, 1] liegen, war {item.signal!r}")
    if item.context is not None and item.context not in CONTEXT_FACTORS:
        raise ValueError(f"context ungueltig: {item.context!r}")


def _lineage_groups(
    items: tuple[EvidenceItem, ...],
) -> list[list[EvidenceItem]]:
    """Union-Find: gleiche family_id ODER lineage_id = eine Gruppe.

    Items ohne jede ID bilden eine eigene (spaeter ausgeschlossene)
    Gruppe -- ohne IDs ist Unabhaengigkeit nicht belegbar.
    """
    parent = list(range(len(items)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    seen: dict[tuple[str, str], int] = {}
    for i, item in enumerate(items):
        for kind, key in (
            ("family", item.evidence_family_id),
            ("lineage", item.lineage_id),
        ):
            if key:  # None und "" zaehlen als fehlend
                if (kind, key) in seen:
                    union(i, seen[(kind, key)])
                else:
                    seen[(kind, key)] = i
    groups: dict[int, list[EvidenceItem]] = {}
    for i, item in enumerate(items):
        groups.setdefault(find(i), []).append(item)
    return list(groups.values())


@dataclass(frozen=True)
class _Group:
    component: str
    effective_signal: float  # Signal * Kontextfaktor (Minimum der Gruppe)
    weight: float  # U: n_eff, P: Spiele gesamt, Q: 1
    n_eff: float = 0.0
    n_arm_a: int = 0
    n_arm_b: int = 0


def _usable_group(items: list[EvidenceItem]) -> _Group | None:
    """Eine Lineage-Gruppe -> hoechstens ein Beitrag, sonst None."""
    if any(not it.evidence_family_id and not it.lineage_id for it in items):
        return None  # Unabhaengigkeit nicht belegbar
    if len({it.component for it in items}) != 1:
        return None  # dieselbe Lineage als U und P: mehrdeutig, raus
    signals = {it.signal for it in items}
    if len(signals) != 1 or None in signals:
        return None  # fehlend oder widerspruechlich -> unbekannt
    if any(it.context is None for it in items):
        return None  # Kontext unbekannt, kein Default 1,0
    factor = min(CONTEXT_FACTORS[it.context] for it in items if it.context)
    component = items[0].component
    signal = items[0].signal
    assert signal is not None
    if component == "U":
        if any(it.n_eff is None or not math.isfinite(it.n_eff) for it in items):
            return None
        n_eff = min(it.n_eff for it in items if it.n_eff is not None)
        if n_eff < 0:
            return None
        return _Group(component, signal * factor, weight=n_eff, n_eff=n_eff)
    if component == "P":
        if any(it.n_arm_a is None or it.n_arm_b is None for it in items):
            return None
        arm_a = min(it.n_arm_a for it in items if it.n_arm_a is not None)
        arm_b = min(it.n_arm_b for it in items if it.n_arm_b is not None)
        if arm_a < 0 or arm_b < 0:
            return None
        return _Group(
            component, signal * factor, weight=float(arm_a + arm_b),
            n_arm_a=arm_a, n_arm_b=arm_b,
        )
    return _Group(component, signal * factor, weight=1.0)


def _component_signal(component: str, groups: list[_Group]) -> float | None:
    """Pooling unabhaengiger Gruppen + Mindest-n-Gates; None = unbekannt."""
    own = [g for g in groups if g.component == component]
    if not own:
        return None
    if component == "U" and sum(g.n_eff for g in own) < MIN_N_EFF_USAGE:
        return None
    if component == "P" and (
        sum(g.n_arm_a for g in own) < MIN_N_PER_ARM_GAMES
        or sum(g.n_arm_b for g in own) < MIN_N_PER_ARM_GAMES
    ):
        return None
    total_weight = sum(g.weight for g in own)
    if total_weight <= 0:
        return None
    return sum(g.effective_signal * g.weight for g in own) / total_weight


def evaluate_deckfit(
    *,
    h: float | None,
    evidence: tuple[EvidenceItem, ...] = (),
    cast_share: float | None = None,
    library_share: float | None = None,
) -> DeckFitResult:
    """Deck-Fit-Variante. Cast/Library nur deskriptiv (kein Score)."""
    for item in evidence:
        _validate_item(item)
    groups = _lineage_groups(evidence)
    usable = [g for g in (_usable_group(items) for items in groups) if g]
    u = _component_signal("U", usable)
    p = _component_signal("P", usable)
    q = _component_signal("Q", usable)

    present = [
        (coef, sig)
        for coef, sig in ((COEF_U, u), (COEF_P, p), (COEF_Q, q))
        if sig is not None
    ]
    if present:
        delta_raw: float | None = sum(coef * sig for coef, sig in present)
        delta: float | None = apply_external_cap(delta_raw)
    else:
        delta_raw = delta = None
    status = "ok" if len(present) == 3 else "unbekannt"

    if h is None or not math.isfinite(h):
        # H fehlt -> kein G, auch nicht bei maximaler Evidenz.
        return DeckFitResult(
            h=None, u_signal=u, p_signal=p, q_signal=q,
            delta_raw=delta_raw, delta=delta, g=None, status="unbekannt",
            groups_used=len(usable), groups_excluded=len(groups) - len(usable),
            cast_share=cast_share, library_share=library_share,
        )
    g = round_half_up(clip(0.0, 100.0, h + (delta if delta is not None else 0.0)))
    return DeckFitResult(
        h=h, u_signal=u, p_signal=p, q_signal=q,
        delta_raw=delta_raw, delta=delta, g=g, status=status,
        groups_used=len(usable), groups_excluded=len(groups) - len(usable),
        cast_share=cast_share, library_share=library_share,
    )


# ------------------------------------------------------------ Test-Helfer


def ev_u(signal=1.0, n_eff=100.0, context="exact", fam="fam-u", lin="lin-u"):
    return EvidenceItem("U", signal, context, fam, lin, n_eff=n_eff)


def ev_p(signal=1.0, arm_a=200, arm_b=200, context="exact",
         fam="fam-p", lin="lin-p"):
    return EvidenceItem("P", signal, context, fam, lin,
                        n_arm_a=arm_a, n_arm_b=arm_b)


def ev_q(signal=1.0, context="exact", fam="fam-q", lin="lin-q"):
    return EvidenceItem("Q", signal, context, fam, lin)


def full(u=1.0, p=1.0, q=1.0, **over):
    """Volle Evidenz an den Mindest-n-Grenzen, H=50."""
    kw = dict(h=50.0, evidence=(ev_u(u), ev_p(p), ev_q(q)))
    kw.update(over)
    return evaluate_deckfit(**kw)


# ------------------------------------------------------------ Tests


class TestDeltaFormelUndKappe(unittest.TestCase):
    def test_delta_formel_woertlich(self):
        # 1,5*0,4 + 2,0*(-0,2) + 0,5*0,8 = 0,6 - 0,4 + 0,4 = 0,6
        self.assertAlmostEqual(delta_from_signals(0.4, -0.2, 0.8), 0.6)
        r = full(u=0.4, p=-0.2, q=0.8)
        self.assertAlmostEqual(r.delta_raw, 0.6)
        self.assertAlmostEqual(r.delta, 0.6)
        self.assertAlmostEqual(r.g, 50.6)
        self.assertEqual(r.status, "ok")

    def test_koeffizienten_isoliert(self):
        self.assertAlmostEqual(full(u=1, p=0, q=0).delta, 1.5)
        self.assertAlmostEqual(full(u=0, p=1, q=0).delta, 2.0)
        self.assertAlmostEqual(full(u=0, p=0, q=1).delta, 0.5)
        self.assertAlmostEqual(full(u=-1, p=0, q=0).delta, -1.5)
        self.assertAlmostEqual(full(u=0, p=-1, q=0).delta, -2.0)
        self.assertAlmostEqual(full(u=0, p=0, q=-1).delta, -0.5)

    def test_kappe_plus_minus_4_strikt(self):
        # Externer Clip nach der Summe, auch weit jenseits der Kappe.
        self.assertEqual(apply_external_cap(4.0), 4.0)
        self.assertEqual(apply_external_cap(4.0001), 4.0)
        self.assertEqual(apply_external_cap(13.0), 4.0)
        self.assertEqual(apply_external_cap(-4.0), -4.0)
        self.assertEqual(apply_external_cap(-4.0001), -4.0)
        self.assertEqual(apply_external_cap(-13.0), -4.0)
        self.assertEqual(apply_external_cap(3.9999), 3.9999)
        # Hypothetisch groessere Signale wuerden roh 8 ergeben -> 4.
        self.assertEqual(
            apply_external_cap(delta_from_signals(2.0, 2.0, 2.0)), 4.0)

    def test_max_delta_exakt_4_und_rauschgate(self):
        r_max, r_min = full(1, 1, 1), full(-1, -1, -1)
        self.assertEqual(r_max.delta, 4.0)
        self.assertEqual(r_min.delta, -4.0)
        self.assertEqual((r_max.g, r_min.g), (54.0, 46.0))
        # 2*4 = 8 < Rauschgate 10: externe Evidenz allein kann zwei
        # Karten nie um das Rauschgate auseinanderziehen.
        self.assertLess(2 * EXTERNAL_CAP, NOISE_GATE)
        self.assertLess(r_max.g - r_min.g, NOISE_GATE)

    def test_signal_ausserhalb_einheit_ist_fehler(self):
        with self.assertRaises(ValueError):
            evaluate_deckfit(h=50.0, evidence=(ev_u(signal=1.01),))
        with self.assertRaises(ValueError):
            evaluate_deckfit(h=50.0, evidence=(ev_p(signal=-1.5),))

    def test_g_clip_0_100(self):
        self.assertEqual(full(h=99.0).g, 100.0)
        self.assertEqual(full(-1, -1, -1, h=1.0).g, 0.0)


class TestSchwellen(unittest.TestCase):
    def test_nutzung_99_unbekannt_100_ok(self):
        r99 = evaluate_deckfit(h=50.0, evidence=(ev_u(n_eff=99.0),))
        self.assertIsNone(r99.u_signal)
        self.assertIsNone(r99.delta)
        self.assertEqual(r99.status, "unbekannt")
        self.assertIsNone(
            evaluate_deckfit(h=50.0, evidence=(ev_u(n_eff=99.999),)).u_signal)
        r100 = evaluate_deckfit(h=50.0, evidence=(ev_u(n_eff=100.0),))
        self.assertEqual(r100.u_signal, 1.0)
        self.assertAlmostEqual(r100.delta, 1.5)

    def test_spiele_199_unbekannt_200_ok_je_arm(self):
        for arm_a, arm_b in [(199, 200), (200, 199), (199, 1000), (1000, 199)]:
            r = evaluate_deckfit(
                h=50.0, evidence=(ev_p(arm_a=arm_a, arm_b=arm_b),))
            self.assertIsNone(r.p_signal, (arm_a, arm_b))
            self.assertEqual(r.status, "unbekannt")
        r = evaluate_deckfit(h=50.0, evidence=(ev_p(arm_a=200, arm_b=200),))
        self.assertEqual(r.p_signal, 1.0)
        self.assertAlmostEqual(r.delta, 2.0)

    def test_fehlendes_n_unbekannt_nicht_0(self):
        self.assertIsNone(evaluate_deckfit(
            h=50.0, evidence=(ev_u(n_eff=None),)).u_signal)
        self.assertIsNone(evaluate_deckfit(
            h=50.0, evidence=(ev_p(arm_a=None),)).p_signal)
        self.assertIsNone(evaluate_deckfit(
            h=50.0, evidence=(ev_p(arm_b=None),)).p_signal)

    def test_q_ohne_mindest_n(self):
        r = evaluate_deckfit(h=50.0, evidence=(ev_q(signal=0.8),))
        self.assertAlmostEqual(r.q_signal, 0.8)
        self.assertAlmostEqual(r.delta, 0.4)
        self.assertEqual(r.status, "unbekannt")  # U/P fehlen weiterhin


class TestKontextfaktoren(unittest.TestCase):
    def test_faktoren_1_05_025(self):
        for context, factor in [("exact", 1.0), ("adjacent", 0.5),
                                ("distant", 0.25)]:
            r = evaluate_deckfit(
                h=50.0, evidence=(ev_u(context=context),))
            self.assertAlmostEqual(r.u_signal, factor, msg=context)
            self.assertAlmostEqual(r.delta, 1.5 * factor, msg=context)

    def test_kontext_skaliert_alle_komponenten(self):
        evidence = (ev_u(context="adjacent"), ev_p(context="distant"),
                    ev_q(context="adjacent"))
        r = evaluate_deckfit(h=50.0, evidence=evidence)
        # 1,5*0,5 + 2,0*0,25 + 0,5*0,5 = 0,75 + 0,5 + 0,25 = 1,5
        self.assertAlmostEqual(r.delta, 1.5)
        self.assertEqual(r.status, "ok")

    def test_negatives_signal_kontext_daempft_abzug(self):
        r = evaluate_deckfit(
            h=50.0, evidence=(ev_p(signal=-1.0, context="distant"),))
        self.assertAlmostEqual(r.delta, -0.5)

    def test_fehlender_kontext_unbekannt_kein_default(self):
        r = evaluate_deckfit(h=50.0, evidence=(ev_u(context=None),))
        self.assertIsNone(r.u_signal)
        self.assertEqual(r.groups_excluded, 1)

    def test_ungueltiger_kontext_ist_fehler(self):
        with self.assertRaises(ValueError):
            evaluate_deckfit(h=50.0, evidence=(ev_u(context="fern"),))


class TestCastLibraryDeskriptiv(unittest.TestCase):
    def test_cast_library_ohne_wirkung(self):
        basis = full(cast_share=0.5, library_share=0.5)
        for cast, library in [(0.0, 1.0), (1.0, 0.0), (None, None),
                              (0.99, 0.01), (999.0, -999.0)]:
            r = full(cast_share=cast, library_share=library)
            self.assertEqual(r.delta, basis.delta, (cast, library))
            self.assertEqual(r.g, basis.g, (cast, library))
            self.assertEqual(r.status, basis.status, (cast, library))
            # Deskriptiv unveraendert mitgefuehrt:
            self.assertEqual((r.cast_share, r.library_share), (cast, library))


class TestHalfUpRundung(unittest.TestCase):
    def test_half_up_tie_faelle(self):
        self.assertEqual(round_half_up(2.345), 2.35)
        self.assertEqual(round_half_up(2.355), 2.36)
        self.assertEqual(round_half_up(2.5, digits=0), 3.0)
        self.assertEqual(round_half_up(-2.5, digits=0), -3.0)  # weg von 0
        self.assertEqual(round_half_up(-2.345), -2.35)
        self.assertEqual(round_half_up(2.344), 2.34)  # kein Tie
        self.assertEqual(round_half_up(2.346), 2.35)
        self.assertEqual(round_half_up(-0.001), 0.0)
        self.assertEqual(str(round_half_up(-0.001)), "0.0")  # kein -0.0

    def test_abweichung_gegen_ties_to_even(self):
        # Beispiel mit Abweichung: 2,345 -> half-up 2,35,
        # ties-to-even (bestehende Referenz) 2,34.
        self.assertEqual(round_half_up(2.345), 2.35)
        self.assertEqual(round_half_even(2.345), 2.34)
        self.assertNotEqual(round_half_up(2.345), round_half_even(2.345))
        self.assertEqual(round_half_up(2.5, digits=0), 3.0)
        self.assertEqual(round_half_even(2.5, digits=0), 2.0)
        # Ohne Tie bzw. bei gerader Zielziffer stimmen beide ueberein:
        self.assertEqual(round_half_up(2.355), round_half_even(2.355))

    def test_half_up_in_g_integriert(self):
        # Q=0,01 -> Delta 0,005; H=50 -> G roh 50,005 -> half-up 50,01
        # (ties-to-even waere 50,00).
        r = evaluate_deckfit(h=50.0, evidence=(ev_q(signal=0.01),))
        self.assertAlmostEqual(r.delta, 0.005)
        self.assertEqual(r.g, 50.01)
        self.assertEqual(round_half_even(50.005), 50.0)


class TestLineageDedup(unittest.TestCase):
    def test_gleiche_family_und_lineage_zaehlt_einmal(self):
        einmal = evaluate_deckfit(h=50.0, evidence=(ev_u(n_eff=100.0),))
        dreimal = evaluate_deckfit(
            h=50.0, evidence=(ev_u(n_eff=100.0),) * 3)
        self.assertEqual(dreimal.u_signal, einmal.u_signal)
        self.assertEqual(dreimal.delta, einmal.delta)
        self.assertEqual(dreimal.groups_used, 1)

    def test_duplikat_blaeht_n_nicht_auf(self):
        # Zwei Kopien a n_eff=60, gleiche Lineage: gesamt 60 < 100.
        r = evaluate_deckfit(
            h=50.0, evidence=(ev_u(n_eff=60.0), ev_u(n_eff=60.0)))
        self.assertIsNone(r.u_signal)
        # Spiele: zwei Kopien a 150/Arm, gleiche Lineage: 150 < 200.
        r = evaluate_deckfit(
            h=50.0, evidence=(ev_p(arm_a=150, arm_b=150),) * 2)
        self.assertIsNone(r.p_signal)

    def test_gleiche_family_oder_gleiche_lineage_reicht(self):
        # Gleiche family, verschiedene lineage -> einmal (60 < 100).
        r = evaluate_deckfit(h=50.0, evidence=(
            ev_u(n_eff=60.0, fam="fam-x", lin="lin-1"),
            ev_u(n_eff=60.0, fam="fam-x", lin="lin-2")))
        self.assertIsNone(r.u_signal)
        # Gleiche lineage, verschiedene family -> einmal.
        r = evaluate_deckfit(h=50.0, evidence=(
            ev_u(n_eff=60.0, fam="fam-1", lin="lin-x"),
            ev_u(n_eff=60.0, fam="fam-2", lin="lin-x")))
        self.assertIsNone(r.u_signal)

    def test_transitive_kette_zaehlt_einmal(self):
        # A-B teilen family, B-C teilen lineage -> alle eine Gruppe.
        r = evaluate_deckfit(h=50.0, evidence=(
            ev_u(n_eff=60.0, fam="fam-x", lin="lin-1"),
            ev_u(n_eff=60.0, fam="fam-x", lin="lin-2"),
            ev_u(n_eff=60.0, fam="fam-y", lin="lin-2")))
        self.assertIsNone(r.u_signal)  # 60, nicht 180
        self.assertEqual(r.groups_used, 1)

    def test_unabhaengige_lineages_poolen_n_und_signal(self):
        # 60 + 40 = 100 erreicht die Schwelle; Signal n-gewichtet:
        # (60*1 + 40*(-1)) / 100 = 0,2 -> Delta 0,3.
        r = evaluate_deckfit(h=50.0, evidence=(
            ev_u(signal=1.0, n_eff=60.0, fam="fam-1", lin="lin-1"),
            ev_u(signal=-1.0, n_eff=40.0, fam="fam-2", lin="lin-2")))
        self.assertAlmostEqual(r.u_signal, 0.2)
        self.assertAlmostEqual(r.delta, 0.3)
        self.assertEqual(r.groups_used, 2)
        # Spiele unabhaengig: 100 + 100 je Arm = 200.
        r = evaluate_deckfit(h=50.0, evidence=(
            ev_p(arm_a=100, arm_b=100, fam="fam-1", lin="lin-1"),
            ev_p(arm_a=100, arm_b=100, fam="fam-2", lin="lin-2")))
        self.assertEqual(r.p_signal, 1.0)

    def test_widerspruechliches_duplikat_ausgeschlossen(self):
        r = evaluate_deckfit(h=50.0, evidence=(
            ev_u(signal=1.0), ev_u(signal=-1.0)))
        self.assertIsNone(r.u_signal)
        self.assertEqual((r.groups_used, r.groups_excluded), (0, 1))
        # Reihenfolge darf nichts aendern.
        r2 = evaluate_deckfit(h=50.0, evidence=(
            ev_u(signal=-1.0), ev_u(signal=1.0)))
        self.assertEqual(r, r2)

    def test_gleiche_lineage_ueber_komponenten_ausgeschlossen(self):
        # Dieselbe Lineage als U und als P darf nicht doppelt zaehlen;
        # mehrdeutig -> beide unbekannt, Q bleibt.
        r = evaluate_deckfit(h=50.0, evidence=(
            ev_u(fam="fam-x", lin="lin-x"),
            ev_p(fam="fam-x", lin="lin-x"),
            ev_q()))
        self.assertIsNone(r.u_signal)
        self.assertIsNone(r.p_signal)
        self.assertEqual(r.q_signal, 1.0)
        self.assertAlmostEqual(r.delta, 0.5)
        self.assertEqual(r.status, "unbekannt")

    def test_fehlende_ids_unbekannt(self):
        r = evaluate_deckfit(h=50.0, evidence=(
            ev_u(fam=None, lin=None),))
        self.assertIsNone(r.u_signal)
        self.assertEqual(r.groups_excluded, 1)
        # Eine ID genuegt zur Dedup-Faehigkeit.
        r = evaluate_deckfit(h=50.0, evidence=(ev_u(fam=None, lin="lin-1"),))
        self.assertEqual(r.u_signal, 1.0)


class TestFehlendUnbekanntUndH(unittest.TestCase):
    def test_keine_evidenz_delta_none_g_gleich_h(self):
        r = evaluate_deckfit(h=50.0)
        self.assertIsNone(r.u_signal)
        self.assertIsNone(r.p_signal)
        self.assertIsNone(r.q_signal)
        self.assertIsNone(r.delta)  # unbekannt, nicht 0
        self.assertEqual(r.g, 50.0)  # H unveraendert (Referenz-Konvention)
        self.assertEqual(r.status, "unbekannt")

    def test_fehlendes_signal_unbekannt_nicht_0(self):
        r = evaluate_deckfit(h=50.0, evidence=(ev_u(signal=None),))
        self.assertIsNone(r.u_signal)
        self.assertIsNone(r.delta)
        # Kontrolle: belegtes Signal 0 ist bekannt und ergibt Delta 0.
        r0 = full(u=0.0, p=0.0, q=0.0)
        self.assertEqual(r0.delta, 0.0)
        self.assertIsNotNone(r0.delta)
        self.assertEqual(r0.status, "ok")
        self.assertEqual(r0.g, 50.0)

    def test_teilweise_evidenz_ausgelassen_status_unbekannt(self):
        r = evaluate_deckfit(h=50.0, evidence=(ev_u(), ev_q()))
        self.assertIsNone(r.p_signal)
        self.assertAlmostEqual(r.delta, 1.5 + 0.5)
        self.assertAlmostEqual(r.g, 52.0)
        self.assertEqual(r.status, "unbekannt")

    def test_h_fehlt_kein_g_trotz_maximaler_evidenz(self):
        r = evaluate_deckfit(
            h=None, evidence=(ev_u(), ev_p(), ev_q()),
            cast_share=1.0, library_share=0.0)
        self.assertEqual(r.delta, 4.0)  # Delta rechenbar ...
        self.assertIsNone(r.g)  # ... aber kein G ohne H
        self.assertEqual(r.status, "unbekannt")

    def test_reproduzierbarkeit(self):
        ergebnisse = {full(u=0.4, p=-0.2, q=0.8) for _ in range(50)}
        self.assertEqual(len(ergebnisse), 1)


if __name__ == "__main__":
    unittest.main()

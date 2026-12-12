"""CCER V3 Phase A -- synthetische Referenzimplementierung (NUR lokal).

Kein Produktionscode, keine Repo-Integration. Zweck: die im Auftrag
genannten Formeln woertlich ausfuehrbar machen und per Negativtests
pruefen, dass fehlende/fehlerhafte Evidenz NICHT still zu 0 oder zu
einem Bonus/Abzug wird.

Formeln (woertlich aus dem Auftrag):
    H = clip(0, 100, 0.45*K1 + 0.25*K2 + 0.30*K4 + 0.30*K3)
    G = clip(0, 100, H + U + P + E)
    U = 3 * q_U * clip(-1, 1, (p_tilde - p0) / 0.40)
        p_tilde = (n + kappa*p0) / (N + kappa), kappa = 50
        N_eff >= 30, sonst unbekannt
    P = 4 * q_P * clip(-1, 1, d_star / 0.05)
        d_star = konservative 95%-Intervallgrenze
                 (0, wenn das Intervall 0 enthaelt)
        Mindest-n 300/Arm, >= 20 Piloten, >= 25 Decks,
        <= 15 % Anteil eines einzelnen Piloten
    E = (r_plus - r_minus) / (r_plus + r_minus + 2) * q_E
        >= 2 unabhaengige Quellen

Konventionen:
    * Unbekannt ist None, niemals 0.
    * Fehlende Evidenz (U/P/E = None) wird in G ausgelassen, der
      Status ist dann "unbekannt".
    * Fehlt H, gibt es kein G (auch nicht bei maximaler Usage).
    * Regelfehler -> Status "HOLD", kein G.
    * Preis / Besitz / Simulation / Infinite-Loop-Flag haben keine
      Scorewirkung (werden entgegengenommen bzw. als Flag gefuehrt,
      gehen aber in keine Formel ein).

Offene Auffaelligkeit (bewusst NICHT still korrigiert):
    Die H-Koeffizienten summieren sich auf 1.30
    (0.45 + 0.25 + 0.30 + 0.30). Implementiert ist die Formel
    woertlich inkl. clip(0, 100, ...); eine Normalisierung waere
    eine inhaltliche Entscheidung ausserhalb dieses Auftrags.

Synthetische Annahmen, wo der Auftrag nur den Testfall nennt:
    * Baseline p0 wird ueber (Bracket, Pod-Groesse) aufgeloest,
      wenn ein Baseline-Dict uebergeben wird; fehlt der Schluessel
      (z. B. nur B3-Baseline vorhanden, Karte aber B5, oder
      unbekanntes Bracket), ist U unbekannt.
    * Neue Karte (is_new_card) -> U unbekannt (kein Abzug fuer
      fehlende Expositionszeit), unabhaengig vom beobachteten Satz.
    * Abweichender/inkonsistenter Nenner (denominator_consistent
      = False, n > N, n < 0, N <= 0) -> U unbekannt, kein Clamping.
    * Doppelte Experten-Quelle (gleiche source_id) zaehlt einmal;
      widerspruechliche Duplikate derselben Quelle werden komplett
      ausgeschlossen (reihenfolgeunabhaengig/reproduzierbar).
    * Ungueltiges CI (lo > hi) -> P unbekannt.
    * q-Faktoren ausserhalb [0, 1] und p0 ausserhalb [0, 1] sind
      Programmierfehler und loesen ValueError aus (kein stilles
      Klemmen); fehlende Evidenz dagegen ist None.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Decimal

KAPPA = 50.0
MIN_N_EFF = 30.0
MIN_N_PER_ARM = 300
MIN_PILOTS = 20
MIN_DECKS = 25
MAX_PILOT_SHARE = 0.15
MIN_INDEPENDENT_SOURCES = 2


def clip(lo: float, hi: float, value: float) -> float:
    return max(lo, min(hi, value))


def _check_q(q: float, name: str) -> None:
    if not math.isfinite(q) or not (0.0 <= q <= 1.0):
        raise ValueError(f"{name} muss in [0, 1] liegen, war {q!r}")


def _norm_zero(x: float) -> float:
    """-0.0 -> 0.0 (Rundungs-/Vorzeichen-Tie-Case)."""
    return 0.0 if x == 0.0 else x


def round_score(value: float, digits: int = 2) -> float:
    """Deterministische Rundung: Decimal, ROUND_HALF_EVEN.

    Ueber str(value), damit binaere Float-Reste (z. B. 2.345 als
    2.344999...) das Tie-Verhalten nicht zufaellig kippen.
    """
    quantum = Decimal(1).scaleb(-digits)
    return float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_EVEN))


# ---------------------------------------------------------------- H


def compute_h(
    k1: float | None,
    k2: float | None,
    k3: float | None,
    k4: float | None,
) -> float | None:
    """H woertlich; fehlt eine Komponente -> None (nie 0-Ersatz)."""
    if k1 is None or k2 is None or k3 is None or k4 is None:
        return None
    for k in (k1, k2, k3, k4):
        if not math.isfinite(k):
            return None
    return clip(0.0, 100.0, 0.45 * k1 + 0.25 * k2 + 0.30 * k4 + 0.30 * k3)


# ---------------------------------------------------------------- U


def shrunk_rate(n: float, big_n: float, p0: float, kappa: float = KAPPA) -> float:
    """p_tilde = (n + kappa*p0) / (N + kappa). Reine Rechnung, kein Gate."""
    if not (0.0 <= p0 <= 1.0):
        raise ValueError(f"p0 muss in [0, 1] liegen, war {p0!r}")
    if big_n + kappa <= 0:
        raise ValueError("N + kappa muss positiv sein")
    return (n + kappa * p0) / (big_n + kappa)


@dataclass(frozen=True)
class UsageEvidence:
    n: float
    big_n: float
    p0: float | None = None
    # Baseline je (Bracket, Pod-Groesse); hat Vorrang vor p0.
    baselines: dict[tuple[int, int], float] | None = None
    bracket: int | None = None
    pod_size: int = 4
    q_u: float = 1.0
    n_eff: float | None = None  # Default: big_n
    edhrec_row_present: bool = True
    is_new_card: bool = False
    denominator_consistent: bool = True


def compute_u(ev: UsageEvidence | None) -> float | None:
    if ev is None:
        return None
    _check_q(ev.q_u, "q_U")
    # Fehlende/ungueltige Evidenz -> unbekannt, kein Abzug, kein Bonus.
    if not ev.edhrec_row_present:
        return None
    if ev.is_new_card:
        return None
    if not ev.denominator_consistent:
        return None
    if not (math.isfinite(ev.n) and math.isfinite(ev.big_n)):
        return None
    if ev.big_n <= 0 or ev.n < 0 or ev.n > ev.big_n:
        return None
    n_eff = ev.big_n if ev.n_eff is None else ev.n_eff
    if not math.isfinite(n_eff) or n_eff < MIN_N_EFF:
        return None
    # Baseline aufloesen: Bracket/Pod muessen bekannt sein.
    if ev.baselines is not None:
        if ev.bracket is None:
            return None
        p0 = ev.baselines.get((ev.bracket, ev.pod_size))
        if p0 is None:
            return None
    else:
        p0 = ev.p0
        if p0 is None:
            return None
    p_tilde = shrunk_rate(ev.n, ev.big_n, p0)
    return _norm_zero(3.0 * ev.q_u * clip(-1.0, 1.0, (p_tilde - p0) / 0.40))


# ---------------------------------------------------------------- P


@dataclass(frozen=True)
class PlaygroupEvidence:
    ci_lo: float
    ci_hi: float
    n_arm_a: int
    n_arm_b: int
    n_pilots: int
    n_decks: int
    max_pilot_share: float
    q_p: float = 1.0
    point_estimate: float | None = None  # fliesst NICHT in d_star ein


def conservative_bound(ci_lo: float, ci_hi: float) -> float:
    """d_star: dem Nullpunkt naechste Intervallgrenze; 0 bei 0 im CI."""
    if ci_lo > 0.0:
        return ci_lo
    if ci_hi < 0.0:
        return ci_hi
    return 0.0


def compute_p(ev: PlaygroupEvidence | None) -> float | None:
    if ev is None:
        return None
    _check_q(ev.q_p, "q_P")
    if not (math.isfinite(ev.ci_lo) and math.isfinite(ev.ci_hi)):
        return None
    if ev.ci_lo > ev.ci_hi:
        return None
    # Mindest-Evidenz-Gates: Verletzung -> blockiert (None), nicht 0.
    if min(ev.n_arm_a, ev.n_arm_b) < MIN_N_PER_ARM:
        return None
    if ev.n_pilots < MIN_PILOTS:
        return None
    if ev.n_decks < MIN_DECKS:
        return None
    if not math.isfinite(ev.max_pilot_share) or ev.max_pilot_share > MAX_PILOT_SHARE:
        return None
    d_star = conservative_bound(ev.ci_lo, ev.ci_hi)
    return _norm_zero(4.0 * ev.q_p * clip(-1.0, 1.0, d_star / 0.05))


# ---------------------------------------------------------------- E


@dataclass(frozen=True)
class ExpertSource:
    source_id: str
    direction: int  # +1, -1 oder 0 (neutral)


@dataclass(frozen=True)
class ExpertEvidence:
    sources: tuple[ExpertSource, ...] = ()
    q_e: float = 1.0


def compute_e(ev: ExpertEvidence | None) -> float | None:
    if ev is None:
        return None
    _check_q(ev.q_e, "q_E")
    # Deduplizieren nach source_id; widerspruechliche Duplikate
    # derselben Quelle komplett ausschliessen (kein Doppelzaehlen,
    # reihenfolgeunabhaengig).
    by_id: dict[str, int | None] = {}
    for src in ev.sources:
        if src.direction not in (-1, 0, 1):
            raise ValueError(f"direction muss -1/0/+1 sein, war {src.direction!r}")
        if src.source_id in by_id:
            if by_id[src.source_id] != src.direction:
                by_id[src.source_id] = None  # widerspruechlich -> raus
        else:
            by_id[src.source_id] = src.direction
    directions = [d for d in by_id.values() if d is not None]
    if len(directions) < MIN_INDEPENDENT_SOURCES:
        return None
    r_plus = sum(1 for d in directions if d == 1)
    r_minus = sum(1 for d in directions if d == -1)
    return _norm_zero((r_plus - r_minus) / (r_plus + r_minus + 2) * ev.q_e)


# ---------------------------------------------------------------- G


@dataclass(frozen=True)
class Result:
    h: float | None
    u: float | None
    p: float | None
    e: float | None
    g: float | None
    status: str  # "ok" | "unbekannt" | "HOLD"
    flags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def delta(self) -> float | None:
        if self.g is None or self.h is None:
            return None
        return self.g - self.h


def evaluate(
    *,
    k1: float | None = None,
    k2: float | None = None,
    k3: float | None = None,
    k4: float | None = None,
    usage: UsageEvidence | None = None,
    playgroup: PlaygroupEvidence | None = None,
    expert: ExpertEvidence | None = None,
    rule_error: bool = False,
    infinite_loop: bool = False,
    # Folgende Felder werden bewusst entgegengenommen und ignoriert:
    # sie duerfen G nicht veraendern.
    price: float | None = None,
    owned: bool | None = None,
    simulation_score: float | None = None,
    commander_id: str | None = None,
) -> Result:
    # Preis/Besitz/Simulation/Commander-Identitaet: keine Scorewirkung.
    # (Commander-Wechsel isoliert, weil kein globaler Zustand existiert
    # und jede Evidenz explizit pro Aufruf uebergeben wird.)
    _ = (price, owned, simulation_score, commander_id)

    flags: list[str] = []
    if infinite_loop:
        flags.append("infinite_loop")  # Flag ohne Scorewirkung
    if rule_error:
        flags.append("rule_error")

    h = compute_h(k1, k2, k3, k4)
    u = compute_u(usage)
    p = compute_p(playgroup)
    e = compute_e(expert)

    if rule_error:
        return Result(h=h, u=u, p=p, e=e, g=None, status="HOLD", flags=tuple(flags))
    if h is None:
        return Result(h=None, u=u, p=p, e=e, g=None, status="unbekannt",
                      flags=tuple(flags))

    # Fehlende Evidenz auslassen (nicht als 0 werten), Status merken.
    present = [x for x in (u, p, e) if x is not None]
    g = clip(0.0, 100.0, h + sum(present))
    status = "ok" if len(present) == 3 else "unbekannt"
    return Result(h=h, u=u, p=p, e=e, g=_norm_zero(g), status=status,
                  flags=tuple(flags))

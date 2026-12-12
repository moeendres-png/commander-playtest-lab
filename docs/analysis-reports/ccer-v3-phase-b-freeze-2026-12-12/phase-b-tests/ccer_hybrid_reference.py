"""CPL-CCER-V3-HYBRID -- reine Python-Referenz, NUR lokal (Phase B).

Kein Produktionscode, kein Repo-Push, keine Index-Integration (E15).
Stand: Update Lane 5 (loest die vorherige Finalwahl-Lesart in den
genannten Punkten ab; Abweichungen zum Datenvertrag-Final-Entwurf
-- U positive-only, P 200/Arm, Tisch-Transfer per Faktor -- sind
damit bewusst, nicht still):

    H Balanced: H = clip(0, 100, 0.45*K1 + 0.25*K2 + 0.30*K4
                                 + 0.30*K3)
        K1/K2/K4 in [0, 100], K3 in [-40, 40]; fehlt eine
        Komponente => H = None (nie 0-Ersatz). Nur Balanced,
        keine Robustness-/Synergy-Gewichte in dieser Funktion.
        Koeffizientensumme 1.30 ist woertlich gepinnt (Clip).
    Delta = clip(-4, +4, 1.5*U + 2.0*P + 0.5*Q), keine Renormierung.
    G = clip(0, 100, H + Delta) nur bei Delta != None; sonst
        G = None, Status BLIND_ONLY, H getrennt ausgewiesen.
        Qualifizierend-neutrale Evidenz => Delta = 0.0, G = H.
    U bedingt symmetrisch: positiv immer zulaessig; negativ nur
        mit nachgewiesener Nichtauswahl (vollstaendiger Nenner,
        Karte stand zur Auswahl und wurde nicht gewaehlt).
        Unbelegtes Negativ (z. B. EDHREC-Abwesenheit) ist
        unbekannt/ausgeschlossen -- kein Malus, aber auch kein
        qualifizierendes 0. Mindest-n_eff 100.
    P: >= 300 je Arm, >= 25 Decks, >= 20 Piloten, Pilotanteil
        <= 15 % und bekannt; Qualitaetsdeckel q_P <= 0.5
        (hoeherer Caller-Wert wird auf 0.5 gekappt, q_P = 0 oder
        unbekannt blockiert). Signal = clip(d*/0.05) * Kontext
        * min(q_P, 0.5); CI enthaelt 0 => P = 0 neutral.
    Strikte Tischtrennung: Evidenz UND H nur bei exakt gleicher
        Tischgroesse wie der Zielkontext; Aggregat-Kontexte
        (z. B. 4-8P) und unbekannte Tischgroesse sind
        unzulaessig, Kontextfaktor heilt keinen Mismatch.
    B3-Pooling verboten (exakt Ziel-Bracket), Kontextfaktoren
        nur {1.0, 0.5, 0.25, 0}, Q >= 2 unabhaengige Quellen,
        Lineage-Duplikat kein Bonus, E15 kein Index-Gewicht.
    Statuskette je Familie: OBSERVED -> JOINED -> ADMISSIBLE
        -> CONTRIBUTING (Zaehler monoton fallend, s. FamilyStage).
    MAE-Gate (Holdout): Mehrwert = MAE_H - MAE_HDelta >= 1.0
        UND untere 95-%-Bootstrap-Grenze > 0, sonst FAIL;
        ohne bestimmbares Delta UNKNOWN (nie PASS, Delta-
        unbekannt wird nicht als 0 eingesetzt).

Q = Summe(Richtung*Faktor)/(n_unabhaengig + 2), |Q| < 1 strikt.
Auf Signal-Ebene ist Delta in [-4, +4] erreichbar (U symmetrisch);
ueber den Evidenzpfad begrenzen q_P-Deckel und Q-Shrinkage auf
|Delta| < 1.5 + 1.0 + 0.5 = 3.0. Die +-4-Kappe bleibt harter Clip.
G half-up 2 Stellen. Preis/Besitz/Simulation ohne Scorewirkung.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

# H Balanced (Methodenvertrag 2.1): K1, K2, K4, K3
H_BALANCED_WEIGHTS = (0.45, 0.25, 0.30, 0.30)
COEF_U, COEF_P, COEF_Q = 1.5, 2.0, 0.5
CAP = 4.0
MIN_N_EFF_USAGE = 100.0
P_MIN_PER_ARM = 300
P_MIN_DECKS = 25
P_MIN_PILOTS = 20
P_MAX_PILOT_SHARE = 0.15
P_QUALITY_CAP = 0.5
Q_MIN_SOURCES = 2
CONTEXT_FACTORS = (0.0, 0.25, 0.5, 1.0)
MAE_MIN_MEHRWERT = 1.0


def clip(lo: float, hi: float, value: float) -> float:
    return max(lo, min(hi, value))


def _norm_zero(x: float) -> float:
    return 0.0 if x == 0.0 else x


def round_half_up(value: float, digits: int = 2) -> float:
    quantum = Decimal(1).scaleb(-digits)
    result = float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))
    return _norm_zero(result)


def _check_number(x: object, name: str) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError(f"{name} muss eine Zahl sein, war {x!r}")
    if not math.isfinite(float(x)):
        raise ValueError(f"{name} muss endlich sein, war {x!r}")
    return float(x)


def _check_signal(x: float | None, name: str) -> float | None:
    if x is None:
        return None
    v = _check_number(x, name)
    if not (-1.0 <= v <= 1.0):
        raise ValueError(f"{name} muss in [-1, 1] liegen, war {x!r}")
    return v


def apply_cap(delta_raw: float) -> float:
    _check_number(delta_raw, "delta_raw")
    return _norm_zero(clip(-CAP, CAP, delta_raw))


# ---------------------------------------------------------------- H Balanced


def compute_h_balanced(
    k1: float | None,
    k2: float | None,
    k3: float | None,
    k4: float | None,
    *,
    variant: str = "Balanced",
) -> float | None:
    """H Balanced woertlich; fehlende Komponente => None."""
    if variant != "Balanced":
        raise ValueError(f"nur H Balanced, war {variant!r}")
    if k1 is None or k2 is None or k3 is None or k4 is None:
        return None
    v1, v2, v3, v4 = (_check_number(k1, "K1"), _check_number(k2, "K2"),
                      _check_number(k3, "K3"), _check_number(k4, "K4"))
    for name, v in (("K1", v1), ("K2", v2), ("K4", v4)):
        if not (0.0 <= v <= 100.0):
            raise ValueError(f"{name} muss in [0, 100] liegen, war {v!r}")
    if not (-40.0 <= v3 <= 40.0):
        raise ValueError(f"K3 muss in [-40, 40] liegen, war {v3!r}")
    w1, w2, w4, w3 = H_BALANCED_WEIGHTS
    return _norm_zero(clip(0.0, 100.0, w1 * v1 + w2 * v2 + w4 * v4 + w3 * v3))


def combine_signals(
    u: float | None, p: float | None, q: float | None
) -> float | None:
    """Kern 1.5U + 2.0P + 0.5Q, Kappe +-4, keine Umverteilung.

    Eingaben sind bereits zulaessige Signale (U-Negativ-Bedingung
    und P-Qualitaetsdeckel werden auf Evidenz-Ebene erzwungen).
    Alle None => None, nicht 0.
    """
    u_v, p_v, q_v = _check_signal(u, "U"), _check_signal(p, "P"), _check_signal(q, "Q")
    present = [coef * v for coef, v in
               ((COEF_U, u_v), (COEF_P, p_v), (COEF_Q, q_v)) if v is not None]
    if not present:
        return None
    return apply_cap(sum(present))


# ---------------------------------------------------------------- Kontext


@dataclass(frozen=True)
class TargetContext:
    bracket: int = 3
    table_size: int = 4
    card_id: str = "card-1"

    def __post_init__(self) -> None:
        for name in ("bracket", "table_size"):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, int):
                raise ValueError(f"{name} muss int sein, war {v!r}")


def _effective_tables(table_size: int | None,
                      table_sizes: tuple[int, ...] | None) -> tuple[int, ...]:
    if table_sizes is not None:
        return tuple(table_sizes)
    return (table_size,) if table_size is not None else ()


@dataclass(frozen=True)
class UsageEvidence:
    signal: float | None
    n_eff: float | None
    lineage_id: str | None
    brackets: tuple[int, ...] = (3,)
    table_size: int | None = 4
    table_sizes: tuple[int, ...] | None = None  # Aggregat, z. B. (4,5,6,7,8)
    context_factor: float | None = 1.0
    card_id: str | None = "card-1"
    # Bedingung fuer negatives U:
    denominator_complete: bool = False
    nonselection_proven: bool = False


@dataclass(frozen=True)
class PlaygroupEvidence:
    ci_lo: float | None
    ci_hi: float | None
    n_arm_a: int | None
    n_arm_b: int | None
    n_pilots: int | None
    n_decks: int | None
    max_pilot_share: float | None
    lineage_id: str | None
    brackets: tuple[int, ...] = (3,)
    table_size: int | None = 4
    table_sizes: tuple[int, ...] | None = None
    context_factor: float | None = 1.0
    card_id: str | None = "card-1"
    quality_factor: float | None = P_QUALITY_CAP  # Deckel 0.5
    point_estimate: float | None = None  # fliesst NICHT ein


@dataclass(frozen=True)
class GuideSource:
    source_id: str | None
    lineage_id: str | None
    direction: int
    brackets: tuple[int, ...] = (3,)
    table_size: int | None = 4
    table_sizes: tuple[int, ...] | None = None
    context_factor: float | None = 1.0
    card_id: str | None = "card-1"
    mention_only: bool = False
    loop_only: bool = False


@dataclass(frozen=True)
class FamilyStage:
    """Statuskette einer Familie; Zaehler monoton nicht-steigend.

    observed: Rohdatensaetze vorhanden. joined: auf Zielkarte
    gejoint (card_id passt). admissible: zulaessig im Zielkontext
    (Bracket/Tisch exakt, Lineage, Faktor, U-Bedingung, ...),
    nach Dedup gezaehlt. contributing: Datensaetze, die das
    qualifizierende Familiensignal tragen (0, wenn Gate faellt;
    neutrales 0-Signal zaehlt als contributing).
    """

    family: str  # "U" | "P" | "Q"
    observed: int = 0
    joined: int = 0
    admissible: int = 0
    contributing: int = 0

    @property
    def stage(self) -> str:
        if self.contributing > 0:
            return "CONTRIBUTING"
        if self.admissible > 0:
            return "ADMISSIBLE"
        if self.joined > 0:
            return "JOINED"
        if self.observed > 0:
            return "OBSERVED"
        return "NONE"


@dataclass(frozen=True)
class Result:
    h: float | None
    u: float | None
    p: float | None
    q: float | None
    delta: float | None
    g: float | None
    status: str  # BLIND_ONLY | PARTIAL | OK | HOLD
    stages: tuple[FamilyStage, ...] = ()
    strength_index: float | None = None
    index_weight: float = 0.0  # E15
    index_contribution: float = 0.0
    flags: tuple[str, ...] = field(default_factory=tuple)
    excluded: tuple[str, ...] = field(default_factory=tuple)

    def stage_of(self, family: str) -> FamilyStage:
        for s in self.stages:
            if s.family == family:
                return s
        raise KeyError(family)


# ---------------------------------------------------------------- Helfer


def _norm_id(x: str | None) -> str | None:
    if x is None:
        return None
    if not isinstance(x, str):
        raise ValueError(f"ID muss str/None sein, war {x!r}")
    norm = " ".join(x.strip().casefold().split())
    return norm or None


def _context_factor(x: float | None) -> float | None:
    if x is None:
        return None
    v = _check_number(x, "context_factor")
    if v not in CONTEXT_FACTORS:
        raise ValueError(f"context_factor muss in {CONTEXT_FACTORS} liegen, war {x!r}")
    return v if v > 0.0 else None


def _joined(card_id: str | None, target: TargetContext) -> bool:
    return _norm_id(card_id) is not None and _norm_id(card_id) == _norm_id(target.card_id)


def _admissible_factor(
    brackets: tuple[int, ...],
    tables: tuple[int, ...],
    factor: float | None,
    lineage_id: str | None,
    target: TargetContext,
    family: str,
    excluded: list[str],
) -> float | None:
    if tuple(brackets) != (target.bracket,):
        excluded.append(f"{family}:bracket_mismatch_or_pooled")
        return None
    if tables != (target.table_size,):
        # Strikte Tischtrennung inkl. Aggregat-/unbekannter Groesse.
        excluded.append(f"{family}:table_separation")
        return None
    if _norm_id(lineage_id) is None:
        excluded.append(f"{family}:lineage_missing")
        return None
    f = _context_factor(factor)
    if f is None:
        excluded.append(f"{family}:context_factor_blocked")
        return None
    return f


def _cross_family_lineages(usage, playgroup, guides) -> set[str]:
    families: dict[str, set[str]] = {}
    for fam, items in (("U", usage), ("P", playgroup), ("Q", guides)):
        for it in items:
            lin = _norm_id(it.lineage_id)
            if lin is not None:
                families.setdefault(lin, set()).add(fam)
    return {lin for lin, fams in families.items() if len(fams) > 1}


# ---------------------------------------------------------------- U


def _compute_u(items, target, conflicts, excluded):
    observed = len(items)
    joined = 0
    groups: dict[str, list[tuple[UsageEvidence, float]]] = {}
    for it in items:
        _check_signal(it.signal, "U.signal")
        if it.n_eff is not None:
            _check_number(it.n_eff, "U.n_eff")
        if not _joined(it.card_id, target):
            excluded.append("U:not_joined")
            continue
        joined += 1
        f = _admissible_factor(it.brackets,
                               _effective_tables(it.table_size, it.table_sizes),
                               it.context_factor, it.lineage_id, target,
                               "U", excluded)
        if f is None:
            continue
        if it.signal is None or it.n_eff is None:
            excluded.append("U:signal_or_n_missing")
            continue
        if it.signal < 0 and not (it.denominator_complete
                                  and it.nonselection_proven):
            # Bedingt symmetrisch: unbelegtes Negativ ist unbekannt.
            excluded.append("U:negative_unproven")
            continue
        lin = _norm_id(it.lineage_id)
        assert lin is not None
        if lin in conflicts:
            excluded.append("U:lineage_cross_family")
            continue
        groups.setdefault(lin, []).append((it, f))
    usable: list[tuple[float, float]] = []
    admissible = 0
    for grp in groups.values():
        signals = {float(it.signal) for it, _ in grp if it.signal is not None}
        if len(signals) != 1:
            excluded.append("U:lineage_contradictory")
            continue
        admissible += 1
        n_eff = min(float(it.n_eff) for it, _ in grp if it.n_eff is not None)
        if n_eff < 0:
            excluded.append("U:n_eff_negative")
            continue
        usable.append((signals.pop() * min(f for _, f in grp), n_eff))
    total_n = sum(n for _, n in usable)
    if not usable or total_n < MIN_N_EFF_USAGE:
        return None, FamilyStage("U", observed, joined, admissible, 0)
    signal = _norm_zero(sum(s * n for s, n in usable) / total_n)
    return signal, FamilyStage("U", observed, joined, admissible, len(usable))


# ---------------------------------------------------------------- P


def conservative_bound(ci_lo: float, ci_hi: float) -> float:
    if ci_lo > 0.0:
        return ci_lo
    if ci_hi < 0.0:
        return ci_hi
    return 0.0


def _compute_p(items, target, conflicts, excluded):
    observed = len(items)
    joined = 0
    groups: dict[str, list[tuple[PlaygroupEvidence, float, float]]] = {}
    for it in items:
        for name in ("ci_lo", "ci_hi", "max_pilot_share", "quality_factor"):
            v = getattr(it, name)
            if v is not None:
                _check_number(v, f"P.{name}")
        if it.quality_factor is not None and not (0.0 <= it.quality_factor <= 1.0):
            raise ValueError(f"P.quality_factor in [0, 1], war {it.quality_factor!r}")
        if not _joined(it.card_id, target):
            excluded.append("P:not_joined")
            continue
        joined += 1
        f = _admissible_factor(it.brackets,
                               _effective_tables(it.table_size, it.table_sizes),
                               it.context_factor, it.lineage_id, target,
                               "P", excluded)
        if f is None:
            continue
        if None in (it.ci_lo, it.ci_hi, it.n_arm_a, it.n_arm_b,
                    it.n_pilots, it.n_decks, it.max_pilot_share,
                    it.quality_factor):
            excluded.append("P:gate_field_missing")
            continue
        assert it.ci_lo is not None and it.ci_hi is not None
        assert it.quality_factor is not None
        if it.ci_lo > it.ci_hi:
            excluded.append("P:ci_invalid")
            continue
        if it.quality_factor <= 0.0:
            excluded.append("P:quality_zero")
            continue
        lin = _norm_id(it.lineage_id)
        assert lin is not None
        if lin in conflicts:
            excluded.append("P:lineage_cross_family")
            continue
        quality = min(float(it.quality_factor), P_QUALITY_CAP)  # Deckel 0.5
        groups.setdefault(lin, []).append((it, f, quality))
    usable: list[tuple[float, float]] = []
    admissible = 0
    arm_a = arm_b = pilots = decks = 0
    max_share = 0.0
    for grp in groups.values():
        cis = {(float(it.ci_lo), float(it.ci_hi)) for it, _, _ in grp
               if it.ci_lo is not None and it.ci_hi is not None}
        if len(cis) != 1:
            excluded.append("P:lineage_contradictory")
            continue
        admissible += 1
        ci_lo, ci_hi = cis.pop()
        a = min(int(it.n_arm_a) for it, _, _ in grp if it.n_arm_a is not None)
        b = min(int(it.n_arm_b) for it, _, _ in grp if it.n_arm_b is not None)
        pi = min(int(it.n_pilots) for it, _, _ in grp if it.n_pilots is not None)
        de = min(int(it.n_decks) for it, _, _ in grp if it.n_decks is not None)
        share = max(float(it.max_pilot_share) for it, _, _ in grp
                    if it.max_pilot_share is not None)
        if min(a, b, pi, de) < 0 or share < 0:
            excluded.append("P:gate_negative")
            continue
        arm_a += a; arm_b += b; pilots += pi; decks += de
        max_share = max(max_share, share)
        factor = min(f for _, f, _ in grp)
        quality = min(q for _, _, q in grp)
        raw = clip(-1.0, 1.0, conservative_bound(ci_lo, ci_hi) / 0.05)
        usable.append((_norm_zero(raw * factor * quality), float(min(a, b))))
    stage0 = FamilyStage("P", observed, joined, admissible, 0)
    if not usable:
        return None, stage0
    if min(arm_a, arm_b) < P_MIN_PER_ARM:
        excluded.append("P:gate_arm_300")
        return None, stage0
    if decks < P_MIN_DECKS:
        excluded.append("P:gate_decks_25")
        return None, stage0
    if pilots < P_MIN_PILOTS:
        excluded.append("P:gate_pilots_20")
        return None, stage0
    if max_share > P_MAX_PILOT_SHARE:
        excluded.append("P:gate_pilot_share_15pct")
        return None, stage0
    total_w = sum(w for _, w in usable)
    if total_w <= 0:
        return None, stage0
    signal = _norm_zero(sum(s * w for s, w in usable) / total_w)
    return signal, FamilyStage("P", observed, joined, admissible, len(usable))


# ---------------------------------------------------------------- Q


def _compute_q(items, target, conflicts, excluded):
    observed = len(items)
    joined = 0
    admissible_items: list[tuple[GuideSource, float]] = []
    for it in items:
        if isinstance(it.direction, bool) or it.direction not in (-1, 0, 1):
            raise ValueError(f"Q.direction muss -1/0/+1 sein, war {it.direction!r}")
        if not _joined(it.card_id, target):
            excluded.append("Q:not_joined")
            continue
        joined += 1
        f = _admissible_factor(it.brackets,
                               _effective_tables(it.table_size, it.table_sizes),
                               it.context_factor, it.lineage_id, target,
                               "Q", excluded)
        if f is None:
            continue
        if it.mention_only or it.loop_only:
            excluded.append("Q:mention_or_loop_only")
            continue
        if _norm_id(it.source_id) is None:
            excluded.append("Q:source_missing")
            continue
        if _norm_id(it.lineage_id) in conflicts:
            excluded.append("Q:lineage_cross_family")
            continue
        admissible_items.append((it, f))
    parent = list(range(len(admissible_items)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen: dict[tuple[str, str], int] = {}
    for i, (it, _) in enumerate(admissible_items):
        for kind, key in (("source", _norm_id(it.source_id)),
                          ("lineage", _norm_id(it.lineage_id))):
            if key is None:
                continue
            if (kind, key) in seen:
                ri, rj = find(i), find(seen[(kind, key)])
                if ri != rj:
                    parent[rj] = ri
            else:
                seen[(kind, key)] = i
    groups: dict[int, list[tuple[GuideSource, float]]] = {}
    for i, pair in enumerate(admissible_items):
        groups.setdefault(find(i), []).append(pair)
    votes: list[float] = []
    admissible = 0
    for grp in groups.values():
        directions = {it.direction for it, _ in grp}
        if len(directions) != 1:
            excluded.append("Q:lineage_contradictory")
            continue
        admissible += 1
        votes.append(directions.pop() * min(f for _, f in grp))
    if len(votes) < Q_MIN_SOURCES:
        return None, FamilyStage("Q", observed, joined, admissible, 0)
    signal = _norm_zero(sum(votes) / (len(votes) + 2))
    return signal, FamilyStage("Q", observed, joined, admissible, len(votes))


# ---------------------------------------------------------------- Gesamt


def evaluate(
    *,
    h: float | None = None,
    k1: float | None = None,
    k2: float | None = None,
    k3: float | None = None,
    k4: float | None = None,
    h_table_size: int | None = None,
    h_table_sizes: tuple[int, ...] | None = None,
    target: TargetContext = TargetContext(),
    usage: tuple[UsageEvidence, ...] = (),
    playgroup: tuple[PlaygroupEvidence, ...] = (),
    guides: tuple[GuideSource, ...] = (),
    rule_error: bool = False,
    infinite_loop: bool = False,
    strength_index: float | None = None,
    price: float | None = None,
    owned: bool | None = None,
    simulation_score: float | None = None,
) -> Result:
    _ = (price, owned, simulation_score)
    flags: list[str] = []
    if infinite_loop:
        flags.append("infinite_loop")
    if rule_error:
        flags.append("rule_error")

    # H: entweder direkt oder aus K1-K4 (Balanced); Widerspruch = Fehler.
    ks_given = any(k is not None for k in (k1, k2, k3, k4))
    h_from_k = compute_h_balanced(k1, k2, k3, k4) if ks_given else None
    if h is not None:
        h = _check_number(h, "H")
        if not (0.0 <= h <= 100.0):
            raise ValueError(f"H muss in [0, 100] liegen, war {h!r}")
        if ks_given and h_from_k is not None and abs(h - h_from_k) > 1e-9:
            raise ValueError(f"H {h!r} widerspricht H Balanced {h_from_k!r}")
    elif ks_given:
        h = h_from_k
    # Strikte Tischtrennung auch fuer H (H4 ist nicht H8).
    if h is not None and (h_table_size is not None or h_table_sizes is not None):
        if _effective_tables(h_table_size, h_table_sizes) != (target.table_size,):
            flags.append("h_table_mismatch")
            h = None
    if h is None:
        flags.append("h_missing")
    if strength_index is not None:
        strength_index = _check_number(strength_index, "strength_index")

    excluded: list[str] = []
    conflicts = _cross_family_lineages(usage, playgroup, guides)
    u, stage_u = _compute_u(usage, target, conflicts, excluded)
    p, stage_p = _compute_p(playgroup, target, conflicts, excluded)
    q, stage_q = _compute_q(guides, target, conflicts, excluded)
    stages = (stage_u, stage_p, stage_q)

    if rule_error:
        return Result(h=h, u=u, p=p, q=q, delta=None, g=None, status="HOLD",
                      stages=stages, strength_index=strength_index,
                      flags=tuple(flags), excluded=tuple(excluded))
    delta = combine_signals(u, p, q)
    if delta is None:
        return Result(h=h, u=u, p=p, q=q, delta=None, g=None,
                      status="BLIND_ONLY", stages=stages,
                      strength_index=strength_index,
                      flags=tuple(flags), excluded=tuple(excluded))
    present = sum(x is not None for x in (u, p, q))
    status = "OK" if present == 3 else "PARTIAL"
    g = None if h is None else round_half_up(clip(0.0, 100.0, h + delta))
    return Result(h=h, u=u, p=p, q=q, delta=delta, g=g, status=status,
                  stages=stages, strength_index=strength_index,
                  flags=tuple(flags), excluded=tuple(excluded))


# ---------------------------------------------------------------- MAE-Gate


@dataclass(frozen=True)
class MaeRecord:
    commander: str
    h: float
    delta: float | None  # None = unbekannt, wird ausgelassen, nie 0
    reference: float


@dataclass(frozen=True)
class MaeGateResult:
    commander: str
    status: str  # PASS | FAIL | UNKNOWN
    n_total: int
    n_used: int  # mit bestimmtem Delta (Abdeckung n_used/n_total)
    mae_h: float | None
    mae_h_delta: float | None
    mehrwert: float | None
    lower95: float | None


def mae_gate_decision(mehrwert: float | None, lower95: float | None) -> str:
    """Gate: Mehrwert >= 1.0 UND untere 95-%-Grenze > 0 (strikt)."""
    if mehrwert is None or lower95 is None:
        return "UNKNOWN"
    _check_number(mehrwert, "mehrwert")
    _check_number(lower95, "lower95")
    return "PASS" if (mehrwert >= MAE_MIN_MEHRWERT and lower95 > 0.0) else "FAIL"


def _mehrwert(records: list[MaeRecord]) -> float:
    mae_h = sum(abs(r.h - r.reference) for r in records) / len(records)
    mae_hd = sum(abs(clip(0.0, 100.0, r.h + float(r.delta)) - r.reference)
                 for r in records) / len(records)
    return mae_h - mae_hd


def mae_gate(records: tuple[MaeRecord, ...], *, commander: str,
             bootstrap_reps: int = 2000, seed: int = 20261212) -> MaeGateResult:
    """MAE-Mehrwert-Gate fuer einen Commander (Holdout-Logik).

    Primaerpopulation: nur Records mit bestimmtem Delta.
    Untere Grenze: 2.5-%-Perzentil des deterministischen
    Item-Bootstrap (Seed fest, reproduzierbar).
    """
    own = [r for r in records if r.commander == commander]
    for r in own:
        _check_number(r.h, "MaeRecord.h")
        _check_number(r.reference, "MaeRecord.reference")
        if r.delta is not None:
            _check_number(r.delta, "MaeRecord.delta")
    used = [r for r in own if r.delta is not None]
    if not used:
        return MaeGateResult(commander, "UNKNOWN", len(own), 0,
                             None, None, None, None)
    mae_h = sum(abs(r.h - r.reference) for r in used) / len(used)
    mae_hd = sum(abs(clip(0.0, 100.0, r.h + float(r.delta)) - r.reference)
                 for r in used) / len(used)
    mehrwert = mae_h - mae_hd
    rng = random.Random(seed)
    boot = sorted(
        _mehrwert([used[rng.randrange(len(used))] for _ in used])
        for _ in range(bootstrap_reps)
    )
    lower95 = boot[int(0.025 * bootstrap_reps)]
    return MaeGateResult(commander, mae_gate_decision(mehrwert, lower95),
                         len(own), len(used), mae_h, mae_hd, mehrwert, lower95)

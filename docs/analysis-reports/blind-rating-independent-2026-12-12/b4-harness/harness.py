"""CCER Phase B / Lane B4 — Auswertungs-Harness (synthetisch getestet, NOT_RUN).

Maßstab: ../phase-b-b1-methodenfreeze-v3.md (G1-G7, MAE-Floors),
../phase-b-b4-statistik.md (Formeln; n=24/48-Annahmen superseded),
../phase-b-b2-p1-fixes.md §6.2 (Sensitivitätsgitter Kappe/Prior/LOSO).

Status: Pilot NOT_RUN, Produktion BLOCKED. Dieses Modul erhebt keine
Bewertung, definiert H/Δ/G nicht neu und senkt kein Gate. Sensitivität
rechnet Δ NICHT selbst (P1-5: eine reine Funktion) — die Δ-Funktion wird
injiziert (`delta_fn`), der Harness variiert nur deklarierte Configs und
wertet die MAE-Rechnung darüber aus.

Nur Standardbibliothek. Alle Gate-Vergleiche ungerundet, volle Präzision.
Unbekannt ist None, niemals 0. Keine Imputation, nirgends.

Eingefrorene Festlegungen dieser Lane (vor erster Bewertung zu bestätigen,
B4-Statistik §7 — hier als Empfehlung umgesetzt und per Test verankert):
- Perzentil: lineare Interpolation, h=(B-1)·p (NumPy "linear" / R-Typ 7).
- Seed: uint64_le(SHA256(contract_hash‖0x00‖context_id‖0x00‖analysis_id
  ‖0x00‖str(B))[0:8]); RNG = PCG64 (XSL RR 128/64, eigene Implementierung
  unten, gegen NumPy PCG64 roh verifiziert), State/Inc per SHA256 aus
  demselben Material abgeleitet (Details in `seed_material`/`PCG64`).
- Cluster-Bootstrap: Resampling-Einheit Karte, B=10.000 primär.
  B != 10.000 wird als `primary=False` ausgewiesen (Sensitivität).
- Degenerierte ICC-Replikate: KI nur bei Anteil <= 5 %, sonst KI=None.
- MAE bei n_c <= 1: UNKNOWN (nicht entscheidungsfähig), Punktwert
  deskriptiv berichtet.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional, Sequence

BOOTSTRAP_B_PRIMARY = 10_000
BH_Q_PRIMARY = 0.05
ICC_GATE = 0.80
MEDIAN_DIFF_GATE = 10.0
GE15_SHARE_GATE = 0.20
GE15_THRESHOLD = 15.0
RETEST_MEDIAN_GATE = 5.0
RETEST_WITHIN = 10.0
RETEST_MIN_WITHIN = 10  # bei geplanten 12; allgemein ceil(planned*10/12)
RETEST_MIN_HOURS = 24.0
RETEST_PLANNED = 12  # Pilot; Abweichung nur explizit per planned=…
TRIADEN_PLANNED = 48
TRIADEN_REQUIRED = 44  # bei geplanten 48; allgemein ceil(planned*44/48)
DELTA_CAP_DEFAULT = 4.0
ICC_PLANNED_ROWS = 120  # B1 v3 Kalibrierung
ICC_PLANNED_K = 3
AGREEMENT_PLANNED_DENOMINATOR = 360  # B1 v3: 3*120
MAE_GATE = 1.0
MAE_MIN_N_C = 72
MAE_MIN_NONZERO = 36
MISSING_HOLD_SHARE = 0.05
ICC_DEGENERATE_MAX_SHARE = 0.05


class Status(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"
    HOLD = "HOLD"
    NOT_RUN = "NOT_RUN"


def _finite(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _require_finite(x: float, name: str) -> float:
    if not _finite(x):
        raise ValueError(f"{name} muss eine endliche Zahl sein, ist {x!r}")
    return float(x)


def _require_int(value: object, name: str, *, minimum: int) -> int:
    """Echte int (bool ist keine Anzahl: B=True wird abgelehnt)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} muss eine ganze Zahl >= {minimum} sein, ist {value!r}")
    return value


def _require_B(B: object) -> int:
    return _require_int(B, "B", minimum=1)


def _check_duplicate_ids(ids: Sequence, name: str = "Oracle-ID") -> None:
    """Doppelte ID je Kontext = fail-closed (kein stilles Doppelzählen
    derselben Karte als zwei Cluster)."""
    seen: set = set()
    for i in ids:
        if i is None or (isinstance(i, str) and not i):
            raise ValueError(f"{name} fehlt/leer: {i!r}")
        if i in seen:
            raise ValueError(f"doppelte {name} je Kontext: {i!r}")
        seen.add(i)


def clip(lo: float, hi: float, x: float) -> float:
    return lo if x < lo else hi if x > hi else x


def mean(xs: Sequence[float]) -> float:
    if not xs:
        raise ValueError("mean von leerer Folge")
    return sum(xs) / len(xs)


def median(xs: Sequence[float]) -> float:
    if not xs:
        raise ValueError("median von leerer Folge")
    s = sorted(xs)
    m = len(s) // 2
    return float(s[m]) if len(s) % 2 else (s[m - 1] + s[m]) / 2.0


def percentile(xs: Sequence[float], p: float) -> float:
    """Lineare Interpolation, h=(n-1)·p (R-Typ 7)."""
    if not xs:
        raise ValueError("percentile von leerer Folge")
    if not 0.0 <= p <= 1.0:
        raise ValueError(f"p ausserhalb [0,1]: {p!r}")
    s = sorted(xs)
    h = (len(s) - 1) * p
    lo = math.floor(h)
    if lo + 1 >= len(s):
        return float(s[-1])
    return s[lo] + (h - lo) * (s[lo + 1] - s[lo])


def sd_sample(xs: Sequence[float]) -> Optional[float]:
    """Stichproben-SD (ddof=1); None bei n<2."""
    if len(xs) < 2:
        return None
    mu = mean(xs)
    return math.sqrt(sum((x - mu) ** 2 for x in xs) / (len(xs) - 1))


# ---------------------------------------------------------------- RNG / Seed

_MASK64 = (1 << 64) - 1
_MASK128 = (1 << 128) - 1
_PCG_MULT = 0x2360ED051FC65DA44385DF649FCCF645


def seed_material(contract_hash: str, context_id: str, analysis_id: str, B: int) -> bytes:
    _require_B(B)
    return b"\x00".join(
        [contract_hash.encode(), context_id.encode(), analysis_id.encode(), str(B).encode()]
    )


def derive_seed(contract_hash: str, context_id: str, analysis_id: str, B: int) -> int:
    """uint64_le(SHA256(seed_material)[0:8]) — B4-Statistik §1.3."""
    digest = hashlib.sha256(seed_material(contract_hash, context_id, analysis_id, B)).digest()
    return int.from_bytes(digest[:8], "little")


class PCG64:
    """PCG XSL RR 128/64. Advance-then-output (wie NumPy PCG64 roh).

    State/Inc werden deterministisch aus dem Seed-Material abgeleitet:
    state = uint128_le(SHA256(material‖0x00‖"pcg-state")[0:16]),
    inc   = uint128_le(SHA256(material‖0x00‖"pcg-inc")[0:16]) | 1.
    Kein Seed-Shopping: Material ist Funktion von Vertragshash, Kontext,
    Analyse-ID und B.
    """

    def __init__(self, contract_hash: str, context_id: str, analysis_id: str, B: int):
        material = seed_material(contract_hash, context_id, analysis_id, B)
        self.seed = derive_seed(contract_hash, context_id, analysis_id, B)
        self._state = int.from_bytes(
            hashlib.sha256(material + b"\x00pcg-state").digest()[:16], "little"
        )
        self._inc = (
            int.from_bytes(hashlib.sha256(material + b"\x00pcg-inc").digest()[:16], "little") | 1
        )

    @classmethod
    def from_state_inc(cls, state: int, inc: int) -> "PCG64":
        obj = cls.__new__(cls)
        obj.seed = None
        obj._state = state & _MASK128
        obj._inc = (inc & _MASK128) | 1
        return obj

    def next_u64(self) -> int:
        self._state = (self._state * _PCG_MULT + self._inc) & _MASK128
        rot = self._state >> 122
        x = ((self._state >> 64) ^ self._state) & _MASK64
        return ((x >> rot) | (x << ((-rot) & 63))) & _MASK64

    def randbelow(self, n: int) -> int:
        """Uniform in [0, n), Rejection Sampling (unverzerrt)."""
        if n <= 0:
            raise ValueError(f"randbelow n<=0: {n}")
        limit = (1 << 64) - ((1 << 64) % n)
        while True:
            r = self.next_u64()
            if r < limit:
                return r % n


@dataclass
class BootstrapResult:
    reps: list[float]
    degenerate: int
    B: int
    seed: int
    primary: bool

    def ci95(self) -> Optional[tuple[float, float]]:
        if not self.reps:
            return None
        return (percentile(self.reps, 0.025), percentile(self.reps, 0.975))


def cluster_bootstrap(
    clusters: Sequence,
    statistic: Callable[[list], Optional[float]],
    *,
    contract_hash: str,
    context_id: str,
    analysis_id: str,
    B: int = BOOTSTRAP_B_PRIMARY,
    cluster_ids: Optional[Sequence] = None,
) -> BootstrapResult:
    """Cluster-Bootstrap: ganze Cluster (Karten) mit Zurücklegen ziehen.

    `statistic` erhält die gezogene Cluster-Liste; Rückgabe None zählt als
    degeneriertes Replikat (gezählt und berichtet, nie still verworfen).
    Resampling-Einheit ist die Oracle-ID: `cluster_ids` (falls gegeben)
    muss je Kontext eindeutig sein — doppelte ID = fail-closed, dieselbe
    Karte wird nie als zwei unabhängige Cluster gezogen (n = IDs).
    """
    _require_B(B)
    n = len(clusters)
    if n == 0:
        raise ValueError("cluster_bootstrap ohne Cluster")
    if cluster_ids is not None:
        if len(cluster_ids) != n:
            raise ValueError("cluster_ids-Länge != Cluster-Anzahl")
        _check_duplicate_ids(cluster_ids)
    rng = PCG64(contract_hash, context_id, analysis_id, B)
    reps: list[float] = []
    degenerate = 0
    for _ in range(B):
        sample = [clusters[rng.randbelow(n)] for _ in range(n)]
        value = statistic(sample)
        if value is None or not _finite(value):
            degenerate += 1
        else:
            reps.append(float(value))
    return BootstrapResult(
        reps=reps,
        degenerate=degenerate,
        B=B,
        seed=rng.seed,
        primary=(B == BOOTSTRAP_B_PRIMARY),
    )


# ---------------------------------------------------------------------- ICC


@dataclass
class ICCResult:
    status: Status
    icc: Optional[float]
    ci95: Optional[tuple[float, float]]
    n_complete: int
    n_planned_rows: int  # deklarierter geplanter Nenner (planned_rows)
    k: int  # tatsächliche Raterzahl der Matrix
    excluded_rows: int
    missing_cells: int
    total_cells: int
    missing_share: float
    missing_share_per_rater: list[float]
    variance_components: Optional[dict[str, float]]
    degenerate_replicates: int
    B: int
    primary_B: bool
    seed: Optional[int]
    n_rows: int = 0  # tatsächliche Zeilen der Matrix
    planned_k: int = ICC_PLANNED_K
    reason: str = ""

    @property
    def planned_rows(self) -> int:
        return self.n_planned_rows


def _validate_matrix(matrix: Sequence[Sequence[Optional[float]]]) -> tuple[int, int]:
    if not matrix:
        raise ValueError("leere Matrix")
    k = len(matrix[0])
    if k < 2:
        raise ValueError("mindestens 2 Rater nötig")
    for row in matrix:
        if len(row) != k:
            raise ValueError("Matrix nicht rechteckig")
        for x in row:
            if x is not None:
                _require_finite(x, "Urteil")
    return len(matrix), k


def icc_2_1(matrix: Sequence[Sequence[float]]) -> Optional[float]:
    """ICC(2,1) absolut, Einzelmessung. None = undefiniert (Nenner<=0, 0/0).

    Negative Schätzwerte werden berichtet, nicht geklemmt.
    """
    n, k = _validate_matrix(matrix)
    if n < 2:
        return None
    if any(x is None for row in matrix for x in row):
        raise ValueError("icc_2_1 verlangt vollständige Karten (keine Imputation)")
    grand = mean([x for row in matrix for x in row])
    ssr = k * sum((mean(row) - grand) ** 2 for row in matrix)
    ssc = n * sum(
        (mean([matrix[i][j] for i in range(n)]) - grand) ** 2 for j in range(k)
    )
    sst = sum((x - grand) ** 2 for row in matrix for x in row)
    sse = sst - ssr - ssc
    msr, msc, mse = ssr / (n - 1), ssc / (k - 1), sse / ((n - 1) * (k - 1))
    denom = msr + (k - 1) * mse + (k / n) * (msc - mse)
    if denom <= 0:
        return None
    return (msr - mse) / denom


def variance_components(matrix: Sequence[Sequence[float]]) -> dict[str, float]:
    """σ²-Karte/Rater/Fehler, ungeklemmt (negative Werte bleiben stehen)."""
    n, k = _validate_matrix(matrix)
    if n < 2 or any(x is None for row in matrix for x in row):
        raise ValueError("variance_components verlangt >=2 vollständige Karten")
    grand = mean([x for row in matrix for x in row])
    ssr = k * sum((mean(row) - grand) ** 2 for row in matrix)
    ssc = n * sum((mean([matrix[i][j] for i in range(n)]) - grand) ** 2 for j in range(k))
    sst = sum((x - grand) ** 2 for row in matrix for x in row)
    msr, msc = ssr / (n - 1), ssc / (k - 1)
    mse = (sst - ssr - ssc) / ((n - 1) * (k - 1))
    return {
        "karte": (msr - mse) / k,
        "rater": (msc - mse) / n,
        "fehler": mse,
        "MSR": msr,
        "MSC": msc,
        "MSE": mse,
    }


def icc_gate(
    matrix: Sequence[Sequence[Optional[float]]],
    *,
    contract_hash: str,
    context_id: str,
    B: int = BOOTSTRAP_B_PRIMARY,
    planned_rows: int = ICC_PLANNED_ROWS,
    k: int = ICC_PLANNED_K,
    row_ids: Optional[Sequence] = None,
) -> ICCResult:
    """ICC-Gate je Kontext: Punktschätzer >= 0,80; KI berichtet, kein Gate.

    Geplanter Nenner wird erzwungen: `planned_rows` Karten x `k` Rater
    (Pilot 24x3). Abweichung der tatsächlichen Matrix davon = HOLD
    (Punktschätzer nur deskriptiv), nie PASS auf geschrumpftem Nenner.
    >5 % fehlende holistische Urteile (gesamt oder je Rater) = HOLD.
    ICC auf vollständigen Karten, ausgeschlossene Karten gezählt.
    Leere Matrix = UNKNOWN (kein ValueError). Doppelte `row_ids`
    (Oracle-ID je Kontext) = fail-closed.
    """
    _require_B(B)
    _require_int(planned_rows, "planned_rows", minimum=0)
    _require_int(k, "k", minimum=1)
    if row_ids is not None:
        if len(row_ids) != len(matrix):
            raise ValueError("row_ids-Länge != Matrix-Zeilen")
        _check_duplicate_ids(row_ids)
    if not matrix:
        # Kein Urteil vorhanden: UNKNOWN, nicht HOLD/PASS und kein Crash.
        return ICCResult(
            status=Status.UNKNOWN, icc=None, ci95=None, n_complete=0,
            n_planned_rows=planned_rows, k=0, excluded_rows=planned_rows,
            missing_cells=planned_rows * k, total_cells=planned_rows * k,
            missing_share=1.0 if planned_rows else 0.0,
            missing_share_per_rater=[1.0] * k if planned_rows else [0.0] * k,
            variance_components=None, degenerate_replicates=0, B=B,
            primary_B=(B == BOOTSTRAP_B_PRIMARY), seed=None,
            n_rows=0, planned_k=k, reason="leere Matrix: kein Urteil",
        )
    # Rechteckigkeit/Endlichkeit wie _validate_matrix, aber k<2 ist eine
    # Nenner-Abweichung (HOLD/UNKNOWN), kein Crash.
    actual_k = len(matrix[0])
    for row in matrix:
        if len(row) != actual_k:
            raise ValueError("Matrix nicht rechteckig")
        for x in row:
            if x is not None:
                _require_finite(x, "Urteil")
    n_rows = len(matrix)
    deviation = n_rows != planned_rows or actual_k != k
    missing_per_rater = [sum(1 for row in matrix if row[j] is None) for j in range(actual_k)]
    missing = sum(missing_per_rater)
    total = n_rows * actual_k
    missing_share = missing / total if total else 1.0
    per_rater_share = [m / n_rows for m in missing_per_rater]
    complete_idx = [i for i, row in enumerate(matrix) if all(x is not None for x in row)]
    complete = [[float(x) for x in matrix[i]] for i in complete_idx]
    hold = missing_share > MISSING_HOLD_SHARE or any(
        s > MISSING_HOLD_SHARE for s in per_rater_share
    )
    computable = actual_k >= 2 and len(complete) >= 2
    point = icc_2_1(complete) if computable else None
    components = variance_components(complete) if computable else None
    ci = None
    degenerate = 0
    seed = None
    if point is not None and computable:
        boot = cluster_bootstrap(
            complete,
            lambda sample: icc_2_1(sample),
            contract_hash=contract_hash,
            context_id=context_id,
            analysis_id="icc-bootstrap-v1",
            B=B,
            cluster_ids=[row_ids[i] for i in complete_idx] if row_ids is not None else None,
        )
        degenerate = boot.degenerate
        seed = boot.seed
        if degenerate / B <= ICC_DEGENERATE_MAX_SHARE:
            ci = boot.ci95()
    if planned_rows == 0:
        status, reason = Status.HOLD, "Matrix vorhanden, aber planned_rows=0"
    elif deviation:
        status = Status.HOLD
        reason = f"geplanter Nenner {planned_rows}x{k}, tatsächlich {n_rows}x{actual_k}"
    elif hold:
        status, reason = Status.HOLD, ">5 % fehlende Urteile (gesamt/je Rater)"
    elif point is None:
        status, reason = Status.UNKNOWN, "ICC undefiniert/nicht berechenbar"
    else:
        status = Status.PASS if point >= ICC_GATE else Status.FAIL
        reason = ""
    return ICCResult(
        status=status,
        icc=point,
        ci95=ci,
        n_complete=len(complete),
        n_planned_rows=planned_rows,
        k=actual_k,
        excluded_rows=n_rows - len(complete),
        missing_cells=missing,
        total_cells=total,
        missing_share=missing_share,
        missing_share_per_rater=per_rater_share,
        variance_components=components,
        degenerate_replicates=degenerate,
        B=B,
        primary_B=(B == BOOTSTRAP_B_PRIMARY),
        seed=seed,
        n_rows=n_rows,
        planned_k=k,
        reason=reason,
    )


# ------------------------------------------- Median-Differenz / >=15-Anteil


def pairwise_abs_differences(
    matrix: Sequence[Sequence[Optional[float]]],
) -> list[float]:
    """Alle absoluten Rater-Paar-Differenzen je Karte (24x3=72 geplant).

    Fehlende Urteile schrumpfen den Nenner; er wird nicht aufgefüllt.
    """
    _validate_matrix(matrix)
    diffs: list[float] = []
    for row in matrix:
        present = [float(x) for x in row if x is not None]
        for a in range(len(present)):
            for b in range(a + 1, len(present)):
                diffs.append(abs(present[a] - present[b]))
    return diffs


@dataclass
class AgreementGates:
    status: Status
    median_diff: Optional[float]
    median_status: Status
    ge15_count: int
    denominator: int  # tatsächlicher Nenner (schrumpft nur dokumentiert)
    ge15_share: Optional[float]
    ge15_status: Status
    planned_denominator: int = AGREEMENT_PLANNED_DENOMINATOR
    missing_hold: bool = False
    reason: str = ""


def agreement_gates(
    diffs: Sequence[float],
    *,
    planned_denominator: int = AGREEMENT_PLANNED_DENOMINATOR,
    missing_hold: bool = False,
    missing_share: Optional[float] = None,
) -> AgreementGates:
    """Median <= 10 und Anteil Differenzen >= 15 <= 20 % (14/72 PASS, 15/72 FAIL).

    Geplanter Nenner (Pilot 72) wird erzwungen: mehr Differenzen als
    geplant oder unerklärte Schrumpfung = HOLD. Schrumpfung ist nur mit
    dokumentiertem `missing_share` <= 5 % auswertbar; an die
    Missing-HOLD-Regel gekoppelt: `missing_hold=True` oder
    `missing_share` > 5 % => HOLD (kein PASS auf geschrumpftem Nenner).
    `missing_share` ist der Anteil fehlender Urteile an allen geplanten
    Urteilen und wird gegen die Nenner-Schrumpfung geprüft: Für jede
    Matrix gilt Schrumpfungsanteil ∈ [missing_share, 2·missing_share]
    (fehlendes Urteil entfernt mind. seinen Paar-Anteil, höchstens
    doppelt so viel); ausserhalb = inkonsistent = HOLD. So kann ein
    kleiner deklarierter Missing-Anteil keine grosse Schrumpfung decken.
    `planned_denominator=0`/keine Differenzen = UNKNOWN.
    """
    _require_int(planned_denominator, "planned_denominator", minimum=0)
    if missing_share is not None:
        _require_finite(missing_share, "missing_share")
        if not 0.0 <= missing_share <= 1.0:
            raise ValueError(f"missing_share ausserhalb [0,1]: {missing_share}")
    for d in diffs:
        _require_finite(d, "Differenz")
        if d < 0:
            raise ValueError("absolute Differenzen müssen >= 0 sein")
    hold = bool(missing_hold) or (missing_share is not None and missing_share > MISSING_HOLD_SHARE)
    if planned_denominator == 0 or not diffs:
        return AgreementGates(
            Status.UNKNOWN, None, Status.UNKNOWN, 0, len(diffs), None,
            Status.UNKNOWN, planned_denominator, hold,
            "kein geplanter Nenner/keine Differenzen",
        )
    med = median(diffs)
    count = sum(1 for d in diffs if d >= GE15_THRESHOLD)
    share = count / len(diffs)
    if len(diffs) > planned_denominator:
        return AgreementGates(
            Status.HOLD, med, Status.HOLD, count, len(diffs), share,
            Status.HOLD, planned_denominator, hold,
            f"Nenner {len(diffs)} > geplant {planned_denominator}",
        )
    if hold:
        return AgreementGates(
            Status.HOLD, med, Status.HOLD, count, len(diffs), share,
            Status.HOLD, planned_denominator, True,
            "Missing-HOLD (>5 % fehlend): kein PASS auf geschrumpftem Nenner",
        )
    if len(diffs) < planned_denominator and missing_share is None:
        return AgreementGates(
            Status.HOLD, med, Status.HOLD, count, len(diffs), share,
            Status.HOLD, planned_denominator, hold,
            f"Nenner {len(diffs)} < geplant {planned_denominator} ohne "
            "dokumentierten Missing-Anteil",
        )
    if missing_share is not None:
        shrinkage = (planned_denominator - len(diffs)) / planned_denominator
        if not (missing_share - 1e-12 <= shrinkage <= 2 * missing_share + 1e-12):
            return AgreementGates(
                Status.HOLD, med, Status.HOLD, count, len(diffs), share,
                Status.HOLD, planned_denominator, hold,
                f"Missing-Anteil {missing_share} inkonsistent zur "
                f"Nenner-Schrumpfung {shrinkage} "
                f"({len(diffs)}/{planned_denominator})",
            )
    med_status = Status.PASS if med <= MEDIAN_DIFF_GATE else Status.FAIL
    ge15_status = Status.PASS if share <= GE15_SHARE_GATE else Status.FAIL
    status = (
        Status.PASS
        if med_status is Status.PASS and ge15_status is Status.PASS
        else Status.FAIL
    )
    return AgreementGates(
        status, med, med_status, count, len(diffs), share, ge15_status,
        planned_denominator, hold, "",
    )


def agreement_gates_from_matrix(
    matrix: Sequence[Sequence[Optional[float]]],
    *,
    planned_rows: int = ICC_PLANNED_ROWS,
    k: int = ICC_PLANNED_K,
    row_ids: Optional[Sequence] = None,
) -> AgreementGates:
    """Agreement-Gates direkt aus der Urteils-Matrix (Pilot 24x3=72).

    Erzwingt geplanten Nenner `planned_rows` x `k` und koppelt an die
    Missing-HOLD-Regel derselben Matrix wie `icc_gate`: Dimensions-
    Abweichung oder >5 % fehlend (gesamt/je Rater) = HOLD.
    """
    _require_int(planned_rows, "planned_rows", minimum=0)
    _require_int(k, "k", minimum=1)
    if row_ids is not None:
        if len(row_ids) != len(matrix):
            raise ValueError("row_ids-Länge != Matrix-Zeilen")
        _check_duplicate_ids(row_ids)
    planned_denominator = planned_rows * (k * (k - 1) // 2)
    if not matrix or planned_rows == 0:
        return AgreementGates(
            Status.UNKNOWN, None, Status.UNKNOWN, 0, 0, None, Status.UNKNOWN,
            planned_denominator, False, "leere Matrix/kein geplanter Nenner",
        )
    actual_k = len(matrix[0])
    for row in matrix:
        if len(row) != actual_k:
            raise ValueError("Matrix nicht rechteckig")
        for x in row:
            if x is not None:
                _require_finite(x, "Urteil")
    diffs = pairwise_abs_differences(matrix) if actual_k >= 2 else []
    n_rows = len(matrix)
    missing_per_rater = [sum(1 for row in matrix if row[j] is None) for j in range(actual_k)]
    total = n_rows * actual_k
    missing_share = sum(missing_per_rater) / total if total else 1.0
    missing_hold = missing_share > MISSING_HOLD_SHARE or any(
        (m / n_rows) > MISSING_HOLD_SHARE for m in missing_per_rater
    )
    if n_rows != planned_rows or actual_k != k:
        med = median(diffs) if diffs else None
        count = sum(1 for d in diffs if d >= GE15_THRESHOLD)
        return AgreementGates(
            Status.HOLD, med, Status.HOLD, count, len(diffs),
            count / len(diffs) if diffs else None, Status.HOLD,
            planned_denominator, missing_hold,
            f"geplanter Nenner {planned_rows}x{k}, tatsächlich {n_rows}x{actual_k}",
        )
    return agreement_gates(
        diffs, planned_denominator=planned_denominator,
        missing_hold=missing_hold, missing_share=missing_share,
    )


# -------------------------------------------------------------------- Retest


@dataclass
class RetestResult:
    status: Status
    median_abs_diff: Optional[float]
    median_status: Status
    within_count: int
    planned: int
    valid: int
    invalid_or_missing: int
    within_status: Status
    required_within: int = 0  # ceil(planned*10/12), ausgewiesen
    reason: str = ""

    @property
    def required(self) -> int:
        return self.required_within


def retest_gates(
    entries: Sequence[Optional[tuple[Optional[float], Optional[float], Optional[float]]]],
    *,
    planned: int = RETEST_PLANNED,
) -> RetestResult:
    """Retest-Gates je Rater und Kontext (Pilot-Final §5).

    Eintrag = (Erst, Retest, Abstand-Stunden). Verwertbar nur bei beiden
    Urteilen und Abstand >= 24 h. Fehlende/ungültige (inkl. NaN/inf/bool)
    zählen als ungültig, nie als innerhalb und nie als Crash; Nenner
    bleibt geplant (Default Pilot 12, NICHT len(entries): eine andere
    geplante Zahl ist nur explizit per `planned=…` deklarierbar, sonst
    würde z. B. 19 Einträge still den Nenner auf 19 aufblähen).
    Gates: Median |Diff| <= 5 über Verwertbare und
    >= required=ceil(planned*10/12) Verwertbare mit |Diff| <= 10
    (12 -> 10). planned=0 = UNKNOWN in allen Teilstatus.
    Mehr Einträge als geplant = HOLD.
    """
    _require_int(planned, "planned", minimum=0)
    required = math.ceil(planned * 10 / 12) if planned else 0
    if planned == 0:
        if entries:
            return RetestResult(
                Status.HOLD, None, Status.HOLD, 0, 0, 0, len(entries),
                Status.HOLD, 0, "Einträge vorhanden, aber planned=0",
            )
        return RetestResult(
            Status.UNKNOWN, None, Status.UNKNOWN, 0, 0, 0, 0,
            Status.UNKNOWN, 0, "planned=0",
        )
    diffs: list[float] = []
    for entry in entries:
        if entry is None:
            continue
        try:
            first, second, hours = entry
        except (TypeError, ValueError):
            continue  # malformiert = ungültig zählen
        if not (_finite(first) and _finite(second) and _finite(hours)):
            continue  # None/NaN/inf/bool = ungültig, kein ValueError
        if hours < RETEST_MIN_HOURS:
            continue
        diffs.append(abs(float(second) - float(first)))
    valid = len(diffs)
    within = sum(1 for d in diffs if d <= RETEST_WITHIN)
    # Fehlende geplante Einträge (len < planned) sind ungültig/fehlend.
    invalid = planned - valid if len(entries) <= planned else len(entries) - valid
    if len(entries) > planned:
        med = median(diffs) if diffs else None
        return RetestResult(
            Status.HOLD, med, Status.HOLD, within, planned, valid, invalid,
            Status.HOLD, required,
            f"{len(entries)} Einträge > geplant {planned}",
        )
    within_status = Status.PASS if within >= required else Status.FAIL
    if invalid > 0:
        # B1 v3 §8.2: >=1 fehlend/ungueltig => G4/G5 UNKNOWN, kein
        # PASS auf Teilmenge (Median nur deskriptiv berichtet).
        med = median(diffs) if diffs else None
        return RetestResult(
            Status.UNKNOWN, med, Status.UNKNOWN, within, planned, valid,
            invalid, Status.UNKNOWN, required,
            f"{invalid} Retest fehlend/ungueltig: G4/G5 UNKNOWN (B1 v3)",
        )
    if valid == 0:
        return RetestResult(
            Status.UNKNOWN, None, Status.UNKNOWN, within, planned, 0,
            invalid, within_status, required, "kein verwertbarer Retest",
        )
    med = median(diffs)
    median_status = Status.PASS if med <= RETEST_MEDIAN_GATE else Status.FAIL
    status = (
        Status.PASS
        if median_status is Status.PASS and within_status is Status.PASS
        else Status.FAIL
    )
    return RetestResult(
        status, med, median_status, within, planned, valid, invalid,
        within_status, required, "",
    )


# ------------------------------------------------------------------- Triaden


@dataclass
class TriadenResult:
    status: Status
    rater_id: str
    context_id: str
    correct: int  # korrekte Platzierungen (Position = Referenzposition)
    planned: int  # geplanter Nenner Platzierungen (Pilot 48)
    required: int  # ceil(planned*44/48); 48 -> 44, 12 -> 11
    missing: int  # Platzierungen ohne Rater-Platzierung (nicht korrekt)
    incorrect: int  # platziert, aber falsche Position
    exact_triads: int  # exakt korrekte Triaden-Ordnungen (berichtet)
    planned_triads: int
    answered_triads: int  # vollständig beantwortete Triaden
    reason: str = ""

    @property
    def share(self) -> Optional[float]:
        return self.correct / self.planned if self.planned else None


def triaden_gate(
    reference_orders: Sequence[Sequence],
    rater_orders: Sequence[Optional[Sequence]],
    *,
    rater_id: str,
    context_id: str,
    planned: int = TRIADEN_PLANNED,
) -> TriadenResult:
    """SUPERSEDED (Design B Platzierung, nicht B1-v3-G7): Triaden-
    Platzierung je Rater und Kontext (>= 44/48). B1-v3-G7 ist
    Vollstaendigkeit, siehe g7_completeness_gate.

    Gezählt wird die korrekte Platzierung jeder Karte (Position in der
    Rater-Ordnung = Position in der versiegelten Referenzordnung).
    Nenner bleibt geplant (48 Platzierungen = 16 Triaden): fehlende,
    unvollständige oder nicht gelieferte Ordnungen zählen als nicht
    korrekt (fehlend, keine Teilwertung nach Ermessen). Eine
    Rater-Ordnung mit Länge != 3 ist als Ganzes ungültig und bekommt
    KEINEN Korrekt-Kredit (fail-closed: eine Fremdkarte als 4. Element
    oder eine verkürzte Ordnung kann keine Platzierung korrekt machen;
    alle 3 Platzierungen zählen als incorrect). Zusätzlich exakt
    korrekte Triaden-Ordnungen berichtet. Mehr Triaden als geplant =
    HOLD; doppelte Karten-ID über Triaden = fail-closed; malformierte
    Referenz (nicht 3 distinkte Karten) = ValueError.
    """
    _require_int(planned, "planned", minimum=0)
    if planned % 3:
        raise ValueError(f"planned muss durch 3 teilbar sein: {planned}")
    planned_triads = planned // 3
    required = math.ceil(planned * TRIADEN_REQUIRED / TRIADEN_PLANNED) if planned else 0
    if planned == 0:
        if reference_orders or rater_orders:
            return TriadenResult(
                Status.HOLD, rater_id, context_id, 0, 0, 0, 0, 0, 0, 0, 0,
                "Ordnungen vorhanden, aber planned=0",
            )
        return TriadenResult(
            Status.UNKNOWN, rater_id, context_id, 0, 0, 0, 0, 0, 0, 0, 0,
            "planned=0",
        )
    # Referenz validieren (versiegelt, strikt): 3 distinkte Karten/Triade,
    # keine Karte in zwei Triaden desselben Kontexts.
    ref_cards: list = []
    for ref in reference_orders:
        if ref is None or len(ref) != 3 or any(c is None for c in ref):
            raise ValueError(f"Referenzordnung muss 3 Karten haben: {ref!r}")
        if len(set(ref)) != 3:
            raise ValueError(f"Referenzordnung mit doppelter Karte: {ref!r}")
        ref_cards.extend(ref)
    _check_duplicate_ids(ref_cards)
    deviation = (
        len(reference_orders) > planned_triads or len(rater_orders) > planned_triads
    )
    correct = missing = incorrect = exact = answered = 0
    invalid_orders = 0
    for t in range(planned_triads):
        ref = list(reference_orders[t]) if t < len(reference_orders) else None
        ans_raw = rater_orders[t] if t < len(rater_orders) else None
        if ref is None:
            missing += 3  # keine Referenz/keine Triade: nicht korrekt
            continue
        if ans_raw is None:
            missing += 3
            continue
        try:
            ans = list(ans_raw)
        except TypeError:
            ans = None  # nicht-sequenziell = ungültige Ordnung
        if ans is None or len(ans) != 3:
            # Fail-closed: Länge != 3 (z. B. Fremdkarte als 4. Element,
            # verkürzte Ordnung) => kein Korrekt-Kredit für diese Triade.
            invalid_orders += 1
            incorrect += 3
            continue
        if len(ans) == 3 and set(ans) == set(ref):
            answered += 1
            if ans == ref:
                exact += 1
        for pos, card in enumerate(ref):
            if card not in ans:
                missing += 1  # nicht platziert = fehlend, nicht korrekt
            elif ans.index(card) == pos and ans.count(card) == 1:
                correct += 1
            else:
                incorrect += 1
    if deviation:
        status, reason = Status.HOLD, (
            f"mehr Triaden als geplant ({planned_triads}): "
            f"Referenz {len(reference_orders)}, Rater {len(rater_orders)}"
        )
    elif correct >= required:
        status, reason = Status.PASS, ""
    else:
        status, reason = Status.FAIL, ""
    if invalid_orders and not deviation:
        reason = (
            f"{invalid_orders} Rater-Ordnung(en) Länge != 3: "
            "kein Korrekt-Kredit"
        )
    return TriadenResult(
        status, rater_id, context_id, correct, planned, required,
        missing, incorrect, exact, planned_triads, answered, reason,
    )


@dataclass
class G7Result:
    status: Status
    complete_items: int
    planned: int
    required: int
    reason: str = ""


def g7_completeness_gate(complete_flags: Sequence[bool], *,
                         planned: int = 48, required: int = 44) -> G7Result:
    """B1-v3-G7: Methodenstufe, Items mit allen 3 Ratern vollstaendig
    (holistisch+K1-K4+Begruendung+Provenienz, vom Aufrufer je Item als
    bool festgestellt) >= 44/48. Kein Platzierungs-/Reliabilitaets-Gate.
    Mehr Flags als geplant = HOLD; Stufe nicht gelaufen ist NOT_RUN
    (Aufrufer), hier zaehlt fehlend als nicht vollstaendig."""
    _require_int(planned, "planned", minimum=0)
    _require_int(required, "required", minimum=0)
    if planned == 0:
        return G7Result(Status.UNKNOWN, 0, 0, required, "planned=0")
    if len(complete_flags) > planned:
        return G7Result(Status.HOLD, 0, planned, required,
                        f"{len(complete_flags)} Items > geplant {planned}")
    if any(type(f) is not bool for f in complete_flags):
        raise ValueError("complete_flags muss bool je Item sein")
    complete = sum(complete_flags)
    return G7Result(Status.PASS if complete >= required else Status.FAIL,
                    complete, planned, required, "")


# ------------------------------------------------- Bland-Altman / Rangmaße


@dataclass
class BlandAltman:
    n: int
    bias: Optional[float]  # Mittel von (x - y), Reihenfolge deklariert
    sd_diff: Optional[float]
    loa_lower: Optional[float]  # Bias - 1,96·sd
    loa_upper: Optional[float]
    median_diff: Optional[float]


def bland_altman(xs: Sequence[Optional[float]], ys: Sequence[Optional[float]]) -> BlandAltman:
    """Bland–Altman ohne Schwelle; nur vollständige Paare, keine Imputation."""
    if len(xs) != len(ys):
        raise ValueError("x/y-Längen verschieden")
    diffs = []
    for x, y in zip(xs, ys):
        if x is None or y is None:
            continue
        diffs.append(_require_finite(x, "x") - _require_finite(y, "y"))
    if not diffs:
        return BlandAltman(0, None, None, None, None, None)
    bias = mean(diffs)
    sd = sd_sample(diffs)
    loa = (bias - 1.96 * sd, bias + 1.96 * sd) if sd is not None else (None, None)
    return BlandAltman(len(diffs), bias, sd, loa[0], loa[1], median(diffs))


def _complete_pairs(
    xs: Sequence[Optional[float]], ys: Sequence[Optional[float]]
) -> list[tuple[float, float]]:
    if len(xs) != len(ys):
        raise ValueError("x/y-Längen verschieden")
    return [
        (_require_finite(x, "x"), _require_finite(y, "y"))
        for x, y in zip(xs, ys)
        if x is not None and y is not None
    ]


def _average_ranks(values: Sequence[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for t in range(i, j + 1):
            ranks[order[t]] = avg
        i = j + 1
    return ranks


def spearman(xs: Sequence[Optional[float]], ys: Sequence[Optional[float]]) -> Optional[float]:
    """Spearman mit mittleren Rängen bei Ties; None bei n<2 oder konstant."""
    pairs = _complete_pairs(xs, ys)
    if len(pairs) < 2:
        return None
    rx = _average_ranks([p[0] for p in pairs])
    ry = _average_ranks([p[1] for p in pairs])
    mx, my = mean(rx), mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    if den == 0:
        return None
    return num / den


@dataclass
class KendallTauB:
    tau_b: Optional[float]
    concordant: int
    discordant: int
    ties_x_only: int
    ties_y_only: int
    ties_both: int
    n: int


def kendall_tau_b(xs: Sequence[Optional[float]], ys: Sequence[Optional[float]]) -> KendallTauB:
    """Kendall Tau-b; Ties getrennt gezählt, nie halber Treffer."""
    pairs = _complete_pairs(xs, ys)
    n = len(pairs)
    conc = disc = tx = ty = tb = 0
    for i in range(n):
        for j in range(i + 1, n):
            dx = (pairs[j][0] > pairs[i][0]) - (pairs[j][0] < pairs[i][0])
            dy = (pairs[j][1] > pairs[i][1]) - (pairs[j][1] < pairs[i][1])
            if dx == 0 and dy == 0:
                tb += 1
            elif dx == 0:
                tx += 1
            elif dy == 0:
                ty += 1
            elif dx == dy:
                conc += 1
            else:
                disc += 1
    den = math.sqrt((conc + disc + tx) * (conc + disc + ty))
    tau = (conc - disc) / den if den > 0 else None
    return KendallTauB(tau, conc, disc, tx, ty, tb, n)


# ---------------------------------------------------------------- MAE H vs G


@dataclass
class HoldoutRow:
    card_id: str
    H: Optional[float]
    delta: Optional[float]  # None = unbekannt, nie als 0 einsetzen (primär)
    R: Optional[float]


@dataclass
class MAEResult:
    status: Status
    context_id: str
    n_total: int
    delta_bestimmbar: int
    delta_nonzero: int
    n_effective: int
    excluded: dict[str, int]
    mae_h: Optional[float]
    mae_g: Optional[float]
    mehrwert: Optional[float]
    ci95: Optional[tuple[float, float]]
    lower95: Optional[float]
    share_reps_le_0: Optional[float]
    sd_d: Optional[float]
    d_quartiles: Optional[tuple[float, float, float]]
    d_sign_counts: dict[str, int]
    mean_abs_delta_eff: Optional[float]
    p_nonzero_in_primary: Optional[float]
    clip_count: int
    max_leverage: Optional[float]
    leave_one_out_range: Optional[tuple[float, float]]
    mehrwert_delta_nonzero_only: Optional[float]
    n_delta_nonzero_only: int
    mehrwert_diluted_unknown_as_0: Optional[float]
    n_diluted: int
    B: int
    primary_B: bool
    seed: Optional[int]
    reason: str = ""


def _mae_point(rows: Sequence[tuple[float, float, float]]) -> tuple[float, float, list[float]]:
    """rows = (H, delta, R). Gibt (MAE_H, MAE_G, d-Liste)."""
    d = []
    for H, delta, R in rows:
        G = clip(0.0, 100.0, H + delta)
        d.append(abs(H - R) - abs(G - R))
    mae_h = mean([abs(H - R) for H, _, R in rows])
    mae_g = mean([abs(clip(0.0, 100.0, H + delta) - R) for H, delta, R in rows])
    return mae_h, mae_g, d


def mae_mehrwert(
    rows: Sequence[HoldoutRow],
    *,
    contract_hash: str,
    context_id: str,
    B: int = BOOTSTRAP_B_PRIMARY,
    holdout_complete: bool = True,
    cap: float = DELTA_CAP_DEFAULT,
    min_n_c: int = MAE_MIN_N_C,
    min_nonzero: int = MAE_MIN_NONZERO,
    min_mean_abs_delta_eff: float = MAE_GATE,
) -> MAEResult:
    """E6 je Kontext: Mehrwert >= 1,0 UND untere 95%-Bootstrap-Grenze > 0.

    Primärpopulation: Δ bestimmbar ∧ R vorhanden ∧ H vorhanden.
    Δ-unbekannt wird nie als 0 eingesetzt; die verdünnte Rechnung ist
    gekennzeichnete Sensitivität. Kontexte werden nie gepoolt — diese
    Funktion sieht genau einen Kontext. |Δ| <= cap (Default 4) wird
    geprüft: Verletzung = fail-closed (Δ ausserhalb der Kappe ist kein
    gültiges Primär-Δ). Doppelte card_id (Oracle-ID) je Kontext =
    fail-closed, dieselbe Karte ist nie zwei Bootstrap-Cluster.
    """
    _require_B(B)
    _require_int(min_n_c, "min_n_c", minimum=0)
    _require_int(min_nonzero, "min_nonzero", minimum=0)
    _require_finite(min_mean_abs_delta_eff, "min_mean_abs_delta_eff")
    _require_finite(cap, "cap")
    if cap < 0:
        raise ValueError(f"cap < 0: {cap}")
    _check_duplicate_ids([row.card_id for row in rows])
    for row in rows:
        if row.delta is not None and _finite(row.delta) and abs(row.delta) > cap:
            raise ValueError(
                f"|delta|={abs(row.delta)} > cap={cap} bei {row.card_id}"
            )
        for name, value in (("H", row.H), ("delta", row.delta), ("R", row.R)):
            if value is not None:
                _require_finite(value, name)
        for name, value in (("H", row.H), ("R", row.R)):
            if value is not None and not 0.0 <= value <= 100.0:
                raise ValueError(f"{name} ausserhalb [0,100] bei {row.card_id}: {value}")
    n_total = len(rows)
    bestimmbar = sum(1 for r in rows if r.delta is not None)
    nonzero = sum(1 for r in rows if r.delta is not None and r.delta != 0)
    excluded = {
        "delta_unbekannt": sum(1 for r in rows if r.delta is None),
        "R_fehlt": sum(1 for r in rows if r.R is None),
        "H_fehlt": sum(1 for r in rows if r.H is None),
    }
    primary = [
        (float(r.H), float(r.delta), float(r.R))
        for r in rows
        if r.delta is not None and r.R is not None and r.H is not None
    ]
    n = len(primary)
    nz_rows = [t for t in primary if t[1] != 0]
    diluted = [
        (float(r.H), float(r.delta) if r.delta is not None else 0.0, float(r.R))
        for r in rows
        if r.R is not None and r.H is not None
    ]
    mehrwert_nz = mean(_mae_point(nz_rows)[2]) if nz_rows else None
    mehrwert_diluted = mean(_mae_point(diluted)[2]) if diluted else None

    base = dict(
        context_id=context_id,
        n_total=n_total,
        delta_bestimmbar=bestimmbar,
        delta_nonzero=nonzero,
        n_effective=n,
        excluded=excluded,
        mehrwert_delta_nonzero_only=mehrwert_nz,
        n_delta_nonzero_only=len(nz_rows),
        mehrwert_diluted_unknown_as_0=mehrwert_diluted,
        n_diluted=len(diluted),
        B=B,
        primary_B=(B == BOOTSTRAP_B_PRIMARY),
    )
    empty = dict(
        mae_h=None, mae_g=None, mehrwert=None, ci95=None, lower95=None,
        share_reps_le_0=None, sd_d=None, d_quartiles=None,
        d_sign_counts={"pos": 0, "null": 0, "neg": 0},
        mean_abs_delta_eff=None, p_nonzero_in_primary=None, clip_count=0,
        max_leverage=None, leave_one_out_range=None, seed=None,
    )
    if not holdout_complete:
        return MAEResult(status=Status.UNKNOWN, reason="Holdout unvollständig/berührt",
                         **{**empty, **base})
    if n == 0:
        return MAEResult(status=Status.UNKNOWN, reason="n_c=0", **{**empty, **base})

    mae_h, mae_g, d = _mae_point(primary)
    mehrwert = mean(d)
    delta_eff = [clip(0.0, 100.0, H + delta) - H for H, delta, _ in primary]
    clip_count = sum(
        1 for (_, delta, _), eff in zip(primary, delta_eff) if abs(eff) < abs(delta)
    )
    sum_abs_d = sum(abs(x) for x in d)
    leverage = (max(abs(x) for x in d) / sum_abs_d) if sum_abs_d > 0 else None
    loo = None
    if n >= 2:
        loo_values = [(sum(d) - d[i]) / (n - 1) for i in range(n)]
        loo = (min(loo_values), max(loo_values))
    common = dict(
        mae_h=mae_h,
        mae_g=mae_g,
        mehrwert=mehrwert,
        sd_d=sd_sample(d),
        d_quartiles=(percentile(d, 0.25), percentile(d, 0.5), percentile(d, 0.75)),
        d_sign_counts={
            "pos": sum(1 for x in d if x > 0),
            "null": sum(1 for x in d if x == 0),
            "neg": sum(1 for x in d if x < 0),
        },
        mean_abs_delta_eff=mean([abs(e) for e in delta_eff]),
        p_nonzero_in_primary=len(nz_rows) / n,
        clip_count=clip_count,
        max_leverage=leverage,
        leave_one_out_range=loo,
    )
    if n == 1:
        return MAEResult(
            status=Status.UNKNOWN, ci95=None, lower95=None, share_reps_le_0=None,
            seed=None, reason="n_c=1 nicht entscheidungsfähig",
            **{**common, **base},
        )
    # B1 v3 §8.3 Entscheidungsfaehigkeits-Floors (Default primaer;
    # kleinere Werte nur explizit als synthetisch/nicht-primaer).
    if n < min_n_c or len(nz_rows) < min_nonzero or common["mean_abs_delta_eff"] < min_mean_abs_delta_eff:
        return MAEResult(
            status=Status.UNKNOWN, ci95=None, lower95=None,
            share_reps_le_0=None, seed=None,
            reason=(f"MAE nicht entscheidungsfaehig: n_c={n} (Floor {min_n_c}), "
                    f"delta_nonzero={len(nz_rows)} (Floor {min_nonzero}), "
                    f"mean|delta_eff|={common['mean_abs_delta_eff']:.4f} "
                    f"(Floor {min_mean_abs_delta_eff})"),
            **{**common, **base},
        )
    boot = cluster_bootstrap(
        d,
        lambda sample: mean(sample),
        contract_hash=contract_hash,
        context_id=context_id,
        analysis_id="mae-bootstrap-v1",
        B=B,
        cluster_ids=[
            r.card_id for r in rows
            if r.delta is not None and r.R is not None and r.H is not None
        ],
    )
    ci = boot.ci95()
    assert ci is not None
    lower = ci[0]
    status = Status.PASS if (mehrwert >= MAE_GATE and lower > 0) else Status.FAIL
    return MAEResult(
        status=status,
        ci95=ci,
        lower95=lower,
        share_reps_le_0=sum(1 for m in boot.reps if m <= 0) / len(boot.reps),
        seed=boot.seed,
        **{**common, **base},
    )


# ------------------------------------------------------------------------ BH


@dataclass
class BHEntry:
    index: int
    p: float
    p_adjusted: float
    reject: bool


@dataclass
class BHResult:
    q: float
    m: int
    entries: list[BHEntry]  # Originalreihenfolge, korrigiert+unkorrigiert
    n_reject: int


def benjamini_hochberg(pvalues: Sequence[float], q: float = BH_Q_PRIMARY) -> BHResult:
    """BH-FDR q=0,05 für die Familie sekundärer Tests (nicht für Gates/E6).

    Fail-closed: ungültige/fehlende p-Werte sind ein Fehler, kein stiller
    Ausschluss aus der Familie.
    """
    if not 0.0 < q <= 1.0:
        raise ValueError(f"q ausserhalb (0,1]: {q}")
    ps = []
    for p in pvalues:
        _require_finite(p, "p-Wert")
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"p-Wert ausserhalb [0,1]: {p}")
        ps.append(float(p))
    m = len(ps)
    if m == 0:
        return BHResult(q=q, m=0, entries=[], n_reject=0)
    order = sorted(range(m), key=lambda i: ps[i])
    adjusted_sorted = [0.0] * m
    running_min = 1.0
    for rank in range(m, 0, -1):
        idx = order[rank - 1]
        running_min = min(running_min, ps[idx] * m / rank)
        adjusted_sorted[rank - 1] = min(1.0, running_min)
    entries = [None] * m  # type: ignore[list-item]
    for rank, idx in enumerate(order, start=1):
        adj = adjusted_sorted[rank - 1]
        entries[idx] = BHEntry(index=idx, p=ps[idx], p_adjusted=adj, reject=adj <= q)
    return BHResult(q=q, m=m, entries=entries, n_reject=sum(1 for e in entries if e.reject))


# ------------------------------------------------- Sensitivität Kappe/Prior/LOSO


@dataclass
class SensitivityVariant:
    name: str
    axis: str  # "baseline" | "kappe" | "prior" | "loso_source" | "loso_lineage"
    config: dict = field(default_factory=dict)


@dataclass
class SensitivityRow:
    name: str
    axis: str
    status: str  # "OK" | "FAILED" | "UNKNOWN" (Baseline n=0)
    reason: str
    n_effective: Optional[int]
    delta_bestimmbar: Optional[int]
    mehrwert: Optional[float]
    delta_mehrwert_vs_baseline: Optional[float]
    sign_flip_vs_baseline: Optional[bool]
    population_changed_vs_baseline: Optional[bool]


@dataclass
class SensitivityResult:
    status: str  # "COMPLETE" | "FAILED" | "UNKNOWN" (Baseline n=0)
    baseline_equivalence: str  # "EXACT" | "MISMATCH" | "NOT_CHECKED"
    rows: list[SensitivityRow]


def kappe_variants(caps: Sequence[float] = (0.0, 2.0, 4.0, 4.5)) -> list[SensitivityVariant]:
    """B2 §6.2: Kappe 0/2/4/4,5. ±4-Kappe strukturell nie bindend (|Δ|<3,0) —
    Aussagekraft nur gegen Gewichts-/Skalenänderung, so auszuweisen."""
    return [
        SensitivityVariant(name=f"kappe-{cap:g}", axis="kappe", config={"cap": float(cap)})
        for cap in caps
    ]


def prior_variants(kappas: Sequence[float] = (25.0, 50.0, 100.0)) -> list[SensitivityVariant]:
    """B2 §6.2: U-Prior κ 25/50/100, Primär 50."""
    return [
        SensitivityVariant(
            name=f"prior-{kappa:g}", axis="prior", config={"prior_kappa": float(kappa)}
        )
        for kappa in kappas
    ]


def loso_variants(
    sources: Sequence[str], lineages: Sequence[str]
) -> list[SensitivityVariant]:
    """LOSO: leave-one-source-out je source und je lineage (B2 §6.2).

    Ob Entfernen des Repräsentanten den nächsten Konkordanz-Kandidaten
    oder CONTRADICTORY/MISSING ergibt, entscheidet die injizierte
    Δ-Funktion (Dedup-Logik), nicht der Harness.
    """
    variants = [
        SensitivityVariant(
            name=f"loso-source-{s}", axis="loso_source", config={"exclude_source": s}
        )
        for s in sources
    ]
    variants += [
        SensitivityVariant(
            name=f"loso-lineage-{lin}",
            axis="loso_lineage",
            config={"exclude_lineage": lin},
        )
        for lin in lineages
    ]
    return variants


def run_sensitivity(
    rows: Sequence,
    variants: Sequence[SensitivityVariant],
    delta_fn: Callable[[object, dict], Optional[float]],
    *,
    baseline_config: Optional[dict] = None,
    stored_delta: Optional[Callable[[object], Optional[float]]] = None,
) -> SensitivityResult:
    """Sensitivität = Config-Variation derselben injizierten Δ-Funktion.

    `rows` tragen H/R als Attribute oder Dict-Keys. `delta_fn(row, config)`
    ist die eine reine B2-Funktion (hier injiziert, nie nachgebaut).
    Genau eine Baseline-Variante ist Pflicht. Äquivalenz: Baseline-Δ muss
    zeilenweise exakt dem gespeicherten Primär-Δ entsprechen (falls
    `stored_delta` gegeben), sonst MISMATCH = FAILED (zweite
    Implementierung, P1-5). Ungültige Zeile ⇒ Variante FAILED mit Grund
    und Gesamtstatus FAILED (fail-closed, keine Robustheitsaussage);
    die Variante wird berichtet, nicht entfernt. Deskriptiv: kein Gate,
    keine Gewichtsauswahl, heilt kein verfehltes E6. |Δ| <= cap der
    Config (Default 4, Kappe-Varianten deklarieren ihre Kappe) wird
    geprüft, Verletzung = Variante FAILED. Baseline-n=0 = UNKNOWN
    (nie COMPLETE ohne Vergleichsbasis). Populationswechsel wird über
    Karten-IDs (card_id/oracle_id/id, sonst Zeilenindex) verglichen,
    nicht nur über n: gleiches n mit anderen Karten ist ein Wechsel.
    Doppelte Karten-ID = fail-closed. Cap-Prüfung: Varianten ohne
    eigene `cap` in der Config (Prior/LOSO) werden gegen die Kappe der
    Primär-Config geprüft (`baseline_config`, falls gegeben, sonst
    Baseline-Variante; ohne deklarierte Kappe Default 4) — nicht gegen
    einen losgelösten Default, der eine engere Primär-Kappe aufweichen
    würde. Nur Kappe-Varianten deklarieren ihre abweichende Kappe.
    """
    baselines = [v for v in variants if v.axis == "baseline"]
    if len(baselines) != 1:
        raise ValueError("genau eine Baseline-Variante nötig")
    if len({v.name for v in variants}) != len(variants):
        raise ValueError("Variantennamen müssen eindeutig sein")
    baseline = baselines[0]
    if baseline_config is not None and baseline.config != baseline_config:
        raise ValueError("Baseline-Config weicht von deklarierter Primär-Config ab")
    # Primär-Kappe: aus baseline_config (falls gegeben), sonst Baseline-
    # Variante, sonst Default. Validiert wird sie je Variante im
    # fail-closed-Block unten (ungültig => Variante FAILED, kein Crash).
    primary_config = baseline_config if baseline_config is not None else baseline.config
    primary_cap = primary_config.get("cap", DELTA_CAP_DEFAULT)

    def get(row: object, key: str):
        return row[key] if isinstance(row, dict) else getattr(row, key)

    def row_key(row: object, index: int):
        for key in ("card_id", "oracle_id", "id"):
            value = row.get(key) if isinstance(row, dict) else getattr(row, key, None)
            if value is not None:
                return ("id", value)
        return ("index", index)

    explicit_ids = [row_key(r, i)[1] for i, r in enumerate(rows)
                    if row_key(r, i)[0] == "id"]
    _check_duplicate_ids(explicit_ids)

    results: dict[str, SensitivityRow] = {}
    baseline_mehrwert: Optional[float] = None
    baseline_n: Optional[int] = None
    baseline_population: Optional[frozenset] = None
    baseline_unknown = False
    equivalence = "NOT_CHECKED"
    any_failed = False

    # Baseline zuerst (Vergleichsbasis), Bericht in Eingabereihenfolge.
    for variant in [baseline] + [v for v in variants if v is not baseline]:
        try:
            triples: list[tuple[float, float, float]] = []
            population: set = set()
            bestimmbar = 0
            cap = variant.config.get("cap", primary_cap)
            _require_finite(cap, "cap")
            if cap < 0:
                raise ValueError(f"cap < 0: {cap}")
            for index, row in enumerate(rows):
                delta = delta_fn(row, dict(variant.config))
                if delta is not None:
                    _require_finite(delta, "delta")
                    if abs(delta) > cap:
                        raise ValueError(f"|delta|={abs(delta)} > cap={cap}")
                    bestimmbar += 1
                if variant is baseline and stored_delta is not None:
                    stored = stored_delta(row)
                    if (delta is None) != (stored is None) or (
                        delta is not None and float(delta) != float(stored)
                    ):
                        equivalence = "MISMATCH"
                H, R = get(row, "H"), get(row, "R")
                if H is not None:
                    _require_finite(H, "H")
                if R is not None:
                    _require_finite(R, "R")
                if delta is not None and H is not None and R is not None:
                    triples.append((float(H), float(delta), float(R)))
                    population.add(row_key(row, index))
            if variant is baseline and stored_delta is not None and equivalence != "MISMATCH":
                equivalence = "EXACT"
            mehrwert = mean(_mae_point(triples)[2]) if triples else None
            if variant is baseline:
                baseline_mehrwert, baseline_n = mehrwert, len(triples)
                baseline_population = frozenset(population)
                baseline_unknown = len(triples) == 0
            row_status = "UNKNOWN" if (variant is baseline and not triples) else "OK"
            results[variant.name] = SensitivityRow(
                name=variant.name,
                axis=variant.axis,
                status=row_status,
                reason="Baseline n=0: keine Vergleichsbasis" if row_status == "UNKNOWN" else "",
                n_effective=len(triples),
                delta_bestimmbar=bestimmbar,
                mehrwert=mehrwert,
                delta_mehrwert_vs_baseline=(
                    mehrwert - baseline_mehrwert
                    if mehrwert is not None and baseline_mehrwert is not None
                    else None
                ),
                sign_flip_vs_baseline=(
                    ((mehrwert > 0) - (mehrwert < 0))
                    != ((baseline_mehrwert > 0) - (baseline_mehrwert < 0))
                    if mehrwert is not None and baseline_mehrwert is not None
                    else None
                ),
                population_changed_vs_baseline=(
                    frozenset(population) != baseline_population
                    if baseline_population is not None else None
                ),
            )
        except Exception as exc:  # fail-closed berichten, nicht überspringen
            any_failed = True
            results[variant.name] = SensitivityRow(
                name=variant.name,
                axis=variant.axis,
                status="FAILED",
                reason=f"{type(exc).__name__}: {exc}",
                n_effective=None,
                delta_bestimmbar=None,
                mehrwert=None,
                delta_mehrwert_vs_baseline=None,
                sign_flip_vs_baseline=None,
                population_changed_vs_baseline=None,
            )
    if equivalence == "MISMATCH":
        any_failed = True
    return SensitivityResult(
        status="FAILED" if any_failed else "UNKNOWN" if baseline_unknown else "COMPLETE",
        baseline_equivalence=equivalence,
        rows=[results[v.name] for v in variants],
    )

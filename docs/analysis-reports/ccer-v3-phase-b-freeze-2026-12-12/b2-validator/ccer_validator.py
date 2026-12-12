"""CCER Phase B / B2-Validator — eine reine Berechnungsfunktion.

Arbeitskopie, NICHT Produktion (BLOCKED), kein Push/Merge ohne Fresh-Eye.
Maßstab: ../phase-b-b1-methodenfreeze-v3.md (CPL-CCER-V3-HYBRID/3.0.0)
und ../phase-b-datenvertrag-final.md (Schema 2.0.0, W11/W12 amendiert)
und ../phase-b-b2-p1-fixes.md (#2325-P1-Schließung).

Einzige Wahrheit: evaluate(record, config, manifest) -> dict
  Δ = clip(-4, 4, 1.5*U + 2.0*P + 0.5*Q)  nur beitragende Kanäle
  kein beitragender Kanal -> delta=None, g=None, g_status=BLIND_ONLY
  H fehlt bei Δ -> g=None, H_MISSING; sonst G=round5_half_up(clip(0,100,H+Δ))
Rein: kein I/O, keine Uhr, kein Zufall, keine Mutation der Eingaben.
Sensitivität/Applied Run sind Aufrufer dieser Funktion (Config-Varianten
mit eigener freeze_id bzw. Eingabe-Ablationen), keine zweite Formel.
Unter der Primär-ID sind alle Parameter außer quality_table exakt gepinnt;
Transfer-Sensitivität (§3.3) ist NICHT implementiert (README offen).
Fail-closed: Validierungsfehler/Snapshot-Konflikt brechen ab, nichts wird
still übersprungen oder per Clamping repariert. Unbekannt ist None, nie 0.
Nur Standardbibliothek.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

__all__ = ["Config", "ValidationError", "SnapshotConflict", "evaluate",
           "canonical_id", "round5_half_up"]

PRIMARY_FREEZE_ID = "CPL-CCER-V3-HYBRID/3.0.0"
FAMILY_BY_CHANNEL = {"U": "usage", "P": "playgroup-matched", "Q": "guide"}
ASSESSMENT_Q = {"RECOMMENDED": 1.0, "CONDITIONAL": 0.5, "NEUTRAL_EXPLICIT": 0.0,
                "CONDITIONAL_CUT": -0.5, "RECOMMENDED_CUT": -1.0}
ASSESSMENT_NOT_COUNTED = {"MENTION", "LOOP_ONLY"}
_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
_ID_OK = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


class ValidationError(ValueError):
    """Datensatz/Config/Manifest verletzt das Schema -> Ablehnung, kein Teilergebnis."""


class SnapshotConflict(RuntimeError):
    """Gleicher Snapshot-Seq, anderer Digest -> Lauf-Abbruch (Integritätsfehler)."""


@dataclass(frozen=True)
class Config:
    """Unveränderliches, versioniertes Config-Objekt. Parameterwechsel =
    neues Objekt mit neuer freeze_id; es gibt keine Override-Kwargs."""
    freeze_id: str = PRIMARY_FREEZE_ID
    weights: tuple = (1.5, 2.0, 0.5)          # U, P, Q
    cap: float = 4.0
    u_min_effective_n: int = 100
    u_prior: float = 50.0
    u_saturation: float = 0.20
    p_min_games_per_arm: int = 300
    p_min_distinct_decks: int = 25
    p_min_distinct_pilots: int = 20
    p_max_pilot_share: float = 0.15
    p_scale: float = 0.10
    p_quality_cap: float = 0.5
    quality_table: tuple = ()                  # ((quality_class, q_p), ...)
    q_min_sources: int = 2
    q_shrinkage: float = 2.0

    def canonical(self) -> dict:
        _validate_config(self)   # kein Hash über einer ungültigen Config
        return {"freeze_id": self.freeze_id, "weights": list(self.weights),
                "cap": self.cap, "u_min_effective_n": self.u_min_effective_n,
                "u_prior": self.u_prior, "u_saturation": self.u_saturation,
                "p_min_games_per_arm": self.p_min_games_per_arm,
                "p_min_distinct_decks": self.p_min_distinct_decks,
                "p_min_distinct_pilots": self.p_min_distinct_pilots,
                "p_max_pilot_share": self.p_max_pilot_share,
                "p_scale": self.p_scale, "p_quality_cap": self.p_quality_cap,
                "quality_table": [list(p) for p in sorted(self.quality_table)],
                "q_min_sources": self.q_min_sources,
                "q_shrinkage": self.q_shrinkage}


# ------------------------------------------------------------------ Helfer

def canonical_id(raw: object, field: str) -> str:
    if not isinstance(raw, str):
        raise ValidationError(f"{field}: Registry-ID muss String sein, war {raw!r}")
    s = unicodedata.normalize("NFKC", raw).strip().casefold()
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    if not s or not _ID_OK.match(s):
        raise ValidationError(f"{field}: ID nicht kanonisierbar: {raw!r}")
    return s


def round5_half_up(x: float) -> float:
    """Half-up aufs 5er-Raster (62.5->65, 57.5->60), kein Banker's Rounding."""
    _num(x, "round5_half_up")
    return float((Decimal(str(x)) / 5).quantize(Decimal("1"),
                                                  rounding=ROUND_HALF_UP) * 5)


def _clip(lo: float, hi: float, x: float) -> float:
    return lo if x < lo else hi if x > hi else x


def _norm(x):
    if isinstance(x, float):
        return 0.0 if x == 0 else x
    if isinstance(x, dict):
        return {k: _norm(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_norm(v) for v in x]
    return x


def _canon_json(obj) -> str:
    return json.dumps(_norm(obj), sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _hash(obj) -> str:
    return "sha256:" + hashlib.sha256(_canon_json(obj).encode("utf-8")).hexdigest()


def _num(x, field: str) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValidationError(f"{field}: endliche Zahl erwartet (bool ist keine Zahl), war {x!r}")
    return float(x)


def _int(x, field: str, lo=None, hi=None) -> int:
    if isinstance(x, bool) or not isinstance(x, int):
        raise ValidationError(f"{field}: int erwartet, war {x!r}")
    if lo is not None and x < lo:
        raise ValidationError(f"{field}: {x} < {lo}")
    if hi is not None and x > hi:
        raise ValidationError(f"{field}: {x} > {hi}")
    return x


def _bool(x, field: str) -> bool:
    if not isinstance(x, bool):
        raise ValidationError(f"{field}: bool erwartet, war {x!r}")
    return x


def _str(x, field: str) -> str:
    if not isinstance(x, str) or not x.strip():
        raise ValidationError(f"{field}: nicht-leerer String erwartet, war {x!r}")
    return x


def _uuid(x, field: str) -> str:
    _str(x, field)
    try:
        return str(uuid.UUID(x))
    except (ValueError, AttributeError, TypeError):
        raise ValidationError(f"{field}: UUID erwartet, war {x!r}") from None


def _digest(x, field: str) -> str:
    if not isinstance(x, str) or not _DIGEST.match(x):
        raise ValidationError(f"{field}: sha256:<64 hex> erwartet, war {x!r}")
    return x


def _exact_keys(obj, allowed: set, field: str) -> dict:
    """additionalProperties: false auf jeder Ebene — unbekannte Felder
    (context_factor/quality/reliability_factor/price/...) = Ablehnung."""
    if not isinstance(obj, dict):
        raise ValidationError(f"{field}: Objekt erwartet, war {type(obj).__name__}")
    extra = set(obj) - allowed
    missing = allowed - set(obj)
    if extra:
        raise ValidationError(f"{field}: unbekannte Felder {sorted(extra)}")
    if missing:
        raise ValidationError(f"{field}: fehlende Felder {sorted(missing)}")
    return obj


def _strategy(x, field: str, nullable: bool):
    if x is None and nullable:
        return None
    _exact_keys(x, {"id", "version"}, field)
    return {"id": _str(x["id"], f"{field}.id"),
            "version": _str(x["version"], f"{field}.version")}


def _commanders(x, field: str) -> list:
    if not isinstance(x, list) or not (1 <= len(x) <= 2):
        raise ValidationError(f"{field}: sortierte UUID-Liste (1-2) erwartet")
    ids = [_uuid(v, field) for v in x]
    if ids != sorted(set(ids)):
        raise ValidationError(f"{field}: muss sortiert und duplikatfrei sein")
    return ids


def _retrieved_at(x, field: str) -> str:
    _str(x, field)
    if not x.endswith("Z"):
        raise ValidationError(f"{field}: RFC 3339 UTC (…Z) erwartet, war {x!r}")
    try:
        datetime.fromisoformat(x[:-1] + "+00:00")
    except ValueError:
        raise ValidationError(f"{field}: nicht parsbar: {x!r}") from None
    return x


# ------------------------------------------------------- Beta / Newcombe

def _betacf(a: float, b: float, x: float) -> float:
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 301):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)),
                   -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1.0 + aa * d
            d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
            c = 1.0 + aa / (c if abs(c) > 1e-300 else 1e-300)
            delta = d * c
            h *= delta
        if abs(delta - 1.0) < 3e-14:
            break
    return h


def _beta_cdf(x: float, a: float, b: float) -> float:
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                  + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return bt * _betacf(a, b, x) / a
    return 1 - bt * _betacf(b, a, 1 - x) / b


def _beta_quantile(p: float, a: float, b: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if _beta_cdf(mid, a, b) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _wilson(wins: int, games: int, z: float = 1.959964):
    p = wins / games
    den = 1 + z * z / games
    centre = (p + z * z / (2 * games)) / den
    half = z * math.sqrt(p * (1 - p) / games + z * z / (4 * games * games)) / den
    return centre - half, centre + half


def _newcombe(s) -> tuple:
    l1, u1 = _wilson(s["wins_with"], s["games_with"])
    l2, u2 = _wilson(s["wins_without"], s["games_without"])
    d = s["wins_with"] / s["games_with"] - s["wins_without"] / s["games_without"]
    lo = d - math.sqrt((s["wins_with"] / s["games_with"] - l1) ** 2
                       + (u2 - s["wins_without"] / s["games_without"]) ** 2)
    hi = d + math.sqrt((u1 - s["wins_with"] / s["games_with"]) ** 2
                       + (s["wins_without"] / s["games_without"] - l2) ** 2)
    return lo, hi


# ------------------------------------------------------------- Validierung

_RECORD_KEYS = {"schema_id", "schema_version", "freeze_id", "card_oracle_id",
                "card_digest", "commander_oracle_ids", "commander_digest",
                "bracket", "strategy", "pod_size", "h", "signals"}
_COMMON = {"channel", "oracle_id", "digest", "source", "snapshot", "family",
           "lineage", "commander", "bracket", "strategy", "pod_size",
           "num", "den", "effective_n", "retrieved_at", "eligibility"}
_EXTRA = {
    "U": {"p_role", "p_role_provenance", "cohort_brackets",
          "selection_opportunity", "explicit_row"},
    "P": {"wins_with", "games_with", "wins_without", "games_without",
          "distinct_decks", "distinct_pilots", "max_pilot_share",
          "method", "quality_class"},
    "Q": {"assessment", "independence_group"},
}


# Primär-Freeze: jeder Parameter außer quality_table ist exakt gepinnt.
# Ein Override unter der Primär-ID ist kein Sensitivitätslauf, sondern ein
# Validierungsfehler — Parameterwechsel brauchen eine eigene freeze_id.
_PRIMARY_PARAMS = {
    "weights": (1.5, 2.0, 0.5), "cap": 4.0,
    "u_min_effective_n": 100, "u_prior": 50.0, "u_saturation": 0.20,
    "p_min_games_per_arm": 300, "p_min_distinct_decks": 25,
    "p_min_distinct_pilots": 20, "p_max_pilot_share": 0.15,
    "p_scale": 0.10, "p_quality_cap": 0.5,
    "q_min_sources": 2, "q_shrinkage": 2.0,
}
# Gründe, die Identität/Namensraum betreffen: sie stehen vor der
# Eligibility-Nachrechnung (wie der Join), werden also nicht durch
# ELIGIBILITY_MISMATCH maskiert; der Mismatch bleibt als Sekundärgrund.
_IDENTITY_REASONS = {"UNKNOWN_FAMILY", "P_ROLE_SNAPSHOT_MISMATCH"}


def _validate_config(cfg: Config) -> None:
    """Invarianten für JEDE Config + exakte Pinning unter der Primär-ID.
    Jeder Verstoß ist ValidationError, nie ein Crash (TypeError/ZeroDivision)."""
    if not isinstance(cfg, Config):
        raise ValidationError("config: Config-Objekt erwartet")
    _str(cfg.freeze_id, "config.freeze_id")
    if "TRANSFER-SENS" in cfg.freeze_id:
        raise ValidationError("config.freeze_id: Transfer-Sensitivitaet ist "
                              "nicht implementiert; -TRANSFER-SENS-Etikett "
                              "wuerde exakt wie primaer rechnen (fail closed)")
    if cfg.freeze_id == "CPL-CCER-V3-HYBRID/2.0.0":
        raise ValidationError("config.freeze_id: 2.0.0 ist durch B1 v3 "
                              "(3.0.0) superseded")
    if not isinstance(cfg.weights, tuple) or len(cfg.weights) != 3:
        raise ValidationError("config.weights: endliches, unveränderliches "
                              "3-Tupel (U,P,Q) erwartet (keine Liste)")
    for w in cfg.weights:
        _num(w, "config.weights")
    if _num(cfg.cap, "config.cap") <= 0:
        raise ValidationError("config.cap muss > 0 sein")
    for name in ("u_min_effective_n", "p_min_games_per_arm",
                 "p_min_distinct_decks", "p_min_distinct_pilots"):
        _int(getattr(cfg, name), f"config.{name}", lo=1)
    _int(cfg.q_min_sources, "config.q_min_sources", lo=2)
    for name in ("u_prior", "u_saturation", "p_scale"):
        if _num(getattr(cfg, name), f"config.{name}") <= 0:
            raise ValidationError(f"config.{name} muss > 0 sein")
    if not (0 <= _num(cfg.p_max_pilot_share, "config.p_max_pilot_share") <= 1):
        raise ValidationError("config.p_max_pilot_share muss in [0,1] liegen")
    if not (0 <= _num(cfg.p_quality_cap, "config.p_quality_cap") <= 0.5):
        raise ValidationError("config.p_quality_cap muss in [0,0.5] liegen")
    if _num(cfg.q_shrinkage, "config.q_shrinkage") < 0:
        raise ValidationError("config.q_shrinkage darf nicht negativ sein")
    if not isinstance(cfg.quality_table, tuple):
        raise ValidationError("config.quality_table: Tupel "
                              "((class,q_p),...) erwartet")
    seen = set()
    for pair in cfg.quality_table:
        if not (isinstance(pair, tuple) and len(pair) == 2):
            raise ValidationError("config.quality_table: ((class,q_p),...) erwartet")
        key = canonical_id(pair[0], "config.quality_table")
        q_p = _num(pair[1], "config.quality_table.q_p")
        if q_p <= 0:
            raise ValidationError("config.quality_table.q_p muss > 0 sein "
                                  "(B1 v3 W11: q_P=0 ist unzulaessig, kein "
                                  "neutrales beitragendes P)")
        if cfg.freeze_id == PRIMARY_FREEZE_ID and q_p > 0.5:
            # Auch ungenutzte Einträge: unter der Primär-ID ist die Tabelle
            # der einzige freie Parameter, aber nie über der 0,5-Kappe.
            raise ValidationError("config.quality_table.q_p muss unter der "
                                  "Primär-ID ≤ 0.5 sein (auch ungenutzt)")
        if key in seen:
            raise ValidationError(f"config.quality_table: doppelte Klasse {key}")
        seen.add(key)
    if cfg.freeze_id == PRIMARY_FREEZE_ID:
        for name, pinned in _PRIMARY_PARAMS.items():
            if getattr(cfg, name) != pinned:
                raise ValidationError(
                    f"config.{name}: Primär-Freeze {PRIMARY_FREEZE_ID} pinnt "
                    f"{pinned!r}, war {getattr(cfg, name)!r} — Parameterwechsel "
                    "braucht eine eigene freeze_id")


def _validate_manifest(manifest, cfg: Config) -> dict:
    _exact_keys(manifest, {"freeze_id", "sources", "registries"}, "manifest")
    if manifest["freeze_id"] != cfg.freeze_id:
        raise ValidationError("manifest.freeze_id != config.freeze_id")
    _exact_keys(manifest["registries"], {"lineages", "independence_groups"},
                "manifest.registries")
    registries = {}
    for name in ("lineages", "independence_groups"):
        raw = manifest["registries"][name]
        if not isinstance(raw, list):
            raise ValidationError(f"manifest.registries.{name}: Liste erwartet")
        registries[name] = {canonical_id(v, f"registries.{name}") for v in raw}
    if not isinstance(manifest["sources"], list):
        raise ValidationError("manifest.sources: Liste erwartet")
    sources = {}
    for i, entry in enumerate(manifest["sources"]):
        f = f"manifest.sources[{i}]"
        _exact_keys(entry, {"source", "family", "channel", "method",
                            "cohort_kind", "snapshot"}, f)
        if entry["channel"] not in FAMILY_BY_CHANNEL:
            raise ValidationError(f"{f}.channel: U/P/Q erwartet")
        src = canonical_id(entry["source"], f"{f}.source")
        if src in sources:
            raise ValidationError(f"{f}: doppelte source {src}")
        if canonical_id(entry["family"], f"{f}.family") != FAMILY_BY_CHANNEL[entry["channel"]]:
            raise ValidationError(f"{f}.family: kanal-qualifizierte Familie erwartet")
        _exact_keys(entry["snapshot"], {"id", "seq", "digest"}, f"{f}.snapshot")
        sources[src] = {
            "source": src, "channel": entry["channel"],
            "family": FAMILY_BY_CHANNEL[entry["channel"]],
            "method": _str(entry["method"], f"{f}.method"),
            "cohort_kind": _str(entry["cohort_kind"], f"{f}.cohort_kind"),
            "snapshot": {"id": _str(entry["snapshot"]["id"], f"{f}.snapshot.id"),
                         "seq": _int(entry["snapshot"]["seq"], f"{f}.snapshot.seq", lo=0),
                         "digest": _digest(entry["snapshot"]["digest"],
                                            f"{f}.snapshot.digest")}}
    return {"sources": sources, "registries": registries}


def _validate_record(record, cfg: Config) -> dict:
    _exact_keys(record, _RECORD_KEYS, "record")
    if record["schema_id"] != "ccer-v3-hybrid":
        raise ValidationError("record.schema_id: 'ccer-v3-hybrid' erwartet")
    version = _str(record["schema_version"], "record.schema_version")
    if not re.match(r"^2\.\d+\.\d+$", version):
        raise ValidationError(f"record.schema_version: Major 2 erwartet, war {version!r}")
    if cfg.freeze_id == PRIMARY_FREEZE_ID and version != "2.0.0":
        raise ValidationError("record.schema_version: unter Primaer-Freeze "
                              "3.0.0 exakt Schema 2.0.0 erwartet, war "
                              f"{version!r}")
    if record["freeze_id"] != cfg.freeze_id:
        raise ValidationError("record.freeze_id != config.freeze_id (kein stilles Weiterrechnen)")
    h = record["h"]
    if h is not None:
        h = _num(h, "record.h")
        if not (0 <= h <= 100) or h % 5 != 0:
            raise ValidationError(f"record.h: 5er-Raster 0-100 oder null, war {h!r} "
                                  "(Rasterverstoß = Ablehnung, keine Rundung)")
    if not isinstance(record["signals"], list):
        raise ValidationError("record.signals: Liste erwartet")
    return {"card_oracle_id": _uuid(record["card_oracle_id"], "card_oracle_id"),
            "card_digest": _digest(record["card_digest"], "card_digest"),
            "commander_oracle_ids": _commanders(record["commander_oracle_ids"],
                                                "commander_oracle_ids"),
            "commander_digest": _digest(record["commander_digest"], "commander_digest"),
            "bracket": _int(record["bracket"], "bracket", 1, 5),
            "strategy": _strategy(record["strategy"], "strategy", nullable=False),
            "pod_size": _int(record["pod_size"], "pod_size", 4, 8),
            "h": h}


def _validate_signal(raw, idx: int) -> dict:
    f = f"signals[{idx}]"
    if not isinstance(raw, dict) or raw.get("channel") not in FAMILY_BY_CHANNEL:
        raise ValidationError(f"{f}.channel: U/P/Q erwartet")
    ch = raw["channel"]
    _exact_keys(raw, _COMMON | _EXTRA[ch], f)
    # Namensraumfehler (N18: U-Signal mit family="P") ist KEIN
    # Validierungsfehler des Laufs, sondern macht nur dieses Signal
    # inadmissible (UNKNOWN_FAMILY in _admissibility) — die übrigen
    # Kanäle rechnen weiter. Nur nicht kanonisierbare IDs bleiben
    # Schemafehler (canonical_id wirft).
    family = canonical_id(raw["family"], f"{f}.family")
    _exact_keys(raw["snapshot"], {"id", "seq", "digest"}, f"{f}.snapshot")
    _exact_keys(raw["eligibility"], {"declared", "reason_code"}, f"{f}.eligibility")
    s = {"channel": ch,
         "oracle_id": _uuid(raw["oracle_id"], f"{f}.oracle_id"),
         "digest": _digest(raw["digest"], f"{f}.digest"),
         "source_raw": raw["source"], "source": canonical_id(raw["source"], f"{f}.source"),
         "family_raw": raw["family"], "family": family,
         "lineage_raw": raw["lineage"],
         "lineage": canonical_id(raw["lineage"], f"{f}.lineage"),
         "snapshot": {"id": _str(raw["snapshot"]["id"], f"{f}.snapshot.id"),
                      "seq": _int(raw["snapshot"]["seq"], f"{f}.snapshot.seq", lo=0),
                      "digest": _digest(raw["snapshot"]["digest"], f"{f}.snapshot.digest")},
         "commander": _commanders(raw["commander"], f"{f}.commander"),
         "bracket": None if raw["bracket"] is None else _int(raw["bracket"], f"{f}.bracket", 1, 5),
         "strategy": _strategy(raw["strategy"], f"{f}.strategy", nullable=True),
         "pod_size": None if raw["pod_size"] is None else _int(raw["pod_size"], f"{f}.pod_size", 4, 8),
         "num": _int(raw["num"], f"{f}.num"),
         "den": _int(raw["den"], f"{f}.den", lo=0),
         "effective_n": _int(raw["effective_n"], f"{f}.effective_n", lo=0),
         "retrieved_at": _retrieved_at(raw["retrieved_at"], f"{f}.retrieved_at"),
         "eligibility_declared": _bool(raw["eligibility"]["declared"], f"{f}.eligibility.declared"),
         "eligibility_reason": raw["eligibility"]["reason_code"]}
    if s["eligibility_reason"] is not None:
        _str(s["eligibility_reason"], f"{f}.eligibility.reason_code")
    if ch in "UP" and not (0 <= s["num"] <= s["den"]):
        raise ValidationError(f"{f}: 0 <= num <= den verletzt")
    if s["effective_n"] > s["den"] and ch == "U":
        raise ValidationError(f"{f}: effective_n > den")
    if ch == "U":
        s["p_role"] = _num(raw["p_role"], f"{f}.p_role")
        if not (0 < s["p_role"] < 1):
            raise ValidationError(f"{f}.p_role muss in (0,1) liegen")
        _exact_keys(raw["p_role_provenance"],
                    {"taxonomy_version", "source", "snapshot_id"}, f"{f}.p_role_provenance")
        s["p_role_provenance"] = {k: _str(v, f"{f}.p_role_provenance.{k}")
                                  for k, v in raw["p_role_provenance"].items()}
        cb = raw["cohort_brackets"]
        if not isinstance(cb, list) or not cb:
            raise ValidationError(f"{f}.cohort_brackets: nicht-leere Liste erwartet")
        s["cohort_brackets"] = sorted({_int(v, f"{f}.cohort_brackets", 1, 5) for v in cb})
        _exact_keys(raw["selection_opportunity"],
                    {"denominator_complete", "card_was_selectable",
                     "absence_is_observed_zero", "proven"}, f"{f}.selection_opportunity")
        s["selection_opportunity"] = {k: _bool(v, f"{f}.selection_opportunity.{k}")
                                      for k, v in raw["selection_opportunity"].items()}
        s["explicit_row"] = _bool(raw["explicit_row"], f"{f}.explicit_row")
    elif ch == "P":
        for k in ("wins_with", "games_with", "wins_without", "games_without",
                  "distinct_decks", "distinct_pilots"):
            s[k] = _int(raw[k], f"{f}.{k}", lo=0)
        if s["wins_with"] > s["games_with"] or s["wins_without"] > s["games_without"]:
            raise ValidationError(f"{f}: wins > games")
        if (s["num"], s["den"], s["effective_n"]) != (
                s["wins_with"] + s["wins_without"],
                s["games_with"] + s["games_without"],
                min(s["games_with"], s["games_without"])):
            raise ValidationError(f"{f}: num/den/effective_n inkonsistent zu den Armen")
        share = raw["max_pilot_share"]
        s["max_pilot_share"] = None if share is None else _num(share, f"{f}.max_pilot_share")
        if s["max_pilot_share"] is not None and not (0 <= s["max_pilot_share"] <= 1):
            raise ValidationError(f"{f}.max_pilot_share muss in [0,1] liegen oder null")
        s["method"] = _str(raw["method"], f"{f}.method")
        s["quality_class_raw"] = raw["quality_class"]
        s["quality_class"] = canonical_id(raw["quality_class"], f"{f}.quality_class")
    else:  # Q
        s["assessment"] = _str(raw["assessment"], f"{f}.assessment")
        if s["assessment"] not in ASSESSMENT_Q and s["assessment"] not in ASSESSMENT_NOT_COUNTED:
            raise ValidationError(f"{f}.assessment: unbekannt {s['assessment']!r}")
        s["independence_group_raw"] = raw["independence_group"]
        s["independence_group"] = canonical_id(raw["independence_group"],
                                               f"{f}.independence_group")
        # q_i ist aus assessment abgeleitet (Audit-Trail), MENTION/LOOP_ONLY
        # haben kein q_i (None, nie 0).
        s["q_i"] = ASSESSMENT_Q.get(s["assessment"])
        if s["assessment"] in ASSESSMENT_Q:
            if (s["num"], s["den"], s["effective_n"]) != (
                    int(2 * ASSESSMENT_Q[s["assessment"]]), 2, 1):
                raise ValidationError(f"{f}: num/den/effective_n inkonsistent zu assessment")
        elif (s["den"], s["effective_n"]) != (2, 1):
            raise ValidationError(f"{f}: den/effective_n inkonsistent (Q: 2/1)")
    s["fingerprint"] = _hash({k: v for k, v in s.items()
                              if not k.endswith("_raw")})
    return s


# ---------------------------------------------------------- Kanalwerte

def _u_value(s, cfg: Config, selection_proven: bool):
    num_eff = s["num"] * s["effective_n"] / s["den"] if s["den"] else 0.0
    alpha = num_eff + cfg.u_prior * s["p_role"]
    beta = (s["effective_n"] - num_eff) + cfg.u_prior * (1 - s["p_role"])
    lo = _beta_quantile(0.025, alpha, beta)
    hi = _beta_quantile(0.975, alpha, beta)
    if lo > s["p_role"]:
        return min(1.0, (lo - s["p_role"]) / cfg.u_saturation), "POSITIVE", (lo, hi)
    if hi < s["p_role"] and selection_proven:
        return -min(1.0, (s["p_role"] - hi) / cfg.u_saturation), "NEGATIVE", (lo, hi)
    if selection_proven and lo <= s["p_role"] <= hi:
        return 0.0, "NEUTRAL", (lo, hi)
    return 0.0, "CENSORED_ZERO", (lo, hi)   # ADMISSIBLE, nie CONTRIBUTING


def _p_value(s, cfg: Config, q_p: float):
    lo, hi = _newcombe(s)
    d_star = lo if lo > 0 else hi if hi < 0 else 0.0
    value = q_p * _clip(-1.0, 1.0, d_star / cfg.p_scale)
    status = "POSITIVE" if value > 0 else "NEGATIVE" if value < 0 else "NEUTRAL"
    return value, status, (lo, hi)


# ---------------------------------------------------------------- evaluate

def evaluate(record, config: Config, manifest) -> dict:
    _validate_config(config)
    man = _validate_manifest(manifest, config)
    target = _validate_record(record, config)
    quality = {canonical_id(k, "quality_table"): float(v)
               for k, v in config.quality_table}
    signals = [_validate_signal(raw, i) for i, raw in enumerate(record["signals"])]

    for s in signals:
        s.update(observed=True, joined=False, admissible=False,
                 contributing=False, excluded=False, reason=None,
                 secondary_reasons=[], eligibility_mismatch=False,
                 value=None, status=None, interval=None, refs=[])
        # --- JOINED: exakter Kontext oder gar nicht, kein Diskont
        join_checks = [
            (s["oracle_id"] == target["card_oracle_id"]
             and s["digest"] == target["card_digest"], "NOT_JOINED_CARD"),
            (s["commander"] == target["commander_oracle_ids"], "NOT_JOINED_COMMANDER"),
            (s["bracket"] == target["bracket"], "NOT_JOINED_BRACKET"),
            (s["strategy"] == target["strategy"], "NOT_JOINED_STRATEGY"),
            (s["pod_size"] == target["pod_size"], "NOT_JOINED_POD"),
        ]
        failed = [code for ok, code in join_checks if not ok]
        # Snapshot-Integrität wird auch ungejoint geprüft (Lauf-Abbruch).
        entry = man["sources"].get(s["source"])
        if entry is not None:
            snap, msnap = s["snapshot"], entry["snapshot"]
            if snap["seq"] == msnap["seq"] and (snap["digest"] != msnap["digest"]
                                                or snap["id"] != msnap["id"]):
                raise SnapshotConflict(
                    f"{s['source']}: seq {snap['seq']} mit anderem Snapshot "
                    "als im Manifest (SNAPSHOT_CONFLICT)")
        if failed:
            # Grundcode-Reihenfolge: Join vor Eligibility. Ein nicht
            # gejointes Signal erreicht die Eligibility-Nachrechnung gar
            # nicht; NOT_JOINED_* wird nie durch ELIGIBILITY_MISMATCH
            # maskiert (declared bleibt im Audit-Trail sichtbar).
            s["reason"] = failed[0]
            s["join_reasons"] = failed
            continue
        s["joined"] = True
        # --- ADMISSIBLE: Manifest, Gates, Methode (nachgerechnet)
        reason = _admissibility(s, target, man, config, quality)
        admissible = reason is None
        if s["eligibility_declared"] != admissible:
            s["eligibility_mismatch"] = True
            if reason in _IDENTITY_REASONS:
                # Namensraum/Provenienz-Identität vor Eligibility (N18).
                s["reason"] = reason
                s["secondary_reasons"] = ["ELIGIBILITY_MISMATCH"]
            else:
                # Gate-Grund bei falscher Deklaration: ELIGIBILITY_MISMATCH
                # primär (fail closed), Gate-Grund als Sekundärgrund.
                s["reason"] = "ELIGIBILITY_MISMATCH"
                if reason is not None and reason != "ELIGIBILITY_MISMATCH":
                    s["secondary_reasons"] = [reason]
            continue
        if not admissible:
            s["reason"] = reason
            continue
        s["admissible"] = True

    _cross_channel_lineage(signals)
    channel = {ch: _channel_result(ch, signals, config, quality)
               for ch in ("U", "P", "Q")}

    contributions = {}
    for ch, weight in zip(("U", "P", "Q"), config.weights):
        if channel[ch]["contributing"]:
            contributions[ch] = weight * channel[ch]["value"]
    if not all(math.isfinite(v) for v in contributions.values()):
        # Endliche, aber extreme Sensitivitäts-Gewichte dürfen kein
        # inf/NaN-Ergebnis erzeugen (inf + -inf) — fail closed.
        raise ValidationError("config.weights: Beitrag nicht endlich "
                              "(Gewichte zu extrem)")
    h = target["h"]
    if not contributions:
        delta = g_roh = g = None
        g_status = "BLIND_ONLY"          # G=null, H getrennt — niemals G=H
    else:
        delta = _clip(-config.cap, config.cap, sum(contributions.values()))
        if h is None:
            g_roh = g = None
            g_status = "H_MISSING"
        else:
            g_roh = _clip(0.0, 100.0, h + delta)
            g = round5_half_up(g_roh)
            g_status = "COMPLETE" if len(contributions) == 3 else "PARTIAL"

    audit = sorted((_audit_entry(s) for s in signals),
                   key=lambda a: (a["channel"], a["source"], a["lineage"],
                                  a["snapshot"]["seq"], a["fingerprint"]))
    counts = {state: sum(1 for s in signals if s[state])
              for state in ("observed", "joined", "admissible", "contributing")}
    channel_counts = {
        ch: {state: sum(1 for s in signals
                         if s["channel"] == ch and s[state])
             for state in ("observed", "joined", "admissible", "contributing")}
        for ch in ("U", "P", "Q")}
    return _norm({
        "h": h, "u": channel["U"]["value"], "p": channel["P"]["value"],
        "q": channel["Q"]["value"],
        "contributions": contributions, "delta": delta,
        "g_roh": g_roh, "g": g, "g_status": g_status,
        "channel_status": {ch: channel[ch]["status"] for ch in channel},
        "mixed_sign": channel["Q"].get("mixed_sign", False),
        "state_counts": counts, "channel_state_counts": channel_counts,
        "signals": audit,
        "freeze_id": config.freeze_id,
        "config_hash": _hash(config.canonical()),
        "manifest_hash": _hash(_canonical_manifest(manifest)),
        "input_hash": _hash(_canonical_record(record)),
    })


def _canonical_record(record) -> dict:
    """Signalreihenfolge ist keine Information (Permutationsinvarianz N-21);
    jede inhaltliche Änderung inkl. Lineage ändert den Hash."""
    out = dict(record)
    out["signals"] = sorted(record["signals"], key=_canon_json)
    return out


def _canonical_manifest(manifest) -> dict:
    out = dict(manifest)
    out["sources"] = sorted(manifest["sources"], key=_canon_json)
    out["registries"] = {k: sorted(v) for k, v in manifest["registries"].items()}
    return out


def _admissibility(s, target, man, cfg: Config, quality):
    """None = ADMISSIBLE, sonst Grundcode. Setzt s['value'/'status'] vorläufig.
    Reihenfolge: Namensraum (N18) -> Manifest -> Snapshot -> Kanal-Gates."""
    if s["family"] != FAMILY_BY_CHANNEL[s["channel"]]:
        return "UNKNOWN_FAMILY"   # signal-lokal, andere Kanäle rechnen
    entry = man["sources"].get(s["source"])
    if entry is None:
        return "UNKNOWN_SOURCE"
    if entry["channel"] != s["channel"] or entry["family"] != s["family"]:
        return "UNKNOWN_FAMILY"
    if s["lineage"] not in man["registries"]["lineages"]:
        return "UNKNOWN_LINEAGE"
    snap, msnap = s["snapshot"], entry["snapshot"]
    if snap["seq"] < msnap["seq"]:
        return "INADMISSIBLE_SNAPSHOT_STALE"
    if snap["seq"] > msnap["seq"]:
        return "INADMISSIBLE_SNAPSHOT_UNFROZEN"
    ch = s["channel"]
    if ch == "U":
        # p_role stammt aus demselben Snapshot wie das Signal (§5.1):
        # Provenienz-Snapshot muss exakt der Signal-Snapshot sein.
        if s["p_role_provenance"]["snapshot_id"] != s["snapshot"]["id"]:
            return "P_ROLE_SNAPSHOT_MISMATCH"
        if s["cohort_brackets"] != [target["bracket"]]:
            return "INELIGIBLE_POOLED_BRACKET"
        if not s["explicit_row"]:
            return "MISSING_ROW"          # fehlende Zeile ist nie num=0
        if s["effective_n"] < cfg.u_min_effective_n:
            return "INSUFFICIENT_N"
        sel = s["selection_opportunity"]
        proven = (sel["denominator_complete"] and sel["card_was_selectable"]
                  and sel["absence_is_observed_zero"]
                  and entry["cohort_kind"] == "COMPLETE_LIST_COHORT")
        if sel["proven"] != proven:
            return "ELIGIBILITY_MISMATCH"  # Auswahlbeleg wird nachgerechnet
        s["selection_proven"] = proven
        s["value"], s["status"], s["interval"] = _u_value(s, cfg, proven)
    elif ch == "P":
        if s["method"] != "MATCHED_WINRATE" or entry["method"] != "MATCHED_WINRATE":
            return "DESCRIPTIVE_ONLY" if "CAST" in s["method"] or "LIBRARY" in s["method"] \
                else "METHOD_NOT_ADMISSIBLE"
        if s["games_with"] < cfg.p_min_games_per_arm \
                or s["games_without"] < cfg.p_min_games_per_arm:
            return "INSUFFICIENT_N"
        if s["distinct_decks"] < cfg.p_min_distinct_decks:
            return "INSUFFICIENT_DECKS"
        if s["distinct_pilots"] < cfg.p_min_distinct_pilots:
            return "INSUFFICIENT_PILOTS"
        if s["max_pilot_share"] is None or s["max_pilot_share"] > cfg.p_max_pilot_share:
            return "PILOT_CONCENTRATION"   # unbekannt ist nie ok
        if s["quality_class"] not in quality:
            return "UNKNOWN_QUALITY_CLASS"
        q_p = quality[s["quality_class"]]
        if q_p <= 0 or q_p > cfg.p_quality_cap:
            return "QUALITY_CAP_EXCEEDED"  # kein Clamping als Reparatur
        s["value"], s["status"], s["interval"] = _p_value(s, cfg, q_p)
    else:  # Q
        if s["independence_group"] not in man["registries"]["independence_groups"]:
            return "UNKNOWN_INDEPENDENCE_GROUP"
        if s["assessment"] in ASSESSMENT_NOT_COUNTED:
            return "ASSESSMENT_NOT_COUNTED"
        s["value"] = ASSESSMENT_Q[s["assessment"]]
        s["status"] = ("POSITIVE" if s["value"] > 0
                       else "NEGATIVE" if s["value"] < 0 else "NEUTRAL")
    return None


def _cross_channel_lineage(signals) -> None:
    """Gleiche kanonisierte Lineage in >1 Kanal: beide Beiträge raus."""
    by_lineage = {}
    for s in signals:
        if s["admissible"]:
            by_lineage.setdefault(s["lineage"], set()).add(s["channel"])
    crossed = {lin for lin, chs in by_lineage.items() if len(chs) > 1}
    for s in signals:
        if s["admissible"] and s["lineage"] in crossed:
            s["excluded"] = True
            s["reason"] = "LINEAGE_ACROSS_CHANNELS"


def _representative(cands):
    """Deterministisch, positionsunabhängig: Suffizienz, Seq, kleinste Source."""
    return sorted(cands, key=lambda s: (-s["effective_n"], -s["snapshot"]["seq"],
                                        s["source"], s["fingerprint"]))[0]


_INSUFFICIENCY_REASONS = {"INSUFFICIENT_N", "INSUFFICIENT_DECKS",
                          "INSUFFICIENT_PILOTS", "INSUFFICIENT_SOURCES"}


def _no_value_status(ch, signals, crossed: bool) -> str:
    """Kanalstatus ohne beitragenden Wert, differenziert nach der
    weitesten erreichten Stufe (nicht pauschal INSUFFICIENT):
    MISSING (kein Signal) / NOT_JOINED (keines gejoint) /
    INSUFFICIENT (gejoint, nur Mindest-n-Gates gerissen) /
    INADMISSIBLE (gejoint, anderer Zulässigkeitsgrund) /
    CONTRADICTORY (Lineage über Kanäle)."""
    mine = [s for s in signals if s["channel"] == ch]
    if crossed:
        return "CONTRADICTORY"
    if not mine:
        return "MISSING"
    joined = [s for s in mine if s["joined"]]
    if not joined:
        return "NOT_JOINED"
    # Sekundärgrund zählt mit: ELIGIBILITY_MISMATCH über einem
    # INSUFFICIENT_*-Gate bleibt der Sache nach Insuffizienz.
    codes = [{s["reason"], *s["secondary_reasons"]} for s in joined]
    if all(c & _INSUFFICIENCY_REASONS for c in codes):
        return "INSUFFICIENT"
    return "INADMISSIBLE"


def _channel_result(ch, signals, cfg: Config, quality) -> dict:
    cands = [s for s in signals
             if s["channel"] == ch and s["admissible"] and not s["excluded"]]
    crossed = any(s["channel"] == ch and s["excluded"] for s in signals)
    if ch == "Q":
        return _q_result(cands, cfg, signals, crossed)
    if not cands:
        return {"value": None, "status": _no_value_status(ch, signals, crossed),
                "contributing": False}
    # Dedup: konkordant = gleicher Status + überlappende Intervalle.
    concordant = all(
        a["status"] == b["status"]
        and a["interval"][0] <= b["interval"][1]
        and b["interval"][0] <= a["interval"][1]
        for a in cands for b in cands)
    if not concordant:
        for s in cands:
            s["reason"] = "CONTRADICTORY_DUPLICATE"
            s["refs"] = sorted(o["source"] for o in cands if o is not s)
        return {"value": None, "status": "CONTRADICTORY", "contributing": False}
    rep = _representative(cands)
    for s in cands:
        if s is not rep:
            s["reason"] = "DUPLICATE_CONCORDANT"
            s["refs"] = [rep["source"]]
    contributing = rep["status"] != "CENSORED_ZERO"
    rep["contributing"] = contributing
    if not contributing:
        rep["reason"] = "CENSORED_ZERO"
        return {"value": None, "status": "CENSORED_ZERO", "contributing": False}
    return {"value": rep["value"], "status": rep["status"], "contributing": True}


def _q_result(cands, cfg: Config, signals, crossed: bool) -> dict:
    # Eine Stimme je Unabhängigkeits-Einheit: Union über group/lineage/source.
    parent = list(range(len(cands)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(cands):
        for j, b in enumerate(cands):
            if i < j and (a["independence_group"] == b["independence_group"]
                          or a["lineage"] == b["lineage"]
                          or a["source"] == b["source"]):
                parent[find(i)] = find(j)
    groups = {}
    for i, s in enumerate(cands):
        groups.setdefault(find(i), []).append(s)
    voices, contradictory = [], False
    for members in groups.values():
        # Kein Neutral-Wildcard: NEUTRAL_EXPLICIT (q_i=0) ist ein echtes
        # Urteil, keine Wildcard, die per Source-Namen gegen +1/−1
        # gewinnt oder verliert. Verschiedene q_i in derselben
        # Unabhängigkeits-Einheit = Widerspruch (§10.1: verschiedene
        # Werte desselben Slots ⇒ CONTRADICTORY, kein Sieger);
        # nur identische q_i sind konkordante Duplikate.
        if len({m["value"] for m in members}) > 1:
            contradictory = True
            for m in members:
                m["reason"] = "CONTRADICTORY_DUPLICATE"
                m["refs"] = sorted(o["source"] for o in members if o is not m)
            continue
        rep = _representative(members)
        for m in members:
            if m is not rep:
                m["reason"] = "DUPLICATE_CONCORDANT"
                m["refs"] = [rep["source"]]
        voices.append(rep)
    if len(voices) < cfg.q_min_sources:
        # Differenziert: widersprüchliche Einheit / zu wenige Stimmen /
        # sonst nach erreichter Stufe (MISSING/NOT_JOINED/INADMISSIBLE).
        status = ("CONTRADICTORY" if contradictory or crossed
                  else "INSUFFICIENT_SOURCES" if voices
                  else _no_value_status("Q", signals, crossed))
        reason = "INSUFFICIENT_SOURCES" if voices else None
        for v in voices:
            v["reason"] = v["reason"] or reason
        return {"value": None, "status": status, "contributing": False,
                "mixed_sign": False}
    total = sum(v["value"] for v in voices)
    q = total / (len(voices) + cfg.q_shrinkage)     # t=1, Primärmodell
    for v in voices:
        v["contributing"] = True
    return {"value": q,
            "status": "POSITIVE" if q > 0 else "NEGATIVE" if q < 0 else "NEUTRAL",
            "contributing": True,
            "mixed_sign": any(v["value"] > 0 for v in voices)
            and any(v["value"] < 0 for v in voices)}


def _audit_entry(s) -> dict:
    """Audit-Trail je Signal: Zustand (4 Booleans + Höchstzustand),
    Grundcode (+ Sekundärgründe), q_i (Q, aus assessment; sonst None),
    Signalwert und Signalstatus (None, wenn nicht zulässig berechnet —
    nie 0 als Ersatz für unbekannt)."""
    state = ("CONTRIBUTING" if s["contributing"] else
             "ADMISSIBLE" if s["admissible"] else
             "JOINED" if s["joined"] else "OBSERVED")
    entry = {"channel": s["channel"], "source": s["source"],
             "source_raw": s["source_raw"], "family": s["family"],
             "family_raw": s["family_raw"], "lineage": s["lineage"],
             "lineage_raw": s["lineage_raw"], "snapshot": dict(s["snapshot"]),
             "observed": s["observed"], "joined": s["joined"],
             "admissible": s["admissible"], "contributing": s["contributing"],
             "state": state,
             "q_i": s.get("q_i"), "value": s["value"], "status": s["status"],
             "eligibility_declared": s["eligibility_declared"],
             "eligibility_mismatch": s["eligibility_mismatch"],
             "reason": s["reason"],
             "secondary_reasons": list(s["secondary_reasons"]),
             "refs": list(s["refs"]),
             "fingerprint": s["fingerprint"]}
    if s.get("join_reasons"):
        entry["join_reasons"] = list(s["join_reasons"])
    return entry

"""Studio answer builders for Chulane Rating v4.1 (4-layer architecture, #2108).

Provides ``pool_understanding_v4`` / ``with_understanding_v4`` and ``card_detail_v4`` strictly
under ``number_contract.URTEIL`` (never a tier-list sort key, never an index weight, never mixed
with prices, usage shares, or simulation outcomes).

Primary display decision (explicitly marked as exploratory calibration per Owner GO 2026-12-07):
* ``H_hol`` (panel median of ``G_hol`` in steps of 5, 0..100, scored after K1-K5 + N_risk) +
  descriptive zone ``band`` (S/A/B/C/D/F).
* ``N_risk`` shown as a separate risk badge/figure instead of double subtraction.
* Pre-registered ``G_ref`` / ``H_ref`` and anti-double-counting ``G_nodbl`` kept transparently
  in every card payload for full auditability.
* ``SPREAD_FLOOR = 8``, ``NOISE_GATE = 10`` (differences < 10 points are no reliable rank gap,
  grounded in cross-family Pilot P-B R3 MAD 6.1-6.8, n = 84); ``intervall`` remains ``None``.
* Panel independence of ``R3:24-58`` and retest (n = 93) stays honestly labelled ``UNKNOWN``.
* Archived rubric v2.1 (``understanding_field.py``) remains untouched.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final

from . import card_understanding_v4, number_contract
from .card_understanding import DatasetNotFoundError, UnderstandingDataError
from .card_understanding_v4 import UnderstandingV4Row
from .store import StudioStore

FIELD: Final = "kartenverstaendnis_v4"
NAME: Final = "Kartenverständnis v4.1 (Modellurteil)"
DATASET_COMMANDER: Final = card_understanding_v4.DATASET_COMMANDER
RATER_BRACKET: Final = "upgraded"
ID_PREFIX: Final = "kartenverstaendnis_v4:"
SPREAD_FLOOR: Final = 8
NOISE_GATE: Final = 10

NOT_VALIDATED: Final = "nicht gegen Spielergebnisse validiert"
NOT_STRENGTH: Final = (
    "Modellurteil aus dem Regeltext (Rubrik v4.1), keine Spielstärke; nicht sortierbar, "
    "kein Teil des Stärke-Index, keine Preis-/Nutzungs-/Simulations-Eingabe"
)
CALIBRATION_NOTE: Final = (
    "Explorative Kalibrationsentscheidung per Owner-Go 2026-12-07: Primärwert H_hol "
    "(Panel-Median von G_hol im 5er-Schritt nach strukturierter K1-K5+N_risk-Analyse) "
    "vermeidet die Doppelbestrafung (0,80*K3_neg + 0,18*N_risk); präregistriertes G_ref "
    "und entdoppeltes G_nodbl bleiben im Detailfenster erhalten."
)
PANEL_FAMILY_NOTE: Final = (
    "Panel aus 3 chargengetrennten Instanzen (hohe Stufe): R1:1-58, R2:1-58, R3:1-23 = Familie A; "
    "R3:24-58 und Retest (n/N = 93/922) wurden als Familienwechsel deklariert, tatsächliche "
    "Familien-Unabhängigkeit bleibt nach Abgleich mit Pilot P-B R3 (MAD 3,01 vs. 6,35) UNKNOWN."
)
CLAIMS_HEADING: Final = (
    "Regelclaims des Raters (Modellurteil, keine Regelaussage; Regelautorität XMage/CR)"
)
CLAIMS_NOTE: Final = (
    "80-Claim-Stichprobenaudit (n/N = 80 Claims) + blinder 13-Karten-Schiedslauf (M2, "
    "n/N = 13/922 Karten, 39/39 Ratings, 0 nicht-wörtliche Zitate; Spirit Mantle 2/3 CR 702.16b "
    "markiert, Refute 1/3 CR 101.2/608.2b immateriell)."
)

CRITERIA_NAMES: Final[dict[str, str]] = {
    "K1": "Kernwirkung im Slot & 4-Spieler-Tisch (0..100)",
    "K2": "Mana-Effizienz & Timing (0..100)",
    "K3": "Passung zu Chulane (-40..+40)",
    "K4": "Verlässlichkeit & Castability (0..100)",
    "K5": "Boden ohne Commander / Flexibilität (0..100)",
    "N_risk": "Deck-/Tisch-Risiko & Drawback (0..100, separat)",
}
RISK_LABELS: Final[dict[str, str]] = {
    "niedrig": "Risiko niedrig (0-20)",
    "mittel": "Risiko mittel (25-45)",
    "hoch": "Risiko hoch (50-65)",
    "sehr_hoch": "Risiko sehr hoch (70-100)",
}
BAND_LABELS: Final[dict[str, str]] = {
    "S": "Zone S (90-100, Kern/Pflicht)",
    "A": "Zone A (75-89, starker Stammplatz)",
    "B": "Zone B (60-74, guter Flex-Slot)",
    "C": "Zone C (45-59, Grenzbereich/Cut-Linie)",
    "D": "Zone D (25-44, schwach/Nische)",
    "F": "Zone F (0-24, unter Cut/Anti-Synergie)",
}
CONTEXT_LABELS: Final[dict[str, str]] = {
    "standalone": "Standalone-Modellurteil (ohne Sub-Paket)",
    "paket_abhaengig": "Sub-Paket-abhängig (ohne Paket bewertet)",
    "board_wipe": "Kartenklasse Board Wipe (getrennt vergleichen)",
    "land": "Kartenklasse Land (eigene Skala)",
}
SPAN_LABELS: Final[dict[str, str]] = {
    "scharf": "scharf (Spanne < 10)",
    "mittel": "mittel (Spanne 10-14)",
    "unscharf": "unscharf (Spanne >= 15)",
}
BUCKET_LABELS_DE: Final[dict[str, str]] = {
    "board_wipe": "Massenremoval",
    "bounce_engine": "Bounce-Motor",
    "card_advantage": "Kartenvorteil",
    "counterspell": "Gegenzauber",
    "land_ramp": "Land-Ramp",
    "lands": "Länder",
    "mana_dork": "Mana-Kreaturen",
    "mana_rock": "Mana-Artefakte",
    "payoff_token": "Token / Payoff",
    "protection": "Schutz",
    "removal": "Einzelremoval",
    "utility_flex": "Flex / Nützlichkeit",
}
PACKAGE_ROLE_LABELS_DE: Final[dict[str, str]] = {
    "core_enabler": "Kern-Enabler",
    "strong_payoff": "Starker Payoff",
    "moderate_boost": "Moderater Schub",
    "minimal_change": "Kaum Änderung",
}
STAGE2_ISOLATION_NOTE: Final = (
    "Isolierte blinde Schicht-2-Läufe in opaquen /tmp-Ordnern (Dateisystem-Grenze per Anweisung, "
    "keine OS-Sandbox; 0 Schema-Fehler, 0 Score-/Referenz-Leaks). 3/3 Kontext-Pässe und 16/24 "
    "BWS-Pässe meldeten run_command = 0; 8/24 BWS-Pässe schrieben fehlerfreie Ausgaben vor einer "
    "Kontingent-Pause vor Abschlussmeldung (Werkzeugzähler dort UNKNOWN). Familien-Unabhängigkeit "
    "zwischen Läufen = UNKNOWN; keine Spielstärke, keine Stufe, nicht gegen Partien validiert."
)

SPREAD_FIELD: Final[dict[str, object]] = {
    "kriterium": "H_hol",
    "mindestens": SPREAD_FLOOR,
    "kurz": f"±{SPREAD_FLOOR}",
    "einheit": "Punkte",
    "art": "Mindestwert der Einzelstreuung (intervall bleibt null)",
    "text": (
        f"mindestens ±{SPREAD_FLOOR} Punkte (Retest n/N = 93/922: G_hol-ICC 0,987, MAD 1,72; "
        "Fremdfamilien-Pilot P-B R3 n = 84: MAD 6,1-6,8; Familienstatus R3:24-58 = UNKNOWN)"
    ),
}
NOISE_GATE_FIELD: Final[dict[str, object]] = {
    "punkte": NOISE_GATE,
    "einheit": "Punkte",
    "text": (
        f"Unterschiede unter {NOISE_GATE} Punkten sind kein belastbarer Rangunterschied "
        "(Rauschgate aus Fremdfamilien-MAD 6,1-6,8 in Pilot P-B R3, n = 84)"
    ),
    "quelle": "docs/analysis-reports/rating_v4_1_festlegung_und_handover_20261207.md §1",
}


def cohort() -> str:
    return (
        f"{card_understanding_v4.DATASET_COMMANDER} · "
        f"Bracket {card_understanding_v4.DATASET_BRACKET} · 4 Spieler (Annahme der Rater)"
    )


def _source_text(row: UnderstandingV4Row) -> str:
    return (
        f"Rubrik {row['version']} ({row['rubric']}), Panel {row['n_rater']} Rater "
        f"(Familie R3:24-58 UNKNOWN), Primärwert H_hol (explorativ, Owner-Go 2026-12-07)"
    )


def primary_figure(
    card_id: str,
    row: UnderstandingV4Row,
    *,
    extra_notes: Sequence[str] = (),
) -> dict[str, object]:
    """Primary ``URTEIL`` number contract for ``H_hol`` (5-point step, ``intervall=None``)."""
    hints = [
        f"Rater-Vertrauen {row['confidence']} (Selbstauskunft)",
        f"Schärfe {SPAN_LABELS[row['G_hol_marke']]}",
        f"Risiko separat: N_risk {row['N_risk']:g} ({RISK_LABELS[row['n_risk_band']]})",
        CONTEXT_LABELS[row["context_mode"]],
        NOT_VALIDATED,
        *extra_notes,
    ]
    return number_contract.zahl(
        f"{ID_PREFIX}{card_id}",
        "H_hol Gesamturteil (0 bis 100, 5er-Schritt)",
        float(row["H_hol"]),
        klasse=number_contract.URTEIL,
        einheit="Punkte",
        quelle=_source_text(row),
        kohorte=cohort(),
        hinweise=hints,
    )


def risk_figure(card_id: str, row: UnderstandingV4Row) -> dict[str, object]:
    """Separate ``URTEIL`` number contract for ``N_risk`` (never double-subtracted in H_hol)."""
    return number_contract.zahl(
        f"{ID_PREFIX}{card_id}:N_risk",
        CRITERIA_NAMES["N_risk"],
        float(row["N_risk"]),
        klasse=number_contract.URTEIL,
        einheit="Punkte",
        quelle=_source_text(row),
        kohorte=cohort(),
        hinweise=[RISK_LABELS[row["n_risk_band"]], NOT_VALIDATED],
    )


def criterion_figure(card_id: str, row: UnderstandingV4Row, criterion: str) -> dict[str, object]:
    """``URTEIL`` number contract for a single v4.1 criterion (K1..K5, N_risk)."""
    return number_contract.zahl(
        f"{ID_PREFIX}{card_id}:{criterion}",
        f"{criterion} {CRITERIA_NAMES[criterion]}",
        float(row["scores"][criterion]),
        klasse=number_contract.URTEIL,
        einheit="Punkte",
        quelle=_source_text(row),
        kohorte=cohort(),
        hinweise=[NOT_VALIDATED],
    )


def _oracle_ids(store: StudioStore, card_ids: Sequence[str]) -> dict[str, str | None]:
    found: dict[str, str | None] = {}
    for start in range(0, len(card_ids), 500):
        chunk = list(card_ids[start : start + 500])
        marks = ",".join("?" for _ in chunk)
        for cid, oid in store.connection.execute(
            f"SELECT card_id, oracle_id FROM card WHERE card_id IN ({marks})",
            chunk,
        ):
            found[str(cid)] = str(oid) if oid else None
    return found


def _load_optional_overlays(
    context_addon: Mapping[str, Mapping[str, object]] | None,
    bws_fits: Mapping[str, Mapping[str, object]] | None,
) -> tuple[
    Mapping[str, Mapping[str, object]] | None,
    str | None,
    Mapping[str, Mapping[str, object]] | None,
    str | None,
]:
    ctx_err: str | None = None
    bws_err: str | None = None
    ctx_map = context_addon
    if ctx_map is None:
        try:
            ctx_map = card_understanding_v4.load_optional_json_map(
                card_understanding_v4.CONTEXT_SUMMARY_PATH, expected_key="cards"
            )
        except UnderstandingDataError as err:
            ctx_err = str(err)
            ctx_map = None
    bws_map = bws_fits
    if bws_map is None:
        try:
            bws_map = card_understanding_v4.load_optional_json_map(
                card_understanding_v4.BWS_SUMMARY_PATH, expected_key="cards"
            )
        except UnderstandingDataError as err:
            bws_err = str(err)
            bws_map = None
    return ctx_map, ctx_err, bws_map, bws_err


def _unavailable(reason: str, n_total: int) -> dict[str, object]:
    return {
        "verfuegbar": False,
        "grund": reason,
        "name": NAME,
        "version": card_understanding_v4.DATASET_VERSION,
        "kriterium": card_understanding_v4.PRIMARY_METRIC,
        "n_bewertet": 0,
        "n_gesamt": n_total,
        "herkunft": None,
        "zahlen": [],
        "karten": {},
    }


def _card_summary(
    row: UnderstandingV4Row,
    *,
    ctx_entry: Mapping[str, object] | None,
    bws_entry: Mapping[str, object] | None,
) -> dict[str, object]:
    arb = row["arbitration_review"]
    return {
        "H_hol": row["H_hol"],
        "band": row["band"],
        "band_text": BAND_LABELS[row["band"]],
        "G_hol_span": row["G_hol_span"],
        "G_hol_marke": row["G_hol_marke"],
        "N_risk": row["N_risk"],
        "n_risk_band": row["n_risk_band"],
        "n_risk_text": RISK_LABELS[row["n_risk_band"]],
        "H_ref": row["H_ref"],
        "G_ref": row["G_ref"],
        "G_nodbl": row["G_nodbl"],
        "konsistenz_delta": row["konsistenz_delta"],
        "konsistenz_flag_gt12": row["konsistenz_flag_gt12"],
        "context_mode": row["context_mode"],
        "context_text": CONTEXT_LABELS[row["context_mode"]],
        "subpackage_tags": list(row["subpackage_tags"]),
        "in_active_deck": row["in_active_deck"],
        "game_changer": row["game_changer"],
        "adjudiziert": row["adjudiziert"],
        "arbitration_decision": str(arb["decision"]) if arb else None,
        "arbitration_flagged_raters": [str(r) for r in raw_flagged]
        if (arb and isinstance((raw_flagged := arb.get("flagged_raters")), list))
        else [],
        "n_claim_audit_flags": len(row["claim_audit_flags"]),
        "context_addon": dict(ctx_entry) if ctx_entry is not None else None,
        "stage2_bws": dict(bws_entry) if bws_entry is not None else None,
    }


def pool_understanding_v4(
    store: StudioStore,
    card_ids: Sequence[str],
    commander: str,
    *,
    bracket: str | None = RATER_BRACKET,
    dataset: Mapping[str, UnderstandingV4Row] | None = None,
    context_addon: Mapping[str, Mapping[str, object]] | None = None,
    bws_fits: Mapping[str, Mapping[str, object]] | None = None,
) -> dict[str, object] | None:
    """Build the v4.1 pool understanding object (None for any commander except Chulane)."""
    expected = card_understanding_v4.DATASET_COMMANDER
    if commander.strip().casefold() != expected.casefold():
        return None
    ids = [str(cid) for cid in card_ids]
    n_total = len(ids)
    if bracket != RATER_BRACKET:
        return _unavailable(
            "Kartenverständnis v4.1 gilt für Bracket 3 (Einstellung „upgraded“), "
            f"die Anfrage nutzt {bracket!r}",
            n_total,
        )
    try:
        rows = card_understanding_v4.load_cached() if dataset is None else dataset
    except UnderstandingDataError as err:
        msg = (
            str(err)
            if isinstance(err, DatasetNotFoundError)
            else f"Datensatz Kartenverständnis v4.1 nicht lesbar: {err}"
        )
        return _unavailable(msg, n_total)

    ctx_map, ctx_err, bws_map, bws_err = _load_optional_overlays(context_addon, bws_fits)
    oracle = _oracle_ids(store, ids)
    figures: list[dict[str, object]] = []
    per_card: dict[str, dict[str, object]] = {}
    n_lands = 0
    n_wipes = 0
    n_pkg = 0
    for cid in ids:
        oid = oracle.get(cid)
        row = rows.get(oid) if oid else None
        if row is None or oid is None:
            continue
        extra: list[str] = []
        arb = row["arbitration_review"]
        if arb and arb.get("decision") == "keep_manual_flagged":
            extra.append("Schiedslauf M2: 2/3 Ratings mit Regelfehler markiert (kein Auto-Drop)")
        if row["claim_audit_flags"]:
            extra.append(f"Claim-Audit-Hinweis ({len(row['claim_audit_flags'])})")
        if row["context_mode"] == "land":
            n_lands += 1
        elif row["context_mode"] == "board_wipe":
            n_wipes += 1
        elif row["context_mode"] == "paket_abhaengig":
            n_pkg += 1
        figures.append(primary_figure(cid, row, extra_notes=extra))
        per_card[cid] = _card_summary(
            row,
            ctx_entry=ctx_map.get(oid) if ctx_map is not None else None,
            bws_entry=bws_map.get(oid) if bws_map is not None else None,
        )

    matched = len({oid for oid in oracle.values() if oid in rows})
    return {
        "verfuegbar": True,
        "grund": None,
        "name": NAME,
        "version": card_understanding_v4.DATASET_VERSION,
        "kriterium": card_understanding_v4.PRIMARY_METRIC,
        "n_bewertet": len(figures),
        "n_gesamt": n_total,
        "kohorte": cohort(),
        "herkunft": {
            "version": card_understanding_v4.DATASET_VERSION,
            "rubric": card_understanding_v4.DATASET_RUBRIC,
            "commander": card_understanding_v4.DATASET_COMMANDER,
            "bracket": card_understanding_v4.DATASET_BRACKET,
            "rows": len(rows),
            "matched": matched,
            "panel_status": PANEL_FAMILY_NOTE,
            "kalibration_hinweis": CALIBRATION_NOTE,
        },
        "streuung": SPREAD_FIELD,
        "rauschgate": NOISE_GATE_FIELD,
        "klassen_zaehlung": {
            "n_laender": n_lands,
            "n_board_wipes": n_wipes,
            "n_paket_abhaengig": n_pkg,
            "N": len(figures),
            "bezug": "bewertete Karten dieser Antwort",
        },
        "schicht2_status": {
            "context_addon_verfuegbar": ctx_map is not None,
            "context_addon_n": len(ctx_map) if ctx_map is not None else 0,
            "context_addon_fehler": ctx_err,
            "bws_verfuegbar": bws_map is not None,
            "bws_n": len(bws_map) if bws_map is not None else 0,
            "bws_n_buckets": len({str(v.get("bucket", "")) for v in bws_map.values()})
            if bws_map
            else 0,
            "bws_mean_split_half_spearman": _mean_split_half(bws_map),
            "bws_fehler": bws_err,
            "bucket_labels": dict(BUCKET_LABELS_DE),
            "package_role_labels": dict(PACKAGE_ROLE_LABELS_DE),
        },
        "zahlen": figures,
        "karten": per_card,
        "hinweis": NOT_STRENGTH,
    }


def with_understanding_v4(
    store: StudioStore,
    answer: Mapping[str, object],
    *,
    dataset: Mapping[str, UnderstandingV4Row] | None = None,
    context_addon: Mapping[str, Mapping[str, object]] | None = None,
    bws_fits: Mapping[str, Mapping[str, object]] | None = None,
) -> dict[str, object]:
    """Copy ``answer`` and add additive ``kartenverstaendnis_v4`` (Chulane only)."""
    out = dict(answer)
    commander = str(answer.get("commander", ""))
    raw_cards = answer.get("cards")
    card_ids = (
        [str(c["card_id"]) for c in raw_cards if isinstance(c, dict) and "card_id" in c]
        if isinstance(raw_cards, list)
        else []
    )
    settings = answer.get("settings")
    bracket = settings.get("bracket") if isinstance(settings, dict) else None
    field = pool_understanding_v4(
        store,
        card_ids,
        commander,
        bracket=str(bracket) if bracket is not None else None,
        dataset=dataset,
        context_addon=context_addon,
        bws_fits=bws_fits,
    )
    if field is not None:
        out[FIELD] = field
    return out


def card_detail_v4(
    store: StudioStore,
    card_id: str,
    commander: str,
    *,
    dataset: Mapping[str, UnderstandingV4Row] | None = None,
    context_addon: Mapping[str, Mapping[str, object]] | None = None,
    bws_fits: Mapping[str, Mapping[str, object]] | None = None,
) -> dict[str, object]:
    """Full v4.1 single-card detail payload for ``GET /api/cards/{card_id}/understanding/v4``."""
    found = store.connection.execute(
        "SELECT oracle_id, oracle_name, type_line FROM card WHERE card_id = ?",
        (card_id,),
    ).fetchone()
    if found is None:
        raise KeyError(card_id)
    if commander.strip().casefold() != card_understanding_v4.DATASET_COMMANDER.casefold():
        return {
            "verfuegbar": False,
            "anzeigen": False,
            "grund": (
                f"Kartenverständnis v4.1 gibt es nur für "
                f"{card_understanding_v4.DATASET_COMMANDER}, nicht für {commander}"
            ),
            "name": NAME,
            "version": card_understanding_v4.DATASET_VERSION,
        }
    oracle_id = str(found[0]) if found[0] else None
    card_name = str(found[1])
    base: dict[str, object] = {
        "verfuegbar": True,
        "anzeigen": True,
        "grund": None,
        "name": NAME,
        "version": card_understanding_v4.DATASET_VERSION,
        "card_id": card_id,
        "karte": card_name,
        "kohorte": cohort(),
        "hinweis": f"{NOT_STRENGTH}; {NOT_VALIDATED}",
        "kalibration_hinweis": CALIBRATION_NOTE,
        "panel_hinweis": PANEL_FAMILY_NOTE,
        "streuung": SPREAD_FIELD,
        "rauschgate": NOISE_GATE_FIELD,
    }
    try:
        rows = card_understanding_v4.load_cached() if dataset is None else dataset
    except UnderstandingDataError as err:
        return base | {
            "verfuegbar": False,
            "grund": f"Datensatz Kartenverständnis v4.1 nicht lesbar: {err}",
        }
    row = rows.get(oracle_id) if oracle_id else None
    ctx_map, ctx_err, bws_map, bws_err = _load_optional_overlays(context_addon, bws_fits)
    coverage = {
        crit: {
            "n": len(rows),
            "N": len(rows),
            "bezug": "Zeilen des v4.1-Datensatzes (mit Wert / gesamt)",
        }
        for crit in card_understanding_v4.CRITERIA
    }
    if row is None or oracle_id is None:
        return base | {
            "bewertet": False,
            "herkunft": {
                "version": card_understanding_v4.DATASET_VERSION,
                "rubric": card_understanding_v4.DATASET_RUBRIC,
                "n_rater": None,
            },
            "primaer": None,
            "risiko": None,
            "referenz_formeln": None,
            "kontext": None,
            "kriterien": [
                {
                    "kriterium": crit,
                    "name": CRITERIA_NAMES[crit],
                    "zahl": None,
                    "notiz": None,
                    "einzelrater": None,
                }
                for crit in card_understanding_v4.CRITERIA
            ],
            "begruendung": None,
            "unsicherheit": None,
            "vertrauen": None,
            "regelclaims": [],
            "regelclaims_titel": CLAIMS_HEADING,
            "regelclaims_hinweis": CLAIMS_NOTE,
            "schiedslauf": None,
            "claim_audit_befunde": [],
            "schicht2_kontext": None,
            "schicht2_bws": None,
            "schicht2_fehler": {"context_addon": ctx_err, "bws": bws_err},
            "abdeckung": coverage,
        }

    criteria = [
        {
            "kriterium": crit,
            "name": CRITERIA_NAMES[crit],
            "zahl": criterion_figure(card_id, row, crit),
            "notiz": row["notes"].get(crit) or None,
            "einzelrater": {
                r: row["rater_scores"][r][crit] for r in card_understanding_v4.PANEL_RATERS
            },
        }
        for crit in card_understanding_v4.CRITERIA
    ]
    ctx_entry = ctx_map.get(oracle_id) if ctx_map is not None else None
    bws_entry = bws_map.get(oracle_id) if bws_map is not None else None
    return base | {
        "bewertet": True,
        "herkunft": {
            "version": row["version"],
            "rubric": row["rubric"],
            "n_rater": row["n_rater"],
            "n_rater_pre": row["n_rater_pre"],
            "representative_rater": row["representative_rater"],
            "rater_tier": row["rater_tier"],
            "schicht": row["schicht"],
        },
        "primaer": {
            "kriterium": "H_hol",
            "zahl": primary_figure(card_id, row),
            "band": row["band"],
            "band_text": BAND_LABELS[row["band"]],
            "einzelrater": dict(row["G_hol_raters"]),
            "spannweite": row["G_hol_span"],
            "marke": row["G_hol_marke"],
            "marke_text": SPAN_LABELS[row["G_hol_marke"]],
        },
        "risiko": {
            "kriterium": "N_risk",
            "zahl": risk_figure(card_id, row),
            "band": row["n_risk_band"],
            "band_text": RISK_LABELS[row["n_risk_band"]],
            "einzelrater": {
                r: row["rater_scores"][r]["N_risk"] for r in card_understanding_v4.PANEL_RATERS
            },
        },
        "referenz_formeln": {
            "G_ref": row["G_ref"],
            "H_ref": row["H_ref"],
            "band_ref": row["band_ref"],
            "G_ref_pre": row["G_ref_pre"],
            "G_raw": row["G_raw"],
            "G_nodbl": row["G_nodbl"],
            "konsistenz_delta": row["konsistenz_delta"],
            "konsistenz_flag_gt12": row["konsistenz_flag_gt12"],
            "rater_G_ref": dict(row["rater_G_ref"]),
            "spannweite": row["spannweite"],
            "spannweite_pre": row["spannweite_pre"],
            "sd": row["sd"],
            "marke": row["marke"],
            "vetoes": list(row["vetoes"]),
        },
        "kontext": {
            "mode": row["context_mode"],
            "text": CONTEXT_LABELS[row["context_mode"]],
            "subpackage_tags": list(row["subpackage_tags"]),
            "in_active_deck": row["in_active_deck"],
            "game_changer": row["game_changer"],
            "art": row["art"],
            "main_role": row["main_role"],
            "roles": list(row["roles"]),
        },
        "kriterien": criteria,
        "begruendung": row["reason"],
        "unsicherheit": row["uncertainty"],
        "vertrauen": row["confidence"],
        "regelclaims": list(row["rule_claims"]),
        "regelclaims_titel": CLAIMS_HEADING,
        "regelclaims_hinweis": CLAIMS_NOTE,
        "schiedslauf": {
            "adjudiziert": row["adjudiziert"],
            "dropped_raters": list(row["dropped_raters"]),
            "adjudication_note": row["adjudication_note"],
            "review": dict(row["arbitration_review"]) if row["arbitration_review"] else None,
        },
        "claim_audit_befunde": list(row["claim_audit_flags"]),
        "schicht2_kontext": dict(ctx_entry) if ctx_entry is not None else None,
        "schicht2_bws": dict(bws_entry) if bws_entry is not None else None,
        "schicht2_fehler": {"context_addon": ctx_err, "bws": bws_err},
        "abdeckung": coverage,
    }


def _mean_split_half(bws_map: Mapping[str, Mapping[str, object]] | None) -> float | None:
    if not bws_map:
        return None
    by_bucket: dict[str, float] = {}
    for entry in bws_map.values():
        bname = str(entry.get("bucket", ""))
        rho = entry.get("split_half_spearman")
        if bname and isinstance(rho, int | float) and not isinstance(rho, bool):
            by_bucket[bname] = float(rho)
    if not by_bucket:
        return None
    return round(sum(by_bucket.values()) / len(by_bucket), 4)


def _card_ids_by_oracle(store: StudioStore, oracle_ids: Sequence[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    unique = sorted({oid for oid in oracle_ids if oid})
    for start in range(0, len(unique), 500):
        chunk = unique[start : start + 500]
        marks = ",".join("?" for _ in chunk)
        for card_id, oracle_id in store.connection.execute(
            f"SELECT card_id, oracle_id FROM card WHERE oracle_id IN ({marks}) ORDER BY card_id",
            chunk,
        ):
            if oracle_id:
                found.setdefault(str(oracle_id), str(card_id))
    return found


def stage2_overview_v4(
    store: StudioStore,
    commander: str,
    *,
    bws_doc: Mapping[str, object] | None = None,
    ctx_doc: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Full Stage-2 payload (12-bucket PRePair BWS fits + 23-card Clue/Token Context Add-On).

    Only returned for Chulane (``anzeigen: false`` for every other commander).
    """
    expected = card_understanding_v4.DATASET_COMMANDER
    if commander.strip().casefold() != expected.casefold():
        return {
            "verfuegbar": False,
            "anzeigen": False,
            "grund": f"Schicht-2-Auswertung v4.1 gibt es nur für {expected}, nicht für {commander}",
            "name": NAME,
            "version": card_understanding_v4.DATASET_VERSION,
        }

    bws_err: str | None = None
    ctx_err: str | None = None
    bws_raw = bws_doc
    if bws_raw is None:
        try:
            bws_raw = card_understanding_v4.load_optional_json(
                card_understanding_v4.BWS_FITS_PATH,
                expected_schema="rating-v4-stage2-bws-fit-1",
            )
        except UnderstandingDataError as err:
            bws_err = str(err)
            bws_raw = None

    ctx_raw = ctx_doc
    if ctx_raw is None:
        try:
            ctx_raw = card_understanding_v4.load_optional_json(
                card_understanding_v4.CONTEXT_SUMMARY_PATH,
                expected_schema="rating-v4-stage2-context-summary-1",
            )
        except UnderstandingDataError as err:
            ctx_err = str(err)
            ctx_raw = None

    all_oids: list[str] = []
    raw_buckets = bws_raw.get("buckets") if isinstance(bws_raw, Mapping) else None
    if isinstance(raw_buckets, Mapping):
        for bdata in raw_buckets.values():
            if isinstance(bdata, Mapping) and isinstance(bdata.get("cards"), list):
                for c in bdata["cards"]:
                    if isinstance(c, Mapping) and c.get("oracle_id"):
                        all_oids.append(str(c["oracle_id"]))
    raw_ctx_cards = ctx_raw.get("cards") if isinstance(ctx_raw, Mapping) else None
    if isinstance(raw_ctx_cards, Mapping):
        all_oids.extend(str(oid) for oid in raw_ctx_cards)

    oid_to_cid = _card_ids_by_oracle(store, all_oids)

    buckets_out: list[dict[str, object]] = []
    rhos: list[float] = []
    total_cards = 0
    total_tuples = 0
    total_pairs = 0
    total_passes = 0
    if isinstance(raw_buckets, Mapping):
        for bname in sorted(raw_buckets.keys()):
            bdata = raw_buckets[bname]
            if not isinstance(bdata, Mapping):
                bws_err = f"Ungültiger Bucket-Eintrag für {bname!r}"
                buckets_out = []
                rhos = []
                total_cards = total_tuples = total_pairs = total_passes = 0
                break
            rho_raw = bdata.get("split_half_spearman")
            rho: float | None = None
            if rho_raw is not None:
                if isinstance(rho_raw, int | float) and not isinstance(rho_raw, bool):
                    rho = float(rho_raw)
                    rhos.append(rho)
                else:
                    bws_err = f"Ungültiges split_half_spearman in Bucket {bname!r}"
                    buckets_out = []
                    rhos = []
                    total_cards = total_tuples = total_pairs = total_passes = 0
                    break
            raw_bucket_cards = bdata.get("cards", [])
            if not isinstance(raw_bucket_cards, list):
                bws_err = f"Ungültige Kartenliste in Bucket {bname!r}"
                buckets_out = []
                rhos = []
                total_cards = total_tuples = total_pairs = total_passes = 0
                break
            cards_list: list[dict[str, object]] = []
            bad_card = False
            for c in raw_bucket_cards:
                if not isinstance(c, Mapping) or not isinstance(c.get("oracle_id"), str):
                    bad_card = True
                    break
                oid = str(c["oracle_id"])
                cards_list.append({**dict(c), "card_id": oid_to_cid.get(oid)})
            raw_nc = bdata.get("n_cards", len(cards_list))
            raw_nt = bdata.get("n_tuples", 0)
            raw_np = bdata.get("n_implied_pairs", 0)
            raw_passes = bdata.get("passes_present", [])
            if (
                bad_card
                or not isinstance(raw_nc, int)
                or isinstance(raw_nc, bool)
                or not isinstance(raw_nt, int)
                or isinstance(raw_nt, bool)
                or not isinstance(raw_np, int)
                or isinstance(raw_np, bool)
                or not isinstance(raw_passes, list)
            ):
                bws_err = f"Ungültige Kennzahlen in Bucket {bname!r}"
                buckets_out = []
                rhos = []
                total_cards = total_tuples = total_pairs = total_passes = 0
                break
            n_cards = raw_nc
            n_tuples = raw_nt
            n_pairs = raw_np
            passes = list(raw_passes)
            total_cards += n_cards
            total_tuples += n_tuples
            total_pairs += n_pairs
            total_passes += len(passes)
            buckets_out.append(
                {
                    "bucket": str(bname),
                    "label": BUCKET_LABELS_DE.get(str(bname), str(bname)),
                    "n_cards": n_cards,
                    "passes_present": passes,
                    "n_tuples": n_tuples,
                    "n_implied_pairs": n_pairs,
                    "split_half_spearman": rho,
                    "cards": cards_list,
                }
            )

    def _ctx_sort_num(rec: Mapping[str, object], key: str) -> float:
        val = rec.get(key, 0.0)
        if isinstance(val, int | float) and not isinstance(val, bool):
            return float(val)
        raise TypeError(f"non-numeric {key!r}")

    ctx_cards_out: list[dict[str, object]] = []
    if isinstance(raw_ctx_cards, Mapping):
        try:
            for oid, rec in raw_ctx_cards.items():
                if not isinstance(rec, Mapping):
                    raise TypeError(f"invalid context entry for {oid!r}")
                dep = str(rec.get("depends_on_package", ""))
                _ctx_sort_num(rec, "delta_H_ctx_vs_standalone")
                _ctx_sort_num(rec, "H_ctx_median")
                ctx_cards_out.append(
                    {
                        **dict(rec),
                        "oracle_id": str(oid),
                        "card_id": oid_to_cid.get(str(oid)),
                        "depends_label": PACKAGE_ROLE_LABELS_DE.get(dep, dep),
                    }
                )
            ctx_cards_out.sort(
                key=lambda x: (
                    -_ctx_sort_num(x, "delta_H_ctx_vs_standalone"),
                    -_ctx_sort_num(x, "H_ctx_median"),
                    str(x.get("card", "")),
                )
            )
        except (KeyError, TypeError, ValueError) as exc:
            ctx_cards_out = []
            ctx_err = f"Ungültiges Kontext-Add-on: {exc}"

    raw_ctx_passes = ctx_raw.get("n_passes", 0) if isinstance(ctx_raw, Mapping) else 0
    if isinstance(raw_ctx_passes, int) and not isinstance(raw_ctx_passes, bool):
        ctx_n_passes = raw_ctx_passes
    else:
        ctx_cards_out = []
        ctx_n_passes = 0
        ctx_err = "Ungültiges Feld n_passes im Kontext-Add-on"

    available = bool(buckets_out or ctx_cards_out)
    return {
        "verfuegbar": available,
        "anzeigen": True,
        "grund": None if available else (bws_err or ctx_err or "Keine Schicht-2-Daten gefunden"),
        "name": NAME,
        "version": card_understanding_v4.DATASET_VERSION,
        "klasse": number_contract.URTEIL,
        "kohorte": cohort(),
        "hinweis": f"{NOT_STRENGTH}; {NOT_VALIDATED}",
        "isolation_hinweis": STAGE2_ISOLATION_NOTE,
        "rauschgate": NOISE_GATE_FIELD,
        "bws": {
            "verfuegbar": bool(buckets_out),
            "fehler": bws_err,
            "prior": bws_raw.get("prior") if isinstance(bws_raw, Mapping) else None,
            "bootstrap_draws": bws_raw.get("bootstrap_draws")
            if isinstance(bws_raw, Mapping)
            else None,
            "n_buckets": len(buckets_out),
            "n_cards": total_cards,
            "n_passes": total_passes,
            "n_tuples": total_tuples,
            "n_implied_pairs": total_pairs,
            "n_buckets_mit_split_half": len(rhos),
            "mean_split_half_spearman": round(sum(rhos) / len(rhos), 4) if rhos else None,
            "buckets": buckets_out,
        },
        "context_addon": {
            "verfuegbar": bool(ctx_cards_out),
            "fehler": ctx_err,
            "package": ctx_raw.get("package") if isinstance(ctx_raw, Mapping) else None,
            "n_cards": len(ctx_cards_out),
            "n_passes": ctx_n_passes,
            "n_in_active_deck": sum(1 for c in ctx_cards_out if c.get("in_active_deck") is True),
            "cards": ctx_cards_out,
        },
    }

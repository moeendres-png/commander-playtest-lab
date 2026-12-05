"""Tests of the v4 pilot evaluation (Refs #2108) with synthetic data only.

No real rater output is read: every run folder is built in ``tmp_path``. The synthetic pilot has
the plan's shape: 6 chunks of 15 non-anchor cards plus 4 hidden anchor places (19 cards), 90
non-anchor cards in the plan's strata (FM1 8, FM2 6, FM3 4, twins 6, top 8, border 14, lands 10,
control 20, hard 8, barely fair 6), 10 anchor cards placed 2 or 3 times, raters A/B/C with their
own order and rater X on the same chunks. Rater values are the true values plus small noise, so the
clean run meets every Muss gate; each mutation test changes one thing. Boundary values are tested on
the gate functions with hand-built inputs, next to the expected numbers.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import random
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "analysis" / "rating_v4_eval.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("rating_v4_eval", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["rating_v4_eval"] = module
    spec.loader.exec_module(module)
    return module


ev = _load()
PANEL = ("A", "B", "C")
RATERS = ("A", "B", "C", "X")
CRIT = ("E", "F", "T", "R", "K", "N")
SENTINEL = "SENTINEL-MODEL-XYZ-0"
DRAWS = 200
SHAPE = (
    ("FM1", 8), ("FM2", 6), ("FM3", 4), ("zwillinge", 6), ("spitze", 8),
    ("grenz", 14), ("laender", 10), ("kontrolle", 20), ("schwer", 8), ("kaum_fair", 6),
)  # fmt: skip
OK, FAIL, UNKNOWN = "erfuellt", "verfehlt", "unbekannt"
MUSS_A = ("S1", "S2a", "S2b", "S3", "S5", "S6", "S8", "S9", "K1", "FM")
TWIN_BASE = {"E": 40, "F": 50, "T": 30, "R": 20, "K": 10, "N": 20}  # H_ref 31.0


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def clip5(v: int) -> int:
    return max(0, min(100, v))


def h_ref(v: dict[str, int]) -> float:
    return float(ev.v3.h_ref({c: float(x) for c, x in v.items() if c in CRIT}))


class Lab:
    """One synthetic pilot stage (P-A or P-B) on disk."""

    def __init__(
        self, root: Path, mp: pytest.MonkeyPatch, phase: str = "pilot_a", *,
        truth_seed: int = 7, noise_seed: int = 11, chunk_seed: int = 3,
        raters: tuple[str, ...] = RATERS,
    ) -> None:  # fmt: skip
        self.root, self.mp, self.phase, self.raters = root, mp, phase, raters
        self.noise_seed, self.chunk_seed = noise_seed, chunk_seed
        root.mkdir(parents=True, exist_ok=True)
        self.inputs, self.rater = root / "inputs", root / "rater"
        self.inputs.mkdir()
        self.rater.mkdir()
        rng = random.Random(truth_seed)
        self.plain: list[str] = []
        self.cards: dict[str, dict[str, Any]] = {}
        self.true: dict[str, dict[str, int]] = {}
        pair_true: dict[int, dict[str, int]] = {}
        for schicht, n in SHAPE:
            for i in range(n):
                o = f"{schicht.lower()}{i:02d}"
                self.plain.append(o)
                art = (
                    "land"
                    if schicht == "laender"
                    else ("kreatur" if (i // 2) % 2 == 0 else "nicht_kreatur")
                )
                card: dict[str, Any] = {"card": f"Card {o}", "art": art, "schicht": schicht, "anker": None}  # fmt: skip
                t = self._true(schicht, rng)
                if schicht == "zwillinge":
                    card["paar"] = i // 2 + 1
                    t = pair_true.setdefault(i // 2 + 1, t)
                self.cards[o] = card
                self.true[o] = dict(t)
        self.anchors = [f"a{i}" for i in range(10)]
        for i, o in enumerate(self.anchors):
            land = i >= 8
            t = {c: 5 * rng.randint(3, 17) for c in ("E", "F", "T", "R", "K")}
            t["N"] = 5 * rng.randint(0, 8)
            self.true[o] = t
            keys = ("E", "F", "R", "N") if land else CRIT
            self.cards[o] = {
                "card": f"Anchor {o}", "art": "land" if land else "nicht_kreatur",
                "schicht": "anker",
                "anker": {"satz": "alt" if i < 5 else "neu", "zeilen": {c: t[c] for c in keys}},
            }  # fmt: skip
        ids = list(self.plain)
        random.Random(chunk_seed).shuffle(ids)
        self.chunks: list[dict[str, Any]] = []
        for k in range(1, 7):
            members = ids[(k - 1) * 15 : k * 15] + [
                self.anchors[((k - 1) * 4 + j) % 10] for j in range(4)
            ]
            order, eing = {}, {}
            for x, r in enumerate(raters):
                o = list(members)
                random.Random(20261127 + x + 100 * chunk_seed).shuffle(o)
                order[r] = o
                eing[r] = ""
            self.chunks.append({"k": k, "karten": members, "reihenfolge": order, "eingabe": eing})
        self.values: dict[tuple[str, str, int], dict[str, int]] = {}
        self.hooks: list[Callable[[str, str, int, dict[str, int]], None]] = []
        self.line_hook: dict[tuple[str, int], Callable[[list[str]], list[str]]] = {}
        self.note: dict[tuple[str, str, int], str] = {}
        self.meta_over: dict[tuple[str, int], dict[str, Any]] = {}
        self.skip_files: set[str] = set()
        self.run_log_override: dict[str, Any] = {}
        self.sums = root / "SHA256SUMS"
        self.manifest = root / "manifest.json"

    @staticmethod
    def _true(schicht: str, rng: random.Random) -> dict[str, int]:
        def pick(lo: int, hi: int) -> int:
            return 5 * rng.randint(lo, hi)

        if schicht == "FM1":
            return {
                "E": pick(4, 7),
                "F": pick(5, 8),
                "T": 20,
                "R": pick(4, 7),
                "K": pick(0, 3),
                "N": pick(2, 6),
            }
        if schicht == "FM2":
            return {
                "E": pick(6, 9),
                "F": pick(6, 10),
                "T": pick(2, 6),
                "R": pick(6, 9),
                "K": pick(0, 4),
                "N": pick(2, 5),
            }
        if schicht == "FM3":
            return {
                "E": pick(8, 12),
                "F": pick(8, 12),
                "T": pick(2, 6),
                "R": pick(8, 12),
                "K": pick(4, 8),
                "N": pick(0, 3),
            }
        if schicht == "spitze":
            return {
                "E": pick(14, 19),
                "F": pick(14, 19),
                "T": pick(10, 16),
                "R": pick(14, 19),
                "K": pick(10, 16),
                "N": pick(0, 3),
            }
        if schicht == "zwillinge":
            return dict(TWIN_BASE)
        if schicht == "kontrolle":  # E and F >= 35 so a control shift of 40 stays inside 0..100
            return {"E": pick(7, 17), "F": pick(7, 17), "T": pick(3, 17), "R": pick(3, 17), "K": pick(3, 17), "N": pick(0, 8)}  # fmt: skip
        t = {c: pick(3, 17) for c in ("E", "F", "T", "R", "K")}
        t["N"] = pick(0, 8)
        return t

    # ---------------------------------------------------------------- writing
    def make_values(self) -> None:
        noise = random.Random(self.noise_seed)
        for ch in self.chunks:
            for o in ch["karten"]:
                for r in self.raters:
                    v = {c: clip5(self.true[o][c] + 5 * noise.choice((-1, 0, 0, 1))) for c in CRIT}
                    v["H"] = clip5(5 * round(h_ref(v) / 5))
                    for hook in self.hooks:
                        hook(r, o, ch["k"], v)
                    self.values[(r, o, ch["k"])] = v

    def build(self) -> None:
        self.make_values()
        files: dict[str, str] = {}
        for name, text in (("output_schema_v4.json", "{}\n"), ("v4_rater_instructions.md", "Rate.\n"),
                           ("GUIDE_v4.md", "Guide.\n")):  # fmt: skip
            (self.inputs / name).write_text(text, encoding="utf-8")
            files[name] = _sha(self.inputs / name)
        for ch in self.chunks:
            k = ch["k"]
            for r in self.raters:
                p = self.inputs / f"v4_input_{self.phase}_{k}_{r}.jsonl"
                p.write_text("".join(json.dumps({"seq": i, "oracle_id": o, "card": self.cards[o]["card"],
                                                 "card_block": f"Name: {self.cards[o]['card']}\nOracle text: draw a card"}) + "\n"
                                     for i, o in enumerate(ch["reihenfolge"][r], 1)), encoding="utf-8")  # fmt: skip
                files[p.name] = _sha(p)
                ch["eingabe"][r] = p.name
                self.write_output(r, k)
        man = {"schema": "rating-v4-manifest-1", "phase": self.phase, "dateien": files,
               "karten": self.cards, "chargen": self.chunks}  # fmt: skip
        self.manifest.write_text(json.dumps(man, sort_keys=True), encoding="utf-8")
        self.mp.setitem(ev.PINNED_MANIFEST_SHA256, self.phase, _sha(self.manifest))
        self.sums.write_text(
            "".join(f"{_sha(p)}  {p.name}\n" for p in sorted(self.rater.iterdir())),
            encoding="utf-8",
        )

    def write_output(self, r: str, k: int) -> None:
        ch = self.chunks[k - 1]
        lines = []
        for o in ch["reihenfolge"][r]:
            row = {"oracle_id": o, "reason": "Plain text about the card.", "confidence": "high",
                   "uncertainty": "", "rule_claims": [{"quote": "draw a card", "interaction": "other",
                                                       "claim": f"draws a card ({o})", "basis": "card_text"}],
                   "pattern_check": []}  # fmt: skip
            lines.append(json.dumps(row))
            v = self.values[(r, o, k)]
            for c in (*CRIT, "H"):
                note = self.note.get((r, o, k), "fits")
                lines.append(json.dumps({"criterion": c, "note": note, "value": v[c]}))
        hook = self.line_hook.get((r, k))
        if hook:
            lines = hook(lines)
        meta = {"agent_id": f"agent-{r}-{k}", "werkzeuge": 8, "dauer_s": 120.5,
                "frisch_wiederholt": False, "guard_verstoss": False}  # fmt: skip
        meta.update(self.meta_over.get((r, k), {}))
        for name, text in (
            (f"v4_output_{r}_{k}.jsonl", "".join(x + "\n" for x in lines)),
            (f"v4_meta_{r}_{k}.json", json.dumps(meta) + "\n"),
        ):
            if name not in self.skip_files:
                (self.rater / name).write_text(text, encoding="utf-8")

    def freeze_again(self, r: str, k: int) -> None:
        """A repeat of one instance: rewrite its files and append their hashes (the last one counts)."""
        self.write_output(r, k)
        with self.sums.open("a", encoding="utf-8") as fh:
            for name in (f"v4_output_{r}_{k}.jsonl", f"v4_meta_{r}_{k}.json"):
                fh.write(f"{_sha(self.rater / name)}  {name}\n")

    def paths(self) -> Any:
        return ev.PhasePaths(self.manifest, self.inputs, self.rater, self.sums)

    def run_log_part(self) -> dict[str, dict[str, str]]:
        return {f"{r}:{ch['k']}": {"modell_id": SENTINEL, "stufe": "gross", "version": SENTINEL + "-v1",
                                   "aufwand": "high", "a2_verstoesse_frueher": 0}
                for ch in self.chunks for r in self.raters}  # fmt: skip

    def write_old(self, shift: Callable[[str, dict[str, float]], None] | None = None) -> Path:
        """Synthetic pooled old ratings for every plain card; pins the file for POOLED_SHA256."""
        rows = []
        for o in self.plain:
            t = self.true[o]
            crit = {c: float(t[c]) for c in ("E", "F", "T", "R", "K")}
            crit["D"] = 100.0 - t["N"]
            if shift:
                shift(o, crit)
            rows.append(
                {"oracle_id": o, "card": self.cards[o]["card"], "teilkriterien_gepoolt": crit}
            )
        path = self.root / "pooled.jsonl"
        path.write_text(
            "".join(json.dumps(x, sort_keys=True) + "\n" for x in rows), encoding="utf-8"
        )
        self.mp.setattr(ev, "POOLED_SHA256", _sha(path))
        return path


def make_run_log(a: Lab, b: Lab | None = None) -> dict[str, Any]:
    log: dict[str, Any] = {"laufprotokoll_vorhanden": True, "hash_kommentar": "https://example.invalid/2108#1",
                           "skript_vor_oeffnen_committet": True, "hashes_vor_oeffnen_gepostet": True,
                           "instanzen": a.run_log_part()}  # fmt: skip
    if b is not None:
        log["instanzen_b"] = b.run_log_part()
    log.update(a.run_log_override)
    return log


def classification(
    data: bytes, hits: list[dict[str, Any]], counting: Callable[[dict[str, Any]], bool] | None
) -> bytes:
    cls = {"hits_sha256": hashlib.sha256(data).hexdigest(), "github_kommentar": "https://example.invalid/c",
           "einstufung": {h["id"]: ({"zaehlt": True, "buchstabe": None} if counting and counting(h)
                                    else {"zaehlt": False, "buchstabe": "a"}) for h in hits}}  # fmt: skip
    return json.dumps(cls, sort_keys=True).encode()


def go(a: Lab, b: Lab | None = None, *, counting: Callable[[dict[str, Any]], bool] | None = None,
       old: Path | bool | None = True, run_log: dict[str, Any] | bool | None = True,
       draws: int = DRAWS) -> tuple[dict[str, Any], list[dict[str, Any]]]:  # fmt: skip
    pa, pb = a.paths(), (b.paths() if b else None)
    data, hits, _ = ev.run_hits(pa, pb)
    cb = classification(data, hits, counting)
    old_path = a.write_old() if old is True else (old or None)
    log = make_run_log(a, b) if run_log is True else (run_log or None)
    return ev.analyse(
        pa=pa,
        pb=pb,
        hits_file_bytes=data,
        classification_bytes=cb,
        classification_sha256=hashlib.sha256(cb).hexdigest(),
        run_log=log,
        old_ratings_path=old_path,
        draws=draws,
    )  # type: ignore[no-any-return]


def gate(res: dict[str, Any], name: str) -> dict[str, Any]:
    return res["stufe_a"]["gates"][name]  # type: ignore[no-any-return]


def status(res: dict[str, Any], name: str) -> str:
    return str(gate(res, name)["status"])


@pytest.fixture
def lab(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Lab:
    return Lab(tmp_path / "a", monkeypatch)


def first_chunk(lab: Lab, o: str) -> int:
    return next(ch["k"] for ch in lab.chunks if o in ch["karten"])


# ---------------------------------------------------------------- constants and CLI


def test_thresholds_are_the_pre_registered_named_constants() -> None:
    assert (ev.S1_POINT_MIN, ev.S1_LOWER_MIN) == (0.87, 0.80)
    assert (ev.S2A_SHARE_MAX, ev.S2A_BIG_GAP) == (0.05, 15.0)
    assert (ev.S2B_MEAN_MIN, ev.S2B_MIN_MIN) == (0.87, 0.83)
    assert ev.S5_MAE_MAX == 6.0 and ev.S9_R_MAX == 0.90 and ev.S8_MAX == 0
    assert (ev.S3_SD_MAX, ev.S3_CRIT, ev.S6_SLOPE_MAX, ev.S6_CRIT) == (0.15, 2.50, 1.5, 2.44)
    assert (ev.K1_SHARE_MAX, ev.K1_SHIFT_MAX, ev.K1_BIG_GAP) == (0.15, 4.0, 15.0)
    assert (ev.R1_ICC_MIN, ev.R1_SHARE_MAX, ev.R1_BIG_GAP) == (0.94, 0.03, 15.0)
    assert ev.FM_MAX_SHARE == 0.10 and ev.TWIN_MAX == 10.0 and ev.TWIN_FAIL == 15.0
    assert ev.FM_CAPS == {"FM1": {"F": 50, "K": 25, "H": 40}, "FM2": {"K": 30, "F": 60, "H": 50},
                          "FM3": {"K": 55, "F": 75, "H": 65}}  # fmt: skip
    assert ev.TOOL_CALLS_MAX == 12
    assert (ev.X1_ICC_POINT_MIN, ev.X1_ICC_LOWER_MIN, ev.X1_SPEARMAN_MIN) == (0.85, 0.78, 0.85)
    assert (ev.X1_SHIFT_MAX, ev.X1_SHARE_MAX) == (6.0, 0.12)
    assert (ev.SEED_BOOT, ev.DRAWS) == (20261127, 2000)
    assert ev.PINNED_MANIFEST_SHA256 == {} or set(ev.PINNED_MANIFEST_SHA256) <= {
        "pilot_a",
        "pilot_b",
    }


def _options(parser: argparse.ArgumentParser) -> dict[str, set[str]]:
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    return {
        name: {s for a in p._actions for s in a.option_strings if s != "-h" and s != "--help"}
        for name, p in sub.choices.items()
    }


def test_no_threshold_seed_or_draw_count_is_a_command_line_option() -> None:
    opts = _options(ev.build_parser())
    paths_a = {"--manifest", "--inputs-dir", "--rater-dir", "--checksums"}
    paths_b = {"--manifest-b", "--inputs-dir-b", "--rater-dir-b", "--checksums-b"}
    assert opts["hits"] == {*paths_a, *paths_b, "--out"}
    assert opts["pilot"] == {
        *paths_a, *paths_b, "--hits", "--classification", "--classification-sha256", "--run-log",
        "--old-ratings", "--out", "--report", "--h-out", "--sums-out",
    }  # fmt: skip
    assert opts["guard-arm"] == {"--list", "--out"}
    assert opts["guard-check"] == {"--state"}
    assert set(opts) == {"hits", "pilot", "guard-arm", "guard-check"}


# ---------------------------------------------------------------- contract and freeze guard


def test_refuses_with_an_empty_pin(lab: Lab) -> None:
    lab.build()
    ev.PINNED_MANIFEST_SHA256.clear()
    with pytest.raises(ev.RefusedError, match="no pinned manifest SHA-256"):
        ev.run_hits(lab.paths(), None)
    out = lab.root / "hits.json"
    rc = ev.main(["hits", "--manifest", str(lab.manifest), "--inputs-dir", str(lab.inputs),
                  "--rater-dir", str(lab.rater), "--checksums", str(lab.sums), "--out", str(out)])  # fmt: skip
    assert rc == 2 and not out.exists()


def test_refuses_a_manifest_that_differs_from_its_pin(lab: Lab) -> None:
    lab.build()
    lab.manifest.write_text(lab.manifest.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ev.RefusedError, match="pinned"):
        ev.run_hits(lab.paths(), None)


def _repin(lab: Lab, man: dict[str, Any]) -> None:
    lab.manifest.write_text(json.dumps(man, sort_keys=True), encoding="utf-8")
    lab.mp.setitem(ev.PINNED_MANIFEST_SHA256, lab.phase, _sha(lab.manifest))


@pytest.mark.parametrize(
    ("edit", "match"),
    [
        (lambda m: m.update(schema="rating-v3-manifest-1"), "schema"),
        (lambda m: m.update(phase="pilot"), "phase"),
        (lambda m: m["karten"]["fm100"].pop("schicht"), "schicht"),
        (lambda m: m["karten"]["fm100"].update(schicht="unbekannt"), "schicht"),
        (lambda m: m["karten"]["zwillinge00"].pop("paar"), "paar"),
        (lambda m: m["karten"]["zwillinge00"].update(paar=4), "paar"),
        (lambda m: m["karten"]["zwillinge01"].update(paar=2), "twin pair"),
        (lambda m: m["chargen"][0]["reihenfolge"]["X"].pop(), "order"),
        (lambda m: m["chargen"][0]["eingabe"].pop("B"), "input file"),
        (lambda m: m["karten"]["a8"]["anker"]["zeilen"].update(T=50), "land"),
        (lambda m: m["karten"]["fm100"].update(anker={"satz": "alt", "zeilen": {"E": 5}}), "anker"),
        (lambda m: m["karten"]["a0"].update(schicht="grenz"), "anker"),
    ],
)  # fmt: skip
def test_manifest_contract_violations_are_refused(
    lab: Lab, edit: Callable[[dict[str, Any]], Any], match: str
) -> None:
    lab.build()
    man = json.loads(lab.manifest.read_text(encoding="utf-8"))
    edit(man)
    _repin(lab, man)
    with pytest.raises(ev.RefusedError, match=match):
        ev.run_hits(lab.paths(), None)


def test_manifest_phase_must_match_the_stage(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.build()
    other = Lab(tmp_path / "b", monkeypatch, "pilot_b", chunk_seed=5, noise_seed=12)
    other.build()
    with pytest.raises(ev.RefusedError, match="pilot_a"):
        ev.run_hits(other.paths(), None)


def test_stage_b_must_rate_the_same_non_anchor_cards(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.build()
    other = Lab(tmp_path / "b", monkeypatch, "pilot_b", chunk_seed=5, noise_seed=12)
    other.build()
    man = json.loads(other.manifest.read_text(encoding="utf-8"))
    for ch in man["chargen"]:
        for key in ("karten", *[f"reihenfolge.{r}" for r in RATERS]):
            ids = ch["karten"] if key == "karten" else ch["reihenfolge"][key.split(".")[1]]
            ids[:] = ["extra01" if x == "fm100" else x for x in ids]
    man["karten"]["extra01"] = man["karten"].pop("fm100")
    _repin(other, man)
    with pytest.raises(ev.RefusedError):
        ev.run_hits(lab.paths(), other.paths())


def test_input_file_that_differs_from_the_manifest_is_refused(lab: Lab) -> None:
    lab.build()
    (lab.inputs / "GUIDE_v4.md").write_text("changed\n", encoding="utf-8")
    with pytest.raises(ev.RefusedError, match="inputs differ"):
        ev.run_hits(lab.paths(), None)


def test_x_input_file_must_be_pinned_in_the_manifest(lab: Lab) -> None:
    lab.build()
    man = json.loads(lab.manifest.read_text(encoding="utf-8"))
    man["dateien"].pop(man["chargen"][2]["eingabe"]["X"])
    _repin(lab, man)
    with pytest.raises(ev.RefusedError, match="without SHA-256"):
        ev.run_hits(lab.paths(), None)


def test_freeze_guard_stops_on_a_changed_unlisted_missing_or_unknown_file(lab: Lab) -> None:
    lab.build()
    ev.run_hits(lab.paths(), None)  # clean
    out = lab.rater / "v4_output_B_2.jsonl"
    original = out.read_text(encoding="utf-8")
    out.write_text(original + "\n", encoding="utf-8")
    with pytest.raises(ev.RefusedError, match=r"freeze guard.*differs from the last frozen hash"):
        ev.run_hits(lab.paths(), None)
    out.write_text(original, encoding="utf-8")
    meta = lab.rater / "v4_meta_C_4.json"
    meta.write_text(meta.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ev.RefusedError, match=r"v4_meta_C_4\.json.*differs"):
        ev.run_hits(lab.paths(), None)
    meta.write_text(meta.read_text(encoding="utf-8").rstrip(" "), encoding="utf-8")
    stray = lab.rater / "v4_output_A_9.jsonl"
    stray.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ev.RefusedError, match=r"v4_output_A_9\.jsonl"):
        ev.run_hits(lab.paths(), None)
    stray.unlink()
    (lab.rater / "v4_output_Z_1.jsonl").write_text("{}\n", encoding="utf-8")
    with pytest.raises(ev.RefusedError, match=r"v4_output_Z_1\.jsonl"):
        ev.run_hits(lab.paths(), None)
    (lab.rater / "v4_output_Z_1.jsonl").unlink()
    unlisted = lab.rater / "v4_output_A_1.jsonl"
    text = unlisted.read_text(encoding="utf-8")
    sums = lab.sums.read_text(encoding="utf-8")
    lab.sums.write_text(
        "".join(x for x in sums.splitlines(True) if "v4_output_A_1.jsonl" not in x),
        encoding="utf-8",
    )
    with pytest.raises(ev.RefusedError, match="not frozen"):
        ev.run_hits(lab.paths(), None)
    lab.sums.write_text(sums, encoding="utf-8")
    unlisted.unlink()
    with pytest.raises(ev.RefusedError, match="listed as frozen but missing"):
        ev.run_hits(lab.paths(), None)
    unlisted.write_text(text, encoding="utf-8")
    lab.sums.write_text(sums + f"{'0' * 64}  v4_output_X_9.jsonl\n", encoding="utf-8")
    with pytest.raises(ev.RefusedError, match="outside this manifest"):
        ev.run_hits(lab.paths(), None)


def test_x_files_of_a_manifest_without_x_are_unknown_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab = Lab(tmp_path / "a", monkeypatch, raters=PANEL)
    lab.build()
    ev.run_hits(lab.paths(), None)
    (lab.rater / "v4_output_X_1.jsonl").write_text("{}\n", encoding="utf-8")
    with pytest.raises(ev.RefusedError, match=r"v4_output_X_1\.jsonl"):
        ev.run_hits(lab.paths(), None)


def test_a_manifest_without_x_still_evaluates_and_x1_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab = Lab(tmp_path / "a", monkeypatch, raters=PANEL)
    lab.build()
    res, _ = go(lab)
    assert res["X"]["X1"]["status"] == UNKNOWN
    assert all(status(res, g) == OK for g in MUSS_A)


# ---------------------------------------------------------------- the clean pilot


def test_clean_pilot_a_meets_every_muss_gate(lab: Lab) -> None:
    lab.build()
    res, rows = go(lab)
    assert res["schema"] == "rating-v4-pilot-auswertung-1"
    assert {g: status(res, g) for g in MUSS_A} == dict.fromkeys(MUSS_A, OK)
    dec = res["entscheidung"]["stufe_a"]
    assert dec["bestanden"] is True and dec["sperren"] == [] and dec["unbekannt"] == []
    assert res["entscheidung"]["pilot_bestanden"] is False  # stage B has not run
    assert res["entscheidung"]["stufe_b"]["R1"] == UNKNOWN
    assert res["karten"]["nicht_anker"] == 90 and res["karten"]["nicht_anker_mit_drei_ratern"] == 90
    assert gate(res, "K1")["n"] == 20 and gate(res, "FM")["n_einheiten"] == 21
    # 8 spell anchors x 6 criteria + 2 land anchors x 4 criteria, first placement only
    assert gate(res, "S5")["n_terme"] == gate(res, "S5")["N_terme"] == 8 * 6 + 2 * 4
    assert len(rows) == 100


def test_the_gates_reuse_the_v3_statistics() -> None:
    rows = [[float(10 * i + d) for d in (0, 1, 2)] for i in range(30)]
    assert (
        ev.s1(rows, 50, blocked=False)["status"]
        == ev.v3.s1(rows, 50, blocked=False)["status"]
        == OK
    )
    assert ev.icc21_k is ev.v3.icc21_k and ev.h_ref is ev.v3.h_ref


# ---------------------------------------------------------------- parsing, validity (A1, A5)


def test_a_missing_criterion_line_invalidates_the_card_and_a1_flags_the_chunk(lab: Lab) -> None:
    lab.line_hook[("A", 1)] = lambda lines: [x for j, x in enumerate(lines) if j not in {1, 9}]
    lab.line_hook[("B", 1)] = lambda lines: [x for j, x in enumerate(lines) if j != 1]
    lab.build()
    res, _ = go(lab)
    a1, b1 = res["stufe_a"]["chargen"]["A:1"], res["stufe_a"]["chargen"]["B:1"]
    assert a1["V_gueltig"] == [17, 19] and a1["A1_unter_90_prozent"] is True  # 17 < 0.9 * 19
    assert b1["V_gueltig"] == [18, 19] and b1["A1_unter_90_prozent"] is False
    assert len(a1["nicht_gueltig"]) == 2
    assert (
        res["A11"]["n"] == 5 and res["A11"]["kein_schluss"] is False
    )  # five chunks stay fully valid


def test_values_that_are_no_multiple_of_five_are_rounded_half_up_and_counted(lab: Lab) -> None:
    lab.hooks.append(lambda r, o, k, v: v.update(E=47) if (r, o) == ("B", "grenz03") else None)
    lab.build()
    res, _ = go(lab)
    ch = res["stufe_a"]["chargen"][f"B:{first_chunk(lab, 'grenz03')}"]
    assert ch["nicht_vielfache_5_werte"] == 1 and ch["A5_formatfehler"][0] == 1
    assert ch["A5_ausgeloest"] is True  # 1 of 19 is more than 5 %


def test_six_chunks_and_a_missing_output_leave_the_cards_without_a_rater(lab: Lab) -> None:
    lab.skip_files |= {"v4_output_C_3.jsonl", "v4_meta_C_3.json"}
    lab.build()
    res, rows = go(lab)
    ch = res["stufe_a"]["chargen"]["C:3"]
    assert ch["ausgabe_vorhanden"] is False and ch["V_gueltig"] == [0, 19]
    assert res["karten"]["nicht_anker_mit_drei_ratern"] == 75
    assert sorted({r["n_rater"] for r in rows}) == [2, 3]


# ---------------------------------------------------------------- aggregation (I5)


def test_median_per_criterion_then_formula_and_mean_of_two() -> None:
    base = {"E": 50.0, "F": 50.0, "T": 50.0, "R": 50.0, "K": 50.0, "N": 0.0, "H": 50.0}
    per = {"A": {**base, "E": 10.0}, "B": {**base, "E": 20.0}, "C": {**base, "E": 90.0}}
    a = ev.aggregate(per)
    assert a["kriterien"]["E"] == 20.0  # median; the mean would be 40
    assert a["V3b"] == pytest.approx(0.3 * 20 + 15 + 10 + 5 + 5)
    two = ev.aggregate({"A": per["A"], "B": per["B"]})
    assert two["n_rater"] == 2 and two["kriterien"]["E"] == 15.0
    assert ev.aggregate({"A": per["A"]})["V3b"] is None


# ---------------------------------------------------------------- S2a, S2b boundaries


def test_s2a_boundary_is_inclusive_at_five_percent() -> None:
    equal = [[50.0, 50.0, 50.0]] * 19
    three = ev.s2a([[0.0, 15.0, 30.0], *equal])  # AB 15, AC 30, BC 15: 3 of 60 pair slots
    assert three["anteil"] == pytest.approx(0.05) and three["status"] == OK
    one_more = ev.s2a([[0.0, 15.0, 30.0], [0.0, 10.0, 15.0], *[[50.0] * 3] * 18])  # 4 of 60
    assert one_more["anteil"] == pytest.approx(4 / 60) and one_more["status"] == FAIL
    just_below = ev.s2a([[0.0, 14.99, 14.99], *equal])  # |delta| < 15 is no big jump
    assert just_below["anteil"] == 0.0 and just_below["status"] == OK
    assert ev.meets_max(0.05, 0.05) is True and ev.meets_max(0.0501, 0.05) is False
    assert ev.s2a([])["status"] == UNKNOWN


def test_s2a_counts_the_gap_of_exactly_15_on_float_values() -> None:
    # 0.3 * 50 = 15 (up to float noise): E differs by 50, everything else equal
    lo = {"E": 20.0, "F": 40.0, "T": 40.0, "R": 40.0, "K": 40.0, "N": 20.0}
    hi = {**lo, "E": 70.0}
    d = abs(ev.h_ref(hi) - ev.h_ref(lo))
    rows = [[ev.h_ref(lo), ev.h_ref(hi), ev.h_ref(hi)]] + [[40.0] * 3] * 19
    res = ev.s2a(rows)
    assert abs(d - 15.0) < 1e-9 and res["anteil"] == pytest.approx(2 / 60)


def test_s2b_boundaries_mean_087_and_minimum_083() -> None:
    assert ev.judge_s2b((0.87, 0.87, 0.87)) == OK
    assert ev.judge_s2b((0.8699, 0.87, 0.87)) == FAIL  # min fine, mean 0.86997 < 0.87
    assert ev.judge_s2b((0.83, 0.90, 0.88)) == OK  # mean 0.87 exactly, min 0.83
    assert ev.judge_s2b((0.8299, 0.91, 0.89)) == FAIL  # mean fine, min below 0.83
    assert ev.judge_s2b((0.9, 0.9, None)) == UNKNOWN


def test_s2b_is_the_mean_and_minimum_of_the_three_pair_spearmans() -> None:
    rows = [[float(i), float(i), float(20 - i)] for i in range(21)]
    res = ev.s2b(rows)
    assert res["paare"]["A-B"]["spearman"] == pytest.approx(1.0)
    assert res["paare"]["A-C"]["spearman"] == pytest.approx(-1.0)
    assert res["minimum"] == pytest.approx(-1.0) and res["status"] == FAIL


# ---------------------------------------------------------------- K1, FM, R1, S5 boundaries


def test_k1_boundaries_share_015_and_shift_40() -> None:
    zero = [(50.0, 50.0)] * 17
    assert ev.k1([(65.0, 50.0)] * 3 + zero)["status"] == OK  # 3 of 20 = 0.15 inclusive, shift 2.25
    assert ev.k1([(65.0, 50.0)] * 4 + [(50.0, 50.0)] * 16)["status"] == FAIL  # 0.20
    assert ev.k1([(54.0, 50.0)] * 20)["status"] == OK  # mean shift 4.0 inclusive
    assert ev.k1([(54.01, 50.0)] * 20)["status"] == FAIL
    assert ev.k1([(46.0, 50.0)] * 20)["status"] == OK  # the sign does not matter
    assert ev.k1([(45.9, 50.0)] * 20)["status"] == FAIL
    res = ev.k1([(54.0, 50.0)] * 19 + [None])
    assert res["status"] == UNKNOWN  # a control card without a value is never skipped silently
    assert ev.k1([])["status"] == UNKNOWN


def _fm_cards(**over: dict[str, float]) -> tuple[dict[str, Any], dict[str, Any]]:
    karten: dict[str, Any] = {}
    med: dict[str, Any] = {}
    for schicht, n, vals in (("FM1", 8, {"F": 40.0, "K": 10.0, "H": 30.0}),
                             ("FM2", 6, {"F": 50.0, "K": 20.0, "H": 40.0}),
                             ("FM3", 4, {"F": 60.0, "K": 40.0, "H": 55.0})):  # fmt: skip
        for i in range(n):
            karten[f"{schicht}-{i}"] = {"schicht": schicht}
            med[f"{schicht}-{i}"] = dict(vals)
    for p in (1, 2, 3):
        for s in "ab":
            karten[f"tw{p}{s}"] = {"schicht": "zwillinge", "paar": p}
            med[f"tw{p}{s}"] = {"F": 50.0, "K": 10.0, "H": 40.0}
    for k, v in over.items():
        med[k].update(v)
    return karten, med


def test_fm_caps_are_inclusive_and_any_cap_violates_a_unit() -> None:
    karten, med = _fm_cards()
    assert ev.fm(karten, med)["status"] == OK and ev.fm(karten, med)["n_einheiten"] == 21
    assert ev.fm_unit_caps("FM1", {"F": 50.0, "K": 25.0, "H": 40.0}) == []
    assert ev.fm_unit_caps("FM1", {"F": 50.5, "K": 25.0, "H": 40.0}) == ["F"]
    assert ev.fm_unit_caps("FM1", {"F": 51.0, "K": 26.0, "H": 41.0}) == ["F", "K", "H"]
    assert ev.fm_unit_caps("FM2", {"F": 60.0, "K": 30.0, "H": 50.0}) == []
    assert ev.fm_unit_caps("FM2", {"F": 60.0, "K": 30.5, "H": 50.0}) == ["K"]
    assert ev.fm_unit_caps("FM3", {"F": 75.0, "K": 55.0, "H": 65.0}) == []
    assert ev.fm_unit_caps("FM3", {"F": 75.0, "K": 55.0, "H": 65.5}) == ["H"]


def test_fm_allowed_violations_scale_with_the_units_floor_of_ten_percent() -> None:
    assert [ev.fm_allowed(n) for n in (21, 20, 19, 18, 16, 10, 9)] == [2, 2, 1, 1, 1, 1, 0]


def test_fm_gate_with_a_short_class_allows_one_violation_of_eighteen_units() -> None:
    karten, med = _fm_cards()
    for o in ("FM2-3", "FM2-4", "FM2-5"):  # FM2 holds only 3 cards: 18 units
        del karten[o]
        del med[o]
    assert ev.fm(karten, med)["n_einheiten"] == 18
    assert ev.fm(karten, med)["schwelle"]["verstoesse_max"] == 1
    one = {**med, "FM1-0": {**med["FM1-0"], "F": 51.0}}
    assert ev.fm(karten, one)["status"] == OK
    two = {**one, "FM2-0": {**med["FM2-0"], "K": 31.0}}
    assert ev.fm(karten, two)["verstoesse"] == 2 and ev.fm(karten, two)["status"] == FAIL


def test_fm_gate_two_of_21_units_pass_three_fail() -> None:
    karten, med = _fm_cards(**{"FM1-0": {"F": 51.0}, "FM2-0": {"K": 31.0}})
    res = ev.fm(karten, med)
    assert res["verstoesse"] == 2 and res["status"] == OK
    assert [v["einheit"] for v in res["verletzte_einheiten"]] == ["FM1-0", "FM2-0"]
    assert res["verletzte_einheiten"][0]["obergrenzen"] == ["F"]
    karten, med = _fm_cards(**{"FM1-0": {"F": 51.0}, "FM2-0": {"K": 31.0}, "FM3-0": {"H": 66.0}})
    assert ev.fm(karten, med)["verstoesse"] == 3 and ev.fm(karten, med)["status"] == FAIL


def test_fm_twin_pairs_ten_is_allowed_fifteen_is_a_violation_sixteen_fails_the_gate() -> None:
    karten, med = _fm_cards(**{"tw1b": {"H": 50.0}})  # |dH| = 10: no violation
    assert ev.fm(karten, med)["verstoesse"] == 0
    karten, med = _fm_cards(**{"tw1b": {"H": 50.5}})
    res = ev.fm(karten, med)
    assert (
        res["verstoesse"] == 1
        and res["status"] == OK
        and res["verletzte_einheiten"][0]["paar"] == 1
    )
    karten, med = _fm_cards(**{"tw1b": {"H": 55.0}})  # |dH| = 15: one violated unit, gate holds
    assert ev.fm(karten, med)["status"] == OK
    karten, med = _fm_cards(**{"tw1b": {"H": 56.0}})  # |dH| = 16: no twin pair above 15 allowed
    res = ev.fm(karten, med)
    assert res["verstoesse"] == 1 and res["status"] == FAIL and res["zwilling_ueber_15"] == [1]


def test_fm_with_a_missing_value_is_unknown_unless_already_failed() -> None:
    karten, med = _fm_cards()
    med["FM1-3"] = None
    assert ev.fm(karten, med)["status"] == UNKNOWN
    karten, med = _fm_cards(**{"FM1-0": {"F": 99.0}, "FM2-0": {"K": 99.0}, "FM3-0": {"H": 99.0}})
    med["FM1-3"] = None
    assert ev.fm(karten, med)["status"] == FAIL  # three known violations decide it
    assert ev.fm({}, {})["status"] == UNKNOWN


def test_r1_boundaries_icc_094_and_share_003() -> None:
    assert ev.judge_r1(0.94, 3, 100) == OK  # 3 of 100 is exactly 0.03
    assert ev.judge_r1(0.9399, 3, 100) == FAIL
    assert ev.judge_r1(0.95, 4, 100) == FAIL  # 0.04
    assert ev.judge_r1(None, 0, 100) == UNKNOWN and ev.judge_r1(0.95, 0, 0) == UNKNOWN
    pairs = [(float(i), float(i)) for i in range(100)]
    res = ev.r1(pairs, 50)
    assert res["icc21"] == pytest.approx(1.0) and res["anteil_ge15"] == 0.0 and res["status"] == OK
    shifted = [(a, b + (30.0 if i < 4 else 0.0)) for i, (a, b) in enumerate(pairs)]
    assert ev.r1(shifted, 50)["status"] == FAIL  # 4 jumps >= 15
    assert ev.r1(pairs[:2], 50)["status"] == UNKNOWN


def _terms(errs: list[float]) -> list[dict[str, Any]]:
    return [{"oracle_id": f"a{i}", "card": f"a{i}", "kriterium": "E", "satz": "alt", "art": "land",
             "ankerwert": 60.0, "aggregat": 60.0 + e, "werte": {"A": 60.0 + e, "B": 60.0 + e, "C": 60.0 + e}}
            for i, e in enumerate(errs)]  # fmt: skip


def test_s5_boundary_six_passes_six_point_zero_one_fails() -> None:
    assert ev.s5_gate(_terms([6.0, 6.0, 6.0]))["status"] == OK
    assert ev.s5_gate(_terms([6.01, 6.01]))["status"] == FAIL
    assert ev.s5_gate(_terms([-6.0, 6.0]))["status"] == OK
    assert ev.s5_gate([])["status"] == UNKNOWN
    one = _terms([1.0, 1.0])
    one[1]["aggregat"] = None
    assert ev.s5_gate(one)["status"] == UNKNOWN  # an anchor row without an aggregate is no pass


def test_more_than_three_struck_anchors_are_refused(lab: Lab) -> None:
    anchors = sorted(o for o, c in lab.cards.items() if c.get("anker") is not None)
    assert len(anchors) >= 4
    for o in anchors[:3]:
        lab.cards[o]["anker"]["gestrichen"] = True
    lab.build()
    res, _ = go(lab)  # three strikes are the allowed maximum
    assert res["stufe_a"]["gates"]["S5"]["mit_gestrichenen"]["n_gestrichen_terme"] > 0
    lab.cards[anchors[3]]["anker"]["gestrichen"] = True
    lab.build()
    with pytest.raises(ev.RefusedError, match="4 anchors struck"):
        go(lab)


def test_struck_anchors_do_not_count_for_the_gate_but_are_reported(lab: Lab) -> None:
    lab.cards["a0"]["anker"]["gestrichen"] = True
    lab.hooks.append(lambda r, o, k, v: v.update(dict.fromkeys(CRIT, 0)) if o == "a0" else None)
    lab.build()
    res, _ = go(lab)
    s5 = gate(res, "S5")
    assert s5["status"] == OK and s5["N_terme"] == 8 * 6 + 2 * 4 - 6
    assert (
        s5["mit_gestrichenen"]["N_terme"] == 8 * 6 + 2 * 4
        and s5["mit_gestrichenen"]["mae"] > s5["mae"]
    )
    assert res["entscheidung"]["stufe_a"]["bestanden"] is True


# ---------------------------------------------------------------- end-to-end mutations of the gates


def test_s1_fails_when_one_rater_is_noise(lab: Lab) -> None:
    rng = random.Random(5)
    lab.hooks.append(
        lambda r, o, k, v: v.update({c: 5 * rng.randint(0, 20) for c in CRIT}) if r == "C" else None
    )
    lab.build()
    res, _ = go(lab)
    assert status(res, "S1") == FAIL and status(res, "S2b") == FAIL
    assert res["entscheidung"]["stufe_a"]["bestanden"] is False
    assert res["entscheidung"]["stufe_a"]["ergebnis"].startswith("nicht bestanden")


def test_s2a_fails_on_big_jumps_and_passes_below_them(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jump = (
        {f"fm1{i:02d}" for i in range(8)} | {f"fm2{i:02d}" for i in range(6)} | {"fm300", "fm301"}
    )

    def bump(delta: int) -> Callable[[str, str, int, dict[str, int]], None]:
        return lambda r, o, k, v: (
            v.update(E=clip5(v["E"] + delta)) if (r == "B" and o in jump) else None
        )

    lab.hooks.append(bump(60))  # delta H about 18 on 16 cards for two of three pairs
    lab.build()
    res, _ = go(lab)
    assert status(res, "S2a") == FAIL and gate(res, "S2a")["anteil"] > 0.05
    other = Lab(tmp_path / "b", monkeypatch)
    other.hooks.append(bump(40))  # delta H about 12: below the fifteen of a big jump
    other.build()
    res2, _ = go(other)
    assert status(res2, "S2a") == OK and gate(res2, "S2a")["anteil"] < 0.05


def test_s3_fails_on_a_creature_specific_offset(lab: Lab) -> None:
    def offset(r: str, o: str, k: int, v: dict[str, int]) -> None:
        if r == "C" and lab.cards[o]["art"] == "kreatur":
            v["E"], v["F"] = clip5(v["E"] + 20), clip5(v["F"] + 20)

    lab.hooks.append(offset)
    lab.build()
    res, _ = go(lab)
    assert status(res, "S3") == FAIL


def test_s5_has_no_offset_correction_and_a_constant_shift_fails(lab: Lab) -> None:
    lab.hooks.append(
        lambda r, o, k, v: (
            v.update({c: clip5(v[c] + 10) for c in CRIT}) if o in lab.anchors else None
        )
    )
    lab.build()
    res, _ = go(lab)
    s5 = gate(res, "S5")
    assert s5["status"] == FAIL and s5["mae"] > 8.0
    assert "korrigiert" not in s5 and "korrektur" not in json.dumps(s5)
    again, _ = go(lab)
    assert gate(again, "S5") == s5  # nothing learned from the offset between runs
    assert res["entscheidung"]["stufe_a"]["bestanden"] is False
    off = res["stufe_a"]["berichtet"]["versatz_anker"]["je_rater"]["A"]
    assert off["versatz"] == pytest.approx(10.0, abs=1.5)  # reported, never applied


def test_s5_uses_only_the_first_placement_of_an_anchor(lab: Lab) -> None:
    lab.hooks.append(
        lambda r, o, k, v: (
            v.update(dict.fromkeys(CRIT, 0))
            if o in lab.anchors and k != first_chunk(lab, o)
            else None
        )
    )
    lab.build()
    res, _ = go(lab)
    assert status(res, "S5") == OK
    assert res["stufe_a"]["berichtet"]["anker_wiederholung"]["mae"] > 20


def test_s6_fails_on_a_position_drift(lab: Lab) -> None:
    pos: dict[tuple[str, int, str], int] = {}
    for ch in lab.chunks:
        for i, o in enumerate(ch["reihenfolge"]["B"], 1):
            pos[("B", ch["k"], o)] = i
    lab.hooks.append(
        lambda r, o, k, v: (
            v.update(
                E=clip5(v["E"] + 5 * (pos[("B", k, o)] // 3)),
                F=clip5(v["F"] + 5 * (pos[("B", k, o)] // 3)),
            )
            if r == "B"
            else None
        )
    )
    lab.build()
    res, _ = go(lab)
    assert status(res, "S6") == FAIL


def test_s9_fails_when_two_criteria_are_the_same_measurement(lab: Lab) -> None:
    lab.hooks.append(lambda r, o, k, v: v.update(F=v["E"]))
    lab.build()
    res, _ = go(lab)
    assert status(res, "S9") == FAIL and gate(res, "S9")["paar"] == "EF"


def test_k1_fails_when_the_control_cards_move_against_the_old_values(lab: Lab) -> None:
    lab.build()
    controls = sorted(o for o in lab.plain if lab.cards[o]["schicht"] == "kontrolle")

    def moved(n: int) -> Callable[[str, dict[str, float]], None]:
        def f(o: str, crit: dict[str, float]) -> None:
            if o in controls[:n]:
                crit["E"] -= 35.0
                crit["F"] -= 35.0  # H_panel - H_alt = 0.3 * 70 = 21

        return f

    res3, _ = go(lab, old=lab.write_old(moved(3)))
    assert status(res3, "K1") == OK and gate(res3, "K1")["anteil_ge15"] == pytest.approx(0.15)
    res4, _ = go(lab, old=lab.write_old(moved(4)))
    assert status(res4, "K1") == FAIL and gate(res4, "K1")["anteil_ge15"] == pytest.approx(0.20)

    def shifted(o: str, crit: dict[str, float]) -> None:
        crit["R"] -= 25.0  # +5.0 on every control card

    assert status(go(lab, old=lab.write_old(shifted))[0], "K1") == FAIL
    assert gate(go(lab, old=lab.write_old(shifted))[0], "K1")[
        "mittlere_verschiebung"
    ] == pytest.approx(5.0, abs=0.6)


def test_k1_is_unknown_without_old_ratings_and_blocks_the_pass(lab: Lab) -> None:
    lab.build()
    res, _ = go(lab, old=False)
    assert status(res, "K1") == UNKNOWN
    dec = res["entscheidung"]["stufe_a"]
    assert dec["bestanden"] is False and dec["unbekannt"] == ["K1"]
    assert dec["ergebnis"].startswith("kein Schluss")


def test_old_ratings_file_must_match_its_pin(lab: Lab) -> None:
    lab.build()
    old = lab.write_old()
    old.write_text(old.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ev.RefusedError, match="pooled"):
        go(lab, old=old)


def test_fm_gate_end_to_end_two_violations_pass_three_fail(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def high_k(ids: set[str]) -> Callable[[str, str, int, dict[str, int]], None]:
        return lambda r, o, k, v: v.update(K=50) if o in ids else None

    lab.hooks.append(high_k({"fm100", "fm101"}))
    lab.build()
    res, _ = go(lab)
    fm = gate(res, "FM")
    assert fm["verstoesse"] == 2 and fm["status"] == OK
    assert [v["einheit"] for v in fm["verletzte_einheiten"]] == ["fm100", "fm101"]
    assert fm["verletzte_einheiten"][0]["obergrenzen"] == ["K"]
    other = Lab(tmp_path / "b", monkeypatch)
    other.hooks.append(high_k({"fm100", "fm101", "fm102"}))
    other.build()
    res3, _ = go(other)
    assert gate(res3, "FM")["verstoesse"] == 3 and status(res3, "FM") == FAIL
    assert res3["entscheidung"]["stufe_a"]["bestanden"] is False


@pytest.mark.parametrize(("extra", "expected"), [({"E": 50}, OK), ({"R": 80}, FAIL)])
def test_fm_twin_pair_fifteen_versus_sixteen_end_to_end(
    lab: Lab, extra: dict[str, int], expected: str
) -> None:
    def fixed(r: str, o: str, k: int, v: dict[str, int]) -> None:
        if o in ("zwillinge00", "zwillinge01"):
            v.update(TWIN_BASE)
            v["H"] = 30
        if o == "zwillinge01":
            v.update({c: v[c] + d for c, d in extra.items()})

    lab.hooks.append(fixed)
    lab.build()
    res, _ = go(lab)
    fm = gate(res, "FM")
    assert status(res, "FM") == expected
    assert fm["verletzte_einheiten"][0]["paar"] == 1  # 15 and 16 both exceed the 10 of a twin pair
    assert (1 in fm["zwilling_ueber_15"]) is (expected == FAIL)


# ---------------------------------------------------------------- S8: blindness (hits, guard, tool count)


def test_reference_hits_are_listed_and_a_non_counting_hit_leaves_s8_met(lab: Lab) -> None:
    lab.note = {("A", "grenz00", first_chunk(lab, "grenz00")): "like the earlier rating"}
    lab.build()
    data, hits, _ = ev.run_hits(lab.paths(), None)
    doc = json.loads(data)
    assert doc["schema"] == "rating-v4-verweis-treffer-1" and doc["n_treffer"] == len(hits) == 7
    assert all(h["id"].startswith("pa:A:") and h["treffer"] == "earlier rating" for h in hits)
    res, _ = go(lab)  # classified as not counting
    assert status(res, "S8") == OK and res["verweis_treffer"]["n"] == 7
    assert gate(res, "S8")["zaehlende_treffer"] == 0


def test_a_counting_hit_fails_s8_and_excludes_that_chunk_of_that_rater(lab: Lab) -> None:
    lab.note = {("A", "grenz00", first_chunk(lab, "grenz00")): "like the earlier rating"}
    lab.build()
    res, rows = go(lab, counting=lambda h: h["rater"] == "A")
    k = first_chunk(lab, "grenz00")
    assert status(res, "S8") == FAIL and gate(res, "S8")["zaehlende_treffer"] == 7
    assert res["stufe_a"]["chargen"][f"A:{k}"]["ausgeschlossen"] is True
    assert next(r for r in rows if r["oracle_id"] == "grenz00")["n_rater"] == 2
    assert res["entscheidung"]["stufe_a"]["bestanden"] is False


def test_classification_must_cover_exactly_the_recomputed_hits(lab: Lab) -> None:
    lab.note = {("A", "grenz00", first_chunk(lab, "grenz00")): "like the earlier rating"}
    lab.build()
    pa = lab.paths()
    data, hits, _ = ev.run_hits(pa, None)
    cls = json.loads(classification(data, hits, None))
    cls["einstufung"].pop(hits[0]["id"])
    cb = json.dumps(cls).encode()
    args = {"pa": pa, "hits_file_bytes": data, "classification_bytes": cb,
            "classification_sha256": hashlib.sha256(cb).hexdigest(), "run_log": make_run_log(lab),
            "old_ratings_path": lab.write_old(), "draws": DRAWS}  # fmt: skip
    with pytest.raises(ev.RefusedError, match="classification ids differ"):
        ev.analyse(**args)
    good = classification(data, hits, None)
    args.update(classification_bytes=good, classification_sha256="0" * 64)
    with pytest.raises(ev.RefusedError, match="SHA-256"):
        ev.analyse(**args)
    args.update(classification_sha256=hashlib.sha256(good).hexdigest(), hits_file_bytes=data + b" ")
    with pytest.raises(ev.RefusedError, match="differs from the recomputed hits"):
        ev.analyse(**args)


def test_a_guard_violation_fails_s8_and_invalidates_the_chunk(lab: Lab) -> None:
    lab.meta_over[("B", 3)] = {"guard_verstoss": True}
    lab.build()
    res, rows = go(lab)
    assert status(res, "S8") == FAIL and gate(res, "S8")["guard_verstoesse"] == 1
    assert res["stufe_a"]["chargen"]["B:3"]["ausgeschlossen"] is True
    assert res["stufe_a"]["chargen"]["B:3"]["A2"]["grund"] == "A2_verstoss"
    assert sorted({r["n_rater"] for r in rows}) == [2, 3]
    assert gate(res, "S8")["hinweis"] == "Indiz, nicht Beweis"


def test_a_rater_with_violations_in_two_chunks_drops_out_and_blocks_s1(lab: Lab) -> None:
    lab.meta_over[("B", 3)] = {"guard_verstoss": True}
    lab.meta_over[("B", 4)] = {"guard_verstoss": True}
    lab.build()
    res, _ = go(lab)
    assert res["stufe_a"]["A2"]["rater_ausgefallen"] == ["B"]
    assert (
        status(res, "S1") == UNKNOWN
        and "A2_rater_ausgefallen" in res["entscheidung"]["stufe_a"]["sperren"]
    )
    assert res["entscheidung"]["stufe_a"]["bestanden"] is False


def test_tool_count_over_twelve_demands_a_restart_and_refuses_the_s_values(lab: Lab) -> None:
    lab.meta_over[("A", 2)] = {"werkzeuge": 13}
    lab.meta_over[("C", 5)] = {"werkzeuge": 40}
    lab.build()
    with pytest.raises(ev.RefusedError, match=r"NEU_STARTEN.*A:2.*C:5"):
        go(lab)
    ev.run_hits(lab.paths(), None)  # stage 1 prints hits only and is not affected
    lab.meta_over[("A", 2)] = {"werkzeuge": 12}  # exactly 12 is expected, not conspicuous
    lab.meta_over[("C", 5)] = {"werkzeuge": 12}
    lab.build()
    res, _ = go(lab)
    assert status(res, "S8") == OK and res["verweis_treffer"]["n"] == 0


def test_a_restarted_chunk_is_accepted_and_a_second_tool_count_overrun_is_invalid(lab: Lab) -> None:
    lab.meta_over[("A", 2)] = {"werkzeuge": 14}
    lab.build()
    with pytest.raises(ev.RefusedError, match="NEU_STARTEN"):
        go(lab)
    lab.meta_over[("A", 2)] = {"werkzeuge": 9, "frisch_wiederholt": True}
    lab.freeze_again("A", 2)
    with pytest.raises(
        ev.RefusedError, match="a2_verstoesse_frueher"
    ):  # frozen twice: run log must say
        go(lab, run_log=make_run_log(lab) | {"instanzen": {**lab.run_log_part(), "A:2": {"modell_id": SENTINEL, "stufe": "gross", "version": "v", "aufwand": "high"}}})  # fmt: skip
    res, rows = go(lab)
    assert status(res, "S8") == OK and res["stufe_a"]["chargen"]["A:2"]["ausgeschlossen"] is False
    assert all(r["n_rater"] == 3 for r in rows)
    lab.meta_over[("A", 2)] = {"werkzeuge": 15, "frisch_wiederholt": True}
    lab.freeze_again("A", 2)
    res2, rows2 = go(lab)
    assert status(res2, "S8") == FAIL and gate(res2, "S8")["chargen_werkzeug_ungueltig"] == 1
    assert res2["stufe_a"]["chargen"]["A:2"]["ausgeschlossen"] is True
    assert res2["stufe_a"]["chargen"]["A:2"]["A2"]["grund"] == "A2_verstoss"
    assert {r["n_rater"] for r in rows2 if r["oracle_id"] in lab.chunks[1]["karten"]} == {2}


def test_a_restart_is_not_offered_for_a_guard_violation_so_it_cannot_hide_it(lab: Lab) -> None:
    lab.meta_over[("A", 2)] = {"werkzeuge": 20, "guard_verstoss": True}
    lab.meta_over[("C", 5)] = {"werkzeuge": 40}  # a plain overrun still demands a restart
    lab.build()
    with pytest.raises(ev.RefusedError, match=r"NEU_STARTEN.*C:5") as err:
        go(lab)
    listed = str(err.value).split("run log: ")[1].split(". Only after")[0]
    assert listed == "C:5"  # A:2 is not on the restart list
    lab.meta_over[("C", 5)] = {"werkzeuge": 12}
    lab.build()
    res, _ = go(lab)  # the violation is evaluated instead of offered a fresh start
    assert status(res, "S8") == FAIL and gate(res, "S8")["guard_verstoesse"] == 1
    assert res["stufe_a"]["chargen"]["A:2"]["ausgeschlossen"] is True
    assert res["stufe_a"]["chargen"]["A:2"]["A2"]["grund"] == "A2_verstoss"


def test_an_output_frozen_twice_must_be_flagged_as_a_repeat_else_no_second_restart(
    lab: Lab,
) -> None:
    lab.meta_over[("A", 2)] = {"werkzeuge": 14}  # frisch_wiederholt stays false
    lab.build()
    lab.freeze_again("A", 2)  # frozen a second time, meta unchanged
    with pytest.raises(ev.RefusedError, match=r"frozen more than once.*frisch_wiederholt false"):
        go(lab)
    lab.meta_over[("A", 2)] = {"werkzeuge": 14, "frisch_wiederholt": True}
    lab.freeze_again("A", 2)  # now flagged: the second overrun is invalid, not a second restart
    res, _ = go(lab)
    assert status(res, "S8") == FAIL and gate(res, "S8")["chargen_werkzeug_ungueltig"] == 1


def test_a_restart_is_not_offered_for_a_counting_hit_either(lab: Lab) -> None:
    k = first_chunk(lab, "grenz00")
    lab.note = {("A", "grenz00", k): "like the earlier rating"}
    lab.meta_over[("A", k)] = {"werkzeuge": 30}
    lab.build()
    res, _ = go(lab, counting=lambda h: h["rater"] == "A")
    assert status(res, "S8") == FAIL and gate(res, "S8")["zaehlende_treffer"] == 7
    assert res["stufe_a"]["chargen"][f"A:{k}"]["ausgeschlossen"] is True


def test_a_non_counting_hit_does_not_block_the_restart_of_an_overrun(lab: Lab) -> None:
    k = first_chunk(lab, "grenz00")
    lab.note = {("A", "grenz00", k): "like the earlier rating"}
    lab.meta_over[("A", k)] = {"werkzeuge": 30}
    lab.build()
    with pytest.raises(ev.RefusedError, match=rf"NEU_STARTEN.*A:{k}"):
        go(lab)  # the hits are all classified as not counting: the overrun alone asks for a restart


def test_a_violation_of_the_first_output_of_a_restarted_chunk_still_counts_in_s8(lab: Lab) -> None:
    lab.meta_over[("A", 2)] = {"werkzeuge": 9, "frisch_wiederholt": True}
    lab.build()
    lab.freeze_again("A", 2)
    log = make_run_log(lab)
    log["instanzen"]["A:2"]["a2_verstoesse_frueher"] = 1
    res, _ = go(lab, run_log=log)
    s8 = gate(res, "S8")
    assert status(res, "S8") == FAIL and s8["fruehere_verstoesse_wiederholter_chargen"] == 1
    assert s8["je_gruppe"]["panel"] == 1
    assert res["stufe_a"]["chargen"]["A:2"]["A2"]["verstoesse_gesamt"] == 1
    assert res["entscheidung"]["stufe_a"]["bestanden"] is False


def test_a_missing_or_broken_meta_leaves_s8_unknown_never_met(lab: Lab) -> None:
    lab.skip_files.add("v4_meta_A_1.json")
    lab.build()
    res, _ = go(lab)
    assert status(res, "S8") == UNKNOWN and gate(res, "S8")["meta_fehlt"] == ["A:1"]
    assert res["entscheidung"]["stufe_a"]["bestanden"] is False
    assert "S8" in res["entscheidung"]["stufe_a"]["unbekannt"]


def test_a_meta_with_wrong_types_counts_as_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab = Lab(tmp_path / "a", monkeypatch)
    lab.meta_over[("A", 1)] = {"werkzeuge": "8"}
    lab.meta_over[("B", 1)] = {"guard_verstoss": "nein"}
    lab.build()
    res, _ = go(lab)
    assert gate(res, "S8")["meta_fehlt"] == ["A:1", "B:1"] and status(res, "S8") == UNKNOWN


def test_x_violations_are_reported_but_do_not_fail_the_panel_s8(lab: Lab) -> None:
    lab.meta_over[("X", 2)] = {"guard_verstoss": True}
    lab.build()
    res, _ = go(lab)
    assert status(res, "S8") == OK and gate(res, "S8")["je_gruppe"] == {"panel": 0, "x": 1}
    assert res["stufe_a"]["chargen"]["X:2"]["ausgeschlossen"] is True


def test_a_missing_x_meta_does_not_make_the_panel_s8_unknown(lab: Lab) -> None:
    lab.skip_files.add("v4_meta_X_2.json")
    lab.build()
    res, _ = go(lab)
    assert status(res, "S8") == OK and gate(res, "S8")["meta_fehlt"] == ["X:2"]


def test_a_panel_violation_still_fails_s8_when_x_is_clean(lab: Lab) -> None:
    lab.meta_over[("B", 2)] = {"guard_verstoss": True}
    lab.build()
    res, _ = go(lab)
    assert status(res, "S8") == FAIL and gate(res, "S8")["je_gruppe"] == {"panel": 1, "x": 0}


def test_stage_one_prints_hits_only_with_digits_blanked(lab: Lab) -> None:
    k = first_chunk(lab, "grenz00")
    lab.note = {("B", "grenz00", k): "this is the earlier rating of 75 and 80"}
    lab.build()
    data, hits, _ = ev.run_hits(lab.paths(), None)
    text = data.decode("utf-8")
    sentences = " ".join(h["satz"] for h in hits)
    assert len(hits) == 7 and '"value"' not in text
    assert "75" not in sentences and "80" not in sentences and "# and #" in sentences


def test_a_chunk_without_enough_valid_ratings_blocks_the_conclusion_a11(lab: Lab) -> None:
    lab.skip_files |= {
        "v4_output_A_1.jsonl",
        "v4_meta_A_1.json",
        "v4_output_A_2.jsonl",
        "v4_meta_A_2.json",
    }
    lab.build()
    res, _ = go(lab)
    assert res["A11"]["n"] == 4 and res["A11"]["kein_schluss"] is True
    assert "A11" in res["entscheidung"]["stufe_a"]["sperren"]
    assert res["entscheidung"]["stufe_a"]["bestanden"] is False
    assert res["entscheidung"]["stufe_a"]["ergebnis"].startswith("kein Schluss")


# ---------------------------------------------------------------- run log (A3, A9, A10), no model id in any output


def test_without_a_run_log_no_statement_about_tiers_but_gates_still_computed(lab: Lab) -> None:
    lab.build()
    res, _ = go(lab, run_log=False)
    assert "Stufen ungeprueft (A3)" in res["kennzeichnung"]
    assert res["laufprotokoll"]["A3"] is True and status(res, "S1") == OK


def test_an_unposted_script_or_hash_list_blocks_the_conclusion_a10(lab: Lab) -> None:
    lab.build()
    log = make_run_log(lab) | {"skript_vor_oeffnen_committet": False}
    res, _ = go(lab, run_log=log)
    assert "explorativ, nicht nach Plan (A10)" in res["kennzeichnung"]
    dec = res["entscheidung"]["stufe_a"]
    assert (
        dec["sperren"] == ["A10"]
        and dec["bestanden"] is False
        and dec["ergebnis"].startswith("kein Schluss")
    )
    assert {g: status(res, g) for g in MUSS_A} == dict.fromkeys(MUSS_A, OK)  # values stay visible


def test_a_model_version_change_within_a_rater_is_labelled_and_the_id_never_leaks(lab: Lab) -> None:
    lab.build()
    log = make_run_log(lab)
    log["instanzen"]["B:4"] = {**log["instanzen"]["B:4"], "version": SENTINEL + "-v2"}
    res, rows = go(lab, run_log=log)
    assert any(x.startswith("Modellversion gewechselt (A9)") for x in res["kennzeichnung"])
    assert res["laufprotokoll"]["A9_versionswechsel"]["B"] is True
    blob = json.dumps(res) + json.dumps(rows)
    assert "SENTINEL" not in blob and SENTINEL not in blob


def test_an_incomplete_run_log_instance_sets_a3(lab: Lab) -> None:
    lab.build()
    log = make_run_log(lab)
    log["instanzen"]["C:6"] = {
        "modell_id": SENTINEL,
        "stufe": "",
        "version": "v",
        "aufwand": "high",
        "a2_verstoesse_frueher": 0,
    }
    res, _ = go(lab, run_log=log)
    assert (
        res["laufprotokoll"]["A3"] is True
        and res["laufprotokoll"]["instanzen"]["C:6"]["pflichtfelder_vollstaendig"] is False
    )


# ---------------------------------------------------------------- stage P-B: R1 and per-rater retest


def _stage_b(tmp_path: Path, mp: pytest.MonkeyPatch, **kw: Any) -> Lab:
    return Lab(tmp_path / "b", mp, "pilot_b", chunk_seed=5, noise_seed=12, **kw)


def test_retest_of_a_clean_panel_meets_r1_and_the_whole_pilot_passes(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.build()
    b = _stage_b(tmp_path, monkeypatch)
    b.build()
    res, _ = go(lab, b)
    r1 = res["stufe_b"]["R1"]
    assert r1["status"] == OK and r1["n"] == 90 and r1["icc21"] > 0.94 and r1["anteil_ge15"] == 0.0
    assert r1["n_paare_mit_drei_ratern_beider_stufen"] == 90  # every pair rested on three raters
    assert (
        res["entscheidung"]["stufe_b"]["R1"] == OK
        and res["entscheidung"]["pilot_bestanden"] is True
    )
    for r in PANEL:
        je = res["stufe_b"]["je_rater"][r]
        assert je["n"] == 90 and set(je) >= {
            "icc21",
            "mittlere_abs_diff",
            "anteil_ge15",
            "verzerrung",
        }
    assert res["stufe_b"]["S8"]["status"] == OK


def test_r1_fails_on_big_jumps_between_the_stages(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.build()
    b = _stage_b(tmp_path, monkeypatch)
    top = sorted(lab.plain, key=lambda o: h_ref(lab.true[o]))[-6:]  # E, F >= 70: -60 never clips
    moved = set(top)
    b.hooks.append(
        lambda r, o, k, v: (
            v.update(E=clip5(v["E"] - 60), F=clip5(v["F"] - 60)) if o in moved else None
        )
    )  # H - 36 on 6 of 90 cards
    b.build()
    res, _ = go(lab, b)
    r1 = res["stufe_b"]["R1"]
    assert r1["status"] == FAIL and r1["anteil_ge15"] == pytest.approx(6 / 90)
    assert res["entscheidung"]["pilot_bestanden"] is False


def test_r1_fails_on_a_low_retest_icc(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.build()
    b = _stage_b(tmp_path, monkeypatch)
    rng = random.Random(9)
    b.hooks.append(
        lambda r, o, k, v: v.update({c: clip5(v[c] + 5 * rng.randint(-4, 4)) for c in CRIT})
    )
    b.build()
    res, _ = go(lab, b)
    assert res["stufe_b"]["R1"]["icc21"] < 0.94 and res["stufe_b"]["R1"]["status"] == FAIL


def test_r1_is_only_computed_when_stage_a_passed(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.build()
    b = _stage_b(tmp_path, monkeypatch)
    b.build()
    res, _ = go(lab, b, old=False)  # K1 unknown: stage A is not passed
    r1 = res["stufe_b"]["R1"]
    assert r1["status"] == UNKNOWN and "nicht berechnet" in r1["grund"] and r1["icc21"] is None
    assert res["entscheidung"]["pilot_bestanden"] is False


def test_stage_b_hits_are_classified_with_stage_a_in_one_list(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.build()
    b = _stage_b(tmp_path, monkeypatch)
    b.note = {("C", "kontrolle00", first_chunk(b, "kontrolle00")): "see the earlier rating"}
    b.build()
    res, _ = go(lab, b, counting=lambda h: h["id"].startswith("pb:"))
    assert res["verweis_treffer"]["n"] == 7 and status(res, "S8") == OK
    assert res["stufe_b"]["S8"]["status"] == FAIL and res["stufe_b"]["S8"]["zaehlende_treffer"] == 7
    assert (
        res["stufe_b"]["R1"]["status"] == OK
    )  # R1 decides the second half; the violation is reported


def test_stage_b_needs_its_own_pin_and_freeze(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.build()
    b = _stage_b(tmp_path, monkeypatch)
    b.build()
    (b.rater / "v4_meta_A_1.json").write_text("{}\n", encoding="utf-8")
    with pytest.raises(ev.RefusedError, match="freeze guard"):
        ev.run_hits(lab.paths(), b.paths())


# ---------------------------------------------------------------- X (other family): reported, not gating


def test_x1_reports_icc_spearman_shift_share_and_per_criterion_shifts(lab: Lab) -> None:
    lab.hooks.append(lambda r, o, k, v: v.update(E=clip5(v["E"] + 10)) if r == "X" else None)
    lab.build()
    res, _ = go(lab)
    x1 = res["X"]["X1"]
    assert x1["n"] == 90 and x1["icc21"] > 0.9 and x1["spearman"] > 0.95
    assert x1["verschiebung_mittel"] == pytest.approx(3.0, abs=0.5)  # 0.3 * 10 on E
    assert (
        x1["je_kriterium"]["E"] == pytest.approx(10.0, abs=1.0)
        and abs(x1["je_kriterium"]["F"]) < 1.0
    )
    assert x1["anteil_ge15"] == 0.0 and len(x1["ci95"]) == 2
    assert x1["schwellen_vollauf"] == {"icc_punkt_min": 0.85, "icc_untere_grenze_min": 0.78,
                                       "spearman_min": 0.85, "verschiebung_max": 6.0, "anteil_max": 0.12}  # fmt: skip
    assert x1["status"] == "nur_berichtet" and res["X"]["anker"]["n"] == 10


def test_x_is_not_a_gate_even_when_it_disagrees_completely(lab: Lab) -> None:
    rng = random.Random(4)
    lab.hooks.append(
        lambda r, o, k, v: v.update({c: 5 * rng.randint(0, 20) for c in CRIT}) if r == "X" else None
    )
    lab.build()
    res, _ = go(lab)
    assert res["X"]["X1"]["icc21"] < 0.5 and res["entscheidung"]["stufe_a"]["bestanden"] is True
    assert "X1" not in res["entscheidung"]["stufe_a"]["muss"]


def test_x_does_not_enter_the_panel_median(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.build()
    base, rows = go(lab)
    other = Lab(tmp_path / "x", monkeypatch)
    other.hooks.append(lambda r, o, k, v: v.update(dict.fromkeys(CRIT, 0)) if r == "X" else None)
    other.build()
    res, rows2 = go(other)
    assert [r["H_ref"] for r in rows] == [r["H_ref"] for r in rows2]
    assert res["stufe_a"]["gates"]["S1"] == base["stufe_a"]["gates"]["S1"]


# ---------------------------------------------------------------- reported figures


def test_h_free_is_only_reported_s4_info_is_the_share_beyond_fifteen(lab: Lab) -> None:
    far = {f"schwer{i:02d}" for i in range(8)} | {"grenz00", "grenz01"}
    lab.hooks.append(
        lambda r, o, k, v: v.update(H=clip5(v["H"] + 25)) if (r == "A" and o in far) else None
    )
    lab.build()
    res, _ = go(lab)
    info = res["stufe_a"]["berichtet"]["S4_info"]
    assert info["A"]["anteil"] == pytest.approx(10 / 90) and info["B"]["anteil"] == 0.0
    assert (
        info["A"]["n"] == 90
        and "verteilung_abs_diff" in res["stufe_a"]["berichtet"]["H_frei"]["je_rater"]["A"]
    )
    assert res["stufe_a"]["berichtet"]["H_frei"]["icc21_a_b_c"] is not None
    assert res["entscheidung"]["stufe_a"]["bestanden"] is True  # the free H gates nothing
    assert (
        "V3a" not in json.dumps(res)
        and "V3c" not in json.dumps(res)
        and "Korridor" not in json.dumps(res)
    )


def test_uncertainty_marks_from_the_range_over_the_three_raters(lab: Lab) -> None:
    lab.hooks.append(
        lambda r, o, k, v: (
            v.update(E={"A": 20, "B": 50, "C": 80}.get(r, 50)) if o == "grenz01" else None
        )
    )
    lab.build()
    _, rows = go(lab)
    row = next(r for r in rows if r["oracle_id"] == "grenz01")
    assert row["marke"] == "unscharf" and row["spannweite"] >= 15 and row["n_rater"] == 3
    assert {r["marke"] for r in rows} <= {"scharf", "mittel", "unscharf"}
    assert ev.mark_of(9.99) == "scharf" and ev.mark_of(10.0) == "mittel"
    assert (
        ev.mark_of(14.99) == "mittel"
        and ev.mark_of(15.0) == "unscharf"
        and ev.mark_of(None) is None
    )


def test_the_scale_top_is_reported_whether_a_panel_median_reaches_75(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.build()
    res, _ = go(lab)
    top = res["stufe_a"]["berichtet"]["spitze"]
    assert top["ge75_vorhanden"] is True and top["max_H"] >= 75 and top["n_ge75"] >= 1
    low = Lab(tmp_path / "low", monkeypatch)
    low.hooks.append(lambda r, o, k, v: v.update({c: min(v[c], 50) for c in CRIT}))
    low.build()
    res2, _ = go(low)
    assert res2["stufe_a"]["berichtet"]["spitze"]["ge75_vorhanden"] is False


def test_chunk_effect_rater_offset_and_kind_offset_are_reported(lab: Lab) -> None:
    lab.hooks.append(
        lambda r, o, k, v: (
            v.update({c: clip5(v[c] + 20) for c in CRIT}) if (r == "B" and k == 2) else None
        )
    )
    lab.build()
    res, _ = go(lab)
    eff = res["stufe_a"]["berichtet"]["chargeneffekt"]["B"]["2"]
    assert eff["auffaellig"] is True and eff["gap_means"] > 4
    assert (
        res["stufe_a"]["berichtet"]["S2"]["status"] in (OK, FAIL)
        and res["stufe_a"]["berichtet"]["S2"]["soll"] is True
    )
    off = res["stufe_a"]["berichtet"]["versatz_anker"]
    assert (
        set(off["je_rater"]) == set(PANEL)
        and "nicht_kreatur" in off["je_art"]
        and "land" in off["je_art"]
    )
    s5 = gate(res, "S5")
    assert set(s5["je_rater"]) == set(PANEL) and set(s5["je_art"]) == {"nicht_kreatur", "land"}


# ---------------------------------------------------------------- command line, outputs, determinism


def _cli(
    lab: Lab,
    out: Path,
    b: Lab | None = None,
    *,
    counting: Callable[[dict[str, Any]], bool] | None = None,
) -> int:
    out.mkdir(parents=True, exist_ok=True)
    common = ["--manifest", str(lab.manifest), "--inputs-dir", str(lab.inputs),
              "--rater-dir", str(lab.rater), "--checksums", str(lab.sums)]  # fmt: skip
    if b:
        common += ["--manifest-b", str(b.manifest), "--inputs-dir-b", str(b.inputs),
                   "--rater-dir-b", str(b.rater), "--checksums-b", str(b.sums)]  # fmt: skip
    assert ev.main(["hits", *common, "--out", str(out / "hits.json")]) == 0
    data = (out / "hits.json").read_bytes()
    cb = classification(data, json.loads(data)["treffer"], counting)
    (out / "cls.json").write_bytes(cb)
    (out / "runlog.json").write_text(json.dumps(make_run_log(lab, b)), encoding="utf-8")
    old = lab.write_old()
    return int(ev.main(["pilot", *common, "--hits", str(out / "hits.json"),
                        "--classification", str(out / "cls.json"),
                        "--classification-sha256", hashlib.sha256(cb).hexdigest(),
                        "--run-log", str(out / "runlog.json"), "--old-ratings", str(old),
                        "--out", str(out / "result.json"), "--report", str(out / "report.md"),
                        "--h-out", str(out / "h_v4_pilot.jsonl"), "--sums-out", str(out / "SHA256SUMS")]))  # fmt: skip


def test_pilot_command_writes_deterministic_outputs_without_model_ids_or_paths(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.hooks.append(lambda r, o, k, v: v.update(K=50) if o == "fm100" else None)
    lab.build()
    b = _stage_b(tmp_path, monkeypatch)
    b.build()
    assert _cli(lab, tmp_path / "o1", b) == 0 and _cli(lab, tmp_path / "o2", b) == 0
    names = ["result.json", "report.md", "h_v4_pilot.jsonl", "SHA256SUMS"]
    for n in names:
        assert (tmp_path / "o1" / n).read_bytes() == (tmp_path / "o2" / n).read_bytes()
        text = (tmp_path / "o1" / n).read_text(encoding="utf-8")
        assert SENTINEL not in text and "SENTINEL" not in text and str(tmp_path) not in text
    sums = (tmp_path / "o1" / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert [x.split("  ")[1] for x in sums] == ["result.json", "report.md", "h_v4_pilot.jsonl"]
    for line in sums:
        digest, name = line.split("  ")
        assert hashlib.sha256((tmp_path / "o1" / name).read_bytes()).hexdigest() == digest
    h_rows = [
        json.loads(x)
        for x in (tmp_path / "o1" / "h_v4_pilot.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(h_rows) == 100 and set(h_rows[0]) == {"oracle_id", "card", "schicht", "kriterien_median", "H_ref", "spannweite", "marke", "n_rater"}  # fmt: skip
    assert [r["oracle_id"] for r in h_rows] == sorted(r["oracle_id"] for r in h_rows)
    res = json.loads((tmp_path / "o1" / "result.json").read_text(encoding="utf-8"))
    assert (
        res["schema"] == "rating-v4-pilot-auswertung-1"
        and res["entscheidung"]["pilot_bestanden"] is True
    )


def test_the_report_lists_every_gate_the_violated_units_and_keeps_unknown_visible(
    lab: Lab, tmp_path: Path
) -> None:
    lab.hooks.append(
        lambda r, o, k, v: v.update(K=50) if o in {"fm100", "fm101", "fm102"} else None
    )
    lab.build()
    res, _ = go(lab, old=False)
    text = ev.report(res)
    for g in (*MUSS_A, "R1", "X1", "S4_info"):
        assert g in text
    assert "UNBEKANNT" in text and "Indiz, nicht Beweis" in text
    assert "Card fm100" in text and "Card fm102" in text  # violated FM units with the failing cap
    assert "| verfehlt" in text or "verfehlt" in text
    assert "nicht bestanden" in text or "kein Schluss" in text


def test_pilot_command_refuses_without_the_classification_file(
    lab: Lab, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lab.build()
    out = tmp_path / "o"
    out.mkdir()
    common = ["--manifest", str(lab.manifest), "--inputs-dir", str(lab.inputs),
              "--rater-dir", str(lab.rater), "--checksums", str(lab.sums)]  # fmt: skip
    assert ev.main(["hits", *common, "--out", str(out / "hits.json")]) == 0
    rc = ev.main(["pilot", *common, "--hits", str(out / "hits.json"),
                  "--classification", str(out / "missing.json"), "--classification-sha256", "0" * 64,
                  "--out", str(out / "r.json"), "--report", str(out / "r.md"),
                  "--h-out", str(out / "h.jsonl"), "--sums-out", str(out / "S")])  # fmt: skip
    assert rc == 2 and "classification file missing" in capsys.readouterr().err
    assert not (out / "r.json").exists()


# ---------------------------------------------------------------- protected-file guard


def _guard_files(tmp_path: Path) -> tuple[Path, Path, Path]:
    d = tmp_path / "protected"
    (d / "sub").mkdir(parents=True)
    f1, f2, f3 = d / "one.txt", d / "two.txt", d / "sub" / "three.txt"
    for f in (f1, f2, f3):
        f.write_text("secret\n", encoding="utf-8")
        os.utime(f, ns=(1_700_000_000_000_000_000, 1_700_000_100_000_000_000))
    return f1, f2, f3


def test_guard_arm_equalises_atime_and_mtime_and_check_is_clean(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    f1, f2, f3 = _guard_files(tmp_path)
    lst = tmp_path / "list.txt"
    lst.write_text(f"# protected files\n{f1}\n\n{f2}\n{f3.parent}\n", encoding="utf-8")
    state = tmp_path / "state.json"
    assert ev.main(["guard-arm", "--list", str(lst), "--out", str(state)]) == 0
    for f in (f1, f2, f3):
        st = f.stat()
        assert st.st_atime_ns == st.st_mtime_ns == 1_700_000_100_000_000_000
    doc = json.loads(state.read_text(encoding="utf-8"))
    assert [Path(x["pfad"]) for x in doc["dateien"]] == sorted(
        [f1, f2, f3]
    )  # directory expanded, sorted
    assert all(x["atime_ns"] == x["mtime_ns"] for x in doc["dateien"])
    capsys.readouterr()
    assert ev.main(["guard-check", "--state", str(state)]) == 0
    assert "0 Verstoesse" in capsys.readouterr().out


def test_guard_check_reports_a_changed_atime_a_changed_mtime_and_a_missing_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    f1, f2, f3 = _guard_files(tmp_path)
    lst = tmp_path / "list.txt"
    lst.write_text(f"{f1}\n{f2}\n{f3}\n", encoding="utf-8")
    state = tmp_path / "state.json"
    assert ev.main(["guard-arm", "--list", str(lst), "--out", str(state)]) == 0
    armed = 1_700_000_100_000_000_000
    os.utime(f1, ns=(armed + 5_000_000_000, armed))  # an access: atime newer, mtime unchanged
    os.utime(f2, ns=(armed, armed + 1))  # a write: mtime changed
    f3.unlink()
    capsys.readouterr()
    assert ev.main(["guard-check", "--state", str(state)]) == 1
    out = capsys.readouterr().out
    assert (
        f"{f1}: atime_geaendert" in out
        and f"{f2}: mtime_geaendert" in out
        and f"{f3}: fehlt" in out
    )
    assert "3 Verstoesse" in out


def test_guard_check_sees_a_real_read_only_when_the_filesystem_updates_atime(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    f1, _, _ = _guard_files(tmp_path)
    lst = tmp_path / "list.txt"
    lst.write_text(f"{f1}\n", encoding="utf-8")
    state = tmp_path / "state.json"
    assert ev.main(["guard-arm", "--list", str(lst), "--out", str(state)]) == 0
    before = f1.stat().st_atime_ns
    f1.read_text(encoding="utf-8")
    updated = f1.stat().st_atime_ns != before
    capsys.readouterr()
    rc = ev.main(["guard-check", "--state", str(state)])
    assert rc == (
        1 if updated else 0
    )  # noatime filesystems cannot show a read: UNKNOWN, not covered


def test_guard_arm_refuses_a_missing_path_and_check_refuses_a_bad_state(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lst = tmp_path / "list.txt"
    lst.write_text(f"{tmp_path / 'nope.txt'}\n", encoding="utf-8")
    assert ev.main(["guard-arm", "--list", str(lst), "--out", str(tmp_path / "s.json")]) == 2
    assert not (tmp_path / "s.json").exists()
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    assert ev.main(["guard-check", "--state", str(bad)]) == 2
    assert "VERWEIGERT" in capsys.readouterr().err


def test_a_guard_that_cannot_see_reads_says_so_instead_of_reporting_a_clean_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    f1, _, _ = _guard_files(tmp_path)
    lst = tmp_path / "list.txt"
    lst.write_text(f"{f1}\n", encoding="utf-8")
    state = tmp_path / "state.json"
    monkeypatch.setattr(ev, "atime_canary", lambda directory: False)  # a noatime filesystem
    assert ev.main(["guard-arm", "--list", str(lst), "--out", str(state)]) == 0
    assert json.loads(state.read_text(encoding="utf-8"))["lesezugriff_sichtbar"] is False
    assert ev.GUARD_BLIND_NOTE in capsys.readouterr().out
    assert ev.main(["guard-check", "--state", str(state)]) == 0
    out = capsys.readouterr().out
    assert "0 Verstoesse" in out and ev.GUARD_BLIND_NOTE in out  # clean count, but not "covered"
    monkeypatch.setattr(ev, "atime_canary", lambda directory: True)
    assert ev.main(["guard-arm", "--list", str(lst), "--out", str(state)]) == 0
    assert json.loads(state.read_text(encoding="utf-8"))["lesezugriff_sichtbar"] is True
    capsys.readouterr()
    assert ev.main(["guard-check", "--state", str(state)]) == 0
    assert ev.GUARD_BLIND_NOTE not in capsys.readouterr().out


def test_the_atime_canary_leaves_no_file_behind_and_matches_the_filesystem(tmp_path: Path) -> None:
    seen = ev.atime_canary(tmp_path)
    assert list(tmp_path.iterdir()) == []
    probe = tmp_path / "probe.txt"
    probe.write_text("x", encoding="utf-8")
    m = probe.stat().st_mtime_ns
    os.utime(probe, ns=(m, m))
    probe.read_bytes()
    assert seen == (probe.stat().st_atime_ns != m)


def test_the_canary_is_skipped_across_devices_and_reported_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    f1, _, _ = _guard_files(tmp_path)
    lst = tmp_path / "list.txt"
    lst.write_text(f"{f1}\n", encoding="utf-8")
    real_stat = Path.stat

    def fake_stat(self: Path, *a: Any, **k: Any) -> os.stat_result:
        st = real_stat(self, *a, **k)
        if self == tmp_path.resolve():
            vals = list(st)
            vals[2] = st.st_dev + 1  # another device than the protected files
            return os.stat_result(vals)
        return st

    monkeypatch.setattr(Path, "stat", fake_stat)
    assert ev.guard_arm(lst)["lesezugriff_sichtbar"] is None

"""Build the web version of the Studio: BUILD without PLAY and SIMULATE, as static files.

The unchanged Studio runs in the browser (Python as WebAssembly, ``integrations/studio_web``). This
script packs what it needs: the pages, the Python code, the repository data the BUILD routes read,
the Studio store in checked parts, and the answers of the first page loads, computed beforehand.
Nothing is uploaded here. Usage and hosting: ``docs/STUDIO_WEB_BUILD.md``.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import gzip
import hashlib
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "integrations" / "studio_web"
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"
CHULANE = "Chulane, Teller of Tales"
TAM = "Tam, the Possibility"

PAGES = (
    "tisch.html",
    "index.html",
    "bewertungen.html",
    "tierliste.html",
    "decks.html",
    "daten.html",
)
OTHER_PAGES = ("theme_sources.html",)
# PLAY and SIMULATE: their addresses say that they need the PC.
ONLY_ON_PC = (
    "partie.html",
    "spielen.html",
    "simulieren.html",
    "spieldeck.html",
    "freunde.html",
)
# Repository data the BUILD routes read while running (the store holds everything imported).
DATA = (
    "config/rules_engines.json",
    "data/card_understanding",
    "data/cards/pilot_card_knowledge.json",
    "data/cards/structural_role_profiles.json",
    "data/cards/xmage_card_facts.json",
    "data/deck_guides",
    "data/decks",
    "data/meta/spellbook_combos.json",
    "data/playstyles",
    "data/ratings",
    "data/research/chulane_rubric_v2_20261118",
    "data/research/chulane_rubric_v4_20261204",
    "data/research/deckbuilder_1655/spellbook_shell_templates.json",
    "data/research/tam_evidence_20261211",
)
DATA_PATTERNS = ("data/research/deckbuilder_1655/mtgjson_printings_1655_*.jsonl",)
# Read requests sent as POST.
COMPUTE = ("POST /api/strength", "POST /api/recommendations")
# The day is part of the answer, or the answer is random.
NEVER_PREPARED = ("/api/data-report", "/api/sample-hand")
# The pages ask for these only after a click, and they are slow to compute.
MORE_REQUESTS = ({"method": "GET", "target": "/api/ratings/tam?players=6", "body": ""},)
SECTIONS = ("_roles", "_commanders", "gc_band_crosstab", "compute_store_signal_rate_alarms")
PRICE_TABLES = (
    "tam_price_snapshot",
    "tam_price_eur",
    "tam_price_print",
    "tam_cardmarket_guide",
    "tam_cardmarket_guide_snapshot",
    "tam_cardmarket_guide_print",
)
PART_BYTES = 16 * 1024 * 1024
MAX_FILE_BYTES = 25 * 1024 * 1024  # Workers static assets, per file
MAX_FILES = 20_000  # Workers static assets, free plan
MAX_FILES_DROPPED = 1000  # Pages, drag and drop
PAGE_BYTES = 16384


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Output:
    """The target folder; files the browser may keep forever carry their hash in the name."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def write(self, name: str, data: bytes) -> None:
        if len(data) > MAX_FILE_BYTES:
            raise SystemExit(f"{name}: {len(data)} Bytes, erlaubt sind {MAX_FILE_BYTES}")
        target = self.folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def write_kept(self, stem: str, suffix: str, data: bytes) -> dict[str, object]:
        digest = sha256(data)
        name = f"fest/{stem}-{digest[:16]}{suffix}"
        self.write(name, data)
        return {"path": name, "sha256": digest, "packed": len(data)}


# -- pinned runtime ----------------------------------------------------------------------------


def runtime_files(cache: Path) -> dict[str, bytes]:
    """The files of ``runtime.lock.json``, from ``cache`` or their public address, checked."""
    lock = json.loads((WEB / "runtime.lock.json").read_text(encoding="utf-8"))
    cache.mkdir(parents=True, exist_ok=True)
    found: dict[str, bytes] = {}
    for entry in lock["files"]:
        name = entry["url"].rsplit("/", 1)[-1]
        held = cache / name
        if not held.is_file():
            with urllib.request.urlopen(entry["url"]) as response:
                held.write_bytes(response.read())
        data = held.read_bytes()
        if sha256(data) != entry["sha256"]:
            raise SystemExit(f"{name}: Prüfsumme stimmt nicht mit runtime.lock.json überein")
        found[name] = data
    return found


# -- the store ---------------------------------------------------------------------------------


def packed_store(source: Path, target: Path) -> None:
    """A compact copy without free pages. The larger page size means fewer reads in the browser."""
    with contextlib.closing(
        sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute(f"PRAGMA page_size={PAGE_BYTES}")
        db.execute("VACUUM INTO ?", (str(target),))
    with contextlib.closing(sqlite3.connect(target)) as db:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("Die Kopie des Stores ist beschädigt")
        db.execute("PRAGMA journal_mode=DELETE")


STARTER_DECK_NOTE = "Repo-Startdeck aus chulane_current.txt"
KNOWN_LOCATION_MARKERS = (
    "location:a_box",
    "location:l_box",
    "location:m_box",
    "A Box",
    "L Box",
    "M Box",
)
_GENERIC_LOCATION_NAMES = frozenset({"", "Unbekannt / nicht direkt belegt", "Standort unbekannt"})


def strip_web_private_data(database: Path) -> tuple[str, ...]:
    """Remove physical storage locations from the web store and VACUUM away freed pages."""
    found: set[str] = set()
    with contextlib.closing(sqlite3.connect(database)) as db:
        for loc_id, loc_name in db.execute(
            "SELECT DISTINCT location_id, location_name FROM card_location"
        ):
            if loc_id and str(loc_id).strip():
                found.add(str(loc_id).strip())
            name = str(loc_name).strip() if loc_name else ""
            if len(name) >= 3 and name not in _GENERIC_LOCATION_NAMES:
                found.add(name)
        db.execute("DELETE FROM card_location")
        db.commit()
        db.execute("VACUUM")
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("Die bereinigte Kopie des Stores ist beschädigt")
        db.execute("PRAGMA journal_mode=DELETE")
    return tuple(sorted(found))


IMPORT_TIMESTAMP_COLUMNS: tuple[tuple[str, str], ...] = (
    ("source", "imported_at"),
    ("deck", "created_at"),
    ("deck_revision", "created_at"),
    ("playgroup_card_atlas", "created_at"),
    ("playgroup_card_atlas", "updated_at"),
    ("playgroup_final_zone", "created_at"),
    ("playgroup_top_commander", "created_at"),
)


def normalize_web_timestamps(database: Path, data_date: str) -> None:
    """Replace import-clock timestamps with ``data_date`` so rebuilt web stores stay byte-stable.

    Genuine source provenance dates (``snapshot_date``, ``released_at``, ``retrieved_at_utc``,
    ``published_at``, ``deck_date``, ``legality_verified_at``, ``last_verified_at``) are untouched.
    """
    stamp = f"{data_date}T00:00:00Z"
    with contextlib.closing(sqlite3.connect(database)) as db:
        tables = {
            str(row[0]) for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        for table, column in IMPORT_TIMESTAMP_COLUMNS:
            if table in tables:
                db.execute(f'UPDATE "{table}" SET "{column}" = ?', (stamp,))
        db.commit()
        db.execute("VACUUM")
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("Die normalisierte Kopie des Stores ist beschädigt")
        db.execute("PRAGMA journal_mode=DELETE")


def _contains_location(value: object, markers: list[str]) -> str | None:
    if isinstance(value, dict):
        if "location_id" in value:
            loc_id = value.get("location_id")
            if loc_id not in (None, "", "location:unknown"):
                return f"location_id={loc_id!r}"
        for key, item in value.items():
            if hit := _contains_location(item, markers):
                return hit
            if isinstance(key, str):
                for marker in markers:
                    if marker in key:
                        return marker
    elif isinstance(value, list):
        for item in value:
            if hit := _contains_location(item, markers):
                return hit
    elif isinstance(value, str):
        for marker in markers:
            if marker in value:
                return marker
    return None


def verify_no_private_data(folder: Path, database: Path, removed_markers: tuple[str, ...]) -> None:
    """Fail closed if any storage location row or string survives in the packed store or answers."""
    with contextlib.closing(sqlite3.connect(database)) as db:
        remaining = int(db.execute("SELECT count(*) FROM card_location").fetchone()[0])
    if remaining:
        raise SystemExit(f"card_location enthält noch {remaining} Zeilen")
    markers = sorted({*KNOWN_LOCATION_MARKERS, *removed_markers})
    raw_db = database.read_bytes()
    for marker in markers:
        if marker.encode("utf-8") in raw_db:
            raise SystemExit(f"Lagerort-Rest in der Web-Datenbank gefunden: {marker!r}")
    fest = folder / "fest"
    if fest.is_dir():
        for path in sorted(fest.glob("antwort-*.json")):
            text = path.read_text(encoding="utf-8", errors="ignore")
            try:
                payload: object = json.loads(text)
            except json.JSONDecodeError:
                payload = None
            if isinstance(payload, (dict, list, str)):
                if isinstance(payload, dict) and payload.get("schema") == "studio-allocation-1":
                    if payload.get("locations_known") is not False:
                        raise SystemExit(f"Lagerort-Status in {path.name} nicht falsch")
                    for card in (payload.get("cards") or {}).values():
                        if isinstance(card, dict) and "locations" in card:
                            raise SystemExit(f"Lagerort-Liste in {path.name} gefunden")
                if hit := _contains_location(payload, markers):
                    raise SystemExit(f"Lagerort-Rest in {path.name} gefunden: {hit}")
            else:
                for marker in markers:
                    if marker in text:
                        raise SystemExit(f"Lagerort-Rest in {path.name} gefunden: {marker!r}")


def refuse_private_state(database: Path) -> None:
    """The package carries public and repository data only: a store somebody already worked in
    (drafts, marks, notes, profiles, prices) is refused, its owner takes a backup file along."""
    from commander_lab.studio import state_export

    with contextlib.closing(sqlite3.connect(database)) as db:
        rows = {name: count for name, count in state_export._user_row_counts(db).items() if count}
        for name in (*state_export.NOT_EXPORTED, *PRICE_TABLES):
            if count := int(db.execute(f"SELECT count(*) FROM {name}").fetchone()[0]):
                rows[name] = count
        non_empty_notes = int(
            db.execute(
                "SELECT count(*) FROM deck_revision "
                "WHERE NOT (deck_id = 'chulane-current' AND note IN ('', ?))",
                (STARTER_DECK_NOTE,),
            ).fetchone()[0]
        )
        if non_empty_notes:
            rows["deck_revision.note"] = non_empty_notes
        decks = [str(row[0]) for row in db.execute("SELECT deck_id FROM deck")]
    # The starter deck of the repository: one deck, one variant, one revision.
    for name in ("deck", "deck_branch", "deck_revision"):
        if rows.get(name) == 1:
            del rows[name]
    if "deck_revision" not in rows:
        rows.pop("deck_revision_card", None)
    if rows or decks not in ([], ["chulane-current"]):
        raise SystemExit(f"Der Store enthält eigene Daten ({rows or decks}); nimm einen frischen.")


def store_parts(out: Output, database: Path) -> dict[str, object]:
    parts: list[dict[str, object]] = []
    at = 0
    digest = hashlib.sha256()
    with database.open("rb") as handle:
        while chunk := handle.read(PART_BYTES):
            digest.update(chunk)
            entry = out.write_kept(
                f"daten-{len(parts):02d}", ".bin", gzip.compress(chunk, 9, mtime=0)
            )
            parts.append({**entry, "at": at, "bytes": len(chunk)})
            at += len(chunk)
    return {
        "version": digest.hexdigest()[:16],
        "bytes": at,
        "packed": sum(int(str(part["packed"])) for part in parts),
        "parts": parts,
    }


# -- prepared answers --------------------------------------------------------------------------


@contextlib.contextmanager
def traced_tables() -> Iterator[set[str]]:
    """The tables every SQLite connection opened in this block reads."""
    seen: set[str] = set()
    original = sqlite3.connect

    def watch(action: int, first: str | None, *_: object) -> int:
        if action == sqlite3.SQLITE_READ and first:
            seen.add(first)
        return sqlite3.SQLITE_OK

    def connect(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        connection: sqlite3.Connection = original(*args, **kwargs)
        connection.set_authorizer(watch)
        return connection

    sqlite3.connect = connect  # type: ignore[assignment]
    try:
        yield seen
    finally:
        sqlite3.connect = original


def groups_of(tables: set[str]) -> list[str]:
    from commander_lab.studio import cache

    return sorted(
        {
            "sources" if name == "source" else cache.TABLE_GROUP[name].value
            for name in tables
            if name in cache.TABLE_GROUP
        }
    )


class Studio:
    """The application on one data folder, asked in this process."""

    def __init__(self, folder: Path) -> None:
        os.environ["COMMANDER_LAB_STUDIO_DATA"] = str(folder)
        os.environ["STUDIO_WEB_SECTIONS"] = str(folder / "keine-vorbereitung.json")
        sys.path.insert(0, str(WEB))
        import backend

        self.backend = backend
        backend.STORE = folder
        backend.start("{}", False)

    def ask(self, method: str, target: str, body: str = "") -> tuple[int, dict[str, str], bytes]:
        headers = json.dumps({"content-type": "application/json", "x-studio": "1"})
        status, answer_headers, answer, _ = asyncio.run(
            self.backend.handle(method, target, headers, body.encode("utf-8"))
        )
        return status, json.loads(answer_headers), answer

    def traced(self, call: Callable[[], Any]) -> tuple[Any, list[str]]:
        from commander_lab.studio import cache

        cache.invalidate()
        with traced_tables() as tables:
            result = call()
        return result, groups_of(tables)


def fill_user_tables(studio: Studio) -> None:
    """Some user data of every kind, so that the reads are also seen where empty tables would
    have ended a computation early. Only in a throw-away copy."""
    with contextlib.closing(sqlite3.connect(studio.backend.STORE / "studio.sqlite3")) as db:
        cards = [str(row[0]) for row in db.execute("SELECT card_id FROM card LIMIT 3")]
        revision = str(db.execute("SELECT revision_id FROM deck_branch LIMIT 1").fetchone()[0])
    writes = [
        ("PUT", f"/api/cards/{cards[0]}/favorite", {"favorite": True}),
        ("PUT", f"/api/cards/{cards[1]}/labels", {"labels": ["Probe"]}),
        ("PUT", "/api/decks/chulane-current/labels", {"labels": ["Probe"]}),
        ("PUT", "/api/strength/profiles/Probe", {"settings": {}}),
        (
            "PUT",
            "/api/decks/chulane-current/branches/main/draft",
            {"base_revision_id": revision, "cards": [{"card_id": cards[2]}]},
        ),
    ]
    for method, target, body in writes:
        status, _, answer = studio.ask(method, target, json.dumps(body))
        if status >= 400:
            raise SystemExit(f"{method} {target}: {status} {answer[:300]!r}")


def prepare(
    out: Output, database: Path, requests: list[dict[str, str]]
) -> tuple[dict[str, object], dict[str, object]]:
    """The answers of ``requests`` and the slow sections of the data report, each with the table
    groups it reads. The page uses one only while none of these groups was written."""
    from commander_lab.bridge_qualification import bridge_qualification
    from commander_lab.studio import data_report, gc_band, signals
    from commander_lab.studio.store import StudioStore

    homes = {
        "_roles": data_report,
        "_commanders": data_report,
        "gc_band_crosstab": gc_band,
        "compute_store_signal_rate_alarms": signals,
    }
    wanted = [
        item
        for item in [*requests, *MORE_REQUESTS]
        if (item["method"] == "GET" or f"{item['method']} {item['target']}" in COMPUTE)
        and not item["target"].startswith(NEVER_PREPARED)
    ]

    def section(name: str, folder: Path) -> Any:
        store = StudioStore.open(folder)
        try:
            argument = store.connection if name == "_roles" else store
            return json.loads(json.dumps(getattr(homes[name], name)(argument)))
        finally:
            store.close()

    answers: dict[str, dict[str, object]] = {}
    sections: dict[str, dict[str, Any]] = {}
    reads: dict[str, set[str]] = {}
    with tempfile.TemporaryDirectory() as scratch:
        for filled in (False, True):
            folder = Path(scratch) / ("gefüllt" if filled else "frisch")
            folder.mkdir()
            shutil.copyfile(database, folder / "studio.sqlite3")
            studio = Studio(folder)
            if filled:
                fill_user_tables(studio)
            for item in wanted:
                key = f"{item['method']} {item['target']}\n{item['body']}"

                def call(
                    item: dict[str, str] = item, studio: Studio = studio
                ) -> tuple[int, dict[str, str], bytes]:
                    return studio.ask(item["method"], item["target"], item["body"])

                (status, headers, body), groups = studio.traced(call)
                reads.setdefault(key, set()).update(groups)
                if filled or status != 200:
                    continue
                entry = out.write_kept("antwort", ".json", body)
                answers[key] = {"path": entry["path"], "type": headers["content-type"]}
            for name in SECTIONS:

                def compute(name: str = name, folder: Path = folder) -> Any:
                    return section(name, folder)

                value, groups = studio.traced(compute)
                reads.setdefault(name, set()).update(groups)
                if not filled:
                    sections[name] = {"value": value}
    sections["bridge_qualification"] = {"value": bridge_qualification()}
    for key, answer in answers.items():
        answer["reads"] = sorted(reads[key])
    for name, entry in sections.items():
        entry["reads"] = sorted(reads.get(name, set()))
    return dict(answers), dict(sections)


def free_port() -> int:
    with contextlib.closing(socket.socket()) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def recorded_requests(database: Path) -> list[dict[str, str]]:
    """What the pages really ask for, seen in a browser on a throw-away copy of the store."""
    from urllib.parse import quote

    pages = [
        *PAGES,
        *(f"{page}?commander={quote(TAM)}" for page in PAGES),
    ]
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch) / "store"
        folder.mkdir()
        shutil.copyfile(database, folder / "studio.sqlite3")
        port = free_port()
        environment = {**os.environ, "COMMANDER_LAB_STUDIO_DATA": str(folder)}
        server = subprocess.Popen(
            [sys.executable, "-m", "commander_lab.studio", "serve", "--port", str(port)],
            env=environment,
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
        )
        try:
            base = f"http://127.0.0.1:{port}"
            for _ in range(120):
                with contextlib.suppress(OSError), urllib.request.urlopen(f"{base}/api/decks"):
                    break
                time.sleep(0.5)
            result = Path(scratch) / "requests.json"
            subprocess.run(
                ["node", str(WEB / "record.mjs"), base, str(result), *pages],
                check=True,
                cwd=scratch,
            )
            loaded: list[dict[str, str]] = json.loads(result.read_text(encoding="utf-8"))
            return loaded
        finally:
            server.terminate()
            server.wait(timeout=30)


# -- code, data and pages ----------------------------------------------------------------------


def zipped(files: dict[str, bytes]) -> bytes:
    """A reproducible ZIP archive."""
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, files[name])
    return buffer.getvalue()


def git(*arguments: str) -> str:
    done = subprocess.run(["git", *arguments], cwd=ROOT, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def tracked(*names: str) -> list[Path]:
    """The files of the repository under ``names``: nothing that merely lies in the folder."""
    listed = git("ls-files", "-z", "--", *names).split("\0")
    return [ROOT / name for name in sorted(listed) if name]


def data_files() -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    for name in (*DATA, *DATA_PATTERNS):
        paths = tracked(name)
        if not paths:
            raise SystemExit(f"{name} fehlt im Repository")
        found.update({path.relative_to(ROOT).as_posix(): path.read_bytes() for path in paths})
    return found


def source_files() -> dict[str, bytes]:
    found = {
        path.relative_to(ROOT).as_posix(): path.read_bytes()
        for path in tracked("src/commander_lab")
        if not path.is_relative_to(STATIC)
    }
    # ``StaticFiles`` wants its folder; the pages themselves are served without Python.
    found["src/commander_lab/studio/static/leer.txt"] = b""
    return found


def site_files(runtime: dict[str, bytes]) -> dict[str, bytes]:
    """The Python packages, unpacked from their wheels."""
    import io

    found: dict[str, bytes] = {}
    for name, data in runtime.items():
        if not name.endswith(".whl"):
            continue
        with zipfile.ZipFile(io.BytesIO(data)) as wheel:
            for item in wheel.namelist():
                if not item.endswith("/"):
                    found[f"site/{item}"] = wheel.read(item)
    return found


def compiled(files: dict[str, bytes], runtime_folder: Path) -> dict[str, bytes]:
    """``files`` with every module compiled by the very Python that will run it. The sources stay
    beside it for error messages and for code that reads its own file."""
    with tempfile.TemporaryDirectory() as scratch:
        given, made = Path(scratch) / "in.zip", Path(scratch) / "out.zip"
        given.write_bytes(zipped(files))
        subprocess.run(
            ["node", str(WEB / "compile.mjs"), str(runtime_folder), str(given), str(made)],
            check=True,
        )
        with zipfile.ZipFile(made) as archive:
            return {
                name: archive.read(name) for name in archive.namelist() if not name.endswith("/")
            }


def with_shim(name: str, data: bytes) -> bytes:
    text = data.decode("utf-8")
    if text.count("<head>") != 1 or text.count("</head>") != 1:
        raise SystemExit(f"{name}: unerwarteter Kopf")
    text = text.replace("<head>", '<head>\n<script src="/shim.js"></script>', 1)
    text = text.replace("</head>", '<link rel="stylesheet" href="/shim.css">\n</head>', 1)
    return text.encode("utf-8")


def parts_of_other_pages(names: set[str]) -> set[str]:
    """Pages, scripts and styles that no page of this version loads: PLAY and SIMULATE."""
    kept = {*PAGES, *OTHER_PAGES}
    for page in tuple(kept):
        text = (STATIC / page).read_text(encoding="utf-8")
        kept.update(re.findall(r"""(?:src|href)=["'](?:\./|/)?([\w.-]+\.(?:js|css))["']""", text))
    return {n for n in names if "/" not in n and n.endswith((".html", ".js", ".css"))} - kept


def write_pages(out: Output) -> None:
    paths = {
        path.relative_to(STATIC).as_posix(): path
        for path in tracked(STATIC.relative_to(ROOT).as_posix())
    }
    left_out = {*parts_of_other_pages(set(paths)), "curated_view/index.html"}
    for name, path in paths.items():
        if name in left_out:
            continue
        data = path.read_bytes()
        if name.endswith(".html"):
            data = with_shim(name, data)
        out.write(name, data)
    for name in ONLY_ON_PC:
        out.write(name, with_shim(name, (WEB / "nur_pc.html").read_bytes()))
    from commander_lab.studio import curated_snapshot

    page = curated_snapshot.comparison_page()
    out.write("curated_view/index.html", page if isinstance(page, bytes) else page.encode("utf-8"))
    for name in (
        "shell.html",
        "shell_web.js",
        "shell_web.css",
        "shim.js",
        "shim.css",
        "worker.js",
        "slots.js",
        "store_fs.js",
        "icon.svg",
        "app.webmanifest",
        "_headers",
        "robots.txt",
    ):
        out.write(name, (WEB / name).read_bytes())


def header_rules(text: str) -> list[dict[str, object]]:
    """The rules of ``_headers``: a path, then its headers; ``! Name`` takes one away."""
    rules: list[dict[str, Any]] = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            rules.append({"path": line.strip(), "set": [], "drop": []})
        elif line.strip().startswith("!"):
            rules[-1]["drop"].append(line.strip()[1:].strip())
        else:
            name, _, value = line.strip().partition(":")
            rules[-1]["set"].append([name.strip(), value.strip()])
    return rules


def pages_zip(folder: Path) -> bytes:
    """The folder as one file for Cloudflare Pages, to be dropped into the dashboard."""
    files = {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file() and path.name != "_headers"
    }
    worker = (WEB / "site_worker.js").read_text(encoding="utf-8")
    empty = "const HEADER_RULES = [];"
    if worker.count(empty) != 1:
        raise SystemExit("site_worker.js: HEADER_RULES fehlt")
    rules = json.dumps(header_rules((folder / "_headers").read_text(encoding="utf-8")))
    # Without a 404 page Pages answers every unknown address with index.html.
    files["404.html"] = b"<!doctype html><title>404</title><p>404</p>"
    files["_worker.js"] = worker.replace(empty, f"const HEADER_RULES = {rules};").encode()
    if len(files) > MAX_FILES_DROPPED:
        raise SystemExit(f"{len(files)} Dateien, beim Hochladen von Hand sind 1000 erlaubt")
    return zipped(files)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--store",
        type=Path,
        required=True,
        help="fresh Studio data folder (import-all --from-repo)",
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="empty target folder outside the repository"
    )
    parser.add_argument(
        "--cache", type=Path, default=Path(tempfile.gettempdir()) / "studio-web-runtime"
    )
    parser.add_argument("--data-date", required=True, help="date of the card facts, JJJJ-MM-TT")
    parser.add_argument(
        "--requests",
        type=Path,
        help="keep the recorded page requests in this file and reuse it when it exists",
    )
    parser.add_argument(
        "--zip", type=Path, help="also write one file to drop into Cloudflare Pages"
    )
    args = parser.parse_args()
    if args.zip and args.zip.resolve().is_relative_to(ROOT):
        raise SystemExit("--zip muss außerhalb des Repositorys liegen")
    folder: Path = args.out.resolve()
    if folder.is_relative_to(ROOT):
        raise SystemExit("--out muss außerhalb des Repositorys liegen")
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit(f"{folder} ist nicht leer")
    if git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit(
            "Es gibt Änderungen ohne Commit; die Fassung soll einem Commit entsprechen"
        )
    folder.mkdir(parents=True, exist_ok=True)
    out = Output(folder)

    runtime = runtime_files(args.cache)
    for name, data in runtime.items():
        if not name.endswith(".whl"):
            out.write(f"runtime/{name}", data)
    with tempfile.TemporaryDirectory() as scratch:
        database = Path(scratch) / "studio.sqlite3"
        packed_store(args.store / "studio.sqlite3", database)
        refuse_private_state(database)
        removed_locations = strip_web_private_data(database)
        normalize_web_timestamps(database, args.data_date)
        requests = (
            json.loads(args.requests.read_text(encoding="utf-8"))
            if args.requests and args.requests.is_file()
            else recorded_requests(database)
        )
        if args.requests:
            args.requests.write_text(json.dumps(requests, indent=1), encoding="utf-8")
        answers, sections = prepare(out, database, requests)
        verify_no_private_data(folder, database, removed_locations)
        store = store_parts(out, database)
    write_pages(out)

    from commander_lab.studio import cache

    code = compiled(
        {**site_files(runtime), **source_files(), "backend.py": (WEB / "backend.py").read_bytes()},
        folder / "runtime",
    )
    code["web_sections.json"] = json.dumps(sections, ensure_ascii=False).encode("utf-8")
    archives = [
        out.write_kept("programm", ".bin", zipped(code)),
        out.write_kept("wissen", ".bin", zipped(data_files())),
    ]
    config: dict[str, object] = {
        "commit": git("rev-parse", "HEAD"),
        "pages": [*PAGES, *OTHER_PAGES],
        "groups": sorted([*(group.value for group in cache.Group), "sources"]),
        "compute": list(COMPUTE),
        "language": {"key": "studio.workspace.language", "first": "en"},
        "database": {**store, "date": args.data_date},
        "archives": archives,
        "answers": answers,
    }
    config["build"] = sha256(json.dumps(config, sort_keys=True).encode("utf-8"))[:16]
    out.write("web.json", json.dumps(config, ensure_ascii=False).encode("utf-8"))
    files = [path for path in folder.rglob("*") if path.is_file()]
    if len(files) > MAX_FILES:
        raise SystemExit(f"{len(files)} Dateien, erlaubt sind {MAX_FILES}")
    if args.zip:
        args.zip.write_bytes(pages_zip(folder))
    total = sum(path.stat().st_size for path in files)
    print(
        json.dumps(
            {
                "files": len(files),
                "bytes": total,
                "answers": len(answers),
                "store_packed": store["packed"],
                "build": config["build"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

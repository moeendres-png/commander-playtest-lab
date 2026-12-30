"""The web version of the Studio (docs/STUDIO_WEB_BUILD.md): packing, prepared answers, upload."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

from commander_lab.studio import cache
from commander_lab.studio.store import StudioStore

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "integrations" / "studio_web"


def load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"studio_web_{path.stem}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = load(ROOT / "scripts" / "build_studio_web.py")
publish = load(ROOT / "scripts" / "upload_studio_web.py")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    StudioStore.open(tmp_path).close()
    return tmp_path


STARTER = (
    "INSERT INTO deck(deck_id,name,created_at) VALUES('chulane-current','Chulane','2026-01-01')",
    "INSERT INTO deck_revision(revision_id,deck_id,deck_hash,note,created_at) "
    "VALUES('r1','chulane-current','h1','','2026-01-01')",
)


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO deck(deck_id,name,created_at) VALUES('mein-deck','Mein','2026-01-01')",
        "INSERT INTO deck_revision(revision_id,deck_id,deck_hash,note,created_at) "
        "VALUES('r2','chulane-current','h2','meine Notiz','2026-01-02')",
        "UPDATE deck_revision SET note='private Notiz' WHERE revision_id='r1'",
        "INSERT INTO play_note(game_id,note_text,created_at) VALUES('g1','privat','2026-01-01')",
        "INSERT INTO strength_profile(name,spec,created_at) VALUES('x','{}','2026-01-01')",
        "INSERT INTO tam_price_snapshot VALUES(1,'f','s','d','b','i',1,0)",
    ],
)
def test_a_store_with_own_data_is_refused(home: Path, statement: str) -> None:
    database = home / "studio.sqlite3"
    with contextlib.closing(sqlite3.connect(database)) as db:
        for row in STARTER:
            db.execute(row)
        db.commit()
    build.refuse_private_state(database)
    with contextlib.closing(sqlite3.connect(database)) as db:
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute(statement)
        db.commit()
    with pytest.raises(SystemExit, match="eigene Daten"):
        build.refuse_private_state(database)


def test_storage_locations_are_stripped_and_removed_from_sqlite_bytes(
    home: Path, tmp_path: Path
) -> None:
    database = home / "studio.sqlite3"
    with contextlib.closing(sqlite3.connect(database)) as db:
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute(
            "INSERT INTO card_location(card_id,location_id,location_name,location_type,"
            "quantity,exact,unknown_lots,source_id) "
            "VALUES('c1','location:a_box','A Box','physical_storage',1,1,0,'src1')"
        )
        db.execute(
            "INSERT INTO card_location(card_id,location_id,location_name,location_type,"
            "quantity,exact,unknown_lots,source_id) "
            "VALUES('c2','location:z_box','Geheime Kiste','physical_storage',2,1,0,'src1')"
        )
        db.commit()
    target = tmp_path / "packed.sqlite3"
    build.packed_store(database, target)
    removed = build.strip_web_private_data(target)
    assert "location:a_box" in removed and "Geheime Kiste" in removed
    with contextlib.closing(sqlite3.connect(target)) as db:
        assert int(db.execute("SELECT count(*) FROM card_location").fetchone()[0]) == 0
    raw = target.read_bytes()
    for secret in (b"location:a_box", b"A Box", b"location:z_box", b"Geheime Kiste"):
        assert secret not in raw
    out = tmp_path / "out"
    (out / "fest").mkdir(parents=True)
    build.verify_no_private_data(out, target, removed)
    (out / "fest" / "antwort-deadbeef.json").write_text(
        json.dumps({"locations": [{"location_id": "location:a_box", "name": "A Box"}]}),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="Lagerort"):
        build.verify_no_private_data(out, target, removed)
    (out / "fest" / "antwort-deadbeef.json").write_text(
        json.dumps({"schema": "studio-allocation-1", "locations_known": True, "cards": {}}),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="Lagerort"):
        build.verify_no_private_data(out, target, removed)
    (out / "fest" / "antwort-deadbeef.json").write_text(
        json.dumps(
            {
                "schema": "studio-allocation-1",
                "locations_known": False,
                "cards": {"c1": {"locations": [{"name": "x"}]}},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="Lagerort"):
        build.verify_no_private_data(out, target, removed)
    (out / "fest" / "antwort-deadbeef.json").write_text(
        json.dumps({"name": "Geheime Kiste"}, ensure_ascii=True).replace(
            "Geheime", "G\\u0065heime"
        ),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="Lagerort"):
        build.verify_no_private_data(out, target, removed)
    (out / "fest" / "antwort-deadbeef.json").write_text(
        json.dumps({"groups": [{"location_id": "box_1"}]}),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="Lagerort"):
        build.verify_no_private_data(out, target, removed)


def test_repo_starter_note_is_accepted_but_private_note_is_refused(home: Path) -> None:
    database = home / "studio.sqlite3"
    with contextlib.closing(sqlite3.connect(database)) as db:
        db.execute(
            "INSERT INTO deck(deck_id,name,created_at) VALUES('chulane-current','Chulane','2026-01-01')"
        )
        db.execute(
            "INSERT INTO deck_revision(revision_id,deck_id,deck_hash,note,created_at) "
            "VALUES('r1','chulane-current','h1',?,'2026-01-01')",
            (build.STARTER_DECK_NOTE,),
        )
        db.commit()
    build.refuse_private_state(database)
    for bad in (f" {build.STARTER_DECK_NOTE} ", "   ", "meine Notiz"):
        with contextlib.closing(sqlite3.connect(database)) as db:
            db.execute("UPDATE deck_revision SET note=? WHERE revision_id='r1'", (bad,))
            db.commit()
        with pytest.raises(SystemExit, match="eigene Daten"):
            build.refuse_private_state(database)


def test_traced_tables_become_the_groups_of_the_cache(home: Path) -> None:
    with (
        build.traced_tables() as tables,
        contextlib.closing(sqlite3.connect(home / "studio.sqlite3")) as db,
    ):
        db.execute("SELECT count(card_id) FROM card").fetchone()
        db.execute("SELECT count(deck_id) FROM deck").fetchone()
        db.execute("SELECT count(source_id) FROM source").fetchone()
    assert {"card", "deck", "source"} <= tables
    expected = {cache.TABLE_GROUP["card"].value, cache.TABLE_GROUP["deck"].value, "sources"}
    assert set(build.groups_of({"card", "deck", "source"})) == expected
    assert sqlite3.connect.__name__ == "connect"


def test_store_parts_put_together_are_the_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import gzip

    monkeypatch.setattr(build, "PART_BYTES", 1000)
    source = tmp_path / "db"
    source.write_bytes(os.urandom(2500))
    out = build.Output(tmp_path / "out")
    store = build.store_parts(out, source)
    parts = store["parts"]
    assert [part["at"] for part in parts] == [0, 1000, 2000]
    packed = [(out.folder / part["path"]).read_bytes() for part in parts]
    assert b"".join(map(gzip.decompress, packed)) == source.read_bytes()
    assert [hashlib.sha256(data).hexdigest() for data in packed] == [p["sha256"] for p in parts]


def test_a_file_too_large_for_the_host_stops_the_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(build, "MAX_FILE_BYTES", 3)
    with pytest.raises(SystemExit, match="erlaubt sind 3"):
        build.Output(tmp_path).write("x.bin", b"1234")


def test_pages_carry_the_shim_first_and_play_and_simulate_stay_home(tmp_path: Path) -> None:
    build.write_pages(build.Output(tmp_path))
    for name in (*build.PAGES, *build.OTHER_PAGES, *build.ONLY_ON_PC):
        page = (tmp_path / name).read_text(encoding="utf-8")
        first = re.search(r"<script[^>]*>", page)
        assert first is not None and first.group() == '<script src="/shim.js">', name
    for name in build.ONLY_ON_PC:
        page = (tmp_path / name).read_text(encoding="utf-8")
        assert "partie.js" not in page and "spielen.js" not in page and "simulieren.js" not in page
    # Everything the pages load is there, and nothing that only PLAY or SIMULATE loads.
    loaded: set[str] = set()
    for page in tmp_path.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        loaded.update(re.findall(r'(?:src|href)="/?([\w.-]+\.(?:js|css))"', text))
    shell = {"shim.js", "shim.css", "shell_web.js", "shell_web.css", "worker.js", "slots.js"}
    shipped = {path.name for path in tmp_path.iterdir() if path.suffix in {".js", ".css"}}
    assert shipped - shell - {"store_fs.js"} <= loaded <= shipped
    for name in ("partie.js", "simulieren.js", "freunde.js", "partie_freunde.js", "stack_rail.js"):
        assert (build.STATIC / name).is_file() and name not in shipped


def test_the_file_for_pages_carries_its_worker_and_every_header(tmp_path: Path) -> None:
    folder = tmp_path / "web"
    build.write_pages(build.Output(folder))
    (tmp_path / "web.zip").write_bytes(build.pages_zip(folder))
    with zipfile.ZipFile(tmp_path / "web.zip") as archive:
        names = set(archive.namelist())
        worker = archive.read("_worker.js").decode("utf-8")
    assert {"shell.html", "index.html", "_worker.js"} <= names and "_headers" not in names
    line = next(row for row in worker.splitlines() if row.startswith("const HEADER_RULES = "))
    rules = json.loads(line.removeprefix("const HEADER_RULES = ").removesuffix(";"))
    everywhere = dict(next(rule for rule in rules if rule["path"] == "/*")["set"])
    assert "frame-ancestors 'self'" in everywhere["Content-Security-Policy"]
    assert everywhere["X-Robots-Tag"] == "noindex, nofollow"
    written = (build.WEB / "_headers").read_text(encoding="utf-8")
    lines = [row for row in written.splitlines() if row.strip()]
    assert len(lines) == sum(1 + len(rule["set"]) + len(rule["drop"]) for rule in rules)


def test_the_frame_has_every_text_in_both_languages() -> None:
    page = (build.WEB / "shell.html").read_text(encoding="utf-8")
    words = re.findall(r"<(?:h2|p|button)([^>]*)>([^<]+)</", page)
    assert words and all('data-de="' in attributes for attributes, _ in words)
    script = (build.WEB / "shell_web.js").read_text(encoding="utf-8")
    worker = "".join(
        (build.WEB / name).read_text(encoding="utf-8") for name in ("worker.js", "slots.js")
    )
    for text in re.findall(r'(?:step|new Error)\("([^"]+)"', worker):
        assert text in {"sign-in", "locked"} or f'"{text}": "' in script, text
    for text in re.findall(r"new Error\(`\$\{[^}]+\}(: [^`$]+)`\)", worker):
        assert f"/{text}$/" in script, text


def test_shim_css_hides_relative_and_rewritten_play_and_simulate_links() -> None:
    css = (build.WEB / "shim.css").read_text(encoding="utf-8")
    for page in build.ONLY_ON_PC:
        assert f'[href^="{page}"]' in css, page
        assert f'[href*="/{page}"]' in css, page
    assert "display:none!important" in css


def test_files_that_merely_lie_in_the_repository_are_not_packed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(build, "ROOT", tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "fest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "data" / "privat.json").write_text("{}", encoding="utf-8")
    build.git("init", "-q")
    build.git("add", "data/fest.json")
    assert build.tracked("data") == [tmp_path / "data" / "fest.json"]


def test_the_repository_data_named_by_the_build_exists() -> None:
    names = build.data_files()
    assert "data/cards/xmage_card_facts.json" in names
    assert not [name for name in names if "collection" in name.lower() or "price" in name.lower()]


BACKEND = """
import asyncio, importlib.abc, importlib.metadata, json, os, re, sys
sys.path.insert(0, {web!r})
# The browser has only the packages of the lock file: every other one is missing here as well.
name = lambda text: re.sub("[-_.]+", "-", text).lower()
with open({web!r} + "/runtime.lock.json", encoding="utf-8") as lock:
    wheels = {{name(e["url"].rsplit("/", 1)[-1].split("-")[0]) for e in json.load(lock)["files"]}}
missing = {{module for module, owners in importlib.metadata.packages_distributions().items()
           if not wheels.intersection(map(name, owners)) and module != "commander_lab"}}
class Missing(importlib.abc.MetaPathFinder):
    def find_spec(self, module, path=None, target=None):
        if module.split(".")[0] in missing:
            raise ModuleNotFoundError(f"not in the browser: {{module}}", name=module)
assert "uvicorn" in missing and "fastapi" not in missing
sys.meta_path.insert(0, Missing())
import backend
def ask(method, target, body=None):
    raw = b"" if body is None else json.dumps(body).encode()
    head = json.dumps({{"content-type": "application/json", "x-studio": "1"}})
    status, _, answer, report = asyncio.run(backend.handle(method, target, head, raw))
    return status, json.loads(answer), json.loads(report)["values"]
start = json.loads(backend.start("{{}}", True))
{steps}
"""


def in_backend(home: Path, steps: str) -> dict[str, object]:
    """The backend replaces threads for its whole process, so it runs in one of its own."""
    done = subprocess.run(
        [sys.executable, "-c", BACKEND.format(web=str(WEB), steps=steps)],
        env={**os.environ, "COMMANDER_LAB_STUDIO_DATA": str(home)},
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    result: dict[str, object] = json.loads(done.stdout.strip().splitlines()[-1])
    return result


def test_engine_routes_are_refused_and_reads_leave_the_prepared_answers_valid(home: Path) -> None:
    result = in_backend(
        home,
        """
refused = [ask("POST", "/api/" + name, {})[0]
           for name in ("simulations/batch", "games", "campaigns", "experiments", "play/x", "%67ames",
                        "friends/open", "play-decks")]
status, _, after_read = ask("GET", "/api/decks")
print(json.dumps({"start": start, "refused": refused, "status": status, "read": after_read}))
""",
    )
    assert result["refused"] == [403] * 8
    assert result["status"] == 200
    assert set(result["read"].values()) == {0}  # type: ignore[attr-defined]


def test_a_write_raises_its_own_group_and_an_unexplained_change_raises_all(home: Path) -> None:
    result = in_backend(
        home,
        """
status, _, written = ask("PUT", "/api/strength/profiles/Probe", {"settings": {}})
known = json.dumps({"values": written, "counter": backend.database_counter()})
again = json.loads(backend.start(known, True))["values"]
stale = json.dumps({"values": written, "counter": backend.database_counter() - 1})
foreign = json.loads(backend.start(stale, True))["values"]
print(json.dumps({"status": status, "written": written, "again": again, "foreign": foreign}))
""",
    )
    assert result["status"] == 200
    written, again, foreign = result["written"], result["again"], result["foreign"]
    assert isinstance(written, dict) and isinstance(foreign, dict)
    raised = {name for name, number in written.items() if number}
    assert raised == {cache.TABLE_GROUP["strength_profile"].value}
    assert again == written
    assert all(foreign[name] > number for name, number in written.items())
    assert min(foreign.values()) > 1_700_000_000, "numbers from before a move must not come back"


def test_a_backup_replaces_the_state_and_a_broken_one_changes_nothing(home: Path) -> None:
    result = in_backend(
        home,
        f"""
folder = {str(home)!r}
ask("PUT", "/api/strength/profiles/Alt", {{"settings": {{}}}})
backend.export_user_state(folder + "/alt.json.gz")
ask("PUT", "/api/strength/profiles/Neu", {{"settings": {{}}}})
open(folder + "/kaputt.json.gz", "wb").write(b"kaputt")
try:
    backend.replace_user_state(folder + "/kaputt.json.gz")
    refused = False
except Exception:
    refused = True
def names():
    import sqlite3
    with sqlite3.connect(folder + "/studio.sqlite3") as db:
        return sorted(row[0] for row in db.execute("SELECT name FROM strength_profile"))
kept = names()
state = json.loads(backend.replace_user_state(folder + "/alt.json.gz"))["state"]["values"]
print(json.dumps({{"refused": refused, "kept": kept, "back": names(), "state": state}}))
""",
    )
    assert result["refused"] is True
    assert result["kept"] == ["Alt", "Neu"]
    assert result["back"] == ["Alt"]
    state = result["state"]
    assert isinstance(state, dict)
    assert state["import"] == 0 and state["sources"] == 0 and state["profiles"] > 0


def test_manifest_and_upload_form(tmp_path: Path) -> None:
    (tmp_path / "a.css").write_bytes(b"gleich")
    (tmp_path / "a.js").write_bytes(b"gleich")
    (tmp_path / "_headers").write_text("/*\n", encoding="utf-8")
    entries = publish.manifest(tmp_path)
    assert sorted(entries) == ["/a.css", "/a.js"]
    assert entries["/a.css"]["hash"] != entries["/a.js"]["hash"]
    assert entries["/a.css"]["size"] == 6
    files = {digest: path for digest, path in publish.listed(tmp_path).values()}
    assert publish.grouped(files, None) == [list(files)]
    assert publish.grouped(files, [["x"]]) == [["x"]]
    body, kind = publish.form(files, list(files))
    border = kind.split("boundary=")[1].encode()
    assert body.count(b"--" + border) == 3
    assert body.count(base64.b64encode(b"gleich")) == 2
    assert b"Content-Type: text/css; charset=utf-8" in body
    (tmp_path / "x.exe").write_bytes(b"")
    with pytest.raises(SystemExit, match="unbekannter Dateityp"):
        publish.manifest(tmp_path)


def test_headers_keep_the_pages_to_themselves() -> None:
    text = (WEB / "_headers").read_text(encoding="utf-8")
    assert "default-src 'self'" in text and "noindex" in text
    assert "unsafe-inline" not in text and "'unsafe-eval'" not in text
    lock = json.loads((WEB / "runtime.lock.json").read_text(encoding="utf-8"))
    assert all(re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]) for entry in lock["files"])


def test_slots_keep_the_decks_when_a_step_fails() -> None:
    """Runs tests/js/studio_web_slots.test.mjs. No node: skipped, which is NOT_RUN, not a pass."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed")
    done = subprocess.run(
        [node, "--test", str(ROOT / "tests" / "js" / "studio_web_slots.test.mjs")],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-1000:]


def test_prepared_sections_belong_to_the_packed_store_only(home: Path) -> None:
    sections = home / "sections.json"
    names = (
        "_roles",
        "_commanders",
        "_corpus",
        "_audit_counts",
        "gc_band_crosstab",
        "compute_store_signal_rate_alarms",
    )
    sections.write_text(
        json.dumps({name: {"value": "vorbereitet", "reads": ["import"]} for name in names}),
        encoding="utf-8",
    )
    result = in_backend(
        home,
        f"""
backend.SECTIONS = backend.Path({str(sections)!r})
from commander_lab.studio import signals
from commander_lab.studio.store import StudioStore
def value():
    assert set(backend.section_homes()) == {set(names)!r}
    return signals.compute_store_signal_rate_alarms(StudioStore.open(backend.STORE))
backend.start("{{}}", True)
packed = value()
backend.start("{{}}", False)
print(json.dumps({{"packed": packed, "other": value() == "vorbereitet"}}))
""",
    )
    assert result == {"packed": "vorbereitet", "other": False}


def test_tam_commander_name_matches_studio() -> None:
    from commander_lab.studio.finder_pool_core import COMMANDERS

    assert build.TAM == COMMANDERS["tam"] == "Tam, the Possibility"


def test_spellbook_shell_templates_is_bundled_in_web_data() -> None:
    from commander_lab.studio import combos

    rel = combos._TEMPLATES_PATH.resolve().relative_to(ROOT).as_posix()
    assert rel in build.DATA
    packed = build.data_files()
    assert rel in packed


def test_overview_js_shows_not_collected_for_pool_shells_when_status_not_ok() -> None:
    overview_src = (ROOT / "src" / "commander_lab" / "studio" / "static" / "overview.js").read_text(
        encoding="utf-8"
    )
    assert 'combos.template_status === "OK"' in overview_src
    assert '"nicht erfasst"' in overview_src
    assert '"not collected"' in overview_src


def test_normalize_web_timestamps_is_byte_reproducible(tmp_path: Path) -> None:
    stores: list[Path] = []
    for idx, ts in enumerate(("2026-12-27T10:11:12Z", "2026-12-29T22:23:24Z")):
        home = tmp_path / f"s{idx}"
        StudioStore.open(home).close()
        db_path = home / "studio.sqlite3"
        with contextlib.closing(sqlite3.connect(db_path)) as db:
            db.execute(
                "INSERT INTO source(source_id, data_class, title, sha256, snapshot_date, url, imported_at) "
                "VALUES('s1', 'external', 'test', 'abc', '2026-11-12', 'https://example.invalid', ?)",
                (ts,),
            )
            db.execute(
                "INSERT INTO deck(deck_id, name, created_at) VALUES('chulane-current', 'Chulane', ?)",
                (ts,),
            )
            db.execute(
                "INSERT INTO deck_revision(revision_id, deck_id, deck_hash, note, created_at) "
                "VALUES('r1', 'chulane-current', 'h1', '', ?)",
                (ts,),
            )
            db.commit()
        build.normalize_web_timestamps(db_path, "2026-12-29")
        stores.append(db_path)

    assert stores[0].read_bytes() == stores[1].read_bytes()
    with contextlib.closing(sqlite3.connect(stores[0])) as db:
        assert db.execute("SELECT snapshot_date, imported_at FROM source").fetchone() == (
            "2026-11-12",
            "2026-12-29T00:00:00Z",
        )
        assert db.execute("SELECT created_at FROM deck").fetchone() == ("2026-12-29T00:00:00Z",)
    out0, out1 = tmp_path / "o0", tmp_path / "o1"
    out0.mkdir()
    out1.mkdir()
    p0 = build.store_parts(build.Output(out0), stores[0])
    p1 = build.store_parts(build.Output(out1), stores[1])
    assert p0["version"] == p1["version"]

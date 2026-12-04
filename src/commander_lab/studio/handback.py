"""Pack everything the Owner hands back after an acceptance session into one ZIP file.

The acceptance protocol (``docs/STUDIO_ABNAHME_PROTOKOLL.md``, block G) asks for the doctor
JSON, the engine status JSON and the game and series files of the session. This module
collects them with one command so nobody has to find and copy them by hand:

    python -m commander_lab.studio handback [--days N | --all] [--out FILE]

Read-only on the Studio data folder: it never changes, moves or deletes anything there. The
two JSON reports are written with the user's home folder and user name replaced, because
the ZIP leaves the machine (AGENTS.md section 12). Game logs are copied as they are; they
hold game data only.
"""

from __future__ import annotations

import getpass
import hashlib
import json
import time
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from .games import GAMES_FOLDER

DEFAULT_DAYS = 3
GAME_SUFFIXES = (".jsonl.gz", ".jsonl", ".out", ".series.json")
SCHEMA = "studio-handback-1"


def redact(text: str, home: Path | None = None, user: str | None = None) -> str:
    """Replace the home folder (both slash styles) and the user name in a report."""
    home_path = home if home is not None else Path.home()
    user_name = user if user is not None else _user_name()
    out = text
    for variant in {str(home_path), home_path.as_posix(), str(home_path).replace("\\", "\\\\")}:
        if variant and variant not in ("/", "\\", "."):
            out = out.replace(variant, "<HOME>")
    if user_name and len(user_name) >= 3:
        out = out.replace(user_name, "<USER>")
    return out


def _user_name() -> str:
    try:
        return getpass.getuser()
    except Exception:  # no login name available: nothing to redact
        return ""


def select_game_files(games: Path, *, days: float | None, now: float) -> list[Path]:
    """Game, series and log files of the session, newest first; ``days=None`` takes all."""
    if not games.is_dir():
        return []
    cutoff = None if days is None else now - days * 86400
    picked = [
        p
        for p in games.iterdir()
        if p.is_file()
        and p.name.endswith(GAME_SUFFIXES)
        and (cutoff is None or p.stat().st_mtime >= cutoff)
    ]
    return sorted(picked, key=lambda p: (-p.stat().st_mtime, p.name))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect(
    data_dir: Path,
    out: Path,
    *,
    days: float | None = DEFAULT_DAYS,
    doctor: Callable[[Path], dict[str, object]] | None = None,
    engine_status: Callable[[Path], dict[str, object]] | None = None,
    now: float | None = None,
) -> dict[str, object]:
    """Write the ZIP at ``out`` and return its manifest."""
    moment = time.time() if now is None else now
    if doctor is None:
        from .doctor import run_doctor

        def doctor(folder: Path) -> dict[str, object]:
            return run_doctor(folder)

    if engine_status is None:
        from .launch import engine_state

        def engine_status(folder: Path) -> dict[str, object]:
            return {"engine_state": engine_state(folder)}

    members: list[tuple[str, bytes]] = []
    problems: list[str] = []
    for name, producer in (("doctor.json", doctor), ("engine_status.json", engine_status)):
        try:
            payload = producer(data_dir)
            text = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
        except Exception as error:  # a broken report must not stop the rest of the handback
            problems.append(f"{name}: {type(error).__name__}: {error}")
            text = json.dumps({"error": f"{type(error).__name__}: {error}"}, indent=2)
        members.append((name, redact(text).encode("utf-8")))

    pin = data_dir / "engine" / "ENGINE_PIN.txt"
    if pin.is_file():
        members.append(("ENGINE_PIN.txt", pin.read_bytes()))

    files = select_game_files(data_dir / GAMES_FOLDER, days=days, now=moment)
    entries: list[dict[str, object]] = [
        {"name": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        for name, raw in members
    ]
    for path in files:
        entries.append(
            {
                "name": f"{GAMES_FOLDER}/{path.name}",
                "bytes": path.stat().st_size,
                "sha256": _sha256(path),
            }
        )

    manifest: dict[str, object] = {
        "schema": SCHEMA,
        "created_utc": datetime.fromtimestamp(moment, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window": "all" if days is None else f"last {days:g} days",
        "game_files": len(files),
        "files": entries,
        "problems": problems,
        "note": (
            "Bildschirmfotos und das ausgefuellte Protokoll werden nicht gesammelt: bitte von "
            "Hand in die ZIP-Datei legen (docs/STUDIO_ABNAHME_PROTOKOLL.md, Block G)."
        ),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = out.with_name(out.name + ".part")
    with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, raw in members:
            archive.writestr(name, raw)
        for path in files:
            archive.write(path, f"{GAMES_FOLDER}/{path.name}")
        archive.writestr("MANIFEST.json", json.dumps(manifest, indent=2, ensure_ascii=False))
    temp.replace(out)
    return manifest


def default_output(data_dir: Path, now: float | None = None) -> Path:
    stamp = datetime.fromtimestamp(time.time() if now is None else now, UTC).strftime(
        "%Y%m%d-%H%M%S"
    )
    return data_dir / "abgabe" / f"studio-abgabe-{stamp}.zip"

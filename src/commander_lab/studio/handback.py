"""Pack everything the Owner hands back after an acceptance session into one ZIP file.

The acceptance protocol (``docs/STUDIO_ABNAHME_PROTOKOLL.md``, block G) asks for the doctor
JSON, the engine status JSON and the game and series files of the session. This module
collects them with one command so nobody has to find and copy them by hand:

    python -m commander_lab.studio handback [--days N | --all] [--out FILE]

It changes nothing in the Studio data folder except the ZIP it writes below ``<data>/abgabe``
(the folder is created on demand); it never moves or deletes anything there. The
two JSON reports are written with the user's home folder and user name replaced, because
the ZIP leaves the machine (AGENTS.md section 12). The game, log and series files get the same
replacement (they can hold absolute paths: ``log_path`` in a series file, tracebacks in ``.out``),
so the packed bytes, not the originals, are what the manifest hashes.
"""

from __future__ import annotations

import getpass
import gzip
import hashlib
import json
import re
import time
import zipfile
import zlib
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from .games import GAMES_FOLDER

DEFAULT_DAYS = 3
GAME_SUFFIXES = (".jsonl.gz", ".jsonl", ".out", ".series.json")
SCHEMA = "studio-handback-1"
MIN_USER_LENGTH = 4  # shorter names would also hit ordinary words and keys


def _patterns(home: Path | None, user: str | None) -> list[tuple[re.Pattern[str], str]]:
    home_path = home if home is not None else Path.home()
    user_name = user if user is not None else _user_name()
    variants = {
        str(home_path),
        home_path.as_posix(),
        str(home_path).replace("\\", "\\\\"),
        str(home_path).replace("\\", "/"),
    }
    out: list[tuple[re.Pattern[str], str]] = []
    # longest first: a shorter variant must not eat part of a longer one
    for variant in sorted(variants, key=len, reverse=True):
        if variant and variant not in ("/", "\\", "."):
            out.append((re.compile(re.escape(variant), re.IGNORECASE), "<HOME>"))
    if user_name and len(user_name) >= MIN_USER_LENGTH:
        out.append((re.compile(re.escape(user_name), re.IGNORECASE), "<USER>"))
    return out


def redact(text: str, home: Path | None = None, user: str | None = None) -> str:
    """Replace the home folder (all slash styles, any case) and the user name in a report."""
    for pattern, replacement in _patterns(home, user):
        text = pattern.sub(replacement, text)
    return text


def redact_bytes(raw: bytes, home: Path | None = None, user: str | None = None) -> bytes:
    """``redact`` for a text file of unknown encoding.

    Bytes that are not UTF-8 (the JVM writes umlauts in the ANSI code page) survive the round
    trip unchanged through ``surrogateescape``; the paths around them are still replaced.
    """
    text = raw.decode("utf-8", "surrogateescape")
    return redact(text, home, user).encode("utf-8", "surrogateescape")


def _gunzip_lenient(raw: bytes) -> bytes:
    """Whatever a possibly truncated gzip file yields; a killed game leaves such files."""
    inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        return inflater.decompress(raw)
    except zlib.error:
        return b""


def pack_game_file(path: Path, home: Path | None = None, user: str | None = None) -> bytes:
    """The bytes of a game, log or series file as they go into the ZIP (paths redacted)."""
    raw = path.read_bytes()
    if not path.name.endswith(".gz"):
        return redact_bytes(raw, home, user)
    plain = _gunzip_lenient(raw)
    if not plain:  # not gzip at all, or empty: treat the bytes as text
        return redact_bytes(raw, home, user)
    clean = redact_bytes(plain, home, user)
    if clean == plain and _complete_gzip(raw):
        return raw  # nothing to replace: keep the original file byte for byte
    return gzip.compress(clean, mtime=0)


def _complete_gzip(raw: bytes) -> bool:
    try:
        gzip.decompress(raw)
    except (OSError, EOFError):
        return False
    return True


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


def collect(
    data_dir: Path,
    out: Path,
    *,
    days: float | None = DEFAULT_DAYS,
    doctor: Callable[[Path], dict[str, object]] | None = None,
    engine_status: Callable[[Path], dict[str, object]] | None = None,
    now: float | None = None,
    home: Path | None = None,
    user: str | None = None,
) -> dict[str, object]:
    """Write the ZIP at ``out`` and return its manifest (``home``/``user``: for tests)."""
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
            problems.append(redact(f"{name}: {type(error).__name__}: {error}", home, user))
            text = json.dumps({"error": f"{type(error).__name__}: {error}"}, indent=2)
        members.append((name, redact(text, home, user).encode("utf-8")))

    pin = data_dir / "engine" / "ENGINE_PIN.txt"
    if pin.is_file():
        members.append(("ENGINE_PIN.txt", pin.read_bytes()))

    files = select_game_files(data_dir / GAMES_FOLDER, days=days, now=moment)
    for path in files:
        members.append((f"{GAMES_FOLDER}/{path.name}", pack_game_file(path, home, user)))
    entries: list[dict[str, object]] = [
        {"name": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        for name, raw in members
    ]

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
    try:
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, raw in members:
                archive.writestr(name, raw)
            archive.writestr("MANIFEST.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        temp.replace(out)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return manifest


def default_output(data_dir: Path, now: float | None = None) -> Path:
    stamp = datetime.fromtimestamp(time.time() if now is None else now, UTC).strftime(
        "%Y%m%d-%H%M%S"
    )
    return data_dir / "abgabe" / f"studio-abgabe-{stamp}.zip"

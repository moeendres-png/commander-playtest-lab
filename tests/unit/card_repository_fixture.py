"""Synthetic XMage card repositories for tests: an H2 header, never a real database.

The ready marker is written by hand so the tests state its format independently of the code.
"""

from __future__ import annotations

from pathlib import Path

H2_HEADER = b"H:2,"
DATABASE = "cards.h2.mv.db"
MARKER = "cards.ready"


def write_card_repository(db_dir: Path, body: bytes = b"cards", *, ready: bool = True) -> Path:
    """A repository below ``db_dir``; ``ready`` adds the marker of a verified one."""
    db_dir.mkdir(parents=True, exist_ok=True)
    database = db_dir / DATABASE
    database.write_bytes(H2_HEADER + body)
    if ready:
        stat = database.stat()
        (db_dir / MARKER).write_text(f"{stat.st_size}:{stat.st_mtime_ns}", encoding="utf-8")
    return database

"""Environment diagnostics for Commander Studio (``python -m commander_lab.studio doctor``)."""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import os
import re
import sqlite3
import sys
from collections.abc import Callable
from pathlib import Path

from commander_lab.engine.rules.base import (
    DEFAULT_ENGINE_RUNTIME_DIRECTORY,
    ENGINE_RUNTIME_DIRECTORY_ENV,
    RulesEngineError,
)
from commander_lab.engine.rules.full_game import (
    FULL_GAME_SHUTDOWN_GRACEFUL,
    FullGameBridgeClient,
    FullGameProtocolError,
)
from commander_lab.qualification.current_boundary.bridge_launcher import (
    canonical_xmage_engine_pin,
)

from . import deck_book, engine_check, launch
from .store import DATABASE_NAME, STUDIO_DATA_ENV, studio_data_dir

_REQUIRED_IMPORTS: tuple[tuple[str, str], ...] = (
    ("pydantic", "pydantic"),
    ("openpyxl", "openpyxl"),
    ("typer", "typer"),
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
)


def _default_unconfigured_data_dir() -> Path:
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA", "").strip()
        if local:
            return Path(local) / "CommanderStudio"
    return Path.home() / ".local" / "share" / "commander-studio"


def _resolve_data_folder(data_folder: str | Path | None) -> tuple[Path, bool, str | None]:
    if data_folder is not None:
        return Path(data_folder).expanduser().resolve(), True, None
    try:
        return studio_data_dir().resolve(), True, None
    except RuntimeError as exc:
        for env_key in (STUDIO_DATA_ENV, "COMMANDER_LAB_OWNER_DATA"):
            raw = os.environ.get(env_key, "").strip()
            if raw:
                return Path(raw).expanduser().resolve(), True, str(exc)
        return _default_unconfigured_data_dir().resolve(), False, None


def _is_dir_writable(target: Path) -> bool:
    if target.exists():
        return target.is_dir() and os.access(target, os.W_OK)
    for ancestor in target.parents:
        if ancestor.exists():
            return ancestor.is_dir() and os.access(ancestor, os.W_OK)
    return False


def _repo_built_jar() -> Path:
    return (
        launch._repository_root()
        / "engine-bridge"
        / "target"
        / "xmage-engine-bridge-0.1.0-SNAPSHOT.jar"
    )


def _check_python() -> dict[str, object]:
    major, minor, micro = sys.version_info[:3]
    version = f"{major}.{minor}.{micro}"
    ok = (major, minor) >= (3, 12)
    return {
        "name": "python",
        "status": "PASS" if ok else "FAIL",
        "required": True,
        "version": version,
        "executable": sys.executable,
        "detail": f"Python {version}" if ok else f"Python {version} (< 3.12)",
        "remediation": None if ok else "Python 3.12 oder neuer installieren.",
    }


def _check_dependencies(
    importer: Callable[[str], object] = importlib.import_module,
) -> dict[str, object]:
    missing: list[str] = []
    for dist_name, module_name in _REQUIRED_IMPORTS:
        try:
            importer(module_name)
        except ImportError:
            missing.append(dist_name)
    ok = not missing
    return {
        "name": "dependencies",
        "status": "PASS" if ok else "FAIL",
        "required": True,
        "missing": missing,
        "detail": "Alle Kern- und Studio-Pakete importierbar."
        if ok
        else f"Fehlende Pakete: {', '.join(missing)}",
        "remediation": None if ok else 'pip install -e ".[api]" (oder requirements/lock.txt)',
    }


def _parse_env_command() -> tuple[list[str] | None, str | None]:
    raw = os.environ.get(launch.ENGINE_COMMAND_ENV, "").strip()
    if not raw:
        return None, None
    try:
        tokens = list(launch.parse_command_text(raw))
    except ValueError as exc:
        return [], f"Ungültiger Startbefehl in {launch.ENGINE_COMMAND_ENV}: {exc}"
    return tokens, None


def _check_java(env_cmd: list[str] | None, env_err: str | None) -> dict[str, object]:
    if env_err is not None:
        return {
            "name": "java",
            "status": "FAIL",
            "required": True,
            "detail": env_err,
            "remediation": f"{launch.ENGINE_COMMAND_ENV} korrigieren oder entfernen.",
        }
    if env_cmd is not None:
        if not env_cmd or not engine_check._runnable(env_cmd[0]):
            shown = env_cmd[0] if env_cmd else "(leer)"
            return {
                "name": "java",
                "status": "FAIL",
                "required": True,
                "executable": shown,
                "detail": f"Startprogramm aus {launch.ENGINE_COMMAND_ENV} fehlt: {shown}",
                "remediation": "Gültigen Engine-Startbefehl setzen oder Umgebungsvariable entfernen.",
            }
        if not launch._is_java_launcher(env_cmd):
            return {
                "name": "java",
                "status": "PASS",
                "required": True,
                "executable": env_cmd[0],
                "detail": f"Benutzerdefinierter Engine-Launcher: {env_cmd[0]}",
                "remediation": None,
            }
        java = env_cmd[0]
    else:
        java = launch._java_executable() or ""
    if not java:
        return {
            "name": "java",
            "status": "FAIL",
            "required": True,
            "executable": None,
            "major_version": None,
            "detail": f"Java {launch.MIN_JAVA_MAJOR}+ nicht gefunden (PATH und JAVA_HOME leer).",
            "remediation": "Eclipse Temurin JDK 17 oder neuer installieren und JAVA_HOME/PATH setzen.",
        }
    major = launch._java_major(java)
    if major is None:
        return {
            "name": "java",
            "status": "FAIL",
            "required": True,
            "executable": java,
            "major_version": None,
            "detail": f"Java-Version unter {java} nicht lesbar.",
            "remediation": f"Funktionsfähiges JDK {launch.MIN_JAVA_MAJOR}+ verwenden.",
        }
    if major < launch.MIN_JAVA_MAJOR:
        return {
            "name": "java",
            "status": "FAIL",
            "required": True,
            "executable": java,
            "major_version": major,
            "detail": f"Java {major} gefunden ({java}), nötig ist >= {launch.MIN_JAVA_MAJOR}.",
            "remediation": f"JDK {launch.MIN_JAVA_MAJOR} oder neuer installieren.",
        }
    return {
        "name": "java",
        "status": "PASS",
        "required": True,
        "executable": java,
        "major_version": major,
        "detail": f"Java {major} ({java})",
        "remediation": None,
    }


def _resolve_active_jar(data_dir: Path, env_cmd: list[str] | None) -> Path | None:
    if env_cmd is not None:
        return launch.jar_path_for_command(env_cmd)
    return data_dir / launch.ENGINE_JAR


def _check_engine_bridge(
    data_dir: Path,
    env_cmd: list[str] | None,
    env_err: str | None,
    qual: dict[str, object],
) -> dict[str, object]:
    if env_err is not None:
        return {
            "name": "engine_bridge",
            "status": "FAIL",
            "required": True,
            "detail": env_err,
            "remediation": f"{launch.ENGINE_COMMAND_ENV} korrigieren.",
        }
    jar_path = _resolve_active_jar(data_dir, env_cmd)
    if env_cmd is not None and jar_path is None:
        if "-jar" in env_cmd:
            return {
                "name": "engine_bridge",
                "status": "FAIL",
                "required": True,
                "mode": "env_command",
                "jar_path": None,
                "sha256": None,
                "bridge_qualification": qual,
                "detail": f"Fehlender JAR-Pfad nach -jar in {launch.ENGINE_COMMAND_ENV}.",
                "remediation": f"{launch.ENGINE_COMMAND_ENV} korrigieren oder entfernen.",
            }
        return {
            "name": "engine_bridge",
            "status": "PASS",
            "required": True,
            "mode": "env_command",
            "jar_path": None,
            "sha256": None,
            "bridge_qualification": qual,
            "detail": f"Über {launch.ENGINE_COMMAND_ENV} konfiguriert (ohne -jar).",
            "remediation": None,
        }
    if jar_path is None:
        return {
            "name": "engine_bridge",
            "status": "FAIL",
            "required": True,
            "jar_path": None,
            "sha256": None,
            "bridge_qualification": qual,
            "detail": "Kein Bridge-JAR-Pfad auflösbar.",
            "remediation": f"{launch.ENGINE_COMMAND_ENV} oder Datenordner prüfen.",
        }
    if not jar_path.is_file():
        repo_jar = _repo_built_jar()
        if repo_jar.is_file():
            remediation = (
                f"Bereitstellen mit: python scripts/provision_engine_bridge.py "
                f"--source {repo_jar} --data-dir {data_dir}"
            )
        else:
            remediation = (
                "Release-JAR herunterladen oder im Repo bauen (mvn -B verify in engine-bridge/) "
                "und mit scripts/provision_engine_bridge.py in den Datenordner kopieren."
            )
        return {
            "name": "engine_bridge",
            "status": "FAIL",
            "required": True,
            "jar_path": str(jar_path),
            "sha256": None,
            "bridge_qualification": qual,
            "detail": f"Bridge-JAR fehlt: {jar_path}",
            "remediation": remediation,
        }
    sha256 = launch._file_sha256(jar_path)
    return {
        "name": "engine_bridge",
        "status": "PASS",
        "required": True,
        "jar_path": str(jar_path),
        "sha256": sha256,
        "bridge_qualification": qual,
        "detail": (
            f"Bridge-JAR vorhanden: {jar_path} "
            f"(sha256={sha256[:12] if sha256 else '?'}, qual={qual.get('status')})"
        ),
        "remediation": None,
    }


def _check_engine_pin(jar_path: Path | None, expected_pin: str) -> dict[str, object]:
    if jar_path is None or not jar_path.is_file():
        return {
            "name": "engine_pin",
            "status": "WARN",
            "required": False,
            "expected_pin": expected_pin,
            "recorded_pin": None,
            "detail": f"Pin-Abgleich übersprungen (keine JAR-Datei; Soll-Pin {expected_pin[:10]}).",
            "remediation": None,
        }
    pin_file = jar_path.parent / "ENGINE_PIN.txt"
    if not pin_file.is_file():
        return {
            "name": "engine_pin",
            "status": "WARN",
            "required": False,
            "expected_pin": expected_pin,
            "recorded_pin": None,
            "detail": f"ENGINE_PIN.txt fehlt neben {jar_path.name} (Soll-Pin {expected_pin[:10]}).",
            "remediation": (
                "Zur eindeutigen Pin-Zuordnung über scripts/provision_engine_bridge.py --source bereitstellen."
            ),
        }
    recorded = pin_file.read_text(encoding="utf-8").strip()
    matches = recorded == expected_pin
    return {
        "name": "engine_pin",
        "status": "PASS" if matches else "FAIL",
        "required": True,
        "expected_pin": expected_pin,
        "recorded_pin": recorded,
        "detail": (
            f"Engine-Pin stimmt überein ({expected_pin[:10]})."
            if matches
            else f"Pin-Abweichung: installiert {recorded[:10]}, erwartet {expected_pin[:10]}."
        ),
        "remediation": None
        if matches
        else "Passende Bridge-JAR zum aktuellen Pin neu bereitstellen.",
    }


def _check_appcds(jar_path: Path | None) -> dict[str, object]:
    if jar_path is None or not jar_path.is_file():
        return {
            "name": "appcds_archive",
            "status": "WARN",
            "required": False,
            "archive_path": None,
            "archive_matches_jar": None,
            "detail": "AppCDS-Archiv nicht geprüft (keine JAR-Datei).",
            "remediation": None,
        }
    archive = launch.appcds_archive_path(jar_path)
    rebuild_cmd = (
        f"python -m commander_lab.studio build-appcds --jar {jar_path} "
        "(oder scripts/provision_engine_bridge.py --appcds)"
    )
    if not archive.is_file():
        return {
            "name": "appcds_archive",
            "status": "WARN",
            "required": False,
            "archive_path": str(archive),
            "archive_matches_jar": False,
            "detail": (
                f"Empfohlenes AppCDS-Archiv fehlt ({archive}); "
                "Serien und Partien starten ohne schnelleres Klassenladen."
            ),
            "remediation": (
                f"Empfohlen einmalig erzeugen mit: {rebuild_cmd}. Nach jedem JAR-Wechsel neu bauen."
            ),
        }

    sidecar = launch.appcds_jar_sha256_path(archive)
    if sidecar.is_file():
        recorded_sha = sidecar.read_text(encoding="utf-8").strip()
        current_sha = launch._file_sha256(jar_path)
        if not recorded_sha or current_sha is None or recorded_sha != current_sha:
            return {
                "name": "appcds_archive",
                "status": "WARN",
                "required": False,
                "archive_path": str(archive),
                "archive_matches_jar": False,
                "detail": (
                    f"AppCDS-Archiv passt nicht zur aktuellen Bridge-JAR ({archive}); "
                    "die JVM ignoriert unpassende Archive."
                ),
                "remediation": f"Nach dem JAR-Wechsel neu erzeugen mit: {rebuild_cmd}.",
            }

    try:
        archive_older = archive.stat().st_mtime_ns < jar_path.stat().st_mtime_ns
    except OSError:
        archive_older = False
    if archive_older:
        return {
            "name": "appcds_archive",
            "status": "WARN",
            "required": False,
            "archive_path": str(archive),
            "archive_matches_jar": False,
            "detail": (
                f"AppCDS-Archiv ist älter als die Bridge-JAR ({archive}); "
                "die JVM ignoriert veraltete Archive."
            ),
            "remediation": f"Nach dem JAR-Wechsel neu erzeugen mit: {rebuild_cmd}.",
        }

    return {
        "name": "appcds_archive",
        "status": "PASS",
        "required": False,
        "archive_path": str(archive),
        "archive_matches_jar": True,
        "detail": f"AppCDS-Archiv vorhanden und passend zur Bridge-JAR: {archive}",
        "remediation": None,
    }


def _check_card_knowledge() -> dict[str, object]:
    ok = deck_book.sim_readiness_available()
    return {
        "name": "card_knowledge",
        "status": "PASS" if ok else "FAIL",
        "required": True,
        "detail": "Kartenliste/Pilot-Kartenwissen lesbar."
        if ok
        else "Kartenliste/Pilot-Kartenwissen nicht lesbar.",
        "remediation": None
        if ok
        else "Repository-Vollständigkeit prüfen (Kartenfakten für Engine-Prüfung fehlen).",
    }


def _check_sqlite_database(db_path: Path) -> str | None:
    """Verify an existing Studio SQLite database is readable without modifying it."""
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
        row = conn.execute("PRAGMA quick_check(1)").fetchone()
        if row is None or row[0] != "ok":
            return f"Unerwartetes Prüfergebnis: {row!r}"
        return None
    except sqlite3.Error as exc:
        return str(exc)
    finally:
        if conn is not None:
            with contextlib.suppress(sqlite3.Error):
                conn.close()


def _check_studio_data(
    data_dir: Path, configured: bool, data_err: str | None = None
) -> dict[str, object]:
    if data_err is not None:
        return {
            "name": "studio_data",
            "status": "FAIL",
            "required": True,
            "data_dir": str(data_dir),
            "configured": configured,
            "database_exists": False,
            "detail": f"Ungültiger Studio-Datenordner: {data_err}",
            "remediation": f"{STUDIO_DATA_ENV} auf einen Ordner außerhalb des Repositories setzen.",
        }
    writable = _is_dir_writable(data_dir)
    db_path = data_dir / DATABASE_NAME
    has_db = db_path.is_file()
    if not writable:
        return {
            "name": "studio_data",
            "status": "FAIL",
            "required": True,
            "data_dir": str(data_dir),
            "configured": configured,
            "database_exists": has_db,
            "detail": f"Studio-Datenordner nicht beschreibbar: {data_dir}",
            "remediation": f"Schreibrechte prüfen oder {STUDIO_DATA_ENV} auf einen beschreibbaren Pfad setzen.",
        }
    if has_db:
        db_error = _check_sqlite_database(db_path)
        if db_error is not None:
            return {
                "name": "studio_data",
                "status": "FAIL",
                "required": True,
                "data_dir": str(data_dir),
                "configured": configured,
                "database_exists": True,
                "database_valid": False,
                "detail": f"Studio-Datenbank beschädigt oder nicht lesbar ({db_path}): {db_error}",
                "remediation": "Beschädigte studio.sqlite3 sichern/prüfen oder einen gültigen Datenordner angeben.",
            }
    if not configured:
        return {
            "name": "studio_data",
            "status": "WARN",
            "required": False,
            "data_dir": str(data_dir),
            "configured": False,
            "database_exists": has_db,
            "detail": (
                f"{STUDIO_DATA_ENV} ist nicht gesetzt (Standardpfad: {data_dir}, "
                f"Datenbank {'vorhanden' if has_db else 'noch nicht angelegt'})."
            ),
            "remediation": f"Mit --data, {STUDIO_DATA_ENV} oder scripts/studio_start.sh/.ps1 starten.",
        }
    return {
        "name": "studio_data",
        "status": "PASS",
        "required": True,
        "data_dir": str(data_dir),
        "configured": True,
        "database_exists": has_db,
        "detail": (
            f"Datenordner bereit: {data_dir} "
            f"(Datenbank {'vorhanden' if has_db else 'wird bei erstem Start angelegt'})"
        ),
        "remediation": None,
    }


_UNC_PREFIX_RE = re.compile(r"^(?:\\\\|//)[^\\/]+[\\/][^\\/]+")


def is_unc_or_network_path(raw: str | Path) -> bool:
    """Return True for Windows/WSL UNC share paths (e.g. ``\\\\wsl.localhost\\...``)."""
    text = str(raw).strip()
    if not text:
        return False
    lowered = text.lower()
    if lowered.startswith(("nio://wsl.localhost/", "nio://wsl$/")):
        return True
    if lowered.startswith(("\\\\?\\unc\\", "//?/unc/")):
        return True
    if lowered.startswith(("\\\\?\\", "//?/", "\\\\.\\", "//./")):
        return False
    if lowered.startswith(("\\\\wsl.localhost\\", "\\\\wsl$\\", "//wsl.localhost/", "//wsl$/")):
        return True
    return bool(_UNC_PREFIX_RE.match(text))


def _resolve_engine_runtime_dir_raw() -> tuple[str, Path, bool]:
    configured = os.environ.get(ENGINE_RUNTIME_DIRECTORY_ENV, "").strip()
    raw = configured or DEFAULT_ENGINE_RUNTIME_DIRECTORY
    expanded = Path(raw).expanduser()
    try:
        resolved = expanded.resolve()
    except OSError:
        resolved = expanded
    return raw, resolved, bool(configured)


def _check_engine_runtime_dir(data_dir: Path) -> dict[str, object]:
    raw_runtime, resolved_runtime, configured = _resolve_engine_runtime_dir_raw()
    cwd_raw: str | Path = ""
    if not Path(raw_runtime).expanduser().is_absolute():
        try:
            cwd_raw = Path.cwd()
        except OSError:
            cwd_raw = os.environ.get("PWD", "")
    unc_runtime = (
        is_unc_or_network_path(raw_runtime)
        or is_unc_or_network_path(resolved_runtime)
        or (bool(cwd_raw) and is_unc_or_network_path(cwd_raw))
    )
    unc_data = is_unc_or_network_path(data_dir)
    if unc_runtime:
        return {
            "name": "engine_runtime_dir",
            "status": "FAIL",
            "required": True,
            "configured": configured,
            "runtime_dir": str(resolved_runtime),
            "detail": (
                f"UNC-/WSL-Netzpfad für Engine-Laufzeit erkannt ({raw_runtime}): H2-MVStore-Dateisperren "
                "(FileChannel.tryLock) schlagen dort mit IOException: Unzulässige Funktion fehl."
            ),
            "remediation": (
                f"{ENGINE_RUNTIME_DIRECTORY_ENV} auf ein lokales NTFS-Verzeichnis "
                "(z. B. C:\\CommanderStudio\\engine-runtime) setzen oder das Repository auf "
                "eine lokale Festplatte statt unter \\\\wsl.localhost\\ klonen."
            ),
        }
    if unc_data:
        return {
            "name": "engine_runtime_dir",
            "status": "FAIL",
            "required": True,
            "configured": configured,
            "runtime_dir": str(resolved_runtime),
            "detail": (
                f"UNC-/WSL-Netzpfad für Studio-Datenordner erkannt ({data_dir}): "
                "SQLite-/H2-Sperren sind über UNC-/WSL-Netzpfade unzuverlässig."
            ),
            "remediation": (
                f"{STUDIO_DATA_ENV} bzw. --data auf ein lokales NTFS-Verzeichnis "
                "(z. B. %LOCALAPPDATA%\\CommanderStudio) setzen."
            ),
        }
    if resolved_runtime.exists() and not resolved_runtime.is_dir():
        return {
            "name": "engine_runtime_dir",
            "status": "FAIL",
            "required": True,
            "configured": configured,
            "runtime_dir": str(resolved_runtime),
            "detail": (f"Engine-Laufzeitpfad kollidiert mit regulärer Datei: {resolved_runtime}"),
            "remediation": (
                f"{ENGINE_RUNTIME_DIRECTORY_ENV} auf ein Verzeichnis setzen oder Datei entfernen."
            ),
        }
    if not _is_dir_writable(resolved_runtime):
        return {
            "name": "engine_runtime_dir",
            "status": "FAIL",
            "required": True,
            "configured": configured,
            "runtime_dir": str(resolved_runtime),
            "detail": f"Engine-Laufzeitordner nicht beschreibbar: {resolved_runtime}",
            "remediation": (
                f"Schreibrechte prüfen oder {ENGINE_RUNTIME_DIRECTORY_ENV} auf ein beschreibbares "
                "lokales Verzeichnis setzen."
            ),
        }
    return {
        "name": "engine_runtime_dir",
        "status": "PASS",
        "required": True,
        "configured": configured,
        "runtime_dir": str(resolved_runtime),
        "detail": f"Engine-Laufzeitordner lokal beschreibbar (kein UNC-/WSL-Netzpfad): {resolved_runtime}",
        "remediation": None,
    }


def _collect_local_diagnostics(
    exc: BaseException,
    stderr_tail: tuple[str, ...] | list[str] | None,
) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    raw_diag = getattr(exc, "diagnostics", None)
    if isinstance(raw_diag, (tuple, list)):
        for entry in raw_diag:
            text = str(entry).strip()
            if text and text not in seen:
                seen.add(text)
                lines.append(text)
    if stderr_tail:
        for entry in stderr_tail:
            text = str(entry).rstrip()
            if text and text not in seen:
                seen.add(text)
                lines.append(text)
    if not lines:
        lines.append(str(exc))
    return lines[-30:]


def _resolve_bridge_smoke_command(
    data_dir: Path,
    env_cmd: list[str] | None,
    env_err: str | None,
) -> tuple[tuple[str, ...] | None, str | None]:
    if env_err is not None:
        return None, env_err
    base = tuple(env_cmd) if env_cmd is not None else launch.engine_command(data_dir)
    if not base:
        return None, ("Kein startbarer Bridge-Befehl verfügbar (Java 17+ oder Bridge-JAR fehlt).")
    interactive = launch.interactive_bridge_command(base)
    return (interactive if interactive is not None else base), None


#: The first ``import_deck`` in a new runtime folder builds the engine's card database (more than
#: 30 s on four cores); a shorter limit reports a healthy fresh installation as broken.
BRIDGE_SMOKE_TIMEOUT_SECONDS = 300.0


def _smoke_deck_payload() -> dict[str, object]:
    deck_hash = hashlib.sha256(b"studio-doctor-bridge-smoke").hexdigest()
    return {
        "deck_id": "studio-doctor-bridge-smoke",
        "deck_hash": deck_hash,
        "mainboard": ["Forest"] * 99,
        "commander_names": ["Omnath, Locus of Mana"],
        "sideboard": [],
    }


def _check_bridge_smoke(
    data_dir: Path,
    env_cmd: list[str] | None,
    env_err: str | None,
) -> dict[str, object]:
    """Run an operator-only live ``start_engine`` + ``import_deck`` bridge smoke."""
    command, resolve_err = _resolve_bridge_smoke_command(data_dir, env_cmd, env_err)
    if command is None:
        return {
            "name": "bridge_smoke",
            "status": "FAIL",
            "required": True,
            "detail": f"Live-Bridge-Smoke nicht startbar: {resolve_err}",
            "remediation": "Vorherige [FAIL]-Punkte (java / engine_bridge) beheben und erneut prüfen.",
            "local_only_diagnostics": [str(resolve_err)],
        }
    try:
        client = FullGameBridgeClient(
            command,
            request_timeout_seconds=BRIDGE_SMOKE_TIMEOUT_SECONDS,
        )
        with client:
            started = client.request("start_engine")
            lane = started.get("lane") if isinstance(started, dict) else None
            imported = client.request("import_deck", {"deck": _smoke_deck_payload()})
            handle = imported.get("deck_handle") if isinstance(imported, dict) else None
            handle_id = str(handle.get("handle_id", "")).strip() if isinstance(handle, dict) else ""
            if not handle_id:
                raise FullGameProtocolError(
                    "import_deck lieferte keine deck_handle.handle_id",
                    code="BRIDGE_SMOKE_INVALID_HANDLE",
                    diagnostics=tuple(client.stderr_tail),
                )
        if client.shutdown_disposition != FULL_GAME_SHUTDOWN_GRACEFUL:
            raise FullGameProtocolError(
                f"Bridge fuhr nicht sauber herunter: {client.shutdown_disposition}",
                code="BRIDGE_SMOKE_UNGRACEFUL_SHUTDOWN",
                diagnostics=(
                    f"Bridge fuhr nicht sauber herunter: {client.shutdown_disposition}",
                    *client.stderr_tail,
                ),
            )
    except (FullGameProtocolError, RulesEngineError, OSError, RuntimeError, ValueError) as exc:
        code = getattr(exc, "code", None) or type(exc).__name__
        stderr_tail = getattr(locals().get("client"), "stderr_tail", ())
        diag_lines = _collect_local_diagnostics(exc, stderr_tail)
        remediation = (
            f"Sicherstellen, dass {launch.ENGINE_COMMAND_ENV} das Unterkommando 'full-game' enthält."
            if "full-game subcommand" in str(exc)
            else "Lokale Bridge-Diagnose unten prüfen (häufig: UNC-/WSL-Pfadsperre -> "
            "ENGINE_RUNTIME_DIRECTORY lokal setzen, oder fehlende/beschädigte Bridge-JAR)."
        )
        return {
            "name": "bridge_smoke",
            "status": "FAIL",
            "required": True,
            "error_code": str(code),
            "detail": (
                f"Live-Bridge-Smoke fehlgeschlagen ({code}); "
                "Klartext-Diagnose lokal verfügbar (nicht für Export bestimmt)."
            ),
            "remediation": remediation,
            "local_only_diagnostics": diag_lines,
        }
    return {
        "name": "bridge_smoke",
        "status": "PASS",
        "required": True,
        "lane": lane,
        "detail": (
            "Live-Bridge-Smoke bestanden (start_engine + import_deck inkl. "
            "Karten-Repository-Initialisierung erfolgreich)."
        ),
        "remediation": None,
    }


def run_doctor(
    data_folder: str | Path | None = None,
    *,
    check_dependencies: bool = True,
    bridge_smoke: bool = False,
) -> dict[str, object]:
    """Run local environment diagnostics and return structured status payload."""
    data_dir, configured, data_err = _resolve_data_folder(data_folder)
    expected_pin = canonical_xmage_engine_pin()
    qual = launch.bridge_qualification_state()
    env_cmd, env_err = _parse_env_command()
    jar_path = _resolve_active_jar(data_dir, env_cmd) if env_err is None else None

    checks: list[dict[str, object]] = [
        _check_python(),
    ]
    if check_dependencies:
        checks.append(_check_dependencies())
    checks.extend(
        [
            _check_java(env_cmd, env_err),
            _check_engine_bridge(data_dir, env_cmd, env_err, qual),
            _check_engine_pin(jar_path, expected_pin),
            _check_appcds(jar_path),
            _check_card_knowledge(),
            _check_studio_data(data_dir, configured, data_err),
            _check_engine_runtime_dir(data_dir),
        ]
    )
    if bridge_smoke:
        checks.append(_check_bridge_smoke(data_dir, env_cmd, env_err))

    counts = {"pass": 0, "warn": 0, "fail": 0}
    for item in checks:
        key = str(item["status"]).lower()
        if key in counts:
            counts[key] += 1

    ok = counts["fail"] == 0
    overall = "FAIL" if counts["fail"] else ("WARN" if counts["warn"] else "PASS")
    return {
        "schema": "studio-doctor-1",
        "ok": ok,
        "status": overall,
        "summary": counts,
        "data_dir": str(data_dir),
        "data_dir_configured": configured,
        "expected_pin": expected_pin,
        "bridge_qualification": qual,
        "checks": checks,
    }


def format_doctor_report(report: dict[str, object]) -> str:
    """Format a ``run_doctor`` payload into concise, actionable terminal lines."""
    lines = [f"Commander Studio Doctor: {report['status']} ({report['data_dir']})"]
    raw_checks = report.get("checks")
    if isinstance(raw_checks, list):
        for entry in raw_checks:
            if not isinstance(entry, dict):
                continue
            status = entry.get("status", "UNKNOWN")
            name = entry.get("name", "?")
            detail = entry.get("detail", "")
            lines.append(f"[{status}] {name}: {detail}")
            remediation = entry.get("remediation")
            if remediation:
                lines.append(f"       -> {remediation}")
            local_diag = entry.get("local_only_diagnostics")
            if isinstance(local_diag, list) and local_diag:
                lines.append("       lokale Bridge-Diagnose (Klartext, nicht exportiert):")
                for diag_line in local_diag[-20:]:
                    lines.append(f"         | {diag_line}")
    return "\n".join(lines)

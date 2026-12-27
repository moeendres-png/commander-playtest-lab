"""Upload a built web version of the Studio as static files of a Cloudflare Worker.

``manifest`` prints the list Cloudflare wants for ``assets-upload-session``. ``upload`` reads the
answer of that call (``jwt`` and ``buckets``) from standard input, sends the files and prints the
completion token. The token of the session is good for this upload only and for one hour; it is
neither stored nor printed. Order of the steps and the account side: ``docs/STUDIO_WEB_BUILD.md``.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ADDRESS = (
    "https://api.cloudflare.com/client/v4/accounts/{account}/workers/assets/upload?base64=true"
)
HEADERS_FILE = "_headers"  # goes into the settings of the Worker, not among the files
BUCKET_BYTES = 30 * 1024 * 1024
TYPES = {
    ".bin": "application/octet-stream",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".mjs": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".txt": "text/plain; charset=utf-8",
    ".wasm": "application/wasm",
    ".webmanifest": "application/manifest+json",
    ".woff2": "font/woff2",
    ".zip": "application/zip",
}


def listed(folder: Path) -> dict[str, tuple[str, Path]]:
    """Address on the page → (hash, file). The hash covers the type as well, because Cloudflare
    keeps the type with the content."""
    found: dict[str, tuple[str, Path]] = {}
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if not path.is_file() or name == HEADERS_FILE:
            continue
        if path.suffix not in TYPES:
            raise SystemExit(f"{name}: unbekannter Dateityp, bitte in TYPES eintragen")
        digest = hashlib.sha256(path.read_bytes() + path.suffix.encode("ascii")).hexdigest()
        found[f"/{name}"] = (digest[:32], path)
    return found


def manifest(folder: Path) -> dict[str, dict[str, object]]:
    return {
        name: {"hash": digest, "size": path.stat().st_size}
        for name, (digest, path) in listed(folder).items()
    }


def grouped(files: dict[str, Path], buckets: list[list[str]] | None) -> list[list[str]]:
    """The groups Cloudflare named, or every file in groups of a sensible size."""
    if buckets is not None:
        return buckets
    groups: list[list[str]] = [[]]
    size = 0
    for digest, path in files.items():
        if groups[-1] and size + path.stat().st_size > BUCKET_BYTES:
            groups.append([])
            size = 0
        groups[-1].append(digest)
        size += path.stat().st_size
    return groups


def form(files: dict[str, Path], group: list[str]) -> tuple[bytes, str]:
    border = uuid.uuid4().hex
    body = bytearray()
    for digest in group:
        path = files[digest]
        body += (
            f'--{border}\r\nContent-Disposition: form-data; name="{digest}"; '
            f'filename="{digest}"\r\nContent-Type: {TYPES[path.suffix]}\r\n\r\n'
        ).encode("ascii")
        body += base64.b64encode(path.read_bytes()) + b"\r\n"
    body += f"--{border}--\r\n".encode("ascii")
    return bytes(body), f"multipart/form-data; boundary={border}"


def upload(folder: Path, account: str, session: dict[str, object]) -> str:
    files = {digest: path for digest, path in listed(folder).values()}
    given = session.get("buckets")
    if given == []:  # Cloudflare holds every file already: the session token is the completion
        return str(session["jwt"])
    groups = grouped(files, given if isinstance(given, list) else None)

    def send(group: list[str]) -> str | None:
        body, kind = form(files, group)
        request = urllib.request.Request(
            ADDRESS.format(account=account),
            data=body,
            headers={"Authorization": f"Bearer {session['jwt']}", "Content-Type": kind},
        )
        with urllib.request.urlopen(request, timeout=300) as response:
            answer = json.loads(response.read())
        token = (answer.get("result") or {}).get("jwt")
        print(f"{len(group)} Dateien, {len(body)} Bytes gesendet", file=sys.stderr)
        return str(token) if token else None

    with ThreadPoolExecutor(max_workers=3) as pool:
        tokens = [token for token in pool.map(send, groups) if token]
    if not tokens:
        raise SystemExit("Cloudflare hat den Abschluss nicht bestätigt")
    return tokens[-1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("manifest", help="print the manifest")
    show.add_argument("folder", type=Path)
    send = commands.add_parser("upload", help="send the files; session answer on standard input")
    send.add_argument("folder", type=Path)
    send.add_argument("--account", required=True)
    args = parser.parse_args()
    if args.command == "manifest":
        print(json.dumps(manifest(args.folder), separators=(",", ":")))
    else:
        print(upload(args.folder, args.account, json.load(sys.stdin)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

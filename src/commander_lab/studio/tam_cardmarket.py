"""Cardmarket filter codes and the official price guide download for the TAM purchase list (#1637).

Register ``docs/OWNER_DECISIONS_STUDIO_20261118.md``, entry "Preise für TAM", and the Owner
exception of 2026-11-22. Two things only:

* :class:`Filters` names the Owner's Cardmarket filters (seller country, languages, minimum
  condition) an entered price was read under. The link to the card page is built by the page
  (``static/wishlist.js``) for the Owner's own browser; the Studio never requests it.
* :func:`download` fetches the two files Cardmarket publishes for download (price guide and
  singles product list, ``downloads.s3.cardmarket.com``) on the Owner's command, once per file,
  with an honest User-Agent, no cookies, no account, no key, no proxy and no redirect; a copy
  younger than 24 hours in the local data folder is used instead of a new request; any status
  other than 200 stops at once and is noted, so no new request follows for 24 hours (at most one
  request per file and day). A broken answer (no valid status line, a body shorter than its
  ``Content-Length`` or an unreadable ``Content-Length``) counts as a failure too. No page of www.cardmarket.com is read
  (no scraping).

This module is the only place of ``src`` that talks HTTP to a Cardmarket host.
"""

from __future__ import annotations

import http.client
import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

DOWNLOAD_BASE = "https://downloads.s3.cardmarket.com/productCatalog/"
PRICE_GUIDE_FILE = "price_guide_1.json"
PRODUCT_LIST_FILE = "products_singles_1.json"
DOWNLOADS = {
    PRICE_GUIDE_FILE: DOWNLOAD_BASE + "priceGuide/" + PRICE_GUIDE_FILE,
    PRODUCT_LIST_FILE: DOWNLOAD_BASE + "productList/" + PRODUCT_LIST_FILE,
}
USER_AGENT = "CommanderStudio/1.0 (privat; lokales Einzelnutzer-Werkzeug; Abruf nur auf Befehl)"
CACHE_SECONDS = 24 * 3600
TIMEOUT_SECONDS = 120
MAX_BYTES = 200_000_000

# The filter codes of an entry; the page maps them to the numbers of Cardmarket's address.
COUNTRIES = ("DE", "alle")
LANGUAGES = ("EN", "DE")
CONDITIONS = ("MT", "NM", "EX", "GD", "LP", "PL")


@dataclass(frozen=True, slots=True)
class Filters:
    """The Cardmarket filters of an entry: seller country, languages (empty: all), minimum
    condition. Only the values above are accepted."""

    country: str = "DE"
    languages: tuple[str, ...] = ("EN", "DE")
    condition: str = "EX"

    def __post_init__(self) -> None:
        if self.country not in COUNTRIES:
            raise ValueError(f"unknown country filter: {self.country!r}")
        if self.condition not in CONDITIONS:
            raise ValueError(f"unknown condition filter: {self.condition!r}")
        if len(set(self.languages)) != len(self.languages) or any(
            code not in LANGUAGES for code in self.languages
        ):
            raise ValueError(f"unknown language filter: {self.languages!r}")

    @property
    def ordered_languages(self) -> tuple[str, ...]:
        return tuple(code for code in LANGUAGES if code in self.languages)

    @property
    def code(self) -> str:
        """``DE/EX/EN+DE``: country, minimum condition, languages (``alle`` when none)."""
        languages = "+".join(self.ordered_languages) or "alle"
        return f"{self.country}/{self.condition}/{languages}"


_FILTER_CODE = re.compile(r"(DE|alle)/(MT|NM|EX|GD|LP|PL)/(EN\+DE|EN|DE|alle)", re.ASCII)


def filters_from_code(code: str) -> Filters:
    match = _FILTER_CODE.fullmatch(code)
    if match is None:
        raise ValueError(f"unknown filter code: {code!r}")
    languages = () if match.group(3) == "alle" else tuple(match.group(3).split("+"))
    return Filters(country=match.group(1), languages=languages, condition=match.group(2))


# --- official download ------------------------------------------------------------------------


class DownloadFailed(RuntimeError):
    """A download answered anything but HTTP 200 (or failed): nothing further is requested."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


# no proxy, no cookie jar, no redirect: only the plain handlers
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def http_get(url: str) -> bytes:
    """One GET with the honest User-Agent; the body of an HTTP 200 answer, else
    :class:`DownloadFailed` (403, 429, a redirect and every other status stop; so do a broken
    status line and a body shorter than its ``Content-Length``)."""
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with _OPENER.open(request, timeout=TIMEOUT_SECONDS) as response:
            status = int(response.status)
            declared = response.headers.get("Content-Length")
            body: bytes = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        raise DownloadFailed(f"HTTP {error.code} für {url}: Abruf gestoppt") from None
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as error:
        raise DownloadFailed(f"keine Verbindung zu {url}: {type(error).__name__}") from None
    if status != 200:
        raise DownloadFailed(f"HTTP {status} für {url}: Abruf gestoppt")
    if len(body) > MAX_BYTES:
        raise DownloadFailed(f"Datei zu groß: {url}")
    # a cut-off transfer is no copy to keep for 24 hours (no header: not checkable)
    if declared is not None:
        declared_clean = declared.strip()
        if not (declared_clean.isascii() and declared_clean.isdecimal()) or int(
            declared_clean
        ) != len(body):
            raise DownloadFailed(
                f"unvollständige Übertragung von {url}: {len(body)} Bytes statt "
                f"Content-Length {declared_clean!r}; Abruf gestoppt"
            )
    return body


FAILURE_FILE = "download_failed.json"


def inside_repository(path: Path) -> bool:
    """True when ``path`` lies in the repository (prices never go there)."""
    from .store import _repository_root

    return path.resolve().is_relative_to(_repository_root())


def download(
    folder: Path,
    *,
    get: Callable[[str], bytes] | None = None,
    now: float | None = None,
    urls: dict[str, str] | None = None,
) -> dict[str, dict[str, object]]:
    """The two official files in ``folder`` (never inside the repository): a copy younger than
    24 hours is kept, otherwise each file is requested once (one after the other; the first
    failure stops). A failed request is noted in the folder and no request is made for 24
    hours after it, so a refusal (403, 429) is never answered with a new request the same day.
    Returns per file whether it came from the cache or was downloaded."""
    if inside_repository(folder):
        raise DownloadFailed(f"der Download-Ordner darf nicht im Repository liegen: {folder}")
    fetch = get or http_get
    clock = time.time() if now is None else now
    folder.mkdir(parents=True, exist_ok=True)
    failure = folder / FAILURE_FILE
    if failure.is_file():
        # fail closed without a lasting lock: a note that cannot be read (or names a time in
        # the future) counts from the time the file was written, so it lapses after 24 hours
        written = failure.stat().st_mtime
        try:
            noted = json.loads(failure.read_text(encoding="utf-8"))
            since = float(noted["at"])
            reason = f"letzter Abruf gescheitert ({noted['reason']})"
            if not since <= clock:  # also NaN
                raise ValueError("note in the future")
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            since = written
            reason = (
                "Vermerk über einen gescheiterten Abruf unlesbar, gerechnet ab seiner Dateizeit"
            )
        if clock - since < CACHE_SECONDS:
            hours = max(1, int((CACHE_SECONDS - (clock - since)) / 3600 + 0.999))
            raise DownloadFailed(
                f"{reason}; kein neuer Abruf vor Ablauf von 24 Stunden (noch etwa {hours} h). "
                "Ersatz: Dateien im Browser laden und --file nutzen"
            )
    report: dict[str, dict[str, object]] = {}
    for name, url in (urls or DOWNLOADS).items():
        if fetch is http_get and not url.startswith(DOWNLOAD_BASE):
            raise DownloadFailed(f"nur die Cardmarket-Downloads: {url}")
        target = folder / name
        if target.is_file() and clock - target.stat().st_mtime < CACHE_SECONDS:
            report[name] = {"from": "cache", "path": str(target)}
            continue
        try:
            body = fetch(url)
        except DownloadFailed as error:
            failure.write_text(json.dumps({"at": clock, "reason": str(error)}), encoding="utf-8")
            raise
        partial = target.with_suffix(".part")
        partial.write_bytes(body)
        partial.replace(target)
        report[name] = {"from": "download", "path": str(target), "bytes": len(body)}
    failure.unlink(missing_ok=True)
    return report

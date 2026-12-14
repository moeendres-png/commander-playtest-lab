"""Pinned 6P/B3 public comparison, independent of the Studio profile and tier list."""

from base64 import b64encode
from functools import lru_cache
from gzip import GzipFile
from hashlib import sha256
from io import BytesIO
from pathlib import Path

STUDIO = Path(__file__).resolve().parent
PACKED_SIZE = 960396
PACKED_SHA = "868a3ddd30c61bb1f89e7ebf47e7bf81cae476ca29a1730a471dc4d19b7f11bd"
BUNDLE_SIZE = 3375510
BUNDLE_SHA = "0599ab7f33eb4e138f42bf11eabaa8bc1722feb4ee3257520ae14afdfcad229f"


@lru_cache(maxsize=1)
def _encoded(raw: bytes) -> bytes:
    # Key on the actual bytes, never size or mtime. Reject before decompression.
    if len(raw) != PACKED_SIZE or sha256(raw).hexdigest() != PACKED_SHA:
        return b""
    with GzipFile(fileobj=BytesIO(raw), mode="rb") as stream:
        payload = stream.read(BUNDLE_SIZE + 1)
    if len(payload) != BUNDLE_SIZE or sha256(payload).hexdigest() != BUNDLE_SHA:
        return b""
    return b64encode(payload)


def comparison_page(studio: Path = STUDIO) -> bytes:
    """Embed only inert base64 in this response; unavailable data keeps the manual picker."""
    html = (studio / "static/curated_view/index.html").read_bytes()
    try:
        with (studio / "comparison.jsonl.gz").open("rb") as source:
            encoded = _encoded(source.read(PACKED_SIZE + 1))
    except OSError:
        encoded = b""
    return html.replace(
        b"<!--cpl-snapshot-->", b'<template id="canonical-data">' + encoded + b"</template>", 1
    )

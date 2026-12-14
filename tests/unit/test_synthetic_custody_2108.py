"""Refs #2108: synthetic transport exercise only, not a custody implementation."""

import hashlib
import json

import pytest

CHUNK = 4096
MAX_CHUNKS = 32


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest(session: str, phase: str, blocks: list[bytes]) -> bytes:
    payload = b"".join(blocks)
    return json.dumps(
        {
            "version": "synthetic-only-v1",
            "session": session,
            "phase": phase,
            "size": len(payload),
            "sha256": _digest(payload),
            "block_size": CHUNK,
            "count": len(blocks),
            "index": [[i, len(b), _digest(b)] for i, b in enumerate(blocks)],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _seal(session: str, phase: str, data: bytes) -> tuple[bytes, list[bytes]]:
    if not 0 < len(data) <= MAX_CHUNKS * CHUNK:
        raise ValueError("outside transport bounds")
    blocks = [data[i : i + CHUNK] for i in range(0, len(data), CHUNK)]
    return _manifest(session, phase, blocks), blocks


def _open(
    session: str, phase: str, manifest: bytes, blocks: list[bytes], trusted_digest: str
) -> bytes:
    if (
        not 0 < len(blocks) <= MAX_CHUNKS
        or any(type(b) is not bytes or not 0 < len(b) <= CHUNK for b in blocks)
        or any(len(b) != CHUNK for b in blocks[:-1])
        or _digest(manifest) != trusted_digest
        or _manifest(session, phase, blocks) != manifest
    ):
        raise ValueError("STOP")
    return b"".join(blocks)


@pytest.mark.parametrize("session", [f"synthetic-{i}" for i in range(8)])
@pytest.mark.parametrize("phase", ["stage-1", "stage-2"])
def test_synthetic_round_trip_and_tamper(session, phase):
    # Force a multi-byte character across a boundary. Never decode per block.
    payload = b"X" * (CHUNK - 1) + "🔎".encode() + b"\r\n"
    payload += b"".join(
        hashlib.sha256(f"{session}/{phase}/{i}".encode()).hexdigest().encode() + b"\r\n"
        for i in range(960)
    )
    manifest, blocks = _seal(session, phase, payload)
    # Simulate the independent anchor only: no signature, timestamp or live transport.
    pin = _digest(manifest)
    assert len(payload) == 67461
    assert len(blocks) == 17
    assert _open(session, phase, manifest, blocks, pin) == payload
    changed = [bytes([blocks[0][0] ^ 1]) + blocks[0][1:], *blocks[1:]]
    tampered_manifest = _manifest(session, phase, changed)
    alternate = [blocks[1], blocks[0], *blocks[2:]]
    normalized = _seal(session, phase, payload.replace(b"\r\n", b"\n"))[1]
    for bad in (
        changed,
        blocks[:-1],
        blocks[1:],
        alternate,
        [blocks[0], blocks[0], *blocks[2:]],
        [*blocks[:-1], blocks[-1][:-1]],
        normalized,
        [*blocks, b"extra"],
        [blocks[0] + blocks[1], *blocks[2:]],
        [],
    ):
        with pytest.raises(ValueError, match="STOP"):
            _open(session, phase, manifest, bad, pin)
    for wrong_session, wrong_phase, raw, parts in (
        ("other", phase, manifest, blocks),
        (session, "other", manifest, blocks),
        (session, phase, manifest + b"\n", blocks),
        (session, phase, tampered_manifest, changed),
    ):
        with pytest.raises(ValueError, match="STOP"):
            _open(wrong_session, wrong_phase, raw, parts, pin)


@pytest.mark.parametrize("size", [0, CHUNK * MAX_CHUNKS + 1])
def test_synthetic_refuse_invalid_length(size):
    with pytest.raises(ValueError, match="outside transport bounds"):
        _seal("synthetic", "stage-1", b"X" * size)

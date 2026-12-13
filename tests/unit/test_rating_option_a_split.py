"""Offline negative controls for Option A. Uses synthetic text, never live scores."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[2] / "scripts" / "analysis"), *sys.path]
):
    import option_a_check as c

    import option_a_split as s


class OptionA(unittest.TestCase):
    def setUp(self):
        self.row = {
            "ref": "tam:sample",
            "h": 60,
            "reason": "Produces one resource.",
            "limits": "Only on entering.",
            "oracle_quote": "Draw two cards.",
        }
        self.card = {
            "name": "Sample",
            "faces": [{"oracle_text": "Draw two cards."}, {"oracle_text": "Discard a card."}],
        }
        self.packet = {"batch": "tam_b1", "cards": [{"ref": "tam:sample", "card": self.card}]}
        self.raw = s.encode(self.packet)
        self.batch = {
            "batch": "tam_b1",
            "refs_sha256": s.digest(b"tam:sample\n"),
            "input_sha256": s.digest(self.raw),
            "count": 1,
            "deck": "tam",
        }
        self.picks = {"tam:sample": {"name": "Sample", "h_working": 70}}
        self.lines = json.dumps(self.row).encode() + b"\n"

    def test_strict_values(self):
        for bad in (False, True, 60.0, 66, -5, 105, None, "60"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                c.classify({**self.row, "h": bad}, self.card, 70)
        for k in ("reason", "oracle_quote", "limits"):
            for bad in (" ", "", None, 40):
                with self.subTest(k=k, bad=bad), self.assertRaises(ValueError):
                    c.classify({**self.row, k: bad}, self.card, 70)
        with self.assertRaises(ValueError):
            c.classify({**self.row, "origin": "other"}, self.card, 70)
        self.assertEqual(c.classify({**self.row, "h": 0}, self.card, 0), "agree")

    def test_quote_and_boundaries(self):
        for q, expected in [
            ("Discard a card.", "agree"),
            ("card.Discard", "quote_fail"),
            ("Draw two", "quote_fail"),
            ("D", "quote_fail"),
            ("Draw two car", "quote_fail"),
            ("Draw two card", "agree"),
            ("cards.Discard a card.", "quote_fail"),
            (".", "quote_fail"),
        ]:
            self.assertEqual(c.classify({**self.row, "oracle_quote": q}, self.card, 70), expected)
        self.assertEqual(c.classify(self.row, self.card, 75), "open")
        self.assertEqual(c.classify(self.row, self.card, 45), "open")
        self.assertEqual(c.classify(self.row, self.card, 50), "agree")

    def test_receipt_identity_and_shape(self):
        valid = c.review(self.batch, self.picks, self.raw, self.lines, s.digest(self.lines))
        self.assertEqual(valid, {"tam:sample": "agree"})
        for b in (
            self.lines + self.lines,
            b"",
            self.lines.replace(b"tam:", b"other:"),
            self.lines.replace(b"{", b'{"h":5,'),
        ):
            with self.subTest(b=b), self.assertRaises(ValueError):
                c.review(self.batch, self.picks, self.raw, b, s.digest(b))
        with self.assertRaises(ValueError):
            c.review(self.batch, self.picks, self.raw, self.lines, "0" * 64)
        with self.assertRaises(ValueError):
            c.review(self.batch, self.picks, self.raw + b" ", self.lines, s.digest(self.lines))

    def test_tampered_source(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "source.zip"
            p.write_bytes(b"changed source")
            with self.assertRaisesRegex(ValueError, "source ZIP"):
                s.selection(p, p)

import copy
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "validator"))
from freeze_v2 import create_manifest, manifest_digest, verify_manifest  # noqa: E402


class TestFreeze(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name) / "pkg"
        (self.root / "sub").mkdir(parents=True)
        (self.root / "a.py").write_text("print('a')\n", encoding="utf-8")
        (self.root / "sub" / "b.md").write_text("# b\n", encoding="utf-8")
        self.manifest = create_manifest(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def codes(self, issues):
        return issues.codes()

    def test_clean_verify_and_relative_paths(self):
        self.assertEqual(verify_manifest(self.root, self.manifest).items, [])
        paths = [e["path"] for e in self.manifest["entries"]]
        self.assertEqual(paths, ["a.py", "sub/b.md"])  # POSIX relative, sorted

    def test_changed_file_detected(self):
        (self.root / "a.py").write_text("print('tampered')\n", encoding="utf-8")
        self.assertIn("MANIFEST_CHANGED",
                      self.codes(verify_manifest(self.root, self.manifest)))

    def test_missing_and_extra_files_detected(self):
        (self.root / "sub" / "b.md").unlink()
        (self.root / "extra.py").write_text("x=1\n", encoding="utf-8")
        codes = self.codes(verify_manifest(self.root, self.manifest))
        self.assertIn("MANIFEST_MISSING", codes)
        self.assertIn("MANIFEST_EXTRA", codes)

    def test_tampered_entry_list_digest(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["entries"][0]["sha256"] = "0" * 64
        codes = self.codes(verify_manifest(self.root, manifest))
        self.assertIn("MANIFEST_DIGEST", codes)
        self.assertIn("MANIFEST_CHANGED", codes)

    def test_duplicate_and_unsafe_paths(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["entries"].append(dict(manifest["entries"][0]))
        manifest["entries"].append({"path": "../escape.py",
                                    "sha256": "0" * 64, "bytes": 1})
        manifest["manifest_digest"] = manifest_digest(manifest["entries"])
        codes = self.codes(verify_manifest(self.root, manifest))
        self.assertIn("MANIFEST_DUPLICATE", codes)
        self.assertIn("MANIFEST_PATH", codes)

    def test_pycache_and_zip_ignored(self):
        cache = self.root / "__pycache__"
        cache.mkdir()
        (cache / "a.cpython-312.pyc").write_bytes(b"\x00\x01")
        (self.root / "pkg.zip").write_bytes(b"PK\x03\x04")
        self.assertEqual(verify_manifest(self.root, self.manifest).items, [])


if __name__ == "__main__":
    unittest.main()

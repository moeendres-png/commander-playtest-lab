import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fixtures  # noqa: E402

TECH = pathlib.Path(__file__).resolve().parent.parent


def run_cli(*args, cwd):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env,
                          capture_output=True, text=True, timeout=120)


class TestCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.ctx = fixtures.build_run(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_validate_cli_from_foreign_cwd(self):
        out = self.root / "report.json"
        binding = ["--expected-model-id", "TAM-FUNCTION-B3-4P-V2",
                   "--expected-deck", "tam", "--expected-kind", "pilot"]
        proc = run_cli(str(TECH / "validator" / "validate_v2.py"),
                       str(self.ctx["run_dir"] / "packets/tam-pilot.json"),
                       str(self.ctx["run_dir"] / "raw/tam-rater-a-pilot.jsonl"),
                       *binding, "--out", str(out), cwd="/tmp")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('"binding_ok": true', proc.stdout)
        self.assertTrue(out.exists())
        again = run_cli(str(TECH / "validator" / "validate_v2.py"),
                        str(self.ctx["run_dir"] / "packets/tam-pilot.json"),
                        str(self.ctx["run_dir"] / "raw/tam-rater-a-pilot.jsonl"),
                        *binding, "--out", str(out), cwd="/tmp")
        self.assertEqual(again.returncode, 1)  # refuse overwrite

    def test_evaluate_and_freeze_cli(self):
        proc = run_cli(str(TECH / "validator" / "freeze_v2.py"), "verify",
                       str(self.ctx["freeze_root"]),
                       "--expected-sha256", self.ctx["freeze_sha256"],
                       cwd="/tmp")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out, receipt = self.root / "result.json", self.root / "receipt.json"
        proc = run_cli(str(TECH / "validator" / "evaluate_v2.py"), str(self.ctx["run_dir"]),
                       "--freeze-root", str(self.ctx["freeze_root"]),
                       "--expected-freeze-sha256", self.ctx["freeze_sha256"],
                       "--out", str(out), "--receipt", str(receipt),
                       "--issued-utc", "2026-12-14T12:00:00Z", cwd="/tmp")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('"gate_pass": true', proc.stdout)
        self.assertTrue(receipt.exists())


if __name__ == "__main__":
    unittest.main()

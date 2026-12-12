"""Portable-import tests: the pipeline must run from a copied package
tree with an empty HOME and no PYTHONPATH -- no ~/workspace fallback."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

TECH = pathlib.Path(__file__).resolve().parent.parent


def _copy_package(dst):
    shutil.copytree(TECH, dst, ignore=shutil.ignore_patterns(
        "__pycache__", "*.pyc", "*.zip", "MANIFEST.sha256"))


def _run(args, cwd, home, extra_env=None):
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(home),
           "PYTHONPATH": "", "PYTHONDONTWRITEBYTECODE": "1"}
    env.update(extra_env or {})
    return subprocess.run([sys.executable] + args, cwd=str(cwd), env=env,
                          capture_output=True, text=True, timeout=120)


class TestPortableImport(unittest.TestCase):
    def test_self_test_from_copied_tree_empty_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = pathlib.Path(tmp) / "pkg"
            home = pathlib.Path(tmp) / "empty-home"
            home.mkdir()
            _copy_package(pkg)
            proc = _run([str(pkg / "freeze_pipeline.py"), "--self-test"],
                        cwd=tmp, home=home)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("SELF-TEST OK", proc.stdout)
            self.assertIn(str(pkg / "validator"), proc.stdout)

    def test_no_hard_workspace_path_in_pipeline(self):
        src = (TECH / "freeze_pipeline.py").read_text()
        self.assertNotIn("bewertungsmodell-v2-2026-12-12", src)
        self.assertNotIn("Path.home()", src)
        self.assertNotIn("workspace/projects", src)

    def test_missing_validator_clear_error_no_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = pathlib.Path(tmp) / "pkg"
            _copy_package(pkg)
            shutil.rmtree(pkg / "validator")
            proc = _run([str(pkg / "freeze_pipeline.py"), "--self-test"],
                        cwd=tmp, home=tmp)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("V2-Validator nicht gefunden", proc.stderr)
            self.assertIn("validator", proc.stderr)

    def test_tampered_validator_rejected_by_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = pathlib.Path(tmp) / "pkg"
            _copy_package(pkg)
            target = pkg / "validator" / "validate_v2.py"
            target.write_text(target.read_text() + "\n# tampered\n")
            proc = _run([str(pkg / "freeze_pipeline.py"), "--self-test"],
                        cwd=tmp, home=tmp)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("gepinnten Stand ab", proc.stderr)

    def test_env_override_to_bundled_validator(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = pathlib.Path(tmp) / "pkg"
            _copy_package(pkg)
            proc = _run([str(pkg / "freeze_pipeline.py"), "--self-test"],
                        cwd=tmp, home=tmp,
                        extra_env={"V2_VALIDATOR_DIR": str(pkg / "validator")})
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_cli_boolean_state_file_hard_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state.json"
            state.write_text('{"owner_pilot_fresh_acceptance": true,'
                             ' "tasks_attested": true,'
                             ' "registry_recount_hashed": true,'
                             ' "anchor_criteria_hashed": true,'
                             ' "external_audit_phase_a_pass": true,'
                             ' "freeze_manifest_sha_recorded_externally":'
                             ' true}')
            proc = _run([str(TECH / "freeze_pipeline.py"), "--draw-guard",
                         str(state)], cwd=tmp, home=tmp)
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("BOOLEAN_STATE_REJECTED", proc.stdout)
            self.assertIn('"draw_allowed": false', proc.stdout)


if __name__ == "__main__":
    unittest.main()

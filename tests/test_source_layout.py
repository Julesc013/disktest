"""T10-61. Independent product inventory and bootstrap expectations."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

from build_release import public_path
from source_metadata import runtime_files


ROOT = Path(__file__).resolve().parents[1]


class SourceLayoutTests(unittest.TestCase):
    def test_authored_runtime_is_the_only_disktest_product_source(self):
        package = ROOT / "source/disktest"
        self.assertTrue((package / "engine.py").is_file())
        self.assertFalse((ROOT / "disktest_core").exists())
        files = [p for p in package.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
        self.assertCountEqual(runtime_files(ROOT), files + [ROOT / "run.py"])
        self.assertTrue(all(public_path(p.relative_to(ROOT).as_posix()) for p in files))
        for name in ("source/alsblk/lsblk-auto.py", "source/unrelated/__init__.py",
                     "source/disktest2/engine.py", "disktest_core/engine.py"):
            self.assertFalse(public_path(name))

    def test_documented_focused_checks_import_checkout_without_installed_package(self):
        examples = [line for line in (ROOT / "CONTRIBUTING.md").read_text().splitlines()
                    if "python3 -B -m unittest " in line and not line.startswith(" ")]
        self.assertGreaterEqual(len(examples), 2)
        # Read only the search path. Never run a command from documentation.
        for example in examples:
            with self.subTest(example=example):
                prefix, _ = example.split("python3 -B -m unittest ", 1)
                env = dict(os.environ)
                env.pop("PYTHONPATH", None)
                if prefix:
                    self.assertTrue(prefix.startswith("PYTHONPATH="))
                    env["PYTHONPATH"] = prefix.split("=", 1)[1].strip()
                probe = ("import pathlib,disktest,source_metadata,test_startup_082; "
                         "assert pathlib.Path(disktest.__file__).resolve() == "
                         "pathlib.Path('source/disktest/__init__.py').resolve()")
                result = subprocess.run([sys.executable, "-B", "-S", "-c", probe],
                                        cwd=ROOT, env=env, text=True, capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_source_bootstrap_takes_authored_modules_from_the_reviewed_directory(self):
        program = """
import pathlib, runpy, sys
root = pathlib.Path(sys.argv[1])
sys.argv = [str(root / "run.py"), "--version"]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as exc:
    assert exc.code == 0
module = sys.modules["disktest.bootstrap"]
assert pathlib.Path(module.__file__).resolve() == root / "source/disktest/bootstrap.py"
assert "disktest_core" not in sys.modules
"""
        with tempfile.TemporaryDirectory() as cwd:
            result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", program, str(ROOT)],
                                    cwd=cwd, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_checkout_cannot_shadow_package_with_a_same_named_script(self):
        self.assertTrue((ROOT / "run.py").is_file())
        self.assertFalse((ROOT / "disktest.py").exists())
        probe = "import disktest; print(disktest.__file__)"
        result = subprocess.run([sys.executable, "-S", "-B", "-c", probe], cwd=ROOT,
                                env={"PYTHONPATH": str(ROOT / "source")},
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(result.stdout.strip()).resolve(), ROOT / "source/disktest/__init__.py")

    def test_correction_capture_runs_in_isolation_outside_checkout(self):
        with tempfile.TemporaryDirectory() as cwd:
            result = subprocess.run([sys.executable, "-I", "-S", "-B",
                                     str(ROOT / "tools/capture_rc10_correction.py")],
                                    cwd=cwd, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Verified correction range", result.stdout)
        self.assertIn("original incident retained", result.stdout)


class HistoricalEvidencePaths(unittest.TestCase):
    def test_frozen_register_resolves_under_the_new_package_without_attesting_a_release(self):
        import check_rc5_completion as checker
        if (ROOT / "RELEASE_MANIFEST.json").is_file():
            with self.assertRaisesRegex(ValueError, "Full Git checkout required"):
                checker.validate(ROOT)
            return
        import csv
        with (ROOT / checker.DOSSIER / "completion-register.csv").open(encoding="utf-8") as source:
            moved = checker.source_relocations(ROOT, csv.DictReader(source))
        self.assertEqual(moved["disktest_core/events.py"], "source/disktest/events.py")
        self.assertEqual(len(moved), 16)
        result = checker.validate(ROOT)
        self.assertEqual(result["status"], "passed")
        self.assertFalse(result["release_readiness_attested"])
        self.assertEqual(result["physical_tests_performed"], 0)
        self.assertEqual(result["counts"]["work"], 51)
        self.assertEqual(result["counts"]["inherited"], 172)
        self.assertEqual(result["source_relocations"], moved)

    def test_only_a_unique_matching_module_can_satisfy_a_historical_reference(self):
        import check_rc5_completion as checker
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            package = root / "source/disktest"
            package.mkdir(parents=True)
            original = root / "disktest_core/events.py"
            current = package / "events.py"
            current.write_text("current")
            name = "disktest_core/events.py"
            self.assertEqual(checker.evidence_path(root, name), current)
            for invalid in ("disktest_core/absent.py", "unrelated/events.py", "disktest_core/../events.py"):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    checker.evidence_path(root, invalid)
            original.parent.mkdir()
            original.write_text("original")
            with self.assertRaises(ValueError):
                checker.evidence_path(root, name)
            current.unlink()
            self.assertEqual(checker.evidence_path(root, name), original)
            original.unlink()
            current.symlink_to(root / "events.py")
            (root / "events.py").write_text("unrelated")
            with self.assertRaises(ValueError):
                checker.evidence_path(root, name)

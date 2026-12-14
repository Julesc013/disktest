"""Current checkout, installable source and offline PEP 517 boundaries."""
import gzip
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

from assemble_validation import expected_inputs
from build_release import public_path
from run_suite_08 import input_hash_groups, revision


ROOT = Path(__file__).resolve().parents[1]
BACKEND = "tools/build/disktest_build.py"


class BuildInputTests(unittest.TestCase):
    def test_two_entry_points_with_explicit_examples(self):
        for entry in ("run.py", "install.py"):
            self.assertTrue((ROOT / entry).is_file())
        for name in ("build.py", "DiskTest.py", "disktest_build.py",
                     "policy.example.json", "preferences.example.json"):
            self.assertFalse((ROOT / name).exists(), name)
            self.assertFalse(public_path(name), name)
        for name in ("preferences", "policy"):
            path = "examples/disktest/" + name + ".example.json"
            self.assertTrue((ROOT / path).is_file())
            self.assertTrue(public_path(path))
        self.assertFalse(public_path("examples/disktest/real-workshop.json"))
        self.assertFalse(public_path("examples/alsblk/preferences.example.json"))

    def test_builder_and_examples_reconciled_by_both_inventories(self):
        captured = input_hash_groups(revision())
        validated = expected_inputs(ROOT)
        for name, group in ((BACKEND, "tool_source_hashes"),
                            ("examples/disktest/policy.example.json", "fixture_and_config_hashes"),
                            ("examples/disktest/preferences.example.json", "fixture_and_config_hashes")):
            for inventory in (captured, validated):
                self.assertIn(name, inventory[group])
                self.assertEqual(inventory[group][name], hashlib.sha256((ROOT / name).read_bytes()).hexdigest())

    def test_isolated_hooks_build_a_self_contained_source_distribution(self):
        project = (ROOT / "pyproject.toml").read_text()
        self.assertIn('backend-path = ["tools/build"]', project)
        self.assertIn('build-backend = "disktest_build"', project)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = ("import sys; sys.path.insert(0,sys.argv[1]); import disktest_build as b; "
                      "print(b.build_wheel(sys.argv[2])); print(b.build_sdist(sys.argv[2]))")
            def build(src, output):
                output.mkdir()
                command = [sys.executable, "-I", "-S", "-B", "-c", script, str(src/"tools/build"), str(output)]
                return subprocess.check_output(command, cwd=output, text=True).splitlines()

            wheel, sdist = build(ROOT, root / "first")
            extracted = root / "extracted"
            with tarfile.open(fileobj=io.BytesIO(gzip.decompress((root / "first" / sdist).read_bytes()))) as archive:
                for item in archive:
                    name = Path(item.name)
                    self.assertTrue(item.isfile() and not name.is_absolute() and ".." not in name.parts)
                    path = extracted / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(archive.extractfile(item).read())
            source, = extracted.iterdir()
            self.assertEqual((source / BACKEND).read_bytes(), (ROOT / BACKEND).read_bytes())
            self.assertEqual(build(source, root / "second"), [wheel, sdist])
            for name in (wheel, sdist):
                self.assertEqual((root / "first" / name).read_bytes(), (root / "second" / name).read_bytes())
            with zipfile.ZipFile(root / "first" / wheel) as archive:
                self.assertIn("disktest/bootstrap.py", archive.namelist())
                self.assertFalse(any("disktest_build" in n or n.startswith(("tools/", "examples/"))
                                     for n in archive.namelist()))

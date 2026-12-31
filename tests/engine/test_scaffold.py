"""Import and launch boundaries from a clean directory."""

import importlib
import inspect
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import get_type_hints
import unittest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "source"
PACKAGE = SOURCE / "disktest"


class PlanningBoundary(unittest.TestCase):
    def test_python_parses_including_guest_and_build_inputs(self):
        sources = [ROOT / "run.py", ROOT / "tools/direct_archive.py"]
        sources.extend((SOURCE / "disktest_entry.py", ROOT / "tools/setup_entry.py"))
        for folder in (ROOT / "tests/engine", PACKAGE, SOURCE / "disktest_setup"):
            sources.extend(folder.rglob("*.py"))
        for path in sources:
            with self.subTest(file=path.name):
                compile(path.read_bytes(), str(path), "exec")

    def test_version_from_fresh_directory(self):
        with TemporaryDirectory() as cwd:
            for flags, directory in ((["-IBS", str(ROOT / "run.py")], cwd),
                                     (["-BS", "-m", "disktest"], SOURCE)):
                result = subprocess.run(
                    [sys.executable, *flags, "--version"], cwd=directory, input="", env={},
                    text=True, capture_output=True, timeout=5, check=True,
                )
                self.assertEqual(result.stdout.strip(), "DiskTest 0.9.0-rc.26")
                self.assertEqual(result.stderr, "")
            self.assertEqual(list(Path(cwd).iterdir()), [])

    def test_imports_and_annotations_belong_to_this_tree(self):
        sys.path.insert(0, str(SOURCE))
        self.addCleanup(sys.path.remove, str(SOURCE))
        for path in sorted(PACKAGE.glob("*.py")):
            name = "disktest" if path.stem == "__init__" else "disktest." + path.stem
            with self.subTest(module=name):
                module = importlib.import_module(name)
                self.assertEqual(Path(module.__file__).resolve(), path)
                for obj in vars(module).values():
                    if getattr(obj, "__module__", None) != name:
                        continue
                    if inspect.isfunction(obj) or inspect.isclass(obj):
                        get_type_hints(obj)
                    if inspect.isclass(obj):
                        for member in vars(obj).values():
                            if inspect.isfunction(member):
                                get_type_hints(member)

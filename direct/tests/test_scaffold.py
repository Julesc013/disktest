"""Temporary checks of the planning boundary. Retire at B01 implementation."""

import importlib
import inspect
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import get_type_hints
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source"
PACKAGE = SOURCE / "disktest"


class PlanningBoundary(unittest.TestCase):
    def test_source_launch_refuses_before_input(self):
        with TemporaryDirectory() as cwd:
            result = subprocess.run(
                [sys.executable, "-IB", str(ROOT / "run.py")],
                cwd=cwd, input="", text=True, capture_output=True, timeout=5,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("planning scaffold", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertEqual(list(Path(cwd).iterdir()), [])

    def test_package_launch_refuses_before_input(self):
        result = subprocess.run(
            [sys.executable, "-BS", "-m", "disktest"],
            cwd=SOURCE, input="", env={}, text=True, capture_output=True, timeout=5,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("planning scaffold", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.stdout, "")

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

    def test_builder_refuses_without_creating_output(self):
        with TemporaryDirectory() as cwd:
            result = subprocess.run(
                [sys.executable, "-IB", str(ROOT / "tools" / "build.py")],
                cwd=cwd, input="", text=True, capture_output=True, timeout=5,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No archive was created", result.stderr)
            self.assertEqual(list(Path(cwd).iterdir()), [])

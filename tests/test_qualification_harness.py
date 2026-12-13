"""T10-49 and T10-60. Supervise each simulation and account for nested tests."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import qualify_software083
import validate_cli08


class HarnessTests(unittest.TestCase):
    def test_slow_and_stuck_are_independent(self):
        self.assertTrue(hasattr(validate_cli08, "supervise_case"))
        argv = [sys.executable, "-I", "-B", "-c",
                "import time; print('Accepted coverage: item',flush=True); time.sleep(0.25)"]
        slow, evidence = validate_cli08.supervise_case(argv, warning=0.05, hard=5)
        self.assertEqual(slow.returncode, 0)
        self.assertTrue(evidence["warnings"])
        self.assertFalse(evidence["timed_out"])
        self.assertIn("Accepted coverage", slow.stdout)
        stalled, evidence = validate_cli08.supervise_case(
            argv[:-1] + ["import time; print('started',flush=True); time.sleep(30)"], warning=0.1, hard=1)
        self.assertTrue(evidence["timed_out"])
        self.assertNotEqual(stalled.returncode, 0)
        self.assertIn("started", stalled.stdout)
        self.assertLess(evidence["elapsed_seconds"], 10)

    def test_nested_test_catalogue_matches_discovered_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tests = root / "tests"
            group = tests / "sentinel_group"
            group.mkdir(parents=True)
            (group / "__init__.py").touch()
            source = "import unittest\nclass Sentinel(unittest.TestCase):\n    def test_witness(self): pass\n"
            (group / "test_nested.py").write_text(source)
            (tests / "test_sentinel_top.py").write_text(source)
            def ids(suite):
                for test in suite:
                    if isinstance(test, unittest.TestSuite):
                        yield from ids(test)
                    else:
                        yield test.id()
            previous = list(sys.path)
            try:
                expected = set(ids(unittest.TestLoader().discover(str(tests))))
            finally:
                sys.path[:] = previous
                for name in ("sentinel_group", "sentinel_group.test_nested", "test_sentinel_top"):
                    sys.modules.pop(name, None)
            self.assertEqual(len(expected), 2)
            self.assertEqual(set(qualify_software083.test_catalog(root)), expected)

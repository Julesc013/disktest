"""Non-executing routes do not import unused operation/provider owners."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LazyRoutesTests(unittest.TestCase):
    def check_route(self, arguments, expected_module):
        program = """
import runpy, sys
sys.argv = [sys.argv[1]] + sys.argv[2:]
try:
    runpy.run_path(sys.argv[0], run_name='__main__')
except SystemExit as exc:
    if exc.code != 0:
        raise
print('EXECUTOR_IMPORTED', 'disktest_core.execution_flow' in sys.modules)
print('EXTERNAL_PROVIDER_IMPORTED', 'disktest_core.inventory_custody' in sys.modules)
"""
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", program,
            str(ROOT / "disktest.py"), *arguments], text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("EXECUTOR_IMPORTED " + str(expected_module), result.stdout)
        self.assertIn("EXTERNAL_PROVIDER_IMPORTED False", result.stdout)

    def test_plan_only_never_loads_workload_or_external_provider(self):
        self.check_route(["--simulate", "sata-hdd", "--plan-only", "--yes",
                          "--job-checked", "--no-log", "--inventory", "none"], False)

    def test_config_template_does_not_load_workload_or_external_provider(self):
        self.check_route(["config", "template", "--no-log"], False)

    def test_explicit_synthetic_execution_loads_the_real_executor_only(self):
        self.check_route(["--simulate", "sata-ssd", "--yes", "--job-checked",
                          "--allow-destructive", "--no-log", "--inventory", "none"], True)


if __name__ == "__main__":
    unittest.main()

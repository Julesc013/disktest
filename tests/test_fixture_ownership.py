"""Test inputs may be shared. No case module should supply them."""
import ast
from pathlib import Path
import unittest


def case_imports(source):
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            names = [node.module or ""] if node.module not in (None, "tests") else [a.name for a in node.names]
        elif isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        else:
            continue
        for name in names:
            if name.split(".")[-1].startswith("test_"):
                yield node.lineno, name


class FixtureOwnership(unittest.TestCase):
    def test_nested_and_qualified_imports_cannot_escape_the_inventory(self):
        for source in ("from test_cases import factory", "import test_cases as c",
                       "def build():\n    from . import test_cases",
                       "if True:\n    import tests.group.test_cases",
                       "from tests import test_cases", "from tests.group.test_cases import factory"):
            self.assertEqual(len(list(case_imports(source))), 1)
        self.assertFalse(list(case_imports("from support.workflow import session")))

    def test_cases_and_release_tools_use_independent_fixtures(self):
        root = Path(__file__).resolve().parents[1]
        found = []
        for directory in ("tests", "tools"):
            for path in sorted((root / directory).rglob("*.py")):
                if "__pycache__" in path.parts:
                    continue
                for line, name in case_imports(path.read_text(encoding="utf-8")):
                    found.append((str(path.relative_to(root)), line, name))
        self.assertEqual(len(found), 0, "%d cross-case imports. First five %r" % (len(found), found[:5]))

    def test_capture_receipts_bind_the_helpers_executed_after_extraction(self):
        import capture_control_rc5
        import verify_control_rc5
        import verify_route_gallery_rc5
        controls = {"tests/support/worker_pty.py", "tests/support/control_pty.py", "tests/support/paths.py"}
        routes = {"tests/support/local_correction.py", "tests/support/read_faults.py", "tests/support/linux_probe.py"}
        self.assertEqual(set(capture_control_rc5.INPUTS), set(verify_control_rc5.INPUTS))
        self.assertFalse(controls - set(verify_control_rc5.INPUTS))
        self.assertFalse(routes - set(verify_route_gallery_rc5.INPUTS))

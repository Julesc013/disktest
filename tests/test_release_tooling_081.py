"""Release validation reads exact fixture registries without executing sources."""
import importlib.util
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('release_cli_081', ROOT / 'tools/validate_cli08.py')
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


class RuntimeMetadataTests(unittest.TestCase):
    def read(self, registry, prefix=''):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.py'
            path.write_text(prefix + '\nVERSION = "fixture"\nSCENARIOS = ' + registry + '\n')
            return tool.runtime_metadata(path)

    def test_actual_dictionary_registry_is_accepted(self):
        version, scenarios = tool.runtime_metadata(ROOT / 'disktest.py')
        self.assertIsInstance(version, str)
        self.assertEqual(set(scenarios), set(tool.EXPECTED))

    def test_registry_read_does_not_execute_source(self):
        registry = {name: 'Fixture description' for name in tool.EXPECTED}
        version, cases = self.read(repr(registry), 'raise AssertionError("Source must never execute")')
        self.assertEqual(version, 'fixture')
        self.assertEqual(tuple(registry), cases)

    def test_duplicate_dictionary_key_is_rejected_before_collapsing(self):
        entries = [repr(name) + ': "first"' for name in tool.EXPECTED]
        entries.append(repr(next(iter(tool.EXPECTED))) + ': "duplicate"')
        with self.assertRaisesRegex(RuntimeError, 'duplicate'):
            self.read('{' + ','.join(entries) + '}')

    def test_unreviewed_case_cannot_disappear_or_enter_coverage(self):
        exact = {name: 'fixture' for name in tool.EXPECTED}
        missing = dict(exact)
        missing.pop(next(iter(missing)))
        extra = dict(exact, unreviewed='fixture')
        for registry in (missing, extra):
            with self.subTest(registry_count=len(registry)):
                with self.assertRaisesRegex(RuntimeError, 'reviewed expected result'):
                    self.read(repr(registry))

    def test_nonliteral_or_duplicate_runtime_declarations_are_rejected(self):
        registry = repr({name: 'fixture' for name in tool.EXPECTED})
        with self.assertRaisesRegex(RuntimeError, 'Ambiguous runtime declaration'):
            self.read(registry, 'VERSION = "earlier"')
        with self.assertRaisesRegex(RuntimeError, 'duplicate or invalid'):
            self.read('{**' + registry + '}')


if __name__ == '__main__':
    unittest.main()

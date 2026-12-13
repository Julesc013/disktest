"""Changing an imported module invalidates evidence even if the launcher is unchanged."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import source_metadata as metadata


class RuntimeSourceIdentityRC3Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-source-identity-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.package = self.root / "source/disktest"
        self.package.mkdir(parents=True)
        (self.root / "disktest.py").write_text("# thin entrypoint\n")
        (self.package / "__init__.py").write_text("")
        (self.package / "version.py").write_text('VERSION = "0.9.0-rc.3"\n')
        (self.package / "engine.py").write_text('SCENARIOS = {"synthetic": "fixture"}\nraise RuntimeError("must never execute")\n')

    @staticmethod
    def require(value, message):
        if not value:
            raise ValueError(message)

    def test_metadata_reads_package_authority_without_importing_code(self):
        self.assertEqual(metadata.runtime_declarations(self.root / "disktest.py"),
                         {"VERSION": "0.9.0-rc.3", "SCENARIOS": {"synthetic": "fixture"}})
        (self.package / "version.py").unlink()
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            metadata.runtime_declarations(self.root / "disktest.py")

    def test_imported_module_mutation_addition_or_omission_invalidates_receipt(self):
        binding = metadata.runtime_binding(self.root)
        expected_names = {"disktest.py", "source/disktest/__init__.py",
                          "source/disktest/version.py", "source/disktest/engine.py"}
        self.assertEqual(set(binding["runtime_source_hashes"]), expected_names)
        for name in expected_names:
            self.assertEqual(binding["runtime_source_hashes"][name],
                             hashlib.sha256((self.root / name).read_bytes()).hexdigest())
        metadata.verify_runtime_binding(binding, self.root, self.require)
        with self.assertRaisesRegex(ValueError, "complete current runtime"):
            metadata.verify_runtime_binding({"source_sha256": binding["runtime_source_hashes"]["disktest.py"]},
                                            self.root, self.require)
        source = self.package / "engine.py"
        original = source.read_bytes()
        source.write_bytes(original + b"# changed\n")
        with self.assertRaises(ValueError):
            metadata.verify_runtime_binding(binding, self.root, self.require)
        source.write_bytes(original)
        (self.package / "new.py").write_text("# untested import\n")
        with self.assertRaises(ValueError):
            metadata.verify_runtime_binding(binding, self.root, self.require)

    def test_bytecode_is_excluded_but_linked_resources_cannot_escape(self):
        expected = metadata.runtime_binding(self.root)
        cache = self.package / "__pycache__"
        cache.mkdir()
        (cache / "engine.cpython-312.pyc").write_bytes(b"irrelevant cache")
        self.assertEqual(metadata.runtime_binding(self.root), expected)
        (self.package / "escape").symlink_to(self.root / "disktest.py")
        with self.assertRaisesRegex(RuntimeError, "symbolic link"):
            metadata.runtime_binding(self.root)


if __name__ == "__main__":
    unittest.main()

"""The independent companion stays byte-identical across DiskTest development."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("verify_companion_090", ROOT / "tools/verify_companion.py")
companion = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(companion)


class FrozenCompanionTests(unittest.TestCase):
    def test_original_archive_and_all_members_match(self):
        value = companion.verify(ROOT)
        self.assertEqual((value["package_version"], value["runtime_version"]), ("2.0.0", "2.0"))

    def copy(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        target = Path(temp.name)
        for family in ("releases/alsblk", "source/alsblk"):
            shutil.copytree(ROOT / family, target / family)
        return target

    def test_original_is_verifiable_without_a_worktree_renderer(self):
        target = self.copy()
        shutil.rmtree(target / "source")
        self.assertEqual(companion.verify(target)["runtime_version"], "2.0")

    def test_catalog_renamed_or_replaced_by_link_is_rejected(self):
        target = self.copy()
        catalog = next((target / "releases/alsblk/2.0.0").glob("*.json"))
        other = catalog.with_name("surprise.json")
        catalog.rename(other)
        with self.assertRaises(ValueError):
            companion.verify(target)
        other.rename(target / "outside")
        catalog.symlink_to(target / "outside")
        with self.assertRaises(ValueError):
            companion.verify(target)

    def test_archive_and_distribution_identity_changes_are_rejected(self):
        target = self.copy()
        archive = target / "releases/alsblk/2.0.0/lsblk-auto-2.0.zip"
        original = archive.read_bytes()
        archive.write_bytes(original + b"changed")
        with self.assertRaisesRegex(ValueError, "archive changed"):
            companion.verify(target)
        archive.write_bytes(original)
        manifest = next((target / "releases/alsblk/2.0.0").glob("*.json"))
        data = json.loads(manifest.read_text())
        data["runtime_version"] = "2.0.0"
        manifest.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "identity changed"):
            companion.verify(target)


if __name__ == "__main__":
    unittest.main()

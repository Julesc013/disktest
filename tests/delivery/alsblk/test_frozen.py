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

    def test_modified_runtime_cannot_be_hidden_by_updating_member_manifest(self):
        target = self.copy()
        path = target / "source/alsblk/lsblk-auto.py"
        path.write_bytes(path.read_bytes() + b"\n# changed\n")
        metadata = json.loads((target / "releases/alsblk/2.0.0/adaptive-lsblk-2.0.0.json").read_text())
        record = next(x for x in metadata["files"] if x["path"] == "lsblk-auto.py")
        record.update(bytes=path.stat().st_size, sha256=companion.digest(path.read_bytes()))
        (target / "releases/alsblk/2.0.0/adaptive-lsblk-2.0.0.json").write_text(json.dumps(metadata))
        with self.assertRaisesRegex(ValueError, "Frozen member changed"):
            companion.verify(target)

    def test_extra_missing_and_symlink_members_are_rejected(self):
        target = self.copy()
        frozen = target / "source/alsblk"
        (frozen / "surprise.txt").write_text("unexpected")
        with self.assertRaises(ValueError):
            companion.verify(target)
        (frozen / "surprise.txt").unlink()
        content = (frozen / "lsblk-auto.example.conf").read_bytes()
        (frozen / "lsblk-auto.example.conf").unlink()
        with self.assertRaises(ValueError):
            companion.verify(target)
        outside = target / "outside-readme"
        outside.write_bytes(content)
        (frozen / "lsblk-auto.example.conf").symlink_to(outside)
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
        manifest = target / "releases/alsblk/2.0.0/adaptive-lsblk-2.0.0.json"
        data = json.loads(manifest.read_text())
        data["runtime_version"] = "2.0.0"
        manifest.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "identity changed"):
            companion.verify(target)


if __name__ == "__main__":
    unittest.main()

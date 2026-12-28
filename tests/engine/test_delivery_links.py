"""A30/A31, F40. Source-tree links can break after applying package exclusions."""
import posixpath
from pathlib import Path
import re
from unittest import TestCase

from tools.build_release import public_path

ROOT = Path(__file__).resolve().parents[2]


def broken(document, body):
    for link in re.findall(r'\]\(([^)]+)\)', body):
        if "://" in link or link.startswith(("#", "mailto:")):
            continue
        path = posixpath.normpath(posixpath.join(posixpath.dirname(document), link.split("#", 1)[0]))
        target = ROOT / path
        if target.is_dir() and not path.startswith(("/", "../")):
            if any(public_path(child.relative_to(ROOT).as_posix()) for child in target.rglob("*") if child.is_file()):
                continue
        if not target.is_file() or not public_path(path):
            yield document, path


class DeliveryLinks(TestCase):
    def test_disposable_guest_boot_and_test_controller_stay_out_of_distributions(self):
        # Check the path even inside a package which already omits the CI fixtures.
        for relative in ("tools/guest/verify.py","tools/guest/terminal.py","tools/guest/test_terminal.py",
                         "tools/guest/check.py","tools/guest/test_check.py","tools/guest/test_receipt.py",
                         "tools/guest/Dockerfile","tools/guest/observation_cost.py",
                         "tools/guest/controller.py","tools/guest/target.h","tools/guest/boot.sh",
                         "tools/guest/init.sh","tools/guest/partition.py",".github/workflows/guest.yml"):
            with self.subTest(path=relative):
                self.assertFalse(public_path(relative))
        self.assertTrue(public_path("tools/inventory_custody.py"))

    def test_package_omits_model_but_keeps_the_guide(self):
        source = "docs/WORK_0.9.0.md"
        body = "[model](../rc14/README.md#try) [guide](0.9.0/rc14/HANDOFF.md) [web](https://example.org)"
        self.assertEqual(list(broken(source, body)), [(source, "rc14/README.md")])

    def test_every_current_guide_links_to_included_members(self):
        documents = list(ROOT.glob("*.md")) + list((ROOT / "docs").glob("*.md"))
        documents.extend((ROOT / "docs/0.9.0/rc14").glob("*.md"))
        documents.append(ROOT/"source"/"disktest"/"README.md")
        missing = []
        for source in sorted(documents):
            path = source.relative_to(ROOT).as_posix()
            if public_path(path):
                missing.extend(broken(path, source.read_text(encoding="utf-8")))
        self.assertEqual(missing, [])

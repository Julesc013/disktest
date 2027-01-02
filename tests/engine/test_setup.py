"""S01–16. Exercise the actual command in a private, Git-free directory."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from disktest import VERSION
import zipfile


ROOT = Path(__file__).resolve().parents[2]
PYTHON = [sys.executable, "-IBS"]


class Distribution(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.prefix = self.root / "Station Ω"
        self.media = self.root / "downloads"
        self.source = self.root / "copy"
        self.call([*PYTHON, ROOT / "tools/direct_archive.py", self.media])
        self.pyz, = self.media.glob("*.pyz")
        self.zip, = self.media.glob("*-source.zip")
        with zipfile.ZipFile(self.zip) as bundle:
            bundle.extractall(self.source)

    def call(self, args, code=0, answer="", cwd=None):
        reply = subprocess.run(args, cwd=cwd or self.root, input=answer, env={"HOME": str(self.root)},
                               capture_output=True, text=True, timeout=20)
        self.assertEqual(reply.returncode, code, (args, reply.stdout, reply.stderr))
        return reply.stdout

    def run_json(self, *args, entry=None, **kwargs):
        return json.loads(self.call([*PYTHON, entry or self.pyz, *args, "--prefix", self.prefix,
                                     "--json"], **kwargs))

    def test_maintenance_survives_a_broken_application(self):
        (self.source / "source/disktest/cli.py").write_text("raise RuntimeError('broken application')")
        run = self.source / "run.py"
        self.assertIn("setup", self.call([*PYTHON, run, "setup", "--help"]))
        self.assertIn("setup", self.call([sys.executable, "-BS", "-m", "disktest", "setup", "--help"],
                                         cwd=self.source / "source"))
        self.call([*PYTHON, run, "--device", "setup"], code=1)
        self.assertFalse(self.prefix.exists())

    def test_one_product_layout_for_source_and_archive(self):
        root = self.source / "source"
        setup = root / "disktest/setup"
        self.assertTrue((setup / "cli.py").is_file())
        self.assertFalse((root / "disktest_setup").exists())
        with zipfile.ZipFile(self.pyz) as portable:
            for module in (root / "disktest").rglob("*.py"):
                self.assertEqual(portable.read(str(module.relative_to(root))), module.read_bytes())
            self.assertIn("disktest/launcher.py", portable.namelist())
            self.assertNotIn("disktest_entry.py", portable.namelist())
            self.assertFalse(any(n.startswith("disktest_setup/") for n in portable.namelist()))
        (root / "disktest/version.py").write_text("raise RuntimeError('broken application version')")
        for entry, cwd in (([*PYTHON, self.source / "run.py"], self.root),
                           ([sys.executable, "-BS", "-m", "disktest"], root)):
            self.assertIn("DiskTest setup", self.call([*entry, "setup", "--version"], cwd=cwd))
            self.call([*entry, "--version"], code=1, cwd=cwd)

    def test_reject_legacy_layout_and_schema_before_mutation(self):
        root = self.source / "source"
        (root / "disktest/setup").rename(root / "disktest_setup")
        archive = self.root / "previous.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            for item in self.source.rglob("*"):
                bundle.write(item, "snapshot/" + str(item.relative_to(self.source)))
        for source in self.source, archive:
            self.run_json("install", source, "--apply", "--force", code=3)
        self.assertFalse(self.prefix.exists())
        self.run_json("install", "--apply")
        record = self.prefix / "share/disktest/current.json"
        legacy = json.loads(record.read_text())
        self.assertEqual(legacy["schema"], 2)
        legacy["schema"] = 1
        record.write_text(json.dumps(legacy))
        before = {p: p.read_bytes() for p in self.prefix.rglob("*") if p.is_file()}
        self.run_json("install", "--apply", "--force", code=5)
        self.assertEqual(before, {p: p.read_bytes() for p in self.prefix.rglob("*") if p.is_file()})

    def test_source_cannot_mix_old_and_new_setup_trees(self):
        expected = self.run_json("verify", self.source)["source"]["payload"]
        other = self.source / "source/disktest_setup"
        other.mkdir(exist_ok=True)
        # Git can leave an empty directory or ignored bytecode on branch changes.
        self.assertEqual(self.run_json("verify", self.source)["source"]["payload"], expected)
        (other / "__pycache__").mkdir()
        (other / "__pycache__/cli.pyc").write_bytes(b"stale")
        self.assertEqual(self.run_json("verify", self.source)["source"]["payload"], expected)
        (other / "cli.py").write_bytes(b"raise AssertionError('wrong tree')")
        mixed = self.root / "mixed.zip"
        with zipfile.ZipFile(mixed, "w") as bundle:
            for file in self.source.rglob("*"):
                if file.is_file():
                    bundle.write(file, str(file.relative_to(self.source)))
        for source in (self.source, mixed):
            self.run_json("install", source, "--apply", "--force", "--verify", "off", code=3)
        self.assertFalse(self.prefix.exists())
        self.assertEqual(self.run_json("verify", self.zip)["source"]["payload"], expected)

    def test_three_media_one_identity_and_no_implicit_install(self):
        setup, = self.media.glob("*-setup.zip")
        with zipfile.ZipFile(setup) as bundle:
            self.assertEqual(bundle.read("disktest.pyz"), self.pyz.read_bytes())
        expected = hashlib.sha256(self.pyz.read_bytes()).hexdigest()
        for entry in (self.pyz, self.source / "run.py", setup):
            result = self.run_json(*([] if entry == setup else ["setup"]), entry=entry, answer="yes\n")
            self.assertEqual(result["outcome"], "preview")
            self.assertNotIn("verified local copy", " ".join(result["changes"]))
            self.assertEqual(result["source"]["payload"], expected)
        for source in (self.zip, self.pyz, self.source, setup):
            self.assertEqual(self.run_json("verify", source)["source"]["payload"], expected)
        self.assertFalse(self.prefix.exists())

    def test_damaged_archive_and_wrong_pin_do_not_authorize_install(self):
        digest = hashlib.sha256(self.pyz.read_bytes()).hexdigest()
        self.run_json("verify", self.pyz, "--verify", "required", code=3)
        self.run_json("verify", self.pyz, "--verify", "required", "--expected-sha256", digest)
        self.run_json("setup", "--apply", "--force", "--expected-sha256", "0"*64, code=3)
        with zipfile.ZipFile(self.zip, "a") as bundle:
            bundle.writestr("../outside", "untrusted")
        self.run_json("install", self.zip, "--apply", code=3)
        self.assertFalse(self.prefix.exists())
        self.assertFalse((self.root / "outside").exists())

    def create_sibling_bin(self):
        # Both pre-existing directories must be trusted even under umask 0002.
        self.prefix.mkdir(mode=0o755)
        (self.prefix / "bin").mkdir(mode=0o755)

    def test_install_rollback_repair_pin_and_remove_the_right_files(self):
        command = self.prefix / "bin/disktest"
        root = self.prefix / "share/disktest"
        sibling = self.prefix / "bin/alsblk"
        self.create_sibling_bin()
        sibling.write_bytes(b"unrelated")
        first = self.run_json("install", "--apply")
        self.assertEqual(first["outcome"], "applied")
        original = first["active"]["app"]
        self.assertIn(VERSION, self.call([command, "--version"]))
        self.assertEqual(self.run_json("setup", "--apply")["outcome"], "unchanged")
        self.run_json("rollback", "--apply", code=4)
        self.run_json("versions", "--pin", original, "--apply")
        instances = [original]
        for patch in (1, 2):
            (self.source / "source/disktest/version.py").write_text(f'VERSION = "1.2.{patch}"\n')
            result = self.run_json("update", self.source, "--apply", entry=command)
            instances.append(result["active"]["app"])
        old, middle, new = instances
        self.assertEqual(self.run_json("rollback", "--setup-only", "--apply")["active"]["app"], new)
        self.assertEqual(self.run_json("status")["active"]["setup"], middle)
        self.assertEqual(self.run_json("rollback", "--apply")["active"]["app"], middle)
        self.assertEqual(self.run_json("rollback", "--apply")["active"]["app"], new)
        self.assertEqual(self.run_json("cleanup", "--apply")["outcome"], "unchanged")
        self.run_json("versions", "--unpin", old, "--apply")
        self.assertGreater(self.run_json("cleanup", "--apply")["reclaimed_bytes"], 0)
        self.assertFalse((root / "instances" / old).exists())
        program = root / "instances" / new / "disktest.pyz"
        command.unlink()
        program.write_bytes(b"edited")
        self.run_json("repair", self.pyz, "--apply", code=3)
        self.run_json("repair", self.source, "--apply")
        self.assertIn("1.2.2", self.call([command, "--version"]))
        self.run_json("uninstall", "--apply", entry=command)
        self.assertFalse(command.exists())
        self.assertEqual(sibling.read_bytes(), b"unrelated")
        self.assertIn(b"edited", [p.read_bytes() for p in root.rglob("*.pyz")])

    def test_relocated_install_and_edited_launcher(self):
        self.call([*PYTHON, self.pyz, "install", "--portable", self.prefix, "--apply"])
        self.prefix = self.prefix.rename(self.root / "Moved Ω")
        command = self.prefix / "bin/disktest"
        self.assertIn(VERSION, self.call([command, "--version"]))
        self.assertEqual(json.loads(self.call([command, "status", "--json"]))["prefix"], str(self.prefix))
        command.write_bytes(b"hand edited")
        self.run_json("uninstall", "--apply", code=4)
        self.assertEqual(command.read_bytes(), b"hand edited")

    def test_outer_setup_pin_is_checked_against_the_named_zip(self):
        setup, = self.media.glob("*-setup.zip")
        outer = hashlib.sha256(setup.read_bytes()).hexdigest()
        values = self.run_json("--expected-sha256", outer, "--verify", "required", entry=setup)
        self.assertEqual(values["source"]["input_sha256"], outer)
        self.assertEqual(values["outcome"], "preview")
        self.run_json("--expected-sha256", "f"*64, entry=setup, code=3)
        self.assertFalse(self.prefix.exists())

    def test_preserve_changed_software_when_removing_then_reinstalling(self):
        state = self.run_json("install", "--apply")["active"]
        base = self.prefix / "share/disktest"
        original = base / "instances" / state["app"] / "disktest.pyz"
        original.write_bytes(b"local change")
        self.run_json("uninstall", "--apply")
        self.run_json("setup", "--apply")
        self.assertEqual(original.read_bytes(), self.pyz.read_bytes())
        self.assertIn(b"local change", [path.read_bytes() for path in base.rglob("*.pyz")])

    def test_oversize_inactive_receipt_does_not_break_maintenance(self):
        first = self.run_json("setup", "--apply")["active"]["app"]
        (self.source / "source/disktest/version.py").write_text('VERSION = "1.2.1"\n')
        self.run_json("update", self.source, "--apply")
        receipt = self.prefix / "share/disktest/instances" / first / "receipt.json"
        receipt.write_bytes(b"x" * 1048577)
        self.assertEqual(self.run_json("status")["instances"][first]["condition"], "changed")
        self.run_json("rollback", "--apply", code=4)
        self.run_json("cleanup", "--apply")
        self.assertEqual(receipt.stat().st_size, 1048577)

    def test_old_provider_does_not_drop_new_members_from_source(self):
        active = self.run_json("install", "--apply")["active"]
        for name in ("disktest/choices.py", "disktest/setup/new/entry.py",
                     "disktest/resources/sample.json", "disktest/setup/data.json"):
            with self.subTest(member=name):
                module = self.source / "source" / name
                module.parent.mkdir(exist_ok=True)
                module.write_text("raise AssertionError('never import during resolution')")
                archive = self.root / "next.zip"
                with zipfile.ZipFile(archive, "w") as bundle:
                    for file in self.source.rglob("*"):
                        if file.is_file():
                            bundle.write(file, "snapshot/" + str(file.relative_to(self.source)))
                for source in (self.source, archive):
                    result = self.run_json("update", source, "--force", "--verify", "off", "--apply", code=3)
                    self.assertIn("inventory", result["blockers"][0])
                    self.assertEqual(self.run_json("status")["active"], active)
                module.unlink()
                if module.parent.name in ("new", "resources"):
                    module.parent.rmdir()

    def test_local_fixture_and_other_products_never_become_release_files(self):
        fixture = self.source / "tests/engine/fixtures/local-only.json"
        fixture.write_text("invented private data")
        (self.source / "source/other-product.py").write_text("another product")
        package = self.source / "source/disktest"
        (package / "README.md").write_text("local documentation")
        cache = package / "__pycache__"
        cache.mkdir(exist_ok=True)
        (cache / "old.pyc").write_bytes(b"old compiled file")
        self.call([*PYTHON, self.source / "tools/direct_archive.py", self.root / "rebuilt"])
        for path in self.media.iterdir():
            self.assertTrue(path.read_bytes() == (self.root / "rebuilt" / path.name).read_bytes(), path.name)

    def test_setup_only_does_not_follow_an_unchanged_app_or_block_two_repairs(self):
        old = self.run_json("install", "--apply")["active"]["app"]
        module = self.source / "source/disktest/setup/__init__.py"
        module.write_text(module.read_text().replace('"2.0.0"', '"2.1.0"'))
        state = self.run_json("update", self.source, "--setup-only", "--apply")["active"]
        provider = state["setup"]
        self.assertNotEqual(old, provider)
        self.assertEqual(state["app"], old)
        self.assertEqual(self.run_json("install", "--apply")["active"], state)
        command = self.prefix / "bin/disktest"
        self.assertEqual(self.call([command, "setup", "--version"]).strip(), "DiskTest setup 2.1.0")
        base = self.prefix / "share/disktest/instances"
        for key in (old, provider):
            (base / key / "disktest.pyz").write_bytes(b"damaged")
        first = self.run_json("repair", self.pyz, "--apply", code=5)
        self.assertFalse(first["pending"])
        self.assertEqual(first["instances"][old]["condition"], "intact")
        self.assertEqual(first["instances"][provider]["condition"], "changed")
        self.run_json("repair", self.source, "--apply")
        self.run_json("doctor", "--smoke")
        self.assertEqual(self.run_json("rollback", "--setup-only", "--apply")["active"]["setup"], old)

    def test_explicit_overrides_have_limited_scope(self):
        actual = hashlib.sha256(self.pyz.read_bytes()).hexdigest()
        override = ("--expected-sha256", "0"*64, "--accept-mismatch", actual, "--force")
        self.run_json("install", *override, "--verify", "required", "--apply", code=3)
        self.run_json("install", "--system", "--apply", code=3 if os.geteuid() else 0)
        if os.geteuid() == 0:
            self.run_json("uninstall", "--apply")
        state = self.run_json("install", *override, "--apply")
        receipt = state["instances"][actual]
        self.assertEqual(receipt["integrity"], "mismatch overridden")
        self.assertIn(actual, receipt["exceptions"][0])
        self.assertNotIn("verified local copy", " ".join(state["changes"]))
        file = self.source / "source/disktest/version.py"
        file.write_text('VERSION = "0.9.0-rc.25"\n')
        self.run_json("upgrade", self.source, "--force", "--apply", code=3)
        self.run_json("upgrade", self.source, "--allow-downgrade", "--apply")
        self.run_json("rollback", "--apply")
        self.assertEqual(self.run_json("status")["active"]["app"], actual)

    def test_actual_managed_reader_blocks_replacement(self):
        self.run_json("install", "--apply")
        command = self.prefix / "bin/disktest"
        with subprocess.Popen([command, "--log-dir", self.root], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, cwd=self.root, env={"HOME": str(self.root)}) as job:
            try:
                import select
                self.assertTrue(select.select([job.stdout], [], [], 10)[0])
                self.assertIn(("DiskTest " + VERSION).encode(), job.stdout.read1(4096))
                self.run_json("uninstall", "--apply", code=4)
            finally:
                job.communicate(b"\n", timeout=8)
        self.run_json("uninstall", "--apply")

    def test_invalid_manifest_and_inventory_are_structural_errors(self):
        setup, = self.media.glob("*-setup.zip")
        with zipfile.ZipFile(setup) as z:
            files = {n: z.read(n) for n in z.namelist()}
        for change in ({"product": "other"}, {"schema": 9}, {"version": "0.8.5"}):
            with self.subTest(change=change), zipfile.ZipFile(setup, "w") as z:
                for name, data in files.items():
                    if name == "manifest.json":
                        data = json.dumps(dict(json.loads(data), **change))
                    z.writestr(name, data)
            self.run_json("install", setup, "--force", "--verify", "off", "--apply", code=3)
            self.assertFalse(self.prefix.exists())

    def test_legacy_and_sibling_ownership_is_independent(self):
        base = self.root / "legacy/share/disktest"
        original = {base / "rc15/file": b"edited", base / "rc16/file": b"original"}
        for path, data in original.items():
            path.parent.mkdir(parents=True)
            path.write_bytes(data)
        refusal = self.call([*PYTHON, self.pyz, "install", "--prefix", self.root / "legacy", "--apply"], code=4)
        self.assertIn("Unmanaged directory", refusal)
        self.create_sibling_bin()
        for first in ("alsblk", "disktwin", "disktest"):
            standins = {self.prefix / "bin" / n: n.encode() for n in ("alsblk", "disktwin")}
            for path, data in standins.items():
                path.write_bytes(data)
            self.run_json("install", "--apply")
            for name in dict.fromkeys([first, "disktest", "alsblk", "disktwin"]):
                if name == "disktest":
                    self.run_json("uninstall", "--apply")
                else:
                    path = self.prefix / "bin" / name
                    self.assertEqual(path.read_bytes(), standins.pop(path))
                    path.unlink()
                for path, data in {**original, **standins}.items():
                    self.assertEqual(path.read_bytes(), data)

    def test_fresh_directories_resist_group_writable_umask_without_changing_existing_ones(self):
        def install(prefix, expected):
            result = subprocess.run([*PYTHON, self.pyz, "setup", "--prefix", prefix, "--apply", "--json"],
                                    cwd=self.root, input="", env={"HOME": str(self.root)}, umask=0o002,
                                    capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, expected, result.stdout)
            return json.loads(result.stdout)

        unsafe = self.root / "shared"
        unsafe.mkdir()
        unsafe.chmod(0o775)
        self.assertEqual(install(unsafe, 4)["outcome"], "blocked")
        self.assertEqual(unsafe.stat().st_mode & 0o777, 0o775)
        self.assertFalse(list(unsafe.iterdir()))
        self.assertEqual(install(self.prefix, 0)["outcome"], "applied")
        self.assertEqual(install(self.prefix, 0)["outcome"], "unchanged")
        for item in (self.prefix, *self.prefix.rglob("*")):
            if item.is_dir():
                self.assertEqual(item.stat().st_mode & 0o022, 0, item)

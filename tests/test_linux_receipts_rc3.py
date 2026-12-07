"""The publication attachment must identify every actual Linux userspace."""
import copy
import shutil
import tempfile
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import qualify_linux


class LinuxReceiptTests(unittest.TestCase):
    def test_rejects_missing_lane_wrong_artifact_and_unverified_route(self):
        binding = {"version": "0.9.0-rc.3", "commit": "1" * 40, "runtime_tree_sha256": "2" * 64}
        journal = {"status": "passed", "events": 12, "sha256": "d" * 64}
        row = {"status": "passed", "install_preview_apply_remove": True, "os_release": "ID=test",
               "routes": {route: {"version": "disktest " + binding["version"], "synthetic_inspection": "passed", "journal": journal}
                          for route in ("source", "pyz", "managed")},
               "volatile_journal": journal,
               "native_regular_files": {"zero": {"status": "passed", "bytes": 32 * 1024 * 1024},
                   "read": {"status": "passed", "bytes": 32 * 1024 * 1024},
                   "fio": {"status": "passed", "bytes": 32 * 1024 * 1024, "version": "fio-3.fixture"},
                   "ext4": {"status": "passed", "signature": "ext4", "fsck_status": 0}},
               "doctor": {"target_accessed": False, "hardware_qualification_performed": False,
                          "operation_authorization": False, "tools": [{"status": "missing"}]}}
        matrix = {lane: dict(binding, **row, lane=lane, image=image,
                             image_identity="sha256:" + (qualify_linux.RESCUE_SHA256 if lane == "systemrescue" else "3" * 64))
                  for lane, image in qualify_linux.linux_images(binding["version"]).items()}
        qualify_linux.verify(matrix, binding)
        for operation in (lambda m: m.pop("arch"),
                          lambda m: m["ubuntu"].update(commit="4" * 40),
                          lambda m: m["systemrescue"].update(image_identity="sha256:" + "5" * 64),
                          lambda m: m["rocky"]["routes"].pop("managed"),
                          lambda m: m["fedora"].update(install_preview_apply_remove=False),
                          lambda m: m["debian"]["routes"]["source"].pop("journal"),
                          lambda m: m["alpine"]["native_regular_files"].update(fio={"status": "unavailable", "reason": "missing"}),
                          lambda m: m["rocky"]["native_regular_files"]["read"].update(bytes=1)):
            broken = copy.deepcopy(matrix)
            operation(broken)
            with self.assertRaises(ValueError):
                qualify_linux.verify(broken, binding)

    def test_reduced_ubi_native_fixture_uses_current_capability_owner(self):
        # Real dd read/write on an exclusive disposable regular file; the
        # installed-tool visibility is narrowed only in this test. No real
        # device or system filesystem utility is invoked.
        from disktest_core import constants
        root = Path(__file__).resolve().parents[1]
        which = shutil.which
        if which("dd", path=constants.SAFE_PATH) is None:
            self.skipTest("GNU dd required for disposable native file smoke")
        missing = {"fio", "mkfs.ext4", "mke2fs", "e2fsck"}
        def visible(name, *args, **kwargs):
            return None if name in missing else which(name, *args, **kwargs)
        with tempfile.TemporaryDirectory(prefix="disktest-ubi-negative-") as tmp, \
             mock.patch.object(qualify_linux.shutil,"which",side_effect=visible):
            result=qualify_linux.native_file_smoke(root,Path(tmp),"ubi8")
            self.assertEqual(result["zero"]["status"],"passed")
            self.assertEqual(result["read"]["status"],"passed")
            self.assertEqual(result["fio"]["status"],"unavailable")
            self.assertEqual(result["ext4"]["status"],"unavailable")
            self.assertEqual(result["ext4"]["synthetic_planner_negative"]["enabled_missing_operations"],[])
            self.assertFalse(result["ext4"]["synthetic_planner_negative"]["target_accessed"])
            self.assertFalse((Path(tmp)/"native-check.img").exists())

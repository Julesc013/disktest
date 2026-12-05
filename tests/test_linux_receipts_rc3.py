"""The publication attachment must identify every actual Linux userspace."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import qualify_linux


class LinuxReceiptTests(unittest.TestCase):
    def test_rejects_missing_lane_wrong_artifact_and_unverified_route(self):
        binding = {"version": "fixture", "commit": "1" * 40, "runtime_tree_sha256": "2" * 64}
        row = {"status": "passed", "install_preview_apply_remove": True, "os_release": "ID=test",
               "routes": {route: {"version": "disktest fixture", "synthetic_inspection": "passed"}
                          for route in ("source", "pyz", "managed")},
               "doctor": {"target_accessed": False, "hardware_qualification_performed": False,
                          "operation_authorization": False, "tools": [{"status": "missing"}]}}
        matrix = {lane: dict(binding, **row, lane=lane, image=image,
                             image_identity="sha256:" + (qualify_linux.RESCUE_SHA256 if lane == "systemrescue" else "3" * 64))
                  for lane, image in qualify_linux.IMAGES.items()}
        qualify_linux.verify(matrix, binding)
        for operation in (lambda m: m.pop("arch"),
                          lambda m: m["ubuntu"].update(commit="4" * 40),
                          lambda m: m["systemrescue"].update(image_identity="sha256:" + "5" * 64),
                          lambda m: m["rocky"]["routes"].pop("managed"),
                          lambda m: m["fedora"].update(install_preview_apply_remove=False)):
            broken = copy.deepcopy(matrix)
            operation(broken)
            with self.assertRaises(ValueError):
                qualify_linux.verify(broken, binding)

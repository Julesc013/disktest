"""The dev Verify lane should collect independent evidence after a UI failure.

These checks review the actual workflow conditions. They do not claim a hosted
job ran, permit publication with failed checks, or touch a device.
"""
import re
import unittest
from pathlib import Path


class IndependentDevelopmentEvidence(unittest.TestCase):
    def test_independent_native_and_delivery_checks_require_setup_not_ui_success(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
        for name, prerequisites in (
            ("Native commands on disposable regular files", ("native_tools", "offline_suite")),
            ("Profile software workflows against the immutable previous release", ("native_tools", "offline_suite")),
            ("Verify reproducible historical source archives", ("source_encoder", "offline_suite")),
            ("Verify public source and packaged CLI", ("offline_suite",)),
            ("Build reproducible release package", ("source_encoder", "offline_suite")),
            ("Qualify an isolated administrator-owned managed lifecycle", ("native_tools", "offline_suite", "release_package")),
            ("Verify the extracted release package", ("offline_suite", "release_package")),
        ):
            with self.subTest(name=name):
                step = re.search(r"(?ms)^      - name: " + re.escape(name) +
                                 r"\n(.*?)(?=^      - |\Z)", workflow).group(1)
                condition = re.search(r"(?m)^        if: (.*)$", step)
                self.assertIsNotNone(condition, "independent evidence needs explicit admission")
                self.assertIn("!cancelled()", condition.group(1))
                for dependency in prerequisites:
                    self.assertIn("steps." + dependency + ".outcome == 'success'", condition.group(1))
                    self.assertEqual(workflow.count("        id: " + dependency + "\n"), 1)
                self.assertNotIn("continue-on-error", step)
                self.assertNotIn(" || ", condition.group(1))
                self.assertNotIn("always()", condition.group(1))
                if name.startswith(("Native", "Profile", "Verify reproducible", "Qualify an")):
                    self.assertIn("matrix.python == '3.12'", condition.group(1))
        self.assertIn("needs: [offline, linux-userspace]", workflow)  # final assembly is still dependent


if __name__ == "__main__":
    unittest.main()

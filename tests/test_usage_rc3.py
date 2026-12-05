"""Typed usage/layout presentation and independent admission controls."""
import dataclasses
import io
import unittest

from disktest_core import admission
from disktest_core import models
from disktest_core import operator_review
from disktest_core import plan_model
from disktest_core import simulation
from disktest_core import terminal_ui



class UsageAssessmentTests(unittest.TestCase):
    def device(self):
        return simulation.simulated_device("sata-ssd")

    def test_checked_empty_observations_are_inactive_without_claiming_empty_disk(self):
        usage, layout = admission.target_facts(self.device())
        self.assertEqual(usage.state, "inactive")
        self.assertEqual(layout.state, "unrecognized")
        self.assertIn("does not establish an empty or erased", layout.summary)

    def test_unperformed_observation_is_unknown(self):
        usage, layout = admission.target_facts(models.Device("/dev/SYNTHETIC"))
        self.assertEqual(usage.state, "unknown")
        self.assertEqual(layout.state, "unknown")

    def test_child_mount_is_active_and_independently_holds_full_read(self):
        device = self.device()
        device.children = [models.Child("/dev/sdz1", "8:241", 2048, 100000, mounts=["/workshop"])]
        usage, _ = admission.target_facts(device)
        self.assertEqual(usage.state, "active")
        self.assertEqual(usage.evidence[0].endpoint, "/dev/sdz1")
        findings = admission.admission_findings(device)
        active = [item for item in findings if item.code == "H-ACTIVE-USE"]
        self.assertEqual(len(active), 1)
        self.assertIn("read", active[0].operations)
        self.assertFalse(active[0].waivable)

    def test_swap_is_typed_active_and_original_restriction_remains(self):
        device = self.device()
        admission.record_usage_evidence(device, "active-swap", "active", "Observed active swap", role="swap")
        usage, _ = admission.target_facts(device)
        self.assertEqual(usage.state, "active")
        self.assertEqual(usage.roles, ("swap",))
        self.assertIn("Observed active swap", device.reasons)
        self.assertTrue(any("read" in item.operations for item in admission.admission_findings(device)))

    def test_unknown_namespace_is_not_reported_as_confirmed_activity(self):
        device = self.device()
        admission.record_usage_evidence(device, "namespace-unavailable", "unknown", "Namespace unavailable")
        usage, _ = admission.target_facts(device)
        self.assertEqual(usage.state, "unknown")
        self.assertNotIn("Active use observed", usage.summary)

    def test_roles_follow_observed_mounts_not_disk_names_or_efi_signature(self):
        for name in ("/dev/sda", "/dev/nvme0n1", "/dev/only-drive"):
            device = self.device()
            device.path = name
            device.storage_signatures = [{"type": "vfat", "path": name + "1", "source": "synthetic EFI"}]
            usage, _ = admission.target_facts(device)
            self.assertEqual(usage.roles, ())
            self.assertEqual(usage.state, "inactive")
        device.mounts = ["/"]
        usage, _ = admission.target_facts(device)
        self.assertEqual(usage.roles, ("root mount",))

    def test_ordinary_unmounted_partition_is_layout_not_active_use(self):
        device = self.device()
        device.children = [models.Child("/dev/sdz1", "8:241", 2048, 100000)]
        device.storage_signatures = [{"type": "ext4", "path": "/dev/sdz1", "source": "synthetic wipefs"}]
        usage, layout = admission.target_facts(device)
        self.assertEqual(usage.state, "inactive")
        self.assertEqual(layout.state, "detected")
        self.assertIn("contents have not been inspected", layout.summary)
        self.assertFalse(any(item.code == "H-ACTIVE-USE" for item in admission.admission_findings(device)))

    def test_snapshots_do_not_alias_mutable_device_observations(self):
        device = self.device()
        device.mounts = ["/data"]
        device.storage_signatures = [{"type": "ext4", "path": "/dev/sdz1", "source": "synthetic"}]
        usage, layout = admission.target_facts(device)
        device.mounts.clear()
        device.storage_signatures[0]["type"] = "changed"
        self.assertEqual(usage.state, "active")
        self.assertEqual(layout.signatures[0].kind, "ext4")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            usage.evidence[0].detail = "forged"

    def test_active_observation_wins_but_uncertainty_is_retained(self):
        device = self.device()
        device.mounts = ["/data"]
        admission.record_usage_evidence(device, "missing-topology", "unknown", "Topology unavailable")
        usage, _ = admission.target_facts(device)
        self.assertEqual(usage.state, "active")
        self.assertTrue(any(item.state == "unknown" for item in usage.evidence))

    def test_prose_cannot_change_typed_usage_state(self):
        device = self.device()
        admission.record_usage_evidence(device, "missing-topology", "unknown", "ACTIVE ROOT / SWAP")
        usage, _ = admission.target_facts(device)
        self.assertEqual(usage.state, "unknown")
        self.assertEqual(usage.roles, ())

    def test_card_and_plan_use_the_same_current_use_explanation(self):
        device = self.device()
        admission.record_usage_evidence(device, "namespace-unavailable", "unknown", "Namespace unavailable")
        config = models.Config()
        policy = plan_model.derive_policy(device, config)
        plan = plan_model.build_plan(device, config, policy)
        buffers = []
        for render in (lambda ui: operator_review.print_device_card(device, ui),
                       lambda ui: operator_review.print_plan(device, config, policy, plan, ui)):
            stream = io.StringIO()
            render(terminal_ui.UI("never", stream))
            buffers.append(stream.getvalue())
        for text in buffers:
            self.assertIn("Current use not fully established", text)
        self.assertIn("Namespace unavailable", buffers[0])

    def test_inactive_member_preservation_stays_independent(self):
        device = simulation.simulated_device("inactive-member")
        usage, layout = admission.target_facts(device)
        self.assertEqual(usage.state, "inactive")
        self.assertEqual(layout.state, "detected")
        finding = next(item for item in admission.admission_findings(device) if item.code == "H-INACTIVE-LAYOUT")
        self.assertIn("zero", finding.operations)
        self.assertNotIn("read", finding.operations)


if __name__ == "__main__":
    unittest.main()

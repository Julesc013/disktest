"""Documented exact part classification; all devices and policy records fabricated."""
import copy
import io
import unittest
from unittest import mock

from disktest import disk_health, models, operator_review, plan_model, policy_rules
from disktest import runtime_errors, saved_settings, simulation, terminal_ui


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        self.device = simulation.simulated_device("hpe-hdd")
        self.device.protection = {"type": 0, "kernel": {}}
        self.config = models.Config(brand="EMC", audited=True, job_check="yes",
            part_number="FIXTURE-PART-123", order_ref="FIXTURE-ORDER",
            _target_session_id="SYNTHETIC-TARGET-EPOCH", policy_digest="a"*64)
        self.record = {"id": "site-fixture-part", "reference": "FIXTURE-REVIEW-7",
            "reason": "Synthetic exact generic-part equivalence for tests only",
            "sources": ["fixture-part-source"],
            "match": {"part_number": self.config.part_number, "vendor": self.device.vendor,
                "model": self.device.model, "firmware": self.device.firmware,
                "protocol": self.device.protocol, "media": self.device.media,
                "size": self.device.size, "logical": self.device.logical, "physical": self.device.physical,
                "protection_type": 0}}
        self.config.policy_data = {"schema_version": 1, "policy_id": "fixture-policy",
            "platforms": [], "rules": [], "sources": [{"id": "fixture-part-source",
                "title": "Fabricated independent part evidence", "revision": "fixture-1",
                "reference": "SYNTHETIC ONLY"}], "reviewed_generic_parts": [self.record]}
        policy_rules.validate_policy_document(self.config.policy_data)
        self.ui = terminal_ui.UI("never", io.StringIO())

    def accept(self):
        confirm = (self.device.serial or self.device.wwn) + " " + self.record["reference"]
        with mock.patch.object(self.ui, "question", side_effect=["yes", confirm]) as ask:
            self.assertTrue(operator_review.edit_classification(self.device, self.config, self.ui))
        self.assertEqual(ask.call_args_list[0].args[:2], ("Review this exact part as generic", "no"))

    def keys(self, device=None, config=None):
        return {s.key for s in plan_model.build_plan(device or self.device, config or self.config)}

    def test_exact_record_requires_deliberate_review_and_fresh_approval(self):
        original = copy.deepcopy(self.device)
        self.assertIn("emc", disk_health.brand_flags(self.device, self.config.brand))
        self.assertEqual(self.keys(), {"baseline", "read", "post"})
        self.assertTrue(operator_review.classification_review_available(self.device, self.config))
        old = plan_model.plan_fingerprint(self.device, self.config)
        self.config.allow_destructive, self.config.approved_plan_digest = True, old
        self.accept()
        view = self.ui.stream.getvalue()
        self.assertIn("Current specialist indicators", view.split("Proposed procedure")[-1].split("Exact confirmation")[0])
        self.assertEqual(self.device, original)
        self.assertEqual(self.config.job_check, "unknown")
        self.assertFalse(self.config.allow_destructive)
        self.assertEqual(self.config.approved_plan_digest, "")
        self.assertNotIn("Work order confirmed for this procedure", self.ui.stream.getvalue())
        self.assertIn("prepare", self.keys())
        self.assertIn("read", self.keys())  # ordinary HPE remains read by default
        self.assertNotIn("zero", self.keys())
        self.config.full_write_required = "yes"
        self.assertIn("zero", self.keys())
        self.assertNotEqual(plan_model.plan_fingerprint(self.device, self.config), old)
        self.assertNotIn("_classification_review", saved_settings.recovery_settings(self.config))

    def test_decline_wrong_confirmation_or_missing_evidence_never_promotes(self):
        for answers in (["no"], ["yes", "WRONG SERIAL AND REFERENCE"]):
            with mock.patch.object(self.ui, "question", side_effect=answers):
                self.assertFalse(operator_review.edit_classification(self.device, self.config, self.ui))
            self.assertEqual(self.keys(), {"baseline", "read", "post"})
            self.assertFalse(self.config._classification_review)
        self.config.policy_data["reviewed_generic_parts"] = []
        self.assertFalse(operator_review.classification_review_available(self.device, self.config))
        self.assertFalse(operator_review.edit_classification(self.device, self.config, self.ui))

    def test_identity_part_session_destination_policy_and_geometry_changes_invalidate(self):
        self.accept()
        for label, change in (
                ("instance", {"diskseq": "NEW-INSTANCE"}),
                ("firmware", {"firmware": "NEW-FW"}),
                ("serial", {"serial": "OTHER-SERIAL"}),
                ("geometry", {"logical": 520}),
                ("native protection", {"protection": {"type": 2}})):
            with self.subTest(case=label):
                device = copy.deepcopy(self.device)
                for field, value in change.items():
                    setattr(device, field, value)
                self.assertIsNone(policy_rules.reviewed_generic_part(device, self.config))
                self.assertNotIn("prepare", self.keys(device))
        for label, change in (("part", {"part_number": "UNKNOWN-PART"}),
                ("order", {"order_ref": "ANOTHER-ORDER"}),
                ("session", {"_target_session_id": "ANOTHER-SESSION"}),
                ("policy", {"policy_digest": "b"*64}),
                ("destination", {"platform": "emc-vnx1"})):
            with self.subTest(case=label):
                config = copy.deepcopy(self.config)
                for field, value in change.items():
                    setattr(config, field, value)
                self.assertIsNone(policy_rules.reviewed_generic_part(self.device, config))
                self.assertNotIn("prepare", self.keys(config=config))

    def test_independent_hard_holds_and_site_restrictions_cannot_be_removed(self):
        self.accept()
        for change in ({"mounts": ["/fixture-mounted"]}, {"readonly": True},
                {"reasons": ["Synthetic active system storage observation"]}):
            device = copy.deepcopy(self.device)
            for field, value in change.items():
                setattr(device, field, value)
            self.assertNotIn("prepare", self.keys(device))
            self.assertNotIn("zero", self.keys(device))
        self.config.preserve_data = True
        self.assertNotIn("prepare", self.keys())
        self.config.preserve_data = False
        self.config.policy_data["rules"].append({"id": "fixture-restrict", "match": {},
            "effect": {"max_profile": "read"}, "reason": "Synthetic site restrict", "sources": ["project"]})
        self.config._classification_review = {}
        self.accept()
        self.assertNotIn("prepare", self.keys())
        self.assertNotIn("zero", self.keys())

    def test_schema_rejects_wildcard_incomplete_ambiguous_unreferenced_and_geometry_formats(self):
        for change in ("missing", "wildcard-list", "duplicate", "no-source", "bad-sector", "bool"):
            with self.subTest(change=change):
                doc = copy.deepcopy(self.config.policy_data)
                match = doc["reviewed_generic_parts"][0]["match"]
                if change == "missing":
                    match.pop("firmware")
                elif change == "wildcard-list":
                    match["model"] = ["*"]
                elif change == "duplicate":
                    doc["reviewed_generic_parts"].append(dict(doc["reviewed_generic_parts"][0], id="site-duplicate"))
                elif change == "no-source":
                    doc["reviewed_generic_parts"][0]["sources"] = ["project"]
                elif change == "bad-sector":
                    match["logical"] = 520
                else:
                    match["protection_type"] = True
                with self.assertRaises(runtime_errors.CheckError):
                    policy_rules.validate_policy_document(doc)

    def test_remove_review_restores_specialist_cap_and_invalidates_approval(self):
        self.accept()
        self.config.approved_plan_digest = "previous-plan"
        with mock.patch.object(self.ui, "question", return_value="yes"):
            self.assertTrue(operator_review.edit_classification(self.device, self.config, self.ui))
        self.assertEqual(self.keys(), {"baseline", "read", "post"})
        self.assertEqual(self.config.approved_plan_digest, "")
        self.assertFalse(self.config._classification_review)


if __name__ == "__main__":
    unittest.main()

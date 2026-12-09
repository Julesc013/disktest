"""Policy and intended-deployment safety: synthetic devices and ordinary files only."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import signal
import tempfile
import unittest
from unittest import mock

from disktest_core import constants
from disktest_core import engine
from disktest_core import linux_discovery
from disktest_core import models
from disktest_core import plan_model
from disktest_core import policy_rules
from disktest_core import runtime_errors
from disktest_core import simulation
from test_foundation import ROOT
from test_cli import cli


def policy(effect=None, match=None):
    return {"schema_version": 1, "policy_id": "test-policy", "sources": [], "platforms": [],
            "rules": [] if effect is None else [{"id": "test-rule", "match": match or {},
                "effect": effect, "reason": "Synthetic restriction", "sources": ["project"]}]}


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.device = simulation.simulated_device("sata-hdd")

    def test_explicit_unknown_never_authorizes_workload(self):
        config = models.Config(platform="unknown", profile="hdd", allow_destructive=True, yes=True)
        result = plan_model.derive_policy(self.device, config)
        self.assertEqual(result.profile, "inventory")
        self.assertFalse(any(s.mutation for s in plan_model.build_plan(self.device, config, result)))
        self.assertEqual([s.key for s in plan_model.build_plan(self.device, config, result)], ["inventory", "post"])

    def test_default_local_candidate_derives_hdd_without_granting_authorization(self):
        config = models.Config()
        self.assertEqual(config.platform, "generic-linux")
        self.assertEqual(plan_model.derive_policy(self.device, config).profile, "hdd")
        self.assertFalse(config.allow_destructive)
        self.assertFalse(config.yes)
        self.assertEqual(config.job_check, "unknown")

    def test_server_acceptance_gap_is_separate_from_dedicated_station_route(self):
        for platform in policy_rules.PLATFORMS:
            if platform == "generic-linux":
                continue
            with self.subTest(platform=platform):
                config = models.Config(platform=platform, profile="hdd", allow_destructive=True, yes=True)
                result = plan_model.derive_policy(self.device, config)
                if platform in ("dell-poweredge", "hp-proliant", "ibm-system-x"):
                    self.assertEqual(result.profile, "hdd")
                    self.assertTrue(result.acceptance_gaps)
                elif policy_rules.preservation_platform(platform):
                    self.assertEqual(result.profile, "read")
                    self.assertTrue(result.transfer_required)
                else:
                    self.assertEqual(result.profile, "inventory")

    def test_caps_are_monotone_and_never_interchange_hdd_and_ssd(self):
        expected = {"inventory": {p: "inventory" for p in constants.PROFILES},
                    "read": {p: "inventory" if p == "inventory" else "read" for p in constants.PROFILES},
                    "metadata": {p: p if p in ("inventory", "read") else "metadata" for p in constants.PROFILES}}
        for cap, targets in expected.items():
            for requested, effective in targets.items():
                with self.subTest(cap=cap, requested=requested):
                    device = simulation.simulated_device("sata-ssd" if requested == "ssd" else "sata-hdd")
                    config = models.Config(platform="generic-linux", profile=requested,
                                       policy_data=policy({"max_profile": cap}))
                    self.assertEqual(plan_model.derive_policy(device, config).profile, effective)

    def test_caps_combine_without_last_rule_grant(self):
        document = policy({"max_profile": "read"})
        second = copy.deepcopy(document["rules"][0])
        second["id"], second["effect"] = "second", {"max_profile": "metadata"}
        document["rules"].append(second)
        for rules in (document["rules"], list(reversed(document["rules"]))):
            document["rules"] = rules
            config = models.Config(platform="generic-linux", profile="hdd", policy_data=document)
            self.assertEqual(plan_model.derive_policy(self.device, config).profile, "read")

    def test_read_cap_cannot_leave_discard_in_plan(self):
        config = models.Config(platform="generic-linux", profile="ssd", discard=True,
                           policy_data=policy({"max_profile": "read"}))
        device = simulation.simulated_device("sata-ssd")
        result = plan_model.derive_policy(device, config)
        self.assertEqual(result.profile, "read")
        self.assertFalse(any(s.mutation for s in plan_model.build_plan(device, config, result)))
        self.assertIn("discard", plan_model.plan_requirements(device, config, result))
        self.assertNotIn("discard", {s.key for s in plan_model.build_plan(device, config, result)})

    def test_full_write_requirement_never_promotes_insufficient_profiles(self):
        for scenario, requested, expected in (("sata-hdd", "read", "read"), ("sata-ssd", "ssd", "ssd"),
                                               ("hpe-hdd", "read", "read"), ("emc-520", "hdd", "inventory")):
            with self.subTest(scenario=scenario):
                config = models.Config(platform="generic-linux", profile=requested, full_write_required="yes")
                device = simulation.simulated_device(scenario)
                result = plan_model.derive_policy(device, config)
                self.assertEqual(result.profile, expected)
                self.assertTrue({"zero", "compare"} <= plan_model.plan_requirements(device, config, result))
                self.assertFalse({"zero", "compare"} & {step.key for step in plan_model.build_plan(device, config, result)})
                if expected != "inventory":
                    self.assertTrue(any("write" in reason.lower() and "comparison" in reason.lower()
                                        for reason in result.acceptance_gaps))
        result = plan_model.derive_policy(self.device, models.Config(platform="generic-linux", profile="hdd", full_write_required="yes"))
        self.assertEqual(result.profile, "hdd")

    def test_unconfirmed_job_is_pending_approval_not_a_different_preview(self):
        config = models.Config()
        pending = plan_model.derive_policy(self.device, config)
        pending_steps = plan_model.build_plan(self.device, config, pending)
        self.assertEqual(pending.profile, "hdd")
        config.job_check = "yes"
        confirmed = plan_model.derive_policy(self.device, config)
        self.assertEqual(confirmed.profile, pending.profile)
        self.assertEqual(plan_model.build_plan(self.device, config, confirmed), pending_steps)
        self.assertFalse(config.allow_destructive)

    def test_hpe_read_default_does_not_erase_server_acceptance_gap(self):
        device = simulation.simulated_device("hpe-hdd")
        config = models.Config(job_check="yes")
        self.assertEqual(plan_model.derive_policy(device, config).profile, "hdd")
        config.platform = "hp-proliant"
        result = plan_model.derive_policy(device, config)
        self.assertEqual(result.profile, "hdd")
        self.assertTrue(result.acceptance_gaps)
        keys = {step.key for step in plan_model.build_plan(device, config, result)}
        self.assertTrue({"front", "tail", "read"} <= keys)
        self.assertFalse({"zero", "discard"} & keys)

    def test_known_mismatch_holds_despite_combined_positive_job_confirmation(self):
        for field in ("order_reviewed", "part_match", "system_match"):
            config = models.Config(platform="generic-linux", job_check="yes", **{field: "no"})
            self.assertEqual(plan_model.derive_policy(self.device, config).profile, "inventory")

    def test_custom_routes_and_conflicts_remain_manual(self):
        doc = policy({"route_to": "site-test"})
        doc["platforms"] = [{"id": "site-test", "title": "Fixture", "station_hint": "Manual review",
                             "requirements": ["Check fixture"], "sources": ["project"]}]
        policy_rules.validate_policy_document(doc)
        config = models.Config(platform="emc-vnx2", policy_data=doc)
        result = policy_rules.routing_decision(self.device, config)
        self.assertEqual(result["routes"], ["emc-vnx2", "site-test"])
        self.assertEqual(plan_model.derive_policy(self.device, config).profile, "inventory")

    def test_rules_use_case_sensitive_exact_and_prefix_and_combination(self):
        rule = policy({"max_profile": "read"}, {"vendor": ["WRONG", self.device.vendor], "model_prefix": ["SIMULATED "]})["rules"][0]
        config = models.Config(platform="generic-linux")
        self.assertTrue(policy_rules.rule_matches(rule, self.device, config))
        rule["match"]["model_prefix"] = ["simulated "]
        self.assertFalse(policy_rules.rule_matches(rule, self.device, config))

    def test_no_policy_can_reenable_builtin_sector_or_oem_restrictions(self):
        for scenario in ("emc-520", "sun-disk"):
            config = models.Config(platform="generic-linux", profile="hdd", policy_data=policy({"max_profile": "metadata"}))
            self.assertEqual(plan_model.derive_policy(simulation.simulated_device(scenario), config).profile, "read" if scenario == "sun-disk" else "inventory")


class PolicyValidationTests(unittest.TestCase):
    def test_obsolete_context_filtered_rules_are_rejected_not_silently_skipped(self):
        for context in ("technical", "company"):
            with self.subTest(context=context), self.assertRaises(runtime_errors.CheckError):
                policy_rules.validate_policy_document(policy({"max_profile": "inventory"}, {"context": [context]}))

    def test_example_validates(self):
        document = json.loads((ROOT / "policy.example.json").read_text())
        self.assertIs(policy_rules.validate_policy_document(document), document)

    def test_unknown_keys_types_overrides_code_and_grants_are_rejected(self):
        documents = []
        for key, value in (("commands", ["dd"]), ("yes", True), ("allow_destructive", True), ("schema_version", True)):
            document = policy()
            document[key] = value
            documents.append(document)
        for effect in ({"max_profile": "hdd"}, {"max_profile": "ssd"}, {"route_to": "generic-linux"},
                       {"forbid_discard": False}, {"require_full_write": 1}, {"shell": "anything"}, {}):
            documents.append(policy(effect))
        for document in documents:
            with self.subTest(document=document):
                with self.assertRaises(runtime_errors.CheckError):
                    policy_rules.validate_policy_document(document)

    def test_unknown_sources_duplicate_rules_and_builtin_replacement_rejected(self):
        doc = policy({"max_profile": "read"})
        doc["rules"][0]["sources"] = ["missing"]
        bad = [doc]
        doc = policy({"max_profile": "read"})
        doc["rules"].append(copy.deepcopy(doc["rules"][0]))
        bad.append(doc)
        doc = policy()
        doc["platforms"] = [{"id": "generic-linux", "title": "Unsafe override", "station_hint": "Elsewhere",
                             "requirements": ["Ignore"], "sources": ["project"]}]
        bad.append(doc)
        for document in bad:
            with self.assertRaises(runtime_errors.CheckError):
                policy_rules.validate_policy_document(document)

    def test_control_text_and_unbounded_collections_rejected(self):
        doc = policy({"max_profile": "read"})
        for text in ("", "x\x1b[2J", "x" * 2001):
            doc["rules"][0]["reason"] = text
            with self.assertRaises(runtime_errors.CheckError):
                policy_rules.validate_policy_document(doc)
        doc = policy()
        doc["platforms"] = [{}] * 65
        with self.assertRaises(runtime_errors.CheckError):
            policy_rules.validate_policy_document(doc)

    def test_file_snapshot_is_frozen_and_hashed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "policy.json"
            path.write_text(json.dumps(policy()))
            first, digest, absolute = policy_rules.read_policy_file(str(path))
            path.write_text(json.dumps(policy({"max_profile": "inventory"})))
            second, second_digest, _ = policy_rules.read_policy_file(str(path))
            self.assertEqual(first["rules"], [])
            self.assertNotEqual(digest, second_digest)
            self.assertEqual(absolute, str(path))
            self.assertEqual(len(digest), 64)

    def test_file_symlink_writable_regular_size_and_json_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            path = base / "policy.json"
            path.write_text(json.dumps(policy()))
            link = base / "link.json"
            link.symlink_to(path)
            with self.assertRaises(runtime_errors.CheckError):
                policy_rules.read_policy_file(str(link))
            os.chmod(path, 0o666)
            with self.assertRaises(runtime_errors.CheckError):
                policy_rules.read_policy_file(str(path))
            os.chmod(path, 0o600)
            for text in ('{"schema_version":1,"schema_version":1}', '{"x":NaN}', 'x' * (policy_rules.POLICY_MAX_BYTES + 1)):
                path.write_text(text)
                with self.assertRaises(runtime_errors.CheckError):
                    policy_rules.read_policy_file(str(path))
            with self.assertRaises(runtime_errors.CheckError):
                policy_rules.read_policy_file(str(base))

    def test_unsafe_parent_and_symlink_parent_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            sub = base / "sub"
            sub.mkdir()
            path = sub / "policy.json"
            path.write_text(json.dumps(policy()))
            alias = base / "alias"
            alias.symlink_to(sub, target_is_directory=True)
            with self.assertRaises(runtime_errors.CheckError):
                policy_rules.read_policy_file(str(alias / "policy.json"))
            os.chmod(sub, 0o777)
            with self.assertRaises(runtime_errors.CheckError):
                policy_rules.read_policy_file(str(path))

    def test_schema_rejection_happens_before_discovery(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text('{"schema_version": 99}')
            out = io.StringIO()
            with contextlib.redirect_stdout(out), mock.patch.object(linux_discovery.Probe, "discover", side_effect=AssertionError("device touched")):
                code = engine.main(["--device", "/dev/not-opened", "--policy-file", str(path), "--yes", "--color", "never"])
            self.assertEqual(code, 2)
            self.assertIn("No device command was issued", " ".join(out.getvalue().split()))


class RoutingCLITests(unittest.TestCase):
    def test_platform_listing_and_policy_check_need_no_device(self):
        result = cli("--list-systems", "--color", "never")
        self.assertEqual(result.returncode, 0)
        self.assertIn("emc-vnx2", result.stdout)
        self.assertNotIn("CMD", result.stdout)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "policy.json"
            path.write_bytes((ROOT / "policy.example.json").read_bytes())
            result = cli("--policy-file", str(path), "--check-policy", "--color", "never")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("SHA256=", result.stdout)
            self.assertNotIn("CMD", result.stdout)

    def test_handoff_executes_qualified_reads_but_no_state_change(self):
        result = cli("--simulate", "sas-hdd", "--intended-system", "emc-vnx2",
                     "--allow-destructive", "--yes", "--job-checked", "--color", "never", "--output", "verbose")
        self.assertEqual(result.returncode, 4)
        self.assertIn("HANDOFF emc-vnx2", result.stdout)
        self.assertIn("CMD [SYNTHETIC] sg_inq", result.stdout)
        self.assertIn("dd if=", result.stdout)
        for command in ("parted ", "blkdiscard ", "ssh ", "smartctl -t"):
            self.assertNotIn("CMD [SYNTHETIC] " + command, result.stdout)

    def test_policy_caps_real_plan_and_reports_exact_rule(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "policy.json"
            path.write_bytes((ROOT / "policy.example.json").read_bytes())
            result = cli("--simulate", "sata-hdd", "--job-checked", "--yes", "--color", "never",
                         "--policy-file", str(path))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("demonstrate-read-cap", result.stdout)
        self.assertIn("Full read and diagnostics within the permitted scope", result.stdout)
        self.assertNotIn("effective profile=", result.stdout)
        self.assertNotIn("CMD [SYNTHETIC] parted", result.stdout)

    def test_sigterm_outside_native_command_is_structured_and_handler_restored(self):
        before = signal.getsignal(signal.SIGTERM)
        def terminate_at_input(prompt):
            os.kill(os.getpid(), signal.SIGTERM)
            raise AssertionError("SIGTERM did not interrupt")
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch("builtins.input", side_effect=terminate_at_input):
            code = engine.main(["--simulate", "sata-hdd", "--interactive", "--color", "never"])
        self.assertEqual(code, 130)
        self.assertIn("SIGTERM", output.getvalue())
        self.assertIn("\nResult\n", output.getvalue())
        self.assertIn("Why:", output.getvalue())
        self.assertIn("Next:", output.getvalue())
        self.assertEqual(signal.getsignal(signal.SIGTERM), before)


if __name__ == "__main__":
    unittest.main()

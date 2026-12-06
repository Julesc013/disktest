"""Regression cases for the 2026-11-30 workshop discovery transcript.

Model strings reproduce the supplied Seagate/Micron cases.  All serials, WWNs,
paths, capacity and kernel state are fabricated; LinuxFixture intercepts every
device/proc/sys access and every native command.  No physical disk is opened.
"""
import copy
import io
import unittest
from unittest import mock

from disktest_core import models
from disktest_core import operator_review
from disktest_core import plan_model
from disktest_core import policy_rules
from disktest_core import runtime_errors
from disktest_core import terminal_ui

from test_probe import LinuxFixture


SEAGATE_MODEL = "ST16000NM002J-2TW133"
MICRON_MODEL = "Micron_5200_MTFDDAK3T8TDC_SED"


def ata_translation(fixture, model=SEAGATE_MODEL, solid_state=False):
    fixture.nodes[0].update(model=model[:16], serial="SYNTHETIC-051-A", tran="sas",
                            vendor="ATA", rota=not solid_state)
    fixture.smart.update(model_name=model, serial_number="SYNTHETIC-051-A", vendor="ATA",
                         rotation_rate=0 if solid_state else 7200)
    fixture.smart["device"] = {"protocol": "ATA", "type": "sat"}


def telemetry_wwn(fixture, unique=1):
    fixture.smart["wwn"] = {"naa": 5, "oui": 0, "id": unique}


class TranslatedModelIdentityTests(unittest.TestCase):
    def assert_held(self, device, text=None):
        self.assertEqual(plan_model.derive_policy(device, models.Config()).profile, "inventory", device)
        if text:
            self.assertTrue(any(text.lower() in item.lower() for item in device.reasons), device.reasons)

    def test_transcript_model_prefixes_have_full_identity_and_visible_explanation(self):
        for model, solid_state, profile in ((SEAGATE_MODEL, False, "hdd"),
                                            (MICRON_MODEL, True, "ssd")):
            with self.subTest(model=model), LinuxFixture() as fixture:
                ata_translation(fixture, model, solid_state)
                device = fixture.probe.discover("sdz")
                self.assertEqual(device.reasons, [])
                self.assertEqual(device.model, model)
                self.assertEqual(device.protocol, "ata")
                self.assertEqual(device.transport, "sas")
                self.assertEqual(plan_model.derive_policy(device, models.Config()).profile, profile)
                notes = getattr(device, "identity_notes", [])
                self.assertTrue(notes, "The harmless difference must be explained, not silently ignored")
                output = io.StringIO()
                operator_review.print_device_card(device, terminal_ui.UI("never", output))
                self.assertIn(model[:16], output.getvalue())
                normalized = " ".join(output.getvalue().split())
                self.assertTrue(any(" ".join(note.split()) in normalized for note in notes), output.getvalue())
                fixture.probe.revalidate(device)

    def test_micron_512_logical_8192_physical_is_eligible(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture, MICRON_MODEL, solid_state=True)
            fixture.nodes[0]["phy-sec"] = 8192
            fixture.smart["physical_block_size"] = 8192
            fixture.write(fixture.base / "queue/physical_block_size", "8192")
            device = fixture.probe.discover("sdz")
            self.assertEqual(device.reasons, [])
            self.assertEqual((device.logical, device.physical), (512, 8192))
            self.assertEqual(plan_model.derive_policy(device, models.Config()).profile, "ssd")

    def test_520_logical_sectors_remain_inventory_only(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture)
            fixture.nodes[0]["log-sec"] = 520
            fixture.smart["logical_block_size"] = 520
            fixture.write(fixture.base / "queue/logical_block_size", "520")
            device = fixture.probe.discover("sdz")
            self.assert_held(device)
            self.assertTrue(any("sector" in item.lower() or "alignment" in item.lower() or "logical data length" in item.lower()
                                for item in plan_model.derive_policy(device, models.Config()).reasons))

    def test_full_model_still_enforces_restricted_oem_suffixes(self):
        for suffix, expected in ((" EMC", "read"), (" SUN", "read"), (" HPE", "hdd")):
            with self.subTest(suffix=suffix), LinuxFixture() as fixture:
                ata_translation(fixture, "ABCDEFGHIJKLMNOP" + suffix)
                device = fixture.probe.discover("sdz")
                self.assertEqual(device.model, "ABCDEFGHIJKLMNOP" + suffix)
                policy = plan_model.derive_policy(device, models.Config())
                self.assertEqual(policy.profile, expected)
                if expected == "read":
                    self.assertEqual(set(policy.allowed_operations), {"baseline", "read", "post"})
                    self.assertTrue(policy.transfer_required)

    def test_custom_restrictions_match_retained_kernel_model_as_well_as_full_model(self):
        for field, value in (("model", SEAGATE_MODEL[:16]), ("model_prefix", SEAGATE_MODEL[:16]),
                             ("model", SEAGATE_MODEL)):
            with self.subTest(field=field, value=value), LinuxFixture() as fixture:
                ata_translation(fixture)
                device = fixture.probe.discover("sdz")
                document = {
                    "schema_version": 1, "policy_id": "synthetic-identity-rule",
                    "sources": [], "platforms": [],
                    "rules": [{"id": "retain-kernel-restriction", "match": {field: [value]},
                               "effect": {"max_profile": "inventory"},
                               "reason": "Synthetic restricted model observation", "sources": ["project"]}],
                }
                config = models.Config(policy_data=policy_rules.validate_policy_document(document))
                policy = plan_model.derive_policy(device, config)
                self.assertEqual(policy.profile, "inventory")
                self.assertIn("retain-kernel-restriction",
                              [rule["id"] for rule in policy_rules.routing_decision(device, config)["matches"]])

    def test_arbitrary_model_prefixes_are_not_identity_evidence(self):
        pairs = ((SEAGATE_MODEL[:15], SEAGATE_MODEL),
                 (SEAGATE_MODEL[:17], SEAGATE_MODEL),
                 ("ST16000NM002J-2X", SEAGATE_MODEL),
                 (SEAGATE_MODEL[:16].lower(), SEAGATE_MODEL),
                 ("OTHER-MODEL-12345", SEAGATE_MODEL),
                 ("ABCDEFGHIJKLMNO\x1b", "ABCDEFGHIJKLMNO\x1bMORE"),
                 ("ABCDEFGHIJKLMNOé", "ABCDEFGHIJKLMNOéMORE"))
        for kernel, reported in pairs:
            with self.subTest(kernel=repr(kernel)), LinuxFixture() as fixture:
                ata_translation(fixture, reported)
                fixture.nodes[0]["model"] = kernel
                device = fixture.probe.discover("sdz")
                self.assert_held(device, "model disagree")

    def test_scsi_prefix_is_not_assumed_to_be_an_ata_translation(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture)
            fixture.smart["device"] = {"protocol": "SCSI", "type": "scsi"}
            device = fixture.probe.discover("sdz")
            self.assert_held(device, "model disagree")

    def test_matching_serial_is_independent_of_model_prefix(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture)
            fixture.nodes[0]["wwn"] = ""
            device = fixture.probe.discover("sdz")
            self.assertEqual(device.reasons, [])
            self.assertEqual(plan_model.derive_policy(device, models.Config()).profile, "hdd")

    def test_equal_wwn_can_corroborate_when_serial_not_reported(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture)
            fixture.nodes[0]["serial"] = ""
            fixture.smart.pop("serial_number")
            telemetry_wwn(fixture)
            device = fixture.probe.discover("sdz")
            self.assertEqual(device.reasons, [])
            self.assertEqual(plan_model.derive_policy(device, models.Config()).profile, "hdd")

    def test_wwn_hex_case_and_prefix_are_representation_only(self):
        for observed in ("500000000000000a", "0x500000000000000A", "0X500000000000000A"):
            with self.subTest(observed=observed), LinuxFixture() as fixture:
                ata_translation(fixture)
                fixture.nodes[0]["wwn"] = observed
                telemetry_wwn(fixture, unique=10)
                device = fixture.probe.discover("sdz")
                self.assertEqual(device.reasons, [])
                self.assertEqual(device.wwn, observed)
                self.assertEqual(device.lock_key(), "physical:" + observed,
                                 "Valid source spelling must retain the predecessor lock anchor")

    def test_one_sided_serial_and_wwn_are_not_independent_corroboration(self):
        for side in ("neither", "kernel-only", "smart-only"):
            with self.subTest(side=side), LinuxFixture() as fixture:
                ata_translation(fixture)
                fixture.nodes[0]["serial"] = "SYNTHETIC-051-A" if side == "kernel-only" else ""
                fixture.smart["serial_number"] = "SYNTHETIC-051-A" if side == "smart-only" else ""
                # The kernel has a WWN, but the device query did not report one.
                device = fixture.probe.discover("sdz")
                self.assert_held(device, "model disagree")

    def test_serial_conflict_stays_held_even_with_equal_wwn_and_operator_expectation(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture)
            telemetry_wwn(fixture)
            fixture.smart["serial_number"] = "SYNTHETIC-REPLACEMENT"
            device = fixture.probe.discover("sdz")
            self.assert_held(device, "serial disagree")
            config = models.Config(expect_serial="SYNTHETIC-REPLACEMENT", expect_model=SEAGATE_MODEL,
                               allow_destructive=True, yes=True, job_check="yes")
            self.assertEqual(plan_model.derive_policy(device, config).profile, "inventory")

    def test_wwn_conflict_stays_held_even_with_matching_serial(self):
        for model in (SEAGATE_MODEL, "Model A"):
            with self.subTest(model=model), LinuxFixture() as fixture:
                ata_translation(fixture, model)
                telemetry_wwn(fixture, unique=2)
                device = fixture.probe.discover("sdz")
                self.assert_held(device, "wwn")

    def test_two_reported_wwn_fields_cannot_hide_a_contradiction(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture)
            telemetry_wwn(fixture, unique=2)
            # The preferred unit-ID field agrees with the kernel; the other
            # reported ID contradicts it and must not disappear by precedence.
            fixture.smart["logical_unit_id"] = "0x5000000000000001"
            device = fixture.probe.discover("sdz")
            self.assert_held(device, "wwn")

    def test_equal_reported_wwn_fields_and_empty_optional_fields_remain_usable(self):
        for unit in (None, "", " ", "0x0000000000000000", "0x5000000000000001"):
            with self.subTest(unit=unit), LinuxFixture() as fixture:
                ata_translation(fixture)
                telemetry_wwn(fixture)
                fixture.smart["logical_unit_id"] = unit
                device = fixture.probe.discover("sdz")
                self.assertEqual(device.reasons, [])

    def test_empty_or_zero_optional_wwn_is_unknown_not_a_serial_conflict(self):
        unknown_wwns = (None, "", {}, {"naa": 0, "oui": 0, "id": 0})
        for kernel in ("", "0x0000000000000000", "00000000000000000000000000000000"):
            for reported in unknown_wwns:
                with self.subTest(kernel=kernel, reported=reported), LinuxFixture() as fixture:
                    ata_translation(fixture)
                    fixture.nodes[0]["wwn"] = kernel
                    fixture.smart["wwn"] = reported
                    device = fixture.probe.discover("sdz")
                    self.assertEqual(device.reasons, [])
                    self.assertEqual(plan_model.derive_policy(device, models.Config()).profile, "hdd")
                    self.assertNotIn("0000000000000000", device.unique_id())

    def test_unknown_wwn_never_substitutes_for_missing_physical_identity(self):
        with LinuxFixture() as fixture:
            fixture.nodes[0].update(serial="", wwn="0x0000000000000000")
            fixture.smart.pop("serial_number")
            fixture.smart["wwn"] = {"naa": 0, "oui": 0, "id": 0}
            device = fixture.probe.discover("sdz")
            self.assert_held(device)
            self.assertFalse(device.unique_id())

    def test_partial_or_malformed_nonempty_wwn_is_not_treated_as_unreported(self):
        malformed = ({"naa": 5}, {"naa": 5, "oui": 0, "id": None},
                     {"naa": True, "oui": 0, "id": 1},
                     {"naa": 5, "oui": 0, "id": 2 ** 36},
                     {"naa": 16, "oui": 0, "id": 1}, "not-a-wwn")
        for reported in malformed:
            with self.subTest(reported=reported), LinuxFixture() as fixture:
                ata_translation(fixture)
                fixture.smart["wwn"] = reported
                device = fixture.probe.discover("sdz")
                self.assert_held(device, "wwn")

    def test_malformed_wwn_does_not_corroborate_prefix(self):
        for bad in ("prefix-5000000000000001", "50:00:00:00:00:00:00:01", "0x5000000000000001suffix"):
            with self.subTest(bad=bad), LinuxFixture() as fixture:
                ata_translation(fixture)
                fixture.nodes[0].update(serial="", wwn=bad)
                fixture.smart.pop("serial_number")
                telemetry_wwn(fixture)
                device = fixture.probe.discover("sdz")
                self.assert_held(device)

    def test_model_format_allowance_never_clears_conflicting_geometry(self):
        for field, value in (("logical_block_size", 4096), ("physical_block_size", 8192),
                             ("capacity", 67109376)):
            with self.subTest(field=field), LinuxFixture() as fixture:
                ata_translation(fixture)
                if field == "capacity":
                    fixture.smart["user_capacity"]["bytes"] = value
                else:
                    fixture.smart[field] = value
                device = fixture.probe.discover("sdz")
                self.assert_held(device)

    def test_translated_model_target_instance_changes_still_invalidate_binding(self):
        for change in ("diskseq", "serial", "wwn", "full-model-suffix"):
            with self.subTest(change=change), LinuxFixture() as fixture:
                ata_translation(fixture)
                telemetry_wwn(fixture)
                first = fixture.probe.discover("sdz")
                self.assertEqual(first.reasons, [])
                if change == "diskseq":
                    fixture.write(fixture.base / "diskseq", "8")
                elif change == "serial":
                    fixture.nodes[0]["serial"] = fixture.smart["serial_number"] = "NEW-SYNTHETIC-SERIAL"
                elif change == "wwn":
                    fixture.nodes[0]["wwn"] = "0x5000000000000002"
                    telemetry_wwn(fixture, unique=2)
                else:
                    fixture.smart["model_name"] = SEAGATE_MODEL + "-DIFFERENT"
                with self.assertRaises(runtime_errors.CheckError):
                    fixture.probe.revalidate(first)

    def test_other_truncated_model_path_with_same_serial_cannot_evade_alias_gate(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture)
            fixture.nodes[0]["wwn"] = ""
            alternate = copy.deepcopy(fixture.nodes[0])
            alternate.update(name="/dev/sdy", kname="/dev/sdy", **{"maj:min": "240:16"})
            fixture.nodes.append(alternate)
            device = fixture.probe.discover("sdz")
            self.assertIn("/dev/sdy", device.aliases)
            self.assert_held(device)

    def test_wwn_formatting_cannot_split_equivalent_aliases(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture)
            alternate = copy.deepcopy(fixture.nodes[0])
            alternate.update(name="/dev/sdy", kname="/dev/sdy", serial="", model="unreported",
                             **{"maj:min": "240:16", "wwn": "5000000000000001"})
            fixture.nodes.append(alternate)
            device = fixture.probe.discover("sdz")
            self.assertIn("/dev/sdy", device.aliases)
            self.assert_held(device)

    def test_existing_mount_and_swap_holds_survive_identity_reconciliation(self):
        for conflict in ("mount", "swap"):
            with self.subTest(conflict=conflict), LinuxFixture() as fixture:
                ata_translation(fixture)
                fixture.add_partition(mounted=conflict == "mount")
                if conflict == "swap":
                    fixture.write(fixture.root / "proc/swaps",
                                  "Filename Type Size Used Priority\n/dev/sdz1 partition 1024 0 -2\n")
                device = fixture.probe.discover("sdz")
                self.assert_held(device)


class YesNoAliasTests(unittest.TestCase):
    def test_short_yes_no_answers_are_accepted_for_named_choices(self):
        for answer, expected in (("y", "yes"), ("Y", "yes"), ("n", "no"), ("N", "no")):
            for choices in (("yes", "no"), ("yes", "no", "unsure"), ("yes", "no", "commands", "settings")):
                with self.subTest(answer=answer, choices=choices):
                    ui = terminal_ui.UI("never", io.StringIO())
                    with mock.patch("builtins.input", side_effect=[answer]) as prompt:
                        self.assertEqual(ui.question("Continue", "no", choices), expected)
                    self.assertEqual(prompt.call_count, 1)

    def test_y_n_remain_literal_free_text(self):
        for answer in ("y", "Y", "n", "N"):
            with self.subTest(answer=answer):
                ui = terminal_ui.UI("never", io.StringIO())
                with mock.patch("builtins.input", return_value=answer):
                    self.assertEqual(ui.question("Serial or brand"), answer)

    def test_yes_alias_is_not_invented_for_choices_without_yes(self):
        ui = terminal_ui.UI("never", io.StringIO())
        with mock.patch("builtins.input", side_effect=["y", "stop"]) as prompt:
            self.assertEqual(ui.question("Continue", "stop", ("continue", "stop")), "stop")
        self.assertEqual(prompt.call_count, 2)

    def test_no_alias_is_not_invented_when_no_is_not_available(self):
        ui = terminal_ui.UI("never", io.StringIO())
        with mock.patch("builtins.input", side_effect=["n", "unsure"]) as prompt:
            self.assertEqual(ui.question("Choose", "unsure", ("yes", "unsure")), "unsure")
        self.assertEqual(prompt.call_count, 2)

    def test_alias_does_not_accept_extended_words_or_change_defaults(self):
        ui = terminal_ui.UI("never", io.StringIO())
        with mock.patch("builtins.input", side_effect=["yesterday", ""]):
            self.assertEqual(ui.question("Proceed", "no", ("yes", "no")), "no")


if __name__ == "__main__":
    unittest.main()

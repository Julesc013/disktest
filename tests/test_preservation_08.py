"""Configuration preservation and native command contracts; no physical devices."""
import copy
import io
import unittest
from unittest import mock
import subprocess
from disktest_core import scenario_catalog
from disktest_core import command_builders
from disktest_core import command_contracts
from disktest_core import command_runner
from disktest_core import constants
from disktest_core import disk_health
from disktest_core import models
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import security
from disktest_core import simulation
from disktest_core import terminal_ui

from test_field_06 import capture


class CommandPreservationTests(unittest.TestCase):
    def assert_rejected(self, argv):
        with self.assertRaisesRegex(runtime_errors.CheckError, "[Cc]ontract"):
            command_contracts.validate_command_contract(argv)

    def test_format_security_and_controller_commands_never_reach_spawn(self):
        commands = [
            ["sg_format", "--format", "--size=512", "/dev/FAKE"],
            ["sg_format", "--resize", "--count=10", "/dev/FAKE"],
            ["sg_sanitize", "--crypto", "/dev/FAKE"],
            ["sg_raw", "/dev/FAKE", "04", "00", "00", "00", "00", "00"],
            ["sg_unmap", "--lba=0", "--num=512", "/dev/FAKE"],
            ["sg_wr_mode", "--in=state.bin", "/dev/FAKE"],
            ["sg_reset", "--device", "/dev/FAKE"],
            ["nvme", "format", "/dev/nvme77n1", "--ses=0"],
            ["nvme", "sanitize", "/dev/nvme77", "--sanact=4"],
            ["nvme", "security-send", "/dev/nvme77", "--secp=1"],
            ["nvme", "delete-ns", "/dev/nvme77", "-n", "1"],
            ["nvme", "create-ns", "/dev/nvme77"],
            ["nvme", "set-feature", "/dev/nvme77", "-f", "6", "-v", "1"],
            ["nvme", "admin-passthru", "/dev/nvme77", "--opcode=0x80"],
            ["nvme", "dsm", "/dev/nvme77n1", "--ad"],
            ["nvme", "reset", "/dev/nvme77"],
            ["hdparm", "--security-unlock", "password", "/dev/FAKE"],
            ["hdparm", "--security-erase", "password", "/dev/FAKE"],
            ["hdparm", "--security-set-pass=p", "/dev/FAKE"],
            ["hdparm", "--dco-restore", "/dev/FAKE"],
            ["hdparm", "-Np100", "/dev/FAKE"],
            ["hdparm", "-W0", "/dev/FAKE"],
            ["smartctl", "--set=security-freeze", "/dev/FAKE"],
            ["smartctl", "-s", "security-freeze", "/dev/FAKE"],
            ["smartctl", "-s", "on", "/dev/FAKE"],
            ["smartctl", "-t", "select,0-max", "/dev/FAKE"],
            ["smartctl", "-X", "/dev/FAKE"],
            ["sedutil-cli", "--yesIreallywanttoERASEALLmydatausingthePSID", "secret", "/dev/FAKE"],
            ["cryptsetup", "luksFormat", "/dev/FAKE"],
            ["blkzone", "reset", "/dev/FAKE"],
        ]
        runner = command_runner.Runner(terminal_ui.UI("never", io.StringIO()))
        with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("spawn attempted")) as spawn:
            for argv in commands:
                for prefix in ("", "/usr/sbin/"):
                    with self.subTest(argv=argv, prefix=prefix):
                        candidate = [prefix + argv[0]] + argv[1:]
                        self.assert_rejected(candidate)
                        with self.assertRaises(runtime_errors.CheckError):
                            runner.run(candidate)
            spawn.assert_not_called()
        self.assertEqual(runner.history, [])

    def test_version_flag_does_not_hide_forbidden_options(self):
        for argv in (["nvme", "--version", "format", "/dev/FAKE"],
                     ["sg_format", "--version", "--format", "/dev/FAKE"],
                     ["smartctl", "-V", "-s", "on", "/dev/FAKE"],
                     ["hdparm", "-V", "--security-erase=p", "/dev/FAKE"]):
            self.assert_rejected(argv)
        for program in ("nvme", "sg_format", "smartctl", "hdparm", "fio", "mkfs.ext4"):
            command_contracts.validate_command_contract([program, "--version"])

    def test_all_undeclared_scsi_utilities_are_closed_by_default(self):
        for name in ("sg_write_verify", "sg_write_and_verify", "sg_write_rare", "sg_reassign", "sg_persist", "sg_stpg", "sg_zone"):
            self.assert_rejected([name, "/dev/FAKE"])
        command_contracts.validate_command_contract(["nvme", "version"])
        self.assert_rejected(["nvme", "version", "format", "/dev/FAKE"])

    def test_zpool_status_query_has_no_script_or_mutating_alternative(self):
        command_contracts.validate_command_contract(["zpool", "status", "-P", "-L"])
        for args in (["status", "-P", "-L", "-c", "script"], ["import", "pool"], ["clear", "pool"],
                     ["labelclear", "/dev/FAKE"], ["destroy", "pool"]):
            self.assert_rejected(["zpool"] + args)

    def test_missing_nodiscard_or_added_force_is_rejected(self):
        for argv in (["mkfs.ext4", "/dev/FAKE"], ["mkfs.ext4", "-F", "/dev/FAKE"],
                     ["mke2fs", "-t", "ext4", "-E", "discard", "/dev/FAKE"],
                     ["e2fsck", "-y", "/dev/FAKE"], ["blockdev", "--setrw", "/dev/FAKE"]):
            self.assert_rejected(argv)
        command_contracts.validate_command_contract(command_builders.mkfs_command("/SCRATCH"))
        command_contracts.validate_command_contract(command_builders.mkfs_command("/SCRATCH", models.Config(command_backends={"mkfs": "mke2fs"})))
        command_contracts.validate_command_contract(command_builders.fsck_command("/SCRATCH"))

    def test_discard_never_adds_secure_force_or_zeroout(self):
        device = simulation.simulated_device("nvme-4kn")
        argv = command_builders.discard_command("/BOUND", device)
        command_contracts.validate_command_contract(argv)
        for flag in ("--force", "-f", "--secure", "-s", "--zeroout", "-z", "--step=512"):
            self.assert_rejected(argv[:-1] + [flag, argv[-1]])
        self.assert_rejected(["blkdiscard", "/BOUND"])

    def test_discard_validates_exact_granularity_without_rounding(self):
        device = simulation.simulated_device("sata-ssd")
        device.size += 512
        device.block_geometry["size"] = device.size
        device.block_geometry["discard_granularity"] = 4096
        with self.assertRaisesRegex(runtime_errors.CheckError, "rounding"):
            command_builders.discard_command("/BOUND", device)
        device.block_geometry["discard_granularity"] = 512
        device.block_geometry["discard_alignment"] = 512
        with self.assertRaisesRegex(runtime_errors.CheckError, "alignment"):
            command_builders.discard_command("/BOUND", device)
        for malformed in (True, -1, "4096", 2 ** 64):
            device.block_geometry["discard_alignment"] = malformed
            with self.assertRaises(runtime_errors.CheckError):
                command_builders.discard_command("/BOUND", device)

    def test_fio_external_commands_jobfiles_and_extra_files_are_rejected(self):
        device = simulation.simulated_device("sata-ssd")
        argv = command_builders.fio_commands(device, "/BOUND", 0, constants.MIB, "read")[0][0]
        command_contracts.validate_command_contract(argv)
        for extra in ("--exec_prerun=sg_format /dev/FAKE", "--exec_postrun=true", "--output=/tmp/extra", "--write_iolog=/tmp/log", "--aux-path=/tmp", "job.fio"):
            self.assert_rejected(argv + [extra])
        for option in ("--ioengine=external:/tmp/plugin", "--rw=trim", "--rw=randrw"):
            key = option.split("=")[0]
            self.assert_rejected([item for item in argv if not item.startswith(key + "=")] + [option])

    def test_dd_no_unbounded_or_error_masked_write(self):
        device = simulation.simulated_device("sata-hdd")
        argv = command_builders.zero_command("/BOUND", device.size, device)
        command_contracts.validate_command_contract(argv)
        for bad in ([item for item in argv if not item.startswith("count=")], argv + ["of=/SECOND"],
                    [item.replace("conv=fdatasync,nocreat", "conv=noerror,fdatasync,nocreat") for item in argv],
                    [item.replace("if=/dev/zero", "if=/dev/random") for item in argv]):
            self.assert_rejected(bad)

    def test_all_builtin_command_plans_fit_the_same_contract(self):
        for scenario in scenario_catalog.SCENARIOS:
            dev = simulation.simulated_device(scenario)
            config = models.Config(allow_destructive=True, job_check="yes", self_test="both")
            policy = plan_model.derive_policy(dev, config)
            for stage in plan_model.command_plan(dev, config, policy):
                for row in stage.rows:
                    if row.argv:
                        with self.subTest(scenario=scenario, argv=row.argv):
                            command_contracts.validate_command_contract(row.argv)


class SecurityPreservationTests(unittest.TestCase):
    def test_captured_ata_security_is_preserved_as_observation(self):
        for name in ("ata_hdd_a", "ata_hdd_b", "ata_ssd_a", "ata_ssd_b"):
            obj = capture(name)
            before = copy.deepcopy(obj)
            info = security.security_observation(obj)
            self.assertTrue(info["reported"])
            self.assertTrue(info["supported"])
            self.assertIs(info["enabled"], False)
            self.assertIs(info["locked"], False)
            self.assertIs(info["frozen"], False)
            self.assertFalse(info["issues"])
            self.assertEqual(obj, before)
            self.assertEqual(security.compare_security(info, obj), info)

    def test_sed_model_or_unsupported_reporting_does_not_invent_a_lock(self):
        for obj in ({}, {"model_name": "Micron_5200_MTFDDAK3T8TDC_SED"}, {"nvme_optional_admin_commands": {"security": True}}):
            info = security.security_observation(obj)
            self.assertIsNone(info["locked"])
            self.assertFalse(info["reported"])
            self.assertEqual(security.security_fingerprint(info), ())
            self.assertIn("unreported", " ".join(security.security_lines(info)))

    def test_locked_enabled_and_frozen_states_remain_distinct(self):
        for state, enabled, locked, frozen in ((1, False, False, False), (3, True, False, False),
                                               (7, True, True, False), (11, True, False, True), (15, True, True, True)):
            info = security.security_observation({"ata_security": {"state": state}})
            self.assertEqual((info["enabled"], info["locked"], info["frozen"]), (enabled, locked, frozen))
            self.assertEqual(info["issues"], [])

    def test_malformed_and_conflicting_security_is_not_normalized_to_safe(self):
        for source in (None, [], "disabled", {"state": True}, {"state": "33"}, {"state": 65536},
                       {"state": 3, "enabled": False}, {"state": 1, "locked": True},
                       {"state": 0, "enabled": True}, {"enabled": "false"}, {"master_password_id": True}):
            with self.subTest(source=source):
                self.assertTrue(security.security_observation({"ata_security": source})["issues"])

    def test_initial_conflicting_security_does_not_become_a_trusted_binding(self):
        malformed = {"ata_security": {"state": 3, "enabled": False}}
        observed = security.security_observation(malformed)
        self.assertTrue(observed["issues"])
        self.assertEqual(security.security_fingerprint(observed), ())
        # Admission prohibits mutation for this unresolved observation. The
        # binding helper does not invent a trustworthy snapshot to block a
        # separately admitted nonmutating read on an unchanged unresolved one.
        self.assertTrue(security.compare_security(observed, malformed)["issues"])
        valid = security.security_observation({"ata_security": {"state": 3}})
        with self.assertRaises(runtime_errors.CheckError):
            security.compare_security(valid, malformed)

    def test_missing_later_security_never_proves_unchanged_configuration(self):
        initial = {"ata_security": {"state": 33, "enabled": False, "frozen": False, "master_password_id": 65534}}
        expected = security.security_observation(initial)
        for current in ({}, {"ata_security": {}}, {"ata_security": {"state": 35}},
                        {"ata_security": {"state": 33, "master_password_id": 7}},
                        {"ata_security": {"state": 41, "master_password_id": 65534}}):
            with self.subTest(current=current), self.assertRaises(runtime_errors.CheckError):
                security.compare_security(expected, current)

    def test_every_fresh_smart_response_checks_security_and_pi(self):
        for scenario in ("sata-hdd", "sas-4kn-pi2"):
            runner = simulation.SimRunner(scenario, terminal_ui.UI("never", io.StringIO()))
            dev = runner.device
            obj = runner.telemetry(False)
            obj["ata_security"] = {"state": 33, "master_password_id": 65534}
            dev.security = security.security_observation(obj)
            disk_health.validate_smart_binding(dev, obj)
            altered = copy.deepcopy(obj)
            altered["ata_security"]["state"] = 35
            with self.assertRaisesRegex(runtime_errors.CheckError, "security"):
                disk_health.validate_smart_binding(dev, altered)
            if scenario == "sas-4kn-pi2":
                altered = copy.deepcopy(obj)
                altered["scsi_protection_type"] = 0
                with self.assertRaisesRegex(runtime_errors.CheckError, "protection"):
                    disk_health.validate_smart_binding(dev, altered)

    def test_password_level_and_raw_state_changes_are_not_lost(self):
        original = security.security_observation({"ata_security": {"state": 3}})
        self.assertIs(original["pw_level_max"], False)
        with self.assertRaises(runtime_errors.CheckError):
            security.compare_security(original, {"ata_security": {"state": 259}})
        self.assertIs(security.security_observation({"ata_security": {"state": 259}})["pw_level_max"], True)
        with self.assertRaises(runtime_errors.CheckError):
            security.compare_security(original, {"ata_security": {"state": 19}})

    def test_security_query_is_not_sent_to_nvme_or_scsi(self):
        for scenario in ("nvme-ssd", "sas-hdd"):
            self.assertNotIn("-g", command_builders.smart_command(simulation.simulated_device(scenario), core=True))

    def test_core_ata_query_retains_security_observation_without_setting_it(self):
        argv = command_builders.smart_command(simulation.simulated_device("sata-hdd"), core=True)
        self.assertIn("-g", argv)
        self.assertEqual(argv[argv.index("-g") + 1], "security")
        self.assertNotIn("-s", argv)
        command_contracts.validate_command_contract(argv)


if __name__ == "__main__":
    unittest.main()

"""Adversarial workflow model, independent of the shipped demo fixtures.

Every device path is fictitious and Runner.simulated is true. The fake backend
never calls subprocess, opens a device, or creates a lock directory.
"""
import copy
import dataclasses
import io
import json
import unittest
from unittest import mock

import sys
from disktest_core import admission
from disktest_core import command_builders
from disktest_core import command_runner
from disktest_core import constants
from disktest_core import disk_health
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import terminal_ui



def disk(**changes):
    fields = dict(path="/dev/FAKE-DO-NOT-OPEN", kname="FAKE-DO-NOT-OPEN", major_minor="240:0",
                  sys_path="/sys/FAKE-NONEXISTENT", vendor="TEST", model="Model A", serial="SNA",
                  wwn="5000000000000001", protocol="ata", transport="sata", media="hdd",
                  logical=512, physical=4096, size=64 * constants.MIB + 4096, diskseq="7", smart_type="ata",
                  selftest_supported=False,  # Host-I/O model intentionally has no firmware-test backend.
                  health={"passed": True, "attributes": {"5": 0, "197": 0, "198": 0, "199": 0}})
    fields.update(changes)
    return models.Device(**fields)


class ModelRunner(command_runner.Runner):
    simulated = True

    def __init__(self, device, fault=""):
        super().__init__(terminal_ui.UI("never", io.StringIO()))
        self.device = device
        self.fault = fault
        self.available_tools = None

    def available(self, name):
        return self.available_tools is None or name in self.available_tools

    def run(self, argv, timeout=0, display=True, announce=True):
        argv = list(argv)
        self.history.append(argv)
        provenance = self.command_started(argv)
        output, error, status = "", "", 0
        command = argv[0]
        if command == "fio" and "--version" in argv:
            output = "fio-3.39\n"
        elif command == "fio":
            args = dict(item[2:].split("=", 1) for item in argv[1:] if item.startswith("--") and "=" in item)
            length = int(args["size"])
            read_bytes = length
            write_bytes = length if args["rw"] == "write" else 0
            job = {"error": 0, "read": {"io_bytes": read_bytes}, "write": {"io_bytes": write_bytes}}
            if self.fault == "short-fio":
                job["read"]["io_bytes"] -= self.device.logical
            elif self.fault == "missing-fio-counter":
                del job["read"]["io_bytes"]
            elif self.fault == "error-with-zero-exit":
                job["error"] = 84
            elif self.fault == "float-fio-counter":
                job["read"]["io_bytes"] = float(length) + 0.5
            elif self.fault == "zero-write-counter":
                job["write"]["io_bytes"] = 0
            elif self.fault == "boolean-fio-zero":
                job["write"]["io_bytes"] = False
            output = json.dumps({"jobs": [job]})
        elif command == "dd":
            length = int(next(arg.split("=", 1)[1] for arg in argv if arg.startswith("count=")))
            if self.fault == "short-dd":
                length -= self.device.logical
            if self.fault != "missing-dd-count":
                error = "%s bytes (synthetic) copied, 1 s, synthetic-rate\n" % length
        elif command == "parted" and "mkpart" in argv:
            start = int(argv[-2][:-1])
            length = int(argv[-1][:-1]) - start + 1
            if self.fault == "wrong-partition-range":
                length -= self.device.logical
            self.device.children = [models.Child(self.device.path + "1", "240:1", start, length)]
        elif command == "parted" and self.fault == "partition-write-fault":
            status, error = 1, "Partition label may be partially updated; I/O error\n"
        elif command == "wipefs" and "--all" in argv and argv[-1] == self.device.path:
            if self.fault != "lingering-partition":
                self.device.children = []
        elif command == "wipefs" and "--json" in argv:
            output = json.dumps({"signatures": [{"type": "gpt"}] if self.fault == "lingering-signature" else []})
        elif command == "e2fsck" and self.fault == "filesystem-fault":
            status, error = 4, "Filesystem errors remain uncorrected.\n"
        elif command == "blkdiscard" and self.fault == "discard-fault":
            status, error = 1, "Operation not supported\n"
        elif command == "hdparm" and self.fault == "diagnostic-fault":
            status, error = 1, "transport command failed\n"
        result = models.CommandResult(argv, status, output, error, 0.001)
        if command == "dd" and self.fault == "interrupted-dd":
            result.interrupted = True
        if command == "fio" and self.fault == "truncated-fio" and "--version" not in argv:
            result.truncated = True
        return self.command_finished(result, provenance)


class ModelProbe:
    def __init__(self, device, runner):
        self.device, self.runner = device, runner
        self.last_smart = {}
        self.last_smart_recovered = []
        self.checks = 0
        self.smart_issues = []
        self.smart_object = {
            "device": {"protocol": device.protocol.upper()},
            "serial_number": device.serial, "model_name": device.model,
            "smart_status": {"passed": True},
            "ata_smart_attributes": {"table": [
                {"id": int(number), "raw": {"value": value}}
                for number, value in device.health.get("attributes", {}).items()]},
            "ata_smart_data": {"self_test": {"status": {"value": 0}}},
        }

    def revalidate(self, expected):
        self.checks += 1
        if self.runner.fault == "identity-change" and self.checks > 2:
            raise runtime_errors.CheckError("Physical identity changed during run")
        return self.device

    def discover(self, reference, verbose=True):
        return self.device

    def smart(self, device, announce=True):
        return self.capture_smart(self.smart_object)

    def capture_smart(self, value, issues=None):
        # Explicit synthetic command provenance keeps this independent model
        # on the same evidence boundary as native and demonstration runners.
        obj = copy.deepcopy(value)
        argv = command_builders.smart_command(self.device)
        self.runner.history.append(argv)
        self.runner.set_target_context(self.device)
        previous, self.runner.simulated = self.runner.simulated, True
        try:
            start = self.runner.command_started(argv)
            self.last_smart_result = self.runner.command_finished(
                models.CommandResult(argv, 0, json.dumps(obj), elapsed=0.001), start)
        finally:
            self.runner.simulated = previous
        obj["_disktest_observation"] = self.runner.observation_record(self.last_smart_result)
        self.last_smart = obj
        return obj, self.smart_issues[:] if issues is None else list(issues)

    def capture_device(self, current):
        """Represent a revalidation fixture's fresh thermal SMART observation."""
        obj = copy.deepcopy(self.smart_object)
        obj["temperature"] = {"current": current.health.get("temperature")}
        obj["smart_status"] = {"passed": current.health.get("passed")}
        self.capture_smart(obj)
        return current


def execution(profile="read", fault="", device=None, **settings):
    device = device or disk()
    runner = ModelRunner(device, fault)
    probe = ModelProbe(device, runner)
    config = models.Config(platform="generic-linux", profile=profile, job_check="yes", simulate="independent-unit-model", self_test="none",
                       allow_destructive=True, yes=True, scratch_bytes=32 * constants.MIB, sample_bytes=constants.MIB,
                       **settings)
    return execution_flow.Execution(device, config, runner, probe), runner, probe


class PolicyTests(unittest.TestCase):
    def test_512_512e_and_4kn_are_eligible(self):
        for logical, physical in ((512, 512), (512, 4096), (4096, 4096)):
            with self.subTest(logical=logical, physical=physical):
                self.assertEqual(plan_model.derive_policy(disk(logical=logical, physical=physical), models.Config(platform="generic-linux")).profile, "hdd")

    def test_automatic_selection_only_accepts_established_hdd_or_ssd_media(self):
        for media in ("unknown", "", "optical", "read", "metadata", "inventory", "auto"):
            with self.subTest(media=media):
                config = models.Config()
                device = disk(media=media)
                policy = plan_model.derive_policy(device, config)
                self.assertEqual(policy.profile, "read" if media in ("unknown", "") else "inventory")
                self.assertTrue(policy.reasons or policy.limitations or policy.notes)
                self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, config, policy)))

    def test_nonstandard_and_unknown_logical_sizes_only_inventory(self):
        for logical in (0, 1, 520, 528, 4097, 8192):
            with self.subTest(logical=logical):
                self.assertEqual(plan_model.derive_policy(disk(logical=logical), models.Config(platform="generic-linux", profile="hdd")).profile, "inventory")

    def test_emc_sun_and_dell_are_not_conflated(self):
        for vendor in ("EMC", "Dell EMC", "DGC", "SUN", "Sun Microsystems"):
            with self.subTest(vendor=vendor):
                self.assertEqual(plan_model.derive_policy(disk(vendor=vendor), models.Config(platform="generic-linux", profile="hdd")).profile, "read")
        self.assertEqual(plan_model.derive_policy(disk(vendor="DELL"), models.Config(platform="generic-linux", profile="hdd")).profile, "hdd")
        self.assertEqual(plan_model.derive_policy(disk(vendor="SAMSUNG"), models.Config(platform="generic-linux", profile="hdd")).profile, "hdd")

    def test_hp_hpe_known_oem_models_default_to_samples_and_full_read(self):
        devices = [disk(vendor=brand) for brand in ("HP", "HPE", "Hewlett Packard")]
        devices += [disk(vendor="SEAGATE", model=model) for model in constants.KNOWN_HP_MODELS]
        for device in devices:
            with self.subTest(device=device):
                config = models.Config(platform="generic-linux", profile="hdd")
                policy = plan_model.derive_policy(device, config)
                self.assertEqual(policy.profile, "hdd")
                keys = {s.key for s in plan_model.build_plan(device, config, policy)}
                self.assertTrue({"front", "tail", "read"} <= keys)
                self.assertFalse(keys & {"zero", "compare", "discard"})

    def test_hp_default_uses_observed_brand_even_with_different_declared_brand(self):
        device = disk(vendor="HP")
        config = models.Config(platform="generic-linux", profile="hdd", brand="SEAGATE")
        policy = plan_model.derive_policy(device, config)
        self.assertEqual(policy.profile, "hdd")
        keys = {s.key for s in plan_model.build_plan(device, config, policy)}
        self.assertIn("read", keys)
        self.assertNotIn("zero", keys)

    def test_hp_ssd_discard_is_available_with_ordinary_explicit_selection(self):
        device = disk(vendor="HP", media="ssd")
        config = models.Config(platform="generic-linux", profile="ssd", discard=True)
        policy = plan_model.derive_policy(device, config)
        plan = plan_model.build_plan(device, config, policy)
        self.assertTrue({"front", "tail", "read", "discard"} <= {step.key for step in plan})
        self.assertNotIn("zero", {step.key for step in plan})
        self.assertIn("discard", plan_model.plan_requirements(device, config, policy))

    def test_sun_oem_model_identifiers_are_protected(self):
        for model in ("ST330055SSUN300G", "HUS1030FASUN300G", "MAT3147F SUN146G"):
            with self.subTest(model=model):
                self.assertEqual(plan_model.derive_policy(disk(vendor="SEAGATE", model=model), models.Config(platform="generic-linux", profile="hdd")).profile, "read")

    def test_media_profile_conflict_is_not_silently_overridden(self):
        for media, profile in (("ssd", "hdd"), ("hdd", "ssd"), ("unknown", "hdd")):
            with self.subTest(media=media, profile=profile):
                with self.assertRaises(runtime_errors.CheckError):
                    plan_model.derive_policy(disk(media=media), models.Config(platform="generic-linux", profile=profile))

    def test_prohibited_state_has_no_mutating_steps(self):
        candidates = [disk(mounts=["/"]), disk(holders=["dm-0"]), disk(aliases=["/dev/other"]),
                      disk(peripheral="enclosure"), disk(zoned="host-managed"), disk(serial="", wwn=""),
                      disk(children=[models.Child("/dev/FAKE1", "240:1", 0, 4096, ["/mnt"], [])]),
                      disk(readonly=True), disk(reasons=["unresolved topology"])]
        for device in candidates:
            with self.subTest(device=device):
                policy = plan_model.derive_policy(device, models.Config(platform="generic-linux", profile="hdd"))
                self.assertEqual(policy.profile, "read" if device.readonly else "inventory")
                self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, models.Config(platform="generic-linux", profile="hdd"), policy)))

    def test_conflicting_expected_identity_is_a_stop(self):
        with self.assertRaises(runtime_errors.CheckError):
            admission.expect_identity(disk(), models.Config(platform="generic-linux", expect_serial="ANOTHER"))


class CoverageTests(unittest.TestCase):
    def test_ranges_cover_all_bytes_without_gap_or_overlap(self):
        for logical in (512, 4096):
            for sectors in (1, 7, 256, 8191, 8192, 8193, 65537, 2**42 + 1):
                size = logical * sectors
                with self.subTest(logical=logical, size=size):
                    ranges = command_builders.aligned_ranges(size, 4 * constants.MIB, logical)
                    cursor = 0
                    for start, length, block in ranges:
                        self.assertEqual(start, cursor)
                        self.assertEqual(length % block, 0)
                        self.assertEqual(start % logical, 0)
                        self.assertGreater(length, 0)
                        cursor += length
                    self.assertEqual(cursor, size)

    def test_bad_range_geometry_is_rejected(self):
        for size, block, logical in ((0, 4096, 512), (4097, 4096, 512), (4096, 1000, 512), (520, 520, 520)):
            with self.subTest(size=size, block=block, logical=logical):
                with self.assertRaises(runtime_errors.CheckError):
                    command_builders.aligned_ranges(size, block, logical)

    def test_fio_wrong_or_missing_evidence_never_completes(self):
        for fault in ("short-fio", "missing-fio-counter", "error-with-zero-exit", "zero-write-counter", "truncated-fio", "float-fio-counter"):
            ex, runner, probe = execution("ssd", fault, disk(media="ssd"))
            with self.subTest(fault=fault):
                with self.assertRaises(runtime_errors.CheckError):
                    ex.fio(ex.device.path, 0, 2 * constants.MIB, "sample")
                self.assertEqual(ex.outcome.compared_bytes, 0)

    def test_full_compare_and_tail_are_exact_large_integers(self):
        size = 2**53 + 4096
        ex, runner, probe = execution("hdd", device=disk(size=size))
        ex.fio(ex.device.path, 0, size, "compare")
        self.assertEqual(ex.outcome.compared_bytes, size)
        self.assertEqual(ex.outcome.read_bytes, size)
        commands = [row for row in runner.history if row[0] == "fio"]
        self.assertEqual(len(commands), 2)

    def test_boolean_zero_in_readonly_fio_is_invalid_counter_evidence(self):
        ex, runner, probe = execution("hdd", "boolean-fio-zero")
        with self.assertRaises(runtime_errors.CheckError):
            ex.fio(ex.device.path, 0, 2 * constants.MIB, "compare")

    def test_short_or_missing_dd_count_never_completes(self):
        for fault in ("short-dd", "missing-dd-count", "interrupted-dd"):
            ex, runner, probe = execution("read", fault)
            with self.subTest(fault=fault):
                with self.assertRaises(runtime_errors.CheckError):
                    ex.dd_read(ex.device.path, ex.device.size)
                self.assertEqual(ex.outcome.read_bytes, 0)


class EndToEndModelTests(unittest.TestCase):
    def test_each_supported_scope_completes_its_required_host_coverage(self):
        for profile in ("read", "metadata", "hdd", "ssd"):
            ex, runner, probe = execution(profile, device=disk(media="ssd" if profile == "ssd" else "hdd"))
            with self.subTest(profile=profile):
                result = ex.execute()
                self.assertTrue(result.verdict.startswith("PASS"), (result, runner.ui.stream.getvalue()))
                if profile == "hdd":
                    self.assertEqual(result.full_written_bytes, ex.device.size)
                    self.assertEqual(result.persisted_bytes, ex.device.size)
                    self.assertEqual(result.full_compared_bytes, 0)
                    self.assertLess(result.read_bytes, ex.device.size)
                    self.assertFalse(any("--verify_pattern=0x00" in argv for argv in runner.history))
                else:
                    self.assertEqual(result.read_bytes, ex.device.size)

    def test_inventory_restrictions_never_issue_payload_or_metadata_commands(self):
        for device in (disk(logical=520), disk(vendor="EMC"), disk(vendor="SUN")):
            ex, runner, probe = execution("hdd", device=device)
            with self.subTest(device=device):
                result = ex.execute()
                self.assertEqual(result.verdict, "STOP — DIAGNOSTICS ONLY" if device.logical == 520 else "STOP — LOCAL CHECKS COMPLETED")
                forbidden = {"wipefs", "parted", "mkfs.ext4", "blkdiscard"}
                if device.logical == 520:
                    forbidden.update(("dd", "fio"))
                else:
                    self.assertEqual(result.read_bytes, device.size)
                    self.assertEqual(result.written_bytes, 0)
                self.assertFalse(set(row[0] for row in runner.history) & forbidden)

    def test_hp_path_completes_samples_metadata_and_full_read_without_zero(self):
        ex, runner, probe = execution("hdd", device=disk(vendor="HP"))
        result = ex.execute()
        self.assertEqual(ex.policy.profile, "hdd")
        self.assertFalse(any(row[0] == "blkdiscard" or row[0] == "dd" and "if=/dev/zero" in row for row in runner.history))
        self.assertTrue({"front", "tail", "read"} <= set(result.completed))
        self.assertGreater(result.written_bytes, 0)
        self.assertEqual(result.full_written_bytes, 0)
        self.assertEqual(result.read_bytes, ex.device.size)

    def test_required_fault_stops_later_mutations_and_has_final_conclusion(self):
        for fault in ("wrong-partition-range", "filesystem-fault", "lingering-partition", "lingering-signature", "identity-change", "short-fio"):
            ex, runner, probe = execution("hdd", fault)
            with self.subTest(fault=fault):
                result = ex.execute()
                self.assertFalse(result.verdict.startswith("PASS"))
                self.assertTrue(result.failures)
                self.assertFalse(any(row[0] == "dd" and "if=/dev/zero" in row for row in runner.history))
                self.assertIn("\nResult\n", runner.ui.stream.getvalue())
                self.assertIn("Why:", runner.ui.stream.getvalue())
                self.assertIn("Next:", runner.ui.stream.getvalue())

    def test_discard_failure_is_not_hidden_as_a_successful_qualification(self):
        ex, runner, probe = execution("ssd", "discard-fault", disk(media="ssd"), discard=True)
        result = ex.execute()
        self.assertEqual(result.verdict, "DISKTEST ERROR — INCOMPLETE")
        self.assertIn("discard", result.required_missing)
        self.assertIn("discard", " ".join(result.limitations))
        self.assertIn("post", result.completed)
        self.assertEqual(result.read_bytes, ex.device.size)
        self.assertFalse(result.media_failed)

    def test_no_required_mutation_without_explicit_authorization(self):
        ex, runner, probe = execution("hdd")
        ex.config.allow_destructive = False
        result = ex.execute()
        self.assertFalse(result.verdict.startswith("PASS"))
        self.assertFalse(any(row[0] in ("dd", "fio", "wipefs", "parted", "mkfs.ext4") for row in runner.history))

    def test_job_confirmation_is_required_for_every_active_scope(self):
        for profile in ("read", "metadata", "hdd", "ssd"):
            for response in ("unknown", "no"):
                ex, runner, probe = execution(profile, device=disk(media="ssd" if profile == "ssd" else "hdd"))
                ex.config.job_check = response
                with self.subTest(profile=profile, response=response):
                    result = ex.execute()
                    self.assertFalse(result.verdict.startswith("PASS"))
                    self.assertFalse(result.mutation_attempted)
                    self.assertEqual(result.read_bytes, 0)
                    self.assertEqual(runner.history, [], "Missing job confirmation must not launch tests or investigative commands")

    def test_final_smart_command_failure_cannot_be_a_pass(self):
        ex, runner, probe = execution("read")
        probe.smart_issues = ["a command failed"]
        result = ex.execute()
        self.assertFalse(result.verdict.startswith("PASS"), result)

    def test_unknown_native_diagnostic_error_is_reported_in_conclusion(self):
        ex, runner, probe = execution("read", "diagnostic-fault")
        result = ex.execute()
        self.assertFalse(result.verdict.startswith("PASS"), result)
        self.assertTrue(result.warnings or result.limitations or result.failures)

    def test_preexisting_autonomous_selftest_blocks_payload_even_when_no_test_requested(self):
        ex, runner, probe = execution("hdd")
        ex.device.selftest_supported = True
        probe.smart_object["ata_smart_data"]["self_test"]["status"]["value"] = 249
        result = ex.execute()
        self.assertFalse(result.verdict.startswith("PASS"), result)
        self.assertFalse(any(row[0] in ("dd", "wipefs", "parted", "mkfs.ext4") for row in runner.history))

    def test_unknown_autonomous_state_cannot_authorize_a_write(self):
        ex, runner, probe = execution("hdd")
        ex.device.selftest_supported = True
        probe.smart_object.pop("ata_smart_data")
        result = ex.execute()
        self.assertFalse(result.verdict.startswith("PASS"), result)
        self.assertFalse(any(row[0] in ("dd", "wipefs", "parted", "mkfs.ext4") for row in runner.history))

    def test_selected_temperature_limit_blocks_progress(self):
        ex, runner, probe = execution("hdd", max_temperature=45)
        ex.device.health["temperature"] = 45
        result = ex.execute()
        self.assertFalse(result.verdict.startswith("PASS"), result)
        self.assertFalse(any(row[0] in ("dd", "wipefs", "parted", "mkfs.ext4") for row in runner.history))

    def test_failed_first_metadata_write_does_not_claim_unchanged_contents(self):
        ex, runner, probe = execution("hdd", "partition-write-fault")
        result = ex.execute()
        self.assertFalse(result.verdict.startswith("PASS"))
        self.assertTrue(result.mutation_attempted)
        self.assertTrue(result.partial_io_unknown)
        self.assertNotIn("unchanged", result.final_state.lower())
        text = " ".join(runner.ui.stream.getvalue().lower().split())
        self.assertIn("coverage: 0 unique bytes read; 0 written; 0 compared; 0 persisted", text)
        self.assertIn("unconfirmed changes receive no coverage credit", text)
        self.assertIn("partial changes", text)

    def test_new_media_fault_at_stage_gate_blocks_further_mutations(self):
        ex, runner, probe = execution("hdd")
        original = probe.revalidate
        def injected(expected):
            current = copy.deepcopy(original(expected))
            if any(row[0] == "fio" and "--rw=write" in row for row in runner.history):
                current.health["attributes"]["197"] = 1
            return current
        probe.revalidate = injected
        result = ex.execute()
        self.assertFalse(result.verdict.startswith("PASS"))
        self.assertFalse(any(row[0] == "mkfs.ext4" or row[0] == "dd" and "if=/dev/zero" in row for row in runner.history))


class BoundaryTests(unittest.TestCase):
    def test_continue_revalidates_after_boundary(self):
        ex, runner, probe = execution()
        with mock.patch("builtins.input", return_value=""):
            ex.boundary("baseline")
        self.assertEqual(probe.checks, 1)

    def test_wait_then_continue_retains_same_plan_and_revalidates(self):
        ex, runner, probe = execution()
        original = list(ex.plan)
        with mock.patch("builtins.input", side_effect=["wait", ""]):
            ex.boundary("baseline")
        self.assertEqual(ex.plan, original)
        self.assertEqual(probe.checks, 1)

    def test_stop_while_waiting_requires_explicit_quit(self):
        ex, runner, probe = execution()
        with mock.patch("builtins.input", side_effect=["wait", "stop", "yes"]) as reader:
            with self.assertRaises(runtime_errors.OperatorQuit):
                ex.boundary("baseline")
            self.assertEqual(reader.call_count, 3)

    def test_back_reviews_existing_plan_and_does_not_rewrite_settings(self):
        ex, runner, probe = execution()
        with mock.patch("builtins.input", side_effect=["back", ""]):
            ex.boundary("baseline")
        self.assertEqual(ex.config.profile, "read")
        self.assertIn("cannot be undone", runner.ui.stream.getvalue())

    def test_stop_at_completed_boundary_does_not_start_next_workload(self):
        ex, runner, probe = execution("hdd")
        ex.config.step = True
        ex.config.recovery = "stop"
        with mock.patch.object(sys.stdin, "isatty", return_value=True), mock.patch("builtins.input", side_effect=["stop", "yes"]):
            result = ex.execute()
        self.assertIn("INTERRUPTED", result.verdict)
        self.assertFalse(any(row[0] in ("dd", "parted", "mkfs.ext4", "wipefs") for row in runner.history))


class SelftestEvidenceTests(unittest.TestCase):
    def test_ata_idle_zero_without_log_is_not_a_success_record(self):
        running, record, summary = disk_health.selftest_state({"ata_smart_data": {"self_test": {"status": {"value": 0}}}}, "ata")
        self.assertFalse(running)
        self.assertIsNone(record)

    def test_running_ata_nvme_are_detected(self):
        ata = {"ata_smart_data": {"self_test": {"status": {"value": 249}}}}
        nvme = {"nvme_self_test_log": {"current_self_test_operation": {"value": 2}}}
        self.assertTrue(disk_health.selftest_state(ata, "ata")[0])
        self.assertTrue(disk_health.selftest_state(nvme, "nvme")[0])

    def test_stale_successful_ata_record_cannot_pass_a_new_test(self):
        ex, runner, probe = execution("read")
        ex.device.selftest_supported = True
        probe.smart_object["ata_smart_self_test_log"] = {"standard": {"table": [
            {"type": {"value": 1}, "status": {"value": 0}, "lifetime_hours": 77}]}}
        with self.assertRaises(runtime_errors.CheckError):
            ex.run_selftest("short")

    def test_scsi_request_sense_running_overrides_an_old_log(self):
        data = {"smartctl": {"output": ["Self-test execution status: 80% of test remaining"]},
                "scsi_self_test_0": {"code": {"value": 1}, "result": {"value": 0}}}
        self.assertTrue(disk_health.selftest_state(data, "scsi")[0])
        data["_disktest_scsi_sense"] = {"running": False, "summary": "Contradictory local idle witness"}
        self.assertTrue(disk_health.selftest_state(data, "scsi")[0])

    def test_malformed_selftest_status_is_unknown(self):
        for data, protocol in (({"ata_smart_data": None}, "ata"),
                               ({"nvme_self_test_log": {"current_self_test_operation": {"value": 5}}}, "nvme"),
                               ({"scsi_self_test_0": {"code": [], "result": None}}, "scsi")):
            with self.subTest(data=data, protocol=protocol):
                self.assertIsNone(disk_health.selftest_state(data, protocol)[0])

    def test_observed_ata_execution_transition_proves_completion_despite_same_hour_log(self):
        ex, runner, probe = execution("read")
        ex.device.selftest_supported = True
        initial = copy.deepcopy(probe.smart_object)
        initial["ata_smart_self_test_log"] = {"standard": {"table": [
            {"type": {"value": 1}, "status": {"value": 0}, "lifetime_hours": 77}]}}
        running = copy.deepcopy(initial)
        running["ata_smart_data"]["self_test"]["status"]["value"] = 249
        snapshots = iter((initial, running, initial))
        with mock.patch.object(probe, "smart", side_effect=lambda *args, **kwargs: probe.capture_smart(next(snapshots))):
            ex.run_selftest("short")
        self.assertEqual(ex._stage_proof["predicate"], "fresh-firmware-result")
        self.assertTrue(ex._stage_proof["details"]["matching_execution_witness"])


if __name__ == "__main__":
    unittest.main()

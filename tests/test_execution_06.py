"""Independent 0.6 execution boundaries; no real block devices or subprocesses.

The native-command results below are synthetic. Captured SMART identities are
explicitly redacted field fixtures, not successful qualification transcripts.
"""
import copy
import json
import unittest
from unittest import mock

from disktest import health_observation
from disktest import command_builders
from disktest import constants
from disktest import disk_health
from disktest import execution_flow
from disktest import linux_discovery
from disktest import models
from disktest import operation_catalog
from disktest import capabilities
from disktest import plan_model
from disktest import runtime_errors
from disktest import storage_state

from support.tool_availability import device, config, execution
from support.field_capture import CASES, capture
from support.host_model import execution as model_execution


def selected(dev=None, missing=(), **settings):
    dev = dev or device()
    cfg = config(tool_snapshot=None, **settings)
    # This helper tests backend choice using already observed tool capabilities.
    # Native version/engine probing is covered by 0.7 capability tests.
    cfg.tool_features = {"dd_version": "dd (GNU coreutils) 9.7", "fio_version": "fio-3.39", "fio_engines": ["psync"]}
    runner = mock.Mock()
    runner.available.side_effect = lambda name: name not in missing
    capabilities.snapshot_tool_availability(cfg, dev, runner)
    runner.run.assert_not_called()
    return cfg


def fio_json(length, mode="read"):
    return {"jobs": [{"error": 0, "read": {"io_bytes": length},
                      "write": {"io_bytes": length if mode == "sample" else 0}}]}


def normalized_field(case):
    source = capture(case)
    obj = disk_health.smart_response(models.CommandResult(["smartctl", "--json=o", "-x", "/dev/sdz"],
                                             source["smartctl"]["exit_status"], json.dumps(source)))
    dev = device(protocol=obj["device"]["protocol"].lower(),
                 media="ssd" if obj["rotation_rate"] == 0 else "hdd",
                 model=obj.get("model_name", obj.get("product")),
                 vendor=obj.get("vendor", ""), serial=obj["serial_number"],
                 firmware=obj.get("firmware_version", obj.get("revision", "")),
                 wwn=disk_health.smart_wwn(obj), size=obj["user_capacity"]["bytes"],
                 logical=obj["logical_block_size"],
                 physical=obj.get("physical_block_size", obj["logical_block_size"]),
                 protection=disk_health.protection_observation(obj))
    return dev, obj


class SelectedToolTests(unittest.TestCase):
    def test_preferred_tools_stay_preferred_when_both_are_present(self):
        cfg = selected()
        self.assertEqual(cfg.command_backends,
                         {"read": "dd", "mkfs": "mkfs.ext4", "refresh": "partprobe", "kernel": "journalctl"})
        self.assertEqual(capabilities.backend_notes(cfg), [])

    def test_missing_dd_keeps_ssd_plan_but_hdd_loses_zero_write(self):
        for media, expected in (("ssd", "ssd"), ("hdd", "hdd")):
            with self.subTest(media=media):
                dev = device(media=media)
                cfg = selected(dev, missing={"dd"})
                policy = plan_model.derive_policy(dev, cfg)
                self.assertEqual(cfg.command_backends["read"], "fio")
                self.assertEqual(policy.profile, expected)
                self.assertNotIn("dd", plan_model.required_tools(dev, cfg, expected))
                if media == "hdd":
                    states = {step.key: step for step in plan_model.operation_states(dev, cfg, policy)}
                    self.assertEqual(states["zero"].state, "UNSUPPORTED")
                    self.assertIn("dd", states["zero"].reason)
                    self.assertIn("zero", plan_model.plan_requirements(dev, cfg, policy))

    def test_missing_both_read_engines_cannot_start_a_workload(self):
        for media in ("hdd", "ssd"):
            dev = device(media=media)
            cfg = selected(dev, missing={"dd", "fio"})
            policy = plan_model.derive_policy(dev, cfg)
            self.assertFalse({step.key for step in plan_model.build_plan(dev, cfg, policy)} & {"zero", "read", "front", "tail", "compare"})
            self.assertTrue(plan_model.plan_requirements(dev, cfg, policy) - {step.key for step in plan_model.build_plan(dev, cfg, policy)})

    def test_mkfs_and_partition_refresh_alternatives_preserve_allowed_scope(self):
        for vendor, media, expected in (("DELL", "hdd", "hdd"), ("DELL", "ssd", "ssd"), ("HPE", "hdd", "hdd")):
            with self.subTest(vendor=vendor, media=media):
                dev = device(vendor=vendor, media=media)
                cfg = selected(dev, missing={"mkfs.ext4", "partprobe"})
                self.assertEqual(plan_model.derive_policy(dev, cfg).profile, expected)
                required = plan_model.required_tools(dev, cfg, expected)
                self.assertTrue({"mke2fs", "blockdev", "lsblk"} <= required)
                self.assertFalse({"mkfs.ext4", "partprobe", "udevadm"} & required)

    def test_missing_non_equivalent_write_tools_only_narrows_scope(self):
        for absent in ({"e2fsck"}, {"parted"}, {"mkfs.ext4", "mke2fs"}):
            with self.subTest(missing=absent):
                dev = device(media="ssd")
                cfg = selected(dev, missing=absent)
                policy = plan_model.derive_policy(dev, cfg)
                self.assertEqual(policy.profile, "ssd")
                self.assertIn("read", {step.key for step in plan_model.build_plan(dev, cfg, policy)})
                self.assertTrue(plan_model.plan_requirements(dev, cfg, policy) - {step.key for step in plan_model.build_plan(dev, cfg, policy)})

    def test_safety_tool_missing_never_substitutes_io_for_safety_evidence(self):
        for name in ("blockdev", "fuser", "lsblk", "smartctl", "wipefs"):
            with self.subTest(name=name):
                dev = device(media="ssd")
                cfg = selected(dev, missing={"dd", name})
                policy = plan_model.derive_policy(dev, cfg)
                plan = plan_model.build_plan(dev, cfg, policy)
                keys = {step.key for step in plan}
                if name in ("lsblk", "smartctl"):
                    self.assertFalse(set(operation_catalog.ACTIVE_OPERATIONS) & keys)
                else:
                    self.assertIn("read", keys)
                    if name != "fuser":
                        self.assertFalse(any(step.mutation for step in plan))
                self.assertIn("read", plan_model.plan_requirements(dev, cfg, policy))

    def test_read_alternative_never_reinstates_prohibited_brand_or_sector_work(self):
        for dev in (device(vendor="EMC"), device(vendor="SUN"), device(logical=520, physical=520)):
            with self.subTest(dev=dev):
                cfg = selected(dev, missing={"dd"})
                policy = plan_model.derive_policy(dev, cfg)
                plan = plan_model.build_plan(dev, cfg, policy)
                if dev.logical == 520:
                    self.assertEqual(policy.profile, "inventory")
                    self.assertEqual({step.key for step in plan}, {"baseline", "post"})
                else:
                    self.assertEqual(policy.profile, "read")
                    self.assertEqual(set(policy.allowed_operations), {"baseline", "read", "post"})
                    self.assertEqual({step.key for step in plan}, {"baseline", "read", "post"})
                    self.assertEqual(cfg.command_backends["read"], "fio")
                self.assertFalse(any(step.mutation for step in plan))

    def test_every_fio_read_plan_previews_version_check(self):
        for dev in (device(), device(vendor="HPE"), device(media="ssd")):
            with self.subTest(vendor=dev.vendor, media=dev.media):
                cfg = selected(dev, missing={"dd"})
                policy = plan_model.derive_policy(dev, cfg)
                rows = plan_model.step_command_rows(dev, cfg, "preflight", policy)
                self.assertIn(["fio", "--version"], [row.argv for row in rows])

    def test_kernel_fallback_is_read_only_and_preserves_interval(self):
        cfg = selected(missing={"journalctl"})
        self.assertEqual(cfg.command_backends["kernel"], "dmesg")
        self.assertEqual(command_builders.kernel_interval_command("2026-01-02 03:04:05", "dmesg"),
                         ["dmesg", "--since", "2026-01-02 03:04:05", "--time-format", "iso", "--color=never"])


class SelectedCommandExecutionTests(unittest.TestCase):
    def test_ext4_alternative_has_identical_no_discard_options(self):
        cfg = selected(missing={"mkfs.ext4"})
        native = command_builders.mkfs_command("/SYNTHETIC-PARTITION")
        alternate = command_builders.mkfs_command("/SYNTHETIC-PARTITION", cfg)
        self.assertEqual(alternate[:3], ["mke2fs", "-t", "ext4"])
        self.assertEqual(alternate[3:], native[1:])
        self.assertIn("nodiscard,lazy_itable_init=1,lazy_journal_init=1", alternate)

    def test_refresh_runs_selected_kernel_reread_then_settle_then_discovery(self):
        dev = device()
        cfg = selected(dev, missing={"partprobe"})
        ex, runner, probe = execution(dev, cfg)
        events = []
        def run(argv, **kwargs):
            events.append(tuple(argv))
            return models.CommandResult(argv, 0)
        runner.run.side_effect = run
        def discover(path, verbose):
            events.append(("discover", path))
            obj = {"device": {"protocol": "ATA"}, "serial_number": dev.serial,
                   "model_name": dev.model, "smart_status": {"passed": True}}
            argv = command_builders.smart_command(dev)
            source = runner.command_finished(models.CommandResult(argv, 0, json.dumps(obj)), runner.command_started(argv))
            obj["_disktest_observation"] = runner.observation_record(source)
            probe.last_smart, probe.last_smart_result, probe.last_smart_issues = obj, source, []
            dev.selftest_active = False
            return dev
        probe.discover.side_effect = discover
        self.assertIs(ex.refresh_partitions(), dev)
        # The notification worker settles before discovery. The deprecated global
        # queue drain must no longer appear in this existing ordering witness.
        self.assertEqual(events, [("blockdev", "--rereadpt", "/SYNTHETIC-PINNED-TARGET"),
                                  ("discover", dev.path)])

    def test_failed_partition_refresh_does_not_try_second_refresh_program(self):
        dev = device()
        ex, runner, probe = execution(dev, selected(dev, missing={"partprobe"}))
        runner.run.side_effect = lambda argv, **k: models.CommandResult(argv, 1, stderr="Device busy")
        with self.assertRaises(runtime_errors.CheckError):
            ex.refresh_partitions()
        self.assertEqual(runner.run.call_count, 1)
        probe.discover.assert_not_called()

    def test_filesystem_preview_and_execution_use_the_same_selected_writer(self):
        dev = device(media="ssd")
        cfg = selected(dev, missing={"mkfs.ext4"})
        ex, runner, _ = execution(dev, cfg)
        ex.part_target = mock.Mock(return_value="/SYNTHETIC-PARTITION")
        ex.partition = models.Child("/SYNTHETIC-PARTITION", "240:1", constants.MIB, 8 * constants.MIB)
        ex.flush = mock.Mock()
        ex.dd_read = mock.Mock()
        runner.run.side_effect = lambda argv, **k: models.CommandResult(argv, 0)
        ex.filesystem()
        preview = next(row.argv for row in plan_model.step_command_rows(dev, cfg, "filesystem", ex.policy)
                       if row.argv and row.argv[0] == "mke2fs")
        self.assertEqual(runner.run.call_args_list[0].args[0],
                         ["/SYNTHETIC-PARTITION" if x == command_builders.PLAN_SCRATCH_TARGET else x for x in preview])
        self.assertTrue(ex.outcome.mutation_attempted)
        self.assertEqual(runner.run.call_args_list[1].args[0], ["e2fsck", "-f", "-n", "/SYNTHETIC-PARTITION"])
        # The filesystem consistency check remains; an additional raw scratch
        # read is intentionally redundant with the requested host coverage.
        ex.dd_read.assert_not_called()

    def test_a_failed_writer_is_never_retried_with_the_other_alias(self):
        for absent, writer in ((set(), "mkfs.ext4"), ({"mkfs.ext4"}, "mke2fs")):
            with self.subTest(writer=writer):
                dev = device(media="ssd")
                ex, runner, _ = execution(dev, selected(dev, missing=absent))
                ex.part_target = mock.Mock(return_value="/SYNTHETIC-PARTITION")
                ex.flush = mock.Mock()
                runner.run.side_effect = lambda argv, **k: models.CommandResult(argv, 1, stderr="I/O error after partial format")
                with self.assertRaises(runtime_errors.CheckError):
                    ex.filesystem()
                self.assertEqual(runner.run.call_count, 1)
                self.assertEqual(runner.run.call_args.args[0][0], writer)
                self.assertTrue(ex.outcome.mutation_attempted)
                ex.flush.assert_not_called()

    def test_read_fallback_matches_exact_plan_for_512_and_4096_remainders(self):
        for sector in (512, 4096):
            with self.subTest(sector=sector):
                size = 2 * constants.MIB + sector
                dev = device(size=size, logical=sector, physical=sector)
                cfg = selected(dev, missing={"dd"}, profile="read", self_test="none")
                ex, runner, _ = execution(dev, cfg)
                calls = []
                def run(argv, **kwargs):
                    calls.append(list(argv))
                    length = int(next(item.split("=", 1)[1] for item in argv if item.startswith("--size=")))
                    return models.CommandResult(argv, 0, json.dumps(fio_json(length)))
                runner.run.side_effect = run
                ex.dd_read(dev.path, size)
                preview = [row.argv for row in plan_model.step_command_rows(dev, cfg, "read", ex.policy) if row.argv]
                self.assertEqual(calls, preview)
                self.assertEqual(len(calls), 2)
                for call in calls:
                    self.assertIn("--readonly", call)
                    self.assertIn("--rw=read", call)
                    self.assertIn("--verify=0", call)
                    self.assertIn("--allow_file_create=0", call)
                    self.assertNotIn("--rw=write", call)
                self.assertEqual(ex.outcome.read_bytes, size)
                self.assertEqual(ex.outcome.written_bytes, 0)
                self.assertEqual(ex.outcome.compared_bytes, 0)

    def test_truncated_or_short_second_fio_result_cannot_claim_a_full_read(self):
        for defect in ("truncated", "short", "malformed"):
            with self.subTest(defect=defect):
                dev = device(size=2 * constants.MIB + 512)
                cfg = selected(dev, missing={"dd"}, profile="read")
                ex, runner, _ = execution(dev, cfg)
                responses = []
                for index, (argv, length) in enumerate(command_builders.read_commands(dev, cfg, dev.path, dev.size)):
                    data = fio_json(length - 512 if index and defect == "short" else length)
                    response = models.CommandResult(argv, 0, "{" if index and defect == "malformed" else json.dumps(data))
                    response.truncated = bool(index and defect == "truncated")
                    responses.append(response)
                runner.run.side_effect = responses
                with self.assertRaises(runtime_errors.CheckError):
                    ex.dd_read(dev.path, dev.size)
                # Keep only the first independently completed exact range;
                # malformed/short/truncated tail evidence cannot fill the hole.
                self.assertEqual(ex.outcome.read_bytes, 2 * constants.MIB)
                self.assertEqual(ex.outcome.coverage.get("read"), [(0, 2 * constants.MIB)])
                self.assertLess(ex.outcome.read_bytes, dev.size)
                self.assertEqual(ex.outcome.written_bytes, 0)


class FioEvidenceTests(unittest.TestCase):
    def test_exact_modes_establish_different_read_and_write_coverage(self):
        for mode in ("read", "compare", "sample"):
            self.assertEqual(command_builders.fio_coverage(fio_json(4096, mode), 4096, mode),
                             (4096, 4096 if mode == "sample" else 0))

    def test_neither_boolean_float_string_nor_missing_is_an_exact_counter(self):
        for mode in ("read", "compare", "sample"):
            for field in ("read", "write", "error"):
                for bad in (None, True, False, 0.0, 4096.0, "0", "4096", -1, 4095, 4097):
                    with self.subTest(mode=mode, field=field, bad=bad):
                        obj = fio_json(4096, mode)
                        if field == "error":
                            obj["jobs"][0][field] = bad
                        else:
                            obj["jobs"][0][field]["io_bytes"] = bad
                        with self.assertRaises(runtime_errors.CheckError):
                            command_builders.fio_coverage(obj, 4096, mode)

    def test_malformed_evidence_roots_and_job_shapes_are_rejected(self):
        for obj in (None, [], "text", {}, {"jobs": {}}, {"jobs": []},
                    {"jobs": [None]}, {"jobs": [{}, {}]},
                    {"jobs": [{"error": 0, "read": [], "write": {"io_bytes": 0}}]}):
            with self.subTest(obj=obj), self.assertRaises(runtime_errors.CheckError):
                command_builders.fio_coverage(obj, 4096, "read")

    def test_invalid_ranges_and_modes_cannot_establish_zero_or_coerced_coverage(self):
        for length, mode in ((0, "read"), (-1, "read"), (True, "read"),
                             (4096.0, "read"), ("4096", "read"), (4096, "write"), (4096, None)):
            with self.subTest(length=length, mode=mode), self.assertRaises(runtime_errors.CheckError):
                command_builders.fio_coverage(fio_json(4096), length, mode)

    def test_read_only_success_must_report_no_writes(self):
        for mode in ("read", "compare"):
            with self.subTest(mode=mode), self.assertRaises(runtime_errors.CheckError):
                command_builders.fio_coverage(fio_json(4096, "sample"), 4096, mode)


class FreshBindingTests(unittest.TestCase):
    def test_all_five_actual_field_identities_bind_after_schema_normalization(self):
        for case in CASES:
            with self.subTest(case=case):
                dev, obj = normalized_field(case)
                disk_health.validate_smart_binding(dev, obj)

    def test_missing_all_identifiers_and_changed_serial_are_both_rejected(self):
        for case in ("ata_hdd_a", "scsi_hdd_pi"):
            dev, original = normalized_field(case)
            for defect in ("missing", "changed-serial", "changed-wwn"):
                with self.subTest(case=case, defect=defect):
                    obj = copy.deepcopy(original)
                    if defect == "missing":
                        for key in ("serial_number", "wwn", "logical_unit_id"):
                            obj.pop(key, None)
                    elif defect == "changed-serial":
                        obj["serial_number"] = "A-DIFFERENT-PHYSICAL-DISK"
                    else:
                        obj.pop("wwn", None)
                        obj["logical_unit_id"] = "0x500000000000000f"
                    with self.assertRaises(runtime_errors.CheckError):
                        disk_health.validate_smart_binding(dev, obj)

    def test_missing_or_malformed_or_changed_protocol_is_rejected(self):
        dev, original = normalized_field("ata_hdd_a")
        for metadata in (None, [], "ATA", {}, {"protocol": None}, {"protocol": "SCSI"}):
            with self.subTest(metadata=metadata):
                obj = copy.deepcopy(original)
                obj["device"] = metadata
                with self.assertRaises(runtime_errors.CheckError):
                    disk_health.validate_smart_binding(dev, obj)

    def test_capacity_sector_firmware_and_model_cannot_change_after_approval(self):
        dev, original = normalized_field("ata_hdd_a")
        changes = ({"user_capacity": {"bytes": dev.size - dev.logical}},
                   {"user_capacity": {"bytes": float(dev.size)}},
                   {"user_capacity": None}, {"logical_block_size": 4096},
                   {"physical_block_size": True}, {"firmware_version": "NEW-FIRMWARE"},
                   {"model_name": "ANOTHER MODEL"})
        for values in changes:
            with self.subTest(values=values):
                obj = copy.deepcopy(original)
                obj.update(values)
                with self.assertRaises(runtime_errors.CheckError):
                    disk_health.validate_smart_binding(dev, obj)

    def test_known_scsi_pi_must_not_disappear_or_change_mid_run(self):
        dev, original = normalized_field("scsi_hdd_pi")
        for key in ("scsi_protection_type", "scsi_protection_interval_bytes_per_lb"):
            for value in (None, False, 0, 3, "2"):
                with self.subTest(key=key, value=value):
                    obj = copy.deepcopy(original)
                    if value is None:
                        del obj[key]
                    else:
                        obj[key] = value
                    with self.assertRaises(runtime_errors.CheckError):
                        disk_health.validate_smart_binding(dev, obj)

    def test_native_scsi_alias_change_is_caught_after_response_normalization(self):
        dev, _ = normalized_field("scsi_hdd_pi")
        for key in ("scsi_product", "scsi_vendor", "scsi_revision"):
            with self.subTest(key=key):
                source = capture("scsi_hdd_pi")
                source[key] = "REPLACED"
                normalized = disk_health.smart_response(models.CommandResult(["smartctl"], 0, json.dumps(source)))
                with self.assertRaises(runtime_errors.CheckError):
                    disk_health.validate_smart_binding(dev, normalized)

    def test_final_query_is_independently_bound_after_topology_refresh(self):
        dev = device(protocol="ata", firmware="A01")
        ex, runner, probe = execution(dev, config(profile="read"))
        replacement = {"device": {"protocol": "ATA"}, "serial_number": "REPLACEMENT",
                       "model_name": dev.model, "smart_status": {"passed": True}}
        probe.smart.return_value = replacement, []
        probe.last_smart_issues = []
        ex.present_smart = mock.Mock()
        ex.diagnostics = mock.Mock()
        ex.kernel_evidence = mock.Mock()
        with self.assertRaises(runtime_errors.CheckError):
            ex.post()
        # Final evidence must be collected even if the current health is bad;
        # topology/identity is rechecked without the workload health gate.
        ex.gate.assert_not_called()
        probe.discover.assert_called_once_with(dev.path, verbose=False)
        probe.smart.assert_called_once_with(dev, announce=True)
        ex.present_smart.assert_not_called()
        ex.diagnostics.assert_not_called()
        self.assertEqual(ex.outcome.final_health, {})

    def test_final_current_health_failure_remains_a_failure_not_a_parser_hold(self):
        dev = device()
        ex, runner, probe = execution(dev, config(profile="read"))
        obj = {"device": {"protocol": "ATA"}, "serial_number": dev.serial,
               "model_name": dev.model, "smart_status": {"passed": False}}
        argv = command_builders.smart_command(dev)
        source = runner.command_finished(models.CommandResult(argv, 8, json.dumps(obj)), runner.command_started(argv))
        probe.last_smart_result = source
        obj["_disktest_observation"] = runner.observation_record(source)
        probe.last_smart_issues = ["current health failure"]
        probe.smart.return_value = obj, probe.last_smart_issues
        ex.present_smart = mock.Mock()
        ex.diagnostics = mock.Mock()
        ex.kernel_evidence = mock.Mock()
        ex.post()
        self.assertIs(ex.outcome.final_health["passed"], False)
        self.assertTrue(ex.outcome.failures)
        self.assertTrue(ex.outcome.media_failed)
        ex.gate.assert_not_called()
        probe.discover.assert_called_once_with(dev.path, verbose=False)
        ex.present_smart.assert_called_once()

    def test_explained_evidence_holds_cannot_be_lost_between_probe_and_execution(self):
        dev, obj = normalized_field("scsi_hdd_pi")
        dev.health = health_observation.decode_health(obj)
        for issue in ("Required SMART evidence unresolved: cached route lost history",
                      "SCSI idle state unresolved: REQUEST SENSE failed"):
            for final in (False, True):
                with self.subTest(issue=issue, final=final):
                    ex, runner, probe = execution(dev, config(profile="read"))
                    probe.smart.return_value = obj, [issue]
                    with self.assertRaises(runtime_errors.CheckError):
                        ex.checked_smart(final=final)

    def test_cached_core_history_loss_after_a_clean_gate_blocks_final_conclusion(self):
        from support.scsi_smart import Queue, reply, scsi, SCSI_CAUSES
        dev, initial = normalized_field("scsi_hdd_pi")
        dev.health = health_observation.decode_health(initial)
        bad = scsi()
        for key in list(bad):
            if key.startswith("scsi_self_test_") and key.rsplit("_", 1)[-1].isdigit():
                del bad[key]
        runner = Queue([reply(scsi(4, [SCSI_CAUSES[0]])), reply(scsi()), reply(scsi()), reply(bad)])
        probe = linux_discovery.Probe(runner)
        _obj, issues = probe.smart(dev)
        self.assertEqual(issues, [])
        self.assertTrue(probe.last_smart_recovered)
        ex = execution_flow.Execution(dev, config(profile="read"), runner, probe)
        def rediscover(path, verbose):
            # The cached route must survive a fresh good identity report
            # before the independent final read loses its test history.
            _, refreshed = probe.smart(dev, announce=False)
            self.assertFalse(refreshed)
            return dev
        probe.discover = rediscover
        ex.gate = mock.Mock(return_value=dev)
        ex.present_smart = mock.Mock()
        ex.diagnostics = mock.Mock()
        ex.kernel_evidence = mock.Mock()
        with self.assertRaises(runtime_errors.CheckError):
            ex.post()
        self.assertTrue(any(issue.startswith("Required SMART evidence unresolved:")
                            for issue in probe.last_smart_issues))
        ex.present_smart.assert_not_called()
        self.assertEqual(ex.outcome.final_health, {})


class KernelAttributionTests(unittest.TestCase):
    def setUp(self):
        self.dev = device(protocol="scsi", sys_path="/sys/devices/pci0000:00/0000:00:1f.2/host1/target1:0:2/1:0:2:0/block/sdz")

    def test_exact_whole_disk_partition_and_scsi_address_are_target_events(self):
        for line in ("I/O error dev sdz sector 4", "Buffer I/O error on dev sdz1", "sd 1:0:2:0: [sdz] failed", "sd 1:0:2:0: command timeout"):
            with self.subTest(line=line):
                self.assertEqual(storage_state.kernel_event_scope(line, self.dev), "target")

    def test_sdz_never_matches_sdza_and_host1_never_matches_host10(self):
        for line in ("I/O error dev sdza sector 4", "Buffer I/O error on dev sdza1", "host10 reset", "sd 10:0:2:0 [sdy] failure"):
            with self.subTest(line=line):
                self.assertEqual(storage_state.kernel_event_scope(line, self.dev), "other")

    def test_shared_controller_stays_explicitly_distinct_from_target(self):
        for line in ("host1: controller reset", "mpt3sas 0000:00:1f.2: fault", "host1: path failure for sdy"):
            with self.subTest(line=line):
                self.assertEqual(storage_state.kernel_event_scope(line, self.dev), "shared")

    def test_unattributed_diagnostic_is_not_silently_assigned_or_dropped(self):
        for line in ("generic block I/O timeout", "xs dz", "prefixsdz suffix", "host1_extra text"):
            with self.subTest(line=line):
                self.assertEqual(storage_state.kernel_event_scope(line, self.dev), "unattributed")

    def test_nvme_namespace_partitions_and_controller_are_distinct(self):
        dev = device(protocol="nvme", media="ssd", sys_path="/sys/devices/pci0000:00/0000:04:00.0/nvme/nvme999/nvme999n1")
        for line, expected in (("nvme999n1: read error", "target"), ("nvme999n1p2: I/O error", "target"),
                               ("nvme999: resetting controller", "shared"), ("nvme999n10: read error", "other"),
                               ("nvme999n2: read error", "other"), ("nvme9990n1: read error", "other")):
            with self.subTest(line=line):
                self.assertEqual(storage_state.kernel_event_scope(line, dev), expected)


class InvestigationAttributionTests(unittest.TestCase):
    def make_execution(self):
        dev, obj = normalized_field("ata_hdd_a")
        dev.health = health_observation.decode_health(obj)
        ex, runner, probe = execution(dev, config(profile="read", recovery="auto"))
        runner.blocked_reason = ""
        probe.discover.return_value = dev
        probe.last_smart = obj
        probe.last_smart_issues = []
        ex.optional = mock.Mock()
        ex.present_smart = mock.Mock()
        ex.kernel_evidence = mock.Mock()
        ex.outcome.verdict = "FAIL / HOLD"
        ex.outcome.failures = ["Original incomplete workload remains unresolved"]
        return ex, probe, obj

    def test_matching_kernel_identity_cannot_bind_foreign_or_missing_smart_identity(self):
        for defect in ("foreign", "missing"):
            with self.subTest(defect=defect):
                ex, probe, obj = self.make_execution()
                if defect == "foreign":
                    obj["serial_number"] = "REPLACEMENT-PHYSICAL-DISK"
                else:
                    for key in ("serial_number", "wwn", "logical_unit_id"):
                        obj.pop(key, None)
                ex.investigate()
                self.assertEqual(ex.outcome.final_health, {})
                self.assertEqual(ex.outcome.verdict, "FAIL / HOLD")
                self.assertIn("Original incomplete workload remains unresolved", ex.outcome.failures)
                self.assertTrue(any("Investigation incomplete" in item for item in ex.outcome.limitations))
                ex.optional.assert_not_called()

    def test_unresolved_smart_evidence_does_not_become_final_healthy_evidence(self):
        for issue in ("Required SMART evidence unresolved: lost cached self-test history",
                      "SCSI idle state unresolved: missing fresh current-state evidence",
                      "a command failed"):
            with self.subTest(issue=issue):
                ex, probe, _obj = self.make_execution()
                probe.last_smart_issues = [issue]
                probe.discover.return_value.reasons = ["Required investigation evidence is incomplete"]
                ex.investigate()
                self.assertEqual(ex.outcome.final_health, {})
                self.assertEqual(ex.outcome.verdict, "FAIL / HOLD")
                self.assertIn("Original incomplete workload remains unresolved", ex.outcome.failures)
                self.assertTrue(any("incomplete" in item.lower() or "unresolved" in item.lower()
                                    for item in ex.outcome.limitations))
                self.assertTrue(ex.optional.called)

    def test_bound_current_health_failure_is_reportable_without_erasing_first_fault(self):
        ex, probe, obj = self.make_execution()
        obj["smart_status"]["passed"] = False
        probe.last_smart_issues = ["current health failure"]
        probe.discover.return_value.reasons = ["Current health failure requires diagnosis before qualification"]
        ex.investigate()
        self.assertIs(ex.outcome.final_health.get("passed"), False)
        self.assertEqual(ex.outcome.verdict, "FAIL / HOLD")
        self.assertIn("Original incomplete workload remains unresolved", ex.outcome.failures)
        self.assertTrue(any("current health" in item.lower() for item in ex.outcome.failures))
        self.assertTrue(any("current health failure" in item.lower() for item in ex.outcome.limitations))
        ex.present_smart.assert_called_once()


class WholeRangeQualificationTests(unittest.TestCase):
    def test_samples_do_not_count_as_full_zero_write_or_comparison(self):
        ex, runner, _ = model_execution("hdd")
        ex.fio(ex.device.path, 0, constants.MIB, "sample")
        self.assertEqual((ex.outcome.written_bytes, ex.outcome.compared_bytes), (constants.MIB, constants.MIB))
        self.assertEqual((ex.outcome.full_written_bytes, ex.outcome.full_compared_bytes), (0, 0))

    def test_complete_hdd_run_reports_full_stage_bytes_separately_from_samples(self):
        ex, runner, _ = model_execution("hdd")
        outcome = ex.execute()
        self.assertEqual(outcome.verdict, "PASS — PROCEDURE COMPLETED", outcome.failures)
        self.assertEqual(outcome.full_written_bytes, ex.device.size)
        self.assertEqual(outcome.full_compared_bytes, 0)
        self.assertEqual(outcome.written_bytes, ex.device.size)  # Unique union; overlapping sample is not added twice.
        self.assertEqual(outcome.persisted_bytes, ex.device.size)
        self.assertEqual(outcome.compared_bytes, ex.config.sample_bytes)
        self.assertFalse(any("--verify_pattern=0x00" in argv for argv in runner.history))

    def test_missing_full_write_stage_cannot_be_replaced_by_sample_totals(self):
        ex, runner, _ = model_execution("hdd")
        ex.zero = mock.Mock()
        outcome = ex.execute()
        self.assertEqual(outcome.verdict, "DISKTEST ERROR — INCOMPLETE")
        self.assertEqual(outcome.full_written_bytes, 0)
        self.assertEqual(outcome.full_compared_bytes, 0)
        self.assertIn("zero", outcome.required_missing)
        self.assertLess(outcome.written_bytes, ex.device.size)

    def test_failed_selected_full_comparison_does_not_claim_whole_range_success(self):
        ex, runner, _ = model_execution("hdd", full_compare=True)
        original = runner.run
        def run(argv, **kwargs):
            response = original(argv, **kwargs)
            if "--verify_pattern=0x00" in argv:
                response = models.CommandResult(argv, 1, stderr="verification failed at synthetic block")
            return response
        runner.run = run
        outcome = ex.execute()
        self.assertNotIn("PASS", outcome.verdict)
        self.assertEqual(outcome.full_written_bytes, ex.device.size)
        self.assertEqual(outcome.full_compared_bytes, 0)


if __name__ == "__main__":
    unittest.main()

"""Sanitized SCSI diagnostic roles; all commands are synthetic observations."""
import copy
import unittest
from types import SimpleNamespace
from unittest import mock

from disktest import command_output, disk_health, health_observation, linux_discovery, models
from disktest import plan_model, transcript
from support.scsi_smart import Queue
from support.scsi_statistics import capture, device, parsed, reply, OPTIONAL
from support.scsi_sense import fixed_sense, sense_hex

TEMPERATURE_SETTING = "Temperature Warning:  Disabled or Not Supported"


def mixed_sample(kind="extended"):
    obj = capture(kind)
    obj["smartctl"]["output"].append(TEMPERATURE_SETTING)
    return obj


def bms_sample(status=1, lba=1234, minute=360, parameter=1):
    return {"parameter_code": parameter, "accumulated_power_on": {"minutes": minute},
            "lba": lba, "sense_key": {"value": 3}, "asc": 17, "ascq": 0,
            "reassign_status": {"value": status}}


class FieldDiagnosticRoles(unittest.TestCase):
    def test_four_mixed_native_shapes_recover_on_matching_core(self):
        for previous_errors in (0, 1, 12, 23):
            with self.subTest(previous_errors=previous_errors):
                old, core = mixed_sample(), mixed_sample("core")
                for obj in (old, core):
                    obj["scsi_error_counter_log"]["read"]["total_uncorrected_errors"] = previous_errors
                self.assertEqual(command_output.smart_diagnostic_lines(old, reply(old)), [OPTIONAL])
                queue = Queue([reply(old), reply(core)])
                probe = linux_discovery.Probe(queue)
                dev = device()
                probe._enrich(dev, verbose=False)
                self.assertFalse(probe.last_smart_issues)
                self.assertIs(dev.selftest_active, False)
                self.assertEqual(plan_model.derive_policy(dev, models.Config(platform="generic-linux")).profile, "hdd")
                self.assertEqual([argv[0] for argv in queue.history], ["smartctl", "smartctl", "sg_requests"])

    def test_native_only_exception_does_not_mask_structured_or_stderr_error(self):
        old = mixed_sample()
        for channel in ("messages", "stderr", "native"):
            with self.subTest(channel=channel):
                obj = copy.deepcopy(old)
                result = reply(obj)
                if channel == "messages":
                    obj["smartctl"]["messages"] = [{"string": TEMPERATURE_SETTING, "severity": "error"}]
                    result = reply(obj)
                elif channel == "stderr":
                    result.stderr = TEMPERATURE_SETTING
                else:
                    obj["smartctl"]["output"].append("Read SMART command failed: permission denied")
                    result = reply(obj)
                self.assertFalse(disk_health.scsi_optional_smart_cause(obj, result))

    def test_old_and_unresolved_background_records_have_separate_meaning(self):
        obj = mixed_sample("core")
        obj["scsi_background_scan"] = {"result_1": bms_sample(1), "result_2": bms_sample(5, parameter=2)}
        health = health_observation.decode_health(obj)
        self.assertFalse(health["invalid"])
        self.assertEqual(len(health["scsi_background_records"]), 2)
        failures, reviews = disk_health.absolute_health(health)
        self.assertFalse(failures)
        self.assertTrue(any("unresolved" in message.lower() and "background" in message.lower() for message in reviews))
        self.assertTrue(any("Background scan" in line for line in health_observation.health_lines(health)))

    def test_background_record_disappearing_or_new_is_not_clean_continuity(self):
        old, core = parsed(mixed_sample()), parsed(mixed_sample("core"))
        # Remove actual native background section before supplying invented
        # record values instead; preserve original fixture bytes on disk.
        lines = old["smartctl"]["output"]
        begin = lines.index("Background scan results log")
        end = lines.index(OPTIONAL, begin)
        del lines[begin:end]
        old["scsi_background_scan"] = {"result_1": bms_sample(5)}
        core.pop("scsi_background_scan")
        self.assertTrue(disk_health.scsi_core_evidence_error(old, core))
        core["scsi_background_scan"] = copy.deepcopy(old["scsi_background_scan"])
        self.assertFalse(disk_health.scsi_core_evidence_error(old, core))
        core["scsi_background_scan"]["result_2"] = bms_sample(1, lba=1235, parameter=2)
        self.assertTrue(disk_health.scsi_core_evidence_error(old, core))
        core["scsi_background_scan"]["result_2"]["lba"] = 2**64
        self.assertTrue(health_observation.decode_health(core)["invalid"])

    def test_zero_valid_progress_is_explained_not_idle(self):
        data = fixed_sense()
        data[15] = 0x80
        result = models.CommandResult(["sg_requests"], 0, sense_hex(data))
        observation = disk_health.scsi_activity_observation(result)
        self.assertIsNone(observation.running)
        self.assertEqual(observation.progress_value, 0)
        self.assertIn("SKSV", observation.summary)

    def test_exact_cursor_control_record_not_malformed(self):
        argv = ["journalctl", "--dmesg", "--no-pager", "--show-cursor", "-n", "0", "-o", "json"]
        self.assertEqual(transcript._json_report("-- cursor: s=synthetic;test=abc\n", argv, True),
                         ["-- cursor: s=synthetic;test=abc"])
        self.assertTrue(any("malformed" in line for line in transcript._json_report("-- cursor: \n", argv, True)))


class FieldActivityAndRecovery(unittest.TestCase):
    def bound_target(self):
        dev = device()
        dev.kernel_identity = {"serial": dev.serial, "wwn": dev.wwn}
        dev.block_geometry = {"size": dev.size, "logical": dev.logical, "physical": dev.physical,
                              "ioctl_verified": True}
        return dev

    def query(self, count, status, profile):
        obj = mixed_sample(profile)
        obj["smartctl"]["exit_status"] = status
        obj["smartctl"]["output"] = [line for line in obj["smartctl"]["output"]
            if not line.startswith(("Non-medium error count:", "Elements in grown defect list:"))]
        obj["smartctl"]["output"].append("Non-medium error count: %d" % count)
        obj["scsi_grown_defect_list"] = 0
        return obj

    def test_nonmedium_change_with_unknown_defect_count_gets_distinct_minimal_query_but_holds(self):
        for counter in (100, 300):
            with self.subTest(counter=counter):
                old, core, minimal = (self.query(counter, 4, "extended"),
                                      self.query(counter + 1, 0, "core"),
                                      self.query(counter + 1, 0, "core"))
                for value in (old, core, minimal):
                    value.pop("scsi_grown_defect_list")
                    value["smartctl"]["output"].append("Grown defect list length=1 bytes [unknown number of elements]")
                sense = fixed_sense()
                sense[15] = 0x80
                queue = Queue([reply(old), reply(core), reply(minimal)],
                              sense=models.CommandResult(["sg_requests"], 0, sense_hex(sense)))
                probe, dev = linux_discovery.Probe(queue), self.bound_target()
                probe._enrich(dev, verbose=False)
                self.assertTrue(any("-i" in argv and "-H" in argv and "-A" not in argv and "-x" not in argv and "-a" not in argv
                                    for argv in queue.history))
                self.assertTrue(any("--desc" in argv for argv in queue.history))
                self.assertEqual([item["health"]["scsi_non_medium_errors"] for item in probe.last_smart_query["attempts"]],
                                 [counter, counter+1, counter+1])
                self.assertIsNone(dev.selftest_active)
                self.assertIn("H-IDLE", {finding.code for finding in dev.admission_findings})
                self.assertEqual([step.key for step in plan_model.build_plan(dev, models.Config(platform="generic-linux"))],
                                 ["baseline", "post"])

    def test_actual_descriptor_idle_can_resolve_only_the_ambiguous_activity_question(self):
        import dataclasses
        data = fixed_sense()
        data[15] = 0x80

        class DescriptorQueue(Queue):
            def run(self, argv, **kwargs):
                if "--desc" in argv:
                    self.history.append(list(argv))
                    return self.command_finished(models.CommandResult(argv, 0, sense_hex(bytes([0x72,0,0,0,0,0,0,0]))),
                                                 self.command_started(argv))
                return super().run(argv, **kwargs)

        queue = DescriptorQueue([reply(mixed_sample()), reply(mixed_sample("core"))],
             sense=models.CommandResult(["sg_requests"], 0, sense_hex(data)))
        probe, dev = linux_discovery.Probe(queue), self.bound_target()
        probe._enrich(dev, verbose=False)
        self.assertIs(dev.selftest_active, False)
        self.assertEqual([item["format"] for item in probe.last_smart_query["activity"]], ["fixed", "descriptor"])
        self.assertTrue(probe.last_smart_query["activity"][0]["sksv"])
        self.assertEqual(plan_model.derive_policy(dev, models.Config()).profile, "hdd")

    def test_explicit_active_sense_never_tries_to_replace_activity_with_idle(self):
        sense = fixed_sense(2,4,9)
        queue = Queue([reply(mixed_sample()), reply(mixed_sample("core"))],
                      sense=models.CommandResult(["sg_requests"], 0, sense_hex(sense)))
        obj, _ = linux_discovery.Probe(queue).smart(self.bound_target())
        self.assertIs(disk_health.selftest_state(obj, "scsi")[0], True)
        self.assertFalse(any("--desc" in argv for argv in queue.history))

    def test_optional_defect_list_route_is_minimal_without_repeating_attribute_probe(self):
        old, core = self.query(5, 4, "extended"), self.query(5, 0, "core")
        for obj in (old, core):
            obj.pop("scsi_grown_defect_list")
        old["smartctl"]["output"].append("Read defect list (12) Failed: Defect list not found")
        queue = Queue([reply(old), reply(core), reply(core)])
        probe, dev = linux_discovery.Probe(queue), self.bound_target()
        probe.smart(dev)
        self.assertIn("-i", queue.history[1])
        self.assertNotIn("-a", queue.history[1])
        self.assertNotIn("-A", queue.history[1])
        self.assertFalse(probe.last_smart_issues, probe.last_smart_issues)
        probe.smart(dev)
        self.assertEqual(sum("-x" in argv for argv in queue.history), 1)
        self.assertEqual(sum("-i" in argv for argv in queue.history), 2)


class KernelAttribution(unittest.TestCase):
    def fixture(self):
        from disktest import storage_state
        dev = models.Device("/dev/sdz", "sdz", "240:0", protocol="scsi", diskseq="7",
            sys_path="/sys/devices/host6/target6:0:2/6:0:2:0/block/sdz", serial="SYNTHETIC")
        boot = "a"*32
        prefix = "sd 6:0:2:0: [sdz] tag#7 "
        records = [
            {"message": prefix + "Sense Key : Recovered Error [current]", "cursor": "c1", "monotonic_us": 1100000, "boot_id": boot},
            {"message": prefix + "Add. Sense: Defect list not found", "cursor": "c2", "monotonic_us": 1100010, "boot_id": boot}]
        cmd = {"command_id": "synthetic-observation-id", "argv": ["smartctl", "--json=o", "-x", dev.path],
               "kind": "captured", "complete": True, "actor_state": "terminated",
               "target_context": {"identity": dev.identity(), "diskseq": dev.diskseq, "major_minor": dev.major_minor,
                                  "path": dev.path, "binding": "observed-device"},
               "provenance": {"started_monotonic": 1.0, "finished_monotonic": 1.2}}
        return storage_state, dev, boot, records, cmd

    def test_exact_pair_and_command_epoch_are_distinct_from_causal_proof(self):
        storage, dev, boot, records, cmd = self.fixture()
        pair, = storage.scsi_diagnostic_pairs(records, dev, [cmd], boot)
        self.assertEqual(pair.attribution, "attribute-query-interval")
        unresolved, = storage.scsi_diagnostic_pairs(records, dev, [], boot)
        self.assertEqual(unresolved.attribution, "command-unresolved")
        self.assertFalse(unresolved.command_id)

    def test_interleaved_reused_tag_wrong_boot_or_real_fault_is_not_suppressed(self):
        storage, dev, boot, records, cmd = self.fixture()
        for edit in ("other-target", "tag", "late", "boot", "media", "additional"):
            with self.subTest(edit=edit):
                altered = copy.deepcopy(records)
                if edit == "other-target":
                    altered.insert(1, dict(altered[0], message="sd 1:0:0:0: [sda] tag#7 Sense Key : Medium Error [current]"))
                elif edit == "tag":
                    altered[1]["message"] = altered[1]["message"].replace("tag#7", "tag#8")
                elif edit == "late":
                    altered[1]["monotonic_us"] += 1000000
                elif edit == "boot":
                    altered[1]["boot_id"] = "b"*32
                elif edit == "media":
                    altered[1]["message"] = altered[1]["message"].replace("Defect list not found", "Unrecovered read error")
                elif edit == "additional":
                    altered[0]["message"] += "\nI/O error"
                self.assertFalse(storage.scsi_diagnostic_pairs(altered, dev, [cmd], boot))


class RecoveryRecordFieldScope(unittest.TestCase):
    def test_actual_information_only_sidecar_roundtrip(self):
        import dataclasses
        import io
        from pathlib import Path
        import stat
        import tempfile
        from disktest import journal, result_model, saved_settings, simulation, terminal_ui, runtime_errors
        ui = terminal_ui.UI("never", io.StringIO())
        runner = simulation.SimRunner("sata-hdd", ui)
        probe = simulation.SimProbe(runner, ui)
        target = probe.discover(runner.device.path, verbose=False)
        config = models.Config(simulate="sata-hdd", device=target.path, profile="inventory",
                               log_level="verbose", audited=True, allow_destructive=True, job_check="yes")
        with tempfile.TemporaryDirectory() as directory:
            log = journal.EvidenceLog(isolated=False)
            ui.log = log
            log.open(Path(directory) / "synthetic.log.txt", lambda _fd, info: stat.S_ISDIR(info.st_mode))
            try:
                writer = saved_settings.RecoveryJournal(log, runner, target, config, now=100)
                self.assertTrue(writer.checkpoint(stage="baseline", now=110), writer.failure_reason)
                record = saved_settings.parse_recovery_record(Path(writer.path).read_bytes(), target, now=120)
                self.assertEqual(record["plan_keys"], ["baseline", "post"])
                history = result_model.Outcome(stage_results=[{"key": "baseline", "status": "COMPLETE", "elapsed": 1.0}])
                self.assertTrue(writer.checkpoint("finished", "", history, now=121))
                record = saved_settings.parse_recovery_record(Path(writer.path).read_bytes(), target, now=122)
                self.assertEqual(record["stages"][0]["key"], "baseline")
                restored = saved_settings.restore_recovery_settings(config, target, record)
                self.assertFalse(restored.allow_destructive or restored.audited or restored.yes)
                self.assertEqual(restored.profile, "inventory")
                invalid = copy.deepcopy(record)
                invalid["plan_keys"] = ["made-up", "post"]
                with self.assertRaises(runtime_errors.CheckError):
                    saved_settings.restore_recovery_settings(config, target, invalid)
            finally:
                log.close()


class CompactFieldProjection(unittest.TestCase):
    def test_fresh_repeated_queries_keep_command_and_delta_not_raw_tables(self):
        import json
        from disktest import events
        stream = events.EventStream()
        observed = []
        stream.add_sink(lambda event: observed.append(event.as_dict()))
        stream.bind_target("synthetic")
        inventory = {"blockdevices": [{"name": "SYNTHETIC", "size": 1000, "model": "Inert fixture",
                                      "mountpoints": [None], "serial": "SANITIZED"}]}
        raw_smart = mixed_sample("core")
        body = ["Supplementary table row %d data" % i for i in range(50)]
        raw_smart["smartctl"]["output"] += body
        for index in range(10):
            for name, argv, obj in (("inventory", ["lsblk", "--json"], inventory),
                                    ("smart", ["smartctl", "--json=o", "-a", "/dev/SYNTHETIC"], raw_smart)):
                key = name+str(index)
                if name == "smart":
                    obj["local_time"] = {"time_t": index}
                    if index == 9:
                        obj["temperature"]["current"] = 45
                stream.start_command(key, argv, simulated=True, normal_visibility="hidden",
                                     presentation_purpose="Identity recheck")
                stream.native_bytes(key, "stdout", json.dumps(obj).encode())
                stream.close_stream(key, "stdout")
                stream.close_stream(key, "stderr")
                stream.finish_command(key, {"status": 0, "actor_state": "terminated"})
        verbose = "".join(events.project_events(observed, "verbose"))
        self.assertEqual(verbose.count("$ lsblk"), 10)
        self.assertEqual(verbose.count("$ smartctl"), 10)
        self.assertEqual(verbose.count("Supplementary table row 49"), 1)
        self.assertEqual(verbose.count("name: SYNTHETIC"), 1)
        self.assertIn("Changed decoded field: temperature", verbose)
        self.assertIn("45", verbose)
        self.assertIn("same decoded fields", verbose)
        self.assertEqual(sum(row["kind"] == "command.start" for row in observed), 20)

    def test_firmware_countdown_is_transient_in_all_human_file_modes(self):
        import io
        from disktest import events, terminal_ui
        ui = terminal_ui.UI("never", io.StringIO())
        rows = []
        ui.events.add_sink(lambda event: rows.append(event.as_dict()))
        for count in range(30, 0, -1):
            ui.progress("Firmware next poll in %d s" % count, transient=True)
        ui.events.emit("stage.terminal", {"attempted": True, "key": "short", "title": "Short firmware test",
                                      "status": "COMPLETE", "elapsed": 30})
        for level in ("concise", "normal", "verbose"):
            for history in ("append", "display"):
                output = "".join(events.project_events(rows, level, history))
                self.assertNotIn("Firmware next poll", output)
                self.assertIn("Short self-test passed", output)
        self.assertEqual(sum(row["payload"].get("layout") == "task_progress" for row in rows), 30)


class SelectiveScsiSsd(unittest.TestCase):
    """Two anonymized SSD shapes, including the omitted VERIFY role.

    Native SMART machine response is a constructed derivative, page text and
    sense use the observed C-locale formats. No physical command execution.
    """
    def target(self):
        d = device()
        d.media, d.rpm = "ssd", 0
        d.kernel_identity = {"serial": d.serial, "wwn": d.wwn}
        d.block_geometry = {"size": d.size, "logical": d.logical, "physical": d.physical, "ioctl_verified": True}
        return d

    def sample(self, counter=50):
        obj = capture("core")
        obj["rotation_rate"] = 0
        obj.pop("temperature", None)
        obj.pop("scsi_grown_defect_list", None)
        obj["scsi_error_counter_log"].pop("verify", None)
        ext = capture("extended")
        for key in ext:
            if key.startswith("scsi_sas_port_"):
                obj[key] = ext[key]
        obj["smartctl"]["output"] = [line for line in obj["smartctl"]["output"]
            if not line.strip().startswith(("Rotation Rate:", "Current Drive Temperature:", "Drive Trip Temperature:",
                                            "Elements in grown defect list:", "Non-medium error count:"))]
        obj["smartctl"]["output"] += ["Rotation Rate: Solid State Device", "Non-medium error count: %s" % counter]
        return obj

    def queue(self, samples, idle=True, page_status=0, verify=0, verify_sequence=None, log=None):
        class PageQueue(Queue):
            def run(inner, argv, **kwargs):
                if argv[0] == "sg_logs" or "--desc" in argv:
                    inner.history.append(list(argv))
                    status = 0
                    if "--page=0x10" in argv:
                        output = log.hex(" ")
                    elif "--desc" in argv and log is not None:
                        output = sense_hex(bytes.fromhex("72 00 00 00 00 00 00 12 02 06 00 00 80 00 00 00 03 02 00 00 80 04 00 00 00 00"))
                    elif "--desc" in argv:
                        output = sense_hex(bytes([0x72, 0, 0, 0, 0, 0, 0, 0])) if idle else sense_hex(data)
                    elif "--list" in argv:
                        output = "Supported log pages log page  [0x0]:\n" + "".join(
                            "  0x%02x        synthetic page\n" % page for page in (0,2,3,5,6,13,16,17,21,24))
                    elif "--page=0x05" in argv:
                        status = page_status
                        value = verify if verify_sequence is None else next(verify_sequence)
                        output = "Verify error counter log page  [0x5]\n  Total bytes processed = 100\n  Total uncorrected errors = %d\n" % value
                    elif "--page=0x0d" in argv:
                        output = "Temperature log page  [0xd]\n  Current temperature = 23 C\n  Reference temperature = 60 C\n"
                    else:
                        raise AssertionError(argv)
                    return inner.command_finished(models.CommandResult(argv, status, output), inner.command_started(argv))
                return super().run(argv, **kwargs)
        data = fixed_sense()
        data[15] = 0x80
        return PageQueue([reply(x) for x in samples], sense=models.CommandResult(["sg_requests"], 0, sense_hex(data)))

    def test_raw_current_self_test_page_resolves_only_a_correlated_zero_progress_pair(self):
        import struct
        sample = self.sample()
        sample["scsi_self_test_0"]["code"]["value"] = 1
        page = bytearray.fromhex("10 00 01 90")
        for index in range(1, 21):
            page += struct.pack(">HBB16x", index, 3, 16)
        page[8:12] = struct.pack(">BBH", 32, 96, 46014)
        for variant in ("match", "active", "wrong-hours", "wrong-page", "truncated", "malformed-later"):
            data = bytearray(page)
            if variant == "active":
                data[8] |= 15
            elif variant == "wrong-hours":
                data[11] ^= 1
            elif variant == "wrong-page":
                data[0] = 0x15
            elif variant == "truncated":
                data.pop()
            elif variant == "malformed-later":
                data[-17] = 7
            with self.subTest(variant=variant):
                queue = self.queue([sample], log=data)
                probe, target = linux_discovery.Probe(queue), self.target()
                probe._enrich(target, False)
                self.assertEqual(sum("--page=0x10" in a for a in queue.history), 1)
                self.assertIs(target.selftest_active, False if variant == "match" else
                              True if variant == "active" else None)
                self.assertFalse(any("-t" in a or a[0] in ("dd", "parted") for a in queue.history))
                if variant == "match":
                    self.assertIn("read", {s.key for s in plan_model.build_plan(target, models.Config())})
                elif variant != "active":
                    self.assertIn("H-IDLE", {f.code for f in target.admission_findings})

    def test_unknown_sas_endpoint_establishes_native_protocol_before_selected_pages(self):
        obj = self.sample()
        identity = copy.deepcopy(obj)
        queue = self.queue([identity, obj])
        probe, dev = linux_discovery.Probe(queue), self.target()
        dev.protocol, dev.smart_type = "unknown", ""
        probe._enrich(dev, False)
        self.assertFalse(probe.last_smart_issues, probe.last_smart_issues)
        self.assertEqual(queue.history[0], ["smartctl", "--json=o", "-i", dev.path])
        self.assertEqual(queue.history[1][:3], ["sg_logs", "--readonly", "--list"])
        self.assertEqual(dev.protocol, "scsi")
        self.assertIn("read", {step.key for step in plan_model.build_plan(dev, models.Config())})

    def test_unresolved_identity_does_not_guess_scsi_page_or_erase_error(self):
        obj = self.sample()
        obj["smartctl"]["exit_status"] = 2
        queue = self.queue([obj])
        probe, dev = linux_discovery.Probe(queue), self.target()
        dev.protocol, dev.smart_type = "unknown", ""
        probe._enrich(dev, False)
        self.assertTrue(probe.last_smart_issues)
        self.assertTrue(any("protocol evidence" in issue for issue in probe.last_smart_issues))
        self.assertEqual(len(queue.history), 1)
        self.assertEqual([step.key for step in plan_model.build_plan(dev, models.Config())], ["baseline", "post"])

    def test_both_ssd_shapes_resolve_only_with_actual_independent_idle(self):
        for counter in (50, 200):
            for idle in (True, False):
                with self.subTest(counter=counter, idle=idle):
                    obj = self.sample(counter)
                    queue = self.queue([obj, copy.deepcopy(obj)], idle)
                    probe, dev = linux_discovery.Probe(queue), self.target()
                    probe._enrich(dev, False)
                    plan = plan_model.build_plan(dev, models.Config(platform="generic-linux"))
                    self.assertEqual("read" in {step.key for step in plan}, idle, (dev.admission_findings, probe.last_smart_issues))
                    self.assertEqual(dev.selftest_active, False if idle else None)
                    self.assertEqual(dev.health["scsi_uncorrected_verify"], 0)
                    self.assertEqual(dev.health["temperature"], 23)
                    self.assertTrue(dev.health["scsi_grown_defect_not_requested"])
                    self.assertNotIn("scsi_grown_defect_list", dev.health)
                    self.assertFalse(any(set(argv) & {"-x", "-a", "-A"} for argv in queue.history if argv[0] == "smartctl"))
                    self.assertEqual(sum("--list" in argv for argv in queue.history), 1)
                    self.assertEqual(len(probe.last_smart_query["supplementary"]), 3)
                    # Fresh selected pages are read again, proven capability
                    # list is reused. Final/current evidence is never cached.
                    probe.smart(dev)
                    self.assertEqual(sum("--list" in argv for argv in queue.history), 1)
                    self.assertEqual(sum("--page=0x05" in argv for argv in queue.history), 2)
                    self.assertEqual(sum("--page=0x0d" in argv for argv in queue.history), 2)

    def test_real_counter_growth_and_failed_advertised_page_do_not_qualify(self):
        obj = self.sample()
        for failure in (True, False):
            with self.subTest(failure=failure):
                queue = self.queue([obj, copy.deepcopy(obj)], page_status=1 if failure else 0,
                                   verify_sequence=iter([0, 1]))
                probe, dev = linux_discovery.Probe(queue), self.target()
                probe._enrich(dev, False)
                if failure:
                    self.assertTrue(probe.last_smart_issues)
                    self.assertEqual([s.key for s in plan_model.build_plan(dev, models.Config(platform="generic-linux"))],
                                     ["baseline", "post"])
                else:
                    self.assertFalse(probe.last_smart_issues, probe.last_smart_issues)
                    _, issues = probe.smart(dev)
                    self.assertTrue(any("health changed" in issue for issue in issues), issues)
        queue = self.queue([self.sample(50), self.sample(51)])
        probe, dev = linux_discovery.Probe(queue), self.target()
        probe._enrich(dev, False)
        _, issues = probe.smart(dev)
        self.assertTrue(any("non-medium errors increased" in issue for issue in issues), issues)

    def test_selected_sas_link_history_growth_or_loss_remains_material(self):
        original = self.sample()
        changed = copy.deepcopy(original)
        changed["scsi_sas_port_0"]["phy_0"]["invalid_dword_count"] = 1
        before, after = health_observation.decode_health(original), health_observation.decode_health(changed)
        self.assertTrue(any("SAS PHY" in item and "changed" in item for item in disk_health.compare_health(before, after)[1]))
        self.assertTrue(any("nonzero SAS PHY" in item for item in disk_health.compare_health(after, dict(before, scsi_sas_phy_counters=None))[1]))
        queue = self.queue([original, changed])
        probe, dev = linux_discovery.Probe(queue), self.target()
        probe._enrich(dev, False)
        _, issues = probe.smart(dev)
        self.assertTrue(any("SAS PHY" in item for item in issues), issues)

    def test_selected_log_shape_decoder_rejects_wrong_page_duplicate_and_truncated(self):
        page = "Temperature log page  [0xd]\n  Current temperature = 23 C\n  Reference temperature = 60 C\n"
        for text, truncated in ((page.replace("0xd", "0x5"), False), (page + "  Current temperature = 30 C\n", False),
                                (page, True), (page.replace("23 C", "255 C"), False)):
            with self.subTest(text=text, truncated=truncated):
                result = models.CommandResult(["sg_logs"], 0, text, truncated=truncated)
                with self.assertRaises(ValueError):
                    health_observation.scsi_selected_log_metrics(13, result)
        actual = models.CommandResult(["sg_logs"], 0, page)
        self.assertEqual(health_observation.scsi_selected_log_metrics(13, actual), {"temperature": 23, "temperature_trip": 60})

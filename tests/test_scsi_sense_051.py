"""SCSI idle-state evidence: synthetic bytes and ordinary stdout child only."""
import io
import shlex
import sys
import unittest
from runner_fixtures import fixture_runner

from disktest import command_builders
from disktest import disk_health
from disktest import execution_flow
from disktest import linux_discovery
from disktest import models
from disktest import plan_model
from disktest import runtime_errors
from disktest import terminal_ui

from support.linux_probe import LinuxFixture
from support.scsi_sense import (
    SENSE_FIXTURE_SERIAL, SmartSenseRunner, completed_scsi_json, empty_scsi_json,
    fixed_sense, install_sense_fixture, sense_hex,
)


class ScsiSenseStateTests(unittest.TestCase):
    def result(self, data=None, **kwargs):
        values = {"stdout": sense_hex(fixed_sense() if data is None else data)}
        values.update(kwargs)
        return models.CommandResult(["sg_requests", "--hex", "--maxlen=252", "/dev/FAKE-NOT-OPENED"],
                                values.pop("returncode", 0), **values)

    def test_current_fixed_and_descriptor_clean_are_idle_not_completion(self):
        for data in (fixed_sense(), bytes([0x72, 0, 0, 0, 0, 0, 0, 0])):
            for ascii_column in (False, True):
                with self.subTest(data=data, ascii_column=ascii_column):
                    state, explanation = disk_health.scsi_sense_state(self.result(stdout=sense_hex(data, ascii_column)))
                    self.assertIs(state, False)
                    self.assertIn("no completion result", explanation)

    def test_active_fixed_and_descriptor_need_no_progress_percentage(self):
        for data in (fixed_sense(2, 4, 9), bytes([0x72, 2, 4, 9, 0, 0, 0, 0])):
            self.assertIs(disk_health.scsi_sense_state(self.result(data))[0], True)

    def test_transport_errors_and_uncaptured_outputs_cannot_be_idle(self):
        for changes in ({"returncode": 1}, {"returncode": -9}, {"returncode": False},
                        {"timed_out": True}, {"interrupted": True}, {"truncated": True},
                        {"stderr": "Request Sense failed"}, {"stdout": ""}, {"stdout": "00 " * 3000}):
            with self.subTest(changes=changes):
                self.assertIsNone(disk_health.scsi_sense_state(self.result(**changes))[0])

    def test_skipped_stopped_or_unsettled_request_cannot_prove_idle(self):
        for change in (dict(skipped=True), dict(stalled=True), dict(stop_kind="timeout"),
                       dict(actor_state="running"), dict(actor_state="not-launched"),
                       dict(cleanup_causes=[{"reason": "unresolved worker"}])):
            with self.subTest(change=change):
                observation = disk_health.scsi_activity_observation(self.result(**change))
                self.assertIsNone(observation.running)
                self.assertFalse(observation.complete)
        observed = disk_health.scsi_activity_observation(self.result(actor_state="terminated"))
        self.assertIs(observed.running, False)
        self.assertTrue(observed.complete)

    def test_partial_sense_key_specific_value_cannot_establish_idle(self):
        for length in (16, 17):
            data = fixed_sense()
            data[7] = length - 8
            data[15] = 0x80
            for padding in (False, True):
                with self.subTest(length=length, padding=padding):
                    reply = data if padding else data[:length]
                    observation = disk_health.scsi_activity_observation(self.result(reply))
                    self.assertIsNone(observation.running)
                    self.assertFalse(observation.complete)
            with self.subTest(length=length, path="discovery"), LinuxFixture() as fixture:
                install_sense_fixture(fixture, sense=data[:length])
                device = fixture.probe.discover("sdz", verbose=False)
                activity = fixture.probe.last_smart_query["activity_result"]
                self.assertIsNone(activity["running"])
                self.assertFalse(activity["complete"])
                self.assertIn("H-IDLE", {finding.code for finding in device.admission_findings})
                policy = plan_model.derive_policy(device, models.Config())
                self.assertEqual(policy.profile, "inventory")
                for step in ("short", "zero"):
                    self.assertIn("H-IDLE", policy.blocked[step])
                self.assertFalse(any("-t" in argv for argv in fixture.runner.history))
        for length in (14, 15, 16, 17):
            data = fixed_sense()
            data[7] = length - 8
            self.assertIs(disk_health.scsi_activity_observation(self.result(data[:length])).running, False)
        complete = fixed_sense()
        complete[15] = 0x80
        observation = disk_health.scsi_activity_observation(self.result(complete))
        self.assertTrue(observation.complete)
        self.assertTrue(observation.sksv)
        self.assertEqual(observation.progress_value, 0)
        self.assertIsNone(observation.running)

    def test_sense_errors_deferred_and_invalid_formats_remain_unknown(self):
        for key, asc, ascq in ((1, 0, 0), (2, 4, 1), (6, 0x29, 0), (0, 0x5d, 0), (3, 0x11, 0)):
            with self.subTest(key=key, asc=asc):
                self.assertIsNone(disk_health.scsi_sense_state(self.result(fixed_sense(key, asc, ascq)))[0])
        for code in (0, 0x71, 0x73, 0x7f):
            data = fixed_sense()
            data[0] = code
            self.assertIsNone(disk_health.scsi_sense_state(self.result(data))[0])

    def test_incomplete_overflow_or_extra_nonzero_data_remain_unknown(self):
        fixtures = [fixed_sense()[:7], fixed_sense()[:13], fixed_sense()[:17],
                    fixed_sense() + b"\x01", bytes([0x72, 0, 0, 0, 0x80, 0, 0, 0]),
                    bytes([0x72, 0, 0, 0, 0, 0, 0, 1, 0])]
        short_header = fixed_sense()
        short_header[7] = 4
        fixtures.append(short_header)
        flags = fixed_sense()
        flags[2] |= 0x20
        fixtures.append(flags)
        for data in fixtures:
            with self.subTest(data=data):
                self.assertIsNone(disk_health.scsi_sense_state(self.result(data))[0])
        self.assertIs(disk_health.scsi_sense_state(self.result(fixed_sense() + bytes(14)))[0], False)

    def test_progress_descriptors_never_misreported_as_idle(self):
        data = fixed_sense()
        data[15] = 0x80
        self.assertIsNone(disk_health.scsi_sense_state(self.result(data))[0])
        for descriptor in (2, 0x0a):
            data = bytes([0x72, 0, 0, 0, 0, 0, 0, 2, descriptor, 0])
            self.assertIsNone(disk_health.scsi_sense_state(self.result(data))[0])

    def test_fixed_overflow_and_descriptor_reserved_fields_are_unknown(self):
        data = fixed_sense()
        data[2] = 0x10  # SDAT_OVFL, not a clean NO SENSE value
        self.assertIsNone(disk_health.scsi_sense_state(self.result(data))[0])
        for index, value in ((0, 0xf2), (1, 0x10), (4, 1), (5, 1), (6, 1)):
            with self.subTest(index=index, value=value):
                data = bytearray([0x72, 0, 0, 0, 0, 0, 0, 0])
                data[index] = value
                self.assertIsNone(disk_health.scsi_sense_state(self.result(data))[0])

    def test_hex_framing_must_be_complete_and_unambiguous(self):
        good = sense_hex(fixed_sense())
        fixtures = [good.replace(" 10 ", " 20 "), good + good,
                    good.replace("70", "GG", 1), good.replace(" 00 ", " 01 ", 1),
                    "warning: extra text\n" + good, good.replace("70", "700", 1),
                    good.replace("     ", " ", 1), good + " 12     00\n",
                    sense_hex(fixed_sense(), True).replace("p...", "xxxx", 1)]
        for text in fixtures:
            with self.subTest(text=text):
                self.assertIsNone(disk_health.scsi_sense_state(self.result(stdout=text))[0])

    def test_validated_ascii_cannot_inject_bytes(self):
        text = sense_hex(fixed_sense(), True)
        self.assertIs(disk_health.scsi_sense_state(self.result(stdout=text))[0], False)
        self.assertIsNone(disk_health.scsi_sense_state(self.result(stdout=text.replace("p", "70", 1)))[0])

    def test_ordinary_subprocess_fixture_through_real_runner(self):
        runner = fixture_runner(terminal_ui.UI("never", io.StringIO()))
        result = runner.run([sys.executable, "-c", "import sys;sys.stdout.write(%r)" % sense_hex(fixed_sense())], timeout=5)
        self.assertIs(disk_health.scsi_sense_state(result)[0], False)
        self.assertEqual(len(runner.history), 1)


class ScsiEmptyLogQualificationTests(unittest.TestCase):
    def obj(self):
        return empty_scsi_json()

    def test_exact_successful_empty_history_qualifies_only_for_idle_probe(self):
        obj = self.obj()
        self.assertTrue(disk_health.scsi_empty_selftest_log(obj))
        obj["scsi_self_test_status"] = {"in_progress": False}
        self.assertTrue(disk_health.scsi_empty_selftest_log(obj))

    def test_missing_malformed_failed_or_non_scsi_sources_do_not_qualify(self):
        fixtures = [None, [], {}, {"smartctl": None}]
        for code in (None, False, 4, 8, "0"):
            obj = self.obj()
            obj["smartctl"]["exit_status"] = code
            fixtures.append(obj)
        for protocol in ("ATA", "NVME", None):
            obj = self.obj()
            obj["device"]["protocol"] = protocol
            fixtures.append(obj)
        for obj in fixtures:
            with self.subTest(obj=obj):
                self.assertFalse(disk_health.scsi_empty_selftest_log(obj))

    def test_active_or_contradictory_history_never_qualifies(self):
        for extra in ({"scsi_self_test_0": {}}, {"scsi_self_test_1": {"result": {"value": 15}}},
                      {"scsi_self_test_status": {"in_progress": True}},
                      {"scsi_self_test_status": {"in_progress": 0}},
                      {"scsi_self_test_status": {"in_progress": False, "completion_percent": 90}},
                      {"scsi_self_test_status": None}):
            obj = self.obj()
            obj.update(extra)
            self.assertFalse(disk_health.scsi_empty_selftest_log(obj))
        for line in ("Self-test execution status: 75% of test remaining", "Warning: log response is incomplete",
                     "Request Sense failed", "No Self-tests have been logged"):
            obj = self.obj()
            obj["smartctl"]["output"].append(line)
            self.assertFalse(disk_health.scsi_empty_selftest_log(obj))

    def test_absence_of_record_or_fuzzy_text_is_not_empty_log_evidence(self):
        for lines in ([], [""], ["No self-tests have been logged"], ["No Self-tests have been logged."],
                      ["No Self-tests have been logged", None], "No Self-tests have been logged"):
            obj = self.obj()
            obj["smartctl"]["output"] = lines
            self.assertFalse(disk_health.scsi_empty_selftest_log(obj))

    def test_warning_messages_and_bad_health_are_not_ignored(self):
        for messages in ([{"string": "Read failed", "severity": "warning"}], {}, None):
            obj = self.obj()
            obj["smartctl"]["messages"] = messages
            self.assertFalse(disk_health.scsi_empty_selftest_log(obj))
        for passed in (False, 1, None, "true"):
            obj = self.obj()
            obj["smart_status"]["passed"] = passed
            self.assertFalse(disk_health.scsi_empty_selftest_log(obj))


class ScsiSenseProbeIntegrationTests(unittest.TestCase):
    def device(self):
        return models.Device("/dev/FAKE-NOT-OPENED", protocol="scsi", smart_type="scsi",
                             serial=SENSE_FIXTURE_SERIAL)

    def test_empty_history_runs_one_sense_query_on_exact_selected_endpoint(self):
        runner = SmartSenseRunner()
        device = self.device()
        obj, issues = linux_discovery.Probe(runner).smart(device)
        self.assertEqual(runner.history, [command_builders.smart_command(device),
                         ["sg_requests", "--hex", "--maxlen=252", device.path]])
        self.assertEqual(issues, [])
        self.assertIs(obj["_disktest_scsi_sense"]["running"], False)
        running, record, summary = disk_health.selftest_state(obj, "scsi")
        self.assertIs(running, False)
        self.assertIsNone(record)
        self.assertIn("No previous self-test record", summary)

    def test_completed_record_needs_separate_current_idle_proof(self):
        runner = SmartSenseRunner(completed_scsi_json())
        running, record, _ = disk_health.selftest_state(runner.obj, "scsi")
        self.assertIsNone(running)
        self.assertIs(record[0], True)  # Historical result is preserved, not current activity.
        obj, issues = linux_discovery.Probe(runner).smart(self.device())
        self.assertEqual(issues, [])
        self.assertEqual(len(runner.history), 2)
        self.assertEqual(runner.history[-1], ["sg_requests", "--hex", "--maxlen=252", self.device().path])
        self.assertIs(disk_health.selftest_state(obj, "scsi")[0], False)
        self.assertEqual(disk_health.selftest_state(obj, "scsi")[1], record)

    def test_unknown_or_malformed_history_does_not_trigger_idle_probe(self):
        for extra in ({}, {"scsi_self_test_0": {}},
                      {"scsi_self_test_0": {"result": {"value": 8}, "code": {"value": 1}}}):
            runner = SmartSenseRunner()
            runner.obj["smartctl"]["output"] = ["No supported self-test log was returned"]
            runner.obj.update(extra)
            obj, _ = linux_discovery.Probe(runner).smart(self.device())
            self.assertEqual(len(runner.history), 1)
            self.assertNotIn("_disktest_scsi_sense", obj)
            self.assertIsNone(disk_health.selftest_state(obj, "scsi")[0])

    def test_old_success_record_cannot_hide_active_or_missing_sense(self):
        for data, missing, expected in ((fixed_sense(2, 4, 9), False, True),
                                        (fixed_sense(6, 0x29, 0), False, None),
                                        (fixed_sense(), True, None)):
            with self.subTest(missing=missing, expected=expected):
                runner = SmartSenseRunner(completed_scsi_json(), data, missing=missing)
                obj, _ = linux_discovery.Probe(runner).smart(self.device())
                running, record, _ = disk_health.selftest_state(obj, "scsi")
                self.assertIs(running, expected)
                self.assertIs(record[0], True)

    def test_active_native_structured_or_log_state_dominates_old_success(self):
        for mode in ("native", "structured", "record"):
            runner = SmartSenseRunner(completed_scsi_json())
            runner.obj["_disktest_scsi_sense"] = {"running": False, "summary": "FORGED IDLE"}
            if mode == "native":
                runner.obj["smartctl"]["output"].append("Self-test execution status: 80% of test remaining")
            elif mode == "structured":
                runner.obj["scsi_self_test_status"] = {"in_progress": True, "completion_percent": 20}
            else:
                runner.obj["scsi_self_test_0"]["result"]["value"] = 15
            with self.subTest(mode=mode):
                obj, _ = linux_discovery.Probe(runner).smart(self.device())
                self.assertIs(disk_health.selftest_state(obj, "scsi")[0], True)
                self.assertEqual(len(runner.history), 1)

    def test_historical_status_bits_remain_visible_after_current_sense_check(self):
        for code in (32, 64, 128):
            runner = SmartSenseRunner(completed_scsi_json(), code=code)
            runner.obj["smartctl"]["exit_status"] = code
            obj, issues = linux_discovery.Probe(runner).smart(self.device())
            self.assertIs(disk_health.selftest_state(obj, "scsi")[0], False)
            self.assertEqual(len(runner.history), 2)
            for message in disk_health.smart_exit_bits(code):
                self.assertIn(message, issues)

    def test_failed_or_warning_smart_query_never_triggers_idle_query(self):
        for code in (2, 4, 8, 16, 64):
            with self.subTest(code=code):
                runner = SmartSenseRunner(code=code)
                runner.obj["smartctl"]["exit_status"] = code
                obj, issues = linux_discovery.Probe(runner).smart(self.device())
                # 0.6 investigates an unexplained status4 with one core query;
                # a still-failed core cannot authorize the idle/activity gate.
                self.assertEqual(len(runner.history), 2 if code == 4 else 1)
                self.assertFalse(any(argv[0] == "sg_requests" for argv in runner.history))
                self.assertNotIn("_disktest_scsi_sense", obj)
                self.assertTrue(issues)
        runner = SmartSenseRunner()
        runner.obj["smartctl"]["output"].append("Warning: incomplete history")
        obj, issues = linux_discovery.Probe(runner).smart(self.device())
        self.assertEqual(len(runner.history), 1)
        self.assertIn("native warning requires review", issues)

    def test_missing_sg_requests_is_actionable_and_cannot_imply_idle(self):
        runner = SmartSenseRunner(missing=True)
        obj, issues = linux_discovery.Probe(runner).smart(self.device())
        self.assertEqual(len(runner.history), 1)
        self.assertIsNone(disk_health.selftest_state(obj, "scsi")[0])
        self.assertTrue(any("sg_requests from sg3-utils" in item for item in issues))

    def test_untrusted_json_idle_witness_and_argv_are_removed(self):
        runner = SmartSenseRunner(missing=True)
        runner.obj["_disktest_scsi_sense"] = {"running": False, "summary": "FORGED IDLE"}
        runner.obj["_disktest_smart_argv"] = ["FORGED", "COMMAND"]
        obj, issues = linux_discovery.Probe(runner).smart(self.device())
        self.assertNotIn("_disktest_scsi_sense", obj)
        self.assertIsNone(disk_health.selftest_state(obj, "scsi")[0])
        self.assertEqual(obj["_disktest_smart_argv"], runner.history[0])
        self.assertNotIn("FORGED", str(obj))

    def test_actual_active_sense_replaces_forged_idle_and_stale_witness_expires(self):
        runner = SmartSenseRunner(sense=fixed_sense(2, 4, 9))
        runner.obj["_disktest_scsi_sense"] = {"running": False, "summary": "FORGED"}
        probe = linux_discovery.Probe(runner)
        obj, _ = probe.smart(self.device())
        self.assertIs(disk_health.selftest_state(obj, "scsi")[0], True)
        runner.missing = True
        obj, issues = probe.smart(self.device())
        self.assertNotIn("_disktest_scsi_sense", obj)
        self.assertIsNone(disk_health.selftest_state(probe.last_smart, "scsi")[0])

    def test_unknown_or_failed_sense_never_supplies_idle_witness(self):
        for sense in (fixed_sense(6, 0x29, 0), fixed_sense()[:7]):
            runner = SmartSenseRunner(sense=sense)
            obj, issues = linux_discovery.Probe(runner).smart(self.device())
            self.assertIsNone(disk_health.selftest_state(obj, "scsi")[0])
            self.assertTrue(any("SCSI idle state unresolved" in item for item in issues))
        runner = SmartSenseRunner()
        original = runner.run
        def failure(argv, **kwargs):
            if argv[0] == "sg_requests":
                runner.history.append(list(argv))
                return models.CommandResult(argv, 2, sense_hex(fixed_sense()), stderr="sense ioctl failed")
            return original(argv, **kwargs)
        runner.run = failure
        obj, issues = linux_discovery.Probe(runner).smart(self.device())
        self.assertIsNone(disk_health.selftest_state(obj, "scsi")[0])

    def test_interrupted_sense_aborts_the_fresh_query_without_stale_result(self):
        for change in ({"timed_out": True}, {"interrupted": True}, {"returncode": -9}):
            runner = SmartSenseRunner()
            original = runner.run
            def interrupted(argv, **kwargs):
                if argv[0] == "sg_requests":
                    values = {"returncode": 0, "stdout": sense_hex(fixed_sense())}
                    values.update(change)
                    return models.CommandResult(argv, **values)
                return original(argv, **kwargs)
            runner.run = interrupted
            probe = linux_discovery.Probe(runner)
            probe.last_smart = {"_disktest_scsi_sense": {"running": False}}
            with self.assertRaises(runtime_errors.Cancelled):
                probe.smart(self.device())
            self.assertEqual(probe.last_smart, {})

    def test_native_evidence_source_is_actual_smart_argv_not_sense_probe(self):
        runner = SmartSenseRunner()
        device = self.device()
        probe = linux_discovery.Probe(runner)
        obj, _ = probe.smart(device)
        execution = execution_flow.Execution(device, models.Config(), runner, probe)
        runner.ui.output = "verbose"
        execution.present_smart(obj, "Captured source")
        text = runner.ui.stream.getvalue()
        self.assertIn("Source: captured response from this earlier query", text)
        self.assertIn("earlier query — " + shlex.join(runner.history[0]), text)
        self.assertNotIn("earlier query — " + shlex.join(runner.history[1]), text)
        self.assertEqual(len(runner.history), 2)

    def test_real_discovery_and_revalidation_accept_supported_clean_empty_history(self):
        with LinuxFixture() as fixture:
            install_sense_fixture(fixture)
            device = fixture.probe.discover("sdz")
            self.assertEqual(device.reasons, [])
            self.assertEqual(device.protocol, "scsi")
            queries = [argv for argv in fixture.runner.history if argv[0] == "sg_requests"]
            self.assertEqual(queries, [["sg_requests", "--hex", "--maxlen=252", "/dev/sdz"]])
            self.assertIn("NO SENSE", device.selftest_source)
            fixture.probe.revalidate(device)
            queries = [argv for argv in fixture.runner.history if argv[0] == "sg_requests"]
            self.assertEqual(len(queries), 2)

    def test_discovery_missing_or_unknown_sense_is_a_policy_hold(self):
        for sense, missing, needle in ((None, True, "sg_requests"),
                                       (fixed_sense(6, 0x29, 0), False, "unresolved")):
            with self.subTest(needle=needle), LinuxFixture() as fixture:
                install_sense_fixture(fixture, sense, missing)
                device = fixture.probe.discover("sdz")
                policy = plan_model.derive_policy(device, models.Config())
                self.assertTrue(any(needle in reason for reason in policy.reasons), policy.reasons)
                self.assertEqual(policy.profile, "inventory")
                with self.assertRaises(runtime_errors.CheckError):
                    fixture.probe.revalidate(device)

    def test_observed_active_test_is_waitable_but_cannot_authorize_overlap(self):
        with LinuxFixture() as fixture:
            install_sense_fixture(fixture, fixed_sense(2, 4, 9))
            device = fixture.probe.discover("sdz")
            policy = plan_model.derive_policy(device, models.Config())
            self.assertIs(device.selftest_active, True)
            self.assertEqual(policy.profile, "hdd")
            self.assertTrue(any("wait for completion" in note for note in policy.notes))
            with self.assertRaisesRegex(runtime_errors.CheckError, "no overlapping workload"):
                fixture.probe.revalidate(device)
            self.assertFalse(set(row[0] for row in fixture.runner.history) &
                             {"dd", "fio", "parted", "mkfs.ext4", "blkdiscard"})
            self.assertFalse(any(row[0] == "wipefs" and "--all" in row
                                 for row in fixture.runner.history))

    def test_idle_empty_history_after_test_start_cannot_become_completed_test(self):
        for history in (empty_scsi_json(), completed_scsi_json()):
            with self.subTest(history=history), LinuxFixture() as fixture:
                install_sense_fixture(fixture)
                fixture.smart.update(history)
                device = fixture.probe.discover("sdz")
                config = models.Config(self_test="short", max_temperature=None)
                execution = execution_flow.Execution(device, config, fixture.runner, fixture.probe)
                with self.assertRaisesRegex(runtime_errors.CheckError, "no fresh result"):
                    execution.run_selftest("short")
                starts = [argv for argv in fixture.runner.history if argv[0] == "smartctl" and "-t" in argv]
                self.assertEqual(len(starts), 1)
                self.assertNotIn("Fresh short self-test completed successfully", fixture.runner.ui.stream.getvalue())

    def test_active_sense_with_old_success_record_blocks_start(self):
        with LinuxFixture() as fixture:
            install_sense_fixture(fixture, fixed_sense(2, 4, 9))
            fixture.smart.update(completed_scsi_json())
            device = fixture.probe.discover("sdz")
            execution = execution_flow.Execution(device, models.Config(self_test="short"), fixture.runner, fixture.probe)
            with self.assertRaisesRegex(runtime_errors.CheckError, "active"):
                execution.run_selftest("short")
            self.assertFalse(any(argv[0] == "smartctl" and "-t" in argv for argv in fixture.runner.history))

    def test_own_running_test_from_sense_is_polled_until_fresh_completion(self):
        with LinuxFixture() as fixture:
            install_sense_fixture(fixture)
            fixture.smart.update(completed_scsi_json())
            original = fixture.runner.run
            phase = {"started": False, "polls": 0}
            def run(argv, **kwargs):
                if argv[0] == "smartctl" and "-t" in argv:
                    phase["started"] = True
                    fixture.runner.history.append(list(argv))
                    return fixture.runner.capture_fixture(models.CommandResult(argv, 0, "Synthetic test accepted\n"))
                if argv[0] == "smartctl" and phase["started"]:
                    phase["polls"] += 1
                    if phase["polls"] >= 2:
                        fixture.smart["scsi_self_test_0"]["power_on_time"]["hours"] = 78
                if argv[0] == "sg_requests" and phase["started"] and phase["polls"] == 1:
                    fixture.runner.history.append(list(argv))
                    return fixture.runner.capture_fixture(models.CommandResult(argv, 0, sense_hex(fixed_sense(2, 4, 9))))
                return original(argv, **kwargs)
            fixture.runner.run = run
            device = fixture.probe.discover("sdz")
            execution = execution_flow.Execution(device, models.Config(self_test="short"), fixture.runner, fixture.probe)
            execution.run_selftest("short")
            self.assertEqual(phase["polls"], 2)
            self.assertEqual(execution._stage_proof["predicate"], "fresh-firmware-result")
            self.assertEqual(execution._stage_proof["details"]["requested_kind"], "short")
            self.assertEqual(sum(argv[0] == "smartctl" and "-t" in argv for argv in fixture.runner.history), 1)

    def test_malformed_reserved_history_stays_unknown_with_clean_local_witness(self):
        for result in (None, {}, {"value": 8}, {"value": 14}, {"value": 16}, {"value": True}):
            obj = completed_scsi_json()
            obj["scsi_self_test_0"]["result"] = result
            obj["_disktest_scsi_sense"] = {"running": False, "summary": "Clean current sense"}
            self.assertIsNone(disk_health.selftest_state(obj, "scsi")[0])

    def test_idle_witness_does_not_convert_failed_record_to_success(self):
        obj = completed_scsi_json()
        obj["scsi_self_test_0"]["result"]["value"] = 7
        obj["_disktest_scsi_sense"] = {"running": False, "summary": "Clean current sense"}
        running, record, _ = disk_health.selftest_state(obj, "scsi")
        self.assertIs(running, False)
        self.assertIs(record[0], False)


if __name__ == "__main__":
    unittest.main()

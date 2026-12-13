"""Independent bounded-recovery oracles. Synthetic commands only."""
import json
import unittest

from disktest_core import models, simulation
from support.workflow import session


LOCATION = 1536 * 1024 * 1024


def read_span(argv):
    """Independent fixture decoder for supported synthetic data commands."""
    fields = dict(a.lstrip("-").split("=", 1) for a in argv[1:] if "=" in a)
    if argv[0] == "dd" and fields.get("of") == "/dev/null":
        return int(fields.get("skip", 0)), int(fields["count"])
    if argv[0] == "fio" and fields.get("rw") == "read" and fields.get("verify") == "0":
        return int(fields["offset"]), int(fields["size"])
    return None


class ReadFaultRunner(simulation.SimRunner):
    """Fail one requested read while independent health stays clean."""
    persistent = False
    mixed = False
    short = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.read_attempts = []
        self.failures = 0

    def fault_at_location(self):
        return not self.failures or self.persistent

    def _run(self, argv, **kwargs):
        span = read_span(argv)
        if span is not None:
            self.read_attempts.append(span)
            start, length = span
            hits = start <= LOCATION < start + length
            if hits and self.fault_at_location():
                self.failures += 1
                self.history.append(list(argv))
                provenance = self.command_started(argv)
                self.dispatch_entered(argv, provenance.command_id)
                if self.short:
                    error = ""
                else:
                    error = ("dd: error reading '%s': Input/output error\n" % next(x[3:] for x in argv if x.startswith("if=")) if argv[0] == "dd"
                             else "fio: io_u error on file %s: Input/output error: read offset=%d\n" %
                             (next(x.split("=", 1)[1] for x in argv if x.startswith("--filename=")), LOCATION))
                if self.mixed:
                    error += "transport error: connection reset\n"
                amount = LOCATION - start
                result = models.CommandResult(list(argv), 0 if self.short else 1, stderr=error)
                if argv[0] == "dd":
                    result.stderr += "%d bytes (synthetic) copied, 1 s\n" % amount
                else:
                    result.stdout = json.dumps({"jobs": [{"error": 0 if self.short else 5,
                        "read": {"io_bytes": amount}, "write": {"io_bytes": 0}}]})
                return self.command_finished(result, provenance)
        return super()._run(argv, **kwargs)


class PersistentRead(ReadFaultRunner):
    persistent = True


class MixedRead(ReadFaultRunner):
    mixed = True


class ShortRead(ReadFaultRunner):
    short = True


class RecoveryWorkflowTests(unittest.TestCase):
    def test_transient_hpe_full_read_reproves_extent_with_stability(self):
        out, runner, text, workflow = session("hpe-hdd", runner_class=ReadFaultRunner)
        self.assertEqual(out.disposition, "pass", text[-3000:])
        self.assertEqual(out.coverage["read"], [(0, workflow.device.size)])
        self.assertIn("read", out.completed)
        self.assertEqual(runner.failures, 1)
        self.assertGreaterEqual(sum(a <= LOCATION < a + n for a, n in runner.read_attempts), 4)
        self.assertFalse(any("if=/dev/zero" in a for a in runner.history))
        self.assertTrue(any(f["state"] == "resolved" and f["events"][-1].get("evidence", {}).get("remedy")
                            == "incident-read-recovery" for f in out.findings))

    def test_status_zero_short_read_has_no_credit_until_reproved(self):
        out, runner, text, workflow = session("hpe-hdd", runner_class=ShortRead)
        self.assertEqual(out.disposition, "pass", text[-3000:])
        self.assertEqual(out.coverage["read"], [(0, workflow.device.size)])
        self.assertGreaterEqual(len(runner.read_attempts), 4)

    def test_persistent_ambiguous_error_is_held_and_bounded(self):
        out, runner, _, workflow = session("hpe-hdd", runner_class=PersistentRead)
        self.assertNotEqual(out.disposition, "pass")
        self.assertIn("read", out.required_missing)
        self.assertFalse(out.media_failed)
        self.assertFalse(any("if=/dev/zero" in a for a in runner.history))
        self.assertLessEqual(len(runner.read_attempts), 65)
        # Historical samples can cover the affected bytes. Only this stage's
        # current read interval union can establish its principal obligation.
        accepted = sum(hi - lo for lo, hi in workflow.evidence.stage_current_ranges("read", "read"))
        self.assertLess(accepted, workflow.device.size)
        self.assertGreater(accepted, workflow.device.size - 16 * 1024 * 1024)
        from disktest_core import reporting
        self.assertNotIn("full logical read complete", reporting.readback_description(out, workflow.device, workflow.required_steps))
        self.assertIn("post", out.completed)
        self.assertIn("read:limited", out.completed)

    def test_stop_and_noninteractive_ask_do_not_launch_replacement(self):
        for mode in ("stop", "ask"):
            with self.subTest(mode=mode):
                out, runner, _, _ = session("hpe-hdd", runner_class=ReadFaultRunner, recovery=mode)
                self.assertNotEqual(out.disposition, "pass")
                self.assertIn("read", out.required_missing)
                self.assertEqual(len(runner.read_attempts), 1)

    def test_mixed_path_fault_never_becomes_clean_pass(self):
        out, runner, _, _ = session("hpe-hdd", runner_class=MixedRead)
        self.assertNotEqual(out.disposition, "pass")
        self.assertIn("read", out.required_missing)
        self.assertFalse(any("if=/dev/zero" in a for a in runner.history))

    def test_preserving_plan_never_acquires_write_permission(self):
        out, runner, _, _ = session("hpe-hdd", runner_class=ReadFaultRunner, preserve_data=True)
        self.assertFalse(any("if=/dev/zero" in a or a[0] == "fio" and "--rw=write" in a for a in runner.history))
        self.assertIn("read", out.completed)
        self.assertNotEqual(out.disposition, "pass")


class BudgetOracleTests(unittest.TestCase):
    def test_round_and_time_limits_charge_overlapping_regions_and_write_cap(self):
        from disktest_core import incidents, runtime_errors
        now = [100.0]
        cfg = models.Config(fault_rounds=3, fault_write_rounds=8, fault_incident_seconds=15,
                            fault_regions=2, fault_total_seconds=12)
        budget = incidents.Budget(cfg, clock=lambda: now[0])
        first = budget.incident("epoch", 4096, 8192, 65536)
        with budget.investigation(first):
            for _ in range(3):
                budget.charge(first, write=True)
                budget.request(first, 60)
                now[0] += 1
            self.assertFalse(budget.available(first))
        again = budget.incident("epoch", 8192, 8192, 65536)
        self.assertIs(again, first)
        self.assertEqual(again.rounds, 3)
        self.assertEqual(again.writes, 3)
        self.assertFalse(budget.available(again))
        second = budget.incident("epoch", 32768, 4096, 65536)
        with budget.investigation(second):
            budget.charge(second)
            now[0] += 9
            self.assertEqual(budget.remaining(second), 0)
            with self.assertRaises(runtime_errors.CheckError):
                budget.request(second, 1)

    def test_zero_optional_rounds_is_restrictive(self):
        from disktest_core import incidents
        b = incidents.Budget(models.Config(fault_rounds=0))
        i = b.incident("epoch", 0, 4096, 8192)
        self.assertFalse(b.available(i))

    def test_recovery_settings_keep_explicit_new_limits_as_selections_only(self):
        from disktest_core import saved_settings, runtime_errors
        cfg = models.Config(fault_rounds=0, fault_write_rounds=0)
        settings = saved_settings.recovery_settings(cfg)
        restored, _, _ = saved_settings._validated_recovery_settings(settings, "0.9.0-rc.10")
        self.assertEqual(restored["fault_rounds"], 0)
        self.assertNotIn("allow_destructive", restored)
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings._validated_recovery_settings(settings, "0.9.0-rc.9")
        settings["fault_limits"]["fault_rounds"] = 11
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings._validated_recovery_settings(settings, "0.9.0-rc.10")


class ReadAdmissionTests(unittest.TestCase):
    """Alter settled native output before the runner records its evidence."""

    def test_malformed_original_or_confirmation_does_not_start_more_reads(self):
        for occurrence in (1, 2):
            for damage in ("missing", "overrun", "earlier-overrun"):
                with self.subTest(occurrence=occurrence, damage=damage):
                    class Damaged(ShortRead):
                        def command_finished(self, result, provenance, *args, **kwargs):
                            span = read_span(result.argv)
                            if span and len(self.read_attempts) == occurrence:
                                self.altered_backend = result.argv[0]
                                large = "%d bytes copied, 1 s\n" % (span[1] + 1)
                                result.stderr = {"missing": "missing transfer statistics\n",
                                                 "overrun": large,
                                                 "earlier-overrun": large + "512 bytes copied, 1 s\n"}[damage]
                            return super().command_finished(result, provenance, *args, **kwargs)

                    out, runner, _, workflow = session("hpe-hdd", runner_class=Damaged)
                    self.assertEqual(runner.altered_backend, "dd")
                    self.assertEqual(out.disposition, "error-incomplete")
                    self.assertFalse(out.media_failed)
                    self.assertIn("read", out.required_missing)
                    self.assertEqual(len(runner.read_attempts), occurrence)
                    self.assertFalse(workflow.evidence.stage_current_ranges("read", "read"))
                    self.assertFalse(any("if=/dev/zero" in a for a in runner.history))

    def test_untrustworthy_fio_short_compare_never_borrows_full_write_or_later_reads(self):
        from test_rc10_stage_recovery import StageFaultRunner
        for read, written, error in ((None, 0, 0), (False, 0, 0), (0, 512, 0), (0, 0, 5), (2**62, 0, 0)):
            with self.subTest(read=read, written=written, error=error):
                class Damaged(StageFaultRunner):
                    fault = "short"
                    comparisons = 0

                    def command_finished(self, result, provenance, *args, **kwargs):
                        if "--verify=pattern" in result.argv:
                            self.comparisons += 1
                            if self.comparisons == 1:
                                result.stdout = json.dumps({"jobs": [{"error": error,
                                    "read": {"io_bytes": read}, "write": {"io_bytes": written}}]})
                        return super().command_finished(result, provenance, *args, **kwargs)

                out, runner, _, workflow = session("sas-hdd", runner_class=Damaged, full_compare=True)
                self.assertEqual(runner.comparisons, 1)
                self.assertNotEqual(out.disposition, "pass")
                self.assertIn("compare", out.required_missing)
                self.assertFalse(workflow.evidence.stage_current_ranges("compare", "compare"))
                self.assertEqual(sum("if=/dev/zero" in a for a in runner.history), 1)


class ReadAttributionTests(unittest.TestCase):
    def test_field_ssd_geometries_recover_without_omitting_selective_health(self):
        from test_field_08 import CATALOG
        # Derive only geometry/protocol from the anonymized field catalogue.
        # Healthy simulated endpoints and the transient EIO are test inputs.
        cases = {(r["protocol"], r["logical_bytes"], r["physical_bytes"])
                 for r in CATALOG["cases"] if r["conditional_current_plan"]["profile"] == "ssd"}
        self.assertEqual(cases, {("ata", 512, 512), ("ata", 512, 4096), ("ata", 512, 8192),
                                ("nvme", 512, 512), ("scsi", 512, 4096)})
        for protocol, logical, physical in sorted(cases | {("nvme", 4096, 4096), ("scsi", 512, 512)}):
            scenario = {"ata": "sata-ssd", "scsi": "hpe-ssd",
                        "nvme": "nvme-4kn" if logical == 4096 else "nvme-ssd"}[protocol]
            for runner_type in (ReadFaultRunner, ShortRead):
                with self.subTest(shape=(protocol, logical, physical), fault=runner_type.__name__):
                    class FieldShape(runner_type):
                        def __init__(self, *args):
                            super().__init__(*args)
                            self.device.physical = physical
                            self.device.block_geometry.update(physical=physical)

                    out, runner, text, workflow = session(scenario, runner_class=FieldShape)
                    self.assertEqual((workflow.device.protocol, workflow.device.logical), (protocol, logical))
                    self.assertEqual(runner.failures, 1)
                    self.assertEqual(out.disposition, "pass", text[-1100:])
                    self.assertEqual(workflow.evidence.stage_current_ranges("read", "read"),
                                     ((0, workflow.device.size),))
                    self.assertFalse(out.media_failed)
                    self.assertFalse(any("if=/dev/zero" in argv for argv in runner.history))
                    resolved = [row["events"][-1]["evidence"] for row in out.findings
                                if row["state"] == "resolved" and
                                row["events"][-1].get("evidence", {}).get("remedy") == "incident-read-recovery"]
                    self.assertEqual(len(resolved), 1)
                    self.assertEqual(len(set(resolved[0]["health_ids"])), 2)
                    self.assertEqual(len(set(resolved[0]["stable_ids"])), 3)

    def test_wrong_file_direction_offset_or_job_never_recovers_via_structured_errno(self):
        for defect in ("endpoint", "mixed-file", "direction", "outside", "job-file"):
            with self.subTest(defect=defect):
                class Foreign(ReadFaultRunner):
                    def command_finished(self, result, provenance, *args, **kwargs):
                        if read_span(result.argv) and result.returncode:
                            assert result.argv[0] == "fio"
                            wrong = result.stderr.replace(self.device.path, "/dev/OTHER-SYNTHETIC")
                            if defect == "job-file":
                                doc = json.loads(result.stdout)
                                doc["jobs"][0]["job options"] = {"filename": "/dev/OTHER-SYNTHETIC"}
                                result.stdout = json.dumps(doc)
                            else:
                                result.stderr = {"endpoint": wrong, "mixed-file": result.stderr + wrong,
                                    "direction": result.stderr.replace("read offset", "write offset"),
                                    "outside": result.stderr.replace(str(LOCATION), str(self.device.size))}[defect]
                        return super().command_finished(result, provenance, *args, **kwargs)

                out, runner, _, workflow = session("sata-ssd", runner_class=Foreign)
                self.assertEqual(runner.failures, 1)
                self.assertNotEqual(out.disposition, "pass")
                self.assertFalse(out.media_failed)
                self.assertIn("read", out.required_missing)
                self.assertFalse(workflow.evidence.stage_current_ranges("read", "read"))
                self.assertEqual(len(runner.read_attempts), 1)

    def test_inconsistent_fio_extent_or_effect_cannot_be_laundered_by_a_retry(self):
        # Exercise a nonzero terminal errno, a status-zero short read and
        # apparent full success. Keep every later command entirely healthy.
        defects = {
            "offset": lambda j, a, n: j.update({"job options": {"offset": str(a + 512)}}),
            "size": lambda j, a, n: j.update({"job options": {"size": str(n // 2)}}),
            "overrun": lambda j, a, n: j["read"].update(io_bytes=n + 512),
            "write": lambda j, a, n: j["write"].update(io_bytes=512),
            "trim": lambda j, a, n: j.update(trim={"io_bytes": 512}),
            "boolean": lambda j, a, n: j["read"].update(io_bytes=True),
            "missing": lambda j, a, n: j.pop("read"),
            "negative": lambda j, a, n: j["write"].update(io_bytes=-1),
            "drop": lambda j, a, n: j["read"].update(drop_ios=3),
            "write-count": lambda j, a, n: j["write"].update(total_ios=1),
            "write-kib": lambda j, a, n: j["write"].update(io_kbytes=8192),
            "trim-kib": lambda j, a, n: j.update(trim={"io_bytes": 0, "io_kbytes": 1024}),
            "name": lambda j, a, n: j.update(jobname="foreign-job"),
            "buffered": lambda j, a, n: j.update({"job options": {"direct": "0"}}),
            "parallel": lambda j, a, n: j.update({"job options": {"numjobs": "2"}}),
            "time-based": lambda j, a, n: j.update({"job options": {"time_based": "1"}}),
            "continued": lambda j, a, n: j.update(total_err=1),
            "earlier-error": lambda j, a, n: j.update(first_error=5),
        }
        for factory in (ReadFaultRunner, ShortRead, simulation.SimRunner):
            for defect, alter in defects.items():
                with self.subTest(source=factory.__name__, defect=defect):
                    class Inconsistent(factory):
                        probes = 0

                        def command_finished(self, result, provenance, *args, **kwargs):
                            span = read_span(result.argv)
                            if span and result.argv[0] == "fio":
                                self.probes += 1
                                if self.probes == 1:
                                    document = json.loads(result.stdout)
                                    alter(document["jobs"][0], *span)
                                    result.stdout = json.dumps(document)
                            return super().command_finished(result, provenance, *args, **kwargs)

                    out, runner, _, workflow = session("sata-ssd", runner_class=Inconsistent)
                    self.assertNotEqual(out.disposition, "pass")
                    self.assertFalse(out.media_failed)
                    self.assertEqual(runner.probes, 1)
                    self.assertIn("read", out.required_missing)
                    self.assertFalse(workflow.evidence.stage_current_ranges("read", "read"))

    def test_reported_kibibytes_truncate_and_failed_reads_can_issue_io_without_returning_bytes(self):
        from disktest_core import command_output, runtime_errors
        for size, kib in ((512, 0), (1536, 1), (4096, 4)):
            good = {"io_bytes": size, "io_kbytes": kib, "total_ios": size // 512}
            job = {"error": 0, "read": good, "write": {"io_bytes": 0, "total_ios": 0}, "first_error": 0, "total_err": 0}
            self.assertEqual(command_output.fio_job_counts({"jobs": [job]}), (0, size, 0))
            for field, value in (("io_kbytes", kib + 1), ("io_kbytes", False), ("total_ios", 0), ("total_ios", -1)):
                bad = dict(job, read=dict(good, **{field: value}))
                with self.subTest(size=size, field=field, value=value), self.assertRaises(runtime_errors.CheckError):
                    command_output.fio_job_counts({"jobs": [bad]})
        job = {"error": 5, "read": {"io_bytes": 0, "total_ios": 1}, "write": {"io_bytes": 0}}
        self.assertEqual(command_output.fio_job_counts({"jobs": [job]}), (5, 0, 0))

    def test_explicit_fio_verification_options_must_match_the_claimed_stage(self):
        from disktest_core import command_builders, command_output, runtime_errors
        target = models.Device(path="/synthetic", size=8192, logical=512, physical=4096)
        for mode in ("sample", "compare", "read"):
            argv, length = command_builders.fio_commands(target, target.path, 4096, 4096, mode)[0]
            actual = dict(a[2:].split("=", 1) for a in argv[1:] if a.startswith("--") and "=" in a)
            fields = ("filename", "offset", "size", "rw", "verify", "verify_pattern", "do_verify", "end_fsync")
            options = {key: actual[key] for key in fields if key in actual}
            job = {"job options": options, "error": 0, "trim": {"io_bytes": 0},
                   "read": {"io_bytes": length}, "write": {"io_bytes": length if mode == "sample" else 0}}
            result = models.CommandResult(argv, 0, stdout=json.dumps({"jobs": [job]}))
            data = command_output.parse_fio_result(result)
            self.assertEqual(command_builders.fio_coverage(data, length, mode)[0], length)
            for field in ("verify", "verify_pattern", "do_verify", "end_fsync"):
                if field not in options:
                    continue
                with self.subTest(mode=mode, field=field):
                    bad = dict(options, **{field: "0xFF" if field == "verify_pattern" else
                                          "pattern" if mode == "read" else "0"})
                    result.stdout = json.dumps({"jobs": [dict(job, **{"job options": bad})]})
                    with self.assertRaises(runtime_errors.CheckError):
                        command_output.parse_fio_result(result)

    def test_smart_health_query_matches_only_reviewed_complete_read_profiles(self):
        from disktest_core.command_builders import recovery_health_query
        prefix = ["smartctl", "--json=o"]
        fields = ["-i", "-H", "-l", "error", "-l", "selftest"]
        endpoint = "/dev/SYNTHETIC"
        suffix = ["-d", "scsi", endpoint]
        for extra in ([], ["-l", "background"], ["-l", "sasphy"], ["-l", "background", "-l", "sasphy"]):
            self.assertTrue(recovery_health_query(prefix + fields + extra + suffix, "scsi", (endpoint,)))
        for args in (fields[:-2] + suffix, fields + ["-t", "short"] + suffix, ["-H"] + suffix,
                     fields + ["-d", "ata", endpoint], fields + ["/dev/OTHER"], ["-x", "--test=long", endpoint]):
            self.assertFalse(recovery_health_query(prefix + args, "scsi", (endpoint,)))
        self.assertFalse(recovery_health_query(prefix + fields + suffix, "ata", (endpoint,)))

    def test_valid_terminal_job_cannot_contradict_its_owned_successful_read(self):
        class WrongSuccess(simulation.SimRunner):
            def command_finished(self, result, provenance, *args, **kwargs):
                if read_span(result.argv) and result.argv[0] == "fio":
                    doc = json.loads(result.stdout)
                    doc["global options"] = {"filename": "/dev/OTHER"}
                    result.stdout = json.dumps(doc)
                return super().command_finished(result, provenance, *args, **kwargs)

        out, _, _, workflow = session("sata-ssd", runner_class=WrongSuccess)
        self.assertNotEqual(out.disposition, "pass")
        self.assertIn("read", out.required_missing)
        self.assertFalse(workflow.evidence.stage_current_ranges("read", "read"))


class ChallengeContinuityTests(unittest.TestCase):
    def run_series(self, series):
        class Scheduled(ReadFaultRunner):
            attempts = 0

            def fault_at_location(self):
                self.attempts += 1
                return series[self.attempts - 1:self.attempts] == "F"

        outcome, runner, _, workflow = session("hpe-hdd", runner_class=Scheduled)
        self.assertFalse(outcome.internal_errors)
        self.assertIn("post", outcome.completed)
        self.assertFalse(any("if=/dev/zero" in argv for argv in runner.history))
        return outcome, runner, workflow

    def test_late_relapse_retains_both_independently_verified_siblings(self):
        outcome, runner, workflow = self.run_series("FSSF")
        self.assertNotEqual(outcome.disposition, "pass")
        self.assertNotIn("read", outcome.completed)
        self.assertEqual(runner.attempts, 4)
        self.assertEqual(workflow.evidence.stage_current_ranges("read", "read"),
                         ((0, LOCATION), (LOCATION + 4194304, workflow.device.size)))
        self.assertIn("read", outcome.required_missing)
        self.assertEqual(workflow.fault_budget.regions[0].trend, "relapse")

    def test_early_relapse_cannot_be_erased_by_a_run_of_identical_retries(self):
        outcome, _, workflow = self.run_series("FSF")
        self.assertNotEqual(outcome.disposition, "pass")
        self.assertIn("read", outcome.required_missing)
        self.assertEqual(workflow.fault_budget.regions[0].trend, "relapse")

    def test_clean_challenge_has_a_separate_receipt_between_confirmations(self):
        outcome, runner, workflow = self.run_series("F")
        self.assertEqual(outcome.disposition, "pass")
        proof, = [event["evidence"] for finding in outcome.findings for event in finding["events"]
                  if event.get("evidence", {}).get("remedy") == "incident-read-recovery"]
        order = [row["command_id"] for row in runner.observations]
        self.assertEqual(len(set(proof["stable_ids"])), 3)
        self.assertLess(order.index(proof["stable_ids"][2]), order.index(proof["separation_id"]))
        self.assertLess(order.index(proof["separation_id"]), order.index(proof["challenge_id"]))
        self.assertNotIn(proof["challenge_id"], proof["stable_ids"])
        self.assertEqual(workflow.fault_budget.regions[0].trend, "stable-candidate")

    def test_failure_after_three_exact_confirmations_is_observed(self):
        outcome, runner, workflow = self.run_series("FSSSF")
        self.assertEqual(runner.attempts, 5)
        self.assertEqual(workflow.fault_budget.regions[0].trend, "relapse")
        self.assertIn("read", outcome.required_missing)
        self.assertNotEqual(outcome.disposition, "pass")

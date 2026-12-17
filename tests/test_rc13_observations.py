"""Disagreeing reports and missing replies on one real execution path, simulated devices only."""
import copy
import gc
import json
import unittest
from unittest.mock import patch

from disktest import admission, completion_actions, dispatch, execution_flow, linux_discovery, plan_model, recovery_control, simulation
from support.workflow import environment


def inject(result, fault):
    if fault in ("deadline", "blank", "partial", "stderr", "truncated", "cleanup"):
        result.stdout = "{" if fault == "partial" else ""
        if fault == "deadline":
            result.timed_out = result.interrupted = True
            result.stop_kind, result.returncode = "timeout", -15
        elif fault == "stderr":
            result.stderr = "Input/output error"
        elif fault == "truncated":
            result.truncated = True
        elif fault == "cleanup":
            result.cleanup_causes = ("unsettled",)
        return
    obj = json.loads(result.stdout)
    if fault in ("health", "health-command", "health-identity"):
        obj["smart_status"]["passed"] = False
        result.returncode = 12 if fault == "health-command" else 8
        if fault == "health-identity":
            obj["serial_number"] += "-OTHER"
    elif fault in ("pending", "crc"):
        ident, count = (197, 4) if fault == "pending" else (199, 1)
        raw = next(row["raw"] for row in obj["ata_smart_attributes"]["table"] if row["id"] == ident)
        raw.update(value=count, string=str(count))
    elif fault == "native":
        obj["smartctl"]["output"].append("Read SMART Data failed: Input/output error")
    elif fault == "contradiction":
        obj["smartctl"]["output"].append("SMART overall-health self-assessment test result: FAILED")
    elif fault == "prediction":
        obj["smartctl"]["output"].append("SMART Health Status: FAILURE PREDICTION THRESHOLD EXCEEDED")
    elif fault == "non-medium":
        from disktest import health_observation
        count = health_observation.decode_health(obj)["scsi_non_medium_errors"]
        obj["smartctl"]["output"] = [line for line in obj["smartctl"]["output"]
                                     if not line.lower().startswith("non-medium error count")]
        obj["smartctl"]["output"].append("Non-medium error count: %d" % (count + 1))
    elif fault == "history":
        obj["smartctl"]["output"].append("# 1  Extended offline    Completed: read failure")
    elif fault == "diagnostic":
        result.stderr = "Input/output error"
    elif fault == "message":
        obj["smartctl"]["messages"] = [{"severity": "error", "string": "Read SMART Data failed: Input/output error"}]
    elif fault == "identity":
        obj["serial_number"] += "-OTHER"
    elif fault == "active":
        obj["ata_smart_data"]["self_test"]["status"] = {"value": 246, "remaining_percent": 60}
    elif fault in ("threshold", "command"):
        result.returncode = 16 if fault == "threshold" else 4
    elif fault == "warm":
        obj["temperature"]["current"] = 71
    else:
        raise AssertionError(fault)
    obj["smartctl"]["exit_status"] = result.returncode
    result.stdout = json.dumps(obj)


def exercise(*, first="", final=(), surface="skip", profile="sata-hdd", during="", fault="", **settings):
    class Reports(simulation.SimRunner):
        queries = 0

        def command_finished(self, result, provenance):
            query = result.argv[:2] == ["smartctl", "--json=o"]
            if query:
                self.queries += 1
                if self.queries == 1:
                    self.query_ids = []
                self.query_ids.append(provenance.command_id)
            if (query and during and not getattr(self, "changed", False)
                    and during in (self.queries, getattr(self, "phase", "intake"), self.ui.presentation_purpose)):
                self.changed = True
                inject(result, fault)
            if (query and during == "after-gpt-label" and any("mklabel" in argv for argv in self.history)):
                self.changed = True
                inject(result, fault)
            if (getattr(getattr(self, "flow", None), "active_step", None)
                    and self.flow.active_step.key == "post" and result.argv[:2] == ["smartctl", "--json=o"]):
                if self.ui.presentation_purpose == "Final health read":
                    self.reports.append(tuple(result.argv))
                    if len(self.reports) <= len(final):
                        inject(result, final[len(self.reports) - 1])
                elif first and not self.injected:
                    self.injected = True
                    inject(result, first)
            return super().command_finished(result, provenance)

    def discover(probe, reference, verbose=True):
        # Use production health enrichment without consulting native sysfs.
        current = copy.deepcopy(probe.runner.device)
        current.sys_path = ""
        probe._enrich(current, verbose)
        admission.normalize_admission_findings(current)
        return current

    class Order(execution_flow.Execution):
        def gate(self):
            self.runner.phase = getattr(self.active_step, "key", "initial") + "-gate"
            try:
                return super().gate()
            finally:
                self.runner.phase = ""

        def refresh_partitions(self):
            self.runner.phase = self.active_step.key
            try:
                return super().refresh_partitions()
            finally:
                self.runner.phase = ""

        def pending_parent_state(self):
            # RC13's paired read-only teardown snapshots replace the second
            # notification. Inject at the same independent health opportunity.
            self.runner.phase = self.active_step.key
            try:
                return super().pending_parent_state()
            finally:
                self.runner.phase = ""

    offers = []
    with patch.object(simulation.SimProbe, "_discover", discover), patch(
            "subprocess.Popen", side_effect=AssertionError("unexpected native command")):
        flow = Order(*environment(profile, Reports, surface_action=surface, **settings))
        runner = flow.runner
        runner.phase = ""
        runner.flow, runner.reports, runner.injected = flow, [], False
        dispatch = flow.recovery.dispatch

        def collect(route, *args, **kwargs):
            if route.kind in ("smart-deadline", "smart-empty"):
                gc.collect()
            return dispatch(route, *args, **kwargs)

        def preview(current):
            offers.append(bool(completion_actions.live_preview(current)))

        with patch.object(flow.recovery, "dispatch", collect), patch.object(completion_actions, "review_live", preview):
            out = flow.execute()
        if during:
            assert runner.changed
        if first:
            assert runner.injected
        return out, flow, any(offers)


class DiscoveryEvidence(unittest.TestCase):
    def test_scsi_counter_increase_holds_setup_and_still_retains_final_health(self):
        out, flow, offer = exercise(profile="hpe-ssd", surface="read",
                                    during="after-gpt-label", fault="non-medium")
        self.assertEqual(out.disposition, "hold")
        self.assertFalse(out.media_failed or out.internal_errors or offer)
        self.assertNotIn("prepare", out.completed)
        self.assertIn("post", out.completed)
        self.assertTrue(any("mklabel" in argv for argv in flow.runner.history))
        self.assertFalse(any("mkpart" in argv for argv in flow.runner.history))
        findings = [finding for finding in out.findings if finding["category"] == "scsi-non-medium"]
        self.assertEqual(len(findings), 1)
        values = findings[0]["evidence"]
        self.assertEqual(values["after"], values["before"] + 1)

    def test_every_health_query_in_an_eligible_order_has_consequences(self):
        # Derive positions from the clean fixture, never the expected grade.
        clean, flow, offer = exercise()
        self.assertEqual(clean.disposition, "pass-fast")
        self.assertTrue(offer)
        self.assertGreater(flow.runner.queries, 2)
        for position in range(1, flow.runner.queries + 1):
            for fault in ("health", "pending", "crc", "diagnostic"):
                with self.subTest(position=position, fault=fault):
                    out, _, offer = exercise(during=position, fault=fault)
                    self.assertFalse(offer or out.disposition.startswith("pass") or out.internal_errors)
                    if fault in ("health", "pending"):
                        self.assertEqual(out.disposition, "fail-drive")
                    else:
                        self.assertFalse(out.media_failed)
                        if fault == "crc" and position > 1:
                            self.assertTrue(out.path_fault)

    def test_investigation_retains_the_initial_smart_refusal_and_its_comparison(self):
        # A reset is first visible in the second observation. An otherwise
        # successful JSON report with a native I/O diagnostic is itself disputed.
        for action, changed, observed in (("crc", 1, 2), ("diagnostic", 2, 2), ("diagnostic", 3, 3)):
            with self.subTest(action=action, query=changed):
                out, flow, offered = exercise(during=changed, fault=action)
                self.assertFalse(offered or out.mutation_attempted or out.media_failed or out.internal_errors)
                self.assertFalse(out.disposition.startswith("pass"))
                self.assertTrue(flow.evidence.current_post())
                ids = flow.runner.query_ids
                self.assertGreater(len(ids), observed)
                source = ids[observed - 1]
                self.assertEqual(flow._stopped_command.provenance.command_id, source)
                self.assertEqual([r.original_command for r in flow.recovery.routes.values()
                                  if r.kind == "investigation"], [source])
                finding, = [f for f in out.findings if f["category"] == "health-admission"]
                self.assertEqual(finding["source_observation_ids"], [source])
                self.assertEqual(finding["evidence"]["intake_command_id"], ids[0])
                self.assertEqual(finding["state"], "unresolved")
                self.assertNotIn("stdout", finding["evidence"])

    def test_only_a_verified_preflight_dispute_explains_unstarted_work(self):
        for action, query in (("crc", 1), ("diagnostic", 2), ("diagnostic", 3)):
            with self.subTest(action=action, query=query):
                out, flow, offered = exercise(during=query, fault=action)
                self.assertEqual(out.disposition, "blocked-requirements")
                self.assertEqual(out.completed, ["post"])
                self.assertEqual(set(out.required_missing), flow.required_steps - {"post"})
                self.assertFalse(offered or out.mutation_attempted or out.media_failed)
                self.assertFalse(any(a[0] == "smartctl" and "-t" in a for a in flow.runner.history))
                ledger = flow.evidence
                def reassess():
                    return ledger.assess(flow.required_steps, flow.policy.profile,
                        reviewed=plan_model.approved_procedure(flow.base_config)).disposition
                self.assertEqual(reassess(), "blocked-requirements")
                dispute, = ledger._findings
                ids = flow.runner.query_ids
                for wrong in (ids[-1], "missing", flow._stopped_command.provenance.command_id):
                    with patch.dict(dispute["evidence"], intake_command_id=wrong):
                        self.assertEqual(reassess(), "error-incomplete")
                for field in ("partial_io_unknown", "mutation_attempted"):
                    with patch.object(out, field, True):
                        self.assertEqual(reassess(), "error-incomplete")
                with patch.object(flow.runner, "internal_actor", "unsettled"):
                    self.assertEqual(reassess(), "error-incomplete")
                out.failures.append("Independent failure")
                self.assertEqual(reassess(), "error-incomplete")

    def test_linux_preflight_preserves_a_hard_warning_before_consumer_inspection(self):
        with patch.object(simulation.SimProbe, "_revalidate", linux_discovery.Probe._revalidate), patch.object(
                simulation.SimProbe, "_check_idle_consumers", side_effect=AssertionError("unexpected inspection")):
            for fault in ("diagnostic", "identity"):
                with self.subTest(fault=fault):
                    out, flow, offered = exercise(during=2, fault=fault)
                    self.assertEqual(out.disposition, "stopped-unsafe")
                    self.assertFalse(out.mutation_attempted or out.media_failed or out.completed or offered or out.internal_errors)
                    self.assertFalse(flow.recovery.routes)
                    rows = [f for f in out.findings if f["category"] == "health-admission"]
                    if fault == "diagnostic":
                        self.assertEqual(flow._stopped_command.provenance.command_id, flow.runner.query_ids[1])
                        self.assertEqual(rows[0]["source_observation_ids"], [flow.runner.query_ids[1]])
                        self.assertEqual(rows[0]["evidence"]["intake_command_id"], flow.runner.query_ids[0])
                        self.assertFalse(any("exclusively eligible" in msg for msg in out.failures))
                        view = flow.ui.stream.getvalue()
                        self.assertIn("Input/output error", view)
                        self.assertIn("Check SMART access", view)
                        self.assertNotIn("Current target/ownership is unresolved", view)
                    else:
                        self.assertEqual(rows, [])

    def test_disappearing_attributable_defect_at_intake_still_blocks_writes(self):
        out, flow, offer = exercise(during="intake", fault="pending")
        self.assertEqual(out.disposition, "fail-drive")
        self.assertFalse(out.mutation_attempted or offer or out.internal_errors)
        self.assertFalse(any(a[0] in ("parted", "mkfs.ext4") or a[0] == "fio" and any(
            arg.startswith("--filename=") for arg in a) for a in flow.runner.history))

    def test_health_rejection_is_retained_before_admission_denial(self):
        for phase in ("Pre-work health recheck", "Health recheck", "short-gate", "front-gate", "teardown-gate"):
            for fault in ("health", "health-identity"):
                with self.subTest(phase=phase, fault=fault):
                    out, flow, offer = exercise(during=phase, fault=fault)
                    self.assertEqual(out.media_failed, fault == "health")
                    self.assertEqual(out.disposition, "fail-drive" if fault == "health" else "stopped-unsafe")
                    self.assertFalse(offer or out.internal_errors)

    def test_firmware_seen_immediately_before_work_stops_without_a_software_fault(self):
        for phase in ("Pre-work health recheck", "Health recheck"):
            with self.subTest(phase=phase):
                out, flow, offer = exercise(during=phase, fault="active")
                self.assertFalse(out.mutation_attempted or out.media_failed or offer)
                self.assertFalse(any(a[0] == "smartctl" and "-t" in a for a in flow.runner.history))
                self.assertEqual(out.disposition, "stopped-unsafe")

    def test_partition_refresh_cannot_drop_health_or_activity(self):
        for key in ("prepare", "teardown"):
            for fault in ("health", "pending", "crc", "diagnostic", "active", "health-identity"):
                with self.subTest(key=key, fault=fault):
                    out, flow, offer = exercise(during=key, fault=fault)
                    self.assertFalse(out.disposition.startswith("pass") or offer or out.internal_errors)
                    if fault in ("pending", "health"):
                        self.assertTrue(out.media_failed)
                    elif fault == "crc":
                        self.assertTrue(out.path_fault)
                    elif fault in ("active", "health-identity"):
                        self.assertTrue(out.stopped_unsafe)
                        self.assertFalse(out.media_failed)
                    self.assertNotIn("tail", out.completed)
                    if key == "prepare":
                        self.assertFalse(any(a[0] == "mkfs.ext4" or a[0] == "fio" and any(
                            arg.startswith("--filename=") for arg in a) for a in flow.runner.history))

    def test_warm_refresh_and_historical_rows_do_not_grant_or_remove_credit(self):
        for fault in ("warm", "history"):
            out, flow, offer = exercise(during="prepare", fault=fault)
            self.assertEqual(out.disposition, "pass-fast")
            self.assertTrue(offer and flow.evidence.current_post())


class PairedReports(unittest.TestCase):
    def test_failure_order_cannot_decide_fast_or_full_or_allow_retry(self):
        for surface in ("skip", "auto"):
            for fault in ("health", "pending", "crc"):
                for location in ({"first": fault}, {"final": (fault,)}):
                    with self.subTest(surface=surface, location=location):
                        out, flow, offer = exercise(surface=surface, **location)
                        self.assertEqual(out.disposition, "error-connection" if fault == "crc" else "fail-drive")
                        self.assertEqual(out.media_failed, fault != "crc")
                        self.assertFalse(offer)
                        self.assertTrue(flow.evidence.current_post())
                        self.assertEqual(out.final_health["passed"], location != {"final": ("health",)})
                        self.assertEqual(len(flow.runner.reports), 1)
                        proof = flow.evidence._stages["post"]
                        self.assertGreaterEqual(len(set(proof["source_observation_ids"])), 2)
                        if "first" in location:
                            self.assertIn("Earlier adverse evidence still applies", flow.ui.stream.getvalue())

    def test_missing_command_evidence_and_threshold_are_never_clean(self):
        for fault in ("threshold", "command"):
            for location in ({"first": fault}, {"final": (fault,)}):
                with self.subTest(location=location):
                    out, _, offer = exercise(**location)
                    self.assertFalse(out.disposition.startswith("pass"))
                    self.assertFalse(offer)

    def test_replacement_and_competing_firmware_stop_both_orders(self):
        for fault in ("identity", "active"):
            for location in ({"first": fault}, {"final": (fault,)}):
                with self.subTest(location=location):
                    out, _, offer = exercise(**location)
                    self.assertEqual(out.disposition, "stopped-unsafe")
                    self.assertFalse(out.media_failed or offer)

    def test_activity_is_not_lost_when_another_observation_is_missing(self):
        for missing in (("partial",), ("deadline",) * 3):
            with self.subTest(missing=missing):
                out, flow, offer = exercise(first="active", final=missing)
                self.assertTrue(out.stopped_unsafe)
                self.assertFalse(offer or out.media_failed)
                self.assertEqual(out.disposition, "stopped-unsafe")
                self.assertFalse(flow.runner.reports)

    def test_mixed_health_failure_requires_current_attribution_in_either_position(self):
        for fault in ("health-command", "health-identity"):
            for location in ({"first": fault}, {"final": (fault,)}):
                with self.subTest(location=location):
                    out, _, offer = exercise(**location)
                    self.assertEqual(out.media_failed, fault == "health-command")
                    self.assertEqual(out.disposition, "fail-drive" if fault == "health-command" else "stopped-unsafe")
                    self.assertFalse(offer)

    def test_explicit_native_conflict_cannot_be_hidden_by_successful_json(self):
        for fault in ("native", "contradiction", "diagnostic", "message"):
            for location in ({"first": fault}, {"final": (fault,)}, {"final": ("blank", fault)}):
                with self.subTest(location=location):
                    out, _, offer = exercise(**location)
                    self.assertFalse(out.disposition.startswith("pass") or offer or out.media_failed)
        out, _, offer = exercise(first="history", final=("history",))
        self.assertEqual(out.disposition, "pass-fast")
        self.assertTrue(offer)

    def test_current_scsi_failure_prediction_cannot_disappear(self):
        for location in ({"first": "prediction"}, {"final": ("prediction",)}):
            with self.subTest(location=location):
                out, _, offer = exercise(profile="sas-hdd", **location)
                self.assertFalse(offer or out.disposition.startswith("pass") or out.internal_errors)

    def test_selective_scsi_rejection_in_either_report(self):
        for location in ({"first": "health"}, {"final": ("health",)}):
            with self.subTest(location=location):
                out, _, offer = exercise(profile="hpe-ssd", **location)
                self.assertEqual(out.disposition, "fail-drive")
                self.assertFalse(offer)

    def test_healthy_or_temperature_only_does_not_close_live_choice(self):
        for first in ("", "warm"):
            out, _, offer = exercise(first=first)
            self.assertEqual(out.disposition, "pass-fast")
            self.assertTrue(offer)


class SettledRead(unittest.TestCase):
    def test_final_launch_budget_excludes_guard_time(self):
        run = recovery_control.RecoveryController.run
        charged = []

        def delayed(owner, route, argv, before_launch=None, **options):
            if route.kind not in dispatch.HEALTH_REPEATS:
                return run(owner, route, argv, before_launch, **options)
            native = owner.runner.run

            def gate():
                before_launch()
                clock.monotonic.return_value = 10.98

            def observe(command, **kwargs):
                if command == argv:
                    charged.append(kwargs["timeout"])
                return native(command, **kwargs)

            route.deadline_monotonic = 11.0
            with patch.object(owner.runner, "run", observe), patch.object(recovery_control, "time") as clock:
                clock.monotonic.return_value = 10.0
                return run(owner, route, argv, gate, **options)

        with patch.object(recovery_control.RecoveryController, "run", delayed):
            out, _, _ = exercise(final=("blank",))
        self.assertEqual(out.disposition, "pass-fast")
        self.assertEqual(len(charged), 1)
        self.assertAlmostEqual(charged[0], 0.02)

    def test_keep_original_for_whole_bounded_route(self):
        for fault in ("deadline", "blank"):
            for surface in ("skip", "auto"):
                with self.subTest(fault=fault, surface=surface):
                    out, flow, _ = exercise(final=(fault, fault), surface=surface)
                    self.assertEqual(out.disposition, "pass-fast" if surface == "skip" else "pass", out.failures)
                    self.assertEqual(out.assessment.pass_category, "recovered")
                    self.assertTrue(flow.evidence.current_post())
                    self.assertEqual(len(flow.runner.reports), 3)
                    self.assertEqual(len(set(flow.runner.reports)), 1)
                    commands = flow.runner.history
                    self.assertEqual(sum(a[0] == "mkfs.ext4" for a in commands), 1)
                    self.assertEqual(sum(a[:2] == ["wipefs", "--all"] for a in commands), 2)
                    self.assertEqual(sum(a[0] == "smartctl" and "-t" in a for a in commands), 1)

    def test_no_fourth_read_no_unearned_pass(self):
        for fault in ("deadline", "blank"):
            with self.subTest(fault=fault):
                out, flow, offer = exercise(final=(fault,) * 3)
                self.assertEqual(len(flow.runner.reports), 3)
                self.assertFalse(out.disposition.startswith("pass") or offer)
                self.assertFalse(flow.evidence.current_post())

    def test_blank_replacement_cannot_hide_fault_or_change_binding(self):
        for fault, expected in (("health", "fail-drive"), ("identity", "stopped-unsafe")):
            with self.subTest(fault=fault):
                out, flow, offer = exercise(final=("blank", fault))
                self.assertEqual(len(flow.runner.reports), 2)
                self.assertEqual(out.disposition, expected)
                self.assertFalse(offer)

    def test_declined_exhausted_partial_mixed_or_unsettled_never_repeated(self):
        for fault, options in (("blank", {"recovery": "stop"}), ("blank", {"retries": 0}),
                               ("partial", {}), ("stderr", {}), ("truncated", {}), ("cleanup", {})):
            with self.subTest(fault=fault, options=options):
                out, flow, offer = exercise(final=(fault,), **options)
                self.assertEqual(len(flow.runner.reports), 1)
                self.assertFalse(out.disposition.startswith("pass") or offer)

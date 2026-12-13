"""Conditional assessment of three anonymized recorded terminal buffers.

This is not a native-command replay or retrospective hardware qualification.
Only explicit text facts and old stage-completion claims are projected into
the current assessor. Missing JSON, current topology/ownership, and backend
validation are not supplied by synthetic responses.
"""
import copy
import hashlib
import io
import json
import re
import unittest

from disktest_core import command_runner
from disktest_core import constants
from disktest_core import disk_health
from disktest_core import evidence_ledger
from disktest_core import execution_flow
from disktest_core import plan_model
from disktest_core import result_model
from disktest_core import storage_state
from disktest_core import terminal_ui
from test_field_08 import CATALOG, REPLAY, ROOT, project_case


COMPLETED_ROOT = ROOT / "completed"
COMPLETED = json.loads((COMPLETED_ROOT / "PROVENANCE.json").read_text())
STAGES = (("baseline", "Record starting health"), ("short", "Run a short internal"),
          ("prepare", "Replace the partition table"), ("front", "Write and read-verify up to"),
          ("filesystem", "Create ext4 without discard"), ("teardown", "Remove temporary filesystem"),
          ("tail", "Write and read-verify up to"), ("read", "Read the entire exposed disk"),
          ("long", "Run an extended internal"), ("post", "Check final health"))


class ConditionalTextAssessment:
    """Assessor-only historical hypotheses, with no executable procedure API.

    Recorded text cannot supply the current Runner's owned terminal sources.
    Use the ledger's pure assessment interface, as the canonical assessment
    fixtures do, rather than forge successful commands or weaken Execution.
    """
    def __init__(self, device, config, runner):
        self.device, self.base_config, self.runner = device, config, runner
        self.policy = plan_model.derive_policy(device, config)
        self.required_steps = set(plan_model.plan_requirements(device, config, self.policy))
        self.outcome = result_model.Outcome(
            limitations=list(dict.fromkeys(self.policy.limitations + self.policy.acceptance_gaps)),
            thermal_fault=disk_health.thermal_warning(device.health))
        self.baseline = copy.deepcopy(device.health)
        self.evidence = evidence_ledger.EvidenceLedger(self.outcome, device.size)

    def record_range(self, kind, start, length):
        return self.evidence.record_range(kind, start, length)

    def finding(self, category, summary, evidence):
        return self.evidence.finding(category, summary, evidence=evidence,
                                     step="historical-text-hypothesis")

    def resolve_finding(self, finding, resolution, evidence):
        return self.evidence.resolve(finding, resolution, evidence)

    # Keep the actual canonical result/exit projection, with no native dispatch
    # or authority-restoring methods on this test-only historical object.
    conclude = execution_flow.Execution.conclude


def captured_sections(text):
    """Retain the native text itself; do not reconstruct smartctl JSON."""
    found = []
    for title in ("Initial SMART / health evidence", "Final SMART / health evidence"):
        start = text.index(title)
        source = re.search(r"(?m)^Source: smartctl [^\n]+$", text[start:])
        if source is None:
            raise AssertionError("Captured native source line is missing")
        start += source.start()
        end = re.search(r"(?m)^\[\d\d:\d\d:\d\d\]", text[start:])
        if end is None:
            raise AssertionError("Native text boundary is missing")
        found.append(text[start:start + end.start()])
    return found


def normalized_text_facts(native, protocol):
    """Test-only projection of explicit native fields, with absent values absent."""
    health = {"attributes": {}}
    if protocol == "ata":
        assert "SMART overall-health self-assessment test result: PASSED" in native
        health["passed"] = True
        health["attribute_details"] = {}
        pattern = r"(?m)^\s*(\d+)\s+(\S+)\s+([A-Z-]+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(-|NOW|Past)\s+(\d+)\s*$"
        for ident, name, flags, value, worst, threshold, failed, raw in re.findall(pattern, native):
            assert ident not in health["attributes"], "Duplicate captured ATA attribute"
            health["attributes"][ident] = int(raw)
            health["attribute_details"][ident] = {
                "name": name, "value": int(value), "worst": int(worst), "thresh": int(threshold),
                "when_failed": "" if failed == "-" else failed.lower()}
        assert len(health["attributes"]) >= 20
        health["temperature"] = health["attributes"]["194"]
    else:
        assert "SMART Health Status: OK" in native
        health["passed"] = True
        fields = (("temperature", r"Current Drive Temperature:\s*(\d+) C"),
                  ("temperature_trip", r"Drive Trip Temperature:\s*(\d+) C"),
                  ("scsi_grown_defect_list", r"Elements in grown defect list:\s*(\d+)"),
                  ("scsi_non_medium_errors", r"Non-medium error count:\s*(\d+)"),
                  ("scsi_percentage_used_endurance_indicator", r"Percentage used endurance indicator:\s*(\d+)%"))
        for name, pattern in fields:
            match = re.search(pattern, native)
            if match:
                health[name] = int(match[1])
        for kind, count in re.findall(r"(?m)^\s*(read|write|verify):\s+(?:\S+\s+){6}(\d+)\s*$", native):
            health["scsi_uncorrected_" + kind] = int(count)
        assert {"scsi_uncorrected_read", "scsi_uncorrected_write"} <= set(health)
    return health


def project_completed_log(record):
    """Return an explicitly conditional receipt and an assessor-only engine.

    No commands, fresh probes, or simulated success results are executed.
    Old COMPLETE rows are accepted only as declared test hypotheses.
    """
    raw = (COMPLETED_ROOT / record["fixture_file"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == record["sha256"]
    text = raw.decode("utf-8")
    row = next(item for item in CATALOG["cases"] if item["serial"] == record["serial"])
    dev, cfg, _policy, _steps = project_case(row)
    target = re.search(r"(?m)^  Device:\s+(/dev/\S+)\s*$", text)
    assert target
    dev.path, dev.kname = target[1], target[1].rsplit("/", 1)[-1]
    cfg.self_test = "both"  # Both are explicitly completed in these old logs.
    initial_native, final_native = captured_sections(text)
    for native in (initial_native, final_native):
        assert re.search(r"Serial [Nn]umber:\s*" + re.escape(record["serial"]) + r"\s*$", native, re.M)
        capacity = re.search(r"User Capacity:\s*([\d,]+) bytes", native)
        assert capacity and int(capacity[1].replace(",", "")) == dev.size
    before = normalized_text_facts(initial_native, dev.protocol)
    after = normalized_text_facts(final_native, dev.protocol)
    dev.health = before
    ui = terminal_ui.UI(color="never", stream=io.StringIO())
    runner = command_runner.Runner(ui)
    runner.simulated = True  # Constructor must not inspect real sensor paths.
    def no_command(*args, **kwargs):
        raise AssertionError("Conditional assessment may not execute a command")
    runner.run = no_command
    ex = ConditionalTextAssessment(dev, cfg, runner)

    claims = re.findall(r"(?m)^(\d+)\. COMPLETE (.+) \(([\d.]+)s\)$", text)
    assert len(claims) == len(STAGES)
    for number, ((key, prefix), captured) in enumerate(zip(STAGES, claims), 1):
        assert int(captured[0]) == number and captured[1].startswith(prefix)
        ex.outcome.completed.append(key)
    counts = re.search(r"Confirmed completed bytes ONLY: full-range read=(\d+) / (\d+); payload written=(\d+);\s+compared=(\d+);", text)
    assert counts
    read, capacity, written, compared = map(int, counts.groups())
    assert read == capacity == dev.size
    assert written == compared == 2 * constants.GIB
    sample_results = re.findall(r"Exact verification complete: read/compared=(\d+) bytes, written=(\d+) bytes", text)
    assert sample_results == [(str(constants.GIB), str(constants.GIB))] * 2
    # A separate native dd final count and success must corroborate the summary.
    pattern = r"(?m)^\[\d\d:\d\d:\d\d\] \$ dd ([^\n]*\bcount=" + str(capacity) + r" [^\n]*)\n(.*?)^\[\d\d:\d\d:\d\d\] Command ended: status=(\d+),"
    command = re.search(pattern, text, re.S | re.M)
    assert command and command[3] == "0" and "of=/dev/null" in command[1]
    assert "count_bytes" in command[1] and "skip=" not in command[1]
    native_counts = re.findall(r"(?m)^(\d+) bytes [^\n]*copied,", command[2])
    assert native_counts and int(native_counts[-1]) == capacity
    ex.record_range("read", 0, read)
    ex.outcome.written_bytes, ex.outcome.compared_bytes = written, compared
    ex.outcome.final_health = after
    ex.outcome.failures, ex.outcome.warnings = disk_health.compare_health(before, after)
    ex.outcome.media_failed = bool(ex.outcome.failures)
    # No persisted byte total or full-write/readback completion is invented.
    warning = re.search(r"Warning: (Other kernel fault/reset events occurred.*?)(?=\n  Next action:)", text, re.S)
    assert warning
    notice = " ".join(warning[1].split())
    ex.outcome.warnings.append(notice)
    finding = ex.finding("kernel-attribution", notice, evidence={"notice": notice})
    before_scope = ex.conclude()
    event_rows = [item for item in REPLAY["kernel_scope_replays"] if item["file"] == record["source_file"]]
    assert event_rows
    scopes = []
    flattened = " ".join(text.split())
    for item in event_rows:
        assert " ".join(item["event"].split()) in flattened
        scope = storage_state.kernel_event_scope(item["event"], dev)
        scopes.append(scope)
        assert scope in ("other", "boilerplate")
    ex.resolve_finding(finding, "Displayed historical events identify other units or explanatory boilerplate; no selected-target fault is established by these event texts",
                       {"source": record["source_file"], "scopes": scopes, "scope_limit": "Target name only; shared topology is not reconstructed"})
    verdict = ex.conclude()
    assert runner.history == []
    receipt = {"serial": dev.serial, "source": record["source_file"], "sha256": record["sha256"],
               "kind": "Conditional assessor projection from recorded text; NOT native-command replay or current qualification",
               "historical_stage_claims": list(ex.outcome.completed), "read_bytes": read, "capacity_bytes": capacity,
               "sample_written_bytes": written, "sample_compared_bytes": compared,
               "before": before, "after": after, "kernel_event_scopes": scopes,
               "before_scoped_event_closure": before_scope, "conditional_verdict": verdict,
               "capture_limits": list(COMPLETED["limits"]), "actual_hardware_qualification": "NOT ESTABLISHED BY REPLAY",
               "reported_smart_enabled": [bool(re.search(r"(?m)^SMART support is:\s*Enabled\s*$", block))
                                          if re.search(r"(?m)^SMART support is:\s*(Enabled|Disabled)\s*$", block) else None
                                          for block in (initial_native, final_native)]}
    return receipt, ex


class CompletedFieldAssessment08(unittest.TestCase):
    def test_anonymized_buffers_match_manifest_and_remain_separate_cases(self):
        manifest = {item["file"]: item for item in REPLAY["manifest"]}
        self.assertEqual(len(COMPLETED["cases"]), 3)
        for record in COMPLETED["cases"]:
            data = (COMPLETED_ROOT / record["fixture_file"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), manifest[record["source_file"]]["fixture_sha256"])
            self.assertEqual(len(data), record["bytes"])

    def test_completed_samsung_and_cisco_conditional_assessment_uses_exact_coverage(self):
        for record in COMPLETED["cases"]:
            with self.subTest(serial=record["serial"]):
                receipt, ex = project_completed_log(record)
                self.assertEqual(receipt["before_scoped_event_closure"], "DISKTEST ERROR — INCOMPLETE")
                self.assertTrue(receipt["conditional_verdict"].startswith("PASS"))
                self.assertEqual(ex.outcome.required_missing, [])
                self.assertEqual(ex.outcome.full_written_bytes, 0)
                self.assertEqual(ex.outcome.full_compared_bytes, 0)
                self.assertEqual(ex.outcome.persisted_bytes, 0)
                self.assertEqual(ex.runner.history, [])
                self.assertNotIsInstance(ex, execution_flow.Execution)
                self.assertEqual(ex.outcome.completion_records, [])
                self.assertTrue(receipt["capture_limits"])
                self.assertEqual(receipt["actual_hardware_qualification"], "NOT ESTABLISHED BY REPLAY")

    def test_historical_hypotheses_cannot_complete_a_current_bound_ledger(self):
        for record in COMPLETED["cases"]:
            with self.subTest(serial=record["serial"]):
                _receipt, projection = project_completed_log(record)
                outcome = copy.deepcopy(projection.outcome)
                ledger = evidence_ledger.EvidenceLedger(outcome, projection.device.size)
                ledger.bind(projection.runner,
                            projection.runner.set_target_context(projection.device))
                assessment = ledger.assess(projection.required_steps,
                                           projection.policy.profile)
                self.assertNotEqual(assessment.disposition, "pass")
                self.assertIn("read", assessment.required_missing)
                self.assertEqual(outcome.read_bytes, 0)
                self.assertEqual(outcome.completed, [])
                self.assertEqual(outcome.completion_records, [])
                self.assertEqual(projection.runner.history, [])

    def test_cisco_disabled_reporting_and_unreported_metrics_are_not_rewritten(self):
        record = next(row for row in COMPLETED["cases"] if row["serial"] == "FIELD08-005")
        receipt, ex = project_completed_log(record)
        self.assertEqual(receipt["reported_smart_enabled"], [False, False])
        self.assertEqual((receipt["before"]["scsi_non_medium_errors"], receipt["after"]["scsi_non_medium_errors"]), (136, 136))
        self.assertNotIn("scsi_pending_defects", receipt["before"])
        self.assertNotIn("scsi_pending_defects", receipt["after"])

    def test_conditional_pass_cannot_survive_missing_coverage_or_unresolved_evidence(self):
        for record in COMPLETED["cases"]:
            for variant in ("short-read", "missing-final-health", "target-fault", "missing-replay-evidence"):
                with self.subTest(serial=record["serial"], variant=variant):
                    receipt, ex = project_completed_log(record)
                    if variant == "short-read":
                        ex.outcome.read_bytes -= ex.device.logical
                    elif variant == "missing-final-health":
                        after = copy.deepcopy(ex.outcome.final_health)
                        after.pop("passed")
                        _failures, warnings = disk_health.compare_health(ex.baseline, after)
                        ex.outcome.warnings += warnings
                    elif variant == "target-fault":
                        # Explicitly synthetic counterfactual, never inserted in source.
                        event = "I/O error, dev " + ex.device.kname
                        self.assertEqual(storage_state.kernel_event_scope(event, ex.device), "target")
                        ex.outcome.path_fault = True
                    else:
                        ex.outcome.limitations += receipt["capture_limits"]
                    self.assertFalse(ex.conclude().startswith("PASS"))


if __name__ == "__main__":
    unittest.main()

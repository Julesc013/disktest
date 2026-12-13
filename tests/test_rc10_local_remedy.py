"""Independent local-correction witnesses, using a virtual HPE disk only.

Native-shaped journal records are independently encoded from the failed virtual
commands. The test adapter supplies the capture to the actual kernel parser;
it never supplies the parser's conclusion. No block device is opened.
"""
import io
import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from disktest import command_builders, incidents, local_remedy, operator_review, plan_model, terminal_ui
from support.read_faults import LOCATION
from support.local_correction import BLOCK, run_medium


class LocalRemedyTests(unittest.TestCase):
    def run_case(self, *args, **kwargs):
        with tempfile.TemporaryDirectory() as folder:
            out, runner, text, engine = run_medium(Path(folder), *args, **kwargs)
            records = [json.loads(line) for path in Path(folder).glob("*.job.jsonl") for line in path.read_text().splitlines()]
            return out, runner, text, engine, records

    def test_owned_medium_block_requires_local_correction_and_distinct_stability(self):
        out, runner, text, engine, records = self.run_case()
        self.assertTrue(any(f["category"] == "media" and f["evidence"].get("command_id")
                            and f["evidence"].get("request_bytes") == BLOCK for f in out.findings), text[-2500:])
        self.assertEqual(runner.local_writes, [(LOCATION, BLOCK)], text[-2500:])
        self.assertEqual(out.disposition, "pass", text[-2500:])
        self.assertGreaterEqual(sum(span == (LOCATION, BLOCK) for span in runner.after_write_reads), 3)
        self.assertEqual(out.coverage["read"], [(0, engine.device.size)])
        self.assertIn((LOCATION, LOCATION+BLOCK), engine.evidence.stage_current_ranges("read", "persist"))
        self.assertIn((LOCATION, LOCATION+BLOCK), engine.evidence.stage_current_ranges("read", "compare"))
        self.assertTrue(any(f["state"] == "resolved" and f["events"][-1].get("evidence", {}).get("remedy")
                            == "incident-local-remedy" for f in out.findings))
        self.assertTrue(any(r["kind"] == "incident.transition" and r["payload"].get("state") == "remediated" for r in records))
        auth, = [r for r in records if r["kind"] == "incident.local-authority"]
        write, = [r for r in records if r["kind"] == "command.intent" and "if=/dev/zero" in r["payload"].get("argv", [])]
        terminal, = [r for r in records if r["kind"] == "command.settled" and r["payload"].get("command_id") == write["payload"]["command_id"]]
        proofs = [r for r in records if r["kind"] == "coverage.accepted" and r["payload"].get("step") == "read"]
        self.assertTrue(auth["sequence"] < write["sequence"] < terminal["sequence"] < proofs[0]["sequence"])
        self.assertEqual([r["payload"]["kind"] for r in proofs[:3]], ["write", "persist", "compare"])

    def test_large_initial_cdb_and_approximate_count_require_same_reported_block_reproduction(self):
        out, runner, text, engine, records = self.run_case(fault="broad")
        self.assertEqual(runner.local_writes, [(LOCATION, BLOCK)], text[-2000:])
        self.assertEqual(out.disposition, "pass", text[-2000:])
        media = [f["evidence"] for f in out.findings if f["category"] == "media"]
        self.assertTrue(any(f["request_start"] < LOCATION and f["request_bytes"] > BLOCK
                            and f["reported_byte"] == LOCATION + 512 for f in media))
        self.assertTrue(any(f["request_start"] == LOCATION and f["request_bytes"] == BLOCK
                            and f["reported_byte"] == LOCATION + 512 for f in media))
        # The broad failed CDB and diagnosis window are not the authorized
        # mutation. A real procedure must display the exact isolated block
        # in the correcting and independently verified transitions.
        prose = " ".join(text.split())
        exact = "parent bytes %d through %d inclusive (%d bytes)" % (LOCATION, LOCATION + BLOCK - 1, BLOCK)
        self.assertIn("Investigation range (not write authority)", prose)
        self.assertIn("Authorized zero-write range: " + exact, prose)
        self.assertIn("write not yet verified", prose)
        self.assertIn("Verified correction range: " + exact, prose)
        corrective = [row["payload"] for row in records if row["kind"] == "incident.transition"
                      and row["payload"]["state"] in ("correcting", "remediated")]
        self.assertEqual([row["state"] for row in corrective], ["correcting", "remediated"])
        self.assertTrue(all((row["correction_start"], row["correction_bytes"]) == (LOCATION, BLOCK)
                            for row in corrective))
        self.assertEqual((engine.correction_status["correction_start"], engine.correction_status["correction_bytes"]),
                         (LOCATION, BLOCK))

    def test_ambiguous_wrong_range_mixed_and_missing_ledger_do_not_write(self):
        for fault, ledger in (("ambiguous", True), ("wrong-range", True), ("mixed", True), ("telemetry", True), ("medium", False),
                              ("clock", True), ("wrong-sector", True), ("authority-mismatch", True)):
            with self.subTest(fault=fault, ledger=ledger):
                out, runner, _, _, _ = self.run_case(fault=fault, ledger=ledger)
                self.assertEqual(runner.local_writes, [])
                self.assertNotEqual(out.disposition, "pass")

    def test_preservation_stop_ask_and_disabled_write_budget_do_not_write(self):
        for options in ({"preserve_data": True}, {"recovery": "stop"}, {"recovery": "ask"},
                        {"fault_write_rounds": 0}):
            with self.subTest(options=options):
                out, runner, _, _, _ = self.run_case(**options)
                self.assertEqual(runner.local_writes, [])
                self.assertNotEqual(out.disposition, "pass")

    def test_refuse_local_effect_before_intent_when_selected_rounds_cannot_cover_verification(self):
        # Two failed checks, one isolated reproduction, one write, three
        # exact confirmations and the two disjoint sides of the original read.
        for n in range(4, 10):
            with self.subTest(rounds=n):
                out, runner, _, engine, records = self.run_case(fault_rounds=n)
                self.assertIn("post", out.completed)
                self.assertFalse(out.internal_errors)
                self.assertLessEqual(engine.fault_budget.regions[0].rounds, n)
                self.assertEqual(runner.local_writes, [(LOCATION, BLOCK)] if n == 9 else [])
                self.assertEqual(sum(r["kind"] == "incident.local-authority" for r in records), int(n == 9))
                self.assertEqual(out.disposition == "pass", n == 9)
                if n < 9:
                    self.assertIn("read", out.required_missing)

    def test_exact_subrequest_budget_includes_both_barriers_and_comparison(self):
        # At this address a full recovery requires nine rounds and twelve
        # charged requests. A simulated exhausted pool cannot create intent.
        for limit in (11, 12):
            with self.subTest(requests=limit), mock.patch.object(incidents, "MAX_SUBREQUESTS", limit):
                out, runner, _, engine, records = self.run_case()
                self.assertIn("post", out.completed)
                self.assertLessEqual(engine.fault_budget.regions[0].subrequests, limit)
                self.assertEqual(runner.local_writes, [(LOCATION, BLOCK)] if limit == 12 else [])
                self.assertEqual(sum(r["kind"] == "incident.local-authority" for r in records), int(limit == 12))
                self.assertEqual(out.disposition == "pass", limit == 12)

    def test_unavailable_exact_compare_is_detected_before_correction(self):
        normal = command_builders.fio_commands

        def without_compare(device, target, offset, size, mode, *args, **kwargs):
            if mode == "compare" and (offset, size) == (LOCATION, BLOCK):
                return []
            return normal(device, target, offset, size, mode, *args, **kwargs)

        with mock.patch.object(command_builders, "fio_commands", without_compare):
            out, runner, _, _, records = self.run_case()
        self.assertIn("post", out.completed)
        self.assertNotEqual(out.disposition, "pass")
        self.assertEqual(runner.local_writes, [])
        self.assertFalse(any(r["kind"] == "incident.local-authority" for r in records))

    def test_edge_needs_one_disjoint_control_and_review_shows_effective_attempts(self):
        for total, allowed in ((7, 0), (8, 1)):
            with self.subTest(rounds=total), mock.patch("support.read_faults.LOCATION", 0), \
                    mock.patch("support.local_correction.LOCATION", 0):
                out, runner, _, engine, records = self.run_case(fault_rounds=total)
                self.assertEqual(runner.local_writes, [(0, BLOCK)] if allowed else [])
                self.assertEqual(out.disposition == "pass", bool(allowed))
                buf = io.StringIO()
                operator_review.print_plan(engine.device, engine.base_config, engine.policy,
                                           engine.plan, terminal_ui.UI("never", buf))
                text = " ".join(buf.getvalue().split())
                self.assertEqual("Conditional recovery" in text, bool(allowed))
                self.assertIn("Local correction attempts per incident: %d" % allowed, text)
                self.assertEqual(sum(r["kind"] == "incident.local-authority" for r in records), allowed)

    def test_preflight_and_launch_require_exact_persistence_endpoints(self):
        normal, check = command_builders.flush_commands, local_remedy.correction_checks
        for change_at in (1, 2):
            calls = []

            def different_barrier(device, target, whole_target=None):
                commands = normal(device, target, whole_target)
                commands[0][-1] = "/dev/other-synthetic-disk"
                return commands

            def build(*args, **kwargs):
                calls.append(kwargs.get("charged", False))
                if len(calls) == change_at:
                    with mock.patch.object(command_builders, "flush_commands", different_barrier):
                        return check(*args, **kwargs)
                return check(*args, **kwargs)

            with self.subTest(change_at=change_at), mock.patch.object(local_remedy, "correction_checks", build):
                out, runner, _, _, records = self.run_case()
                self.assertEqual(calls, [False, True][:change_at])
                self.assertEqual(runner.local_writes, [])
                self.assertNotEqual(out.disposition, "pass")
                self.assertEqual(sum(r["kind"] == "incident.local-authority" for r in records), change_at - 1)

    def test_barrier_compare_and_late_failure_cannot_qualify(self):
        for fault in ("barrier", "compare", "late", "post-telemetry"):
            with self.subTest(fault=fault):
                out, runner, _, _, _ = self.run_case(fault=fault)
                self.assertEqual(runner.local_writes, [(LOCATION, BLOCK)])
                self.assertNotEqual(out.disposition, "pass")
                self.assertFalse(any(f["state"] == "resolved" and f["events"][-1].get("evidence", {}).get("remedy")
                                    == "incident-local-remedy" for f in out.findings))

    def test_conditional_effect_is_visible_in_ordinary_review(self):
        out, runner, text, engine, records = self.run_case(ledger=False)
        rows = [row for stage in plan_model.command_plan(engine.device, engine.base_config, engine.policy, engine.plan)
                if stage.key == "read" for row in stage.rows]
        descriptions = " ".join(row.description.lower() for row in rows)
        self.assertIn("conditional", descriptions)
        self.assertIn("local", descriptions)
        self.assertIn("write", descriptions)
        self.assertIn("zero", descriptions)

        target, cfg = engine.device, engine.base_config
        buf = io.StringIO()
        ui = terminal_ui.UI("never", buf, output="concise")
        operator_review.print_plan(target, cfg, engine.policy, engine.plan, ui)
        review = " ".join(buf.getvalue().split())
        scope = "parent bytes 0 through %d inclusive (%d bytes)" % (target.size - 1, target.size)
        ceiling = str(cfg.fault_regions * BLOCK) + " bytes of attempted local writes"
        self.assertIn(scope, review)
        self.assertIn(scope, descriptions)
        self.assertIn(ceiling, review)
        self.assertIn(ceiling, descriptions)
        self.assertIn("exact block is unknown until diagnosis", review.lower())
        aligned = target.size - target.size % BLOCK
        if aligned != target.size:
            subset = "parent bytes 0 through %d inclusive (%d bytes); final %d bytes excluded" % (
                aligned - 1, aligned, target.size - aligned)
            self.assertIn(subset, review)
            self.assertIn(subset, descriptions)
        import copy
        for limit in ("fault_rounds", "fault_write_rounds", "fault_regions", "fault_total_seconds", "fault_incident_seconds"):
            with self.subTest(zero_limit=limit):
                config = copy.deepcopy(cfg)
                setattr(config, limit, 0)
                self.assertIsNone(plan_model.local_remedy_envelope(target, config, engine.policy, engine.plan))
                buf = io.StringIO()
                ui = terminal_ui.UI("never", buf, output="concise")
                operator_review.print_plan(target, config, engine.policy, engine.plan, ui)
                self.assertNotIn("Conditional recovery", buf.getvalue())

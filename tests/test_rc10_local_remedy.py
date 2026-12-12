"""Independent local-correction witnesses, using a virtual HPE disk only.

Native-shaped journal records are independently encoded from the failed virtual
commands. The test adapter supplies the capture to the actual kernel parser;
it never supplies the parser's conclusion. No block device is opened.
"""
import contextlib
import io
import json
import math
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from disktest_core import capabilities, execution_flow, job_history, models
from disktest_core import plan_model, terminal_ui
from disktest_core import simulation
from test_rc10_recovery import LOCATION, ReadFaultRunner, read_span


BOOT = "a" * 32
BLOCK = 4096


class MediumRunner(ReadFaultRunner):
    persistent = True
    def __init__(self, scenario, ui, fault="medium"):
        super().__init__(scenario, ui)
        self.device.sys_path = "/sys/devices/SYNTHETIC/host8/target8:0:1/8:0:1:0/block/sdz"
        self.device.block_geometry = {"logical": self.device.logical, "physical": self.device.physical,
                                      "size": self.device.size, "source": "synthetic verified geometry",
                                      "ioctl_verified": True, "alignment_offset": 0}
        self.fault = fault
        self.kernel_rows = []
        self.local_writes = []
        self.after_write_reads = []
        self.marker = False

    def telemetry(self, *args, **kwargs):
        obj = super().telemetry(*args, **kwargs)
        if ((getattr(self, "fault", "") == "telemetry" and getattr(self, "failures", 0)) or
                (getattr(self, "fault", "") == "post-telemetry" and getattr(self, "marker", False))):
            for row in obj.get("ata_smart_attributes", {}).get("table", ()):
                if row.get("id") == 199:
                    row["raw"]["value"] = 1
        return obj

    def _run(self, argv, **kwargs):
        if argv[0] == "journalctl" and any(x.startswith("--after-cursor=") for x in argv):
            p = self.command_started(argv)
            self.dispatch_entered(argv, p.command_id)
            self.history.append(list(argv))
            return self.command_finished(models.CommandResult(list(argv), 0,
                stdout="\n".join(json.dumps(row) for row in self.kernel_rows)), p)
        fields = dict(a.lstrip("-").split("=", 1) for a in argv[1:] if "=" in a)
        if argv[0] == "dd" and fields.get("if") == "/dev/zero":
            self.local_writes.append((int(fields.get("seek", 0)), int(fields["count"])))
            self.marker = True
            self.persistent = False
        if self.marker and read_span(argv) is not None:
            self.after_write_reads.append(read_span(argv))
            if self.fault == "late" and len(self.after_write_reads) >= 3:
                self.persistent = True
        is_compare = argv[0] == "fio" and fields.get("rw") == "read" and fields.get("verify") != "0"
        if self.marker and ((self.fault == "barrier" and argv[0] in ("blockdev", "hdparm", "sg_sync"))
                            or (self.fault == "compare" and is_compare)):
            p = self.command_started(argv)
            self.dispatch_entered(argv, p.command_id)
            self.history.append(list(argv))
            return self.command_finished(models.CommandResult(list(argv), 1, stderr="Synthetic command failed"), p)
        span = read_span(argv)
        # A distinct request-local medium event must not compete with another
        # same-location tagless report in the parser's 250ms association window.
        if self.kernel_rows and span and span[0] <= LOCATION < sum(span) and self.persistent:
            time.sleep(0.26)
        if self.fault == "broad" and span and span[0] <= LOCATION < sum(span) and self.persistent:
            # Native dd's terminal transfer count is an approximation before
            # the CDB's reported block. The independent kernel records below
            # place the error inside, not at the start of, a larger request.
            self.read_attempts.append(span)
            self.failures += 1
            self.history.append(list(argv))
            p = self.command_started(argv)
            self.dispatch_entered(argv, p.command_id)
            amount = max(0, LOCATION - span[0] - 2 * BLOCK)
            # GNU dd reports the actual requested endpoint, including the
            # virtual scope maintained by the independent capture fixture.
            result = self.command_finished(models.CommandResult(list(argv), 1, stderr=(
                "dd: error reading '%s': Input/output error\n%d bytes copied, 1 s\n" % (fields["if"], amount))), p)
        else:
            result = super()._run(argv, **kwargs)
        if span and result.returncode and span[0] <= LOCATION < sum(span) and self.fault != "ambiguous":
            # A virtual request of exactly one physical block. A wrong endpoint or
            # oversized CDB is not a permitted correction even if a read failed.
            start = LOCATION + (BLOCK if self.fault == "wrong-range" else 0)
            req_length, reported = BLOCK, start
            if self.fault == "broad":
                start = max(span[0], LOCATION - 2 * BLOCK)
                req_length = min(sum(span), LOCATION + 4 * BLOCK) - start
                reported = LOCATION + 512
            if self.fault == "wrong-sector" and span == (LOCATION, BLOCK):
                reported = LOCATION + BLOCK
            sector = self.device.logical
            cdb = bytes([0x88, 0]) + (start // sector).to_bytes(8, "big") + (req_length // sector).to_bytes(4, "big") + bytes(2)
            base = len(self.kernel_rows)
            prefix = "sd 8:0:1:0: [sdz] tag#%d " % (100 + base)
            lines = [prefix + ("FAILED Result: hostbyte=DID_ERROR driverbyte=DRIVER_OK" if self.fault == "mixed"
                                else "FAILED Result: hostbyte=DID_OK driverbyte=DRIVER_OK"),
                     prefix + "Sense Key : Medium Error [current]",
                     prefix + "Add. Sense: Unrecovered read error",
                     prefix + "CDB: Read(16) " + cdb.hex(" "),
                     "critical medium error, dev sdz, sector %d op 0x0:(READ)" % (reported // 512)]
            stamp = math.ceil(result.provenance.started_monotonic * 1e6)
            assert stamp <= result.provenance.finished_monotonic * 1e6
            for i, line in enumerate(lines):
                self.kernel_rows.append(dict(MESSAGE=line, _BOOT_ID=BOOT, __MONOTONIC_TIMESTAMP=str(stamp),
                    _SOURCE_MONOTONIC_TIMESTAMP=str(stamp - (1_000_000 if self.fault == "clock" else 0)), __CURSOR="fixture-%d" % (base + i)))
        return result


class CapturedKernelExecution(execution_flow.Execution):
    """Use the actual live capture parser over virtual source records.

    Only for this test, expose the virtual command snapshots as captured
    observations to the parser. The Runner still owns its original synthetic
    terminals (including hashes and target contexts), and issues only synthetic
    native commands. Runtime does not treat invented simulation data as native.
    """
    def required(self, argv, **kwargs):
        if kwargs.get("local_authority"):
            # Record the production status provider at the actual simulated
            # corrective dispatch boundary, not a hand-authored pause row.
            self.correction_status = self.status_context()
        if self.runner.fault == "authority-mismatch" and kwargs.get("local_authority"):
            argv = [("count=%d" % (2 * BLOCK)) if x.startswith("count=") else x for x in argv]
        return super().required(argv, **kwargs)

    def kernel_evidence(self):
        self.kernel_context = {"boot_id": BOOT, "cursor": "fixture-start", "start_us": 1}
        original_observations = self.runner.observations
        captured = [dict(row, kind="captured") for row in original_observations]
        original_optional = self.optional
        def virtual_optional(argv):
            self.runner.simulated = True
            try:
                with mock.patch.object(self.runner, "observations", original_observations):
                    return original_optional(argv)
            finally:
                self.runner.simulated = False
        with mock.patch.object(self.runner, "observations", captured), mock.patch.object(self, "optional", virtual_optional):
            self.runner.simulated = False
            try:
                super().kernel_evidence()
            finally:
                self.runner.simulated = True


def run_medium(root, fault="medium", ledger=True, show_plan=False, **kwargs):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ui = terminal_ui.UI(color="never")
        runner = MediumRunner("hpe-hdd", ui, fault=fault)
        probe = simulation.SimProbe(runner, ui)
        device = probe.discover(runner.device.path)
        cfg = models.Config(simulate="hpe-hdd", allow_destructive=True, job_check="yes", audited=True,
                            recovery_state_dir=str(root), **kwargs)
        capabilities.snapshot_tool_availability(cfg, device, runner)
        cfg.command_backends["kernel"] = "journalctl"
        policy = plan_model.derive_policy(device, cfg)
        if show_plan:
            from disktest_core import operator_review
            operator_review.print_plan(device, cfg, policy, plan_model.build_plan(device, cfg, policy), ui, proposal=True)
        plan_model.approve_plan(device, cfg, policy)
        engine = CapturedKernelExecution(device, cfg, runner, probe, ui)
        if ledger:
            runner.job_history = job_history.JobHistory(device, cfg, policy, engine.plan, runner)
        try:
            outcome = engine.execute()
        finally:
            if ledger:
                runner.job_history.close(locals().get("outcome"))
        return outcome, runner, buf.getvalue(), engine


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

        import io
        from disktest_core import operator_review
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

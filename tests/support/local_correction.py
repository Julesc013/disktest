"""Shared local correction fixtures. Test cases own the expected outcomes."""
import contextlib
import io
import json
import math
import time
from unittest import mock
from disktest import capabilities, execution_flow, job_history, models
from disktest import plan_model, terminal_ui
from disktest import simulation
from support.read_faults import LOCATION, ReadFaultRunner, read_span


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

def run_medium(root, fault="medium", ledger=True, show_plan=False, *,
               runner_type=None, execution_type=None, **kwargs):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ui = terminal_ui.UI(color="never")
        runner = (runner_type or MediumRunner)("hpe-hdd", ui, fault=fault)
        probe = simulation.SimProbe(runner, ui)
        device = probe.discover(runner.device.path)
        cfg = models.Config(simulate="hpe-hdd", allow_destructive=True, job_check="yes", audited=True,
                            recovery_state_dir=str(root), **kwargs)
        capabilities.snapshot_tool_availability(cfg, device, runner)
        cfg.command_backends["kernel"] = "journalctl"
        policy = plan_model.derive_policy(device, cfg)
        if show_plan:
            from disktest import operator_review
            operator_review.print_plan(device, cfg, policy, plan_model.build_plan(device, cfg, policy), ui, proposal=True)
        plan_model.approve_plan(device, cfg, policy)
        engine = (execution_type or CapturedKernelExecution)(device, cfg, runner, probe, ui)
        if ledger:
            runner.job_history = job_history.JobHistory(device, cfg, policy, engine.plan, runner)
        try:
            outcome = engine.execute()
        finally:
            if ledger:
                runner.job_history.close(locals().get("outcome"))
        return outcome, runner, buf.getvalue(), engine


class TransientMedium(MediumRunner):
    """One failed request. Later reads succeed independently of the kernel log."""
    persistent = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.device.size = 14 * 16 * 1024**3 + 512
        self.device.block_geometry["size"] = self.device.size

    def _run(self, argv, **kwargs):
        if argv[0] == "journalctl" and "--show-cursor" in argv:
            p = self.command_started(argv)
            self.dispatch_entered(argv, p.command_id)
            self.history.append(list(argv))
            return self.command_finished(models.CommandResult(
                list(argv), 0, stdout="-- cursor: fixture-start\n"), p)
        result = super()._run(argv, **kwargs)
        if self.fault == "no-events":
            self.kernel_rows.clear()
        if self.fault == "missing-cdb":
            self.kernel_rows[:] = [row for row in self.kernel_rows if "CDB:" not in row["MESSAGE"]]
        return result

    def command_finished(self, result, *args, **kwargs):
        if result.argv[0] == "dd" and result.returncode and "Input/output error" in result.stderr:
            # The native transfer boundary precedes the reported sector. It is
            # neither a write address nor evidence of a successful partial read.
            result.stderr = (result.stderr.partition("Input/output error")[0] +
                             "No data available\n23+0 records in\n23+0 records out\n"
                             "96468992 bytes (96 MB, 92 MiB) copied, 1 s\n")
        return super().command_finished(result, *args, **kwargs)


class BoundKernelExecution(CapturedKernelExecution):
    def capture_kernel_context(self):
        if not self.kernel_context:
            argv = ["journalctl", "--dmesg", "--no-pager", "--show-cursor", "-n", "0", "-o", "json"]
            self._kernel_boundary_observation = self.runner.run(argv, timeout=15, display=False)
            self.kernel_context = {"boot_id": BOOT, "cursor": "fixture-start", "start_us": 1}

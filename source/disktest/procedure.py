"""One foreground order. Effects follow current evidence and the reviewed plan."""
from dataclasses import dataclass, field
import time

from . import device, filesystem, health, media, policy
from .assessment import assess
from .command import Commands, ready
from .model import OpenTarget, Plan, Unsafe


@dataclass
class Run:
    plan: Plan
    target: OpenTarget
    cmd: Commands
    done: int = 0
    long_attempts: int = 0
    layout_results: dict = field(default_factory=lambda: dict.fromkeys(
        ("create", "filesystem", "cleanup"), "not run"))
    verified: bool = False
    settled: bool = True
    uncertain: bool = False
    incomplete: bool = False
    transfer_error: bool = False
    epoch: int = 0
    last_checkpoint: int = -1
    observations: list = field(default_factory=list)

    @property
    def length(self):
        return self.plan.device.capacity_bytes

    def begin(self, name, skip=""):
        status = "sample verified" if self.verified else "sample pending"
        label = f"{self.target.device.path}   {status}   {self.done:,} / {self.length:,} long bytes"
        self.cmd.begin(name, label, skip)

    def checkpoint(self, phase):
        self.begin(phase.capitalize() + " health")
        device.recheck(self.target)
        value = health.observe(self.plan.device, phase, self.epoch, self.cmd)
        device.recheck(self.target)
        if (value.observed_id != self.plan.device.dev_id or "health identity mismatch" in value.gaps
                or value.unit_serial and any(h.unit_serial and h.unit_serial != value.unit_serial
                                             for h in self.observations)):
            self.cmd.log.record("health-rejected", phase=phase, observed_id=value.observed_id,
                                unit_serial=value.unit_serial, gaps=value.gaps)
            raise Unsafe("The health observation identifies a different device")
        self.cmd.log.observed(value)
        self.observations.append(value)
        self.last_checkpoint = self.epoch

    def layout(self):
        spec = filesystem.Layout(self.length, self.plan.device.logical_bytes)
        child, formatted = None, False
        self.begin("Create temporary partition", "Skip creation")
        try:
            if not self.cmd.stop_requested():
                self.epoch += 1
                self.layout_results["create"] = "unconfirmed"
                child = filesystem.create_partition(self.target, spec, self.cmd)
                if child is not None:
                    self.layout_results["create"] = "verified"
            else:
                self.layout_results["create"] = "skipped" if self.cmd.skip else "not run"
            self.cmd.poll(settled=True)
            if self.cmd.skip or child is None:
                self.incomplete = True
            elif not self.cmd.end:
                self.begin("Ext4 file test", "Skip file test")
                self.epoch += 1
                if not self.cmd.stop_requested():
                    self.layout_results["filesystem"] = "unconfirmed"
                    formatted = filesystem.exercise_filesystem(self.target, child, spec, self.cmd)
                self.cmd.poll(settled=True)
                if self.cmd.skip:
                    self.layout_results["filesystem"] = "skipped"
                elif formatted and not self.cmd.end:
                    self.layout_results["filesystem"] = "verified"
                self.incomplete |= self.layout_results["filesystem"] != "verified"
        except OSError as exc:
            self.incomplete = self.uncertain = True
            self.cmd.log.say(f"  Filesystem step failed — {exc}", "error")
            self.checkpoint("after failure")
        self.begin("Remove temporary layout", "Skip cleanup")
        self.cmd.stop_requested()
        if self.cmd.skip:
            self.layout_results["cleanup"] = "skipped"
            self.cmd.log.say("  Layout left in place. Conflicting raw writes suppressed.", "warn")
            self.incomplete = True
            return False
        self.epoch += 1
        self.layout_results["cleanup"] = "unconfirmed"
        clear = filesystem.clean_layout(self.target, spec, self.cmd, child, formatted)
        if clear:
            self.layout_results["cleanup"] = "verified"
        self.incomplete |= not clear
        return clear

    def long_pass(self):
        skips, stalls, failures = 0, 0, 0
        stalled_since = None
        while self.done < self.length and not self.cmd.end:
            self.begin("Full " + self.plan.order.mode,
                       "Omit remaining long pass" if skips else "Defer long pass")
            if not ready(self.cmd, device.recheck, self.target):
                if self.cmd.end or skips:
                    return
                skips += 1
                self.checkpoint("return")
                continue
            self.cmd.log.require_debug()
            start = self.done
            self.epoch += 1
            self.long_attempts += 1
            self.cmd.log.record("attempt", number=self.long_attempts, extent=(start, self.length),
                                mode=self.plan.order.mode)
            self.done, reply = media.transfer(self.target, (start, self.length),
                                              self.plan.order.mode, self.cmd)
            self.cmd.poll(settled=True)
            if self.done == self.length:
                if reply.code:
                    raise OSError(f"Transfer returned {reply.code}. Check the final extent.")
                self.transfer_error = False
                return
            # A concurrent control cannot explain away an actual helper error or a short EOF.
            if not reply.cancelled:
                self.transfer_error = True
                self.cmd.log.say(f"  Incomplete transfer at {self.done:,}, exit {reply.code}", "warn")
            if reply.helper_error or reply.code in (125, 126, 127):
                self.checkpoint("after failure")
                raise OSError("Transfer tool unavailable or invalid reply")
            if self.cmd.end:
                return
            if self.cmd.skip:
                skips += 1
                if skips == 2:
                    self.cmd.log.say("  Remaining long pass omitted by operator", "warn")
                    return
                self.checkpoint("return")
                continue
            self.checkpoint("after failure")
            now = time.monotonic()
            stalls = 0 if self.done > start else stalls + 1
            if stalls <= 1:
                stalled_since = now
            failures = 1 if self.done > start else failures + 1
            delay = min(60, 2 ** min(failures - 1, 6))
            elapsed = now - stalled_since
            self.cmd.log.record("retry", offset=self.done, delay_s=delay, stalls=stalls,
                                stalled_s=elapsed, status=reply.code, attempt=self.long_attempts)
            if stalls:
                self.cmd.log.say(f"  No progress at {self.done:,} bytes for {elapsed:.0f}s "
                                 f"({stalls} attempts). Ctrl+C for controls.", "warn")
            self.begin(f"Waiting {delay}s before retry", "Defer long pass" if not skips else "Omit remainder")
            deadline = time.monotonic() + delay
            while time.monotonic() < deadline:
                self.cmd.poll()
                if self.cmd.end or self.cmd.skip:
                    break
                time.sleep(0.1)
            if self.cmd.skip:
                skips += 1
                if skips == 2:
                    return

    def receipt(self, result):
        log = self.cmd.log
        remaining = [self.done, self.length] if self.done < self.length else None
        layout = self.layout_results
        log.heading("Assessment")
        log.say(f"  Sample       {self.plan.sample}   {'verified' if self.verified else 'unconfirmed'}")
        if self.plan.layout:
            log.say(f"  Layout       GPT {layout['create']}   ext4 {layout['filesystem']}   "
                    f"removal {layout['cleanup']}")
            if layout["cleanup"] != "verified" and layout["create"] not in ("not run", "skipped"):
                log.say("  Check remaining layout on the selected disk before reuse.", "warn")
        else:
            log.say("  Layout       " + policy.layout_exception())
            layout = dict.fromkeys(layout, "not applicable")
        log.say(f"  Long {self.plan.order.mode}   {self.done:,} / {self.length:,} bytes")
        if remaining:
            log.say(f"  Outstanding  [{self.done:,}, {self.length:,}) bytes", "warn")
        log.record("order-outcome", grade=result.grade, reasons=result.reasons, complete=result.complete,
                   sample_verified=self.verified, layout=layout, mode=self.plan.order.mode,
                   long_confirmed=[0, self.done], long_outstanding=remaining,
                   long_attempts=self.long_attempts, ended=self.cmd.end,
                   final_observed=self.observations[-1].phase == "final")

    def execute_steps(self):
        self.begin("Write and compare sample", "Skip sample")
        self.epoch += 1
        self.verified = media.sample(self.target, self.plan.sample, self.cmd)
        self.cmd.log.record("sample", verified=self.verified, extent=self.plan.sample,
                            skipped=self.cmd.skip)
        if not self.verified:
            self.incomplete = True
            self.cmd.log.say("  No verified sample. Functional proof incomplete.", "warn")
        self.cmd.poll(settled=True)
        if self.cmd.end:
            return
        if self.plan.layout and not self.layout():
            return
        self.long_pass()


def execute(plan, target, commands):
    log = commands.log
    run = Run(plan, target, commands, observations=[plan.initial_health])
    with commands.controls():
        try:
            run.execute_steps()
        except (Unsafe, OSError, ValueError) as exc:
            run.uncertain = True
            log.record("order-error", phase=commands.step, error=repr(exc))
            log.say(f"  Stopped at {commands.step} — {exc}", "error")
        try:
            run.checkpoint("final")
        except (Unsafe, OSError, ValueError) as exc:
            run.settled = False
            log.say(f"  Final health unavailable — {exc}", "error")
        commands.poll(settled=True)
    result = assess(verified=run.verified, confirmed=run.done, requested=run.length,
                    observations=run.observations, continued=plan.order.continued_without_health,
                    settled=run.settled, uncertain=run.uncertain or run.transfer_error or log.debug_failed,
                    complete=not run.incomplete)
    run.receipt(result)
    return result

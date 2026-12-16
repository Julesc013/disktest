"""Single host traversal scheduler. The existing handlers still own I/O."""
import time

from . import command_builders, pending_work, runtime_errors, surface_work, text_formatting


def duration(seconds):
    minutes, second = divmod(max(0, int(seconds)), 60)
    hours, minute = divmod(minutes, 60)
    return ("%dh %02dm %02ds" % (hours, minute, second) if hours else
            "%dm %02ds" % (minute, second) if minute else "%ds" % second)


class SurfaceSession:
    def __init__(self, stage, config, runner, ui, ledger, device, fast, *, approved_checkpoints=()):
        self.runner, self.ui, self.ledger = runner, ui, ledger
        self.fast = fast and stage in ("read", "zero")
        self.device, self.sample = device, config.sample_bytes
        self.progress = surface_work.Progress(stage, config.surface_cycles, config.surface_seconds,
                                              config.surface_area, self.active_clock)
        self.full = False
        self.position = None
        self.retained_bytes = 0
        self.previous_bytes = 0
        self.remaining = None
        self.approved_checkpoints = approved_checkpoints
        self.interval = None
        self.next_byte = None
        self.pending_write = None

    def before_launch(self, argv):
        """Invalidate prior proof after the last clean stop, before any possible effect."""
        if self.progress.stopped():
            raise runtime_errors.SurfaceFinished(self.progress.reason)
        if self.pending_write is not None:
            expected, admit = self.pending_write
            if tuple(argv) != expected:
                raise runtime_errors.AuthorityConflict("Surface launch differs from the queued write")
            self.pending_write = None
            admit()

    def check_dispatch(self, scope):
        # Consume an exact ordered subrange. The transfer builder may split
        # the final unaligned block, but cannot expand or repeat the window.
        if (self.interval is None or scope.mode != self.progress.stage or scope.offset != self.next_byte
                or scope.length <= 0 or scope.offset + scope.length > sum(self.interval)):
            raise runtime_errors.AuthorityConflict("Transfer outside the active reviewed surface checkpoint")
        self.next_byte += scope.length

    def active_clock(self):
        now = getattr(self.runner, "surface_suspended_at", None)
        return ((time.monotonic() if now is None else now) - self.runner.paused_seconds
                - getattr(self.runner, "pending_surface_pause", 0.0))

    def issues(self):
        return tuple(row["summary"] for row in self.ledger.open_findings()) + tuple(self.ledger.open_notices())

    def status(self):
        p = self.progress
        issues = self.issues()
        grade = ("Investigating open findings" if issues else "FULL coverage earned" if self.full else
                 "FAST coverage earned" if self.fast and p.completed else
                 "FAST possible" if self.fast else "Full proof pending")
        active = p.elapsed()
        timed = " / " + duration(p.seconds) if p.seconds else ""
        progress = "%d / %d bytes" % (p.credited, p.planned)
        remaining = max(0, p.planned - p.credited)
        if p.planned:
            progress += " • %.2f%% • %s left" % (p.credited * 100 / p.planned, text_formatting.readable_bytes(remaining))
        fields = [("Surface", "%s • %s • cycle %d • %d completed of %s" % (
                    p.stage, p.area, p.started, p.completed, p.cycles or "time only")),
                ("Active time", duration(active) + timed),
                ("Verified this cycle", progress),
                ("Issues", "%d open%s" % (len(issues), " • " + str(issues[0]) if issues else "")),
                ("Coverage", grade + " • final checks pending")]
        if p.reason:
            fields.append(("Surface stop", p.reason))
        else:
            fields.append(("Finish after", "cycle %d or earlier limit" % (p.stop_at or p.completed + 1)))

        # Reused intervals are proof, but they did not consume active time
        # in this traversal. Use only freshly verified bytes for this rate.
        measured = self.previous_bytes + p.credited - self.retained_bytes
        if measured > 0 and active > 0 and remaining:
            rate = measured / active
            fields.insert(3, ("Verified rate", "%s/s • cycle ETA ~%s" %
                              (text_formatting.readable_bytes(int(rate)), duration(remaining / rate))))
        return fields

    def request(self, choice):
        p = self.progress
        changed = p.request(choice)
        if p.reason == "operator finish at checkpoint":
            message = "Finishing surface work after the current checkpoint settles."
        elif p.reason:
            message = "Surface stop already reached (%s)." % p.reason
        else:
            message = "Finishing after cycle %d or the earlier time limit." % p.stop_at
        if not changed and not (p.reason and p.reason != "operator finish at checkpoint"):
            message = "Keeping the earlier stop. " + message
        self.ui.say(message + " Remaining required checks will continue.")
        self.ui.event("surface.control", dict(p.snapshot(), request=choice, changed=changed), "debug")

    def summary(self, final=False):
        p = self.progress
        level = p.summary_level(final)
        if level:
            self.ui.say("Surface %s • %d cycle%s completed • %.1f s active" % (
                p.stage, p.completed, "" if p.completed == 1 else "s", p.elapsed()),
                minimum=level)

    def checkpoints(self, size, label):
        p = self.progress
        while not p.stopped():
            kept = ()
            if self.remaining is not None:
                kind = "persist" if p.stage == "zero" else p.stage
                kept = self.ledger.stage_current_ranges(p.stage, kind)
                if (p.area != "full" or p.cycles != 1 or p.seconds or
                        self.remaining != tuple(pending_work.outstanding_ranges(size, self.device.logical, kept))):
                    raise runtime_errors.AuthorityConflict("Continuation scope changed after Go")
                intervals = [(start + delta, count) for start, length in self.remaining
                             for delta, count in command_builders.checkpoint_ranges(length, self.device.logical)]
            elif p.area == "full" and self.approved_checkpoints:
                if size != sum(self.approved_checkpoints[-1]):
                    raise runtime_errors.AuthorityConflict("Full surface geometry differs from its approved checkpoints")
                intervals = self.approved_checkpoints
            else:
                intervals = surface_work.ranges(size, self.device.logical, p.area, p.completed + 1, self.sample)
            self.previous_bytes += p.credited
            if not p.begin(intervals):
                break
            if kept:
                p.credited = sum(hi - lo for lo, hi in kept)
                self.retained_bytes = p.credited
                p.planned += p.credited
            self.ui.event("surface.traversal", dict(p.snapshot(), retained=kept), "debug")
            finished = True
            for number, (offset, length) in enumerate(intervals, 1):
                if p.stopped():
                    finished = False
                    break
                cursor = self.ledger.cycle_cursor()
                if len(intervals) > 1:
                    self.ui.event("surface.checkpoint", {"label": label, "index": number, "cycle": p.started,
                        "count": len(intervals), "offset": offset, "length": length, "total": size}, "debug")
                self.interval = (offset, length)
                self.next_byte = offset
                try:
                    yield offset, length
                finally:
                    self.interval = None
                p.credited += self.ledger.fresh_checkpoint(cursor, p.stage, offset, length)
            if not finished:
                break
            if not p.complete():
                # Retain the ordinary handler's incident and exact-gap checks.
                p.reason = "unverified intervals"
                return
            self.full |= p.planned == size
            self.ui.event("surface.cycle", p.snapshot(), "debug")
            if not p.stopped():
                self.summary()
            if self.issues():
                p.reason = "open issues"
                break
        self.summary(final=True)
        if not self.full:
            raise runtime_errors.SurfaceFinished(p.reason or "shortened traversal")

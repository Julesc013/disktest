"""A12-01/02. Observe the terminal and fake native boundary independently."""
import json
from pathlib import Path
import tempfile
import time
import unittest

from disktest import job_history, journal_setup, runtime_errors
from support.question_pty import QuestionPTY
from support.workflow import environment


# No application event or plan is used to infer a dispatch. Only the fake
# native executor is instrumented, for every invocation including a restart.
TRACE = """
import pathlib
from disktest import simulation
root = pathlib.Path(%r)
os.environ.update(HOME=str(root), XDG_STATE_HOME=str(root / 'state'))
original = simulation.SimRunner._run
discover = simulation.SimProbe._discover
def topology(self, *args, **kwargs):
    if (root / 'swap').exists():
        self.runner.device.diskseq = "7702"
    return discover(self, *args, **kwargs)
simulation.SimProbe._discover = topology
def observed(self, argv, *args, **kwargs):
    with (root / 'calls').open('a') as stream:
        print(json.dumps([getattr(self.job_history, "job_id", ""), list(argv)]), file=stream)
    return original(self, argv, *args, **kwargs)
simulation.SimRunner._run = observed
print("EXIT", d.main(["--simulate","sata-hdd","--surface-action","skip",
                       "--interactive","--no-log","--color","never"]), flush=True)
"""


class LiveJob(unittest.TestCase):
    def test_same_serial_different_instance_denied(self):
        device, _, runner, probe, _ = environment("sata-hdd")
        runner.device.diskseq = "7702"
        self.assertEqual(runner.device.serial, device.serial)
        with self.assertRaises(runtime_errors.IdentityConflict):
            probe.revalidate(device)
        self.assertFalse(runner.payload_mutations or runner.full_read)

    def calls(self):
        return [json.loads(row) for row in (self.root / "calls").read_text().splitlines()]

    def preview(self, action="skip", *, options=(), short=True, samples=2):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        program = TRACE % temp.name
        if options:
            program = program.replace('"--surface-action","skip",', repr(list(options))[1:-1] + ',')
        elif action != "skip":
            program = program.replace('"skip"', '"%s","--surface-area","key"' % action)
        t = QuestionPTY(self, program, width=108)
        self.addCleanup(t.close)
        for prompt, answer in (("Device:", "1"), ("Does this model and serial", "yes"),
                               ("Brand/OEM on the physical", ""), ("Are all these work-order", "yes"),
                               ("Start this procedure", "yes")):
            t.wait(prompt, seconds=30)
            t.send(answer + "\r")
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and "Retry outstanding work" not in t.text:
            t.drain(.05)
            if "Completed run" in t.text or "EXIT " in t.text:
                self.fail("Job closed without offering remaining work: " + t.text[-720:])
        self.assertIn("Retry outstanding work", t.text[-2500:])
        # A rendered option precedes input readiness. The original prompt
        # must be behind the offset before waiting for the next Review.
        t.wait("Review job [Done]:", seconds=10)
        if not options:
            self.assertIn("FAST", t.text)
        before = self.calls()
        commands = [argv for _, argv in before]
        self.assertTrue(any("mklabel" in a for a in commands))
        self.assertEqual(sum("--rw=write" in a for a in commands), samples)
        self.assertTrue(any(a[0] == "e2fsck" for a in commands))
        self.assertTrue(any("--all" in a for a in commands))
        self.assertEqual(any("-t" in a and "short" in a for a in commands), short)
        mark = len(t.text)
        t.send("r\r")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            t.drain(.05)
            tail = t.text[mark:]
            if "Review a fresh attempt" in tail:
                t.send("yes\r")
                t.wait("Device:", after=mark, seconds=20)
                self.fail("Retry started another device wizard after FAST")
            if "Continue this job" in tail and "Go" in tail and "Continue [Back]:" in tail:
                break
        else:
            self.fail("Missing continuation preview: " + t.text[-1200:])
        self.assertIn("Destructive" if action == "write" else "No additional writes", tail)
        self.assertIn("final health", tail)
        self.assertEqual(before, self.calls())
        self.assertFalse(list(self.root.rglob("*.decision.json")))
        return t, mark, len(before)

    def test_live_review_recovers_omitted_firmware_and_only_missing_host_work(self):
        for flags, expected in (
                (("--set-step", "short=off", "--surface-action", "read"), ["short"]),
                (("--self-test", "none", "--surface-action", "skip"), ["short", "read"]),
                (("--self-test", "both", "--set-step", "long=off", "--surface-action", "read"), ["long"]),
                (("--self-test", "both", "--set-step", "short=off", "--set-step", "long=off",
                  "--surface-action", "skip"), ["short", "read", "long"])):
            with self.subTest(flags=flags):
                t, mark, cut = self.preview(options=flags, short="short" not in expected)
                for key in expected:
                    self.assertIn({"short": "SMART Short", "long": "SMART Long", "read": "Full read"}[key],
                                  t.text[mark:])
                self.assertIn("firmware", t.text[mark:].lower())
                self.assertFalse(list(self.root.rglob("*.decision.json")))
                t.send("g\r")
                t.wait("Completed run", after=mark, seconds=40)
                t.send("\r")
                t.wait("EXIT 0", seconds=15)
                self.assertNotIn("Device:", t.text[mark:])
                self.assertNotIn("Brand/OEM", t.text[mark:])
                self.assertEqual(len({job for job, _ in self.calls() if job}), 1)
                commands = [a for _, a in self.calls()[cut:]]
                actual = []
                for index, args in enumerate(commands):
                    if args[0] == "smartctl" and "-t" in args:
                        actual.append(args[args.index("-t")+1])
                    elif args[0] == "dd":
                        self.assertIn("of=/dev/null", args)
                        self.assertIn("count=2147484160", args)
                        actual.append("read")
                    self.assertNotIn(args[0], ("fio", "parted", "mkfs.ext4", "e2fsck", "blkdiscard"))
                    self.assertFalse(args[0] == "wipefs" and "--all" in args)
                self.assertEqual(actual, expected)
                [path] = self.root.rglob("*.job.jsonl")
                report = job_history.inspect_job(path, journal_setup.log_operator_identity(), simulated=True)
                self.assertEqual([r["run"] for r in report["revisions"]], [expected + ["post"]])
                self.assertEqual(report["decision"]["post"]["state"], "current")
                self.assertEqual(report["decision"]["result"]["disposition"], "pass")
                self.assertEqual(sum(r["key"] == "post" for r in report["historical_stage_terminals"]), 2)

    def test_missing_short_does_not_admit_existing_activity_or_expand_scope(self):
        from disktest import completion_actions
        from support.workflow import complete
        _, flow, _, _ = complete("hpe-hdd", step_overrides={"short": "off"})
        self.assertIsNone(completion_actions.live_preview(flow, "zero"))
        self.assertIsNone(completion_actions.live_preview(flow, "long"))
        for owner, field, value in ((flow.runner, "firmware_actor", object()),
                                    (flow.outcome, "partial_io_unknown", True),
                                    (flow.outcome, "unsuccessful_firmware", True),
                                    (flow.outcome, "session_interrupted", True)):
            with self.subTest(field=field):
                previous = getattr(owner, field)
                setattr(owner, field, value)
                self.assertIsNone(completion_actions.live_preview(flow))
                setattr(owner, field, previous)
        preview = completion_actions.live_preview(flow)
        self.assertIsNotNone(preview)
        delta, changed, _, _ = preview
        self.assertEqual(delta.run, ("short", "post"))
        self.assertEqual(flow.base_config.step_overrides, {"short": "off"})
        self.assertEqual(changed.step_overrides["short"], "on")
        self.assertFalse(changed.approved_plan_digest)

    def test_quiet_display_keeps_the_full_live_approval(self):
        for action in ("skip", "write"):
            with self.subTest(action=action):
                args = ["--output", "none", "--surface-action", action]
                if action == "write":
                    args.extend(("--surface-area", "key"))
                t, mark, index = self.preview(action, options=args)
                for field in ("Continue this job", "/dev/sdz", "Keep", "Next", "Effects", "Byte ranges"):
                    self.assertIn(field, t.text[mark:])
                t.send("b\r")
                t.wait("Review job [Done]:", after=mark, seconds=15)
                self.assertEqual(len(self.calls()), index)
                t.send("\r")
                t.wait("EXIT 5", after=mark, seconds=30)
                self.assertEqual(t.text[mark:].count("Decision ID:"), 1)
                self.assertEqual(t.text[mark:].count("PASS · FAST"), 1)
                self.assertEqual(len(list(self.root.rglob("*.decision.json"))), 1)

    def test_retry_reads_once_then_refreshes_health(self):
        t, mark, index = self.preview()
        t.send("g\r")
        t.wait("FULL", after=mark, seconds=45)
        t.wait("Completed run", after=mark, seconds=30)
        t.send("\r")
        t.wait("EXIT 0", seconds=30)
        self.assertNotIn("Device:", t.text[mark:])
        self.assertNotIn("Brand/OEM", t.text[mark:])
        all_calls = self.calls()
        self.assertEqual(len({job for job, _ in all_calls if job}), 1)
        after = [argv for _, argv in all_calls[index:]]
        reads = [a for a in after if a[0] == "dd"]
        self.assertEqual(len(reads), 1)
        for arg in ("if=/dev/sdz", "of=/dev/null", "count=2147484160"):
            self.assertIn(arg, reads[0])
        self.assertTrue(any(a[0] == "smartctl" for a in after[after.index(reads[0])+1:]))
        for a in after:
            self.assertNotIn(a[0], ("fio", "parted", "mkfs.ext4", "e2fsck", "blkdiscard"))
            self.assertFalse(a[0] == "wipefs" and "--all" in a or a[0] == "smartctl" and "-t" in a, a)
        self.assertEqual(len(list(self.root.rglob("*.decision.json"))), 1)
        report = job_history.inspect_job(next(self.root.rglob("*.job.jsonl")),
                                         journal_setup.log_operator_identity(), simulated=True)
        self.assertEqual(report["status"], "closed")
        self.assertEqual(report["decision"]["result"]["disposition"], "pass")
        self.assertEqual(len(report["revisions"]), 1)
        self.assertEqual(report["revisions"][0]["run"], ["read", "post"])
        self.assertEqual(report["header"]["surface_request"]["effective_minimum"], "fast")
        self.assertEqual(sum(row["key"] == "post" for row in report["historical_stage_terminals"]), 2)

    def test_change_to_long_then_finish_read_retains_the_same_job(self):
        t, mark, index = self.preview()
        self.assertIn("Change", t.text[mark:])
        change = len(t.text)
        t.send("c\r")
        t.wait("Change surface test [Back]:", after=change)
        self.assertIn("SMART Long", t.text[change:])
        amended = len(t.text)
        t.send("l\r")
        t.wait("Continue [Back]:", after=amended)
        self.assertIn("Run SMART Long", t.text[amended:])
        self.assertEqual(index, len(self.calls()))
        chosen = len(t.text)
        t.send("g\r")
        t.wait("Review job [Done]:", after=chosen, seconds=40)
        self.assertIn("FAST", t.text[chosen:])
        self.assertFalse(list(self.root.rglob("*.decision.json")))
        after = [argv for _, argv in self.calls()[index:]]
        self.assertEqual(sum("-t" in a and "long" in a for a in after), 1)
        self.assertFalse(any(a[0] in ("dd", "fio", "parted", "mkfs.ext4", "e2fsck") for a in after))
        second = len(t.text)
        t.send("r\r")
        t.wait("Continue [Back]:", after=second)
        t.send("g\r")
        t.wait("Completed run", after=second, seconds=40)
        t.send("\r")
        t.wait("EXIT 0", seconds=15)
        self.assertNotIn("Device:", t.text[mark:])
        self.assertEqual(len({job for job, _ in self.calls() if job}), 1)
        self.assertEqual(sum(a[0] == "dd" for _, a in self.calls()[index:]), 1)
        self.assertEqual(sum("-t" in a for _, a in self.calls()[index:]), 1)
        self.assertEqual(sum("mklabel" in a for _, a in self.calls()), 1)
        report = job_history.inspect_job(next(self.root.rglob("*.job.jsonl")),
                                         journal_setup.log_operator_identity(), simulated=True)
        self.assertEqual([r["run"] for r in report["revisions"]], [["long", "post"], ["read", "post"]])
        self.assertEqual(sum(r["key"] == "post" for r in report["historical_stage_terminals"]), 3)
        self.assertEqual(report["decision"]["result"]["disposition"], "pass")

    def test_change_partial_zero_to_read_never_restarts_a_write(self):
        t, mark, index = self.preview("write")
        self.assertIn("Change", t.text[mark:])
        change = len(t.text)
        t.send("c\r")
        t.wait("Change surface test [Back]:", after=change)
        self.assertIn("Full read", t.text[change:])
        amended = len(t.text)
        t.send("r\r")
        t.wait("Continue [Back]:", after=amended)
        self.assertIn("No additional writes", t.text[amended:])
        self.assertEqual(index, len(self.calls()))
        t.send("g\r")
        t.wait("Completed run", after=mark, seconds=35)
        t.send("\r")
        t.wait("EXIT 0", seconds=15)
        after = [argv for _, argv in self.calls()[index:]]
        self.assertEqual(sum(a[0] == "dd" and "of=/dev/null" in a for a in after), 1)
        self.assertFalse(any(a[0] in ("fio", "parted", "mkfs.ext4") or
                             a[0] == "dd" and "of=/dev/sdz" in a or "--all" in a and a[0] == "wipefs"
                             for a in after))
        report = job_history.inspect_job(next(self.root.rglob("*.job.jsonl")),
                                         journal_setup.log_operator_identity(), simulated=True)
        self.assertEqual(report["revisions"][0]["run"], ["read", "post"])
        self.assertEqual(report["decision"]["result"]["disposition"], "pass")

    def test_only_explicit_new_test_restarts_setup_and_save_follows_commit(self):
        for key, prompt in (("n", "Device:"), ("s", "Report destination")):
            with self.subTest(action=key):
                t, mark, index = self.preview()
                t.send("b\r")
                t.wait("Review job [Done]:", after=mark)
                self.assertFalse(list(self.root.rglob("*.decision.json")))
                offset = len(t.text)
                t.send(key + "\r")
                t.wait(prompt, after=offset, seconds=30)
                self.assertIn("PASS · FAST", t.text[offset:])
                self.assertEqual(len(list(self.root.rglob("*.decision.json"))), 1)
                self.assertFalse(any(a[0] in ("dd", "fio", "parted", "mkfs.ext4") for _, a in self.calls()[index:]))
                if key == "s":
                    t.send(str(self.root / "assessment.txt") + "\r")
                    t.wait("Completed run", after=offset, seconds=20)
                    t.send("\r")
                    t.wait("EXIT 5")
                    self.assertIn("FAST", (self.root / "assessment.txt").read_text())

    def test_swap_at_go_refuses_dispatch(self):
        t, mark, index = self.preview()
        (self.root / "swap").touch()
        t.send("g\r")
        t.wait("changed", after=mark, seconds=30)
        t.wait("Completed run", after=mark, seconds=30)
        t.send("\r")
        t.wait("EXIT", seconds=30)
        self.assertNotIn("PASS · FULL", t.text[mark:])
        self.assertNotIn("DISKTEST ERROR", t.text[mark:])
        self.assertIn("STOP", t.text[mark:])
        report = job_history.inspect_job(next(self.root.rglob("*.job.jsonl")),
                                         journal_setup.log_operator_identity(), simulated=True)
        self.assertEqual(report["decision"]["post"]["state"], "prohibited")
        self.assertFalse(report["revisions"])
        for _, a in self.calls()[index:]:
            self.assertNotIn(a[0], ("dd", "fio", "parted", "mkfs.ext4", "e2fsck", "blkdiscard"))
            self.assertFalse(a[0] == "wipefs" and "--all" in a or a[0] == "smartctl" and "-t" in a, a)

    def test_sparse_proof_and_invalidated_tail_leave_only_exact_gaps(self):
        def extents(calls, write):
            result = []
            for _, argv in calls:
                if argv[0] != "dd":
                    continue
                opts = dict(arg.split("=", 1) for arg in argv[1:])
                self.assertEqual(opts["of"] if write else opts["if"], "/dev/sdz")
                start = int(opts.get("seek" if write else "skip", 0))
                result.append((start, start + int(opts["count"])))
            return result

        for action, minimum, short in (("read", "fast", True), ("write", "fast", True),
                                       ("write", "full", True), ("write", "full", False)):
            with self.subTest(action=action, minimum=minimum, short=short):
                options = []
                if minimum == "full":
                    options = ["--surface-action", action, "--surface-area", "key", "--surface-minimum", minimum]
                    if not short:
                        options += ["--set-step", "short=off"]
                t, mark, index = self.preview(action, options=options, short=short,
                                              samples=1 if minimum == "full" else 2)
                if minimum == "full":
                    self.assertNotIn("FAST eligible", t.text[mark:])
                    self.assertNotIn("Change surface test", t.text[mark:])
                write = action == "write"
                retained = extents(self.calls(), write)
                self.assertGreater(len(retained), 1)
                if write and minimum == "fast":
                    # The final sample overwrote part of the old zero pattern.
                    sample = next(a for _, a in self.calls() if "--rw=write" in a and "--filename=/dev/sdz" in a)
                    start = int(next(k[9:] for k in sample if k.startswith("--offset=")))
                    retained = [(lo, min(hi, start)) for lo, hi in retained if lo < start]
                t.send("g\r")
                t.wait("Completed run", after=mark, seconds=35)
                t.send("\r")
                t.wait("EXIT", seconds=15)
                self.assertIn("EXIT 0", t.text[mark:], t.text[-1200:])
                self.assertNotIn("Coverage evidence incomplete", t.text[mark:])
                added = self.calls()[index:]
                self.assertEqual(sum("short" in a and "-t" in a for _, a in added), int(not short))
                cursor = 0
                for lo, hi in sorted(retained + extents(added, write)):
                    self.assertEqual(lo, cursor)
                    self.assertGreater(hi, lo)
                    cursor = hi
                self.assertEqual(cursor, 2**31 + 512)
                self.assertFalse(any(a[0] in ("parted", "mkfs.ext4", "fio") or "--all" in a and a[0] == "wipefs"
                                     for _, a in added))
                report = job_history.inspect_job(next(self.root.rglob("*.job.jsonl")),
                                                 journal_setup.log_operator_identity(), simulated=True)
                self.assertEqual(report["status"], "closed")
                self.assertEqual(report["decision"]["result"]["disposition"], "pass")


class IntervalProof(unittest.TestCase):
    def test_last_sector_and_equal_total_do_not_hide_holes(self):
        from disktest.pending_work import outstanding_ranges
        half, block = 16 * 2**30, 512
        size = half * 2 + block
        self.assertEqual(list(outstanding_ranges(size, block, [(0, half)])), [(half, half + block)])
        self.assertEqual(list(outstanding_ranges(size, block, [(0, size-block)])), [(size-block, block)])
        self.assertEqual(list(outstanding_ranges(size, block, [(0, half), (half+block, size)])), [(half, block)])
        for broken in ([(0, half), (0, half)], [(half, size), (0, half)],
                       [(0, half+1)], [(0, size+block)], [(-block, half)]):
            with self.assertRaises(ValueError):
                list(outstanding_ranges(size, block, broken))

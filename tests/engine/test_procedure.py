"""Scripted control races at the boundary of a real approved order."""
import unittest
from unittest.mock import patch

from disktest.model import Completion, Unsafe
from .bench import Bench, LENGTH


class ControlFlow(unittest.TestCase):
    def run_actions(self, *actions):
        intervals = []
        job = Bench()
        def transfer(target, span, mode, commands):
            intervals.append(span)
            action = actions[len(intervals)-1]
            commands.skip = action == "skip"
            commands.end = action == "end"
            if action == "lost":
                raise Unsafe("changed identity")
            end = span[1] if action == "done" else span[0]+512
            return end, Completion(("dd",), 0 if action == "done" else 1, "", "")
        with patch("disktest.media.transfer", transfer):
            job.run(["fictional"])
        return intervals, job

    def test_skip_twice_and_end(self):
        spans, job = self.run_actions("skip", "skip")
        self.assertEqual(spans, [(0, LENGTH), (512, LENGTH)])
        self.assertEqual(job.phases, ["initial", "return", "final"])
        self.assertIn("Limited coverage", job.text)
        self.assertIn("Incomplete", job.text)
        self.assertEqual(job.code, 2)
        spans, job = self.run_actions("end")
        self.assertEqual(spans, [(0, LENGTH)])
        self.assertEqual(job.phases, ["initial", "final"])
        self.assertIn("Assessment", job.text)
        self.assertIn("Limited coverage", job.text)

    def test_health_between_retries(self):
        spans, job = self.run_actions("error", "error", "done")
        self.assertEqual(spans, [(0, LENGTH), (512, LENGTH), (1024, LENGTH)])
        self.assertEqual(job.phases, ["initial", "after failure", "after failure", "final"])
        self.assertEqual(job.code, 0)
        self.assertIn("PASS", job.text)

    def test_unbound_transfer_has_no_positive_grade(self):
        _, job = self.run_actions("lost")
        self.assertNotIn("PASS", job.text)
        self.assertIn("changed identity", job.text)
        self.assertEqual(job.code, 2)

    def test_binding_lost_during_final_observation(self):
        job = Bench()
        original = job.verify
        def verify(target):
            if "final" in job.phases:
                raise Unsafe("Replacement during final query")
            original(target)
        job.verify = verify
        job.run(["fictional"])
        self.assertIn("Replacement during final query", job.text)
        self.assertNotIn("PASS", job.text)
        self.assertEqual(job.code, 2)

    def test_end_after_open_transfer_error_has_no_pass(self):
        _, job = self.run_actions("error", "end")
        self.assertNotIn("PASS", job.text)
        self.assertIn("Unresolved", job.text)
        self.assertEqual(job.code, 2)

    def test_control_at_last_preflight_can_stop_before_dd(self):
        from disktest.command import Commands
        submitted = Bench()
        original = Commands.begin
        def begin(cmd, step, status, skip_text=""):
            original(cmd, step, status, skip_text)
            if step.startswith("Full "):
                cmd.interrupted = True
        with patch.object(Commands, "begin", begin), patch("select.select",return_value=([1],[],[])):
            submitted.run(["fictional"], "QO123456\nExample\ny\ny\ne\n")
        self.assertNotIn("$ dd ", submitted.text)
        self.assertIn("Limited coverage", submitted.text)
        self.assertIn("Final health", submitted.text)

    def test_native_error_or_short_success_racing_end_cannot_pass(self):
        for code in (0, 1, -9, -15):
            def fault(target, span, mode, commands):
                commands.end = True
                return 512, Completion(("dd",), code, "", "short or failed without our cancellation")
            with self.subTest(status=code), patch("disktest.media.transfer", fault):
                job = Bench().run(["fictional"])
                self.assertEqual(job.code, 2)
                self.assertIn("Final health", job.text)
                self.assertNotIn("PASS", job.text)
                self.assertIn("Unresolved", job.text)

    def test_native_error_on_second_skip_cannot_pass(self):
        _, job = self.run_actions("skip", "skip")
        self.assertNotIn("PASS", job.text)
        self.assertIn("Unresolved", job.text)

    def test_requested_and_observed_stop_allows_disclosed_sample_result(self):
        def confirmed_stop(target, span, mode, commands):
            commands.end = True
            return 512, Completion(("dd",), -15, "", "", cancelled=True)
        with patch("disktest.media.transfer", confirmed_stop):
            job = Bench().run(["fictional"])
        self.assertIn("PASS", job.text)
        self.assertIn("Limited coverage", job.text)
        self.assertIn("Incomplete", job.text)
        self.assertEqual(job.code, 2)

    def test_child_error_after_actual_prefix_is_retained_at_flush(self):
        import sys
        from disktest.command import Commands
        from disktest import media
        original, persist = Commands.run, media.persist
        def prefix(cmd, argv, **options):
            if argv[0] == "dd":
                prog = "import os; os.write(1, bytes(512)); os.write(2, b'output error'); raise SystemExit(1)"
                argv = (sys.executable, "-IBS", "-c", prog)
            return original(cmd, argv, **options)
        def end(target, commands):
            persist(target, commands)
            if commands.step.startswith("Full "):
                commands.end = True
        with patch.object(Commands, "run", prefix), patch.object(media, "persist", end):
            job = Bench().run(["fictional"])
        self.assertEqual(job.after[:512], bytes(512))
        self.assertEqual(job.after[512:1024], b"X" * 512)
        self.assertIn("output error", job.text)
        self.assertNotIn("PASS", job.text)
        self.assertEqual(job.code, 2)

    def test_overnight_no_progress_does_not_become_a_pass(self):
        """Advance only the retry clock. The operator ends after 12 simulated hours."""
        from types import SimpleNamespace
        from disktest import procedure
        elapsed = 0.0
        attempts = []

        def advance(seconds):
            nonlocal elapsed
            elapsed += seconds

        def transfer(target, span, mode, commands):
            attempts.append(elapsed)
            self.assertEqual(span, (0, LENGTH))
            self.assertLess(len(attempts), 1000, "Retry without backoff")
            if elapsed >= 12 * 3600:
                commands.end = True
                return 0, Completion(("dd",), -15, "", "operator ended", cancelled=True)
            return 0, Completion(("dd",), 1, "", "unresolved transfer error")

        clock = SimpleNamespace(monotonic=lambda: elapsed, sleep=advance)
        with patch.object(procedure, "time", clock), patch("disktest.media.transfer", transfer):
            job = Bench().run(["fictional"])
        self.assertGreaterEqual(elapsed, 12 * 3600)
        self.assertLess(elapsed, 12 * 3600 + 61)
        self.assertGreater(len(attempts), 700)
        self.assertEqual(job.phases, ["initial"] + ["after failure"] * (len(attempts)-1) + ["final"])
        self.assertIn("Insufficient evidence", job.text)
        self.assertIn(f"0 / {LENGTH:,} bytes", job.text)
        self.assertNotIn("PASS", job.text)
        self.assertEqual(job.code, 2)

    def test_wait_is_interruptible_and_records_an_exact_retry(self):
        import json
        from disktest.command import Commands
        native = Commands.poll

        def stop(cmd, settled=False):
            if cmd.step.startswith("Waiting"):
                cmd.end = True
            native(cmd, settled)

        with patch.object(Commands, "poll", stop):
            spans, job = self.run_actions("error")
        self.assertEqual(spans, [(0, LENGTH)])
        rows = [json.loads(line) for line in job.debug[0].splitlines()]
        retry, = [row for row in rows if row["kind"] == "retry"]
        self.assertEqual((retry["offset"], retry["delay_s"], retry["stalls"]), (512, 1, 0))
        self.assertEqual(job.phases, ["initial", "after failure", "final"])
        self.assertNotIn("PASS", job.text)

    def test_first_no_progress_after_partial_failure_preserves_backoff(self):
        import json
        from types import SimpleNamespace
        from disktest import procedure
        clock = SimpleNamespace(now=0)
        clock.monotonic = lambda: clock.now
        clock.sleep = lambda seconds: setattr(clock, "now", clock.now + seconds)
        results = iter((512, 512, LENGTH))

        def attempt(target, span, mode, commands):
            end = next(results)
            return end, Completion(("dd",), int(end != LENGTH), "", "")

        with patch.object(procedure, "time", clock), patch("disktest.media.transfer", attempt):
            job = Bench().run(["fictional"])
        retries = [row for row in map(json.loads, job.debug[0].splitlines()) if row["kind"] == "retry"]
        self.assertEqual([(row["delay_s"], row["stalls"]) for row in retries], [(1, 0), (2, 1)])
        self.assertEqual(job.code, 0)

    def test_control_during_the_last_binding_check_precedes_dispatch(self):
        from disktest.command import Commands
        for step in ("Write and compare sample", "Full zero"):
            for decision in ("e", "r"):
                with self.subTest(step=step, decision=decision):
                    job = Bench()
                    calls = []
                    native = Commands.begin
                    verify = job.verify

                    def watch(cmd, *args, **kwargs):
                        self.control = cmd
                        native(cmd, *args, **kwargs)

                    def check(target):
                        verify(target)
                        cmd = self.control
                        if cmd.step == step:
                            calls.append(cmd.step)
                            if len(calls) == 1:
                                cmd.interrupted = True

                    job.verify = check
                    with patch.object(Commands, "begin", watch), patch("select.select", return_value=([1], [], [])):
                        job.run(["fictional"], "Q\nBrand\ny\ny\n" + decision + "\n")
                    if decision == "e":
                        self.assertNotIn("$ dd ", job.text)
                        self.assertEqual(job.code, 2)
                        if step.startswith("Write"):
                            self.assertTrue(job.before == job.after)
                    else:
                        self.assertGreaterEqual(len(calls), 2)
                        self.assertEqual(job.code, 0)

    def test_skip_cannot_defer_an_invalid_transfer(self):
        def failure(target, span, mode, cmd):
            cmd.skip = True
            return span[0], Completion(("dd",), 127, "", "missing", helper_error=True)
        with patch("disktest.media.transfer", side_effect=failure) as transfer:
            job = Bench().run(["fictional"])
        self.assertEqual(transfer.call_count, 1)
        self.assertIn("invalid reply", job.text)
        self.assertNotIn("PASS", job.text)

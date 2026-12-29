"""A22/A23. Real foreground signals at dispatch and during descendant custody."""
from contextlib import redirect_stdout
from io import StringIO
import os
import signal
import subprocess
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from disktest import workflow
from disktest.simulation import rehearse
from .test_file_workloads import exercise, report
from disktest.controls import Actor
from disktest.evidence import replay
from disktest.supervision import Transfer, supervised_write


class LiveInterrupt(TestCase):
    def test_scripted_sigint_during_staging_refuses_first_byte(self):
        spawn = subprocess.Popen
        for interrupt in (False, True):
            seen = []
            def stage(*args, **kwargs):
                child = spawn(*args, **kwargs)
                seen.append(child)
                if interrupt and len(seen) == 1:
                    os.kill(os.getpid(), signal.SIGINT)
                return child
            out = StringIO()
            with self.subTest(interrupt=interrupt), redirect_stdout(StringIO()), patch("subprocess.Popen", stage):
                old = signal.getsignal(signal.SIGINT)
                self.assertEqual(rehearse.exercise("write", report_to=out), 3 if interrupt else 0)
                self.assertIs(signal.getsignal(signal.SIGINT), old)
                self.assertTrue(all(p.poll() is not None for p in seen))
                self.assertEqual(len(seen), 1 if interrupt else 2)
                records = out.getvalue()
                self.assertIn("Charged samples  %d bytes" % (0 if interrupt else 512), records)
                self.assertEqual("Effect  #2 complete" in records, not interrupt)
                self.assertIn("Result  " + ("No grade" if interrupt else "PASS"), records)

    def test_interrupt_shows_owned_worker_before_waiting_descendant_releases(self):
        seen = []
        turns = []
        poll = Transfer.poll
        def observe(job, now, **options):
            poll(job, now, **options)
            if job.held and job.leader_exited and not job.process.stdin.closed:
                turns.append(now)
                if len(turns) == 1:
                    signal.raise_signal(signal.SIGINT)
                if len(turns) == 5:
                    job.release()
        def launch(*args, **kwargs):
            return supervised_write(*args, hold=True, **kwargs)
        def panel(s, now):
            seen.append((s.actor, len(turns), s.active is not None))

        with exercise("write") as (s, worker, root, file), redirect_stdout(StringIO()), \
                patch.object(Transfer, "poll", observe), patch.object(rehearse, "supervised_write", launch), \
                patch.object(workflow, "show_panel", panel), patch.object(rehearse, "sleep"), \
                patch.object(workflow, "ask", return_value="end"):
            def dispatch(worker, ticket, now):
                s.settle(ticket, report(s, worker, ticket), now)
            source = SimpleNamespace(drive=None, recorder=None, attach=lambda *_: None, dispatch=dispatch)
            provider = rehearse.FileOrder(source, file, None, None)
            workflow.run(SimpleNamespace(session=s), True, provider)
            self.assertTrue(seen)
            self.assertEqual(seen[0], (Actor.PAUSE_REQUESTED, 1, True))
            # The original panel must refresh when the worker settles,
            # before the menu can block waiting for the operator.
            self.assertEqual(seen[-1], (Actor.IDLE, 5, False))
            self.assertEqual(s.actor, Actor.IDLE)
            self.assertEqual(len(turns), 5)
            self.assertIsNone(s.decision().grade)
            self.assertEqual(s.choose(s.clock).method, "review")
            history = replay(root, s.journal_witness).history
            self.assertEqual(history.sample_bytes, 512)
            self.assertFalse(history.outstanding or history.unresolved)

    def test_signal_during_panel_paint_is_handled_before_blocking_input(self):
        from disktest.execution import run_session
        from .bench import Bench

        for sig in (None, signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=sig):
                b = Bench()
                b.admit()
                s = b.session
                seen = []
                def show(*_):
                    seen.append("panel")
                    if sig and len(seen) == 1:
                        signal.raise_signal(sig)
                def ask(_):
                    seen.append("read")
                    return "resume"
                connected = run_session(lambda: s, submit=None, transfer=None,
                                        show=show, prompt=ask, interactive=True,
                                        repaint=lambda *_: signal.raise_signal(signal.SIGINT),
                                        suspend=lambda _: bool(seen))
                if sig in (signal.SIGTERM, signal.SIGHUP):
                    self.assertEqual(seen, ["panel"])
                    self.assertFalse(connected)
                    self.assertEqual(s.stop.value, "end")
                else:
                    self.assertEqual(seen, ["panel"] * (2 if sig else 1) + ["read"])
                    self.assertTrue(connected)
                    self.assertIsNone(s.stop)
                self.assertFalse(s.panel_open)
                self.assertIsNone(s.active)

    def test_panel_accepts_its_displayed_commands_and_rejects_an_unrelated_skip(self):
        from disktest.execution import run_session
        from .bench import Bench
        for response in ("End run", "Finish unit", "Skip write", "skip"):
            with self.subTest(command=response):
                b = Bench()
                b.admit()
                s = b.session
                b.expect("baseline")
                replies = iter(["skip zero", response, "resume"])
                replies_seen = []
                def ask(_):
                    value = next(replies)
                    replies_seen.append(value)
                    return value
                def repaint(*_):
                    if not replies_seen:
                        signal.raise_signal(signal.SIGINT)
                    else:
                        raise StopIteration
                with self.assertRaises(StopIteration):
                    run_session(lambda: s, submit=None, transfer=None, show=lambda *args: None, prompt=ask,
                                repaint=repaint, interactive=True)
                self.assertEqual(replies_seen, ["skip zero", response])
                if response.lower().startswith("skip"):
                    self.assertEqual(s.skipped, {"write"})
                else:
                    self.assertEqual(s.stop.value, response.split()[0].lower())

    def test_skip_entered_during_comparison_cannot_move_to_the_whole_drive(self):
        from disktest import execution
        from .bench import Bench

        for first, second, skipped in (("s", "resume", set()), ("skip", "s", {"zero"}),
                                       ("skip compare", "end", set()), ("end", None, set())):
            with self.subTest(first=first, second=second):
                b = Bench()
                b.admit()
                b.expect("baseline write flush")
                s = b.session
                seen, replies = [], []

                def submit(ticket, now):
                    self.assertEqual(ticket.action.method, "compare")
                    signal.raise_signal(signal.SIGINT)
                    return lambda at: s.settle(ticket, b.perform(ticket.action), at)

                def answer(_):
                    self.assertLess(len(replies), 2)
                    replies.append(first if not replies else second)
                    return replies[-1]

                # No complete line until the comparison returns. The redraw
                # cannot tell which of the two panels the technician answered.
                with patch.object(execution, "_ready", return_value=False):
                    execution.run_session(lambda: s, submit=submit, transfer=None,
                        show=lambda session, now: seen.append(session.skippable()),
                        prompt=answer, repaint=lambda *_: None, interactive=True,
                        suspend=lambda session: bool(replies))
                self.assertEqual(seen[:2], ["compare", "zero"])
                self.assertEqual(replies, [first, second] if second else [first])
                self.assertEqual(s.skipped, skipped)
                self.assertFalse(b.spans("zero"))
                self.assertEqual(bool(s.stop), "end" in replies)

    def test_queued_controls_before_settlement_cannot_skip_the_next_pass(self):
        import pty
        import select
        import sys
        from disktest import execution
        from .bench import Bench

        for queued, stop in ((b"s\ns\n",False),(b"d\nskip\n",False),(b"?\ns",False),(b"s\ne\n",True)):
            with self.subTest(queued=queued):
                b = Bench()
                b.admit()
                b.expect("baseline write flush")
                s = b.session
                master, slave = pty.openpty()
                self.addCleanup(os.close, master)
                answers = []

                def submit(ticket, now):
                    signal.raise_signal(signal.SIGINT)
                    def observe(at):
                        os.write(master,queued)
                        self.assertTrue(select.select([slave],[],[],2)[0])
                        s.settle(ticket,b.perform(ticket.action),at)
                    return observe

                def answer(_):
                    if not execution._ready():
                        # A delimiter completes any old partial line before a new Resume.
                        os.write(master,b"\nr\n")
                    self.assertTrue(select.select([slave],[],[],2)[0])
                    answers.append(os.read(slave,4096).decode().strip())
                    self.assertLessEqual(len(answers),5)
                    return answers[-1]

                with os.fdopen(slave,"r") as reader, patch.object(sys,"stdin",reader):
                    execution.run_session(lambda:s,submit=submit,transfer=None,show=lambda *_:None,
                        prompt=answer,repaint=lambda *_:None,interactive=True,suspend=lambda _:bool(answers))
                self.assertFalse(s.skipped)
                self.assertEqual(answers[-1],"e" if stop else "r")
                self.assertEqual(bool(s.stop),stop)

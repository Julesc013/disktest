"""A04/A11/A14/A16/A24/A28. Verify the held scratch image through the closing decision."""
from io import BytesIO, StringIO
from unittest import TestCase
from unittest.mock import patch

from disktest import ext4
from disktest.controls import Command, ControlRequest
from disktest.evidence import replay
from disktest.report import export_prefix, verify_saved_report
from .test_ext4_order import ORDER, tool, trial
from .test_scratch_file import ready, step


def change(which, unit, layout, image):
    if which == "first":
        image.write(0, layout.windows[-1][1][:unit])
    if which == "last":
        image.write(image.capacity-unit, layout.windows[0][1][-unit:])
    if which == "lost-sample":
        image.write(0, bytes(unit))
    if which == "array":
        image.write(2*unit+7, b"!")


class ScratchCloseout(TestCase):
    def test_the_close_decision_rechecks_both_windows_and_the_exact_endpoint_sample(self):
        for unit in (512, 4096):
            for filesystem in (False, True):
                for which in ("intact", "first", "last", "array", "lost-sample"):
                    for moment in ("review", "exit"):
                        with self.subTest(unit=unit, filesystem=filesystem, which=which, moment=moment), \
                                (trial(unit) if filesystem else ready(unit)) as row, patch.object(ext4, "_invoke", tool):
                            s, layout, worker, image, changes, live, root = row
                            for name in ORDER:
                                step(s, layout, worker, name)
                            self.assertTrue(s.decision().complete)
                            change(which, unit, layout, image)
                            with patch.object(image, "write", side_effect=AssertionError("unapproved repair")):
                                if moment == "review":
                                    self.assertEqual(s.review_binding(0), which == "intact")
                                if not s.lost:
                                    ok = s.control(ControlRequest(s.control_revision, None, Command.EXIT))
                                    self.assertEqual(ok, which == "intact")
                            self.assertEqual(s.closed, which == "intact")
                            self.assertEqual(s.lost, which != "intact")
                            state = replay(root, s.journal_witness)
                            self.assertTrue(state.verified)
                            self.assertEqual(state.history.review.method, "exit" if s.closed else "custody")
                            self.assertEqual(state.history.review.decision.grade, "PASS" if s.closed else None)
                            text = StringIO()
                            export_prefix(root, s.journal_witness, text)
                            self.assertEqual(verify_saved_report(root, BytesIO(text.getvalue().encode()),
                                                                 incomplete=s.lost), "offline")
                            if s.lost:
                                self.assertNotIn("Result  PASS", text.getvalue())

    def test_a_stale_verify_reply_or_late_change_cannot_reach_the_post_review(self):
        for moment in ("verify", "post"):
            for which in ("intact", "first", "last", "lost-sample"):
                with self.subTest(moment=moment, which=which), ready() as row:
                    s, layout, worker, image, changes, live, root = row
                    for name in ORDER[:ORDER.index(moment)]:
                        step(s, layout, worker, name)
                    if moment == "verify":
                        t = s.launch(s.choose(0), s.plan.target, 0)
                        report = worker.execute(t)
                        self.assertEqual(report.result, "blank")
                        change(which, 512, layout, image)
                        s.settle(t, report, 0)
                    else:
                        change(which, 512, layout, image)
                        step(s, layout, worker, "post")
                    self.assertEqual(s.lost, which != "intact")
                    if s.lost:
                        self.assertNotIn(moment, s.proofs)
                        self.assertIsNone(replay(root, s.journal_witness).history.review.decision.grade)


class ScratchEnd(TestCase):
    def test_end_before_the_first_parent_submission_withdraws_only_unissued_work(self):
        from disktest.records import Settlement
        for moment in ("staging", "last-view", "backup", "cleanup"):
            for command in (Command.END, Command.FINISH):
                with self.subTest(moment=moment, command=command), trial() as row:
                    s, layout, worker, image, changes, live, root = row
                    write = image.write
                    issued, signals = [], []
                    staged = False
                    def stop():
                        state = s.control_status()
                        signals.append((state.ticket, len(issued)))
                        self.assertTrue(s.control(ControlRequest(state.revision, state.ticket, command)))
                    def invoke(name, fd, identity):
                        nonlocal staged
                        result = tool(name, fd, identity)
                        if not staged:
                            staged = True
                            if moment == "staging":
                                stop()
                        return result
                    def observe():
                        if moment == "last-view" and staged and not signals:
                            stop()
                        return live[0]
                    def submit(offset, data):
                        receipt = write(offset, data)
                        issued.append((offset, len(data)))
                        if (moment == "backup" and len(issued)==1) or (moment == "cleanup" and len(issued)==4):
                            stop()
                        return receipt
                    with patch.object(ext4, "_invoke", invoke), patch.object(image, "write", submit), \
                            patch.object(s.binding, "observe", observe):
                        for _ in range(16):
                            method = s.choose(0).method
                            if method == "review":
                                break
                            self.assertIn(method, ORDER)
                            step(s, layout, worker, method)
                    self.assertEqual(len(signals), 1)
                    self.assertEqual(s.choose(0).method, "review")
                    self.assertIsNone(s.decision().grade)
                    self.assertTrue({"verify", "post"}.issubset(s.proofs))
                    self.assertEqual(image.read(0, image.capacity), bytes(image.capacity))
                    unissued = command is Command.END and moment in ("staging", "last-view")
                    self.assertEqual(len(issued), 0 if unissued else 6)
                    self.assertEqual(changes, [] if unissued else [True, False])
                    state = replay(root, s.journal_witness)
                    self.assertFalse(state.history.unresolved)
                    self.assertEqual(state.history.sample_bytes, 0)
                    self.assertEqual(state.history.child_bytes, 0 if unissued else 2*(12 << 20))
                    self.assertEqual([r.effect for r in state.synced if type(r) is Settlement],
                                     ["absent"] if unissued else ["complete", "complete"])

    def test_live_worker_acknowledges_panel_finish_or_resume_at_the_submission_gate(self):
        from disktest.controls import Actor
        from disktest.execution import control
        from disktest.records import Settlement
        for point in ("creator", "intent"):
            for command in (Command.END, Command.FINISH, Command.RESUME, None):
                with self.subTest(point=point, command=command), trial() as row:
                    s, layout, worker, file, changes, live, root = row
                    stage = False
                    signals = []
                    def panel():
                        signals.append(command)
                        self.assertTrue(control(s, Command.INTERRUPT))
                        self.assertIs(s.actor, Actor.PAUSE_REQUESTED)
                        if command:
                            self.assertTrue(control(s, command))
                    def invoke(name, fd, identity):
                        nonlocal stage
                        result = tool(name, fd, identity)
                        if not stage:
                            stage = True
                            if point == "creator":
                                panel()
                        return result
                    check = s.check_pending_intent
                    def observe(ticket):
                        check(ticket)
                        if point == "intent" and stage and not signals and not changes and not s.binding.changed:
                            panel()
                    step(s, layout, worker, "baseline")
                    with patch.object(ext4, "_invoke", invoke), patch.object(s, "check_pending_intent", observe):
                        step(s, layout, worker, "label")
                    self.assertEqual(signals, [command])
                    proceed = command in (Command.FINISH, Command.RESUME)
                    self.assertEqual(changes, [True] if proceed else [])
                    self.assertEqual("label" in s.proofs, proceed)
                    settled, = (r for r in replay(root, s.journal_witness).synced if type(r) is Settlement)
                    self.assertEqual(settled.effect, "complete" if proceed else "absent")
                    self.assertEqual(s.panel_open, command is None)

    def test_end_before_parent_effects_does_not_make_initial_blankness_permanent(self):
        from disktest.execution import control
        for moment in ("verify", "post", "review", "exit"):
            for which in ("intact", "first", "last", "child"):
                with self.subTest(moment=moment, which=which), trial() as row:
                    s, layout, worker, image, changes, live, root = row
                    def withdraw(name, fd, identity):
                        self.assertTrue(control(s, Command.END))
                        return tool(name, fd, identity)
                    with patch.object(ext4, "_invoke", withdraw), patch.object(image, "write") as issued:
                        step(s, layout, worker, "baseline")
                        step(s, layout, worker, "label")
                        issued.assert_not_called()
                    self.assertFalse(changes)
                    ticket = s.launch(s.choose(0), s.plan.target, 0)
                    self.assertEqual(ticket.action.method, "verify")
                    reply = worker.execute(ticket)
                    self.assertEqual(reply.result, "blank")
                    if moment != "verify":
                        s.settle(ticket, reply, 0)
                    if moment in ("review", "exit"):
                        step(s, layout, worker, "post")
                    if which == "child":
                        image.write(17408+8192, b"!")
                    else:
                        change(which, 512, layout, image)
                    with patch.object(image, "write", side_effect=AssertionError("unexpected cleanup")):
                        if moment == "verify":
                            s.settle(ticket, reply, 0)
                        if moment in ("verify", "post") and not s.lost:
                            step(s, layout, worker, "post")
                        if moment == "review":
                            self.assertEqual(s.review_binding(0), which == "intact")
                        if not s.lost:
                            self.assertEqual(control(s, Command.EXIT), which == "intact")
                    self.assertEqual(s.closed, which == "intact")
                    self.assertEqual(s.lost, which != "intact")
                    self.assertIsNone(s.decision().grade)
                    final = replay(root, s.journal_witness)
                    self.assertTrue(final.verified)
                    self.assertEqual(final.history.review.method, "exit" if s.closed else "custody")
                    self.assertEqual(final.history.metadata_bytes + final.history.child_bytes, 0)

    def test_interrupt_during_last_read_blocks_first_write_but_never_undoes_a_submission(self):
        from disktest.records import Settlement
        for unit in (512, 4096):
            for method in ("label", "write", "clear"):
                for when in ("quiet", "read", "sent"):
                    with self.subTest(unit=unit, method=method, when=when), ready(unit) as row:
                        s, layout, worker, image, changes, live, root = row
                        for op in ORDER[:ORDER.index(method)]:
                            step(s, layout, worker, op)
                        read, write = image.read, image.write
                        interrupted = False
                        issued = []
                        def observe(offset, count):
                            nonlocal interrupted
                            data = read(offset, count)
                            if when == "read" and not issued:
                                interrupted = True
                            return data
                        def submit(offset, data):
                            nonlocal interrupted
                            issued.append((offset, len(data)))
                            result = write(offset, data)
                            if when == "sent":
                                interrupted = True
                            return result
                        ticket = s.launch(s.choose(0), s.plan.target, 0, cancelled=lambda: interrupted)
                        self.assertEqual(ticket.action.method, method)
                        with patch.object(image, "read", observe), patch.object(image, "write", submit):
                            reply = (worker if method == "write" else layout).execute(ticket)
                        s.settle(ticket, reply, 0)
                        self.assertEqual(interrupted, when != "quiet")
                        withheld = when == "read" and method != "clear"
                        self.assertEqual(len(issued), 0 if withheld else 1 if method == "write" else 2)
                        self.assertFalse(s.possible)
                        self.assertFalse(s.lost)
                        history = replay(root, s.journal_witness)
                        self.assertTrue(history.verified)
                        last = [r for r in history.synced if type(r) is Settlement][-1]
                        self.assertEqual(last.effect, "absent" if withheld else "complete")
                        if withheld:
                            self.assertNotIn(method, s.proofs)
                            self.assertEqual(history.history.sample_bytes, 0)
                            self.assertEqual(image.read(0, image.capacity), bytes(image.capacity))

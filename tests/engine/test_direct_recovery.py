"""W14-03/05 · A04/A11/A16/A20/A28. Recovery of a separate evidence copy."""
from dataclasses import replace
from io import BytesIO, StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import direct_io
from disktest.evidence import EVIDENCE_NAME, JournalUncertain, new_journal, replay
from disktest.report import export_prefix, verify_saved_report
from disktest.sas_record import verify_record
from disktest.simulation.direct_fixture import trial
from .test_direct_order import prepare, run
from .test_received_partitions import incoming, mbr


def invalidate(directory):
    path = directory/EVIDENCE_NAME
    info = path.stat()
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns-10**9))


class DirectRecovery(TestCase):
    def test_an_unbound_journal_cannot_inherit_the_pending_pass(self):
        for unit, reserved in ((512, False), (4096, True)):
            for fail in (False, True):
                with self.subTest(unit=unit, fail=fail), incoming(mbr(unit)) as (order, image, removals):
                    ui = prepare(order)
                    root = order.recorder.directory
                    commit = order.owner.journal.review
                    seen = []
                    def review(row):
                        if row.decision.grade == "PASS" and not seen:
                            seen.append(row.method)
                            if fail:
                                invalidate(root)
                        return commit(row)
                    with patch.object(order.owner.journal, "review", review):
                        if fail:
                            with self.assertRaises(JournalUncertain):
                                run(order, ui)
                        else:
                            self.assertEqual(run(order, ui).decision().grade, "PASS")
                    self.assertEqual(seen, ["post"])
                    self.assertEqual(len(removals), 1)
                    self.assertEqual(image.read_bytes(), bytes(128*unit))
                    if fail:
                        self.assertEqual(ui.session.pending_review.decision.grade, "PASS")
                        self.restore(order, ui.session, root, reserved, unit, 128*unit, delay=60 if reserved else 0)

    def test_settle_only_the_live_receipt_on_a_private_copy(self):
        for returned, delay in ((False, 0), (True, 0), (True, 60)):
            with self.subTest(returned=returned, delay=delay), incoming(mbr(512)) as (order, image, removals):
                ui = prepare(order)
                root = order.recorder.directory
                call = direct_io.call
                writes = []
                def intercept(fn, *args, **kwargs):
                    if fn is not os.pwritev:
                        return call(fn, *args, **kwargs)
                    def issue(*values):
                        count = fn(*values)
                        writes.append(count)
                        invalidate(root)
                        return count
                    if not returned:
                        invalidate(root)
                    return call(issue, *args, **kwargs)
                with patch.object(direct_io, "call", intercept), self.assertRaises(JournalUncertain):
                    run(order, ui)
                s = ui.session
                self.assertEqual(writes, [512] if returned else [])
                self.assertFalse(removals)
                self.assertTrue(replay(root, s.journal_witness).history.outstanding)
                self.restore(order, s, root, True, 512 if returned else 0, 0, delay=delay)

    def test_parent_credit_survives_only_a_confirmed_receipt_and_never_funds_removal(self):
        from .test_closing_inventory import change
        from .test_parent_process import observe_parent, received
        for point in ("returned", "settled", "flushed"):
            for replaced in (False, True):
                with self.subTest(point=point, replaced=replaced), incoming(received(4096)) as (order, image, removed):
                    ui = prepare(order)
                    root = order.recorder.directory
                    seen = []
                    def damage(at, writes, barriers):
                        if at == point:
                            seen.append((writes, barriers))
                            invalidate(root)
                            if replaced:
                                change(order.owner._sysfs, "child")
                    with self.assertRaises(JournalUncertain):
                        observe_parent(order, ui, image, damage)
                    self.assertEqual(seen, [([4096, 128*4096], 1 + int(point == "flushed"))])
                    self.assertFalse(removed)
                    self.assertEqual(image.read_bytes(), bytes(128*4096))
                    s = ui.session
                    before = replay(root, s.journal_witness).history
                    self.assertEqual(before.outstanding, point == "returned")
                    self.assertEqual(before.principal_bytes, 0 if point == "returned" else 128*4096)
                    unknown = replaced and point == "returned"
                    # The old journal has no return record yet. The live
                    # worker did observe the entire second call, even if the
                    # changed child prevents settlement on the recovery copy.
                    self.restore(order, s, root, True, 4096, 128*4096,
                                 delay=60, unknown=unknown)
                    self.assertEqual(s.surface.coverage.count("persisted"), 0)
                    self.assertEqual(s.possible, (0, 128) if unknown else None)
                    self.assertEqual(image.read_bytes(), bytes(128*4096))
                    self.assertFalse(removed)

    def check_withdrawn(self, directory, s):
        state = replay(directory, s.journal_witness)
        self.assertTrue(state.verified)
        row = state.history.review
        self.assertEqual((row.method, row.result), ("custody", "lost"))
        self.assertIsNone(row.health)
        self.assertIn("custody", row.decision.missing)
        self.assertIsNone(row.decision.grade)
        self.assertFalse(s.approved)
        output = StringIO()
        export_prefix(directory, s.journal_witness, output)
        body = output.getvalue().encode()
        self.assertIn(b"Result  No grade", body)
        self.assertNotIn(b"Result  PASS", body)
        verify_saved_report(directory, BytesIO(body), incomplete=True)
        with self.assertRaises(ValueError):
            verify_saved_report(directory, BytesIO(body))
        return body

    def test_completed_health_capture_after_withdrawal_is_evidence_only(self):
        for method in ("baseline", "post"):
            with self.subTest(method=method), trial() as (order, _, root, external, *_):
                ui = prepare(order)
                record = order.recorder.record
                seen = []

                def withdraw(ticket, *args, **kwargs):
                    record(ticket, *args, **kwargs)
                    if ticket.action.method == method:
                        seen.append(ticket.sequence)
                        external.live = False

                with patch.object(order.recorder, "record", withdraw):
                    s = run(order, ui)
                state = replay(root, s.journal_witness)
                self.assertEqual(seen, [state.history.review.ticket])
                self.check_withdrawn(root, s)
                # The otherwise identical review cannot claim the extra
                # response without the matching independent native digest.
                for digest in (None, "0"*64):
                    with self.assertRaises(ValueError), verify_record(root) as bodies:
                        for row in state.synced[:-1]:
                            bodies[0](row)
                        bodies[0](replace(state.history.review, native_digest=digest))

    def test_recovered_post_needs_the_exact_native_stream_without_inheriting_pass(self):
        with incoming(mbr(4096)) as (order, image, removals):
            root = order.recorder.directory
            ui = prepare(order, "verify")
            save = order.owner.journal.review

            def fail(row):
                if row.method == "post":
                    with patch.object(os, "fsync", side_effect=OSError("lost review acknowledgement")):
                        return save(row)
                return save(row)

            with patch.object(order.owner.journal, "review", fail), self.assertRaises(JournalUncertain):
                run(order, ui)
            s = ui.session
            self.assertEqual(s.pending_review.decision.grade, "PASS")
            prior = replay(root, s.journal_witness)
            self.assertEqual(len(prior.observed), len(prior.synced) + 1)
            data = (root/"sas.jsonl").read_bytes()
            with TemporaryDirectory() as directory, new_journal(directory) as copy, \
                    patch.object(os, "pwritev", side_effect=AssertionError("reissued write")):
                s.recover_journal(copy, None, s.plan.target, 120, source=root)
                self.assertEqual(len(removals), 1)
                path = Path(directory)/"sas.jsonl"
                path.touch(mode=0o600)
                path.write_bytes(data)
                body = self.check_withdrawn(directory, s)
                changed = data.replace(b"12000000ff00", b"12000000ff01", 1)
                self.assertNotEqual(changed, data)
                for wrong in (changed, data[:-1], data + data.splitlines(keepends=True)[-1]):
                    path.write_bytes(wrong)
                    output = StringIO()
                    with self.assertRaises(ValueError):
                        export_prefix(directory, s.journal_witness, output)
                    self.assertEqual(output.getvalue(), "")
                    with self.assertRaises(ValueError):
                        verify_saved_report(directory, BytesIO(body), incomplete=True)

    def test_withdrawn_diagnostic_keeps_the_whole_confirmed_history_on_a_copy(self):
        from .test_direct_diagnostic import Station, start, step, launch
        for method, unit in (("settlement", 512), ("review", 4096)):
            station = Station()
            with self.subTest(method=method), trial(unit=unit, firmware=station) as (order, image, root, *_):
                s = start(order, station)
                self.assertEqual(step(order, s), "baseline")
                ticket = launch(s)
                poll = order.submit(ticket, s.clock)
                poll(1)
                save = getattr(s.journal, method)

                def fail(row):
                    with patch.object(os, "fsync", side_effect=OSError("lost diagnostic acknowledgement")):
                        return save(row)

                with patch.object(s.journal, method, fail), self.assertRaises(JournalUncertain):
                    poll(2)
                prior = replay(root, s.journal_witness)
                self.assertEqual(prior.history.outstanding, method == "settlement")
                self.assertEqual(len(prior.observed), len(prior.synced) + 1)
                self.assertIsNone(s.decision().grade)
                original = (root/"sas.jsonl").read_bytes()
                with TemporaryDirectory() as directory, new_journal(directory) as copy:
                    s.recover_journal(copy, None, s.plan.target, 120, source=root)
                    state = replay(directory, s.journal_witness)
                    self.assertEqual(state.synced[:len(prior.synced)], prior.synced)
                    self.assertEqual(state.synced[-2].effect, "complete")
                    self.assertEqual(state.synced[-2].intent.ticket, ticket.sequence)
                    self.assertEqual(state.history.review.ticket, ticket.sequence)
                    self.assertFalse(s.diagnostics or s.approved or any(image.read_bytes()))
                    self.assertEqual(len(station.commands), 1)
                    path = Path(directory)/"sas.jsonl"
                    path.touch(mode=0o600)
                    rows = original.splitlines(keepends=True)
                    for wrong in (b"".join(rows[:-1]), original + rows[-1],
                                  original.replace(b'"active"', b'"pending"'),
                                  original.replace(b'"short-self-test"', b'"extended-self-test"', 1)):
                        self.assertNotEqual(wrong, original)
                        path.write_bytes(wrong)
                        staged = StringIO()
                        with self.assertRaises(ValueError):
                            export_prefix(directory, s.journal_witness, staged)
                        self.assertEqual(staged.getvalue(), "")
                    path.write_bytes(original)
                    for change in (dict(ticket=ticket.sequence + 1), dict(native_digest=None),
                                   dict(native_digest="0"*64), dict(result="ok")):
                        with self.assertRaises(ValueError), verify_record(directory) as bodies:
                            for row in state.synced[:-1]:
                                bodies[0](row)
                            bodies[0](replace(state.history.review, **change))
                    self.check_withdrawn(directory, s)

    def restore(self, order, session, root, reserved, sample, principal, *, delay, unknown=False):
        original = session.journal_witness
        previous = replay(root, original)
        self.assertTrue(previous.verified)
        self.assertTrue(session.journal_failed)
        self.assertIsNone(session.decision().grade)
        with TemporaryDirectory() as directory, new_journal(directory, reserve=reserved) as copy, \
                patch.object(os, "pwritev", side_effect=AssertionError("repeated sample")), \
                patch.object(direct_io, "_remove_child", side_effect=AssertionError("repeated removal")):
            now = session.clock + delay
            session.recover_journal(copy, None, session.plan.target, now, source=root)
            current = replay(directory, session.journal_witness)
            self.assertTrue(current.verified)
            self.assertEqual(current.synced[:len(previous.synced)], previous.synced)
            self.assertEqual(replay(root, original).synced, previous.synced)
            self.assertEqual(current.history.sample_bytes, sample)
            self.assertEqual(current.history.principal_bytes, principal)
            self.assertFalse(current.history.outstanding)
            self.assertEqual(current.history.unresolved, unknown)
            self.assertIsNot(copy, order.owner.journal)
            self.assertFalse(session.journal_failed)
            self.assertFalse(session.approved)
            self.assertTrue(session.lost)
            self.assertIsNone(session.decision().grade)
            if unknown:
                self.assertIsNone(current.history.review)
                self.assertEqual(current.history.last.method, "zero")
                self.assertEqual(current.history.last.span, (0, 128*4096))
                self.assertEqual(current.history.write_progress, (principal, principal))
                self.assertIsNone(current.history.pending_write)
                self.assertEqual(session.surface.coverage.count("written"), 0)
                self.assertEqual(session.surface.coverage.count("compared"), 0)
                native = Path(directory)/"sas.jsonl"
                native.touch(mode=0o600)
                native.write_bytes((root/"sas.jsonl").read_bytes())
                report = StringIO()
                export_prefix(directory, session.journal_witness, report)
                body = report.getvalue().encode()
                self.assertIn(b"Full write returns  bytes [0, 524288)  Persistence unconfirmed", body)
                self.assertIn(b"Result  No grade", body)
                verify_saved_report(directory, BytesIO(body), incomplete=True)
                with self.assertRaises(ValueError):
                    verify_saved_report(directory, BytesIO(body))
                self.assertEqual(session.choose(now).method, "identify")
                return
            self.assertEqual(current.history.review.method, "custody")
            self.assertEqual(current.history.review.decision, session.decision())
            self.assertEqual(current.history.review.clock, now)
            self.assertEqual(current.history.review.next_action, session.choose(now))
            if delay:
                self.assertEqual(session.choose(now).method, "identify")
            for row in current.synced[len(previous.synced):]:
                if hasattr(row, "decision"):
                    self.assertIsNone(row.decision.grade)

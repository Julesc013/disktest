"""A02/A13/A19, F11–F14. Fictional transferred pages, never a device command."""
from dataclasses import replace
from unittest import TestCase

from .bench import Bench, HDD, SSD, ORDER
from .test_sas_sense import fixed
from disktest.assessment import Capture
from disktest.model import SelfTestOutcome
from disktest.simulation.direct_fixture import entry, page


OLD = entry(0, code=1, hours=33)
ACTIVE = entry(15, hours=0)
DONE = entry(0)
PROGRESS = fixed(code=0x70, key=2, asc=4, ascq=9, progress=0)


def observation(s, sequence, data, *, at=None, quiet=True, sense=None):
    from disktest.sas_activity import Snapshot
    instant = sequence if at is None else at
    capture = Capture(s.plan.target, s.evidence_scope, sequence, "input-%d" % sequence, instant, instant)
    return Snapshot(capture, 3, data, sense, quiet)


class SasActivity(TestCase):
    def test_decode_complete_page_and_reject_bad_history(self):
        from disktest.sas_activity import results
        good = page(DONE, OLD)
        self.assertEqual([v.code for v in results(good)], [2, 1])
        self.assertEqual(results(page()), ())
        self.assertEqual(results(page(ACTIVE))[0].result, 15)
        self.assertEqual(results(page(entry(7, address=7, sense=(3, 17, 0))))[0].address, 7)
        for bad in (None, b"", good[:-1], good+b"\0", b"\x11"+good[1:], good[:5]+b"\x02"+good[6:],
                    good[:6]+b"\x00"+good[7:], good[:7]+b"\x0f"+good[8:],
                    good[:4]+bytes(20)+good[24:], page(DONE, ACTIVE), page(entry(15, hours=1)),
                    page(entry(9)), page(entry(0, address=0)), page(entry(0, sense=(3, 17, 0)))):
            with self.subTest(data=repr(bad)[:50]):
                self.assertIsNone(results(bad))

    def test_idle_needs_a_separate_current_observation_and_no_active_disagreement(self):
        from disktest.sas_activity import activity
        for log, signal, quiet, answer in (
            (page(OLD), None, True, "ok"), (page(OLD), None, False, "unknown"),
            (page(OLD), PROGRESS, True, "active"), (page(ACTIVE, OLD), None, True, "active"),
            (page(OLD)[:-1], None, True, "unknown"), (page(OLD), PROGRESS[:-1], True, "unknown"),
            (page(OLD), None, 1, "unknown")):
            b = Bench(SSD)
            b.admit(replace(ORDER, scratch=True))
            b.expect("baseline label")
            s = b.session
            t = s.launch(s.choose(0), SSD, 0)
            snap = observation(s, 1, log, quiet=quiet, sense=signal)
            receipt = activity(s, t, snap, lun=3, now=1)
            self.assertEqual(receipt.result, answer)
            s.settle(t, receipt, 1)
            self.assertEqual(s.choose(1).method, "health" if answer == "ok" else "wait")
            self.assertFalse(s.failures)

    def begin(self, prior=OLD):
        from disktest.sas_activity import DiagnosticRun
        b = Bench(replace(HDD, extended_self_test_supported=True))
        b.admit(replace(ORDER, extended_self_test=True))
        b.expect("baseline write flush compare zero flush")
        s = b.session
        t = s.launch(s.choose(1), b.target, 1)
        initial = observation(s, 1, page(prior), at=0)
        return b, t, DiagnosticRun(s, t, initial, lun=3, accepted=True)

    def test_busy_prefix_of_prior_history_does_not_supply_a_new_terminal(self):
        failure = entry(7, address=1, sense=(3, 17, 0))
        for prior, partial, passed in (
                (OLD, page(OLD), True), (failure, page(failure), True),
                (failure, page(failure, failure), False), (failure, page(failure)[:25], False),
                (OLD, page(failure, OLD), False),
                (OLD, page(OLD, OLD), False)):
            with self.subTest(prior=prior, shifted=partial!=page(prior), size=len(partial)-1):
                b, t, run = self.begin(prior)
                s = b.session
                for seq, raw in enumerate((page(ACTIVE, prior), partial[:-1]), 2):
                    reply = run.poll(observation(s, seq, raw, quiet=False), now=seq)
                    self.assertIsNone(reply.self_test)
                    self.assertFalse(run.finished)
                    s.settle(t, reply, seq)
                reply = run.poll(observation(s, 4, page(DONE, prior)), now=4)
                self.assertEqual(bool(reply.self_test and reply.self_test.outcome == SelfTestOutcome.PASSED),
                                 passed)
                self.assertEqual(s.attempts["extended-self-test"], 1)

    def test_requires_a_matched_transition_then_explicit_quiescence_and_fresh_closure(self):
        for record, outcome, grade in (
            (DONE, SelfTestOutcome.PASSED, "PASS"), (entry(1), SelfTestOutcome.ABORTED, None),
            (entry(3), SelfTestOutcome.UNATTRIBUTED, None),
            (entry(7, address=7, sense=(3, 17, 0)), SelfTestOutcome.MEDIA_FAILURE, "FAIL"),
            (entry(7, address=32, sense=(3, 17, 0)), SelfTestOutcome.UNATTRIBUTED, None)):
            with self.subTest(expected=outcome):
                b, t, run = self.begin()
                s = b.session
                for seq, raw, idle in ((2, page(OLD), True), (3, page(ACTIVE, OLD), False),
                                       (4, page(record, OLD), False)):
                    r = run.poll(observation(s, seq, raw, quiet=idle), now=seq)
                    self.assertIsNone(r.self_test)
                    s.settle(t, r, seq)
                    self.assertIs(s.active, t)
                    self.assertEqual(s.choose(seq).method, "settle")
                result = run.poll(observation(s, 5, page(record, OLD)), now=5)
                self.assertIs(result.self_test.outcome, outcome)
                s.settle(t, result, 5)
                b.now = 5
                b.expect("verify post")
                self.assertEqual(s.decision().grade, grade)
                self.assertEqual(s.attempts["extended-self-test"], 1)
                with self.assertRaises(PermissionError):
                    run.poll(observation(s, 6, page(record, OLD)), now=6)

    def test_stale_wrong_lun_foreign_actor_malformed_and_clock_disagreement_cannot_release(self):
        b, t, run = self.begin()
        s = b.session
        active = observation(s, 2, page(ACTIVE, OLD), quiet=False)
        s.settle(t, run.poll(active, now=2), 2)
        done = observation(s, 3, page(DONE, OLD))
        for bad in (replace(done, lun=True), replace(done, lun=5), replace(done, log=page(DONE)),
                    replace(done, sense=PROGRESS), replace(done, log=page(entry(0, code=1), OLD)),
                    replace(done, capture=replace(done.capture, raw_id=active.capture.raw_id)),
                    replace(done, capture=replace(done.capture, session="unrelated")),
                    replace(done, capture=replace(done.capture, target=replace(b.target, instance=4))),
                    replace(done, capture=replace(done.capture, ended=4)), replace(done, log=page(DONE)[:-1])):
            receipt = run.poll(bad, now=3)
            self.assertIsNone(receipt.self_test)
            s.settle(t, receipt, 3)
            self.assertIs(s.active, t)
            self.assertIsNone(s.decision().grade)

    def test_foreign_or_unconfirmed_start_does_not_inherit_a_completion(self):
        from disktest.sas_activity import DiagnosticRun
        b, t, _ = self.begin()
        s = b.session
        before = observation(s, 1, page(OLD), at=0)
        for accepted, snapshot in ((False, before), (1, before),
                                   (True, replace(before, log=page(ACTIVE, OLD))),
                                   (True, replace(before, quiescent=False))):
            with self.assertRaises(PermissionError):
                DiagnosticRun(s, t, snapshot, lun=3, accepted=accepted)
        self.assertIs(s.active, t)
        self.assertEqual(s.attempts["extended-self-test"], 1)

    def test_each_wrong_reply_is_independently_inconclusive_without_a_prior_conflict(self):
        for name in ("lun", "tail", "sense", "actor", "cached", "session", "target", "future", "short"):
            with self.subTest(name=name):
                b, t, run = self.begin()
                s = b.session
                active = observation(s, 2, page(ACTIVE, OLD), quiet=False)
                s.settle(t, run.poll(active, now=2), 2)
                d = observation(s, 3, page(DONE, OLD))
                bad = {
                    "lun": replace(d, lun=4),
                    "tail": replace(d, log=page(DONE)),
                    "sense": replace(d, sense=PROGRESS),
                    "actor": replace(d, log=page(entry(0, code=1), OLD)),
                    "cached": replace(d, capture=replace(d.capture, raw_id=active.capture.raw_id)),
                    "session": replace(d, capture=replace(d.capture, session="foreign")),
                    "target": replace(d, capture=replace(d.capture, target=replace(b.target, instance=2))),
                    "future": replace(d, capture=replace(d.capture, ended=4)),
                    "short": replace(d, log=d.log[:-1]),
                }[name]
                s.settle(t, run.poll(bad, now=3), 3)
                self.assertIs(s.active, t)
                latest = run.poll(observation(s, 4, d.log), now=4)
                self.assertEqual(latest.self_test is None, name in ("tail", "actor"))

    def test_quiescence_confirms_ownership_but_cannot_rewrite_a_terminal_result(self):
        failure = entry(7, address=1, sense=(3, 17, 0))
        for first, confirmed, grade in ((failure, DONE, None), (DONE, failure, None),
                                        (DONE, DONE, "PASS"), (failure, failure, "FAIL")):
            with self.subTest(first=first, final=confirmed):
                b, t, run = self.begin()
                s = b.session
                for i, record in enumerate((ACTIVE, first, confirmed), 2):
                    reply = run.poll(observation(s, i, page(record, OLD), quiet=i == 4), now=i)
                    s.settle(t, reply, i)
                    if i < 4:
                        self.assertIs(s.active, t)
                self.assertIsNone(s.active)
                b.now = 4
                b.expect("verify post")
                self.assertEqual(s.decision().grade, grade)
                if not grade:
                    self.assertIn("extended-self-test", s.decision().missing)

    def test_unusable_result_fields_do_not_retract_a_failure_signal(self):
        from disktest.sas_activity import results
        for data in (entry(0, sense=(3, 17, 0)), entry(0, address=3),
                     entry(0, address=3, sense=(3, 17, 0)),
                     entry(15, hours=1, address=3, sense=(3, 17, 0))):
            for quiet in (True, False):
                with self.subTest(data=data, quiet=quiet):
                    bench, ticket, run = self.begin()
                    session = bench.session
                    self.assertIsNone(results(page(data, OLD)))
                    for seq, row in enumerate((ACTIVE, data, DONE), 2):
                        snapshot = observation(session, seq, page(row, OLD), quiet=quiet if seq == 3 else seq == 4)
                        response = run.poll(snapshot, now=seq)
                        if seq != 4:
                            self.assertIsNone(response.self_test)
                        session.settle(ticket, response, seq)
                    self.assertIsNone(session.active)
                    bench.now = 4
                    bench.expect("verify post review")
                    self.assertIsNone(session.decision().grade)
                    self.assertIn("extended-self-test", session.decision().missing)

    def test_complete_adverse_first_record_survives_unknown_codes_and_invalid_flags(self):
        from disktest.sas_activity import results
        changed = page(entry(7, address=3, sense=(3, 17, 0)), OLD)
        cases = [(page(entry(low, code=high, address=3, sense=(3, 17, 0),
                             hours=0 if low == 15 else 40), OLD), True)
                 for high in range(8) for low in range(16)]
        for pos, mask, framed in ((6, 128, True), (6, 1, True), (6, 2, True), (8, 16, True),
                                  (20, 16, True), (20, 128, True), (3, 1, True),
                                  (5, 2, False), (7, 1, False), (0, 1, False)):
            raw = bytearray(changed)
            raw[pos] ^= mask
            cases.append((bytes(raw), framed))
        cases.extend(((changed[:23], False), (changed[:24], True), (page(DONE, OLD), False)))
        for data, adverse in cases:
            with self.subTest(row=data[:24], size=len(data)):
                bench, ticket, run = self.begin()
                session = bench.session
                for seq, packet in enumerate((page(ACTIVE, OLD), data, page(DONE, OLD)), 2):
                    reply = run.poll(observation(session, seq, packet, quiet=seq == 4), now=seq)
                    if seq == 3:
                        self.assertIsNone(reply.self_test)
                    session.settle(ticket, reply, seq)
                if not session.lost and not session.possible:
                    self.assertIsNone(session.active)
                    bench.now = 4
                    bench.expect("verify post")
                self.assertEqual(session.decision().grade, None if adverse else "PASS")
                self.assertEqual(session.attempts[ticket.action.method], 1)
                if len(data) != 404 or data[8] == 0x47 and data != changed:
                    self.assertIsNone(results(data))

    def test_first_failure_in_an_active_entry_cannot_move_or_disappear(self):
        # One matched command. A later first failure can fill an unknown
        # address but cannot move it, even if the original value returns.
        def error(address,active=False):
            return entry(15 if active else 7,hours=0 if active else 40,
                         address=address,sense=(3,17,0))
        zero = error(0,True)
        other = error(7,True)
        unknown = error(None,True)
        for active,terminal,grade in (
                ((ACTIVE,),DONE,"PASS"),
                ((ACTIVE,other),error(7),"FAIL"),
                ((unknown,),error(0),"FAIL"),
                ((zero,zero),error(0),"FAIL"),
                ((zero,),DONE,None),
                ((unknown,),DONE,None),
                ((entry(15,hours=0,sense=(3,17,1)),),DONE,None),
                ((entry(15,hours=0,sense=(3,17,4)),),DONE,None),
                ((entry(15,hours=0,sense=(4,68,0)),ACTIVE),DONE,None),
                ((ACTIVE[:1]+b"\x01"+ACTIVE[2:],),DONE,None),
                ((ACTIVE,),DONE[:1]+b"\x02"+DONE[2:],None),
                ((zero,),error(7),None),
                ((zero,other),error(0),None),
                ((zero,ACTIVE),error(0),None),
                ((entry(15,hours=0,address=7),),DONE,None)):
            with self.subTest(active=active,terminal=terminal):
                b,t,run = self.begin()
                s = b.session
                for i,record in enumerate(active,2):
                    s.settle(t,run.poll(observation(s,i,page(record,OLD),quiet=False),now=i),i)
                    self.assertIs(s.active,t)
                    self.assertIsNone(s.decision().grade)
                b.now = i+1
                final = run.poll(observation(s,b.now,page(terminal,OLD)),now=b.now)
                s.settle(t,final,b.now)
                self.assertIsNone(s.active)
                self.assertEqual(final.self_test.outcome is SelfTestOutcome.UNATTRIBUTED,grade is None)
                b.expect("verify post")
                self.assertEqual(s.decision().grade,grade)
                self.assertEqual(s.attempts["extended-self-test"],1)
                self.assertEqual("extended-self-test" in s.decision().missing,grade is None)

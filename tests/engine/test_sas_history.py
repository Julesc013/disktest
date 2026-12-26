"""A02/A04/A12/A13/A18/A28. Preserve an older unknown code without giving it credit."""
from dataclasses import replace
from io import BytesIO, StringIO
from unittest import TestCase

from disktest.controls import Command
from disktest.execution import control
from disktest.report import export_prefix, verify_saved_report
from disktest.sas_activity import DiagnosticRun, results
from disktest.simulation.direct_fixture import Station, entry, page, trial
from .bench import Bench, HDD, ORDER
from .test_direct_order import prepare, run
from .test_sas_activity import ACTIVE, DONE, observation


def history(position):
    # Fictional hours and new byte encodings. Only the ordering, code,
    # result and number were reported by older workshop text captures.
    short = entry(0,code=1,hours=60)
    vendor = bytes([7 << 5,64])+entry(0,hours=4)[2:]
    return (entry(0,code=1,hours=90),)*(position-5)+(entry(0,hours=80),entry(1,hours=70),
                                 short,short,vendor,entry(0,code=1,hours=1))


class OlderEntry(TestCase):
    def test_only_a_prior_nonadverse_row_can_be_kept_as_history(self):
        for position in (5,6,7,8):
            with self.subTest(position=position):
                rows = history(position)
                decoded = results(page(*rows))
                self.assertIsNotNone(decoded)
                self.assertEqual(len(decoded),len(rows))
                self.assertEqual(decoded[position-1].raw,bytes((3,16))+rows[position-1])
                self.assertFalse(hasattr(decoded[position-1],"result"))
        old = history(5)[4]
        for bad in (page(old),page(DONE,entry(15,code=7,hours=0)),page(DONE,entry(7,code=7)),
                    page(DONE,entry(0,code=7,address=1)),page(DONE,entry(0,code=7,sense=(3,17,0))),
                    page(DONE,old)[:-1],page(DONE,entry(0,code=3)),page(DONE,entry(0,code=4))):
            with self.subTest(prefix=bad[:31]):
                self.assertIsNone(results(bad))

    def test_older_bytes_must_shift_intact_even_when_the_active_and_final_codes_match(self):
        rows = history(5)
        for change in ("none","number","vendor","control","gone"):
            with self.subTest(change=change):
                b = Bench(replace(HDD,extended_self_test_supported=True))
                b.admit(replace(ORDER,extended_self_test=True))
                b.expect("baseline write flush compare zero flush")
                s = b.session
                t = s.launch(s.choose(1),b.target,1)
                before = observation(s,1,page(*rows),at=0)
                owner = DiagnosticRun(s,t,before,lun=3,accepted=True)
                active = observation(s,2,page(ACTIVE,*rows),quiet=False)
                s.settle(t,owner.poll(active,now=2),2)
                final = bytearray(page(DONE,*rows))
                if change=="gone":
                    final = page(DONE,*rows[:4],rows[-1])
                elif change!="none":
                    final[4+5*20+{"number":5,"vendor":19,"control":2}[change]] ^= (
                        0x40 if change=="control" else 1)
                for now in (3,4):
                    reply = owner.poll(observation(s,now,bytes(final)),now=now)
                    s.settle(t,reply,now)
                    if not s.active:
                        break
                self.assertFalse(s.active)
                self.assertEqual(s.attempts["extended-self-test"],1)
                if change=="none":
                    b.now = now
                    b.expect("verify post review")
                    self.assertEqual(s.decision().grade,"PASS")
                else:
                    self.assertTrue(s.lost and s.possible)
                    self.assertIsNone(s.decision().grade)
                    self.assertNotIn("extended-self-test",s.proofs)

    def test_a_new_short_test_can_finish_on_a_station_with_old_history(self):
        station = Station()
        old = history(7)
        station.history = list(old)
        with trial(firmware=station) as (order,image,root,*_):
            ui = prepare(order,"verify",tail=True)
            ui.edit(short_self_test=True)
            station.read_session = lambda: ui.session
            s = run(order,ui)
            self.assertEqual(station.commands,["1d2000000000"])
            self.assertEqual(tuple(station.history[1:]),old)
            self.assertEqual(s.decision().grade,"PASS")
            self.assertEqual(s.surface.coverage.count("compared"),128)
            self.assertTrue(control(s,Command.EXIT))
            text = StringIO()
            export_prefix(root,s.journal_witness,text,native=order.recorder)
            verify_saved_report(root,BytesIO(text.getvalue().encode()))

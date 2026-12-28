"""A12/A13/A19/A22/A28. A drive failure must not cause an endless final-health loop."""
from io import BytesIO, StringIO
from unittest import TestCase
from unittest.mock import patch

from disktest.controls import Command
from disktest.evidence import replay
from disktest.execution import control
from disktest.report import export_prefix, verify_saved_report
from disktest.simulation import direct_fixture
from .test_direct_order import prepare, launch


class FailureCloseout(TestCase):
    def test_confirmed_failure_finishes_the_approved_work_then_reviews_once(self):
        # For the same healthy summary vary only sense key or failing LBA.
        for prior,address,key,grade in (
                (None,127,3,"FAIL"),(None,128,3,None),(None,127,4,None),(None,None,0,"PASS"),
                (127,127,3,"FAIL"),(127,None,0,None),(127,126,3,None)):
            station = direct_fixture.Station()
            with self.subTest(prior=prior,address=address,key=key), direct_fixture.trial(
                    unit=512,blocks=128,firmware=station) as (order,image,root,*_):
                ui = prepare(order,"verify",tail=True)
                ui.edit(short_self_test=True)
                station.s = s = order.start(ui,ui.preview)
                normal = direct_fixture.entry

                def response(result,**kwargs):
                    if result==15 and prior is not None:
                        return normal(result,address=prior,sense=(3,17,0),**kwargs)
                    if result==0 and address is not None:
                        return normal(7,address=address,sense=(key,17,0),**kwargs)
                    return normal(result,**kwargs)

                with patch.object(direct_fixture,"entry",response):
                    for _ in range(24):
                        action = s.choose(s.clock)
                        if action.method in ("review","wait"):
                            break
                        ticket = launch(s)
                        poll = order.submit(ticket,s.clock)
                        if poll:
                            poll(s.clock+1)
                            self.assertIsNone(s.decision().grade)
                            poll(s.clock+1)
                            self.assertEqual(s.decision().grade,"FAIL" if grade=="FAIL" else None)
                            self.assertIn("final health",s.decision().missing)
                    else:
                        self.fail("did not settle the remaining independent work")
                self.assertEqual(len(station.commands),1)
                self.assertEqual(s.surface.coverage.count("compared"),128)
                self.assertEqual(s.attempts["write"],2)
                self.assertEqual(s.attempts["post"],1)
                self.assertLess(s.proofs["verify"],s.proofs["post"])
                self.assertEqual(s.decision().grade,grade)
                # A positively idle, inconclusive test cannot progress
                # without fresh authorisation. Offer review in either case.
                self.assertEqual(action.method,"review")
                self.assertEqual("short-self-test" in s.decision().missing,grade is None)
                if grade is None:
                    self.assertTrue(control(s,Command.END))
                self.assertTrue(control(s,Command.EXIT))
                state = replay(root,s.journal_witness)
                self.assertTrue(state.verified)
                self.assertEqual(state.history.review.decision,s.decision())
                out = StringIO()
                export_prefix(root,s.journal_witness,out,native=order.recorder)
                body = out.getvalue().encode()
                self.assertEqual([line for line in body.splitlines() if line.startswith(b"Result  ")],
                                 [b"Result  "+(grade or "No grade").encode()])
                self.assertEqual(body.count(b"post  ok\n"),1)
                if grade=="FAIL":
                    self.assertIn(b"Procedure  no checks outstanding",body)
                    self.assertIn(b"Confirmed failures  short-self-test",body)
                    self.assertNotIn(b"Still required  short-self-test",body)
                    self.assertNotIn("short-self-test",s.proofs)
                    self.assertFalse(s.decision().complete)
                verify_saved_report(root,BytesIO(body))

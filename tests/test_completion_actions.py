"""A completed run remains immutable across subsequent interactive requests."""
import dataclasses
import unittest

from disktest import completion_actions as actions, models, runtime_errors
from support.question_pty import QuestionPTY
from support.workflow import complete


class CompletionReview(unittest.TestCase):
    def test_derived_request_cannot_reuse_approval(self):
        out, flow, runner, _ = complete("sata-hdd", surface_action="skip")
        flow.decision = {"decision_id": "c" * 64}
        for action in ("retry", "full"):
            request = actions.propose(flow, runner, action)
            self.assertEqual(request.outstanding, ("read",))
            self.assertEqual(request.parent, flow.decision["decision_id"])
            self.assertIn("--interactive", request.arguments)
            self.assertNotIn("--yes", request.arguments)
            proposal = request.apply(flow.device, models.Config())
            self.assertEqual(proposal.surface_action, "read")
            self.assertEqual(proposal.surface_minimum, "full")
            self.assertFalse(proposal.allow_destructive or proposal.yes or proposal.audited or proposal.approved_plan_digest)
            for device, config in ((dataclasses.replace(flow.device, size=4096), models.Config()),
                                   (flow.device, models.Config(policy_digest="changed"))):
                with self.assertRaises(runtime_errors.IdentityConflict):
                    request.check(device, config)
        self.assertEqual(out.disposition, "pass-fast")
        out.partial_io_unknown = True
        with self.assertRaises(runtime_errors.CheckError):
            actions.propose(flow, runner, "retry")
        new = actions.propose(flow, runner, "new")
        self.assertFalse(new.parent)
        self.assertIn("--simulate", new.arguments)

    def test_review_blocks_uncertain_overwrite(self):
        out, flow, runner, _ = complete("sata-hdd", surface_area="key")
        flow.decision = {"decision_id": "c" * 64}
        self.assertIn("partial overwrite", actions.restriction(flow, runner))

    def test_keyboard_retry_opens_a_second_review(self):
        program = 'print("EXIT",d.main(["--simulate","sata-hdd","--surface-action","skip","--interactive","--no-log","--color","never"]),flush=True)'
        term = QuestionPTY(self, program, width=96)
        self.addCleanup(term.close)
        for token, answer in (("Device:", "1"), ("Does this model and serial", "yes"),
                              ("Brand/OEM on the physical", ""), ("Are all these work-order", "yes"),
                              ("Start this procedure", "yes"), ("Completed run", "r"),
                              ("Review a fresh attempt", "yes")):
            term.wait(token, seconds=40)
            term.send(answer + "\r")
        term.wait("Device:", after=term.text.index("Review a fresh attempt"), seconds=25)
        self.assertIn("PASS · FAST", term.text)
        self.assertIn("Retry outstanding work", term.text)
        term.send("1\r")
        term.wait("Previous decision", seconds=15)
        term.wait("Earlier evidence is historical only")
        offset = term.text.index("Previous decision")
        for token, answer in (("Does this model and serial", "yes"),
                              ("Brand/OEM on the physical", ""), ("Are all these work-order", "yes"),
                              ("Start this procedure", "yes")):
            term.wait(token, seconds=20, after=offset)
            term.send(answer + "\r")
        term.wait("Completed run", seconds=40, after=offset)
        self.assertIn("FULL", term.text[offset:])
        term.send("\r")
        term.wait("EXIT 0")

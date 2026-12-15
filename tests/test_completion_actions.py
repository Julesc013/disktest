"""A completed run remains immutable across subsequent interactive requests."""
import unittest
import tempfile

from disktest import completion_actions as actions
from support.question_pty import QuestionPTY
from support.workflow import complete


class CompletionReview(unittest.TestCase):
    def test_committed_or_uncertain_work_cannot_be_reopened(self):
        out, flow, runner, _ = complete("sata-hdd", surface_action="skip")
        self.assertEqual(out.disposition, "pass-fast")
        preview = actions.live_preview(flow)
        self.assertEqual(preview[0].run, ("read", "post"))
        self.assertEqual(preview[1].surface_minimum, "fast")
        self.assertFalse(preview[1].approved_plan_digest)
        out.partial_io_unknown = True
        self.assertIsNone(actions.live_preview(flow))
        out.partial_io_unknown = False
        flow.decision = {"decision_id": "c" * 64}
        self.assertIsNone(actions.live_preview(flow))
        new = actions.new_test(flow.base_config)
        self.assertIn("--simulate", new.arguments)
        self.assertIn("--interactive", new.arguments)
        for flag in ("--yes", "--job-checked", "--allow-destructive", "--device", "--recover"):
            self.assertNotIn(flag, new.arguments)
        self.assertEqual(vars(new).keys(), {"arguments"})

    def test_explicitly_disabled_read_uses_the_single_settings_contract(self):
        from disktest import plan_model, surface_work
        for profile in ("hpe-hdd", "sata-ssd"):
            with self.subTest(profile=profile):
                _, flow, runner, _ = complete(profile, step_overrides={"read": "off"})
                prior = list(runner.history)
                offer = actions.live_preview(flow)
                self.assertIsNotNone(offer)
                delta, revised, policy, steps = offer
                self.assertEqual(delta.run, ("read", "post"))
                self.assertEqual(revised.step_overrides["read"], "on")
                self.assertEqual(flow.base_config.step_overrides["read"], "off")
                surface_work.check(revised)
                self.assertEqual(plan_model.surface_request(flow.device, revised, policy, steps)["effective_minimum"], "full")
                self.assertEqual(plan_model.approve_plan(flow.device, revised, policy, steps), delta.digest)
                self.assertEqual(runner.history, prior)

    def test_review_blocks_uncertain_overwrite(self):
        out, flow, runner, _ = complete("sata-hdd", surface_area="key")
        self.assertEqual(actions.live_preview(flow)[0].run, ("zero", "post"))
        out.partial_io_unknown = True
        for selection in ("read", "zero", "long"):
            self.assertIsNone(actions.live_preview(flow, selection))

    def test_keyboard_retry_back_preserves_fast_without_new_setup(self):
        program = 'print("EXIT",d.main(["--simulate","sata-hdd","--surface-action","skip","--interactive","--no-log","--color","never"]),flush=True)'
        storage = tempfile.TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        program = "os.environ['XDG_STATE_HOME'] = %r\n" % storage.name + program
        term = QuestionPTY(self, program, width=96)
        self.addCleanup(term.close)
        for token, answer in (("Device:", "1"), ("Does this model and serial", "yes"),
                              ("Brand/OEM on the physical", ""), ("Are all these work-order", "yes"),
                              ("Start this procedure", "yes"), ("Review job", "r")):
            term.wait(token, seconds=40)
            term.send(answer + "\r")
        term.wait("Continue this job", seconds=15)
        offset = term.text.index("Continue this job")
        term.wait("Go", after=offset)
        term.send("b\r")
        term.wait("Review job", after=offset)
        term.send("\r")
        term.wait("EXIT 5", seconds=30)
        self.assertNotIn("Device:", term.text[offset:])
        self.assertNotIn("Brand/OEM", term.text[offset:])
        self.assertIn("PASS · FAST", term.text[offset:])
        self.assertEqual(term.text.count("Decision ID:"), 1)

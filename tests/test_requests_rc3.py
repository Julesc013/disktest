"""Request equivalence, no authority from verbs and literal argument contracts."""
import contextlib
import io
import unittest
from unittest import mock

import sys
from disktest_core import cli_schema, settings
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import models

from disktest_core.requests import RequestError, normalize_request


class RequestTests(unittest.TestCase):
    def test_no_arguments_remains_blank_wizard(self):
        request = normalize_request([])
        self.assertEqual((request.verb, request.arguments), ("wizard", ()))
        self.assertEqual(models.Config().device, "")
        self.assertFalse(models.Config().allow_destructive)

    def test_explicit_plan_and_legacy_plan_have_same_parser_input(self):
        explicit = normalize_request(["plan", "sda", "--no-log"])
        legacy = normalize_request(["sda", "--no-log", "--plan-only"])
        self.assertEqual(explicit.arguments, legacy.arguments)
        self.assertEqual(explicit.verb, legacy.verb)

    def test_run_preserves_literal_arguments_and_does_not_insert_approval(self):
        args = ["run", "sda", "--order-ref", "literal $(not-a-command); 'quote'"]
        request = normalize_request(args)
        self.assertEqual(request.arguments, tuple(args[1:]))
        self.assertNotIn("--yes", request.arguments)
        self.assertNotIn("--allow-destructive", request.arguments)

    def test_inspect_rejects_effect_expansion_requests(self):
        for flag in ("--allow-destructive", "--discard", "--remove=scsi", "--exception={}",
                     "--set-step=zero=on", "--step-param=zero.timeout=1", "--full-compare"):
            with self.subTest(flag=flag), self.assertRaises(RequestError):
                normalize_request(["inspect", "sda", flag])

    def test_helper_aliases_share_scope(self):
        for verb, flag in (("doctor", "--doctor"), ("catalog", "--list-steps")):
            self.assertEqual(normalize_request([verb]).arguments, normalize_request([flag]).arguments)
            self.assertTrue(normalize_request([verb]).helper)
        self.assertEqual(normalize_request(["doctor", "--json"]).arguments, ("--doctor-json",))
        self.assertEqual(normalize_request(["catalog", "systems"]).arguments, ("--list-systems",))
        self.assertEqual(normalize_request(["catalog", "scenarios"]).arguments, ("--list-scenarios",))

    def test_conflicting_scopes_are_rejected_before_discovery(self):
        for args in (["run", "--plan-only"], ["wizard", "--yes"], ["plan", "--doctor"],
                     ["catalog", "unknown"], ["--doctor", "--list-steps"],
                     ["doctor", "--device=sda"], ["catalog", "steps", "--yes"]):
            with self.subTest(args=args), self.assertRaises(RequestError):
                normalize_request(args)

    def test_job_inspection_never_falls_through_to_device_workflow(self):
        for args in (["job", "inspect", ""], ["--inspect-job="], ["--inspect-job", "   "],
                     ["--inspect-job=first", "--inspect-job", "second"]):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()) as errors:
                with mock.patch.object(settings, "apply_preferences",
                                       side_effect=AssertionError("reached configuration resolution")):
                    with self.assertRaises(SystemExit) as rejected:
                        engine._run_main(args)
                self.assertEqual(rejected.exception.code, 2)
                self.assertIn("job", errors.getvalue().lower())

    def test_single_job_path_preserves_literal_spaces_and_equals(self):
        path = "folder/ job=1.jsonl"
        explicit = normalize_request(["job", "inspect", path])
        flag = normalize_request(["--inspect-job=" + path])
        self.assertEqual((explicit.verb, flag.verb), ("job", "job"))
        parser = cli_schema.argument_parser()
        for request in (explicit, flag):
            self.assertEqual(parser.parse_args(request.arguments).inspect_job, path)

    def test_an_option_value_that_spells_a_verb_is_not_a_command(self):
        request = normalize_request(["--order-ref", "run", "sda"])
        self.assertEqual(request.arguments, ("--order-ref", "run", "sda"))
        self.assertFalse(request.explicit_verb)

    def test_inspect_simulation_never_dispatches_a_qualification_procedure(self):
        stream = io.StringIO()
        with mock.patch.object(execution_flow, "execute", side_effect=AssertionError("inspect executed work")), contextlib.redirect_stdout(stream):
            status = engine.main(["inspect", "--simulate", "sata-ssd", "--no-log", "--color", "never", "--yes"])
        self.assertEqual(status, 0)
        self.assertIn("Inspection complete", stream.getvalue())
        self.assertIn("No qualification workload was started.", " ".join(stream.getvalue().split()))
        self.assertNotIn("Self-test start", stream.getvalue())

    def test_plan_simulation_does_not_dispatch_or_grant_approval(self):
        stream = io.StringIO()
        with mock.patch.object(execution_flow, "execute", side_effect=AssertionError("plan executed work")), contextlib.redirect_stdout(stream):
            status = engine.main(["plan", "--simulate", "sata-ssd", "--no-log", "--color", "never"])
        self.assertEqual(status, 0)
        self.assertIn("PLAN ONLY", stream.getvalue())

    def test_run_without_approval_cannot_execute_from_a_pipe(self):
        stream = io.StringIO()
        with mock.patch.object(execution_flow, "execute", side_effect=AssertionError("unapproved run executed")), mock.patch.object(sys.stdin, "isatty", return_value=False), contextlib.redirect_stdout(stream):
            status = engine.main(["run", "--simulate", "sata-ssd", "--no-log", "--color", "never"])
        self.assertEqual(status, 2)
        self.assertIn("No test started", stream.getvalue())


if __name__ == "__main__":
    unittest.main()

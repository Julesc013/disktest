"""Explicit self-test requests retain obligations without granting operations.

Only closed synthetic hardware, in-process CLI entrypoints and temporary
preference data are used. No physical storage utility is dispatched.
"""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from disktest_core import engine, execution_flow, models, operator_review
from disktest_core import plan_model, runtime_errors, saved_settings, settings
from disktest_core import version as version_module
from test_qualification_083 import environment
from test_recovery_085 import encode_record
from test_specialist_read_090 import assert_preserved


def recorded_settings(device, config):
    """A valid old-shape record contains selections, not their former origin."""
    return {"schema_version": 1, "document_type": "disktest-settings-recovery",
        "program_version": version_module.VERSION, "run_id": "a" * 32,
        "started_unix": 100, "updated_unix": 110,
        "identity": saved_settings.recovery_identity(device),
        "settings": saved_settings.recovery_settings(config), "policy_digest": config.policy_digest,
        "status": "interrupted", "stage": "", "stages": [],
        "plan_keys": ["baseline", "read", "post"],
        "summary": {"verdict": "HOLD INCOMPLETE", "message": "Synthetic previous run",
                    "partial_io_unknown": False, "mutation_attempted": False},
        "log": {"name": "synthetic.log.txt", "bytes_synced": 0}}


class SelfTestRequestTests(unittest.TestCase):
    def cli(self, extra=(), scenario="sun-disk"):
        observed, stream = {}, io.StringIO()
        def execute(device, config, runner, probe, ui):
            work = execution_flow.Execution(device, config, runner, probe, ui)
            observed.update(work=work, runner=runner, config=config)
            ui.completed_execution = work
            return work.execute()
        with contextlib.redirect_stdout(stream), mock.patch.object(execution_flow, "execute", side_effect=execute):
            code = engine.main(["--simulate", scenario, "--yes", "--job-checked", "--allow-destructive",
                                "--no-log", "--color", "never", "--progress", "plain"] + list(extra))
        self.assertIn("work", observed, stream.getvalue())
        return code, observed["work"], observed["runner"], stream.getvalue()

    def test_cli_final_global_choice_is_required_independently_of_step_selection(self):
        cases = (((), 4, set()),
                 (("--self-test", "short"), 3, {"short"}),
                 (("--self-test=short",), 3, {"short"}),
                 (("--self-test", "both", "--self-test=none"), 4, set()),
                 (("--self-test=none", "--self-test", "short"), 3, {"short"}),
                 (("--self-test=short", "--self-test=long"), 3, {"long"}),
                 (("--self-test=short", "--set-step", "short=off"), 3, {"short"}),
                 (("--set-step", "short=off", "--self-test=short"), 3, {"short"}),
                 (("--self-test=short", "--set-step", "short=auto"), 3, {"short"}),
                 (("--self-test=short", "--self-test=none", "--set-step", "short=on"), 3, {"short"}))
        for arguments, expected, required in cases:
            with self.subTest(arguments=arguments):
                code, work, runner, text = self.cli(arguments)
                self.assertEqual(code, expected, text)
                self.assertEqual(work.required_steps & {"short", "long"}, required)
                self.assertEqual(set(work.outcome.required_missing), required)
                self.assertEqual(work.outcome.read_bytes, work.device.size)
                self.assertEqual(work.base_config.self_test_origin, "invocation" if arguments and any(
                    item.split("=", 1)[0] == "--self-test" for item in arguments) else "default")
                assert_preserved(self, runner, work.outcome)

    def test_unsupported_default_stays_optional_but_explicit_results_remain_missing(self):
        for arguments, missing in (((), set()), (("--self-test=short",), {"short"}),
                                   (("--self-test=long",), {"long"}), (("--self-test=both",), {"short", "long"})):
            with self.subTest(arguments=arguments):
                code, work, runner, text = self.cli(arguments, "unsupported-selftest")
                self.assertEqual(code, 3 if missing else 0, text)
                self.assertEqual(set(work.outcome.required_missing), missing)
                self.assertEqual(work.outcome.full_written_bytes, work.device.size)
                self.assertFalse(any(argv[0] == "smartctl" and "-t" in argv for argv in runner.history))

    def test_supported_ordinary_default_and_explicit_short_keep_the_same_work(self):
        plans = []
        for arguments in ((), ("--self-test=short",)):
            code, work, _runner, text = self.cli(arguments, "sata-hdd")
            self.assertEqual(code, 0, text)
            self.assertIn("short", work.outcome.completed)
            self.assertEqual(work.outcome.full_written_bytes, work.device.size)
            plans.append([step.key for step in work.plan])
        self.assertEqual(plans[0], plans[1])

    def test_editor_same_value_records_request_and_invalidates_previous_approval(self):
        device, config, _runner, _probe, ui = environment("sun-disk")
        previous = config.approved_plan_digest
        with mock.patch("builtins.input", return_value=""):
            self.assertTrue(operator_review.edit_setting(config, "self_test", device, ui))
        self.assertEqual((config.self_test, config.self_test_origin), ("short", "editor"))
        self.assertIn("short", plan_model.plan_requirements(device, config))
        self.assertEqual((config.job_check, config.approved_plan_digest, config.allow_destructive), ("unknown", "", False))
        self.assertTrue(previous)
        row = operator_review.settings_rows(config, device, ui)["coverage"][0]
        self.assertIn("short required; blocked", row.effective)
        self.assertIn("interactive selection", row.effective)

    def test_editor_back_preserves_default_and_request_while_replacement_removes_only_global_request(self):
        device, config, _runner, _probe, ui = environment("sun-disk")
        for origin in ("default", "invocation"):
            config.self_test_origin = origin
            before = copy.deepcopy(config)
            with mock.patch("builtins.input", return_value="back"):
                self.assertFalse(operator_review.edit_setting(config, "self_test", device, ui))
            self.assertEqual(config, before)
        config.step_overrides = {"short": "on"}
        config.policy_data = {"rules": [{"id": "required-long", "match": {},
            "effect": {"require_self_tests": ["long"]}, "reason": "Synthetic site requirement"}]}
        for value in ("both", "none"):
            with mock.patch("builtins.input", return_value=value):
                operator_review.edit_setting(config, "self_test", device, ui)
        self.assertEqual(plan_model.requested_self_tests(config), set())
        self.assertTrue({"short", "long"} <= plan_model.plan_requirements(device, config))
        self.assertNotIn("short", {step.key for step in plan_model.build_plan(device, config)})

    def test_step_editor_off_cannot_erase_current_global_requirement(self):
        device, config, _runner, _probe, ui = environment("sun-disk", self_test_origin="invocation")
        rows = plan_model.operation_states(device, config)
        index = str(next(index for index, row in enumerate(rows, 1) if row.key == "short"))
        with mock.patch("builtins.input", side_effect=[index, "off", "0", "0"]):
            operator_review.edit_steps(config, device, ui)
        self.assertEqual(config.step_overrides["short"], "off")
        self.assertIn("short", plan_model.plan_requirements(device, config))
        self.assertEqual(config.self_test_origin, "invocation")

    def test_recovery_adopts_a_new_request_without_importing_or_claiming_old_origin(self):
        device, config, runner, probe, ui = environment("sun-disk")
        for original_origin in ("default", "invocation"):
            config.self_test_origin = original_origin
            record = recorded_settings(device, config)
            self.assertNotIn("self_test_origin", record["settings"]["values"])
            parsed = saved_settings.parse_recovery_record(encode_record(record), device, now=120)
            restored = saved_settings.restore_recovery_settings(config, device, parsed)
            if original_origin == "invocation":
                self.assertEqual(restored.self_test_origin, "invocation")
                self.assertNotIn("earlier origin unavailable", settings.self_test_selection(restored))
            else:
                self.assertEqual(restored.self_test_origin, "restored")
                self.assertIn("earlier origin unavailable", settings.self_test_selection(restored))
            self.assertIn("short", plan_model.plan_requirements(device, restored))
            self.assertFalse(restored.audited or restored.yes or restored.allow_destructive or restored.approved_plan_digest)
            self.assertEqual(restored.exceptions, [])
            fresh = execution_flow.Execution(device, restored, runner, probe, ui)
            self.assertEqual((fresh.outcome.completed, fresh.outcome.coverage), ([], {}))

    def test_recovery_discloses_new_request_before_adoption_and_no_keeps_current_choice(self):
        device, config, runner, _probe, ui = environment("sun-disk")
        record = recorded_settings(device, config)
        found = {"records": [{"path": "/synthetic-not-opened", "record": record, "age_seconds": 1}]}
        for answer in ("no", "yes"):
            with self.subTest(answer=answer):
                def choose(*_args, **_kwargs):
                    shown = " ".join(ui.stream.getvalue().split())
                    self.assertIn("restored selection; earlier origin unavailable", shown)
                    self.assertIn("new current request", shown)
                    return answer
                with mock.patch.object(saved_settings, "discover_recovery_records", return_value=found), \
                        mock.patch.object(ui, "question", side_effect=choose):
                    restored = engine.offer_session_recovery(config, device, runner, ui, explicit_path="/synthetic-not-opened")
                self.assertEqual(restored.self_test_origin, "restored" if answer == "yes" else "default")
                self.assertEqual("short" in plan_model.plan_requirements(device, restored), answer == "yes")

    def test_origin_is_validated_bound_to_approval_and_not_a_preference_input(self):
        device, config, _runner, _probe, _ui = environment("sun-disk")
        old_scope = settings.job_scope(config)
        config.self_test_origin = "invocation"
        self.assertNotEqual(settings.job_scope(config), old_scope)
        self.assertEqual(models.material_parameters(config, exception=True)["self_test_origin"], "invocation")
        with self.assertRaises(runtime_errors.CheckError):
            plan_model.validate_approved_plan(device, config)
        for invalid in (None, True, [], "old approval"):
            config.self_test_origin = invalid
            with self.subTest(invalid=invalid), self.assertRaises(runtime_errors.CheckError):
                settings.validate_config(config)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.json"
            for field, value in (("self_test", "short"), ("self_test_origin", "invocation")):
                path.write_text(json.dumps({"schema_version": 2, "preferences": {field: value}}))
                with self.subTest(field=field), self.assertRaises(runtime_errors.CheckError):
                    settings.read_preferences_file(str(path))


if __name__ == "__main__":
    unittest.main()

"""Distinct alternatives, intentional repeats and legacy recovery preferences."""
import json
import pathlib
import tempfile
import unittest
from disktest import command_builders, dispatch, models, recovery_control, settings, simulation
from support.question_runner import FixtureRunner


class QuestionRecovery(unittest.TestCase):
    def test_sixth_distinct_candidate_is_not_refused_by_repeat_limit(self):
        runner = FixtureRunner()
        controller = recovery_control.RecoveryController(models.Config(retries=0), runner)
        original = models.CommandResult(["sg_inq", "/dev/SYNTHETIC"], 1)
        route = controller.route("investigation", original, "synthetic-epoch", "Determine the unresolved native report")
        # These are fixture-only read adapters; no subprocess, real target or
        # invented native success. The sixth supplies the simulated evidence.
        actions = [list(parts) + ["/dev/SYNTHETIC"] for parts in
                   (("sg_inq", "--page=0x80"), ("sg_inq", "--page=0x83"),
                    ("sg_readcap", "--long", "--readonly"), ("sg_logs", "--list"),
                    ("sg_logs", "--all"), ("sg_requests", "--hex", "--maxlen=252"))]
        for index, argv in enumerate(actions):
            result = controller.dispatch(route, argv, lambda: runner.capture_fixture(models.CommandResult(argv, 0 if index == 5 else 1)))
            self.assertEqual(result.returncode, 0 if index == 5 else 1)
        self.assertEqual(controller.used, 6)
        with self.assertRaises(dispatch.RecoveryDenied):
            controller.run(route, actions[-1], repeat_reason="not a valid new question")
        self.assertEqual(controller.used, 6)

    def test_exact_confirmation_has_its_own_repeat_limit(self):
        runner = FixtureRunner()
        controller = recovery_control.RecoveryController(models.Config(retries=1), runner)
        route = controller.route("diagnostic-range", target_epoch="epoch", reason="Attributable error window")
        device = simulation.simulated_device("sas-hdd")
        first = command_builders.read_range_command(device, "/dev/SYNTHETIC", 0, 512)
        other = command_builders.read_range_command(device, "/dev/SYNTHETIC", 512, 512)
        controller.run(route, first)
        with self.assertRaises(dispatch.RecoveryDenied):
            controller.run(route, first)
        controller.run(route, first, repeat_reason="independent reproducibility check at the same range")
        with self.assertRaises(dispatch.RecoveryDenied):
            controller.run(route, first, repeat_reason="would exceed the exact repeat limit")
        controller.run(route, other)
        self.assertEqual(controller.used, 3)

    def test_legacy_zero_preserves_stop_but_new_zero_means_no_repeats(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "preferences.json"
            for schema, expected in ((2, "stop"), (3, "auto")):
                path.write_text(json.dumps({"schema_version": schema, "preferences": {"recovery": "auto", "retries": 0}}))
                values, _, _ = settings.read_preferences_file(str(path))
                self.assertEqual(values["recovery"], expected)
                self.assertEqual(values["retries"], 0)


if __name__ == "__main__":
    unittest.main()

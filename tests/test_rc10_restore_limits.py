"""Current recovery intent must survive adoption of historical selections."""
import dataclasses
import io
import unittest
from unittest import mock

from disktest_core import (cli_schema, incidents, models, operator_review, plan_model,
                           saved_settings, settings, simulation, terminal_ui)
from disktest_core import version as version_module


class RestoreLimitTests(unittest.TestCase):
    def setUp(self):
        self.device = simulation.simulated_device("sata-hdd")

    def record(self, version="0.9.0-rc.10", **old):
        config = models.Config(**old)
        with mock.patch.object(version_module, "VERSION", version):
            selections = saved_settings.recovery_settings(config)
        return {"schema_version": 1, "document_type": "disktest-settings-recovery",
                "program_version": version, "run_id": "1" * 32,
                "started_unix": 100, "updated_unix": 101,
                "identity": saved_settings.recovery_identity(self.device),
                "settings": selections, "policy_digest": "", "status": "interrupted",
                "stage": "read", "stages": [], "plan_keys": ["read"],
                "summary": {"verdict": "", "message": "", "partial_io_unknown": False,
                            "mutation_attempted": False},
                "log": {"name": "synthetic.log", "bytes_synced": 0}}

    def cli(self, **values):
        parser = cli_schema.argument_parser()
        flags = ["--" + name.replace("_", "-") + "=" + str(value) for name, value in values.items()]
        args = parser.parse_args(flags)
        config = dataclasses.replace(models.Config(), **{name: getattr(args, name) for name in values})
        settings.explicit_selection_origins(config, parser, {f.split("=")[0] for f in flags})
        return config

    def test_new_explicit_limits_and_stop_or_ask_are_not_relaxed(self):
        old = {"recovery": "auto", "retries": 5, "fault_rounds": 10, "fault_write_rounds": 9,
               "fault_incident_seconds": 1800, "fault_regions": 64, "fault_total_seconds": 14400}
        for mode in ("stop", "ask"):
            with self.subTest(mode=mode):
                selections = {"recovery": mode, "retries": 0, "fault_rounds": 0, "fault_write_rounds": 1,
                              "fault_incident_seconds": 20, "fault_regions": 2, "fault_total_seconds": 60}
                current = self.cli(**selections)
                current.allow_destructive = current.yes = current.audited = True
                current.job_check = "yes"
                current.approved_plan_digest = "not-authority"
                restored = saved_settings.restore_recovery_settings(current, self.device, self.record(**old))
                self.assertEqual({name: getattr(restored, name) for name in selections}, selections)
                self.assertTrue(all(settings.selection_origin(restored, name) == "explicit invocation" for name in selections))
                self.assertEqual(incidents.Budget(restored).limits["fault_write_rounds"], 0)
                self.assertFalse(restored.allow_destructive or restored.yes or restored.audited or restored.approved_plan_digest)
                self.assertEqual(restored.job_check, "unknown")
                self.assertTrue(current.allow_destructive)

    def test_explicit_release_default_and_other_current_selection_origins_survive(self):
        for origin in ("invocation", "editor", "preferences"):
            with self.subTest(origin=origin):
                # Explicitly selecting the release-default 3 still matters
                # when a preceding saved run allowed ten local writes.
                current = models.Config(fault_write_rounds=3, recovery="ask")
                for name in ("fault_write_rounds", "recovery"):
                    settings.record_origin(current, name, origin)
                restored = saved_settings.restore_recovery_settings(current, self.device,
                    self.record(fault_write_rounds=10, recovery="auto"))
                self.assertEqual(restored.fault_write_rounds, 3)
                self.assertEqual(restored.recovery, "ask")
                self.assertEqual(restored._selection_origins["fault_write_rounds"], origin)
                self.assertEqual(restored._selection_origins["recovery"], origin)

    def test_unselected_current_settings_and_historical_migration_still_adopt(self):
        current = models.Config()
        restored = saved_settings.restore_recovery_settings(current, self.device,
            self.record(fault_rounds=4, fault_write_rounds=2, recovery="ask", retries=3))
        self.assertEqual((restored.fault_rounds, restored.fault_write_rounds, restored.recovery, restored.retries),
                         (4, 2, "ask", 3))
        self.assertTrue(all(restored._selection_origins[name] == "restored"
                            for name in ("fault_rounds", "fault_write_rounds", "recovery", "retries")))
        # RC9 did not serialize fault limits. The current configured value
        # still applies, and zero under the old repeat semantics becomes Stop.
        old = self.record("0.9.0-rc.9", retries=0, recovery="auto")
        old["settings"].pop("recovery_semantics_revision", None)
        restored = saved_settings.restore_recovery_settings(current, self.device, old)
        self.assertEqual(restored.recovery, "stop")
        self.assertEqual(restored.fault_write_rounds, current.fault_write_rounds)
        self.assertFalse(restored.approved_plan_digest)

    def test_review_displays_effective_write_round_cap(self):
        for total, selected, expected in ((2, 8, 2), (0, 3, 0), (7, 3, 3)):
            with self.subTest(total=total, selected=selected):
                cfg = models.Config(fault_rounds=total, fault_write_rounds=selected)
                policy = plan_model.derive_policy(self.device, cfg)
                plan = plan_model.build_plan(self.device, cfg, policy)
                ui = terminal_ui.UI("never", io.StringIO())
                with mock.patch.object(ui, "field", wraps=ui.field) as field:
                    operator_review.print_plan(self.device, cfg, policy, plan, ui)
                values = [call.args[1] for call in field.call_args_list if call.args[0] == "Fault investigation"]
                self.assertEqual(len(values), 1)
                self.assertIn("%d local write rounds" % expected, values[0])
                self.assertEqual(incidents.Budget(cfg).limits["fault_write_rounds"], expected)


if __name__ == "__main__":
    unittest.main()

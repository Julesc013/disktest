"""Shared restore fixtures. Test cases own the expected outcomes."""
import dataclasses
import unittest
from unittest import mock
from disktest import cli_schema, models, saved_settings, settings, simulation
from disktest import version as version_module


class RestoreFixture(unittest.TestCase):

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

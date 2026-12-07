"""Observed backend selection is not runtime coverage (synthetic device only)."""
import io
import unittest
from types import SimpleNamespace

from disktest_core import capabilities, models, simulation, terminal_ui


class CapabilityEvidence(unittest.TestCase):
    def test_missing_present_unverified_and_reported_are_distinct(self):
        config = models.Config(tool_snapshot={'dd': True, 'fio': False, 'smartctl': True, 'wipefs': False},
            tool_features={'dd_version': 'dd (coreutils) 9.4', 'fio_version': 'unverified'})
        runner = SimpleNamespace(tool_bindings={'dd': ('/fixture/dd', (1, 2, 3, 4, 5))})
        rows = {x.name: x for x in capabilities.tool_observations(config,
            {'dd': True, 'fio': True, 'smartctl': True, 'wipefs': False}, runner)}
        self.assertEqual({k: v.state for k, v in rows.items()},
            {'dd': 'reported', 'fio': 'unverified', 'smartctl': 'present', 'wipefs': 'missing'})
        self.assertEqual(rows['dd'].identity, (1, 2, 3, 4, 5))
        self.assertEqual(rows['fio'].identity, ())
        self.assertEqual(rows['fio'].version, '')

    def test_engine_advertisement_and_plan_selection_never_claim_usable(self):
        device = simulation.simulated_device('sata-ssd')
        for snapshot, policy, expected, requested in (
                (None, 'strict', 'unverified', 'libaio'),
                ({'fio': True, 'dd': True}, 'strict', 'selected', 'libaio'),
                ({'fio': True, 'dd': True}, 'strict', 'unavailable', 'io_uring'),
                ({'fio': True, 'dd': True}, 'preferred', 'selected', 'io_uring')):
            with self.subTest(snapshot=snapshot, policy=policy, requested=requested):
                config = models.Config(tool_snapshot=snapshot, command_backends={'read': 'fio'},
                    tool_features={'fio_engines': ['psync', 'libaio'], 'fio_engine_query': 'reported'},
                    read_engine=requested, read_engine_policy=policy)
                row = capabilities.read_backend_observation(device, config)
                self.assertEqual(row['state'], expected)
                self.assertEqual(row['engine_candidates'], {'psync': 'advertised', 'libaio': 'advertised', 'io_uring': 'not-advertised'})
                self.assertIsNone(row['runtime_usable'])
                self.assertFalse(row['operation_authorization'])
        config = models.Config(tool_snapshot={'fio': False, 'dd': True}, tool_features={'fio_engine_query': 'unverified'})
        self.assertEqual(set(capabilities.read_backend_observation(device, config)['engine_candidates'].values()), {'unknown'})

    def test_actual_simulated_capability_event_retains_scope_and_does_not_approve(self):
        ui = terminal_ui.UI('never', io.StringIO())
        events = []
        ui.events.add_sink(lambda event: events.append(event.as_dict()))
        runner = simulation.SimRunner('sata-ssd', ui)
        config = models.Config(simulate='sata-ssd')
        capabilities.snapshot_tool_availability(config, runner.device, runner)
        row = next(r['payload'] for r in events if r['kind'] == 'capability.snapshot')
        self.assertTrue(row['simulated'])
        self.assertFalse(row['physical_qualification'])
        self.assertIsNone(row['read']['runtime_usable'])
        self.assertFalse(row['read']['operation_authorization'])
        self.assertFalse(config.allow_destructive or config.approved_plan_digest)
        self.assertEqual(config.tool_features['fio_engine_query'], 'synthetic')


if __name__ == '__main__':
    unittest.main()

"""Compact result projection; independent of execution or drive observation."""
import copy
import unittest

from disktest import result_model
from support.host_model import execution


class RC10SummaryCompaction(unittest.TestCase):
    def test_normal_omits_replayed_complete_timeline_and_details_retains_each_stage(self):
        exe, runner, _ = execution(profile='hdd')
        first, second, *_ = exe.plan
        exe.outcome.completed = [first.key]
        exe.outcome.stage_results = [
            {'key': first.key, 'status': 'COMPLETE', 'elapsed': 0.2},
            {'key': second.key, 'status': 'STOPPED', 'elapsed': 1.1}]
        exe.outcome.assessment = result_model.OutcomeAssessment('DISKTEST ERROR', (second.key,), (), (), 'error-incomplete', 3)
        before = copy.deepcopy(exe.outcome)
        exe.summary()
        prose = exe.ui.stream.getvalue()
        self.assertIn('1 complete', prose)
        self.assertNotIn('COMPLETE — ' + first.title, prose)
        self.assertIn('STOPPED — ' + second.title, prose)
        self.assertIn('Not run:', prose)
        self.assertIn(second.title, prose.split('\nResult\n')[1])
        exe.ui.stream.seek(0); exe.ui.stream.truncate(0)
        exe.summary(details=True)
        details = exe.ui.stream.getvalue()
        self.assertIn('COMPLETE — ' + first.title, details)
        self.assertIn('STOPPED — ' + second.title, details)
        self.assertEqual(exe.outcome.completed, before.completed)
        self.assertEqual(exe.outcome.stage_results, before.stage_results)
        self.assertEqual(runner.history, [])

    def test_final_card_primary_once_and_mixed_causes_still_distinct(self):
        exe, _, _ = execution(profile='read')
        primary, competing, gap = ('Synthetic medium observation', 'Synthetic independent path observation', 'Independent report gap')
        exe.outcome.failures = [primary, competing]
        exe.outcome.warnings = [competing]
        exe.outcome.limitations = [gap, competing]
        exe.outcome.assessment = result_model.OutcomeAssessment('FAIL', ('read',), (), (), 'fail-drive', 2)
        before = copy.deepcopy(exe.outcome)
        exe.summary()
        prose = exe.ui.stream.getvalue()
        self.assertEqual(prose.count(primary), 1)
        self.assertEqual(prose.count(competing), 1)
        self.assertEqual(prose.count(gap), 1)
        self.assertIn('Why: ' + primary, prose)
        self.assertIn('Failure: ' + competing, prose)
        self.assertEqual(exe.outcome.failures, before.failures)
        self.assertEqual(exe.outcome.warnings, before.warnings)
        self.assertEqual(exe.outcome.limitations, before.limitations)
        self.assertEqual(result_model.outcome_exit(exe.outcome), 2)

    def test_known_unchanged_zeros_grouped_but_changes_history_unknown_stay_explicit(self):
        exe, _, _ = execution(profile='read')
        exe.baseline = {'passed': True, 'temperature': 32, 'attributes': {
            '5': 0, '187': 0, '188': 7, '197': 0, '198': 0, '199': 0}}
        exe.outcome.final_health = {'passed': True, 'temperature': 35, 'attributes': {
            '5': 0, '187': 0, '188': 7, '197': 1, '199': 0}}
        before = copy.deepcopy(exe.outcome.final_health)
        exe.summary()
        prose = ' '.join(exe.ui.stream.getvalue().split())
        self.assertIn('Unchanged at zero: ATA 5 raw, ATA 187 raw, ATA 199 raw', prose)
        self.assertIn('ATA 188 raw: 7 → 7', prose)
        self.assertIn('ATA 197 raw: 0 → 1', prose)
        self.assertIn('ATA 198 raw: 0 → unavailable', prose)
        self.assertIn('Temperature C: 32 → 35', prose)
        self.assertNotIn('ATA 5 raw: 0 → 0', prose)
        exe.ui.stream.seek(0); exe.ui.stream.truncate(0)
        exe.summary(details=True)
        details = ' '.join(exe.ui.stream.getvalue().split())
        self.assertIn('ATA 5 raw: 0 → 0', details)
        self.assertIn('ATA 199 raw: 0 → 0', details)
        self.assertEqual(exe.outcome.final_health, before)


if __name__ == '__main__':
    unittest.main()

"""RC10 retained recovered outcome, independent transfer evidence controls."""
import copy
import unittest

from validate_cli08 import check_cli_result

RC10 = '0.9.0-rc.10'
RC9 = '0.9.0-rc.9'


def recovered_text(name):
    fact = ('Full readback: full logical read complete' if name == 'read-resume' else
            'Full zero write: COMPLETE — 1000 bytes; persistence barriers completed')
    return ('SYNTHETIC\n' + fact + '\nFinding (resolved): Settled native data worker interrupted before exact completion\n'
            '\nResult\n------------\nPASS — Recovered\n  Target: synthetic\n'
            '  Why: All required checks completed; the original incident and verified recovery remain in the evidence.\n'
            '  Next: Review work-order acceptance.\n')


def record(kind, payload):
    return {'kind': kind, 'payload': payload}


def recovered_rows(name):
    step = 'read' if name == 'read-resume' else 'zero'
    kind = 'read' if step == 'read' else 'write'
    original = {'kind': 'command.terminal', 'command_id': 'original', 'payload': {
        'actor_state': 'terminated', 'status': -2, 'interrupted': True, 'timed_out': True}}
    replacement = {'kind': 'command.terminal', 'command_id': 'replacement', 'payload': {
        'actor_state': 'terminated', 'status': 0, 'interrupted': False, 'timed_out': False}}
    rows = [original, record('finding.created', {'id': 'F001', 'category': 'surface-interruption', 'state': 'unresolved',
                    'step': step, 'source_observation_ids': ['original'], 'evidence': {'actor_state': 'terminated', 'complete': False}}),
            replacement,
            record('coverage.accepted', {'id': 'E001', 'step': step, 'kind': kind, 'range_start': 0, 'range_bytes': 512,
                    'source_observation_ids': ['replacement']})]
    if kind == 'write':
        rows.append(record('coverage.accepted', {'id':'E002', 'step': step, 'kind': 'persist', 'range_start': 0,
                        'range_bytes': 512, 'dependencies': ['E001'], 'source_observation_ids': ['barrier']}))
    rows.extend([record('finding.transition', {'finding_id': 'F001', 'transition': {'state': 'resolved', 'resolution': 'verified',
                    'evidence': {'actor_state': 'terminated', 'complete': True, 'provenance': {'command_id': 'replacement'}}}}),
            record('stage.terminal', {'key': step, 'status': 'COMPLETE', 'attempted': True, 'required': True}),
            record('message', {'result_guidance': {'result': 'PASS — Recovered', 'verdict': 'PASS',
                    'why': 'All required checks completed; the original incident and verified recovery remain in the evidence.'}})])
    return rows


class RecoveredTranscriptTests(unittest.TestCase):
    def test_recovered_text_is_required_for_rc10_resume_not_clean_or_remediated(self):
        for name in ('read-resume', 'write-resume'):
            text = recovered_text(name)
            with self.subTest(name=name):
                self.assertTrue(check_cli_result(name, 0, text, version=RC10))
                self.assertFalse(check_cli_result(name, 0, text.replace('PASS — Recovered', 'PASS — Clean'), version=RC10))
                self.assertFalse(check_cli_result(name, 0, text.replace('PASS — Recovered', 'PASS — Remediated'), version=RC10))
                self.assertFalse(check_cli_result(name, 0, text.replace(' the original incident and verified recovery remain in the evidence.', ''), version=RC10))
                self.assertFalse(check_cli_result(name, 0, text.replace('Finding (resolved)', 'Finding (unresolved)'), version=RC10))
        self.assertFalse(check_cli_result('read-resume', 0, recovered_text('read-resume').replace('full logical read complete', 'incomplete'), version=RC10))
        self.assertFalse(check_cli_result('write-resume', 0, recovered_text('write-resume').replace('persistence barriers completed', 'persistence not established'), version=RC10))

    def test_legacy_clean_label_remains_version_scoped(self):
        synthetic = '\nSYNTHETIC\nResult\n----\nPASS\n  Why: Required tests completed\n  Next: Review.\n'
        for name in ('read-resume', 'write-resume'):
            self.assertTrue(check_cli_result(name, 0, synthetic, version=RC9))
            self.assertFalse(check_cli_result(name, 0, synthetic, version=RC10))

    def test_debug_witness_requires_same_finding_and_replacement_proof(self):
        from capture_transcripts_rc7 import validate_recovery_witness
        for name in ('read-resume', 'write-resume'):
            rows = recovered_rows(name)
            self.assertTrue(validate_recovery_witness(rows, name, RC10))
            for change in ('different-finding', 'incomplete-replacement', 'different-command', 'no-stage', 'clean-result', 'lost-terminal', 'failed-replacement', 'invalidated-proof'):
                damaged = copy.deepcopy(rows)
                closure = next(r['payload'] for r in damaged if r['kind'] == 'finding.transition')
                if change == 'different-finding': closure['finding_id'] = 'F002'
                if change == 'incomplete-replacement': closure['transition']['evidence']['complete'] = False
                if change == 'different-command': damaged[3]['payload']['source_observation_ids'] = ['original']
                if change == 'no-stage': damaged = [r for r in damaged if r['kind'] != 'stage.terminal']
                if change == 'clean-result': damaged[-1]['payload']['result_guidance']['result'] = 'PASS — Clean'
                if change == 'lost-terminal': del damaged[2]
                if change == 'failed-replacement': damaged[2]['payload']['status'] = 1
                if change == 'invalidated-proof': damaged.insert(-1, record('coverage.invalidated', {'previous_proof_id': 'E001'}))
                with self.subTest(name=name, change=change):
                    self.assertFalse(validate_recovery_witness(damaged, name, RC10))
        write = recovered_rows('write-resume')
        write[4]['payload']['dependencies'] = ['OTHER']
        self.assertFalse(validate_recovery_witness(write, 'write-resume', RC10))


if __name__ == '__main__':
    unittest.main()

"""Execute the safe public guide examples on the actual source entry.

No real device reference, global installation, shell profile or network is used.
Interactive and managed delivery examples have separate PTY/lifecycle fixtures.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from disktest import version

ROOT = Path(__file__).resolve().parents[1]


class DocumentedRoutes(unittest.TestCase):
    def invoke(self, args, directory, status=0):
        result = subprocess.run([sys.executable, '-I', '-S', '-B', str(ROOT/'run.py')] + list(args),
            cwd=directory, env=dict(os.environ, XDG_STATE_HOME=str(Path(directory)/'state')),
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, status, result.stdout[-3000:] + result.stderr[-3000:])
        self.assertNotIn('Traceback', result.stdout + result.stderr)
        return result

    def check_private_only(self, directory, count):
        state = Path(directory)/'state'/'disktest'
        self.assertEqual(len(list((state/'logs').glob('session-*.jsonl'))), count)
        self.assertEqual(list((state/'operator-logs').glob('*')), [])

    def test_source_discovery_and_simulated_plan_examples(self):
        with tempfile.TemporaryDirectory() as directory:
            for args, token in ((('--version',), version.VERSION),
                                (('--help',), 'Python 3.8+'),
                                (('--list-scenarios','--no-log'), 'Synthetic fixtures only'),
                                (('catalog','steps','--no-log'), 'Initial identity and health evidence'),
                                (('--simulate','sata-ssd','--plan-only','--no-log'), 'SIMULATION'),
                                (('--simulate','sata-ssd','--plan-only','--step-param','read.read_depth=4','--no-log'), 'SIMULATION')):
                with self.subTest(args=args):
                    completed = self.invoke(args, directory)
                    self.assertIn(token, completed.stdout)
            self.check_private_only(directory, 4)

    def test_doctor_and_configuration_examples_are_single_target_free_documents(self):
        with tempfile.TemporaryDirectory() as directory:
            doc = json.loads(self.invoke(('--doctor-json','--output','normal','--no-log'), directory).stdout)
            self.assertFalse(doc['target_accessed'])
            self.assertFalse(doc['operation_authorization'])
            result = self.invoke(('config','show','--json','--no-log'), directory)
            document = json.loads(result.stdout)
            self.assertFalse(document['target_accessed'] or document['operation_authorization'])
            sample = ROOT/'examples/disktest/preferences.example.json'
            result = self.invoke(('config','validate','--preferences-file',str(sample),'--json','--no-log'), directory)
            self.assertEqual(json.loads(result.stdout)['action'], 'validate')
            template = json.loads(self.invoke(('config','template','--no-log'), directory).stdout)
            preferences = Path(directory)/'template.json'
            preferences.write_text(json.dumps(template))
            result = self.invoke(('config','validate','--preferences-file',str(preferences),'--json','--no-log'), directory)
            doc = json.loads(result.stdout)
            self.assertFalse(doc['target_accessed'] or doc['operation_authorization'])
            self.check_private_only(directory, 5)

    def test_documented_policy_example_on_an_owned_trusted_path(self):
        # A world-writable ancestor of a checkout (including /tmp) is not a
        # legitimate native policy location. Use only a private disposable
        # subdirectory of the actual ordinary account's home.
        with tempfile.TemporaryDirectory(prefix='disktest-doc-policy-', dir=str(Path.home())) as directory:
            path = Path(directory)/'policy.example.json'
            shutil.copyfile(ROOT/'examples/disktest/policy.example.json', path)
            path.chmod(0o600)
            result = self.invoke(('--policy-file',str(path),'--check-policy','--no-log'), directory)
            self.assertIn('SHA256=', result.stdout)
            self.assertIn('No device was accessed', result.stdout)
            self.check_private_only(directory, 1)

"""T10-57. Damage ordinary private files after close, before result commit."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = """
import os, pathlib, sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1] + "/source")
from disktest import engine, job_history
commit = job_history.commit_decision
def change(history, execution, journals):
    assert history.closed_cleanly and all(j.closed_cleanly for j in journals)
    role, damage = sys.argv[2:4]
    entry = history.file if role == 'history' else next(j for j in journals if j.role == role)
    path = pathlib.Path(entry.path)
    if damage == 'late-loss':
        verify = job_history._verify_closed_input
        def dropped(item, identity):
            value = verify(item, identity)
            if item is history.file:
                path.unlink()
            return value
        job_history._verify_closed_input = dropped
    elif damage == 'lost':
        path.unlink()
    elif damage == 'corrupt':
        with path.open('r+b') as file:
            file.seek(-2, 2)
            old = file.read(1)
            file.seek(-2, 2)
            file.write(bytes([old[0] ^ 1]))
    elif damage == 'replace':
        other = path.with_suffix('.copy')
        other.write_bytes(path.read_bytes())
        other.chmod(0o600)
        os.replace(other, path)
    return commit(history, execution, journals)
with patch.object(job_history, 'commit_decision', change):
    sys.exit(engine.main(sys.argv[4:]))
"""


class PublicationInputs(unittest.TestCase):
    def test_closed_prefix_must_still_exist_match_and_be_owned_at_publication(self):
        for role in ("history", "internal-debug", "operator"):
            for damage in ("lost", "corrupt", "replace", "late-loss"):
                with self.subTest(role=role, damage=damage), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    report = root / "optional.json"
                    result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", SCRIPT, str(ROOT),
                        role, damage, "--simulate", "sata-ssd", "--yes", "--job-checked",
                        "--allow-destructive", "--color", "never", "--no-preferences",
                        "--log-level", "normal", "--log", str(root / "operator.log"),
                        "--report", str(report)], env=dict(os.environ, XDG_STATE_HOME=str(root / "state")),
                        cwd=root, text=True, capture_output=True, timeout=90)
                    trace = result.stdout + result.stderr
                    self.assertEqual(result.returncode, 2, trace[-500:])
                    self.assertIn("RESULT FINALIZATION FAILED", trace)
                    self.assertNotRegex(trace, r"(?m)^(?:Result: )?PASS\b")
                    self.assertFalse(report.exists())
                    self.assertFalse(list(root.rglob("*.decision.json")))

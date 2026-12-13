"""Shared pipeline fixtures. Test cases own the expected outcomes."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from runner_fixtures import fixture_runner
from disktest import journal as journal_store
from disktest import runtime_errors
from disktest import terminal_ui


class PipelineFixture(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="disktest-output-fixture-")
        self.root = Path(self.directory.name)
        self.logs = []
        self.counter = 0
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(self.close_logs)

    def close_logs(self):
        for log in self.logs:
            with contextlib.suppress(runtime_errors.CheckError, OSError):
                log.close()

    def script(self, body, name="fixture.py"):
        self.counter += 1
        parent = self.root / ("script-%s" % self.counter)
        parent.mkdir()
        path = parent / name
        path.write_text("#!" + sys.executable + "\n" + body, encoding="utf-8")
        path.chmod(0o700)
        return str(path)

    def pipeline(self, display="normal", log_level="debug", stream=None, heartbeat=0, log_class=None):
        path = self.root / ("evidence-%s.log.txt" % len(self.logs))
        log = (log_class or journal_store.EvidenceLog)(level=log_level)
        # This guard authorizes only the ordinary disposable fixture directory.
        log.open(path, lambda fd, st: st.st_dev == self.root.stat().st_dev)
        self.logs.append(log)
        screen = stream if stream is not None else io.StringIO()
        ui = terminal_ui.UI("never", screen, output=display, log=log)
        runner = fixture_runner(ui, heartbeat=heartbeat)
        runner.ui.output = display
        return runner, screen, log, path

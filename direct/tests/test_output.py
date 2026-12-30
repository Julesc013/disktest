"""The plain display and human transcript must stay interchangeable."""
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from disktest.output import Output
from .bench import Bench


class OperatorOutput(unittest.TestCase):
    def test_screen_and_export_match(self):
        job = Bench().run(["fictional"])
        self.assertEqual(job.logs[0], job.text)
        self.assertNotIn("\x1b", job.logs[0])
        for operation in ("Flush", "dd ", "Assessment", "Order", "PASS"):
            self.assertIn(operation, job.text)
        self.assertIn('"kind": "launch"', job.debug[0])
        self.assertIn('"kind": "return"', job.debug[0])

    def test_escape_and_late_export(self):
        with TemporaryDirectory() as temp, patch.dict(os.environ, {"TERM":"xterm", "NO_COLOR":""}):
            screen = io.StringIO()
            screen.isatty = lambda: True
            log = Output(temp, screen)
            log.heading("Before export")
            log.say("device\x1b[2J")
            log.enable_log(True)
            log.progress("12 / 100")
            log.say("Failed operation", "error")
            log.close()
            raw = (log.root / "order.log").read_text()
            self.assertNotIn("\x1b", raw)
            self.assertNotIn("12 / 100", raw)
            self.assertIn("Before export", raw)
            self.assertIn("Failed operation", raw)
            self.assertNotIn("\x1b[2J", screen.getvalue())
            self.assertIn("\x1b[31m", screen.getvalue())

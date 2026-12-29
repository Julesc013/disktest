"""The selected release is data until the system handoff checks every member."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.request

ROOT = Path(__file__).resolve().parents[2]


class DistributionEntry(unittest.TestCase):
    def test_menu_cancel_and_pipe_never_start_physical_work(self):
        with patch.object(sys, "meta_path", sys.meta_path.copy()), patch.object(sys, "path", sys.path.copy()):
            entry = runpy.run_path(str(ROOT/"run.py"))
        with patch("builtins.input", return_value=""), patch.object(subprocess, "run") as start, \
                patch.object(sys.stdin, "isatty", return_value=True), patch.object(sys.stdout, "isatty", return_value=True), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(entry["_dispatch"]([]), 0)
            start.assert_not_called()
        with patch.object(sys.stdin, "isatty", return_value=False), patch.object(subprocess, "run") as start, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertNotEqual(entry["_dispatch"](["--workshop"]), 0)
            start.assert_not_called()

    def test_temporary_station_requires_exact_members_and_successful_verification(self):
        with patch.object(sys,"meta_path",sys.meta_path.copy()), patch.object(sys,"path",sys.path.copy()):
            entry = runpy.run_path(str(ROOT/"run.py"))
        files = entry["_station_files"]()
        self.assertTrue({"install.py", "run.py", "source/disktest/engine.py"} < set(files))
        selected = entry["_frame"](files)
        manifest = {"version": entry["VERSION"], "installation_hashes": {
            k:hashlib.sha256(v).hexdigest() for k,v in files.items()}}
        for content, setup_exit, expected in ((selected, 0, 2), (selected, 2, 1),
                                              (selected[:-1], 0, 0), (selected+b"x", 0, 0),
                                              (selected[:-1]+bytes([selected[-1]^1]), 0, 0)):
            commands = []
            def call(command, **options):
                commands.append(list(map(str,command)))
                return setup_exit if len(commands)==1 else 0
            with patch.object(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(content))), \
                    patch.object(sys,"argv",["-c",entry["VERSION"],"workshop"]), \
                    patch.object(urllib.request,"urlopen",return_value=io.BytesIO(json.dumps(manifest).encode())), \
                    patch.object(subprocess,"call",side_effect=call), patch("builtins.open",return_value=io.BytesIO()), \
                    self.assertRaises(SystemExit):
                exec(entry["_HANDOFF"], {})
            self.assertEqual(len(commands), expected)
            if commands:
                self.assertIn("--prefix", commands[0])
                self.assertFalse(Path(commands[0][2]).exists())
            if expected==2:
                self.assertEqual(commands[1][1:], ["--workshop"])

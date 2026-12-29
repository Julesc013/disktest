"""The selected release is data until the system handoff checks every member."""
import contextlib
import os
import pty
import signal
import hashlib
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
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

    def test_foreground_station_retains_one_tty_and_operator_traversal_during_pause(self):
        # Run a real kernel PTY in a fresh interpreter. Substitute sudo, the
        # release response, installation and pickup before any device access.
        script = r"""
import hashlib,io,json,os,runpy,signal,subprocess,sys,urllib.request
from pathlib import Path
from unittest.mock import patch
entry=runpy.run_path("run.py")
from disktest.workflow import require_terminal
files=entry["_station_files"]()
record={"version":entry["VERSION"],"installation_hashes":{k:hashlib.sha256(v).hexdigest() for k,v in files.items()}}
def invoke(args,**options):
    if "--prefix" in args:
        prefix=Path(args[args.index("--prefix")+1])
        marker=prefix/"share/disktest/versions/test/storage-scope"
        marker.parent.mkdir(parents=True)
        marker.write_bytes(b"system\n")
        marker.chmod(0o644)
        return 0
    assert args[-1]=="--workshop"
    if options.get("stdin") is not None:
        os.dup2(options["stdin"].fileno(),0)
    require_terminal()
    prefix=Path(args[0]).parents[1]
    for path in [prefix.parent,prefix,prefix/"share",prefix/"share/disktest",
                 prefix/"share/disktest/versions",prefix/"share/disktest/versions/test"]:
        assert path.stat().st_mode & 0o023 == 1, path
    assert not (prefix.parent/"source").stat().st_mode & 0o077
    os.kill(os.getpid(),signal.SIGINT)
    print("picker resumed",flush=True)
    return 0
def fake_sudo(args, **options):
    assert args[0]=="/usr/bin/sudo"
    os.kill(os.getpid(),signal.SIGINT)
    with patch.object(sys,"argv",args[args.index("-c")+1:]),patch.dict(os.environ,SUDO_UID=str(os.getuid())), \
            patch.object(urllib.request,"urlopen",return_value=io.BytesIO(json.dumps(record).encode())), \
            patch.object(subprocess,"call",side_effect=invoke):
        try: exec(args[args.index("-c")+1],{})
        except SystemExit as stop:
            assert stop.code==0, stop.code
            return subprocess.CompletedProcess(args,0)
with patch("builtins.input",return_value="yes"),patch.object(subprocess,"run",side_effect=fake_sudo):
    original=signal.getsignal(signal.SIGINT)
    os.umask(0o077)
    assert entry["_system"]("workshop")==0
    assert signal.getsignal(signal.SIGINT)==original
"""
        pid,fd=pty.fork()
        if pid==0:
            os.chdir(ROOT)
            os.execv(sys.executable,[sys.executable,"-IBS","-c",script])
        output = bytearray()
        try:
            while True:
                try:
                    data = os.read(fd,4096)
                except OSError:
                    break
                if not data:
                    break
                output.extend(data)
        finally:
            os.close(fd)
            _,status=os.waitpid(pid,0)
        self.assertEqual(status,0,output[-1100:])
        self.assertIn(b"picker resumed",output)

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
                if "--prefix" in command:
                    (Path(command[command.index("--prefix")+1])/"share/disktest/versions/test").mkdir(parents=True)
                commands.append(list(map(str,command)))
                return setup_exit if len(commands)==1 else 0
            with tempfile.NamedTemporaryFile() as snapshot, \
                    patch.dict(os.environ,SUDO_UID=str(os.getuid())), patch.object(signal, "signal"), \
                    patch.object(sys,"argv",["-c",entry["VERSION"],"workshop",snapshot.name]), \
                    patch.object(urllib.request,"urlopen",return_value=io.BytesIO(json.dumps(manifest).encode())), \
                    patch.object(subprocess,"call",side_effect=call), self.assertRaises(SystemExit):
                snapshot.write(content)
                snapshot.flush()
                exec(entry["_HANDOFF"], {})
            self.assertEqual(len(commands), expected)
            if commands:
                self.assertIn("--prefix", commands[0])
                self.assertFalse(Path(commands[0][2]).exists())
            if expected==2:
                self.assertEqual(commands[1][1:], ["--workshop"])

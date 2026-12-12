"""F19: exact initialization recovery, synthetic and real disposable-file controls."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest import mock

from disktest_core import command_builders, command_contracts, command_output, command_runner
from disktest_core import models, terminal_ui
from test_qualification_083 import complete
import test_remedies_09 as remedy_fixtures
from test_runtime_090 import fio_tool

PREFIX = ("fio: pid=12345, err=1/file:engines/io_uring.c:1914, "
          "func=io_queue_init, error=Operation not permitted")
ZERO = json.dumps({"jobs": [{"error": 1, "read": {"io_bytes": 0, "total_ios": 0},
                            "write": {"io_bytes": 0, "total_ios": 0}}]})


class FioRC5Recovery(unittest.TestCase):
    def test_prefixed_rejection_reaches_actual_recovery_dispatch_with_exact_range(self):
        for body, expected in ((ZERO, True), (ZERO.replace('"io_bytes": 0', '"io_bytes": 512', 1), False)):
            with self.subTest(allowed=expected), mock.patch.object(subprocess, "Popen",
                    side_effect=AssertionError("Native I/O forbidden in synthetic workflow")):
                def transform(result):
                    result.stdout = PREFIX + "\n" + body
                    result.stderr = ""
                outcome, workflow, runner, text = complete("async-fallback",
                    remedy_fixtures.RemedyRegressionTests.async_runner(transform), read_engine="io_uring",
                    tool_features={"fio_version": "fio-3.39", "fio_engines": ["psync", "io_uring"],
                                   "fio_thread": True, "fio_status_interval": True})
                self.assertEqual(len(runner.injected), 1, text)
                original = runner.injected[0].argv
                self.assertIn("--ioengine=io_uring", original)
                alternative = ["--ioengine=psync" if x.startswith("--ioengine=") else
                               "--iodepth=1" if x.startswith("--iodepth=") else x for x in original]
                self.assertEqual(runner.history.count(alternative), int(expected), text)
                self.assertEqual(workflow.read_backend_fallback, expected)
                self.assertEqual(outcome.verdict.startswith("PASS"), expected, text)
                if expected:
                    self.assertEqual(outcome.read_bytes, workflow.device.size)
                    self.assertTrue(any(finding["state"] == "resolved" for finding in outcome.findings))

    def test_prefix_requires_matching_engine_errno_and_settled_live_result(self):
        args = ["fio", "--rw=read", "--ioengine=io_uring"]
        runner = command_runner.Runner(terminal_ui.UI("never", io.StringIO()))
        for changed, retained, expected in (
                (args, models.CommandResult(args, 1, PREFIX + "\n" + ZERO, actor_state="unobserved"), False),
                (args, models.CommandResult(args, 1, PREFIX + "\n" + ZERO, actor_state="terminated"), True),
                (["fio", "--rw=read", "--ioengine=libaio"],
                 models.CommandResult(["fio", "--rw=read", "--ioengine=libaio"], 1,
                                      PREFIX + "\n" + ZERO, actor_state="terminated"), False)):
            with self.subTest(argv=changed, actor=retained.actor_state):
                self.assertEqual(command_contracts.fio_read_initialization_rejected(changed, retained, runner),
                                 expected)

    def test_zero_transfer_fallback_still_needs_the_owned_job(self):
        args = ["fio", "--name=disktest", "--rw=read", "--ioengine=io_uring", "--filename=/synthetic"]
        for patch, expected in (({"jobname": "disktest"}, True), ({"jobname": "different"}, False),
                                ({"job options": {"filename": "/other"}}, False),
                                ({"job options": {"rw": "write"}}, False), ({"total_err": 1}, False)):
            data = json.loads(ZERO)
            data["jobs"][0].update(patch)
            result = models.CommandResult(args, 1, PREFIX + "\n" + json.dumps(data), actor_state="terminated")
            with self.subTest(patch=patch):
                self.assertEqual(command_contracts.fio_read_initialization_rejected(args, result), expected)

    def test_actual_file_supervisor_accepts_reproduced_pure_rejection_or_direct_read(self):
        fio = fio_tool()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "owned-regular-file"
            path.write_bytes(b"\xa5" * 8192)
            before = hashlib.sha256(path.read_bytes()).digest()
            fd = os.open(str(path), os.O_RDONLY)
            try:
                runner = command_runner.Runner(terminal_ui.UI("never", io.StringIO()), heartbeat=0)
                runner.pass_fds = [fd]
                device = models.Device(path="/SYNTHETIC", size=8192, logical=4096, physical=4096,
                                       media="ssd", protocol="nvme")
                config = models.Config(read_engine="io_uring", read_depth=1,
                                       tool_features={"fio_engines": ["psync", "io_uring"]})
                args, length = command_builders.fio_commands(device, "/proc/self/fd/%d" % fd,
                                                             0, 8192, "read", config)[0]
                args[0] = fio
                result = runner.run(args, timeout=10, display=False, announce=False)
                self.assertEqual(result.actor_state, "terminated")
                self.assertIsNone(runner.active)
                if result.returncode == 0:
                    self.assertEqual(command_builders.fio_coverage(command_output.parse_fio_result(result),
                                                                  length, "read"), (length, 0))
                elif re.search(r"^fio: pid=[0-9]+, err=1/file:engines/io_uring\.c:[0-9]+, func=io_queue_init, error=Operation not permitted",
                               result.stdout, re.M):
                    # Actual original bytes, no manual reshaping. The controlled
                    # alternative uses the same inherited read-only descriptor.
                    self.assertTrue(command_contracts.fio_read_initialization_rejected(args, result, runner))
                    alternative = ["--ioengine=psync" if arg.startswith("--ioengine=") else arg for arg in args]
                    read = runner.run(alternative, timeout=10, display=False, announce=False)
                    self.assertEqual(read.actor_state, "terminated")
                    self.assertEqual(command_builders.fio_coverage(command_output.parse_fio_result(read),
                                                                  length, "read"), (length, 0))
                else:
                    # A different host-specific initialization failure is not
                    # evidence of the reproduced F19 format.
                    self.assertFalse(command_contracts.fio_read_initialization_rejected(args, result, runner))
            finally:
                os.close(fd)
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), before)


if __name__ == "__main__":
    unittest.main()

"""A12-01/02. Observe the terminal and fake native boundary independently."""
import json
from pathlib import Path
import tempfile
import time
import unittest

from disktest import job_history, journal_setup, runtime_errors
from support.question_pty import QuestionPTY
from support.workflow import environment


# No application event or plan is used to infer a dispatch. Only the fake
# native executor is instrumented, for every invocation including a restart.
TRACE = """
import pathlib
from disktest import simulation
root = pathlib.Path(%r)
os.environ.update(HOME=str(root), XDG_STATE_HOME=str(root / 'state'))
original = simulation.SimRunner._run
discover = simulation.SimProbe._discover
def topology(self, *args, **kwargs):
    if (root / 'swap').exists():
        self.runner.device.diskseq = "7702"
    return discover(self, *args, **kwargs)
simulation.SimProbe._discover = topology
def observed(self, argv, *args, **kwargs):
    with (root / 'calls').open('a') as stream:
        print(json.dumps([getattr(self.job_history, "job_id", ""), list(argv)]), file=stream)
    return original(self, argv, *args, **kwargs)
simulation.SimRunner._run = observed
print("EXIT", d.main(["--simulate","sata-hdd","--surface-action","skip",
                       "--interactive","--no-log","--color","never"]), flush=True)
"""


class LiveJob(unittest.TestCase):
    def test_same_serial_different_instance_denied(self):
        device, _, runner, probe, _ = environment("sata-hdd")
        runner.device.diskseq = "7702"
        self.assertEqual(runner.device.serial, device.serial)
        with self.assertRaises(runtime_errors.IdentityConflict):
            probe.revalidate(device)
        self.assertFalse(runner.payload_mutations or runner.full_read)

    def calls(self):
        return [json.loads(row) for row in (self.root / "calls").read_text().splitlines()]

    def preview(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        t = QuestionPTY(self, TRACE % temp.name, width=108)
        self.addCleanup(t.close)
        for prompt, answer in (("Device:", "1"), ("Does this model and serial", "yes"),
                               ("Brand/OEM on the physical", ""), ("Are all these work-order", "yes"),
                               ("Start this procedure", "yes")):
            t.wait(prompt, seconds=30)
            t.send(answer + "\r")
        t.wait("Retry outstanding work", seconds=45)
        self.assertIn("FAST", t.text)
        before = self.calls()
        commands = [argv for _, argv in before]
        self.assertTrue(any("mklabel" in a for a in commands))
        self.assertEqual(sum("--rw=write" in a for a in commands), 2)
        self.assertTrue(any(a[0] == "e2fsck" for a in commands))
        self.assertTrue(any("--all" in a for a in commands))
        self.assertTrue(any("-t" in a and "short" in a for a in commands))
        mark = len(t.text)
        t.send("r\r")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            t.drain(.05)
            tail = t.text[mark:]
            if "Review a fresh attempt" in tail:
                t.send("yes\r")
                t.wait("Device:", after=mark, seconds=20)
                self.fail("Retry started another device wizard after FAST")
            if "Continue this job" in tail and "Go" in tail:
                break
        else:
            self.fail("Missing continuation preview: " + t.text[-1200:])
        self.assertIn("No additional writes", tail)
        self.assertIn("final health", tail)
        self.assertEqual(before, self.calls())
        self.assertFalse(list(self.root.rglob("*.decision.json")))
        return t, mark, len(before)

    def test_retry_reads_once_then_refreshes_health(self):
        t, mark, index = self.preview()
        t.send("g\r")
        t.wait("FULL", after=mark, seconds=45)
        t.wait("Completed run", after=mark, seconds=30)
        t.send("\r")
        t.wait("EXIT 0", seconds=30)
        self.assertNotIn("Device:", t.text[mark:])
        self.assertNotIn("Brand/OEM", t.text[mark:])
        all_calls = self.calls()
        self.assertEqual(len({job for job, _ in all_calls if job}), 1)
        after = [argv for _, argv in all_calls[index:]]
        reads = [a for a in after if a[0] == "dd"]
        self.assertEqual(len(reads), 1)
        for arg in ("if=/dev/sdz", "of=/dev/null", "count=2147484160"):
            self.assertIn(arg, reads[0])
        self.assertTrue(any(a[0] == "smartctl" for a in after[after.index(reads[0])+1:]))
        for a in after:
            self.assertNotIn(a[0], ("fio", "parted", "mkfs.ext4", "e2fsck", "blkdiscard"))
            self.assertFalse(a[0] == "wipefs" and "--all" in a or a[0] == "smartctl" and "-t" in a, a)
        self.assertEqual(len(list(self.root.rglob("*.decision.json"))), 1)
        report = job_history.inspect_job(next(self.root.rglob("*.job.jsonl")),
                                         journal_setup.log_operator_identity(), simulated=True)
        self.assertEqual(report["status"], "closed")
        self.assertEqual(report["decision"]["result"]["disposition"], "pass")
        self.assertEqual(len(report["revisions"]), 1)
        self.assertEqual(report["revisions"][0]["run"], ["read", "post"])
        self.assertEqual(report["header"]["surface_request"]["effective_minimum"], "fast")
        self.assertEqual(sum(row["key"] == "post" for row in report["historical_stage_terminals"]), 2)

    def test_swap_at_go_refuses_dispatch(self):
        t, mark, index = self.preview()
        (self.root / "swap").touch()
        t.send("g\r")
        t.wait("changed", after=mark, seconds=30)
        t.wait("Completed run", after=mark, seconds=30)
        t.send("\r")
        t.wait("EXIT", seconds=30)
        self.assertNotIn("PASS · FULL", t.text[mark:])
        self.assertNotIn("DISKTEST ERROR", t.text[mark:])
        self.assertIn("STOP", t.text[mark:])
        report = job_history.inspect_job(next(self.root.rglob("*.job.jsonl")),
                                         journal_setup.log_operator_identity(), simulated=True)
        self.assertEqual(report["decision"]["post"]["state"], "prohibited")
        self.assertFalse(report["revisions"])
        for _, a in self.calls()[index:]:
            self.assertNotIn(a[0], ("dd", "fio", "parted", "mkfs.ext4", "e2fsck", "blkdiscard"))
            self.assertFalse(a[0] == "wipefs" and "--all" in a or a[0] == "smartctl" and "-t" in a, a)

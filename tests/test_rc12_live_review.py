"""A12-01/02. Observe the terminal, actual fake-device dispatch and closed files."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from disktest import runtime_errors
from support.question_pty import QuestionPTY
from support.workflow import environment


class LiveReview(unittest.TestCase):
    def keyboard(self, replace=False):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            program = """
from disktest import simulation
from pathlib import Path
root = Path(%r)
os.environ.update(HOME=str(root), XDG_STATE_HOME=str(root / 'state'))
native = simulation.SimRunner._run
def observe(runner, argv, *args, **kwargs):
    if (root / 'replace').exists():
        runner.device.diskseq = '88234'
    with (root / 'trace').open('a') as out:
        print(json.dumps([str(arg) for arg in argv]), file=out)
    return native(runner, argv, *args, **kwargs)
simulation.SimRunner._run = observe
print('EXIT', d.main(['--simulate', 'sata-hdd', '--surface-action', 'skip', '--interactive',
                      '--no-log', '--color', 'never']), flush=True)
""" % scratch
            term = QuestionPTY(self, program, width=96)
            self.addCleanup(term.close)

            def trace():
                return [json.loads(line) for line in (root / "trace").read_text().splitlines()]

            def expect(*choices, after=0):
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    for choice in choices:
                        if choice in term.text[after:]:
                            return choice
                    term.drain(.04)
                self.fail("Expected %r. Last screen %s" % (choices, term.text[-1400:]))

            for label, answer in (("Device:", "1"), ("Does this model and serial", "yes"),
                                  ("Brand/OEM on the physical", ""), ("Are all these work-order", "yes"),
                                  ("Start this procedure", "yes")):
                expect(label)
                term.send(answer + "\r")
            first = expect("Completed run", "Job review")
            offset = len(term.text)
            before = trace()
            self.assertEqual(sum("--rw=write" in a for a in before), 2)
            self.assertEqual(sum(a[0] == "mkfs.ext4" for a in before), 1)
            term.send("r\r")
            if expect("Review a fresh attempt", "Continue this job", after=offset) == "Review a fresh attempt":
                term.send("yes\r")
                expect("Device:", after=offset)
                self.fail("Retry returned to device selection after closing the first job")
            self.assertEqual(first, "Job review")
            self.assertIn("FAST", term.text[:offset])
            self.assertFalse(list(root.rglob("*.decision.json")))
            expect("No additional data writes", after=offset)
            expect("Go", after=offset)
            if replace:
                (root / "replace").touch()
            else:
                term.send("b\r")
                expect("Job review", after=offset)
                self.assertEqual(trace(), before)
                offset = len(term.text)
                term.send("r\r")
                expect("Go", after=offset)
            term.send("g\r")
            if replace:
                expect("binding invalidated", "identity changed", after=offset)
            else:
                expect("FULL", after=offset)
            expect("Completed run", after=offset)
            term.send("\r")
            expect("EXIT ")
            later = trace()[len(before):]
            forbidden = {"parted", "wipefs", "mkfs.ext4", "e2fsck", "blkdiscard", "fio", "partprobe"}
            self.assertFalse([a for a in later if a[0] in forbidden or "-t" in a or "--test" in a])
            reads = [a for a in later if a[0] == "dd"]
            self.assertEqual(len(reads), 0 if replace else 1)
            self.assertNotIn("Device:", term.text[offset:])
            self.assertEqual(len(list(root.rglob("*.decision.json"))), 1)
            self.assertEqual(term.text.count("Internal Debug saved and synchronized"), 1)
            if replace:
                self.assertNotIn("EXIT 0", term.text)
                self.assertNotIn("PASS", term.text[offset:])
                return
            self.assertIn("EXIT 0", term.text)
            self.assertIn("if=/dev/sdz", reads[0])
            self.assertIn("of=/dev/null", reads[0])
            self.assertIn("count=2147484160", reads[0])
            self.assertTrue(any(a[0] == "smartctl" for a in later[later.index(reads[0])+1:]))
            self.assertEqual(term.text.count("PASS"), 1)

    def test_optional_skip_then_go_only_reads_and_refreshes_health(self):
        self.keyboard()

    def test_same_serial_replacement_at_go_never_inherits_work(self):
        self.keyboard(replace=True)

    def test_instance_change_alone_is_visible_to_admission(self):
        device, _, runner, probe, _ = environment("sata-hdd")
        runner.device.diskseq = "88234"
        self.assertEqual(device.serial, runner.device.serial)
        with self.assertRaises(runtime_errors.IdentityConflict):
            probe.revalidate(device)

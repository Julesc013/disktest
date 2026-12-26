"""A04/A11/A14/A16/A20/A28. A lost writer cannot claim the kernel removed a child."""
from io import BytesIO, StringIO
import shutil
import subprocess
from unittest import TestCase

from disktest.diagnostic_checkpoint import observe, recover, verify
from disktest.evidence import EVIDENCE_NAME, replay
from disktest.report import verify_saved_report
from disktest.simulation.host_fixture import _workspace
from . import test_parent_process as process
from .test_direct_order import prepare, run
from .test_received_partitions import incoming
from .test_retained_report import CLI


class ParentCheckpoint(TestCase):
    def test_short_second_window_needs_an_acknowledged_prefix(self):
        for mode,unit in (("write",512),("verify",4096)):
            for acknowledged in (False,True):
                with self.subTest(mode=mode,acknowledged=acknowledged), _workspace(unit) as base:
                    root = base/"kept"
                    root.mkdir(mode=0o700)
                    with observe(root):
                        events = process.ParentProcess().observe_exit(
                            base,process.interrupt_checkpoint,unit,mode,acknowledged,root)
                    self.assertEqual(events["calls"],[[16*unit,2*unit],[18*unit,2*unit],[20*unit,unit]])
                    image = base/events["image"]
                    raw = image.read_bytes()
                    self.assertEqual(raw[21*unit:],bytes(27*unit))
                    self.assertEqual(any(raw[16*unit:21*unit]),mode=="verify")
                    out = StringIO()
                    if not acknowledged:
                        with self.assertRaises((OSError,ValueError)):
                            recover(root,out)
                        self.assertFalse(out.getvalue())
                    else:
                        recover(root,out)
                        text = out.getvalue()
                        self.assertIn("Written principal  %d bytes" % (20*unit),text)
                        self.assertIn("Unconfirmed request  bytes [%d, %d)" % (20*unit,22*unit),text)
                        self.assertIn("Write settlement unconfirmed",text)
                        self.assertIn("Result  No grade",text)
                        verify(root,BytesIO(text.encode()))
                    self.assertEqual(image.read_bytes(),raw)

    def test_replaced_child_never_reconciles_a_write_or_authorises_a_copied_store(self):
        with _workspace(512) as base:
            root = base/"kept"
            root.mkdir(mode=0o700)
            with observe(root):
                events = process.ParentProcess().observe_exit(base,process.interrupt,512,"flushed",root)
            self.assertEqual(events["removals"],0)
            image = base/events["image"]
            child = image.parent/"dev"/"block"/"8:1"
            old = child.resolve(strict=True)
            before = StringIO()
            recover(root,before)
            self.assertIn("Partition removal unconfirmed",before.getvalue())
            replacement = base/"different-child"
            replacement.mkdir()
            (replacement/"size").write_text("19\n")
            child.unlink()
            child.symlink_to(replacement)
            after = StringIO()
            recover(root,after)
            self.assertEqual(before.getvalue(),after.getvalue())
            verify(root,BytesIO(after.getvalue().encode()))
            original = root.rename(base/"original")
            shutil.copytree(original,root)
            sink = StringIO()
            with self.assertRaises((OSError,ValueError)):
                recover(root,sink)
            self.assertFalse(sink.getvalue())
            with self.assertRaises((OSError,ValueError)):
                verify(root,BytesIO(before.getvalue().encode()))
            self.assertTrue(old.exists())
            self.assertEqual(child.resolve(strict=True),replacement)
            self.assertEqual(image.read_bytes(),bytes(128*512))

    def test_before_and_after_a_write_barrier_and_partition_removal(self):
        for unit in (512,4096):
            for cut in ("before","returned","settled","flushed","removed"):
                with self.subTest(unit=unit,cut=cut), _workspace(unit) as base:
                    root = base/"kept"
                    root.mkdir(mode=0o700)
                    with observe(root):
                        events = process.ParentProcess().observe_exit(base, process.interrupt, unit, cut, root)
                    self.assertEqual(set(events),{"image","writes","barriers","removals"})
                    image = base/events["image"]
                    writes = [unit] if cut=="before" else [unit,128*unit]
                    self.assertEqual(events["writes"],writes)
                    self.assertEqual(events["barriers"],1+int(cut in ("flushed","removed")))
                    self.assertEqual(events["removals"],int(cut=="removed"))
                    expected = b"\xa5"*unit+process.received(unit)[unit:] if cut=="before" else bytes(128*unit)
                    self.assertEqual(image.read_bytes(),expected)
                    child = image.parent/"dev"/"block"/"8:1"
                    self.assertEqual(child.is_symlink(),cut!="removed")
                    before = {p.name:p.read_bytes() for p in root.iterdir()}
                    output = StringIO()
                    recover(root,output)
                    report = output.getvalue()
                    self.assertIn("Interrupted write.",report)
                    self.assertIn("No authority to resume",report)
                    self.assertIn("Result  No grade",report)
                    pending = cut in ("before","returned")
                    self.assertEqual("Write settlement unconfirmed" in report,pending)
                    self.assertIn("Written principal  %d bytes" % (0 if pending else 128*unit),report)
                    self.assertEqual("Persistence review recorded" in report,cut=="removed")
                    self.assertIn("Partition removal unconfirmed",report)
                    body = report.encode()
                    verify(root,BytesIO(body))
                    for incomplete in (False,True):
                        with self.assertRaises(ValueError):
                            verify_saved_report(root,BytesIO(body),incomplete=incomplete)
                    if unit==512 and cut=="returned":
                        called = subprocess.run(CLI+["--recover-diagnostic",str(root)],
                                                cwd=base,timeout=20,capture_output=True)
                        self.assertEqual(called.returncode,0,called.stderr)
                        self.assertEqual(called.stdout,body)
                    self.assertEqual(before,{p.name:p.read_bytes() for p in root.iterdir()})
                    self.assertEqual(child.is_symlink(),cut!="removed")
                    self.assertEqual(image.read_bytes(),expected)
                    with (root/EVIDENCE_NAME).open("ab") as f:
                        f.write(b"visible but unacknowledged")
                    sink = StringIO()
                    with self.assertRaises((OSError,ValueError)):
                        recover(root,sink)
                    self.assertFalse(sink.getvalue())

    def test_no_handoff_before_the_first_sample_cannot_authorise_a_write(self):
        with _workspace(512) as base:
            records = base/"kept"
            records.mkdir(mode=0o700)
            data = process.received(512)
            with observe(records) as watch, incoming(data, records=records) as (order,image,removals):
                ui = prepare(order)
                watch.disconnect()
                run(order,ui)
                s = ui.session
                self.assertFalse(removals)
                self.assertEqual(image.read_bytes(),data)
                self.assertTrue(s.lost)
                self.assertIsNone(s.active)
                self.assertIsNone(s.decision().grade)
                history = replay(records,s.journal_witness).history
                self.assertFalse(history.outstanding or history.unresolved)
                self.assertEqual(history.sample_bytes+history.principal_bytes,0)

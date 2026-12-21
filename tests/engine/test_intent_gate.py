"""A04/A11/A13/A16/A20/A28. Break only the journal, never the leased target."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .test_scratch_file import ready as scratch_order, step
from .test_supervision import ready
from disktest.evidence import EVIDENCE_NAME, new_journal, replay
from disktest.supervision import supervised_write


def damage(root, fault):
    path = Path(root, EVIDENCE_NAME)
    body = path.read_bytes()
    if fault == "replace":
        path.rename(path.with_suffix(".saved"))
        path.write_bytes(body)
        path.chmod(0o600)
    elif fault == "short":
        path.write_bytes(body[:-1])
    elif fault == "byte":
        path.write_bytes(body[:-1] + bytes([body[-1] ^ 1]))
    else:
        raise ValueError(fault)


class IntentGate(TestCase):
    def test_loss_after_intent_before_first_submission_prevents_both_writers(self):
        for kind in ("direct", "helper"):
            for fault in ("replace", "short", "byte"):
                with self.subTest(kind=kind, fault=fault), ready("write") as (s, t, root, worker, file):
                    saved = replay(root, s.journal_witness).synced
                    if kind == "direct":
                        damage(root, fault)
                        with self.assertRaises(OSError):
                            worker.execute(t)
                    else:
                        spawn = subprocess.Popen
                        def altered(*args, **kwargs):
                            proc = spawn(*args, **kwargs)
                            damage(root, fault)
                            return proc
                        with patch("subprocess.Popen", altered), self.assertRaises(OSError):
                            with supervised_write(s, t, file):
                                self.fail("helper started without the exact intent")
                    self.assertEqual(file.read(0, file.capacity), b"z"*file.capacity)
                    self.assertTrue(s.journal_failed)
                    self.assertIsNone(s.active)
                    self.assertIsNone(s.possible)
                    self.assertFalse(s.lost)
                    self.assertEqual(s.choose(1).method, "wait")
                    self.assertIsNone(s.decision().grade)
                    with TemporaryDirectory() as replacement, new_journal(replacement) as store:
                        with self.assertRaises(ValueError):
                            s.recover_journal(store, saved[:-1], s.plan.target, 1)
                        s.recover_journal(store, saved, s.plan.target, 1)
                        history = replay(replacement, s.journal_witness)
                        self.assertEqual(history.synced[len(saved)].effect, "absent")
                        self.assertEqual(history.history.sample_bytes, 0)
                        self.assertEqual(s.surface.write_budget, 1)
                        self.assertEqual(s.choose(1).method, "write")
                        retry = s.launch(s.choose(1), s.plan.target, 1)
                        self.assertGreater(retry.sequence, t.sequence)
                        s.settle(retry, worker.execute(retry), 1)
                        self.assertEqual(file.read(0, file.capacity), b"\xa5"*512 + b"z"*4096)
                        self.assertEqual(replay(replacement, s.journal_witness).history.sample_bytes, 512)

    def test_broken_intent_after_backup_is_neither_a_refund_nor_permission_for_primary(self):
        with scratch_order() as (s, scratch, worker, file, changes, live, root):
            step(s, scratch, worker, "baseline")
            t = s.launch(s.choose(0), s.plan.target, 0)
            self.assertEqual(t.action.method, "label")
            saved = replay(root, s.journal_witness).synced
            writes = []
            write = file.write
            def cut(offset, data):
                receipt = write(offset, data)
                writes.append(receipt.span)
                if len(writes) == 1:
                    damage(root, "byte")
                return receipt
            with patch.object(file, "write", side_effect=cut):
                response = scratch.execute(t)
            self.assertEqual(writes, [(file.capacity-16896, file.capacity)])
            self.assertFalse(changes)
            self.assertEqual(file.read(0, 17408), bytes(17408))
            self.assertEqual(response.result, "unknown")
            with self.assertRaises(OSError):
                s.settle(t, response, 0)
            self.assertTrue(s.journal_failed)
            with TemporaryDirectory() as replacement, new_journal(replacement) as store:
                s.recover_journal(store, saved, s.plan.target, 1)
                history = replay(replacement, s.journal_witness).history
                self.assertEqual(history.metadata_bytes, 16896)
                self.assertTrue(history.unresolved)
                self.assertEqual(s.choose(1).method, "reconcile")
                self.assertIsNone(s.decision().grade)
                self.assertEqual(s.attempts["label"], 1)

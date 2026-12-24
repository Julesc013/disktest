"""A04/A11/A14/A16/A28. Count each sync even if readback fails afterwards."""
from unittest import TestCase
from unittest.mock import patch

from disktest import ext4
from disktest.controls import Effect, EffectReceipt
from disktest.evidence import replay
from disktest.records import Resolution
from .test_ext4_order import tool, trial
from .test_scratch_file import ready, step
from .test_scratch_receipts import reach


class WindowRecovery(TestCase):
    def test_synced_bytes_remain_charged_even_if_the_first_readback_fails(self):
        for unit in (512, 4096):
            for filesystem in (False, True):
                for stage in ("label", "clear"):
                    for index in (0, 1):
                        for fault in ("none", "wrong", "unreadable"):
                            with self.subTest(unit=unit, filesystem=filesystem, stage=stage, index=index, fault=fault), \
                                    (trial(unit) if filesystem else ready(unit)) as row, patch.object(ext4, "_invoke", tool):
                                self.acknowledged(row, stage, index, fault)

    def acknowledged(self, row, stage, index, fault):
        s, layout, worker, image, changes, live, folder = row
        reach(row, stage)
        before = s.journal.history.metadata_bytes
        read, write = image.read, image.write
        windows = [(off, len(data)) for off, data in layout.windows]
        synced, observed = [], []
        def transfer(offset, data):
            receipt = write(offset, data)
            if (offset, len(data)) in windows:
                synced.append((offset, len(data)))
            return receipt
        def readback(offset, count):
            data = read(offset, count)
            if not observed and len(synced) == index+1 and (offset, count) == windows[index]:
                observed.append(data)
                if fault == "wrong":
                    return bytes([data[0] ^ 1]) + data[1:]
                if fault == "unreadable":
                    raise OSError("lost readback of confirmed window")
            return data
        with patch.object(image, "write", transfer), patch.object(image, "read", readback):
            ticket = step(s, layout, worker, stage)
        self.assertEqual(len(observed), 1)
        self.assertEqual(synced, windows if fault == "none" else windows[:index+1])
        state = replay(folder, s.journal_witness)
        self.assertTrue(state.verified)
        history = state.history
        self.assertEqual(history.metadata_bytes, before + sum(length for _, length in synced))
        self.assertIsNone(history.pending_metadata)
        if fault == "none":
            self.assertIn(stage, s.proofs)
            self.assertFalse(history.conflict or history.unresolved)
            return
        self.assertTrue(history.conflict and history.unresolved)
        self.assertEqual(changes, [] if stage == "label" else [True])
        self.assertIsNone(s.decision().grade)
        # Even though every real byte was correct, the first adverse observation
        # and the missing final barrier prevent late credit or withdrawal.
        for effect in (Effect.ABSENT, Effect.COMPLETE):
            with self.assertRaises(PermissionError):
                s.resolve_effect(EffectReceipt(ticket, s.plan.target, True, effect, "late"))
            span = history.last.span if effect is Effect.COMPLETE else None
            with self.assertRaises(ValueError):
                s.journal.resolution(Resolution(history.last, effect.value, span, "late"))

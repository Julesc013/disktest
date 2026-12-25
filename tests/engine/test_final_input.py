"""A04/A11/A14/A16/A28. The final callback may change the approved bytes."""
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import ext4
from disktest.evidence import replay
from .test_ext4_order import ORDER, tool, trial
from .test_scratch_file import step


class FinalInput(TestCase):
    def test_last_observation_precedes_the_exact_input_check_on_each_request(self):
        for unit in (512, 4096):
            for index in range(7):
                for short in (False, True):
                    with self.subTest(unit=unit, index=index, short=short):
                        count = self.exercise(unit, index, short, None)
                        self.assertGreater(count, 0)
                        self.exercise(unit, index, short, count)

    def exercise(self, unit, index, short, cut):
        with trial(unit) as (s, layout, worker, image, _, _, folder), patch.object(ext4, "_invoke", tool):
            original, write, send = s.binding.observe, image.write, os.pwrite
            starts, submitted, checks, edits = [], [], [], []
            def transfer(offset, data):
                starts.append(offset)
                if len(starts) != index+1:
                    return write(offset, data)
                def observe():
                    view = original()
                    if len(submitted) == int(short):
                        checks.append(True)
                        if len(checks) == cut:
                            fd = image._file_fd
                            pos = offset + len(data) - 1
                            marker = bytes([os.pread(fd, 1, pos)[0] ^ 0x33])
                            self.assertEqual(send(fd, marker, pos), 1)
                            edits.append((pos, marker))
                    return view
                def issue(fd, raw, location):
                    if fd == image._file_fd:
                        if not submitted and short:
                            raw = raw[:3]
                        submitted.append((location, len(raw)))
                    return send(fd, raw, location)
                with patch.object(s.binding, "observe", observe), patch.object(os, "pwrite", issue):
                    return write(offset, data)
            with patch.object(image, "write", transfer):
                for stage in ORDER:
                    step(s, layout, worker, stage)
                    if len(starts) > index:
                        break
            state = replay(folder, s.journal_witness)
            self.assertTrue(state.verified)
            if cut is None:
                self.assertEqual(len(submitted), 1+int(short))
                self.assertIn(stage, s.proofs)
            else:
                self.assertEqual(len(edits), 1)
                self.assertEqual(len(submitted), int(short))
                location, marker = edits[0]
                self.assertEqual(os.pread(image._file_fd, 1, location), marker)
                self.assertNotIn(stage, s.proofs)
                self.assertTrue(state.history.unresolved)
                self.assertIsNone(s.decision().grade)
            return len(checks)

"""A04/A11/A14/A16/A28. Process loss inside a private scratch order."""
import hashlib
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from disktest import ext4
from disktest.evidence import PrefixWitness, replay
from disktest.records import Intent
from disktest.report import export_prefix, verify_saved_report
from .test_ext4_order import ORDER, SIZE, tool, trial
from .test_scratch_file import step


def cut_order(base, pipe, unit, position, cut):
    # Contain both temporary directories in the supervising process's
    # workspace. No cleanup or settlement handler runs in the child.
    tempfile.tempdir = base
    with trial(unit) as (s, layout, worker, image, changes, live, root):
        pwrite = os.pwrite
        spans = []
        def submit(fd, data, offset):
            if fd != image._file_fd:
                return pwrite(fd, data, offset)
            spans.append((offset, len(data)))
            if len(spans) != position:
                return pwrite(fd, data, offset)
            count = {"before": 0, "prefix": len(data)//2, "full": len(data)}[cut]
            # Predict the bytes before the injected partial or full sync.
            # These private test observations never enter the order journal.
            expected = hashlib.sha256(data[:count])
            if count < len(data):
                expected.update(image.read(offset+count, len(data)-count))
            observation = dict(witness=vars(s.journal_witness), spans=spans,
                               folder=Path(root).name, image=image.path.parent.name,
                               digest=expected.hexdigest())
            if count:
                if pwrite(fd, data[:count], offset) != count:
                    os._exit(3)
                os.fsync(fd)
            payload = json.dumps(observation).encode("ascii")
            if os.write(pipe, payload) == len(payload):
                os._exit(0)
            os._exit(2)
        with patch.object(ext4, "_invoke", tool), patch.object(os, "pwrite", submit):
            for method in ORDER:
                step(s, layout, worker, method)


class ScratchProcess(TestCase):
    def test_no_grade_or_settlement_can_survive_only_on_the_image_bytes(self):
        for unit in (512, 4096):
            front, back = 16384+2*unit, 16384+unit
            tables = [[front+SIZE, back], [0, front]]
            planned = tables + [[front, SIZE]]*2 + tables + [[0, unit]]
            for position in range(1, len(planned)+1):
                for cut in ("before", "prefix", "full"):
                    with self.subTest(unit=unit, position=position, cut=cut), tempfile.TemporaryDirectory() as base:
                        rd, wr = os.pipe()
                        pid = os.fork()
                        if not pid:
                            os.close(rd)
                            try:
                                cut_order(base, wr, unit, position, cut)
                            finally:
                                os._exit(1)
                        os.close(wr)
                        with os.fdopen(rd, "rb") as stream:
                            data = stream.read()
                        self.assertEqual(os.waitpid(pid, 0)[1], 0)
                        observation = json.loads(data)
                        self.assertEqual(observation["spans"], planned[:position])
                        offset, length = planned[position-1]
                        parent = Path(base)/observation["image"]/"target"
                        with parent.open("rb") as image:
                            image.seek(offset)
                            self.assertEqual(hashlib.sha256(image.read(length)).hexdigest(), observation["digest"])
                        folder = Path(base)/observation["folder"]
                        witness = PrefixWitness(**observation["witness"])
                        state = replay(folder, witness)
                        self.assertTrue(state.verified)
                        self.assertIs(type(state.synced[-1]), Intent)
                        self.assertTrue(state.history.outstanding)
                        method = "label" if position <= 3 else "clear" if position <= 6 else "write"
                        self.assertEqual(state.history.last.method, method)
                        pairs = (position-1)//3
                        self.assertEqual(state.history.metadata_bytes, pairs*(front+back))
                        self.assertEqual(state.history.child_bytes, pairs*SIZE)
                        report = StringIO()
                        export_prefix(folder, witness, report)
                        self.assertIn("Outstanding effect", report.getvalue())
                        self.assertIn("Result  No grade", report.getvalue())
                        for incomplete in (False, True):
                            with self.assertRaises(ValueError):
                                verify_saved_report(folder, BytesIO(report.getvalue().encode()), incomplete=incomplete)

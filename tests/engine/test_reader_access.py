"""A04/A11/A16/A28. A leased read has two handles with different jobs."""
from contextlib import ExitStack, redirect_stdout
from io import BytesIO, StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import supervision
from disktest.disposable import disposable_file
from disktest.report import verify_saved_report
from disktest.simulation.rehearse import exercise


class ReaderAccess(TestCase):
    def test_hpe_read_reaches_review_with_either_linux_access_mask(self):
        # The supervisor runs in a separate interpreter. Change just its
        # published constant, leaving all kernel file descriptions intact.
        for mask in (3, 3 | os.O_PATH):
            with self.subTest(mask=mask), TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
                records, report = Path(tmp)/"records", StringIO()
                header = b"import os\nos.O_ACCMODE = %d\n" % mask
                with patch.object(supervision, "_HELPER", header + supervision._HELPER):
                    code = exercise("read", report, fixture="hpe-ssd", keep=records)
                self.assertEqual(code, 0)
                body = report.getvalue().encode()
                self.assertIn(b"Procedure  complete", body)
                self.assertIn(b"Result  PASS", body)
                verify_saved_report(records, BytesIO(body))

    def test_only_a_readable_pipe_can_supply_the_identity_pin(self):
        with disposable_file(512) as image, ExitStack() as stack:
            incoming, outgoing = os.pipe()
            stack.callback(os.close, incoming)
            stack.callback(os.close, outgoing)
            path = os.open("/proc/self/fd/%d" % incoming, os.O_PATH)
            stack.callback(os.close, path)
            pin = stack.enter_context(image.reader(identity_only=True))
            data = stack.enter_context(image.reader())
            # Stop at the existing subreaper setup boundary, before the
            # supervisor can consume stdin or create a worker.
            stack.enter_context(patch.object(supervision.signal, "signal"))
            setup = stack.enter_context(patch.object(supervision.ctypes, "CDLL")).return_value.prctl
            setup.return_value = -1
            for mask in (3, 3 | os.O_PATH):
                for fd, pipe, allowed in (
                        (pin, incoming, True), (data, -1, True),
                        (pin, path, False), (pin, outgoing, False), (pin, data, False),
                        (pin, -1, False), (data, incoming, False), (image._file_fd, -1, False)):
                    with self.subTest(mask=mask, fd=fd, pipe=pipe), patch.object(os, "O_ACCMODE", mask):
                        setup.reset_mock()
                        result = supervision._supervisor(fd, 0, 512, 0, 0, image._directory_fd,
                                                         512, 512, -1, 0, -1, pipe)
                        self.assertEqual(result, 2)
                        self.assertEqual(setup.call_count, int(allowed))

"""W14-03 · A04/A12/A20. An external write must not inherit our file stamp."""
from itertools import product
import os
import signal
import subprocess
import sys
from unittest import TestCase
from unittest.mock import patch

from .test_linux_station import connected, prepare, run
from .test_direct_order import trial


class WriterOverlap(TestCase):
    def test_independent_process_inside_either_zero_request_invalidates_the_result(self):
        for provider, at in product((trial, connected), (0, 262144, None)):
            with self.subTest(provider=provider.__name__, at=at), provider(unit=4096) as (order, image, *_):
                ui = prepare(order, "write")
                previous = signal.getsignal(signal.SIGIO)
                submit, calls = os.pwritev, []

                def overlap(fd, buffers, offset):
                    n = submit(fd, buffers, offset)
                    if n == 262144:
                        calls.append(offset)
                        if offset == at:
                            subprocess.run([sys.executable, "-IBS", "-c",
                                            "import os,sys\nwith open(sys.argv[1],'r+b') as f:\n"
                                            " assert os.pwrite(f.fileno(),b'X',48*4096)==1", str(image)],
                                           check=True, timeout=5)
                    return n

                with patch.object(os, "pwritev", side_effect=overlap):
                    s = run(order, ui)
                self.assertIs(signal.getsignal(signal.SIGIO), previous)
                if at is None:
                    self.assertEqual(calls, [0, 262144])
                    self.assertEqual(s.decision().grade, "PASS")
                    self.assertTrue(s.decision().complete)
                else:
                    self.assertEqual(image.read_bytes()[48*4096], ord("X"))
                    self.assertIsNone(s.decision().grade)
                    self.assertFalse(s.decision().complete)
                    self.assertEqual(calls[-1], at)
                    self.assertTrue(s.lost or s.possible)

    def test_preexisting_open_prevents_dispatch_but_unrelated_file_is_harmless(self):
        for same in (True, False):
            with self.subTest(same=same), connected(unit=4096) as (order, image, *_):
                ui = prepare(order, "write")
                with (image if same else image.with_name("neighbour")).open("ab"), \
                        patch.object(os, "pwritev", wraps=os.pwritev) as submit:
                    s = run(order, ui)
                self.assertEqual(s.decision().grade, None if same else "PASS")
                self.assertEqual(bool(submit.call_count), not same)
                if same:
                    self.assertFalse(any(image.read_bytes()))

    def test_regular_write_requires_both_the_held_flock_and_our_own_lease(self):
        import fcntl
        from disktest.binding import _has_lock
        from disktest.disposable import BindingChanged
        with connected() as (order, image, *_):
            owner = order.owner
            with owner.write_window():
                self.assertTrue(_has_lock(owner.disk_fd, leased=True))
                self.assertFalse(_has_lock(owner.disk_fd))
                fcntl.flock(owner.disk_fd, fcntl.LOCK_UN)
                self.assertFalse(_has_lock(owner.disk_fd, leased=True))
                with self.assertRaises(BindingChanged):
                    owner.check_descriptor()
            self.assertFalse(any(image.read_bytes()))

    def test_unrelated_notification_handler_is_never_replaced(self):
        with connected() as (order, image, *_):
            handler = lambda *_: None
            old = signal.signal(signal.SIGIO, handler)
            try:
                s = run(order, prepare(order, "write"))
                self.assertIs(signal.getsignal(signal.SIGIO), handler)
                self.assertFalse(any(image.read_bytes()))
                self.assertIsNone(s.decision().grade)
            finally:
                signal.signal(signal.SIGIO, old)

    def test_review_checks_file_custody_without_a_command_endpoint(self):
        for changed in (True, False):
            with self.subTest(changed=changed), trial(unit=4096) as (order, image, *_):
                s = run(order, prepare(order, "write"))
                self.assertEqual(s.decision().grade, "PASS")
                if changed:
                    with image.open("r+b") as peer:
                        self.assertEqual(os.pwrite(peer.fileno(), b"X", 48*4096), 1)
                self.assertIs(s.review_binding(s.clock), not changed)
                self.assertEqual(s.decision().grade, None if changed else "PASS")
